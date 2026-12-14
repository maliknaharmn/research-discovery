#!/usr/bin/env python3
"""Domain-agnostic scientometric & structural-hole analyzer for research-discovery.

Reads one or more normalized corpus JSON files (merging & deduplicating via
rd_common.load_corpora) and writes corpus_summary.json containing:
1. Corpus overview, source breakdown, and metadata coverage percentages.
2. Annual publication trend, CAGR, and recent emergence/surge window.
3. Citation distribution (mean, median, percentiles, h-index, g-index, FWCI),
   top-N most-cited works, and top-N citation-velocity works (recent & overall).
4. Top-N journals/venues and dynamic disciplinary field silo asymmetry.
5. Geographic landscape (top-N countries, High-Income vs LMIC/Emerging vs
   international collaboration citation gaps).
6. Universal scientific methodological design profile across disciplines.
7. Facet-by-facet breakdown, field evolution classification (saturated/mature
   vs emerging frontier vs under-researched blue ocean), and a quantitative
   co-occurrence structural-hole matrix (either from --facets-file or automatic
   zero-config term discovery) tagged with canonical 4-category gap taxonomy
   (methodological | theoretical | application | interdisciplinary) and verified
   evidence IDs (DOIs / PMIDs / arXiv IDs).

Python 3.9+ stdlib only (zero domain hardcoding).
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import math
import re
import statistics
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

from rd_common import (
    UNIVERSAL_STOP_TERMS,
    load_corpora,
    utc_now_iso,
    write_json,
)

# Standard World Bank-style High-Income vs LMIC ISO-2 sets (domain-agnostic)
HIGH_INCOME_CODES: frozenset[str] = frozenset(
    {
        "US", "GB", "CA", "AU", "NZ", "DE", "FR", "NL", "SE", "NO", "DK", "FI",
        "CH", "AT", "BE", "IE", "IT", "ES", "PT", "GR", "PL", "CZ", "HU", "SK",
        "SI", "EE", "LV", "LT", "IS", "LU", "MT", "CY", "HR", "RO", "BG",
        "JP", "KR", "TW", "HK", "SG", "BN", "IL", "AE", "QA", "KW", "SA", "BH", "OM",
        "CL", "UY",
    }
)
LMIC_EMERGING_CODES: frozenset[str] = frozenset(
    {
        "CN", "IN", "ID", "BR", "MX", "ZA", "NG", "PK", "BD", "VN", "PH", "TH",
        "MY", "TR", "IR", "EG", "ET", "KE", "GH", "UG", "TZ", "RW", "SN", "CM",
        "MA", "TN", "DZ", "JO", "LB", "IQ", "NP", "LK", "KH", "MM", "LA", "CO",
        "PE", "AR", "EC", "BO", "PY", "VE", "GT", "HN", "CR", "PA", "DO", "JM",
        "UA", "RS", "KZ", "UZ", "GE", "AM", "AZ", "BY", "ZW", "ZM", "MW", "MZ",
        "AO", "SD", "AF", "YE", "MN", "PG", "FJ",
    }
)

# Universal, domain-agnostic methodological design patterns
METHOD_PATTERNS: Dict[str, re.Pattern[str]] = {
    "systematic_review_meta_analysis": re.compile(
        r"\b(systematic review|scoping review|meta-analysis|meta analysis|prisma|"
        r"umbrella review|literature survey|bibliometric analysis|evidence synthesis)\b",
        re.IGNORECASE,
    ),
    "experimental_rct_benchmark": re.compile(
        r"\b(randomized controlled trial|randomised controlled trial|\brct\b|"
        r"controlled experiment|laboratory experiment|field experiment|ablation study|"
        r"benchmark evaluation|empirical benchmark|in vivo|in vitro)\b",
        re.IGNORECASE,
    ),
    "quasi_experimental_causal": re.compile(
        r"\b(quasi-experimental|quasi experimental|difference-in-differences|"
        r"natural experiment|instrumental variable|regression discontinuity|"
        r"propensity score|synthetic control|causal inference|causal effect|event study)\b",
        re.IGNORECASE,
    ),
    "computational_modeling_ml": re.compile(
        r"\b(machine learning|deep learning|neural network|transformer|large language model|"
        r"simulation|numerical model|agent-based model|finite element|computational fluid|"
        r"remote sensing|geospatial|econometric model|mathematical model|bayesian model|"
        r"optimization algorithm|reinforcement learning)\b",
        re.IGNORECASE,
    ),
    "longitudinal_cohort_panel": re.compile(
        r"\b(longitudinal|cohort study|panel data|time-series|time series|"
        r"prospective cohort|retrospective cohort|follow-up study|survival analysis|multi-year)\b",
        re.IGNORECASE,
    ),
    "observational_cross_sectional_survey": re.compile(
        r"\b(cross-sectional|questionnaire|household survey|national survey|"
        r"observational study|case-control|prevalence study|regression analysis|multilevel model)\b",
        re.IGNORECASE,
    ),
    "qualitative_case_study_ethnography": re.compile(
        r"\b(qualitative|in-depth interview|semi-structured interview|focus group|"
        r"ethnograph|case study|thematic analysis|grounded theory|content analysis)\b",
        re.IGNORECASE,
    ),
    "conceptual_theoretical_policy": re.compile(
        r"\b(theoretical framework|conceptual framework|conceptual model|policy analysis|"
        r"regulatory framework|legal analysis|governance framework|normative|taxonomy|perspective)\b",
        re.IGNORECASE,
    ),
}

# Domain-agnostic lexical cues for assigning canonical 4-category gap taxonomy
_METHOD_CUE_RE = re.compile(
    r"\b(model|modeling|modelling|simulation|algorithm|learning|benchmark|evaluation|"
    r"causal|experiment|measurement|sensor|monitoring|imaging|detection|prediction|"
    r"forecasting|inference|statistical|econometric|survey|dataset|metric|assessment|"
    r"protocol|epidemiolog|verification|validation|sampling|assay|spectroscop)\b",
    re.IGNORECASE,
)
_APPLICATION_CUE_RE = re.compile(
    r"\b(policy|governance|regulation|implementation|deployment|adoption|intervention|"
    r"planning|management|infrastructure|clinical|practice|system|service|access|"
    r"equity|inclusion|community|urban|rural|field|operational|real-world|compliance|"
    r"enforcement|mitigation|adaptation|prevention|treatment|protection|delivery|cost)\b",
    re.IGNORECASE,
)

_TOKEN_RE = re.compile(r"[a-z][a-z0-9-]{2,}")

# Function words excluded from auto-extracted title/abstract bigrams
_BIGRAM_FUNC_WORDS: frozenset[str] = frozenset(
    {
        "and", "the", "for", "with", "from", "into", "over", "under", "onto",
        "upon", "about", "after", "before", "that", "this", "these", "those",
        "are", "was", "were", "been", "being", "has", "have", "had", "can",
        "could", "may", "might", "must", "shall", "should", "will", "would",
        "not", "but", "nor", "yet", "its", "their", "our", "your", "his", "her",
        "more", "most", "less", "least", "also", "such", "than", "then", "both",
        "each", "every", "other", "some", "any", "all", "very", "well", "non",
        "pre", "post", "via", "per", "two", "three", "four", "five", "one",
        "first", "second", "third", "based", "related", "associated", "using",
        "used", "show", "shows", "shown", "found", "find", "suggest", "suggests",
        "indicate", "indicates", "provide", "provides", "include", "includes",
        "including", "affect", "affects", "increase", "increases", "increased",
        "decrease", "decreases", "decreased", "reduce", "reduces", "reduced",
        "improve", "improves", "improved", "evaluate", "evaluated", "assess",
        "assessed", "examine", "examined", "investigate", "investigated",
        "explore", "explored", "analyze", "analyzed", "compare", "compared",
        "while", "where", "when", "which", "who", "whom", "whose", "what",
    }
)


def _terms_lexically_redundant(a: str, b: str) -> bool:
    """Returns True if two terms are substring/synonym variants rather than distinct concepts."""
    al, bl = a.lower().strip(), b.lower().strip()
    if al == bl or al in bl or bl in al:
        return True
    ta = {w.rstrip("s") for w in re.findall(r"[a-z0-9]+", al) if len(w) > 2 and w not in _BIGRAM_FUNC_WORDS}
    tb = {w.rstrip("s") for w in re.findall(r"[a-z0-9]+", bl) if len(w) > 2 and w not in _BIGRAM_FUNC_WORDS}
    if not ta or not tb:
        return True
    inter = len(ta & tb)
    if inter / min(len(ta), len(tb)) >= 0.5:
        return True
    return False


def _safe_mean(vals: Sequence[float]) -> float:
    return round(sum(vals) / len(vals), 3) if vals else 0.0


def _safe_median(vals: Sequence[float]) -> float:
    return round(float(statistics.median(vals)), 3) if vals else 0.0


def _percentile(sorted_vals: Sequence[float], p: float) -> float:
    if not sorted_vals:
        return 0.0
    k = (len(sorted_vals) - 1) * (p / 100.0)
    f = math.floor(k)
    c = math.ceil(k)
    if f == c:
        return float(sorted_vals[int(k)])
    return float(sorted_vals[f] * (c - k) + sorted_vals[c] * (k - f))


def _h_index(citations: Sequence[int]) -> int:
    h = 0
    for i, c in enumerate(sorted(citations, reverse=True), 1):
        if c >= i:
            h = i
        else:
            break
    return h


def _g_index(citations: Sequence[int]) -> int:
    total = 0
    g = 0
    for i, c in enumerate(sorted(citations, reverse=True), 1):
        total += c
        if total >= i * i:
            g = i
    return g


def _cagr(start_val: int, end_val: int, span_years: int) -> Optional[float]:
    if start_val <= 0 or end_val <= 0 or span_years <= 0:
        return None
    return round((((end_val / start_val) ** (1.0 / span_years)) - 1.0) * 100.0, 2)


def _citation_velocity(cited_by: int, pub_year: Optional[int], ref_year: float) -> float:
    if pub_year is None:
        return 0.0
    age = max(0.75, ref_year - float(pub_year))
    return round(cited_by / age, 3)


def _primary_evidence_id(work: Dict[str, Any]) -> str:
    if work.get("doi"):
        return str(work["doi"])
    if work.get("pmid"):
        return f"PMID:{work['pmid']}"
    if work.get("arxiv_id"):
        return f"arXiv:{work['arxiv_id']}"
    return str(work.get("id") or "")


def _compact_work(work: Dict[str, Any], ref_year: float) -> Dict[str, Any]:
    return {
        "id": work.get("id"),
        "doi": work.get("doi"),
        "pmid": work.get("pmid"),
        "pmcid": work.get("pmcid"),
        "arxiv_id": work.get("arxiv_id"),
        "evidence_id": _primary_evidence_id(work),
        "title": work.get("title"),
        "authors": (work.get("authors") or [])[:6],
        "authors_count": len(work.get("authors") or []),
        "publication_year": work.get("publication_year"),
        "journal": work.get("journal") or "",
        "cited_by_count": int(work.get("cited_by_count") or 0),
        "fwci": work.get("fwci"),
        "citations_per_year": _citation_velocity(
            int(work.get("cited_by_count") or 0), work.get("publication_year"), ref_year
        ),
        "source_db": work.get("source_db"),
        "query_facets": work.get("query_facets") or [],
        "countries": work.get("countries") or [],
        "is_oa": bool(work.get("is_oa")),
        "oa_url": work.get("oa_url"),
    }


_NLM_PAREN_SUFFIX_RE = re.compile(r"\s*\([^)]*:\s*\d{4}[^)]*\)\s*$")


def _clean_journal_display(name: str) -> str:
    """Strips NLM parenthetical location/year suffixes and normalizes spacing."""
    s = _NLM_PAREN_SUFFIX_RE.sub("", name.strip())
    s = re.sub(r"\s+", " ", s).strip().rstrip(".")
    return s or "Unspecified Venue"


def _normalize_journal_key(name: str) -> str:
    """Case-insensitive canonical journal grouping key across OpenAlex, PubMed, EPMC, and local files."""
    disp = _clean_journal_display(name)
    if disp == "Unspecified Venue":
        return "unspecified venue"
    key = disp.lower().replace("&", " and ")
    key = re.sub(r"[^a-z0-9\s]+", " ", key)
    key = re.sub(r"\s+", " ", key).strip()
    return key or "unspecified venue"


def _pick_best_journal_label(label_counts: Counter[str]) -> str:
    """Selects the cleanest display label (preferring Title Case over sentence case, then frequency)."""
    def label_rank(item: Tuple[str, int]) -> Tuple[int, int, str]:
        lbl, cnt = item
        words = [w for w in re.findall(r"[A-Za-z]+", lbl) if len(w) > 3]
        cap_words = sum(1 for w in words if w[0].isupper())
        is_title_like = 1 if (words and (cap_words / len(words)) >= 0.6) else 0
        return (is_title_like, cnt, lbl)

    return max(label_counts.items(), key=label_rank)[0]


def _primary_field(work: Dict[str, Any]) -> str:
    topics = work.get("topics") or []
    if topics and isinstance(topics[0], dict):
        field = (topics[0].get("field") or "").strip()
        if field:
            return field
        domain = (topics[0].get("domain") or "").strip()
        if domain:
            return domain
        name = (topics[0].get("name") or "").strip()
        if name:
            return name
    return f"Unclassified ({work.get('source_db') or 'unknown'})"


def _normalize_term(term: str) -> str:
    t = re.sub(r"\s+", " ", term.strip().lower())
    t = t.strip(".,;:()[]{}\"'")
    return t


def _extract_doc_terms_auto(works: Sequence[Dict[str, Any]]) -> Tuple[Dict[str, Set[int]], Dict[str, Counter[str]]]:
    """Extracts domain-agnostic canonical terms from keywords, topics, and title/abstract bigrams."""
    doc_terms: Dict[str, Set[int]] = defaultdict(set)
    term_fields: Dict[str, Counter[str]] = defaultdict(Counter)

    # First pass: structured keywords + OpenAlex topic names
    for idx, w in enumerate(works):
        field = _primary_field(w)
        seen_local: Set[str] = set()
        candidates: List[str] = []
        for kw in w.get("keywords") or []:
            candidates.append(str(kw))
        for t in w.get("topics") or []:
            if isinstance(t, dict) and t.get("name"):
                candidates.append(str(t["name"]))

        for raw in candidates:
            norm = _normalize_term(raw)
            if len(norm) < 3 or len(norm) > 60:
                continue
            if norm in UNIVERSAL_STOP_TERMS or norm.isdigit():
                continue
            if norm not in seen_local:
                seen_local.add(norm)
                doc_terms[norm].add(idx)
                term_fields[norm][field] += 1

    # Always supplement with high-signal title/abstract bigrams when structured keywords are sparse
    bigram_counts: Counter[str] = Counter()
    doc_bigrams: List[Set[str]] = []
    for w in works:
        txt = f"{w.get('title') or ''} {w.get('abstract') or ''}".lower()
        toks = [
            t for t in _TOKEN_RE.findall(txt)
            if t not in UNIVERSAL_STOP_TERMS and t not in _BIGRAM_FUNC_WORDS and not t.isdigit()
        ]
        local_bg: Set[str] = set()
        for a, b in zip(toks, toks[1:]):
            if a == b or len(a) < 3 or len(b) < 3:
                continue
            if a in _BIGRAM_FUNC_WORDS or b in _BIGRAM_FUNC_WORDS:
                continue
            bg = f"{a} {b}"
            if bg not in UNIVERSAL_STOP_TERMS:
                local_bg.add(bg)
        doc_bigrams.append(local_bg)
        for bg in local_bg:
            bigram_counts[bg] += 1

    # Add top frequent bigrams (>= max(2, 3% of corpus)) not already covered identically
    min_bg = max(2, int(len(works) * 0.03))
    top_bgs = [bg for bg, cnt in bigram_counts.most_common(40) if cnt >= min_bg and bg not in doc_terms]
    top_bg_set = set(top_bgs)
    for idx, local_bg in enumerate(doc_bigrams):
        field = _primary_field(works[idx])
        for bg in local_bg & top_bg_set:
            doc_terms[bg].add(idx)
            term_fields[bg][field] += 1

    return doc_terms, term_fields


def _extract_doc_terms_from_facets_file(
    works: Sequence[Dict[str, Any]], facets_path: Path
) -> Tuple[Dict[str, Set[int]], Dict[str, Set[int]], Dict[str, Counter[str]], bool]:
    """Loads custom construct lexicons from --facets-file JSON.

    Supports either:
      - {"axis_a": {"construct": ["syn1", ...]}, "axis_b": {"construct": ["syn1", ...]}}
      - {"construct": ["syn1", ...]} (evaluated symmetrically)
    """
    if not facets_path.exists():
        raise FileNotFoundError(f"Facets file not found: {facets_path}")
    raw = json.loads(facets_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("--facets-file must contain a JSON object")

    bipartite = "axis_a" in raw and "axis_b" in raw and isinstance(raw["axis_a"], dict) and isinstance(raw["axis_b"], dict)
    if bipartite:
        axis_a_map = raw["axis_a"]
        axis_b_map = raw["axis_b"]
    else:
        axis_a_map = raw
        axis_b_map = raw

    def compile_map(m: Dict[str, Any]) -> Dict[str, re.Pattern[str]]:
        out: Dict[str, re.Pattern[str]] = {}
        for cname, terms in m.items():
            if isinstance(terms, str):
                tlist = [terms]
            elif isinstance(terms, list):
                tlist = [str(t) for t in terms if str(t).strip()]
            else:
                continue
            if tlist:
                alt = "|".join(re.escape(t) for t in tlist)
                out[str(cname)] = re.compile(rf"\b(?:{alt})\b", re.IGNORECASE)
        return out

    rx_a = compile_map(axis_a_map)
    rx_b = compile_map(axis_b_map) if bipartite else rx_a

    docs_a: Dict[str, Set[int]] = defaultdict(set)
    docs_b: Dict[str, Set[int]] = defaultdict(set)
    term_fields: Dict[str, Counter[str]] = defaultdict(Counter)

    for idx, w in enumerate(works):
        field = _primary_field(w)
        txt = " ".join(
            [w.get("title") or "", w.get("abstract") or ""]
            + list(w.get("keywords") or [])
            + [t.get("name") or "" for t in (w.get("topics") or []) if isinstance(t, dict)]
        )
        for k, pat in rx_a.items():
            if pat.search(txt):
                docs_a[k].add(idx)
                term_fields[k][field] += 1
        if bipartite:
            for k, pat in rx_b.items():
                if pat.search(txt):
                    docs_b[k].add(idx)
                    term_fields[k][field] += 1
        else:
            docs_b = docs_a

    return docs_a, docs_b, term_fields, bipartite


def _classify_gap_category(
    term_a: str,
    term_b: str,
    field_a: str,
    field_b: str,
) -> str:
    """Assigns canonical 4-category gap taxonomy domain-agnostically."""
    pair_txt = f"{term_a} {term_b}"
    if _METHOD_CUE_RE.search(pair_txt):
        return "methodological"
    if field_a and field_b and field_a != field_b and not field_a.startswith("Unclassified") and not field_b.startswith("Unclassified"):
        return "interdisciplinary"
    if _APPLICATION_CUE_RE.search(pair_txt):
        return "application"
    return "theoretical"


def run(args: argparse.Namespace) -> int:
    works, meta_list, dedup_stats = load_corpora(args.input)
    n_total = len(works)
    if n_total == 0:
        raise ValueError("Input corpus contains 0 works; cannot compute scientometric analysis.")

    top_n = int(args.top_n)
    valid_years = [int(w["publication_year"]) for w in works if isinstance(w.get("publication_year"), int)]
    now_year = dt.datetime.now(dt.timezone.utc).year
    min_year = min(valid_years) if valid_years else now_year
    max_year = max(valid_years) if valid_years else now_year
    recent_from = int(args.recent_from) if args.recent_from is not None else max(min_year, max_year - 3)
    ref_year = float(max(max_year, now_year)) + 0.95

    # Metadata coverage audit
    coverage = {
        "has_doi_pct": round(100.0 * sum(1 for w in works if w.get("doi")) / n_total, 2),
        "has_pmid_pct": round(100.0 * sum(1 for w in works if w.get("pmid")) / n_total, 2),
        "has_arxiv_id_pct": round(100.0 * sum(1 for w in works if w.get("arxiv_id")) / n_total, 2),
        "has_abstract_pct": round(100.0 * sum(1 for w in works if len(w.get("abstract") or "") >= 30) / n_total, 2),
        "has_keywords_pct": round(100.0 * sum(1 for w in works if w.get("keywords")) / n_total, 2),
        "has_topics_pct": round(100.0 * sum(1 for w in works if w.get("topics")) / n_total, 2),
        "has_fwci_pct": round(100.0 * sum(1 for w in works if w.get("fwci") is not None) / n_total, 2),
        "has_countries_pct": round(100.0 * sum(1 for w in works if w.get("countries")) / n_total, 2),
        "open_access_pct": round(100.0 * sum(1 for w in works if w.get("is_oa")) / n_total, 2),
    }

    source_counts = Counter(str(w.get("source_db") or "unknown") for w in works)
    all_facets = sorted({f for w in works for f in (w.get("query_facets") or ["primary"])})

    # 1. Annual Publication Trend & Growth / CAGR
    by_year: Dict[int, List[Dict[str, Any]]] = defaultdict(list)
    by_year_facet: Dict[int, Counter[str]] = defaultdict(Counter)
    for w in works:
        py = w.get("publication_year")
        if isinstance(py, int):
            by_year[py].append(w)
            for f in w.get("query_facets") or ["primary"]:
                by_year_facet[py][f] += 1

    annual_rows: List[Dict[str, Any]] = []
    for y in range(min_year, max_year + 1):
        yw = by_year.get(y, [])
        cits = [int(w.get("cited_by_count") or 0) for w in yw]
        fwcis = [float(w["fwci"]) for w in yw if w.get("fwci") is not None]
        oa_cnt = sum(1 for w in yw if w.get("is_oa"))
        annual_rows.append(
            {
                "year": y,
                "works_count": len(yw),
                "share_pct": round(100.0 * len(yw) / n_total, 2),
                "total_citations": sum(cits),
                "mean_citations": _safe_mean(cits),
                "median_citations": _safe_median(cits),
                "mean_fwci": _safe_mean(fwcis),
                "oa_pct": round(100.0 * oa_cnt / len(yw), 1) if yw else 0.0,
                "by_facet": {f: by_year_facet[y].get(f, 0) for f in all_facets},
            }
        )

    # Use last complete year (max_year - 1 if max_year == now_year and span >= 2) for clean CAGR
    cagr_end_year = max_year - 1 if (max_year >= now_year and (max_year - min_year) >= 2 and len(by_year.get(max_year - 1, [])) > 0) else max_year
    early_years = [y for y in range(min_year, recent_from)]
    recent_years = [y for y in range(recent_from, max_year + 1)]
    early_cnt = sum(len(by_year.get(y, [])) for y in early_years)
    recent_cnt = sum(len(by_year.get(y, [])) for y in recent_years)
    avg_early = round(early_cnt / max(1, len(early_years)), 2) if early_years else 0.0
    avg_recent = round(recent_cnt / max(1, len(recent_years)), 2) if recent_years else 0.0

    publication_trend = {
        "total_works": n_total,
        "year_range": [min_year, max_year],
        "recent_window_from": recent_from,
        "cagr_span": [min_year, cagr_end_year],
        "cagr_pct": _cagr(
            len(by_year.get(min_year, [])),
            len(by_year.get(cagr_end_year, [])),
            cagr_end_year - min_year,
        ),
        "early_period_count": early_cnt,
        "recent_period_count": recent_cnt,
        "recent_period_share_pct": round(100.0 * recent_cnt / n_total, 2),
        "avg_annual_early": avg_early,
        "avg_annual_recent": avg_recent,
        "recent_surge_multiplier": round(avg_recent / avg_early, 2) if avg_early > 0 else None,
        "by_year": annual_rows,
    }

    # 2. Citation Impact & Velocity
    all_cits = sorted(int(w.get("cited_by_count") or 0) for w in works)
    all_fwcis = sorted(float(w["fwci"]) for w in works if w.get("fwci") is not None)
    uncited = sum(1 for c in all_cits if c == 0)

    top_cited = [
        _compact_work(w, ref_year)
        for w in sorted(
            works,
            key=lambda x: (-int(x.get("cited_by_count") or 0), -(x.get("fwci") or 0.0), x.get("id") or ""),
        )[:top_n]
    ]
    recent_works = [w for w in works if isinstance(w.get("publication_year"), int) and w["publication_year"] >= recent_from]
    top_velocity_recent = [
        _compact_work(w, ref_year)
        for w in sorted(
            recent_works,
            key=lambda x: (
                -_citation_velocity(int(x.get("cited_by_count") or 0), x.get("publication_year"), ref_year),
                -int(x.get("cited_by_count") or 0),
            ),
        )[:top_n]
    ]
    top_velocity_overall = [
        _compact_work(w, ref_year)
        for w in sorted(
            works,
            key=lambda x: (
                -_citation_velocity(int(x.get("cited_by_count") or 0), x.get("publication_year"), ref_year),
                -int(x.get("cited_by_count") or 0),
            ),
        )[:top_n]
    ]

    citation_analysis = {
        "total_citations": sum(all_cits),
        "mean_citations": _safe_mean(all_cits),
        "median_citations": _safe_median(all_cits),
        "p25_citations": round(_percentile(all_cits, 25), 2),
        "p75_citations": round(_percentile(all_cits, 75), 2),
        "p90_citations": round(_percentile(all_cits, 90), 2),
        "p95_citations": round(_percentile(all_cits, 95), 2),
        "max_citations": max(all_cits) if all_cits else 0,
        "h_index": _h_index(all_cits),
        "g_index": _g_index(all_cits),
        "uncited_count": uncited,
        "uncited_pct": round(100.0 * uncited / n_total, 2),
        "fwci_available_count": len(all_fwcis),
        "fwci_mean": _safe_mean(all_fwcis),
        "fwci_median": _safe_median(all_fwcis),
        "top_cited": top_cited,
        "top_citation_velocity_recent": top_velocity_recent,
        "top_citation_velocity_overall": top_velocity_overall,
    }

    # 3. Journals / Venues & Dynamic Field Silos (normalized across OpenAlex/PubMed/EPMC casing)
    by_journal: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    journal_labels: Dict[str, Counter[str]] = defaultdict(Counter)
    by_field: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for w in works:
        raw_j = (w.get("journal") or "").strip()
        disp_j = _clean_journal_display(raw_j) if raw_j else "Unspecified Venue"
        jkey = _normalize_journal_key(disp_j)
        by_journal[jkey].append(w)
        journal_labels[jkey][disp_j] += 1
        by_field[_primary_field(w)].append(w)

    top_journals = []
    for jkey, jw in sorted(
        by_journal.items(),
        key=lambda kv: (-len(kv[1]), -sum(int(x.get("cited_by_count") or 0) for x in kv[1])),
    )[:top_n]:
        j = _pick_best_journal_label(journal_labels[jkey])
        cits = [int(x.get("cited_by_count") or 0) for x in jw]
        fwcis = [float(x["fwci"]) for x in jw if x.get("fwci") is not None]
        yrs = [int(x["publication_year"]) for x in jw if isinstance(x.get("publication_year"), int)]
        fdist = Counter(_primary_field(x) for x in jw)
        top_journals.append(
            {
                "journal": j,
                "primary_field": fdist.most_common(1)[0][0] if fdist else "Unclassified",
                "works_count": len(jw),
                "share_pct": round(100.0 * len(jw) / n_total, 2),
                "total_citations": sum(cits),
                "mean_citations": _safe_mean(cits),
                "median_citations": _safe_median(cits),
                "mean_fwci": _safe_mean(fwcis),
                "mean_pub_year": _safe_mean(yrs),
                "oa_pct": round(100.0 * sum(1 for x in jw if x.get("is_oa")) / len(jw), 1),
            }
        )

    field_silos: Dict[str, Any] = {}
    for fname, fw in sorted(by_field.items(), key=lambda kv: -len(kv[1]))[:15]:
        cits = [int(x.get("cited_by_count") or 0) for x in fw]
        fwcis = [float(x["fwci"]) for x in fw if x.get("fwci") is not None]
        yrs = [int(x["publication_year"]) for x in fw if isinstance(x.get("publication_year"), int)]
        field_silos[fname] = {
            "works_count": len(fw),
            "share_pct": round(100.0 * len(fw) / n_total, 2),
            "total_citations": sum(cits),
            "mean_citations": _safe_mean(cits),
            "median_citations": _safe_median(cits),
            "mean_fwci": _safe_mean(fwcis),
            "mean_pub_year": _safe_mean(yrs),
        }

    # 4. Geographic & Collaboration Analysis
    by_country: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    collab_buckets: Dict[str, List[Dict[str, Any]]] = defaultdict(list)
    for w in works:
        cset = set(w.get("countries") or [])
        for cc in cset:
            by_country[cc].append(w)
        has_hi = bool(cset & HIGH_INCOME_CODES)
        has_lmic = bool(cset & LMIC_EMERGING_CODES)
        if not cset:
            collab_buckets["no_country_metadata"].append(w)
        elif has_hi and has_lmic:
            collab_buckets["high_income_lmic_collaborative"].append(w)
        elif has_hi:
            collab_buckets["high_income_only"].append(w)
        elif has_lmic:
            collab_buckets["lmic_only"].append(w)
        else:
            collab_buckets["other_regions"].append(w)

        if len(cset) > 1:
            collab_buckets["international_collaborative"].append(w)
        elif len(cset) == 1:
            collab_buckets["single_country"].append(w)

    def _summarize_group(gworks: Sequence[Dict[str, Any]]) -> Dict[str, Any]:
        cits = [int(x.get("cited_by_count") or 0) for x in gworks]
        fwcis = [float(x["fwci"]) for x in gworks if x.get("fwci") is not None]
        yrs = [int(x["publication_year"]) for x in gworks if isinstance(x.get("publication_year"), int)]
        rec = sum(1 for x in gworks if isinstance(x.get("publication_year"), int) and x["publication_year"] >= recent_from)
        return {
            "works_count": len(gworks),
            "share_pct": round(100.0 * len(gworks) / n_total, 2),
            "total_citations": sum(cits),
            "mean_citations": _safe_mean(cits),
            "median_citations": _safe_median(cits),
            "mean_fwci": _safe_mean(fwcis),
            "mean_pub_year": _safe_mean(yrs),
            "recent_share_pct": round(100.0 * rec / len(gworks), 1) if gworks else 0.0,
        }

    top_countries = []
    for cc, cw in sorted(
        by_country.items(),
        key=lambda kv: (-len(kv[1]), -sum(int(x.get("cited_by_count") or 0) for x in kv[1])),
    )[:top_n]:
        entry = _summarize_group(cw)
        entry["country_code"] = cc
        entry["income_group"] = (
            "High-Income" if cc in HIGH_INCOME_CODES else ("LMIC/Emerging" if cc in LMIC_EMERGING_CODES else "Other")
        )
        entry["intl_collab_pct"] = round(
            100.0 * sum(1 for x in cw if len(x.get("countries") or []) > 1) / len(cw), 1
        )
        top_countries.append(entry)

    hi_mean = _safe_mean([int(x.get("cited_by_count") or 0) for x in collab_buckets["high_income_only"]])
    lmic_mean = _safe_mean([int(x.get("cited_by_count") or 0) for x in collab_buckets["lmic_only"]])
    collab_mean = _safe_mean([int(x.get("cited_by_count") or 0) for x in collab_buckets["high_income_lmic_collaborative"]])

    geographic_analysis = {
        "unique_countries": len(by_country),
        "top_countries": top_countries,
        "collaboration_and_region_tiers": {
            k: _summarize_group(v) for k, v in collab_buckets.items() if v
        },
        "citation_gap_ratios": {
            "high_income_vs_lmic_only_ratio": round(hi_mean / lmic_mean, 2) if lmic_mean > 0 else None,
            "collaborative_vs_lmic_only_ratio": round(collab_mean / lmic_mean, 2) if lmic_mean > 0 else None,
        },
    }

    # 5. Facet-by-facet breakdown
    facet_analysis: Dict[str, Any] = {}
    for f in all_facets:
        fw = [w for w in works if f in (w.get("query_facets") or ["primary"])]
        if not fw:
            continue
        fy = Counter(int(w["publication_year"]) for w in fw if isinstance(w.get("publication_year"), int))
        info = _summarize_group(fw)
        info["cagr_pct"] = _cagr(fy.get(min_year, 0), fy.get(cagr_end_year, 0), cagr_end_year - min_year)
        info["top_3_evidence_ids"] = [
            {
                "evidence_id": _primary_evidence_id(x),
                "doi": x.get("doi"),
                "title": x.get("title"),
                "year": x.get("publication_year"),
                "cited_by_count": x.get("cited_by_count"),
            }
            for x in sorted(fw, key=lambda z: -int(z.get("cited_by_count") or 0))[:3]
        ]
        facet_analysis[f] = info

    # 6. Universal Methodological Design Profile
    method_counts: Counter[str] = Counter()
    method_cits: Dict[str, List[int]] = defaultdict(list)
    for w in works:
        txt = f"{w.get('title') or ''} {w.get('abstract') or ''}"
        matched = False
        for mname, pat in METHOD_PATTERNS.items():
            if pat.search(txt):
                method_counts[mname] += 1
                method_cits[mname].append(int(w.get("cited_by_count") or 0))
                matched = True
        if not matched:
            method_counts["unspecified_other"] += 1
            method_cits["unspecified_other"].append(int(w.get("cited_by_count") or 0))

    methodological_profile = {
        m: {
            "works_count": cnt,
            "share_pct": round(100.0 * cnt / n_total, 2),
            "mean_citations": _safe_mean(method_cits[m]),
            "median_citations": _safe_median(method_cits[m]),
        }
        for m, cnt in method_counts.most_common()
    }

    # 7. Structural-Hole Matrix & Field Evolution (custom --facets-file OR zero-config auto terms)
    if args.facets_file:
        docs_a, docs_b, term_fields, bipartite = _extract_doc_terms_from_facets_file(works, args.facets_file)
        matrix_mode = "custom_facets_bipartite" if bipartite else "custom_facets_symmetric"
        terms_a = sorted(docs_a.keys(), key=lambda k: -len(docs_a[k]))
        terms_b = sorted(docs_b.keys(), key=lambda k: -len(docs_b[k]))
    else:
        auto_docs, term_fields = _extract_doc_terms_auto(works)
        matrix_mode = "auto_discovered_terms"
        bipartite = False
        min_doc_freq = max(2, int(n_total * 0.025))
        # Keep top 28 distinctive terms (excluding terms present in >85% of all papers since those are the query seed itself)
        max_doc_freq = max(min_doc_freq + 1, int(n_total * 0.85))
        eligible = [
            k for k, idxs in auto_docs.items()
            if min_doc_freq <= len(idxs) <= max_doc_freq
        ]
        if len(eligible) < 8:
            eligible = [k for k, idxs in auto_docs.items() if len(idxs) >= 2]
        eligible.sort(key=lambda k: (-len(auto_docs[k]), k))
        selected = eligible[: min(30, max(12, top_n))]
        docs_a = {k: auto_docs[k] for k in selected}
        docs_b = docs_a
        terms_a = selected
        terms_b = selected

    # Term prevalence & Field Evolution classification
    rec_baseline = publication_trend["recent_period_share_pct"]
    term_stats: Dict[str, Dict[str, Any]] = {}
    all_matrix_terms = list(dict.fromkeys(terms_a + terms_b))
    for t in all_matrix_terms:
        idxs = docs_a.get(t) or docs_b.get(t) or set()
        n_t = len(idxs)
        if n_t == 0:
            continue
        rec_t = sum(
            1 for i in idxs
            if isinstance(works[i].get("publication_year"), int) and works[i]["publication_year"] >= recent_from
        )
        rec_pct = round(100.0 * rec_t / n_t, 1)
        yrs = [int(works[i]["publication_year"]) for i in idxs if isinstance(works[i].get("publication_year"), int)]
        cits = [int(works[i].get("cited_by_count") or 0) for i in idxs]
        dom_field = term_fields[t].most_common(1)[0][0] if term_fields.get(t) else "Unclassified"

        if n_t >= max(10, int(n_total * 0.15)) and rec_pct < rec_baseline:
            stage = "saturated_or_mature"
        elif rec_pct >= min(95.0, rec_baseline + 8.0):
            stage = "emerging_frontier"
        elif n_t <= max(5, int(n_total * 0.06)):
            stage = "under_researched_blue_ocean"
        else:
            stage = "active_growing"

        term_stats[t] = {
            "docs": n_t,
            "share_pct": round(100.0 * n_t / n_total, 2),
            "recent_share_pct": rec_pct,
            "mean_pub_year": _safe_mean(yrs),
            "mean_citations": _safe_mean(cits),
            "dominant_field": dom_field,
            "evolution_stage": stage,
        }

    # Evaluate term pairs for structural holes (O/E << 1 despite high individual prominence)
    matrix_pairs: List[Dict[str, Any]] = []
    seen_pairs: Set[Tuple[str, str]] = set()
    for ta in terms_a:
        sa = docs_a.get(ta, set())
        na = len(sa)
        if na < 2:
            continue
        fa = term_stats.get(ta, {}).get("dominant_field", "")
        rec_a = (term_stats.get(ta, {}).get("recent_share_pct", 0.0)) / 100.0
        for tb in terms_b:
            if ta == tb:
                continue
            if not bipartite and _terms_lexically_redundant(ta, tb):
                continue
            pair_key = (ta, tb) if bipartite else tuple(sorted((ta, tb)))
            if pair_key in seen_pairs:
                continue
            seen_pairs.add(pair_key)
            sb = docs_b.get(tb, set())
            nb = len(sb)
            if nb < 2:
                continue
            fb = term_stats.get(tb, {}).get("dominant_field", "")
            rec_b = (term_stats.get(tb, {}).get("recent_share_pct", 0.0)) / 100.0

            inter = sa & sb
            obs = len(inter)
            exp = (na * nb) / n_total
            oe = round(obs / exp, 3) if exp > 0 else 0.0

            sparsity = max(0.0, 1.0 - min(1.0, oe))
            hole_score = round(math.sqrt(na * nb) * sparsity * (0.5 + 0.5 * (rec_a + rec_b)), 2)

            if hole_score >= max(6.0, math.sqrt(n_total) * 0.65) and oe <= 0.35:
                severity = "high"
            elif hole_score >= max(3.0, math.sqrt(n_total) * 0.35) and oe <= 0.55:
                severity = "medium"
            else:
                severity = "low"

            cat = _classify_gap_category(ta, tb, fa, fb)
            # Attach verified bridge papers (or top papers from constituent terms if obs==0)
            bridge_idxs = sorted(inter, key=lambda idx: -int(works[idx].get("cited_by_count") or 0))[:3]
            if not bridge_idxs:
                # Provide top anchor paper from each constituent side as provenance
                top_a = sorted(sa, key=lambda idx: -int(works[idx].get("cited_by_count") or 0))[:1]
                top_b = sorted(sb, key=lambda idx: -int(works[idx].get("cited_by_count") or 0))[:1]
                anchor_idxs = top_a + [i for i in top_b if i not in top_a]
            else:
                anchor_idxs = bridge_idxs

            evidence_ids = [_primary_evidence_id(works[i]) for i in anchor_idxs if _primary_evidence_id(works[i])]
            sample_papers = [
                {
                    "evidence_id": _primary_evidence_id(works[i]),
                    "doi": works[i].get("doi"),
                    "title": works[i].get("title"),
                    "year": works[i].get("publication_year"),
                    "cited_by_count": works[i].get("cited_by_count"),
                }
                for i in anchor_idxs
            ]

            matrix_pairs.append(
                {
                    "term_a": ta,
                    "term_b": tb,
                    "gap_category": cat,
                    "severity": severity,
                    "docs_a": na,
                    "docs_b": nb,
                    "observed_co_occurrence": obs,
                    "expected_co_occurrence": round(exp, 2),
                    "observed_to_expected_ratio": oe,
                    "structural_hole_score": hole_score,
                    "evidence_ids": evidence_ids,
                    "sample_papers": sample_papers,
                }
            )

    min_pair_support = max(2, int(n_total * 0.03))
    holes_candidates = [
        p for p in matrix_pairs
        if p["docs_a"] >= min_pair_support
        and p["docs_b"] >= min_pair_support
        and p["observed_to_expected_ratio"] < 0.60
    ]
    holes_candidates.sort(key=lambda x: (-x["structural_hole_score"], x["observed_co_occurrence"]))
    top_structural_holes = [
        {"gap_id": f"SH-{idx:02d}", **cell}
        for idx, cell in enumerate(holes_candidates[:top_n], 1)
    ]

    saturated_pairs = sorted(
        matrix_pairs,
        key=lambda x: (-x["observed_co_occurrence"], -x["observed_to_expected_ratio"]),
    )[: min(15, top_n)]

    field_evolution = {
        "recent_share_baseline_pct": rec_baseline,
        "saturated_or_mature_terms": [
            {"term": t, **v} for t, v in term_stats.items() if v["evolution_stage"] == "saturated_or_mature"
        ],
        "emerging_frontier_terms": sorted(
            [{"term": t, **v} for t, v in term_stats.items() if v["evolution_stage"] == "emerging_frontier"],
            key=lambda x: (-x["recent_share_pct"], -x["mean_pub_year"]),
        ),
        "under_researched_blue_ocean_terms": sorted(
            [{"term": t, **v} for t, v in term_stats.items() if v["evolution_stage"] == "under_researched_blue_ocean"],
            key=lambda x: (-x["mean_citations"], x["docs"]),
        ),
        "structural_hole_category_counts": dict(Counter(h["gap_category"] for h in top_structural_holes)),
    }

    summary = {
        "metadata": {
            "generated_at": utc_now_iso(),
            "input_files": [str(p) for p in args.input],
            "input_metadata": meta_list,
            "deduplication": dedup_stats,
            "total_works": n_total,
            "source_db_counts": dict(source_counts),
            "top_n": top_n,
            "year_range": [min_year, max_year],
            "recent_from": recent_from,
            "metadata_coverage_pct": coverage,
        },
        "publication_trend": publication_trend,
        "citation_analysis": citation_analysis,
        "journal_analysis": {
            "total_unique_venues": len(by_journal),
            "field_silo_breakdown": field_silos,
            "top_journals": top_journals,
        },
        "geographic_analysis": geographic_analysis,
        "facet_analysis": facet_analysis,
        "methodological_profile": methodological_profile,
        "field_evolution": field_evolution,
        "structural_hole_analysis": {
            "mode": matrix_mode,
            "terms_evaluated": len(all_matrix_terms),
            "pairs_evaluated": len(matrix_pairs),
            "term_prevalence": term_stats,
            "top_structural_holes": top_structural_holes,
            "top_saturated_pairs": saturated_pairs,
        },
    }

    out_path = write_json(args.output, summary)
    print(
        f"analyze: works={n_total} ({min_year}-{max_year}, CAGR={publication_trend['cagr_pct']}%, "
        f"recent>={recent_from}={publication_trend['recent_period_share_pct']}%) | "
        f"mean_cit={citation_analysis['mean_citations']}, h={citation_analysis['h_index']} | "
        f"holes={len(top_structural_holes)} -> {out_path}"
    )
    return 0
