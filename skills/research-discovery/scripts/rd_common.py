#!/usr/bin/env python3
"""Shared pure-stdlib utilities for the research-discovery CLI suite.

Provides:
- Cross-process file-lock rate limiter using time.monotonic() (POSIX fcntl +
  Windows msvcrt fallback) enforcing documented API limits across parallel
  agents.
- Resilient HTTP client with exponential backoff on 429/5xx, explicit
  RateLimitError / APIRequestError with surfaced 4xx bodies, and gzip handling.
- Normalized corpus schema helpers (references/database-routing.md Section 3),
  identifier normalizers (DOI, PMID, PMCID, arXiv), multi-database corpus loader
  and deduplicator, and atomic file-output helpers.

Python 3.9+ stdlib only (zero external dependencies).
"""

from __future__ import annotations

import datetime as dt
import gzip
import html
import json
import os
import random
import re
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any, Dict, Iterable, List, Optional, Sequence, Tuple

try:
    import fcntl  # type: ignore[import-not-found]
except ImportError:
    fcntl = None  # type: ignore[assignment]

try:
    import msvcrt  # type: ignore[import-not-found]
except ImportError:
    msvcrt = None  # type: ignore[assignment]


USER_AGENT = "research-discovery-skill/1.0.0 (portable-scientometrics; +https://github.com/agentskills)"

# Documented polite spacing (seconds/request) from references/database-routing.md Section 2
DEFAULT_RATE_LIMITS: Dict[str, Tuple[float, str]] = {
    "openalex": (0.20, "5.0 req/s (official max 10 req/s)"),
    "pubmed": (0.40, "2.5 req/s without NCBI_API_KEY (official max 3 req/s)"),
    "pubmed_key": (0.125, "8.0 req/s with NCBI_API_KEY (official max 10 req/s)"),
    "europepmc": (0.25, "4.0 req/s (fair-use polite spacing)"),
    "arxiv": (3.10, "0.32 req/s (official ToU: 1 req / 3s)"),
    "other": (1.00, "1.0 req/s (default conservative spacing)"),
}

# Exact 20 normalized work keys (references/database-routing.md Section 3)
NORMALIZED_WORK_KEYS: Tuple[str, ...] = (
    "id",
    "doi",
    "pmid",
    "pmcid",
    "arxiv_id",
    "title",
    "publication_year",
    "cited_by_count",
    "fwci",
    "type",
    "journal",
    "authors",
    "countries",
    "keywords",
    "topics",
    "abstract",
    "source_db",
    "query_facets",
    "is_oa",
    "oa_url",
)

# Universal bibliographic stop-terms (domain-agnostic; references/vosviewer-spec.md Section 1)
UNIVERSAL_STOP_TERMS: frozenset[str] = frozenset(
    {
        "article",
        "articles",
        "study",
        "studies",
        "review",
        "research",
        "analysis",
        "analyses",
        "method",
        "methods",
        "methodology",
        "result",
        "results",
        "paper",
        "papers",
        "model",
        "models",
        "data",
        "dataset",
        "human",
        "humans",
        "adult",
        "adults",
        "male",
        "female",
        "man",
        "men",
        "woman",
        "women",
        "country",
        "countries",
        "world",
        "global",
        "national",
        "international",
        "approach",
        "approaches",
        "system",
        "systems",
        "process",
        "processes",
        "effect",
        "effects",
        "impact",
        "impacts",
        "factor",
        "factors",
        "use",
        "using",
        "used",
        "based",
        "new",
        "high",
        "low",
        "large",
        "small",
        "case",
        "cases",
        "group",
        "groups",
        "level",
        "levels",
        "rate",
        "rates",
        "time",
        "year",
        "years",
        "area",
        "areas",
        "type",
        "types",
        "role",
        "part",
        "work",
        "report",
        "evidence",
        "finding",
        "findings",
        "outcome",
        "outcomes",
        "conclusion",
        "conclusions",
        "background",
        "objective",
        "objectives",
        "purpose",
        "introduction",
        "discussion",
        "abstract",
        "summary",
        "figure",
        "table",
        "author",
        "authors",
        "journal",
        "science",
        "scientific",
        "general",
        "various",
        "different",
        "several",
        "many",
        "significant",
        "important",
        "potential",
        "current",
        "recent",
        "future",
        "present",
        "however",
        "although",
        "between",
        "among",
        "within",
        "across",
        "during",
        "through",
        "including",
        "associated",
        "related",
        "compared",
        "compared with",
        "united states",
        "priority journal",
        "controlled study",
        "major clinical study",
        "nonhuman",
        "english abstract",
        "middle aged",
        "young adult",
        "aged",
    }
)


