#!/usr/bin/env python3
# /// script
# requires-python = ">=3.9"
# dependencies = []
# ///
"""
rd_verify.py — Strict zero-hallucination citation provenance, rubric arithmetic,
Markdown<->JSON parity, and VOSviewer export validator for the `research-discovery`
skill (Python 3 stdlib only).

Usage (via dispatcher or standalone):
    uv run scripts/research_discovery.py verify \
        --corpus out/data/corpus_raw.json \
        --reports-dir out/reports \
        --gaps-json out/reports/research_gaps_hypotheses.json \
        --vosviewer-dir out/vosviewer \
        --output out/qa/verification_audit.json

    uv run scripts/rd_verify.py --selftest
"""

from __future__ import annotations

import argparse
import csv
import json
import math
import re
import sys
import tempfile
from collections import Counter, defaultdict
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import unquote

# Optional integration with sibling rd_common.py (falls back cleanly to pure stdlib)
try:
    import rd_common as _rd_common  # type: ignore
except ImportError:
    _rd_common = None


# ---------------------------------------------------------------------------
# Canonical Rubric Constants (references/gap-scoring-rubric.md)
# ---------------------------------------------------------------------------

CANONICAL_WEIGHTS: dict[str, float] = {
    "innovation": 0.25,
    "feasibility": 0.20,
    "impact": 0.25,
    "citation_potential": 0.15,
    "evidence_scarcity": 0.15,
}

VALID_CATEGORIES = frozenset(
    {"methodological", "theoretical", "application", "interdisciplinary"}
)
VALID_SEVERITIES = frozenset({"high", "medium", "low"})
VALID_TIERS = frozenset({"HIGH", "MEDIUM", "LOW"})

REQUIRED_TESTABILITY_FIELDS = (
    "independent_variable",
    "dependent_variable",
    "falsification_condition",
    "verification_method",
)

REQUIRED_VOS_MAP_COLS = (
    "id",
    "label",
    "x",
    "y",
    "cluster",
    "weight<Links>",
    "weight<Total link strength>",
    "weight<Occurrences>",
    "score<Avg. pub. year>",
    "score<Avg. citations>",
    "score<Avg. norm. citations>",
)

REQUIRED_SCOPUS_CSV_COLS = (
    "Authors",
    "Title",
    "Year",
    "Source title",
    "Cited by",
    "DOI",
    "Abstract",
    "Author Keywords",
    "Index Keywords",
    "Document Type",
)


# ---------------------------------------------------------------------------
# Normalization & Regex Helpers
# ---------------------------------------------------------------------------

DOI_REGEX = re.compile(r"10\.\d{4,9}/[-._;()/:A-Za-z0-9]+", re.I)
PMID_TEXT_REGEX = re.compile(r"\bPMID[:\s#]*(\d{6,9})\b", re.I)
PMID_URL_REGEX = re.compile(
    r"(?:pubmed\.ncbi\.nlm\.nih\.gov|europepmc\.org/article/MED)/(\d{6,9})\b", re.I
)
PMCID_REGEX = re.compile(r"\b(PMC\d{5,9})\b", re.I)
ARXIV_TEXT_REGEX = re.compile(
    r"\barXiv[:\s]+(\d{4}\.\d{4,5}(?:v\d+)?|[a-z\-]+(?:\.[A-Z]{2})?/\d{7}(?:v\d+)?)\b",
    re.I,
)
ARXIV_URL_REGEX = re.compile(
    r"arxiv\.org/(?:abs|pdf)/(\d{4}\.\d{4,5}(?:v\d+)?|[a-z\-]+(?:\.[A-Z]{2})?/\d{7}(?:v\d+)?)",
    re.I,
)
FILE_LINK_REGEX = re.compile(r"file:///([^\s\)\"'>]+)")
MD_PMID_LINK_REGEX = re.compile(
    r"\[PMID[:\s]*(\d{6,9})\]\(https?://pubmed\.ncbi\.nlm\.nih\.gov/(\d{6,9})/?\)", re.I
)
MD_DOI_LINK_REGEX = re.compile(
    r"\[([^\]]+)\]\(https?://(?:dx\.)?doi\.org/([^\s\)]+(?:\([^\)]*\)[^\s\)]*)?)\)", re.I
)
ADJACENT_DOI_PMID_REGEX = re.compile(
    r"\[[^\]]+\]\(https?://(?:dx\.)?doi\.org/([^\s\)]+(?:\([^\)]*\)[^\s\)]*)?)\)\s*(?:,|\(|/|\s)+\s*\[?PMID[:\s]*(\d{6,9})\]?",
    re.I,
)


def _write_json(path: Path, payload: dict[str, Any]) -> None:
    if _rd_common is not None and hasattr(_rd_common, "write_json"):
        _rd_common.write_json(path, payload)
        return
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as fh:
        json.dump(payload, fh, indent=2, ensure_ascii=False)
        fh.write("\n")


def normalize_doi(raw: str | None) -> str:
    """Normalize a DOI string or doi.org URL to canonical lowercase bare DOI."""
    if not raw:
        return ""
    s = str(raw).strip()
    s = re.sub(r"^https?://(?:dx\.)?doi\.org/", "", s, flags=re.I)
    s = re.sub(r"^doi[:\s]+", "", s, flags=re.I)
    s = s.strip().rstrip(".,;:\"'`*]")
    while s.endswith(")") and s.count(")") > s.count("("):
        s = s[:-1]
    s = s.rstrip(".,;:\"'`*]")
    return s.lower()


def normalize_pmid(raw: str | int | None) -> str:
    if raw is None:
        return ""
    s = re.sub(r"^PMID[:\s#]*", "", str(raw).strip(), flags=re.I)
    return s if re.fullmatch(r"\d{5,10}", s) else ""


def normalize_pmcid(raw: str | None) -> str:
    if not raw:
        return ""
    s = str(raw).strip().upper()
    return s if re.fullmatch(r"PMC\d{5,10}", s) else ""


def normalize_arxiv_id(raw: str | None) -> tuple[str, str]:
    """Return (full_lower, base_without_version) for an arXiv identifier."""
    if not raw:
        return ("", "")
    s = str(raw).strip()
    s = re.sub(r"^https?://arxiv\.org/(?:abs|pdf)/", "", s, flags=re.I)
    s = re.sub(r"^arXiv[:\s]+", "", s, flags=re.I)
    s = re.sub(r"\.pdf$", "", s, flags=re.I)
    s = s.rstrip(".,;:\"'`*)]").lower()
    if not re.fullmatch(r"(?:\d{4}\.\d{4,5}|[a-z\-]+(?:\.[a-z]{2})?/\d{7})(?:v\d+)?", s):
        return ("", "")
    base = re.sub(r"v\d+$", "", s)
    return (s, base)


def compute_composite_score(scores: dict[str, Any]) -> float:
    """Compute exact 5-axis composite score on 0-100 scale per gap-scoring-rubric.md."""
    weighted_mean = (
        CANONICAL_WEIGHTS["innovation"] * float(scores["innovation"])
        + CANONICAL_WEIGHTS["feasibility"] * float(scores["feasibility"])
        + CANONICAL_WEIGHTS["impact"] * float(scores["impact"])
        + CANONICAL_WEIGHTS["citation_potential"] * float(scores["citation_potential"])
        + CANONICAL_WEIGHTS["evidence_scarcity"] * float(scores["evidence_scarcity"])
    )
    return round(20.0 * weighted_mean, 1)


def compute_priority_tier(innovation: int, feasibility: int, impact: int) -> tuple[str, bool]:
    """
    Deterministic priority tier precedence (references/gap-scoring-rubric.md §4):
      1. LOW veto first: I <= 2 OR F <= 2 (moonshot=True if I >= 4 and Imp >= 4 and F <= 2)
      2. HIGH: I >= 4 AND F >= 3 AND Imp >= 4
      3. MEDIUM: otherwise
    """
    if innovation <= 2 or feasibility <= 2:
        is_moonshot = innovation >= 4 and impact >= 4 and feasibility <= 2
        return ("LOW", is_moonshot)
    if innovation >= 4 and feasibility >= 3 and impact >= 4:
        return ("HIGH", False)
    return ("MEDIUM", False)


def _as_float(val: str) -> float | None:
    try:
        return float(val.replace(",", ".").strip())
    except (ValueError, AttributeError):
        return None


# ---------------------------------------------------------------------------
# Audit State Collector
# ---------------------------------------------------------------------------

class AuditCollector:
    def __init__(self) -> None:
        self.defects: list[dict[str, Any]] = []
        self.warnings: list[dict[str, Any]] = []
        self.stats: dict[str, Any] = {
            "corpora_loaded": 0,
            "total_corpus_works": 0,
            "corpus_unique_dois": 0,
            "corpus_unique_pmids": 0,
            "corpus_unique_pmcids": 0,
            "corpus_unique_arxiv_ids": 0,
            "reports_audited": 0,
            "doi_mentions_checked": 0,
            "unique_dois_checked": 0,
            "pmid_mentions_checked": 0,
            "unique_pmids_checked": 0,
            "pmcid_mentions_checked": 0,
            "arxiv_mentions_checked": 0,
            "unique_arxiv_checked": 0,
            "inline_pairs_checked": 0,
            "file_links_checked": 0,
            "gaps_checked": 0,
            "hypotheses_checked": 0,
            "vosviewer_files_checked": 0,
        }

    def add_defect(
        self,
        category: str,
        file_path: str | Path,
        message: str,
        line: int | None = None,
        identifier: str | None = None,
    ) -> None:
        self.defects.append(
            {
                "severity": "error",
                "category": category,
                "file": str(file_path),
                "line": line,
                "identifier": identifier,
                "message": message,
            }
        )

    def add_warning(
        self,
        category: str,
        file_path: str | Path,
        message: str,
        line: int | None = None,
        identifier: str | None = None,
    ) -> None:
        self.warnings.append(
            {
                "severity": "warning",
                "category": category,
                "file": str(file_path),
                "line": line,
                "identifier": identifier,
                "message": message,
            }
        )


# ---------------------------------------------------------------------------
# Stage A: Corpus Loading & Ground-Truth Indexing
# ---------------------------------------------------------------------------