class RateLimitError(RuntimeError):
    """Raised when an API rate limit (HTTP 429) persists after retries."""

    def __init__(
        self,
        message: str,
        url: str,
        rate_limit: str,
        status_code: int = 429,
        response_body: str = "",
    ) -> None:
        super().__init__(message)
        self.url = url
        self.rate_limit = rate_limit
        self.status_code = status_code
        self.response_body = response_body


class APIRequestError(RuntimeError):
    """Raised on non-retriable HTTP 4xx errors or exhausted 5xx/network errors."""

    def __init__(
        self,
        message: str,
        url: str,
        status_code: Optional[int] = None,
        response_body: str = "",
    ) -> None:
        super().__init__(message)
        self.url = url
        self.status_code = status_code
        self.response_body = response_body


def utc_now_iso() -> str:
    """Returns an ISO-8601 UTC timestamp string (e.g., 2026-12-14T00:00:00Z)."""
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def load_env_var(name: str, cli_value: Optional[str] = None) -> Optional[str]:
    """Reads an optional setting/credential from CLI arg, env, or ~/.env safely."""
    if cli_value:
        return cli_value.strip()
    env_val = os.environ.get(name)
    if env_val and env_val.strip():
        return env_val.strip()
    dotenv_path = Path.home() / ".env"
    if dotenv_path.exists():
        try:
            prefix = f"{name}="
            for raw_line in dotenv_path.read_text(encoding="utf-8", errors="ignore").splitlines():
                line = raw_line.strip()
                if not line or line.startswith("#"):
                    continue
                if line.startswith(prefix):
                    val = line[len(prefix) :].strip().strip('"').strip("'")
                    if val:
                        return val
        except OSError:
            pass
    return None


def redact_url(url: str) -> str:
    """Removes sensitive query params (api_key) before logging URLs."""
    parsed = urllib.parse.urlsplit(url)
    if not parsed.query:
        return url
    pairs = urllib.parse.parse_qsl(parsed.query, keep_blank_values=True)
    redacted = [
        (k, "***" if k.lower() in {"api_key", "apikey", "key", "token"} else v)
        for k, v in pairs
    ]
    return urllib.parse.urlunsplit(
        (parsed.scheme, parsed.netloc, parsed.path, urllib.parse.urlencode(redacted), parsed.fragment)
    )


def _acquire_lock(fh: Any) -> None:
    if fcntl is not None:
        fcntl.flock(fh.fileno(), fcntl.LOCK_EX)
    elif msvcrt is not None:
        fh.seek(0)
        msvcrt.locking(fh.fileno(), msvcrt.LK_LOCK, 1)


def _release_lock(fh: Any) -> None:
    if fcntl is not None:
        fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
    elif msvcrt is not None:
        fh.seek(0)
        try:
            msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
        except OSError:
            pass


class CrossProcessRateLimiter:
    """Machine-wide file-lock rate limiter backed by time.monotonic()."""

    def __init__(self, lock_dir: Optional[Path] = None) -> None:
        self.lock_dir = lock_dir or Path(tempfile.gettempdir())
        self.lock_dir.mkdir(parents=True, exist_ok=True)

    def get_spacing(self, source: str, has_api_key: bool = False) -> Tuple[float, str]:
        key = source.lower().strip()
        if key == "pubmed" and has_api_key:
            return DEFAULT_RATE_LIMITS["pubmed_key"]
        return DEFAULT_RATE_LIMITS.get(key, DEFAULT_RATE_LIMITS["other"])

    def wait(
        self,
        source: str,
        has_api_key: bool = False,
        spacing_override: Optional[float] = None,
    ) -> float:
        """Blocks until the next request slot for `source` is permitted.

        Returns the actual sleep duration in seconds.
        """
        spacing, _ = self.get_spacing(source, has_api_key=has_api_key)
        if spacing_override is not None and spacing_override > 0:
            spacing = float(spacing_override)

        safe_name = re.sub(r"[^a-z0-9_-]+", "_", source.lower().strip()) or "other"
        lock_path = self.lock_dir / f"rd_ratelimit_{safe_name}.lock"
        # Open r+ or create so multiple processes share the exact same inode.
        if not lock_path.exists():
            try:
                lock_path.touch(exist_ok=True)
            except OSError:
                pass

        slept = 0.0
        with open(lock_path, "a+", encoding="utf-8") as fh:
            _acquire_lock(fh)
            try:
                fh.seek(0)
                raw = fh.read().strip()
                now = time.monotonic()
                last_ts = 0.0
                if raw:
                    try:
                        parsed_ts = float(raw)
                        # Guard against stale monotonic timestamps left before a reboot
                        if 0.0 < parsed_ts <= now + max(60.0, spacing * 20.0):
                            last_ts = parsed_ts
                    except ValueError:
                        last_ts = 0.0

                next_allowed = last_ts + spacing if last_ts > 0.0 else now
                if next_allowed > now:
                    sleep_for = next_allowed - now
                    time.sleep(sleep_for)
                    slept = sleep_for
                    now = time.monotonic()

                fh.seek(0)
                fh.truncate()
                fh.write(f"{now:.6f}\n")
                fh.flush()
            finally:
                _release_lock(fh)
        return slept


_GLOBAL_LIMITER = CrossProcessRateLimiter()


def http_get(
    url: str,
    source: str = "other",
    params: Optional[Dict[str, Any]] = None,
    headers: Optional[Dict[str, str]] = None,
    timeout: int = 35,
    max_retries: int = 4,
    has_api_key: bool = False,
    mailto: Optional[str] = None,
    limiter: Optional[CrossProcessRateLimiter] = None,
) -> Tuple[bytes, Dict[str, str], int]:
    """Performs a rate-limited HTTP GET with exponential backoff on 429/5xx.

    Raises:
        RateLimitError: when HTTP 429 exhausts retries (or plan-upgrade 429).
        APIRequestError: on non-retriable 4xx (with body surfaced) or exhausted 5xx/network errors.
    """
    active_limiter = limiter or _GLOBAL_LIMITER
    _, rate_desc = active_limiter.get_spacing(source, has_api_key=has_api_key)

    full_url = url
    if params:
        qs = urllib.parse.urlencode(params, doseq=True)
        sep = "&" if "?" in full_url else "?"
        full_url = f"{full_url}{sep}{qs}"
    safe_url = redact_url(full_url)

    ua = USER_AGENT
    if mailto:
        ua = f"{USER_AGENT} (mailto:{mailto})"
    req_headers: Dict[str, str] = {
        "User-Agent": ua,
        "Accept-Encoding": "gzip",
    }
    if headers:
        req_headers.update(headers)

    attempt = 0
    while True:
        active_limiter.wait(source, has_api_key=has_api_key)
        req = urllib.request.Request(full_url, headers=req_headers)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                resp_headers = {k.lower(): v for k, v in resp.headers.items()}
                raw_bytes = resp.read()
                if resp_headers.get("content-encoding", "").lower() == "gzip":
                    try:
                        raw_bytes = gzip.decompress(raw_bytes)
                    except OSError:
                        pass
                return raw_bytes, resp_headers, int(resp.status)
        except urllib.error.HTTPError as exc:
            err_raw = b""
            try:
                err_raw = exc.read()
                if exc.headers and exc.headers.get("Content-Encoding", "").lower() == "gzip":
                    err_raw = gzip.decompress(err_raw)
            except Exception:
                pass
            err_body = err_raw.decode("utf-8", errors="replace")[:1000]
            code = int(exc.code)

            if code == 429:
                if "plan upgrade required" in err_body.lower():
                    raise RateLimitError(
                        f"HTTP 429 Plan upgrade required for {safe_url} (limit: {rate_desc}): {err_body}",
                        url=safe_url,
                        rate_limit=rate_desc,
                        status_code=429,
                        response_body=err_body,
                    ) from exc
                if attempt >= max_retries:
                    raise RateLimitError(
                        f"HTTP 429 Rate limit exceeded after {attempt + 1} attempts for "
                        f"{safe_url} (configured limit: {rate_desc}). Body: {err_body}",
                        url=safe_url,
                        rate_limit=rate_desc,
                        status_code=429,
                        response_body=err_body,
                    ) from exc
                retry_after = exc.headers.get("Retry-After") if exc.headers else None
                if retry_after and retry_after.strip().isdigit():
                    delay = min(float(retry_after.strip()), 30.0) + random.uniform(0.2, 0.8)
                else:
                    delay = min(float(2**attempt), 24.0) + random.uniform(0.25, 0.9)
                time.sleep(delay)
                attempt += 1
                continue

            if 500 <= code < 600:
                if attempt >= max_retries:
                    raise APIRequestError(
                        f"HTTP {code} server error after {attempt + 1} attempts for {safe_url}: {err_body}",
                        url=safe_url,
                        status_code=code,
                        response_body=err_body,
                    ) from exc
                delay = min(float(2**attempt), 20.0) + random.uniform(0.25, 0.8)
                time.sleep(delay)
                attempt += 1
                continue

            # Non-retriable 4xx: immediately surface exact API response body for self-correction
            raise APIRequestError(
                f"HTTP {code} client error for {safe_url}. Response body: {err_body}",
                url=safe_url,
                status_code=code,
                response_body=err_body,
            ) from exc
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            if attempt >= max_retries:
                raise APIRequestError(
                    f"Network error after {attempt + 1} attempts for {safe_url}: {exc}",
                    url=safe_url,
                    status_code=None,
                    response_body=str(exc),
                ) from exc
            delay = min(float(2**attempt), 20.0) + random.uniform(0.25, 0.8)
            time.sleep(delay)
            attempt += 1