class CorpusIndex:
    def __init__(self) -> None:
        self.total_works: int = 0
        self.works_by_doi: dict[str, dict[str, Any]] = {}
        self.works_by_pmid: dict[str, dict[str, Any]] = {}
        self.works_by_pmcid: dict[str, dict[str, Any]] = {}
        self.works_by_arxiv: dict[str, dict[str, Any]] = {}
        self.works_by_arxiv_base: dict[str, dict[str, Any]] = {}
        self.works_by_id: dict[str, dict[str, Any]] = {}

    def has_doi(self, doi: str) -> bool:
        return doi in self.works_by_doi

    def has_pmid(self, pmid: str) -> bool:
        return pmid in self.works_by_pmid

    def has_pmcid(self, pmcid: str) -> bool:
        return pmcid in self.works_by_pmcid

    def has_arxiv(self, arxiv_raw: str) -> bool:
        full, base = normalize_arxiv_id(arxiv_raw)
        if not full:
            return False
        return (
            full in self.works_by_arxiv
            or base in self.works_by_arxiv_base
            or full in self.works_by_arxiv_base
        )


def load_corpora(corpus_paths: list[Path], audit: AuditCollector) -> CorpusIndex:
    idx = CorpusIndex()
    seen_ids: set[str] = set()

    for cp in corpus_paths:
        if not cp.exists():
            audit.add_defect("corpus_missing", cp, f"Corpus file does not exist: {cp}")
            continue
        try:
            data = json.loads(cp.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            audit.add_defect("corpus_invalid_json", cp, f"Failed to parse corpus JSON: {exc}")
            continue

        works = data.get("works")
        if works is None:
            works = data.get("records")
        if not isinstance(works, list):
            audit.add_defect(
                "corpus_schema",
                cp,
                "Corpus JSON must contain a list under 'works' (or 'records').",
            )
            continue

        audit.stats["corpora_loaded"] += 1
        idx.total_works += len(works)

        for pos, w in enumerate(works):
            if not isinstance(w, dict):
                audit.add_defect("corpus_schema", cp, f"Work entry #{pos} is not a JSON object.")
                continue
            wid = str(w.get("id") or "").strip()
            if wid:
                if wid in seen_ids:
                    audit.add_warning("corpus_duplicate_id", cp, f"Duplicate work ID across corpora: {wid}", identifier=wid)
                seen_ids.add(wid)
                idx.works_by_id[wid] = w

            doi = normalize_doi(w.get("doi"))
            if doi:
                idx.works_by_doi[doi] = w

            pmid = normalize_pmid(w.get("pmid"))
            if pmid:
                idx.works_by_pmid[pmid] = w

            pmcid = normalize_pmcid(w.get("pmcid"))
            if pmcid:
                idx.works_by_pmcid[pmcid] = w

            ax_full, ax_base = normalize_arxiv_id(w.get("arxiv_id"))
            if not ax_full and wid:
                ax_full, ax_base = normalize_arxiv_id(wid)
            if not ax_full and doi.startswith("10.48550/arxiv."):
                ax_full, ax_base = normalize_arxiv_id(doi.split("arxiv.", 1)[1])
            if ax_full:
                idx.works_by_arxiv[ax_full] = w
                idx.works_by_arxiv_base[ax_base] = w

    if audit.stats["corpora_loaded"] > 0 and idx.total_works == 0:
        audit.add_defect("corpus_empty", corpus_paths[0], "Loaded corpus contains 0 works.")

    audit.stats["total_corpus_works"] = idx.total_works
    audit.stats["corpus_unique_dois"] = len(idx.works_by_doi)
    audit.stats["corpus_unique_pmids"] = len(idx.works_by_pmid)
    audit.stats["corpus_unique_pmcids"] = len(idx.works_by_pmcid)
    audit.stats["corpus_unique_arxiv_ids"] = len(idx.works_by_arxiv_base)
    return idx


# ---------------------------------------------------------------------------
# Stage B: Zero-Hallucination Citation Provenance Audit (Markdown Reports)
# ---------------------------------------------------------------------------

def audit_markdown_provenance(
    md_paths: list[Path],
    corpus: CorpusIndex,
    audit: AuditCollector,
) -> dict[Path, str]:
    loaded_texts: dict[Path, str] = {}
    uniq_dois: set[str] = set()
    uniq_pmids: set[str] = set()
    uniq_arxiv: set[str] = set()

    for mp in md_paths:
        if not mp.exists():
            audit.add_defect("report_missing", mp, f"Report file does not exist: {mp}")
            continue
        text = mp.read_text(encoding="utf-8")
        loaded_texts[mp] = text
        audit.stats["reports_audited"] += 1

        for lineno, line in enumerate(text.splitlines(), 1):
            # 1. DOIs
            for m in DOI_REGEX.finditer(line):
                raw_tok = m.group(0)
                doi = normalize_doi(raw_tok)
                if not doi:
                    continue
                audit.stats["doi_mentions_checked"] += 1
                uniq_dois.add(doi)
                if not corpus.has_doi(doi):
                    # Allow publisher PDF URLs containing a verified base DOI (e.g. .../10.xxxx/yyy.pdf)
                    prefix_ctx = line[max(0, m.start() - 40): m.start()].lower()
                    stripped_pdf = re.sub(r"(?:\.pdf|/pdf|/full|/download/?)$", "", doi)
                    if (
                        "http" in prefix_ctx
                        and "doi.org" not in prefix_ctx
                        and stripped_pdf != doi
                        and corpus.has_doi(stripped_pdf)
                    ):
                        continue
                    audit.add_defect(
                        "unverified_doi",
                        mp,
                        f"DOI '{doi}' is not present in any loaded raw corpus file.",
                        line=lineno,
                        identifier=doi,
                    )

            # 2. PMIDs (text labels & PubMed/EPMC URLs)
            line_pmids: set[str] = set()
            for m in PMID_TEXT_REGEX.finditer(line):
                line_pmids.add(m.group(1))
            for m in PMID_URL_REGEX.finditer(line):
                line_pmids.add(m.group(1))
            for pm in sorted(line_pmids):
                audit.stats["pmid_mentions_checked"] += 1
                uniq_pmids.add(pm)
                if not corpus.has_pmid(pm):
                    audit.add_defect(
                        "unverified_pmid",
                        mp,
                        f"PMID '{pm}' is not present in any loaded raw corpus file.",
                        line=lineno,
                        identifier=f"PMID:{pm}",
                    )

            # 3. PMCIDs
            for m in PMCID_REGEX.finditer(line):
                pc = m.group(1).upper()
                audit.stats["pmcid_mentions_checked"] += 1
                if not corpus.has_pmcid(pc):
                    audit.add_defect(
                        "unverified_pmcid",
                        mp,
                        f"PMCID '{pc}' is not present in any loaded raw corpus file.",
                        line=lineno,
                        identifier=pc,
                    )

            # 4. arXiv IDs (explicitly tagged or arxiv.org URL)
            line_arxiv: set[str] = set()
            for m in ARXIV_TEXT_REGEX.finditer(line):
                line_arxiv.add(m.group(1))
            for m in ARXIV_URL_REGEX.finditer(line):
                line_arxiv.add(m.group(1))
            for ax_raw in sorted(line_arxiv):
                full, base = normalize_arxiv_id(ax_raw)
                if not full:
                    continue
                audit.stats["arxiv_mentions_checked"] += 1
                uniq_arxiv.add(base)
                if not corpus.has_arxiv(full):
                    audit.add_defect(
                        "unverified_arxiv_id",
                        mp,
                        f"arXiv ID '{full}' is not present in any loaded raw corpus file.",
                        line=lineno,
                        identifier=f"arXiv:{full}",
                    )

            # 5. Markdown link URL-text parity checks
            for m in MD_PMID_LINK_REGEX.finditer(line):
                if m.group(1) != m.group(2):
                    audit.add_defect(
                        "link_id_mismatch",
                        mp,
                        f"PMID link text 'PMID:{m.group(1)}' disagrees with URL PMID '{m.group(2)}'.",
                        line=lineno,
                        identifier=f"PMID:{m.group(1)}",
                    )
            for m in MD_DOI_LINK_REGEX.finditer(line):
                lbl_doi = normalize_doi(m.group(1)) if m.group(1).strip().lower().startswith(("10.", "doi:")) else ""
                url_doi = normalize_doi(m.group(2))
                if lbl_doi and url_doi and lbl_doi != url_doi:
                    audit.add_defect(
                        "link_id_mismatch",
                        mp,
                        f"DOI link text '{lbl_doi}' disagrees with URL DOI '{url_doi}'.",
                        line=lineno,
                        identifier=lbl_doi,
                    )

            # 6. Cross-identifier pairing check ([Author](doi) paired with [PMID:X])
            for m in ADJACENT_DOI_PMID_REGEX.finditer(line):
                d = normalize_doi(m.group(1))
                pm = m.group(2)
                if corpus.has_pmid(pm):
                    audit.stats["inline_pairs_checked"] += 1
                    rec_doi = normalize_doi(corpus.works_by_pmid[pm].get("doi"))
                    if rec_doi and d and rec_doi != d:
                        audit.add_defect(
                            "pmid_doi_mismatch",
                            mp,
                            f"Inline pair links DOI '{d}' with PMID:{pm}, whose corpus DOI is '{rec_doi}'.",
                            line=lineno,
                            identifier=f"PMID:{pm}",
                        )

            # 7. Local file:/// link verification (POSIX & Windows drive-letter safe)
            for m in FILE_LINK_REGEX.finditer(line):
                raw_path = unquote(m.group(1)).split("#")[0]
                stripped = raw_path.lstrip("/")
                if re.match(r"^[A-Za-z]:[/\\]", stripped):
                    target = Path(stripped)
                else:
                    target = Path("/" + stripped)
                audit.stats["file_links_checked"] += 1
                if not target.exists():
                    audit.add_defect(
                        "broken_file_link",
                        mp,
                        f"Local file link target does not exist: {target}",
                        line=lineno,
                        identifier=str(target),
                    )

    audit.stats["unique_dois_checked"] = len(uniq_dois)
    audit.stats["unique_pmids_checked"] = len(uniq_pmids)
    audit.stats["unique_arxiv_checked"] = len(uniq_arxiv)
    return loaded_texts


# ---------------------------------------------------------------------------
# Stage C: Gaps & Hypotheses JSON Schema, Scoring Math & Tier Audit
# ---------------------------------------------------------------------------

def _verify_evidence_token(
    token: str,
    corpus: CorpusIndex,
    gaps_json_path: Path,
    owner_id: str,
    audit: AuditCollector,
) -> None:
    tok = str(token).strip()
    if not tok:
        return
    # Check DOI
    if re.search(r"10\.\d{4,9}/", tok):
        doi = normalize_doi(tok)
        if not corpus.has_doi(doi):
            audit.add_defect(
                "unverified_evidence_id",
                gaps_json_path,
                f"{owner_id}: evidence DOI '{doi}' not found in raw corpus.",
                identifier=doi,
            )
        return
    # Check PMID
    if tok.upper().startswith("PMID") or re.fullmatch(r"\d{6,9}", tok):
        pm = normalize_pmid(tok)
        if not pm or not corpus.has_pmid(pm):
            audit.add_defect(
                "unverified_evidence_id",
                gaps_json_path,
                f"{owner_id}: evidence PMID '{tok}' not found in raw corpus.",
                identifier=tok,
            )
        return
    # Check PMCID
    if tok.upper().startswith("PMC"):
        pc = normalize_pmcid(tok)
        if not pc or not corpus.has_pmcid(pc):
            audit.add_defect(
                "unverified_evidence_id",
                gaps_json_path,
                f"{owner_id}: evidence PMCID '{tok}' not found in raw corpus.",
                identifier=tok,
            )
        return
    # Check arXiv
    if tok.lower().startswith("arxiv") or "arxiv.org" in tok.lower() or re.fullmatch(r"\d{4}\.\d{4,5}(?:v\d+)?", tok):
        if not corpus.has_arxiv(tok):
            audit.add_defect(
                "unverified_evidence_id",
                gaps_json_path,
                f"{owner_id}: evidence arXiv ID '{tok}' not found in raw corpus.",
                identifier=tok,
            )
        return
    # OpenAlex ID
    if re.match(r"^(?:https?://openalex\.org/)?W\d+$", tok, re.I):
        wid = tok if tok.startswith("http") else f"https://openalex.org/{tok}"
        if wid not in corpus.works_by_id and tok not in corpus.works_by_id:
            audit.add_defect(
                "unverified_evidence_id",
                gaps_json_path,
                f"{owner_id}: evidence OpenAlex ID '{tok}' not found in raw corpus.",
                identifier=tok,
            )
        return
    audit.add_defect(
        "unrecognized_evidence_id",
        gaps_json_path,
        f"{owner_id}: unrecognized evidence identifier format '{tok}' (expected DOI, PMID, PMCID, arXiv ID, or OpenAlex ID).",
        identifier=tok,
    )


def _validate_scores_and_tier(
    obj_id: str,
    scores_obj: Any,
    composite_reported: Any,
    tier_reported: Any,
    moonshot_reported: Any,
    gaps_json_path: Path,
    audit: AuditCollector,
) -> tuple[float | None, str | None]:
    if not isinstance(scores_obj, dict):
        audit.add_defect("rubric_schema", gaps_json_path, f"{obj_id}: missing or invalid 'scores' object.", identifier=obj_id)
        return (None, None)

    valid_all = True
    parsed: dict[str, int] = {}
    for axis in CANONICAL_WEIGHTS:
        val = scores_obj.get(axis)
        if not (isinstance(val, int) and not isinstance(val, bool) and 1 <= val <= 5):
            audit.add_defect(
                "rubric_score_invalid",
                gaps_json_path,
                f"{obj_id}: score '{axis}' must be an integer in [1, 5], got {val!r}.",
                identifier=obj_id,
            )
            valid_all = False
        else:
            parsed[axis] = val

    if not valid_all:
        return (None, None)

    expected_comp = compute_composite_score(parsed)
    if not isinstance(composite_reported, (int, float)) or isinstance(composite_reported, bool):
        audit.add_defect(
            "rubric_composite_missing",
            gaps_json_path,
            f"{obj_id}: missing numeric 'composite_score' (expected {expected_comp}).",
            identifier=obj_id,
        )
    elif abs(float(composite_reported) - expected_comp) > 0.05:
        audit.add_defect(
            "rubric_composite_mismatch",
            gaps_json_path,
            f"{obj_id}: composite_score={composite_reported} != expected {expected_comp} "
            f"for I={parsed['innovation']}, F={parsed['feasibility']}, Imp={parsed['impact']}, "
            f"C={parsed['citation_potential']}, S={parsed['evidence_scarcity']}.",
            identifier=obj_id,
        )

    expected_tier, expected_moonshot = compute_priority_tier(
        parsed["innovation"], parsed["feasibility"], parsed["impact"]
    )
    tier_norm = str(tier_reported or "").strip().upper()
    if tier_norm not in VALID_TIERS:
        audit.add_defect(
            "rubric_tier_invalid",
            gaps_json_path,
            f"{obj_id}: priority_tier must be HIGH/MEDIUM/LOW, got {tier_reported!r} (expected {expected_tier}).",
            identifier=obj_id,
        )
    elif tier_norm != expected_tier:
        audit.add_defect(
            "rubric_tier_mismatch",
            gaps_json_path,
            f"{obj_id}: priority_tier='{tier_norm}' violates precedence rule; expected '{expected_tier}' "
            f"for (I={parsed['innovation']}, F={parsed['feasibility']}, Imp={parsed['impact']}).",
            identifier=obj_id,
        )

    if moonshot_reported is not None and bool(moonshot_reported) != expected_moonshot:
        audit.add_defect(
            "rubric_moonshot_mismatch",
            gaps_json_path,
            f"{obj_id}: moonshot={moonshot_reported} != expected {expected_moonshot}.",
            identifier=obj_id,
        )

    return (expected_comp, expected_tier)


def audit_gaps_json(
    gaps_json_path: Path,
    corpus: CorpusIndex,
    audit: AuditCollector,
) -> dict[str, Any] | None:
    if not gaps_json_path.exists():
        audit.add_defect("gaps_json_missing", gaps_json_path, f"Gaps JSON not found: {gaps_json_path}")
        return None
    try:
        data = json.loads(gaps_json_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        audit.add_defect("gaps_json_invalid", gaps_json_path, f"Invalid JSON in {gaps_json_path}: {exc}")
        return None

    if not isinstance(data, dict):
        audit.add_defect("gaps_json_schema", gaps_json_path, "Top-level JSON must be an object.")
        return None

    meta = data.get("metadata")
    if not isinstance(meta, dict):
        audit.add_defect("gaps_json_schema", gaps_json_path, "Missing required top-level 'metadata' object.")
    else:
        weights = meta.get("weights")
        if isinstance(weights, dict):
            for k, w_exp in CANONICAL_WEIGHTS.items():
                w_got = weights.get(k)
                if w_got is None or abs(float(w_got) - w_exp) > 1e-6:
                    audit.add_defect(
                        "rubric_weights_mismatch",
                        gaps_json_path,
                        f"metadata.weights['{k}']={w_got!r} != canonical {w_exp}.",
                        identifier=k,
                    )

    gaps = data.get("gaps")
    hyps = data.get("hypotheses")
    if not isinstance(gaps, list) or not gaps:
        audit.add_defect("gaps_json_schema", gaps_json_path, "Missing or empty top-level 'gaps' list.")
        return data
    if not isinstance(hyps, list):
        audit.add_defect("gaps_json_schema", gaps_json_path, "Missing top-level 'hypotheses' list.")
        hyps = []

    seen_gap_ids: set[str] = set()
    gap_composites: list[tuple[str, float]] = []
    referenced_hyp_ids_from_gaps: set[str] = set()

    for pos, g in enumerate(gaps, 1):
        if not isinstance(g, dict):
            audit.add_defect("gaps_json_schema", gaps_json_path, f"Gap entry #{pos} is not an object.")
            continue
        gid = str(g.get("id") or f"gap#{pos}").strip()
        audit.stats["gaps_checked"] += 1
        if gid in seen_gap_ids:
            audit.add_defect("duplicate_gap_id", gaps_json_path, f"Duplicate gap ID '{gid}'.", identifier=gid)
        seen_gap_ids.add(gid)

        if g.get("rank") != pos:
            audit.add_defect(
                "gap_rank_sequence",
                gaps_json_path,
                f"{gid}: rank={g.get('rank')!r} != expected sequential position {pos}.",
                identifier=gid,
            )
        if not str(g.get("title") or "").strip():
            audit.add_defect("gaps_json_schema", gaps_json_path, f"{gid}: empty 'title'.", identifier=gid)

        cat = str(g.get("category") or "").strip().lower()
        if cat not in VALID_CATEGORIES:
            audit.add_defect(
                "invalid_gap_category",
                gaps_json_path,
                f"{gid}: category='{g.get('category')}' not in {sorted(VALID_CATEGORIES)}.",
                identifier=gid,
            )

        sev = str(g.get("severity") or "").strip().lower()
        if sev not in VALID_SEVERITIES:
            audit.add_defect(
                "invalid_gap_severity",
                gaps_json_path,
                f"{gid}: severity='{g.get('severity')}' not in {sorted(VALID_SEVERITIES)}.",
                identifier=gid,
            )

        comp_exp, _ = _validate_scores_and_tier(
            gid,
            g.get("scores"),
            g.get("composite_score"),
            g.get("priority_tier"),
            g.get("moonshot"),
            gaps_json_path,
            audit,
        )
        if comp_exp is not None:
            gap_composites.append((gid, float(g.get("composite_score", comp_exp))))

        ev_ids = g.get("evidence_ids")
        if not isinstance(ev_ids, list) or not ev_ids:
            audit.add_defect(
                "missing_evidence_ids",
                gaps_json_path,
                f"{gid}: 'evidence_ids' must be a non-empty list of verified corpus IDs.",
                identifier=gid,
            )
        else:
            for tok in ev_ids:
                _verify_evidence_token(str(tok), corpus, gaps_json_path, gid, audit)

        h_ids = g.get("hypothesis_ids")
        if isinstance(h_ids, list):
            for hid in h_ids:
                referenced_hyp_ids_from_gaps.add(str(hid))

    # Strict descending composite_score ordering check
    for i in range(len(gap_composites) - 1):
        g_cur, s_cur = gap_composites[i]
        g_nxt, s_nxt = gap_composites[i + 1]
        if s_cur < s_nxt - 1e-6:
            audit.add_defect(
                "gap_ranking_order",
                gaps_json_path,
                f"Gaps are not in descending composite_score order: {g_cur} ({s_cur}) < {g_nxt} ({s_nxt}).",
                identifier=g_cur,
            )

    # Validate hypotheses
    seen_hyp_ids: set[str] = set()
    for pos, h in enumerate(hyps, 1):
        if not isinstance(h, dict):
            audit.add_defect("gaps_json_schema", gaps_json_path, f"Hypothesis entry #{pos} is not an object.")
            continue
        hid = str(h.get("id") or f"hyp#{pos}").strip()
        audit.stats["hypotheses_checked"] += 1
        if hid in seen_hyp_ids:
            audit.add_defect("duplicate_hypothesis_id", gaps_json_path, f"Duplicate hypothesis ID '{hid}'.", identifier=hid)
        seen_hyp_ids.add(hid)

        linked_gap = str(h.get("gap_id") or "").strip()
        if not linked_gap or linked_gap not in seen_gap_ids:
            audit.add_defect(
                "invalid_gap_reference",
                gaps_json_path,
                f"{hid}: gap_id='{linked_gap}' does not reference a valid gap ID.",
                identifier=hid,
            )

        if not str(h.get("statement") or "").strip():
            audit.add_defect("hypothesis_missing_statement", gaps_json_path, f"{hid}: empty 'statement'.", identifier=hid)

        # Mandatory 4-part Testability Gate
        tg = h.get("testability_gate")
        if not isinstance(tg, dict):
            audit.add_defect("testability_gate_missing", gaps_json_path, f"{hid}: missing 'testability_gate' object.", identifier=hid)
        else:
            for field in REQUIRED_TESTABILITY_FIELDS:
                if not str(tg.get(field) or "").strip():
                    audit.add_defect(
                        "testability_gate_incomplete",
                        gaps_json_path,
                        f"{hid}: testability_gate missing non-empty '{field}'.",
                        identifier=hid,
                    )

        _validate_scores_and_tier(
            hid,
            h.get("scores"),
            h.get("composite_score"),
            h.get("priority_tier"),
            h.get("moonshot"),
            gaps_json_path,
            audit,
        )

    # Cross-check gap.hypothesis_ids against hypotheses list
    for hid in sorted(referenced_hyp_ids_from_gaps - seen_hyp_ids):
        audit.add_defect(
            "dangling_hypothesis_reference",
            gaps_json_path,
            f"A gap's 'hypothesis_ids' references '{hid}', which does not exist in 'hypotheses'.",
            identifier=hid,
        )

    # Also verify any DOIs / PMIDs / arXiv IDs embedded anywhere in JSON string values
    raw_text = gaps_json_path.read_text(encoding="utf-8")
    for lineno, line in enumerate(raw_text.splitlines(), 1):
        for m in DOI_REGEX.finditer(line):
            doi = normalize_doi(m.group(0))
            if doi and not corpus.has_doi(doi):
                audit.add_defect(
                    "unverified_doi_in_json",
                    gaps_json_path,
                    f"DOI '{doi}' embedded in JSON is absent from raw corpus.",
                    line=lineno,
                    identifier=doi,
                )
        for m in PMID_TEXT_REGEX.finditer(line):
            pm = m.group(1)
            if not corpus.has_pmid(pm):
                audit.add_defect(
                    "unverified_pmid_in_json",
                    gaps_json_path,
                    f"PMID '{pm}' embedded in JSON is absent from raw corpus.",
                    line=lineno,
                    identifier=f"PMID:{pm}",
                )
        for m in ARXIV_TEXT_REGEX.finditer(line):
            ax_full, _ = normalize_arxiv_id(m.group(1))
            if ax_full and not corpus.has_arxiv(ax_full):
                audit.add_defect(
                    "unverified_arxiv_in_json",
                    gaps_json_path,
                    f"arXiv ID '{ax_full}' embedded in JSON is absent from raw corpus.",
                    line=lineno,
                    identifier=f"arXiv:{ax_full}",
                )

    return data


# ---------------------------------------------------------------------------
# Stage D: Markdown <-> JSON Parity Check
# ---------------------------------------------------------------------------

def audit_markdown_json_parity(
    loaded_md: dict[Path, str],
    gaps_data: dict[str, Any],
    gaps_json_path: Path,
    audit: AuditCollector,
) -> None:
    gaps = gaps_data.get("gaps") or []
    hyps = gaps_data.get("hypotheses") or []
    if not loaded_md or not gaps:
        return

    # Find the primary gaps markdown report (the file mentioning the most GAP-XX IDs)
    best_md_path: Path | None = None
    best_hits = 0
    gap_id_set = {str(g.get("id")) for g in gaps if isinstance(g, dict) and g.get("id")}
    for mp, txt in loaded_md.items():
        hits = sum(1 for gid in gap_id_set if re.search(rf"\b{re.escape(gid)}\b", txt))
        if hits > best_hits:
            best_hits = hits
            best_md_path = mp

    if best_md_path is None or best_hits == 0:
        audit.add_defect(
            "md_json_parity_missing_report",
            gaps_json_path,
            "None of the audited Markdown reports reference the GAP IDs declared in research_gaps_hypotheses.json.",
        )
        return

    md_text = loaded_md[best_md_path]
    md_lines = md_text.splitlines()

    # Check every JSON gap appears in Markdown + verify table row & header score/tier/category parity
    for g in gaps:
        if not isinstance(g, dict):
            continue
        gid = str(g.get("id") or "")
        exp_comp = g.get("composite_score")
        exp_tier = str(g.get("priority_tier") or "").upper()
        exp_cat = str(g.get("category") or "").lower()

        if not re.search(rf"\b{re.escape(gid)}\b", md_text):
            audit.add_defect(
                "md_json_missing_gap",
                best_md_path,
                f"Gap '{gid}' present in {gaps_json_path.name} is missing from Markdown report.",
                identifier=gid,
            )
            continue

        # Inspect table rows that start with rank + gid (e.g. | #1 | `GAP-01` | ... | **95.0** | **HIGH** |)
        for lineno, ln in enumerate(md_lines, 1):
            if not ln.lstrip().startswith("|"):
                continue
            cells = [c.strip() for c in ln.strip().strip("|").split("|")]
            if len(cells) < 5:
                continue
            # Check if column 1 (or column 0) is this GAP ID (not a hypothesis row linking to it)
            c0 = cells[0].strip("*` ")
            c1 = cells[1].strip("*` ")
            if c1 == gid and not c0.startswith("HYP-"):
                # Verify category if present in row
                row_lower = ln.lower()
                if exp_cat in VALID_CATEGORIES and exp_cat not in row_lower:
                    audit.add_defect(
                        "md_json_category_mismatch",
                        best_md_path,
                        f"{gid}: Markdown table row does not contain JSON category '{exp_cat}'.",
                        line=lineno,
                        identifier=gid,
                    )
                # Extract numeric composite score from last 3 cells
                found_scores: list[float] = []
                for cell in cells[-3:]:
                    for nm in re.findall(r"\b(\d{1,3}[.,]\d)\b", cell):
                        val = _as_float(nm)
                        if val is not None and 20.0 <= val <= 100.0:
                            found_scores.append(val)
                if found_scores and exp_comp is not None:
                    if all(abs(fs - float(exp_comp)) > 0.05 for fs in found_scores):
                        audit.add_defect(
                            "md_json_score_mismatch",
                            best_md_path,
                            f"{gid}: Markdown table score {found_scores} disagrees with JSON composite_score={exp_comp}.",
                            line=lineno,
                            identifier=gid,
                        )
                # Check priority tier in last 2 cells
                tail_upper = " ".join(cells[-2:]).upper()
                tier_hits = re.findall(r"\b(HIGH|MEDIUM|LOW)\b", tail_upper)
                if tier_hits and exp_tier and exp_tier not in tier_hits:
                    audit.add_defect(
                        "md_json_tier_mismatch",
                        best_md_path,
                        f"{gid}: Markdown table tier {tier_hits} disagrees with JSON priority_tier='{exp_tier}'.",
                        line=lineno,
                        identifier=gid,
                    )

            # Check explicit inline header metadata line: - **Category:** `...` | ... | **Composite:** `95.0/100` | **Tier:** `HIGH`
            if f"Composite" in ln and f"/100" in ln:
                pass  # checked below via block scan

        # Check explicit Composite: X/100 on lines immediately following `### Rank ... GAP-XX`
        hdr_pat = re.compile(rf"^###\s+[^\n]*\b{re.escape(gid)}\b", re.M)
        for hm in hdr_pat.finditer(md_text):
            start_line = md_text[: hm.start()].count("\n") + 1
            snippet_lines = md_lines[start_line : min(len(md_lines), start_line + 4)]
            for offset, sln in enumerate(snippet_lines, 1):
                if re.match(r"^(?:#{1,6}\s+|---+$)", sln.strip()):
                    break
                cm = re.search(r"(\d{1,3}[.,]\d)\s*/\s*100", sln)
                if cm and exp_comp is not None:
                    got_sc = _as_float(cm.group(1))
                    if got_sc is not None and abs(got_sc - float(exp_comp)) > 0.05:
                        audit.add_defect(
                            "md_json_score_mismatch",
                            best_md_path,
                            f"{gid}: Markdown blueprint header score {got_sc}/100 disagrees with JSON composite_score={exp_comp}.",
                            line=start_line + offset,
                            identifier=gid,
                        )

    # Check every JSON hypothesis appears in Markdown + verify table row & inline score parity
    hyp_id_set = {str(h.get("id")) for h in hyps if isinstance(h, dict) and h.get("id")}
    for h in hyps:
        if not isinstance(h, dict):
            continue
        hid = str(h.get("id") or "")
        exp_gap = str(h.get("gap_id") or "")
        exp_comp = h.get("composite_score")
        exp_tier = str(h.get("priority_tier") or "").upper()

        if not re.search(rf"\b{re.escape(hid)}\b", md_text):
            audit.add_defect(
                "md_json_missing_hypothesis",
                best_md_path,
                f"Hypothesis '{hid}' present in {gaps_json_path.name} is missing from Markdown report.",
                identifier=hid,
            )
            continue

        for lineno, ln in enumerate(md_lines, 1):
            if not re.search(rf"\b{re.escape(hid)}\b", ln):
                continue
            # Table row containing HYP-XX in col 0 or col 1
            if ln.lstrip().startswith("|"):
                cells = [c.strip() for c in ln.strip().strip("|").split("|")]
                if len(cells) >= 4 and hid in (cells[0].strip("*` "), cells[1].strip("*` ")):
                    if exp_gap and exp_gap not in ln:
                        audit.add_defect(
                            "md_json_gap_link_mismatch",
                            best_md_path,
                            f"{hid}: Markdown table row missing linked gap '{exp_gap}'.",
                            line=lineno,
                            identifier=hid,
                        )
                    found_scores: list[float] = []
                    for cell in cells[-2:]:
                        for nm in re.findall(r"\b(\d{1,3}[.,]\d)\b", cell):
                            val = _as_float(nm)
                            if val is not None and 20.0 <= val <= 100.0:
                                found_scores.append(val)
                    if found_scores and exp_comp is not None:
                        if all(abs(fs - float(exp_comp)) > 0.05 for fs in found_scores):
                            audit.add_defect(
                                "md_json_score_mismatch",
                                best_md_path,
                                f"{hid}: Markdown table score {found_scores} disagrees with JSON composite_score={exp_comp}.",
                                line=lineno,
                                identifier=hid,
                            )
                    tail_upper = " ".join(cells[-2:]).upper()
                    tier_hits = re.findall(r"\b(HIGH|MEDIUM|LOW)\b", tail_upper)
                    if tier_hits and exp_tier and exp_tier not in tier_hits:
                        audit.add_defect(
                            "md_json_tier_mismatch",
                            best_md_path,
                            f"{hid}: Markdown table tier {tier_hits} disagrees with JSON priority_tier='{exp_tier}'.",
                            line=lineno,
                            identifier=hid,
                        )
            else:
                # Inline hypothesis header bullet with explicit score (e.g. "92.0/100" or "-> 92.0 -> HIGH")
                cm = re.search(r"(\d{1,3}[.,]\d)\s*(?:/\s*100|\s*→\s*(?:HIGH|MEDIUM|LOW)|\s*->\s*(?:HIGH|MEDIUM|LOW))", ln, re.I)
                if cm and exp_comp is not None:
                    got_sc = _as_float(cm.group(1))
                    if got_sc is not None and abs(got_sc - float(exp_comp)) > 0.05:
                        audit.add_defect(
                            "md_json_score_mismatch",
                            best_md_path,
                            f"{hid}: Inline Markdown score {got_sc} disagrees with JSON composite_score={exp_comp}.",
                            line=lineno,
                            identifier=hid,
                        )

    # Reverse check: flag any GAP-XX or HYP-XX defined in Markdown that is missing from JSON
    md_defined_gaps = set(re.findall(r"\b(GAP-\d{2})\b", md_text))
    for extra_g in sorted(md_defined_gaps - gap_id_set):
        audit.add_defect(
            "md_extra_gap_not_in_json",
            best_md_path,
            f"Markdown report references '{extra_g}' which is absent from {gaps_json_path.name}.",
            identifier=extra_g,
        )
    md_defined_hyps = set(re.findall(r"\b(HYP-\d{2}[a-z]?)\b", md_text))
    for extra_h in sorted(md_defined_hyps - hyp_id_set):
        audit.add_defect(
            "md_extra_hypothesis_not_in_json",
            best_md_path,
            f"Markdown report references '{extra_h}' which is absent from {gaps_json_path.name}.",
            identifier=extra_h,
        )


# ---------------------------------------------------------------------------
# Stage E: VOSviewer Exports & Interactive HTML Schema Validation
# ---------------------------------------------------------------------------

def audit_vosviewer_dir(
    vos_dir: Path,
    corpus: CorpusIndex,
    audit: AuditCollector,
) -> None:
    if not vos_dir.exists() or not vos_dir.is_dir():
        audit.add_defect("vosviewer_dir_missing", vos_dir, f"VOSviewer directory not found: {vos_dir}")
        return

    # 1. vosviewer_network.json
    net_json_path = vos_dir / "vosviewer_network.json"
    items_by_id: dict[int, dict[str, Any]] = {}
    json_edges: set[tuple[int, int]] = set()
    json_clusters: set[int] = set()

    if not net_json_path.exists():
        audit.add_defect("vosviewer_file_missing", net_json_path, "Missing vosviewer_network.json.")
    else:
        audit.stats["vosviewer_files_checked"] += 1
        try:
            vnet = json.loads(net_json_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            audit.add_defect("vosviewer_invalid_json", net_json_path, f"Invalid JSON: {exc}")
            vnet = None

        if isinstance(vnet, dict):
            net = vnet.get("network")
            if not isinstance(net, dict):
                audit.add_defect("vosviewer_schema", net_json_path, "Missing top-level 'network' object.")
            else:
                items = net.get("items")
                links = net.get("links")
                if not isinstance(items, list) or not items:
                    audit.add_defect("vosviewer_schema", net_json_path, "'network.items' must be a non-empty list.")
                    items = []
                if not isinstance(links, list):
                    audit.add_defect("vosviewer_schema", net_json_path, "'network.links' must be a list.")
                    links = []

                seen_labels: set[str] = set()
                for idx, it in enumerate(items):
                    if not isinstance(it, dict):
                        audit.add_defect("vosviewer_schema", net_json_path, f"Item #{idx} is not an object.")
                        continue
                    iid = it.get("id")
                    if not isinstance(iid, int) or isinstance(iid, bool):
                        audit.add_defect("vosviewer_schema", net_json_path, f"Item #{idx} has non-integer id={iid!r}.")
                        continue
                    if iid in items_by_id:
                        audit.add_defect("vosviewer_duplicate_id", net_json_path, f"Duplicate item id={iid}.", identifier=str(iid))
                    items_by_id[iid] = it

                    lbl = str(it.get("label") or "").strip()
                    if not lbl:
                        audit.add_defect("vosviewer_schema", net_json_path, f"Item id={iid} has empty label.")
                    elif lbl in seen_labels:
                        audit.add_warning("vosviewer_duplicate_label", net_json_path, f"Duplicate item label '{lbl}'.", identifier=lbl)
                    seen_labels.add(lbl)

                    for coord in ("x", "y"):
                        cv = it.get(coord)
                        if not isinstance(cv, (int, float)) or isinstance(cv, bool) or not math.isfinite(cv):
                            audit.add_defect("vosviewer_schema", net_json_path, f"Item id={iid} has invalid numeric '{coord}'={cv!r}.")

                    cl = it.get("cluster")
                    if not isinstance(cl, int) or isinstance(cl, bool) or cl < 1:
                        audit.add_defect("vosviewer_schema", net_json_path, f"Item id={iid} has invalid cluster={cl!r}.")
                    else:
                        json_clusters.add(cl)

                    weights = it.get("weights")
                    if not isinstance(weights, dict) or not all(
                        k in weights and isinstance(weights[k], (int, float)) and math.isfinite(weights[k])
                        for k in ("Links", "Total link strength", "Occurrences")
                    ):
                        audit.add_defect(
                            "vosviewer_schema",
                            net_json_path,
                            f"Item id={iid} missing required numeric weights (Links, Total link strength, Occurrences).",
                            identifier=str(iid),
                        )

                    scores = it.get("scores")
                    if not isinstance(scores, dict) or not all(
                        k in scores and isinstance(scores[k], (int, float)) and math.isfinite(scores[k])
                        for k in ("Avg. pub. year", "Avg. citations", "Avg. norm. citations")
                    ):
                        audit.add_defect(
                            "vosviewer_schema",
                            net_json_path,
                            f"Item id={iid} missing required numeric scores (Avg. pub. year, Avg. citations, Avg. norm. citations).",
                            identifier=str(iid),
                        )

                deg_calc: Counter[int] = Counter()
                tls_calc: defaultdict[int, float] = defaultdict(float)
                for lidx, lk in enumerate(links):
                    if not isinstance(lk, dict):
                        audit.add_defect("vosviewer_schema", net_json_path, f"Link #{lidx} is not an object.")
                        continue
                    s, t, st = lk.get("source_id"), lk.get("target_id"), lk.get("strength")
                    if s not in items_by_id or t not in items_by_id:
                        audit.add_defect("vosviewer_bad_link", net_json_path, f"Link #{lidx} references missing item ID ({s} -> {t}).")
                        continue
                    if s == t:
                        audit.add_defect("vosviewer_self_loop", net_json_path, f"Link #{lidx} is a self-loop on id={s}.")
                        continue
                    if not isinstance(st, (int, float)) or isinstance(st, bool) or not math.isfinite(st) or st <= 0:
                        audit.add_defect("vosviewer_bad_link", net_json_path, f"Link #{lidx} ({s}-{t}) has non-positive/non-numeric strength={st!r}.")
                        continue
                    pair = (min(s, t), max(s, t))
                    if pair in json_edges:
                        audit.add_defect("vosviewer_duplicate_link", net_json_path, f"Duplicate undirected link between {pair[0]} and {pair[1]}.")
                        continue
                    json_edges.add(pair)
                    deg_calc[s] += 1
                    deg_calc[t] += 1
                    tls_calc[s] += float(st)
                    tls_calc[t] += float(st)

                # Verify weights["Links"] and weights["Total link strength"] match links array
                for iid, it in items_by_id.items():
                    w = it.get("weights") or {}
                    if isinstance(w.get("Links"), (int, float)) and int(w["Links"]) != deg_calc[iid]:
                        audit.add_defect(
                            "vosviewer_weight_mismatch",
                            net_json_path,
                            f"Item id={iid} ('{it.get('label')}') weights.Links={w['Links']} != computed degree {deg_calc[iid]}.",
                            identifier=str(iid),
                        )
                    if isinstance(w.get("Total link strength"), (int, float)) and abs(float(w["Total link strength"]) - tls_calc[iid]) > 0.05:
                        audit.add_defect(
                            "vosviewer_weight_mismatch",
                            net_json_path,
                            f"Item id={iid} ('{it.get('label')}') weights.Total link strength={w['Total link strength']} != computed {tls_calc[iid]:.3f}.",
                            identifier=str(iid),
                        )

            if not isinstance(vnet.get("config"), dict):
                audit.add_defect("vosviewer_schema", net_json_path, "Missing top-level 'config' object.")

    # 2. vosviewer_map.txt
    map_path = vos_dir / "vosviewer_map.txt"
    if not map_path.exists():
        audit.add_defect("vosviewer_file_missing", map_path, "Missing vosviewer_map.txt.")
    else:
        audit.stats["vosviewer_files_checked"] += 1
        lines = map_path.read_text(encoding="utf-8").splitlines()
        if len(lines) < 2:
            audit.add_defect("vosviewer_map_empty", map_path, "vosviewer_map.txt has no data rows.")
        else:
            header = lines[0].split("\t")
            col_idx = {h: i for i, h in enumerate(header)}
            missing_cols = [c for c in REQUIRED_VOS_MAP_COLS if c not in col_idx]
            if missing_cols:
                audit.add_defect("vosviewer_map_header", map_path, f"Missing required map columns: {missing_cols}", line=1)
            else:
                map_ids: set[int] = set()
                for lineno, ln in enumerate(lines[1:], 2):
                    parts = ln.split("\t")
                    if len(parts) != len(header):
                        audit.add_defect(
                            "vosviewer_map_columns",
                            map_path,
                            f"Row has {len(parts)} tab-separated columns, expected {len(header)}.",
                            line=lineno,
                        )
                        continue
                    try:
                        mid = int(parts[col_idx["id"]])
                        mx = float(parts[col_idx["x"]])
                        my = float(parts[col_idx["y"]])
                        mcl = int(parts[col_idx["cluster"]])
                    except ValueError as exc:
                        audit.add_defect("vosviewer_map_parse", map_path, f"Non-numeric field: {exc}", line=lineno)
                        continue
                    map_ids.add(mid)
                    if mid in items_by_id:
                        it = items_by_id[mid]
                        if (
                            parts[col_idx["label"]] != it.get("label")
                            or mcl != it.get("cluster")
                            or abs(mx - float(it["x"])) > 1e-3
                            or abs(my - float(it["y"])) > 1e-3
                        ):
                            audit.add_defect(
                                "vosviewer_map_json_mismatch",
                                map_path,
                                f"Item id={mid} values disagree with vosviewer_network.json.",
                                line=lineno,
                                identifier=str(mid),
                            )
                if items_by_id and map_ids != set(items_by_id.keys()):
                    audit.add_defect(
                        "vosviewer_map_id_parity",
                        map_path,
                        f"Map IDs ({len(map_ids)}) do not match vosviewer_network.json IDs ({len(items_by_id)}).",
                    )

    # 3. vosviewer_network.txt
    net_txt_path = vos_dir / "vosviewer_network.txt"
    if not net_txt_path.exists():
        audit.add_defect("vosviewer_file_missing", net_txt_path, "Missing vosviewer_network.txt.")
    else:
        audit.stats["vosviewer_files_checked"] += 1
        txt_edges: set[tuple[int, int]] = set()
        for lineno, ln in enumerate(net_txt_path.read_text(encoding="utf-8").splitlines(), 1):
            if not ln.strip():
                continue
            parts = ln.split("\t")
            if len(parts) != 3:
                audit.add_defect("vosviewer_network_format", net_txt_path, f"Expected 3 tab-separated fields, got {len(parts)}.", line=lineno)
                continue
            try:
                u, v, st = int(parts[0]), int(parts[1]), float(parts[2])
            except ValueError as exc:
                audit.add_defect("vosviewer_network_parse", net_txt_path, f"Invalid edge value: {exc}", line=lineno)
                continue
            if items_by_id and (u not in items_by_id or v not in items_by_id):
                audit.add_defect("vosviewer_network_bad_id", net_txt_path, f"Edge ({u}, {v}) references unknown item ID.", line=lineno)
            if st <= 0 or not math.isfinite(st):
                audit.add_defect("vosviewer_network_bad_strength", net_txt_path, f"Non-positive edge strength {st}.", line=lineno)
            txt_edges.add((min(u, v), max(u, v)))
        if json_edges and txt_edges != json_edges:
            audit.add_defect(
                "vosviewer_network_edge_parity",
                net_txt_path,
                f"Edge set in vosviewer_network.txt ({len(txt_edges)}) does not match vosviewer_network.json ({len(json_edges)}).",
            )

    # 4. bibliographic_export.csv
    csv_path = vos_dir / "bibliographic_export.csv"
    csv_row_count: int | None = None
    if not csv_path.exists():
        audit.add_defect("vosviewer_file_missing", csv_path, "Missing bibliographic_export.csv.")
    else:
        audit.stats["vosviewer_files_checked"] += 1
        try:
            with csv_path.open("r", encoding="utf-8-sig", newline="") as fh:
                reader = csv.reader(fh)
                header = next(reader, None)
                if not header:
                    audit.add_defect("vosviewer_csv_empty", csv_path, "bibliographic_export.csv is empty.")
                else:
                    missing_cols = [c for c in REQUIRED_SCOPUS_CSV_COLS if c not in header]
                    if missing_cols:
                        audit.add_defect("vosviewer_csv_header", csv_path, f"Missing Scopus-compatible CSV headers: {missing_cols}", line=1)
                    rows = list(reader)
                    csv_row_count = len(rows)
                    bad_rows = [i + 2 for i, r in enumerate(rows) if len(r) != len(header)]
                    if bad_rows:
                        audit.add_defect(
                            "vosviewer_csv_escaping",
                            csv_path,
                            f"{len(bad_rows)} CSV rows have mismatched column counts (first at line {bad_rows[0]}).",
                            line=bad_rows[0],
                        )
                    if csv_row_count == 0:
                        audit.add_defect("vosviewer_csv_empty", csv_path, "bibliographic_export.csv contains 0 data rows.")
        except (OSError, csv.Error) as exc:
            audit.add_defect("vosviewer_csv_invalid", csv_path, f"CSV parse failure: {exc}")

    # 5. bibliographic_export.ris
    ris_path = vos_dir / "bibliographic_export.ris"
    if not ris_path.exists():
        audit.add_defect("vosviewer_file_missing", ris_path, "Missing bibliographic_export.ris.")
    else:
        audit.stats["vosviewer_files_checked"] += 1
        ris_text = ris_path.read_text(encoding="utf-8")
        ty_count = len(re.findall(r"^TY  - ", ris_text, re.M))
        er_count = len(re.findall(r"^ER  -\s*$", ris_text, re.M))
        if ty_count == 0 or ty_count != er_count:
            audit.add_defect(
                "vosviewer_ris_framing",
                ris_path,
                f"RIS record framing mismatch: TY count={ty_count}, ER count={er_count}.",
            )
        if csv_row_count is not None and ty_count != csv_row_count:
            audit.add_defect(
                "vosviewer_ris_csv_parity",
                ris_path,
                f"RIS record count ({ty_count}) disagrees with CSV row count ({csv_row_count}).",
            )
        for lineno, ln in enumerate(ris_text.splitlines(), 1):
            if not ln.strip():
                continue
            if not re.match(r"^[A-Z0-9]{2}  - ", ln) and ln.strip() != "ER  -":
                audit.add_defect(
                    "vosviewer_ris_syntax",
                    ris_path,
                    f"Malformed RIS tag line: {ln[:70]!r}",
                    line=lineno,
                )
                break  # Report first malformed line cleanly

    # 6. interactive_vosviewer.html (offline self-contained check)
    html_path = vos_dir / "interactive_vosviewer.html"
    if not html_path.exists():
        audit.add_defect("vosviewer_file_missing", html_path, "Missing interactive_vosviewer.html.")
    else:
        audit.stats["vosviewer_files_checked"] += 1
        html_text = html_path.read_text(encoding="utf-8")
        lower_html = html_text.lower()
        for req_tag in ("<!doctype html>", "<html", "</html>", "<script", "</script>"):
            if req_tag not in lower_html:
                audit.add_defect("vosviewer_html_malformed", html_path, f"Missing required HTML structure tag: {req_tag}")
        if "<canvas" not in lower_html and "<svg" not in lower_html:
            audit.add_defect("vosviewer_html_malformed", html_path, "HTML explorer has neither <canvas> nor <svg> rendering element.")
        # Disallow external CDN scripts/stylesheets (must render 100% offline)
        cdn_scripts = re.findall(r"<script[^>]+src=[\"'](https?://[^\"']+)[\"']", html_text, re.I)
        cdn_links = re.findall(r"<link[^>]+href=[\"'](https?://[^\"']+)[\"']", html_text, re.I)
        for url in cdn_scripts + cdn_links:
            audit.add_defect(
                "vosviewer_html_external_cdn",
                html_path,
                f"External CDN dependency breaks offline rendering requirement: {url}",
                identifier=url,
            )
        # Check for invalid bare NaN / Infinity inside embedded JS/JSON
        for lineno, ln in enumerate(html_text.splitlines(), 1):
            if re.search(r":\s*(?:NaN|Infinity|-Infinity)\b", ln):
                audit.add_defect(
                    "vosviewer_html_nan_literal",
                    html_path,
                    "Embedded JS/JSON contains bare NaN or Infinity literal.",
                    line=lineno,
                )
                break
        # Check DOM element IDs referenced by static document.getElementById('...')
        html_ids = set(re.findall(r'\bid=["\']([^"\']+)["\']', html_text))
        js_ids = set(re.findall(r"getElementById\(\s*['\"]([A-Za-z0-9_\-]+)['\"]\s*\)", html_text))
        missing_dom = sorted(js_ids - html_ids)
        if missing_dom:
            audit.add_defect(
                "vosviewer_html_missing_dom_id",
                html_path,
                f"JavaScript references undefined DOM element IDs: {missing_dom}",
            )

    # 7. cluster_analysis.json
    ca_path = vos_dir / "cluster_analysis.json"
    if not ca_path.exists():
        audit.add_defect("vosviewer_file_missing", ca_path, "Missing cluster_analysis.json.")
    else:
        audit.stats["vosviewer_files_checked"] += 1
        try:
            ca = json.loads(ca_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            audit.add_defect("vosviewer_invalid_json", ca_path, f"Invalid JSON in cluster_analysis.json: {exc}")
            ca = None
        if isinstance(ca, dict):
            clusters = ca.get("clusters")
            if not isinstance(clusters, list) or not clusters:
                audit.add_defect("vosviewer_cluster_schema", ca_path, "cluster_analysis.json missing non-empty 'clusters' list.")
            elif json_clusters and len(clusters) != len(json_clusters):
                audit.add_defect(
                    "vosviewer_cluster_count_mismatch",
                    ca_path,
                    f"cluster_analysis.json has {len(clusters)} clusters vs {len(json_clusters)} in vosviewer_network.json.",
                )
            # Verify any DOI referenced in cluster_analysis.json exists in corpus
            ca_text = ca_path.read_text(encoding="utf-8")
            for lineno, ln in enumerate(ca_text.splitlines(), 1):
                for m in DOI_REGEX.finditer(ln):
                    doi = normalize_doi(m.group(0))
                    if doi and not corpus.has_doi(doi):
                        audit.add_defect(
                            "unverified_doi_in_cluster_analysis",
                            ca_path,
                            f"DOI '{doi}' in cluster_analysis.json not found in raw corpus.",
                            line=lineno,
                            identifier=doi,
                        )


# ---------------------------------------------------------------------------
# Built-In Self-Test (Valid Pass + Deliberate Fake-DOI & Bad-Math Rejection)
# ---------------------------------------------------------------------------

def run_selftest(output_path: Path | None = None) -> int:
    """
    Verify rd_verify.py end-to-end on synthetic domain-agnostic fixtures:
      Case 1: Clean corpus + report + JSON + VOSviewer dir -> MUST return 0 (0 defects).
      Case 2: Injected fake DOI, fake PMID, fake arXiv ID, bad composite math,
              violated LOW priority veto (F=2 marked HIGH), and MD<->JSON mismatch
              -> MUST return 1 and catch ALL 6 injected defect classes.
    """
    with tempfile.TemporaryDirectory(prefix="rd_verify_selftest_") as tmp:
        root = Path(tmp)
        corpus_path = root / "corpus_raw.json"
        reports_dir = root / "reports"
        vos_dir = root / "vosviewer"
        reports_dir.mkdir()
        vos_dir.mkdir()

        # Synthetic domain-agnostic corpus (environmental science / urban climate)
        corpus_payload = {
            "metadata": {"generated_at": "2026-01-01T00:00:00Z", "source": "openalex", "total_works": 2},
            "works": [
                {
                    "id": "https://openalex.org/W1000000001",
                    "doi": "10.1016/j.ufug.2024.128001",
                    "pmid": "38111111",
                    "pmcid": "PMC10900001",
                    "arxiv_id": None,
                    "title": "Urban green infrastructure cooling performance across climate zones",
                    "publication_year": 2024,
                    "cited_by_count": 32,
                    "authors": ["A. Researcher", "B. Scientist"],
                    "journal": "Urban Forestry & Urban Greening",
                    "abstract": "Synthetic test record 1.",
                },
                {
                    "id": "https://openalex.org/W1000000002",
                    "doi": "10.1016/s0140-6736(23)00001-2",
                    "pmid": None,
                    "pmcid": None,
                    "arxiv_id": "2402.01234v1",
                    "title": "Satellite-based surface urban heat island modeling",
                    "publication_year": 2023,
                    "cited_by_count": 19,
                    "authors": ["C. Analyst"],
                    "journal": "Remote Sensing Letters",
                    "abstract": "Synthetic test record 2.",
                },
            ],
        }
        _write_json(corpus_path, corpus_payload)

        # Clean research_gaps_hypotheses.json
        gaps_path = reports_dir / "research_gaps_hypotheses.json"
        clean_gaps = {
            "metadata": {
                "topic": "Urban Heat Island and Green Infrastructure",
                "generated_at": "2026-01-01T00:00:00Z",
                "corpus_size": 2,
                "scoring_formula": "20 * (0.25*I + 0.20*F + 0.25*Imp + 0.15*C + 0.15*S)",
                "weights": CANONICAL_WEIGHTS,
            },
            "gaps": [
                {
                    "rank": 1,
                    "id": "GAP-01",
                    "title": "Longitudinal causal evaluation of green corridors on nocturnal heat stress",
                    "category": "methodological",
                    "severity": "high",
                    "scores": {
                        "innovation": 5,
                        "feasibility": 4,
                        "impact": 5,
                        "citation_potential": 5,
                        "evidence_scarcity": 4,
                    },
                    "composite_score": 93.0,
                    "priority_tier": "HIGH",
                    "evidence_ids": ["10.1016/j.ufug.2024.128001", "PMID:38111111", "arXiv:2402.01234"],
                    "hypothesis_ids": ["HYP-01a"],
                },
                {
                    "rank": 2,
                    "id": "GAP-02",
                    "title": "City-wide sensor-coupled digital twin intervention trial",
                    "category": "application",
                    "severity": "medium",
                    "scores": {
                        "innovation": 4,
                        "feasibility": 2,
                        "impact": 4,
                        "citation_potential": 4,
                        "evidence_scarcity": 5,
                    },
                    "composite_score": 75.0,
                    "priority_tier": "LOW",
                    "moonshot": True,
                    "evidence_ids": ["10.1016/s0140-6736(23)00001-2"],
                    "hypothesis_ids": ["HYP-02a"],
                },
            ],
            "hypotheses": [
                {
                    "id": "HYP-01a",
                    "gap_id": "GAP-01",
                    "statement": "Connected green corridors reduce nocturnal LST by >=1.5 C versus isolated parks.",
                    "testability_gate": {
                        "independent_variable": "Green corridor connectivity index across districts",
                        "dependent_variable": "Nocturnal land surface temperature (MODIS/ECOSTRESS)",
                        "falsification_condition": "DiD ATT < 0.5 C or 95% CI spans zero",
                        "verification_method": "Staggered DiD over 10-year satellite time series",
                    },
                    "scores": {
                        "innovation": 5,
                        "feasibility": 4,
                        "impact": 5,
                        "citation_potential": 4,
                        "evidence_scarcity": 4,
                    },
                    "composite_score": 90.0,
                    "priority_tier": "HIGH",
                },
                {
                    "id": "HYP-02a",
                    "gap_id": "GAP-02",
                    "statement": "Real-time microclimate twins lower peak heat exposure during heatwaves.",
                    "testability_gate": {
                        "independent_variable": "Deployment of municipal sensor-coupled digital twin",
                        "dependent_variable": "Peak pedestrian WBGT exposure",
                        "falsification_condition": "No significant reduction (p >= 0.05)",
                        "verification_method": "Multi-city stepped-wedge trial",
                    },
                    "scores": {
                        "innovation": 4,
                        "feasibility": 2,
                        "impact": 4,
                        "citation_potential": 4,
                        "evidence_scarcity": 5,
                    },
                    "composite_score": 75.0,
                    "priority_tier": "LOW",
                    "moonshot": True,
                },
            ],
        }
        _write_json(gaps_path, clean_gaps)

        # Clean Markdown report matching JSON 1:1
        clean_md = (
            "# Top 2 Ranked Research Gaps\n\n"
            "| Rank | Gap ID | Research Gap Title | Category | Severity | I / F / Imp | C / S | Composite | Priority Tier |\n"
            "| :---: | :---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: |\n"
            "| #1 | `GAP-01` | Longitudinal causal evaluation | `methodological` | `high` | 5 / 4 / 5 | 5 / 4 | **93.0** | **HIGH** |\n"
            "| #2 | `GAP-02` | Sensor digital twin trial | `application` | `medium` | 4 / 2 / 4 | 4 / 5 | **75.0** | **LOW (Moonshot)** |\n\n"
            "Verified evidence: [Researcher, 2024](https://doi.org/10.1016/j.ufug.2024.128001) ([PMID:38111111](https://pubmed.ncbi.nlm.nih.gov/38111111/)), "
            "[Analyst, 2023](https://doi.org/10.1016/s0140-6736(23)00001-2), arXiv:2402.01234.\n\n"
            "### Rank #1 — `GAP-01`: Longitudinal causal evaluation\n"
            "- **Category:** `methodological` | **Composite:** `93.0/100` | **Tier:** `HIGH`\n\n"
            "### Rank #2 — `GAP-02`: Sensor digital twin trial\n"
            "- **Category:** `application` | **Composite:** `75.0/100` | **Tier:** `LOW`\n\n"
            "| Hyp ID | Linked Gap | Statement | I / F / Imp / C / S | Composite | Tier |\n"
            "| :---: | :---: | :--- | :---: | :---: | :---: |\n"
            "| `HYP-01a` | `GAP-01` | Green corridors cool LST | 5 / 4 / 5 / 4 / 4 | **90.0** | **HIGH** |\n"
            "| `HYP-02a` | `GAP-02` | Digital twin lowers WBGT | 4 / 2 / 4 / 4 / 5 | **75.0** | **LOW** |\n"
        )
        clean_md_path = reports_dir / "02_top2_research_gaps.md"
        clean_md_path.write_text(clean_md, encoding="utf-8")

        # Clean minimal VOSviewer fixtures
        vos_net = {
            "network": {
                "items": [
                    {
                        "id": 1, "label": "urban heat island", "x": -0.5, "y": 0.2, "cluster": 1,
                        "weights": {"Links": 1, "Total link strength": 2, "Occurrences": 2},
                        "scores": {"Avg. pub. year": 2023.5, "Avg. citations": 25.5, "Avg. norm. citations": 1.1},
                    },
                    {
                        "id": 2, "label": "green infrastructure", "x": 0.5, "y": -0.2, "cluster": 2,
                        "weights": {"Links": 1, "Total link strength": 2, "Occurrences": 2},
                        "scores": {"Avg. pub. year": 2024.0, "Avg. citations": 32.0, "Avg. norm. citations": 1.3},
                    },
                ],
                "links": [{"source_id": 1, "target_id": 2, "strength": 2}],
            },
            "config": {"terminology": {"item": "keyword", "items": "keywords"}},
        }
        _write_json(vos_dir / "vosviewer_network.json", vos_net)
        (vos_dir / "vosviewer_map.txt").write_text(
            "\t".join(REQUIRED_VOS_MAP_COLS) + "\n"
            "1\turban heat island\t-0.5\t0.2\t1\t1\t2\t2\t2023.5\t25.5\t1.1\n"
            "2\tgreen infrastructure\t0.5\t-0.2\t2\t1\t2\t2\t2024.0\t32.0\t1.3\n",
            encoding="utf-8",
        )
        (vos_dir / "vosviewer_network.txt").write_text("1\t2\t2\n", encoding="utf-8")
        with (vos_dir / "bibliographic_export.csv").open("w", encoding="utf-8", newline="") as fh:
            w = csv.writer(fh)
            w.writerow(REQUIRED_SCOPUS_CSV_COLS)
            w.writerow(["A. Researcher", "Urban green infrastructure", "2024", "UFUG", "32", "10.1016/j.ufug.2024.128001", "Abs", "k1", "i1", "Article"])
            w.writerow(["C. Analyst", "Satellite heat island", "2023", "RSL", "19", "10.1016/s0140-6736(23)00001-2", "Abs", "k2", "i2", "Article"])
        (vos_dir / "bibliographic_export.ris").write_text(
            "TY  - JOUR\nTI  - Urban green infrastructure\nDO  - 10.1016/j.ufug.2024.128001\nER  -\n\n"
            "TY  - JOUR\nTI  - Satellite heat island\nDO  - 10.1016/s0140-6736(23)00001-2\nER  -\n",
            encoding="utf-8",
        )
        (vos_dir / "interactive_vosviewer.html").write_text(
            "<!DOCTYPE html><html><body><canvas id='vosCanvas'></canvas>"
            "<script>const c = document.getElementById('vosCanvas');</script></body></html>",
            encoding="utf-8",
        )
        _write_json(
            vos_dir / "cluster_analysis.json",
            {
                "clusters": [{"cluster_id": 1, "size": 1}, {"cluster_id": 2, "size": 1}],
                "structural_holes": [],
                "sample_dois": ["10.1016/j.ufug.2024.128001"],
            },
        )

        # Case 1: Clean run must PASS (exit 0)
        ns_clean = argparse.Namespace(
            corpus=[str(corpus_path)],
            reports_dir=str(reports_dir),
            report_file=None,
            gaps_json=str(gaps_path),
            vosviewer_dir=str(vos_dir),
            output=str(root / "audit_clean.json"),
            strict=True,
            selftest=False,
        )
        rc_clean = run(ns_clean, quiet=True)
        clean_res = json.loads((root / "audit_clean.json").read_text(encoding="utf-8"))

        # Case 2: Poisoned run with fake DOI, fake PMID, fake arXiv, bad composite, bad tier, MD mismatch -> MUST FAIL (exit 1)
        poison_md = clean_md + (
            "\nHallucinated refs: 10.9999/fake.hallucination.2026, PMID:99999999, arXiv:2501.99999.\n"
        )
        poison_md = poison_md.replace("**90.0**", "**99.0**")  # MD<->JSON mismatch on HYP-01a
        clean_md_path.write_text(poison_md, encoding="utf-8")

        poison_gaps = json.loads(json.dumps(clean_gaps))
        poison_gaps["gaps"][0]["composite_score"] = 88.0  # Wrong arithmetic (should be 93.0)
        poison_gaps["gaps"][1]["priority_tier"] = "HIGH"  # Violates F=2 LOW veto
        _write_json(gaps_path, poison_gaps)

        ns_poison = argparse.Namespace(
            corpus=[str(corpus_path)],
            reports_dir=str(reports_dir),
            report_file=None,
            gaps_json=str(gaps_path),
            vosviewer_dir=str(vos_dir),
            output=str(root / "audit_poison.json"),
            strict=True,
            selftest=False,
        )
        rc_poison = run(ns_poison, quiet=True)
        poison_res = json.loads((root / "audit_poison.json").read_text(encoding="utf-8"))
        caught_cats = {d["category"] for d in poison_res["defects"]}

        expected_cats = {
            "unverified_doi",
            "unverified_pmid",
            "unverified_arxiv_id",
            "rubric_composite_mismatch",
            "rubric_tier_mismatch",
            "md_json_score_mismatch",
        }
        missing_cats = sorted(expected_cats - caught_cats)
        ok = (rc_clean == 0) and (len(clean_res["defects"]) == 0) and (rc_poison == 1) and (not missing_cats)

        summary = {
            "selftest_passed": ok,
            "clean_case": {"exit_code": rc_clean, "defects": len(clean_res["defects"])},
            "poisoned_case": {
                "exit_code": rc_poison,
                "defects_caught": len(poison_res["defects"]),
                "expected_categories": sorted(expected_cats),
                "caught_categories": sorted(caught_cats),
                "missing_categories": missing_cats,
            },
        }
        if output_path is not None:
            _write_json(output_path, summary)
        if ok:
            print(
                f"[verify:selftest] PASS — clean_case=0 defects (exit 0); "
                f"poisoned_case caught {len(poison_res['defects'])} defects across all {len(expected_cats)} injected classes (exit 1)."
            )
            return 0
        print(
            f"[verify:selftest] FAIL — clean_rc={rc_clean} (defects={len(clean_res['defects'])}), "
            f"poison_rc={rc_poison}, missing_categories={missing_cats}",
            file=sys.stderr,
        )
        return 1


# ---------------------------------------------------------------------------
# Main Entrypoint (`run(args)` for research_discovery.py dispatcher)
# ---------------------------------------------------------------------------

def _collect_paths(raw_val: Any) -> list[Path]:
    if not raw_val:
        return []
    if isinstance(raw_val, (str, Path)):
        return [Path(raw_val)]
    out: list[Path] = []
    for item in raw_val:
        if isinstance(item, (list, tuple)):
            out.extend(Path(x) for x in item)
        elif item:
            out.append(Path(item))
    return out


def run(args: argparse.Namespace, quiet: bool = False) -> int:
    """Execute strict verification audit and write structured JSON report to args.output."""
    if getattr(args, "selftest", False):
        out_p = Path(args.output) if getattr(args, "output", None) else None
        return run_selftest(out_p)

    corpus_paths = _collect_paths(getattr(args, "corpus", None))
    if not corpus_paths:
        print("[verify] ERROR: --corpus requires at least one corpus JSON file.", file=sys.stderr)
        return 1

    output_arg = getattr(args, "output", None)
    if not output_arg:
        print("[verify] ERROR: --output path is required.", file=sys.stderr)
        return 1
    output_path = Path(output_arg)

    reports_dir_arg = getattr(args, "reports_dir", None)
    report_files = _collect_paths(
        getattr(args, "report_file", None) or getattr(args, "report_files", None)
    )
    gaps_json_arg = getattr(args, "gaps_json", None)
    vos_dir_arg = getattr(args, "vosviewer_dir", None)
    strict = bool(getattr(args, "strict", True))

    audit = AuditCollector()
    corpus = load_corpora(corpus_paths, audit)

    # Gather Markdown report files
    md_paths: list[Path] = list(report_files)
    if reports_dir_arg:
        rdir = Path(reports_dir_arg)
        if not rdir.exists() or not rdir.is_dir():
            audit.add_defect("reports_dir_missing", rdir, f"Reports directory not found: {rdir}")
        else:
            for mp in sorted(rdir.glob("*.md")):
                if mp not in md_paths:
                    md_paths.append(mp)
            if not gaps_json_arg and (rdir / "research_gaps_hypotheses.json").exists():
                gaps_json_arg = str(rdir / "research_gaps_hypotheses.json")

    loaded_md = audit_markdown_provenance(md_paths, corpus, audit)

    # Audit gaps JSON + Markdown<->JSON parity
    if gaps_json_arg:
        gaps_json_path = Path(gaps_json_arg)
        gaps_data = audit_gaps_json(gaps_json_path, corpus, audit)
        if gaps_data is not None and loaded_md:
            audit_markdown_json_parity(loaded_md, gaps_data, gaps_json_path, audit)

    # Audit VOSviewer exports
    if vos_dir_arg:
        audit_vosviewer_dir(Path(vos_dir_arg), corpus, audit)

    passed = len(audit.defects) == 0
    payload = {
        "metadata": {
            "generated_at": datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ"),
            "validator": "research-discovery/rd_verify.py",
            "strict_mode": strict,
            "corpora": [str(p) for p in corpus_paths],
            "reports_audited": [str(p) for p in sorted(loaded_md.keys())],
            "gaps_json": str(gaps_json_arg) if gaps_json_arg else None,
            "vosviewer_dir": str(vos_dir_arg) if vos_dir_arg else None,
        },
        "status": "PASS" if passed else "FAIL",
        "defect_count": len(audit.defects),
        "warning_count": len(audit.warnings),
        "stats": audit.stats,
        "defects": audit.defects,
        "warnings": audit.warnings,
    }
    _write_json(output_path, payload)

    if not quiet:
        st = audit.stats
        status_str = "PASS" if passed else "FAIL"
        print(
            f"[verify] {status_str} | defects={len(audit.defects)}, warnings={len(audit.warnings)} | "
            f"corpus={st['total_corpus_works']} works | reports={st['reports_audited']} | "
            f"DOIs={st['doi_mentions_checked']} ({st['unique_dois_checked']} uniq), "
            f"PMIDs={st['pmid_mentions_checked']} ({st['unique_pmids_checked']} uniq), "
            f"arXiv={st['arxiv_mentions_checked']} ({st['unique_arxiv_checked']} uniq) | "
            f"gaps={st['gaps_checked']}, hyps={st['hypotheses_checked']}, vos_files={st['vosviewer_files_checked']} -> {output_path}"
        )
        if audit.defects:
            for d in audit.defects[:10]:
                loc = f"{d['file']}:{d['line']}" if d.get("line") else d["file"]
                print(f"  [DEFECT:{d['category']}] {loc} — {d['message']}", file=sys.stderr)
            if len(audit.defects) > 10:
                print(
                    f"  ... and {len(audit.defects) - 10} more defect(s); inspect {output_path}",
                    file=sys.stderr,
                )

    return 0 if (passed or not strict) else 1


def add_arguments(parser: argparse.ArgumentParser) -> None:
    """Register CLI arguments for the `verify` subcommand."""
    parser.add_argument(
        "--corpus",
        nargs="+",
        required=False,
        help="One or more normalized raw corpus JSON files (required unless --selftest).",
    )
    parser.add_argument(
        "--output",
        required=False,
        help="Path to write structured verification_audit.json (required unless --selftest).",
    )
    parser.add_argument(
        "--reports-dir",
        help="Directory containing Markdown reports (*.md) to audit.",
    )
    parser.add_argument(
        "--report-file",
        nargs="+",
        help="Explicit Markdown report file path(s) to audit.",
    )
    parser.add_argument(
        "--gaps-json",
        help="Path to research_gaps_hypotheses.json for 5-axis rubric, tiering & MD<->JSON parity checks.",
    )
    parser.add_argument(
        "--vosviewer-dir",
        help="Path to VOSviewer output directory for JSON/map/network/CSV/RIS/HTML validation.",
    )
    parser.add_argument(
        "--no-strict",
        dest="strict",
        action="store_false",
        default=True,
        help="Return exit code 0 even when defects are found (default: strict mode exits 1 on any defect).",
    )
    parser.add_argument(
        "--selftest",
        action="store_true",
        help="Run built-in clean + poisoned (fake DOI/PMID/arXiv & bad math) verification self-test.",
    )


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="rd_verify.py",
        description="Strict zero-hallucination citation, rubric, parity, and VOSviewer validator.",
    )
    add_arguments(parser)
    args = parser.parse_args(argv)
    return run(args)


if __name__ == "__main__":
    sys.exit(main())