def http_get_json(
    url: str,
    source: str = "other",
    params: Optional[Dict[str, Any]] = None,
    headers: Optional[Dict[str, str]] = None,
    timeout: int = 35,
    max_retries: int = 4,
    has_api_key: bool = False,
    mailto: Optional[str] = None,
) -> Tuple[Any, Dict[str, str]]:
    hdrs = {"Accept": "application/json"}
    if headers:
        hdrs.update(headers)
    raw, resp_headers, _ = http_get(
        url=url,
        source=source,
        params=params,
        headers=hdrs,
        timeout=timeout,
        max_retries=max_retries,
        has_api_key=has_api_key,
        mailto=mailto,
    )
    try:
        return json.loads(raw.decode("utf-8")), resp_headers
    except (UnicodeDecodeError, json.JSONDecodeError) as exc:
        raise APIRequestError(
            f"Invalid JSON returned from {redact_url(url)}: {exc}",
            url=redact_url(url),
            response_body=raw.decode("utf-8", errors="replace")[:500],
        ) from exc


def http_get_text(
    url: str,
    source: str = "other",
    params: Optional[Dict[str, Any]] = None,
    headers: Optional[Dict[str, str]] = None,
    timeout: int = 35,
    max_retries: int = 4,
    has_api_key: bool = False,
    mailto: Optional[str] = None,
) -> Tuple[str, Dict[str, str]]:
    raw, resp_headers, _ = http_get(
        url=url,
        source=source,
        params=params,
        headers=headers,
        timeout=timeout,
        max_retries=max_retries,
        has_api_key=has_api_key,
        mailto=mailto,
    )
    return raw.decode("utf-8", errors="replace"), resp_headers


# --- Identifier & Text Normalization ---

_DOI_PREFIX_RE = re.compile(
    r"^(?:https?://(?:dx\.)?doi\.org/|doi:\s*)", re.IGNORECASE
)
_DOI_CORE_RE = re.compile(r"(10\.\d{4,9}/[^\s\"'<>]+)", re.IGNORECASE)
_PMID_RE = re.compile(r"(?:PMID[:\s]*)?(\d{5,10})\b", re.IGNORECASE)
_PMCID_RE = re.compile(r"\b(PMC\d{4,10})\b", re.IGNORECASE)
_ARXIV_PREFIX_RE = re.compile(
    r"^(?:https?://arxiv\.org/(?:abs|pdf)/|arxiv:\s*)", re.IGNORECASE
)
_ARXIV_VERSION_RE = re.compile(r"v\d+$", re.IGNORECASE)
_HTML_TAG_RE = re.compile(r"<[^>]+>")
_WS_RE = re.compile(r"\s+")
_ALNUM_RE = re.compile(r"[^a-z0-9]+")


def clean_text(text: Optional[str]) -> str:
    """Strips HTML/JATS markup, unescapes HTML entities, and collapses whitespace."""
    if not text:
        return ""
    cleaned = html.unescape(str(text))
    cleaned = _HTML_TAG_RE.sub(" ", cleaned)
    cleaned = _WS_RE.sub(" ", cleaned).strip()
    return cleaned


def reconstruct_abstract(inv_index: Optional[Dict[str, List[int]]]) -> str:
    """Reconstructs a plain-text abstract from an OpenAlex abstract_inverted_index."""
    if not inv_index or not isinstance(inv_index, dict):
        return ""
    pairs: List[Tuple[int, str]] = []
    for word, positions in inv_index.items():
        if not isinstance(positions, list):
            continue
        for pos in positions:
            if isinstance(pos, int):
                pairs.append((pos, word))
    if not pairs:
        return ""
    pairs.sort(key=lambda item: item[0])
    return clean_text(" ".join(word for _, word in pairs))


def normalize_doi(raw_doi: Optional[str]) -> Optional[str]:
    """Normalizes any DOI string/URL to canonical lowercase '10.xxxx/...' or None.

    Preserves balanced internal parentheses (e.g., Elsevier/Lancet DOIs such as
    '10.1016/s0140-6736(22)02585-5') while stripping unmatched outer wrappers.
    """
    if not raw_doi:
        return None
    s = str(raw_doi).strip()
    s = _DOI_PREFIX_RE.sub("", s).strip()
    m = _DOI_CORE_RE.search(s)
    if not m:
        return None
    doi = m.group(1)
    while doi:
        if doi[-1] in ".,;:}>":
            doi = doi[:-1]
        elif doi[-1] == ")" and doi.count(")") > doi.count("("):
            doi = doi[:-1]
        elif doi[-1] == "]" and doi.count("]") > doi.count("["):
            doi = doi[:-1]
        else:
            break
    return doi.lower() if doi else None


def normalize_pmid(raw_pmid: Optional[str]) -> Optional[str]:
    """Normalizes a PubMed ID to digits-only string (e.g. '35164724') or None."""
    if not raw_pmid:
        return None
    s = str(raw_pmid).strip()
    s = re.sub(r"^https?://pubmed\.ncbi\.nlm\.nih\.gov/", "", s, flags=re.IGNORECASE).strip("/")
    m = _PMID_RE.search(s)
    return m.group(1) if m else None


def normalize_pmcid(raw_pmcid: Optional[str]) -> Optional[str]:
    """Normalizes a PubMed Central ID to uppercase 'PMC1234567' or None."""
    if not raw_pmcid:
        return None
    m = _PMCID_RE.search(str(raw_pmcid).strip())
    return m.group(1).upper() if m else None


def normalize_arxiv_id(raw_id: Optional[str], strip_version: bool = False) -> Optional[str]:
    """Normalizes an arXiv URL or ID to canonical form (e.g. '2401.12345' or 'hep-th/9901001')."""
    if not raw_id:
        return None
    s = str(raw_id).strip()
    s = _ARXIV_PREFIX_RE.sub("", s).strip()
    s = re.sub(r"\.pdf$", "", s, flags=re.IGNORECASE).rstrip(".,;:)]}>")
    if not s:
        return None
    if strip_version:
        s = _ARXIV_VERSION_RE.sub("", s)
    return s


def normalize_title_key(title: Optional[str]) -> str:
    """Canonical alphanumeric lowercase key for title-based deduplication."""
    if not title:
        return ""
    return _ALNUM_RE.sub("", clean_text(title).lower())


def make_normalized_work(
    *,
    work_id: str,
    title: str,
    source_db: str,
    doi: Optional[str] = None,
    pmid: Optional[str] = None,
    pmcid: Optional[str] = None,
    arxiv_id: Optional[str] = None,
    publication_year: Optional[int] = None,
    cited_by_count: Optional[int] = 0,
    fwci: Optional[float] = None,
    work_type: str = "article",
    journal: str = "",
    authors: Optional[Sequence[str]] = None,
    countries: Optional[Sequence[str]] = None,
    keywords: Optional[Sequence[str]] = None,
    topics: Optional[Sequence[Dict[str, str]]] = None,
    abstract: str = "",
    query_facets: Optional[Sequence[str]] = None,
    is_oa: bool = False,
    oa_url: Optional[str] = None,
) -> Dict[str, Any]:
    """Constructs a work dictionary adhering strictly to database-routing.md Section 3."""
    dedup_authors: List[str] = []
    seen_a = set()
    for a in authors or []:
        ca = clean_text(a)
        if ca and ca.lower() not in seen_a:
            seen_a.add(ca.lower())
            dedup_authors.append(ca)

    dedup_countries: List[str] = []
    seen_c = set()
    for c in countries or []:
        cc = str(c).strip().upper()
        if len(cc) == 2 and cc.isalpha() and cc not in seen_c:
            seen_c.add(cc)
            dedup_countries.append(cc)

    dedup_kw: List[str] = []
    seen_k = set()
    for k in keywords or []:
        ck = clean_text(k)
        if ck and ck.lower() not in seen_k:
            seen_k.add(ck.lower())
            dedup_kw.append(ck)

    norm_topics: List[Dict[str, str]] = []
    for t in topics or []:
        if isinstance(t, dict) and t.get("name"):
            norm_topics.append(
                {
                    "name": clean_text(t.get("name")),
                    "subfield": clean_text(t.get("subfield")),
                    "field": clean_text(t.get("field")),
                    "domain": clean_text(t.get("domain")),
                }
            )

    facets = sorted({str(f).strip() for f in (query_facets or ["primary"]) if str(f).strip()})
    if not facets:
        facets = ["primary"]

    year_int: Optional[int] = None
    if publication_year is not None:
        try:
            y = int(publication_year)
            if 1800 <= y <= 2100:
                year_int = y
        except (TypeError, ValueError):
            year_int = None

    cites_int = 0
    if cited_by_count is not None:
        try:
            cites_int = max(0, int(cited_by_count))
        except (TypeError, ValueError):
            cites_int = 0

    fwci_val: Optional[float] = None
    if fwci is not None:
        try:
            fwci_val = round(float(fwci), 4)
        except (TypeError, ValueError):
            fwci_val = None

    return {
        "id": str(work_id).strip(),
        "doi": normalize_doi(doi),
        "pmid": normalize_pmid(pmid),
        "pmcid": normalize_pmcid(pmcid),
        "arxiv_id": normalize_arxiv_id(arxiv_id),
        "title": clean_text(title),
        "publication_year": year_int,
        "cited_by_count": cites_int,
        "fwci": fwci_val,
        "type": clean_text(work_type) or "article",
        "journal": clean_text(journal),
        "authors": dedup_authors,
        "countries": dedup_countries,
        "keywords": dedup_kw,
        "topics": norm_topics,
        "abstract": clean_text(abstract),
        "source_db": str(source_db).strip().lower(),
        "query_facets": facets,
        "is_oa": bool(is_oa),
        "oa_url": str(oa_url).strip() if oa_url else None,
    }


def _merge_work_records(primary: Dict[str, Any], secondary: Dict[str, Any]) -> Dict[str, Any]:
    """Merges metadata from a duplicate record into `primary` without losing provenance."""
    out = dict(primary)
    for id_field in ("doi", "pmid", "pmcid", "arxiv_id", "oa_url"):
        if not out.get(id_field) and secondary.get(id_field):
            out[id_field] = secondary[id_field]

    if (secondary.get("cited_by_count") or 0) > (out.get("cited_by_count") or 0):
        out["cited_by_count"] = secondary["cited_by_count"]
    if out.get("fwci") is None and secondary.get("fwci") is not None:
        out["fwci"] = secondary["fwci"]
    if out.get("publication_year") is None and secondary.get("publication_year") is not None:
        out["publication_year"] = secondary["publication_year"]
    if not out.get("journal") and secondary.get("journal"):
        out["journal"] = secondary["journal"]
    if len(secondary.get("abstract") or "") > len(out.get("abstract") or ""):
        out["abstract"] = secondary["abstract"]
    if not out.get("authors") and secondary.get("authors"):
        out["authors"] = list(secondary["authors"])
    if not out.get("topics") and secondary.get("topics"):
        out["topics"] = list(secondary["topics"])

    # Union countries, keywords, query_facets
    seen_c = set(out.get("countries") or [])
    merged_c = list(out.get("countries") or [])
    for c in secondary.get("countries") or []:
        if c not in seen_c:
            seen_c.add(c)
            merged_c.append(c)
    out["countries"] = merged_c

    seen_k = {k.lower() for k in (out.get("keywords") or [])}
    merged_k = list(out.get("keywords") or [])
    for k in secondary.get("keywords") or []:
        if k.lower() not in seen_k:
            seen_k.add(k.lower())
            merged_k.append(k)
    out["keywords"] = merged_k

    out["query_facets"] = sorted(
        set(out.get("query_facets") or []) | set(secondary.get("query_facets") or [])
    )
    out["is_oa"] = bool(out.get("is_oa") or secondary.get("is_oa"))
    return out


def deduplicate_works(works: Sequence[Dict[str, Any]]) -> Tuple[List[Dict[str, Any]], Dict[str, int]]:
    """Deduplicates normalized works across DOI, PMID, arXiv ID, ID, and normalized title."""
    # Prefer richer records first (higher citations, longer abstract, OpenAlex metadata)
    ranked = sorted(
        works,
        key=lambda w: (
            1 if (w.get("source_db") == "openalex") else 0,
            int(w.get("cited_by_count") or 0),
            len(w.get("abstract") or ""),
            len(w.get("topics") or []),
        ),
        reverse=True,
    )

    kept: List[Dict[str, Any]] = []
    idx_by_doi: Dict[str, int] = {}
    idx_by_pmid: Dict[str, int] = {}
    idx_by_arxiv: Dict[str, int] = {}
    idx_by_id: Dict[str, int] = {}
    idx_by_title: Dict[str, int] = {}

    dups_by_reason = {
        "doi": 0,
        "pmid": 0,
        "arxiv_id": 0,
        "id": 0,
        "title": 0,
    }

    for w in ranked:
        doi = normalize_doi(w.get("doi"))
        pmid = normalize_pmid(w.get("pmid"))
        arxiv = normalize_arxiv_id(w.get("arxiv_id"), strip_version=True)
        wid = str(w.get("id") or "").strip()
        tkey = normalize_title_key(w.get("title"))

        match_idx: Optional[int] = None
        reason = ""
        if doi and doi in idx_by_doi:
            match_idx, reason = idx_by_doi[doi], "doi"
        elif pmid and pmid in idx_by_pmid:
            match_idx, reason = idx_by_pmid[pmid], "pmid"
        elif arxiv and arxiv in idx_by_arxiv:
            match_idx, reason = idx_by_arxiv[arxiv], "arxiv_id"
        elif wid and wid in idx_by_id:
            match_idx, reason = idx_by_id[wid], "id"
        elif len(tkey) >= 25 and tkey in idx_by_title:
            match_idx, reason = idx_by_title[tkey], "title"

        if match_idx is not None:
            kept[match_idx] = _merge_work_records(kept[match_idx], w)
            dups_by_reason[reason] += 1
            # Backfill secondary keys into lookup tables
            merged = kept[match_idx]
            if merged.get("doi"):
                idx_by_doi.setdefault(merged["doi"], match_idx)
            if merged.get("pmid"):
                idx_by_pmid.setdefault(merged["pmid"], match_idx)
            if merged.get("arxiv_id"):
                ak = normalize_arxiv_id(merged["arxiv_id"], strip_version=True)
                if ak:
                    idx_by_arxiv.setdefault(ak, match_idx)
            continue

        new_idx = len(kept)
        kept.append(dict(w))
        if doi:
            idx_by_doi[doi] = new_idx
        if pmid:
            idx_by_pmid[pmid] = new_idx
        if arxiv:
            idx_by_arxiv[arxiv] = new_idx
        if wid:
            idx_by_id[wid] = new_idx
        if len(tkey) >= 25:
            idx_by_title[tkey] = new_idx

    stats = {
        "input_count": len(works),
        "unique_count": len(kept),
        "duplicates_removed": len(works) - len(kept),
        "duplicates_by_key": dups_by_reason,
    }
    return kept, stats


def coerce_to_normalized_work(raw: Dict[str, Any], default_source: str = "unknown") -> Dict[str, Any]:
    """Coerces a work record from any corpus file into the normalized schema."""
    wid = raw.get("id") or raw.get("doi") or raw.get("pmid") or raw.get("arxiv_id") or ""
    year = raw.get("publication_year")
    if year is None:
        year = raw.get("year")
    return make_normalized_work(
        work_id=str(wid),
        title=str(raw.get("title") or ""),
        source_db=str(raw.get("source_db") or default_source),
        doi=raw.get("doi"),
        pmid=raw.get("pmid"),
        pmcid=raw.get("pmcid"),
        arxiv_id=raw.get("arxiv_id"),
        publication_year=year,
        cited_by_count=raw.get("cited_by_count", 0),
        fwci=raw.get("fwci"),
        work_type=str(raw.get("type") or raw.get("study_type") or "article"),
        journal=str(raw.get("journal") or ""),
        authors=raw.get("authors") or [],
        countries=raw.get("countries") or [],
        keywords=raw.get("keywords") or [],
        topics=raw.get("topics") or [],
        abstract=str(raw.get("abstract") or ""),
        query_facets=raw.get("query_facets") or ([raw["pillar"]] if raw.get("pillar") else ["primary"]),
        is_oa=bool(raw.get("is_oa", False)),
        oa_url=raw.get("oa_url"),
    )


def load_corpora(paths: Sequence[Path]) -> Tuple[List[Dict[str, Any]], List[Dict[str, Any]], Dict[str, int]]:
    """Loads, normalizes, and deduplicates 1+ corpus JSON files.

    Returns:
        (works, metadata_list, dedup_stats)
    """
    all_works: List[Dict[str, Any]] = []
    meta_list: List[Dict[str, Any]] = []

    for p in paths:
        path = Path(p)
        if not path.exists():
            raise FileNotFoundError(f"Corpus file not found: {path}")
        payload = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(payload, list):
            meta = {"source_file": str(path), "source": "unknown", "total_works": len(payload)}
            records = payload
        elif isinstance(payload, dict):
            meta = dict(payload.get("metadata") or {})
            meta["source_file"] = str(path)
            records = payload.get("works")
            if records is None:
                records = payload.get("records")
            if not isinstance(records, list):
                raise ValueError(f"Corpus file {path} missing 'works' list")
        else:
            raise ValueError(f"Unexpected JSON root type in {path}: {type(payload).__name__}")

        default_src = str(meta.get("source") or "unknown")
        meta_list.append(meta)
        for rec in records:
            if isinstance(rec, dict):
                all_works.append(coerce_to_normalized_work(rec, default_source=default_src))

    deduped, stats = deduplicate_works(all_works)
    return deduped, meta_list, stats


def write_json(path: Path, data: Any) -> Path:
    """Writes indented UTF-8 JSON to `path`, creating parent directories automatically."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(out.suffix + ".tmp")
    tmp.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    tmp.replace(out)
    return out


def write_text(path: Path, content: str) -> Path:
    """Writes UTF-8 text to `path`, creating parent directories automatically."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    tmp = out.with_suffix(out.suffix + ".tmp")
    tmp.write_text(content, encoding="utf-8")
    tmp.replace(out)
    return out


def eprint(*args: Any, **kwargs: Any) -> None:
    """Prints concisely to stderr."""
    print(*args, file=sys.stderr, **kwargs)
