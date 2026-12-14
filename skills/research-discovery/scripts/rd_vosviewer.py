#!/usr/bin/env python3
"""
rd_vosviewer.py — Pure Python 3 stdlib VOSviewer network, bibliographic export,
structural-hole detector, and offline interactive HTML explorer for `research-discovery`.

Zero external dependencies (works with `uv run` and plain `python3` >= 3.9).
Completely domain-agnostic: adapts dynamically to any scientific or scholarly field.
"""

from __future__ import annotations

import argparse
import csv
import html
import json
import math
import random
import re
import sys
from collections import Counter, defaultdict
from itertools import combinations
from pathlib import Path
from typing import Any

# Classic VOSviewer publication palette (high contrast, colorblind-conscious)
VOS_CLUSTER_COLORS: list[str] = [
    "#D62728",  # Cluster 1: Crimson Red
    "#2CA02C",  # Cluster 2: Forest Green
    "#1F77B4",  # Cluster 3: Royal Blue
    "#D9A013",  # Cluster 4: Amber Gold
    "#8E5EA2",  # Cluster 5: Amethyst Purple
    "#17A2B8",  # Cluster 6: Deep Teal
    "#E67E22",  # Cluster 7: Burnt Orange
    "#7F8C8D",  # Cluster 8: Slate Gray
]

# Universal domain-agnostic academic & linguistic stop-terms
UNIVERSAL_STOP_TERMS: set[str] = {
    "article", "articles", "study", "studies", "review", "reviews", "paper", "papers",
    "analysis", "analyses", "research", "method", "methods", "methodology", "result",
    "results", "finding", "findings", "model", "models", "modeling", "modelling",
    "data", "dataset", "datasets", "approach", "approaches", "system", "systems",
    "process", "processes", "effect", "effects", "impact", "impacts", "factor",
    "factors", "role", "use", "using", "used", "based", "new", "novel", "recent",
    "current", "present", "future", "potential", "important", "significant", "high",
    "low", "large", "small", "different", "various", "several", "many", "multiple",
    "main", "key", "major", "general", "common", "specific", "particular", "related",
    "associated", "compared", "comparison", "change", "changes", "level", "levels",
    "rate", "rates", "value", "values", "number", "time", "year", "years", "period",
    "case", "cases", "group", "groups", "type", "types", "form", "forms", "area",
    "areas", "region", "regions", "country", "countries", "world", "global", "local",
    "national", "international", "human", "humans", "adult", "adults", "male", "female",
    "men", "women", "man", "woman", "child", "children", "patient", "patients",
    "subject", "subjects", "participant", "participants", "sample", "samples",
    "population", "populations", "control", "test", "tests", "trial", "trials",
    "experiment", "experiments", "observation", "observations", "evidence", "literature",
    "systematic review", "scoping review", "literature review", "meta-analysis",
    "narrative review", "case study", "case report", "cross-sectional",
    "cross-sectional study", "cohort study", "pilot study", "preliminary study",
    "qualitative", "quantitative", "mixed methods", "survey", "questionnaire",
    "interview", "interviews", "framework", "perspective", "perspectives", "overview",
    "introduction", "conclusion", "conclusions", "discussion", "background", "objective",
    "objectives", "aim", "aims", "purpose", "context", "issue", "issues", "problem",
    "problems", "challenge", "challenges", "opportunity", "opportunities", "solution",
    "solutions", "strategy", "strategies", "application", "applications", "development",
    "performance", "evaluation", "assessment", "investigation", "examination",
    "exploration", "characterization", "identification", "understanding", "knowledge",
    "information", "practice", "practices", "policy", "policies", "management",
    "design", "implementation", "technology", "technique", "techniques", "tool", "tools",
    "science", "scientific", "academic", "scholarly", "open access", "priority journal",
    "english", "journal", "publication", "published", "author", "authors", "copyright",
    "elsevier", "springer", "wiley", "taylor", "francis", "nature", "reserved",
    "rights reserved", "all rights reserved", "creative commons", "license",
}

# English function words used to split title/abstract noun-phrase chunks
FUNCTION_WORDS: set[str] = {
    "a", "an", "the", "and", "or", "but", "nor", "for", "yet", "so", "in", "on", "at",
    "to", "from", "by", "with", "about", "against", "between", "into", "through",
    "during", "before", "after", "above", "below", "under", "over", "across", "around",
    "among", "within", "without", "upon", "toward", "towards", "near", "per", "via",
    "of", "as", "than", "that", "this", "these", "those", "which", "who", "whom",
    "whose", "what", "where", "when", "why", "how", "is", "are", "was", "were", "be",
    "been", "being", "have", "has", "had", "having", "do", "does", "did", "doing",
    "can", "could", "will", "would", "shall", "should", "may", "might", "must",
    "not", "no", "non", "very", "more", "most", "less", "least", "much", "many",
    "some", "any", "all", "both", "each", "every", "other", "another", "such", "only",
    "also", "well", "just", "even", "still", "however", "therefore", "thus", "hence",
    "moreover", "furthermore", "although", "though", "while", "whereas", "because",
    "since", "if", "unless", "until", "whether", "then", "there", "here", "their",
    "its", "our", "your", "his", "her", "we", "they", "it", "he", "she", "i", "you",
    "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten",
    "first", "second", "third", "show", "shows", "showed", "shown", "demonstrate",
    "demonstrates", "demonstrated", "indicate", "indicates", "indicated", "suggest",
    "suggests", "suggested", "find", "finds", "found", "provide", "provides",
    "provided", "present", "presents", "presented", "propose", "proposes", "proposed",
    "examine", "examines", "examined", "investigate", "investigates", "investigated",
    "evaluate", "evaluates", "evaluated", "analyze", "analyzes", "analyzed", "analyse",
    "analyses", "analysed", "explore", "explores", "explored", "assess", "assesses",
    "assessed", "compare", "compares", "compared", "determine", "determines",
    "determined", "identify", "identifies", "identified", "measure", "measures",
    "measured", "estimate", "estimates", "estimated", "report", "reports", "reported",
    "observe", "observes", "observed", "reveal", "reveals", "revealed", "highlight",
    "highlights", "highlighted", "discuss", "discusses", "discussed", "include",
    "includes", "included", "including", "involve", "involves", "involved", "involving",
    "require", "requires", "required", "increase", "increases", "increased",
    "increasing", "decrease", "decreases", "decreased", "decreasing", "reduce",
    "reduces", "reduced", "reducing", "improve", "improves", "improved", "improving",
    "affect", "affects", "affected", "influence", "influences", "influenced", "play",
    "plays", "played", "lead", "leads", "led", "cause", "causes", "caused", "make",
    "makes", "made", "take", "takes", "taken", "give", "gives", "given", "get", "gets",
    "become", "becomes", "became", "remain", "remains", "remained", "exist", "exists",
    "existed", "occur", "occurs", "occurred", "appear", "appears", "appeared", "due",
    "quantify", "quantifies", "quantified", "quantifying", "evaluating", "examining",
    "investigating", "assessing", "analyzing", "analysing", "exploring", "comparing",
    "determining", "identifying", "measuring", "estimating", "developing", "improving",
    "enhancing", "addressing", "promoting", "supporting", "enabling", "integrating",
    "implementing", "applying", "understanding", "characterizing", "predicting",
    "well-known", "et", "al", "eg", "ie", "etc", "fig", "figure", "table", "section",
}

# Domain-agnostic methodological & application cue stems for gap-category tagging
METHODOLOGICAL_CUES: tuple[str, ...] = (
    "benchmark", "causal", "simulation", "modeling", "modelling", "algorithm",
    "regression", "inference", "experiment", "randomized", "measurement", "metric",
    "validation", "calibration", "forecast", "prediction", "classification",
    "detection", "estimation", "sampling", "longitudinal", "meta-analysis",
    "optimization", "optimisation", "remote sensing", "machine learning",
    "deep learning", "neural network", "statistical", "bayesian", "econometric",
    "quasi-experimental", "difference-in-differences", "protocol", "assay",
    "spectroscopy", "sequencing", "imaging", "telemetry", "sensor", "retrieval",
    "fine-tuning", "prompting", "evaluation",
)

APPLICATION_CUES: tuple[str, ...] = (
    "implementation", "deployment", "clinical", "policy", "governance", "planning",
    "regulation", "regulatory", "management", "mitigation", "adaptation",
    "intervention", "infrastructure", "treatment", "therapy", "screening",
    "adoption", "access", "equity", "inclusion", "sustainability", "design",
    "monitoring", "surveillance", "safety", "risk", "healthcare", "public",
    "urban", "industrial", "commercial", "education", "financial", "banking",
    "payment", "workflow", "operational", "decision support", "field",
)

THEORETICAL_CUES: tuple[str, ...] = (
    "theory", "theoretical", "mechanism", "conceptual", "framework", "paradigm",
    "ontology", "epistemology", "causality", "dynamics", "equilibrium", "topology",
    "thermodynamics", "kinetics", "evolution", "plasticity", "emergence",
    "normative", "ethics", "ethical", "governance", "pluralism", "determinants",
)


# =============================================================================
# Safe Field Extractors & Corpus Merging / Deduplication
# =============================================================================

def _safe_str(val: Any) -> str:
    if val is None:
        return ""
    return str(val).strip()


def _clean_doi(val: Any) -> str:
    s = _safe_str(val)
    if not s:
        return ""
    s = re.sub(r"^https?://(dx\.)?doi\.org/", "", s, flags=re.IGNORECASE)
    return s.strip().rstrip(".")


def _extract_year(w: dict[str, Any]) -> int | None:
    y = w.get("publication_year") or w.get("year")
    if y is None:
        return None
    try:
        yi = int(y)
        return yi if 1900 <= yi <= 2035 else None
    except (ValueError, TypeError):
        return None


def _extract_citations(w: dict[str, Any]) -> int:
    c = w.get("cited_by_count")
    if c is None:
        c = w.get("citations")
    try:
        return max(0, int(c or 0))
    except (ValueError, TypeError):
        return 0


def _extract_authors(w: dict[str, Any]) -> list[str]:
    out: list[str] = []
    for a in w.get("authors") or []:
        if isinstance(a, dict):
            nm = _safe_str(a.get("name") or a.get("display_name") or a.get("raw_author_name"))
            if nm:
                out.append(nm)
        elif isinstance(a, str) and a.strip():
            out.append(a.strip())
    return out


def _extract_primary_id(w: dict[str, Any]) -> str:
    """Return canonical verifiable identifier string (DOI > PMID > arXiv > ID)."""
    doi = _clean_doi(w.get("doi"))
    if doi:
        return doi
    pmid = _safe_str(w.get("pmid"))
    if pmid:
        return pmid if pmid.upper().startswith("PMID:") else f"PMID:{pmid}"
    arxiv = _safe_str(w.get("arxiv_id"))
    if arxiv:
        return arxiv if arxiv.lower().startswith("arxiv:") else f"arXiv:{arxiv}"
    return _safe_str(w.get("id"))


def _extract_paper_url(w: dict[str, Any]) -> str:
    doi = _clean_doi(w.get("doi"))
    if doi:
        return f"https://doi.org/{doi}"
    pmid = _safe_str(w.get("pmid")).replace("PMID:", "").replace("pmid:", "").strip()
    if pmid:
        return f"https://pubmed.ncbi.nlm.nih.gov/{pmid}/"
    arxiv = _safe_str(w.get("arxiv_id")).replace("arXiv:", "").replace("arxiv:", "").strip()
    if arxiv:
        return f"https://arxiv.org/abs/{arxiv}"
    return _safe_str(w.get("oa_url") or w.get("id"))


def load_and_merge_corpora(paths: list[Path]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """Load one or more normalized corpus JSON files and deduplicate works cleanly."""
    merged: list[dict[str, Any]] = []
    seen_keys: set[str] = set()
    queries: list[str] = []
    sources: list[str] = []

    for p in paths:
        if not p.exists():
            raise FileNotFoundError(f"Input corpus file not found: {p}")
        raw = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            meta = raw.get("metadata") or {}
            q = _safe_str(meta.get("query") or meta.get("topic"))
            if q and q not in queries:
                queries.append(q)
            src = _safe_str(meta.get("source"))
            if src and src not in sources:
                sources.append(src)
            works = raw.get("works") or []
        elif isinstance(raw, list):
            works = raw
        else:
            raise ValueError(f"Unsupported JSON root structure in {p}")

        for w in works:
            if not isinstance(w, dict):
                continue
            doi = _clean_doi(w.get("doi")).lower()
            pmid = _safe_str(w.get("pmid")).lower()
            arxiv = _safe_str(w.get("arxiv_id")).lower()
            wid = _safe_str(w.get("id")).lower()
            title_norm = re.sub(r"[^a-z0-9]+", "", _safe_str(w.get("title")).lower())

            keys = []
            if doi:
                keys.append(f"doi:{doi}")
            if pmid:
                keys.append(f"pmid:{pmid}")
            if arxiv:
                keys.append(f"arxiv:{arxiv}")
            if wid:
                keys.append(f"id:{wid}")
            if len(title_norm) >= 20:
                keys.append(f"title:{title_norm}")

            if any(k in seen_keys for k in keys):
                continue
            for k in keys:
                seen_keys.add(k)
            merged.append(w)

    meta_summary = {
        "topic": "; ".join(queries) if queries else "Interdisciplinary Research Corpus",
        "sources": sources or ["corpus"],
        "input_files": [str(p) for p in paths],
    }
    return merged, meta_summary


def load_thesaurus(thesaurus_path: Path | None) -> tuple[dict[str, str], set[str]]:
    """Load optional domain thesaurus JSON: {'synonyms': {...}, 'stopwords': [...]}."""
    synonyms: dict[str, str] = {}
    extra_stops: set[str] = set()
    if thesaurus_path is None:
        return synonyms, extra_stops
    if not thesaurus_path.exists():
        raise FileNotFoundError(f"Thesaurus file not found: {thesaurus_path}")
    raw = json.loads(thesaurus_path.read_text(encoding="utf-8"))
    if not isinstance(raw, dict):
        raise ValueError("Thesaurus JSON must be an object with optional 'synonyms' and 'stopwords' keys.")
    for k, v in (raw.get("synonyms") or {}).items():
        ks = _safe_str(k).lower()
        vs = _safe_str(v).lower()
        if ks and vs:
            synonyms[ks] = vs
    for sw in raw.get("stopwords") or []:
        s = _safe_str(sw).lower()
        if s:
            extra_stops.add(s)
    return synonyms, extra_stops


# =============================================================================
# Domain-Agnostic Term Extraction, Singularization & Phrase Selection
# =============================================================================

def _singularize_word(word: str) -> str:
    """Gentle domain-agnostic English plural normalization."""
    if len(word) <= 4:
        return word
    if word.endswith(("ss", "us", "is", "os", "ics")):
        return word
    if word.endswith("ies") and len(word) > 5:
        return word[:-3] + "y"
    if word.endswith(("ches", "shes", "xes", "zes")) and len(word) > 5:
        return word[:-2]
    if word.endswith("s") and not word.endswith(("as", "es", "ys")) and len(word) > 4:
        return word[:-1]
    if word.endswith("es") and len(word) > 5 and word[-3] not in "aeiou":
        # e.g. policies -> policy handled by ies; variables -> variable
        if word.endswith(("bles", "cles", "dles", "gles", "ples", "tles", "ates", "ites", "otes", "utes", "ages", "imes", "ines", "ones", "ures", "ases", "ises", "oses", "uses", "ives", "aves", "oves", "aces", "ices", "oces", "uces", "ades", "ides", "odes", "udes", "akes", "ikes", "okes", "ukes", "ales", "iles", "oles", "ules", "ames", "anes", "apes", "ares", "ires", "ores", "ates")):
            return word[:-1]
    return word


def _normalize_term(
    raw: str,
    synonyms: dict[str, str],
    stopwords: set[str],
) -> str | None:
    if not raw or not isinstance(raw, str):
        return None
    s = raw.strip().lower()
    # Drop OpenAlex / Wikipedia parenthetical disambiguations like "State (computer science)"
    if "(" in s and ")" in s:
        s = re.sub(r"\s*\([^)]*\)", "", s).strip()
    s = re.sub(r"[‐‑‒–—]", "-", s)
    s = re.sub(r"\s+", " ", s)
    s = s.strip(".,;:!?\"'()[]{}/\\")
    if not s or len(s) < 3 or len(s) > 60:
        return None
    if re.search(r"\b\d{4}\b", s) or re.match(r"^[\d\W]+$", s):
        return None
    if s in synonyms:
        s = synonyms[s]
    # Singularize last word cleanly for deduplication (always singularize multi-word phrases)
    words = s.split(" ")
    if len(words) > 5:
        return None
    if len(words) >= 2 or words[-1] not in stopwords:
        sing = " ".join(words[:-1] + [_singularize_word(words[-1])])
        if sing in synonyms:
            s = synonyms[sing]
        else:
            s = sing
    if s in synonyms:
        s = synonyms[s]
    if s in stopwords or all(w in FUNCTION_WORDS or w in stopwords for w in s.split(" ")):
        return None
    # Reject leading/trailing function words
    toks = s.split(" ")
    if toks[0] in FUNCTION_WORDS or toks[-1] in FUNCTION_WORDS:
        return None
    return s


def _extract_ngrams_from_text(text: str, stopwords: set[str]) -> set[str]:
    """Extract clean candidate bi-grams and tri-grams from title/abstract text."""
    if not text:
        return set()
    # Strip copyright tails & URLs
    clean = re.sub(r"https?://\S+", " ", text)
    clean = re.sub(r"©.*$", " ", clean)
    # Split on clause punctuation so phrases never bridge sentences/clauses
    clauses = re.split(r"[.,;:!?()\[\]{}\"“”/\n\r]+", clean)
    phrases: set[str] = set()
    token_re = re.compile(r"[a-zA-Z][a-zA-Z0-9\-]{1,}")

    for clause in clauses:
        raw_toks = [t.lower().strip("-") for t in token_re.findall(clause)]
        # Break into contiguous content-word runs (allow single internal hyphenated word)
        runs: list[list[str]] = []
        cur: list[str] = []
        for tok in raw_toks:
            if (
                len(tok) < 2
                or tok in FUNCTION_WORDS
                or tok.isdigit()
                or re.match(r"^\d", tok)
            ):
                if len(cur) >= 2:
                    runs.append(cur)
                cur = []
            else:
                cur.append(tok)
        if len(cur) >= 2:
            runs.append(cur)

        for run in runs:
            L = len(run)
            for n_gram in (2, 3):
                for i in range(L - n_gram + 1):
                    seg = run[i : i + n_gram]
                    # Avoid phrases made solely of generic academic words
                    if all(w in stopwords for w in seg):
                        continue
                    if seg[0] in stopwords and n_gram == 2:
                        continue
                    phrase = " ".join(seg[:-1] + [_singularize_word(seg[-1])])
                    if 5 <= len(phrase) <= 50 and phrase not in stopwords:
                        phrases.add(phrase)
    return phrases


def extract_corpus_terms(
    works: list[dict[str, Any]],
    synonyms: dict[str, str],
    extra_stops: set[str],
) -> tuple[list[set[str]], dict[str, list[int]], dict[str, int]]:
    """
    Domain-agnostic hybrid extraction:
    1. Explicit author keywords + normalized short OpenAlex/MeSH topics + high-confidence concepts.
    2. Corpus-wide high-DF bi-gram & tri-gram mining from titles + abstracts.
    3. Canonical synonym folding & subsumed sub-phrase pruning.
    """
    stopwords = UNIVERSAL_STOP_TERMS | extra_stops
    n_works = len(works)

    explicit_per_doc: list[set[str]] = []
    ngram_per_doc: list[set[str]] = []
    ngram_df: Counter[str] = Counter()
    explicit_df: Counter[str] = Counter()

    for w in works:
        exp_terms: set[str] = set()
        # 1. Explicit keywords
        for kw in w.get("keywords") or []:
            raw = kw.get("display_name") or kw.get("name") if isinstance(kw, dict) else kw
            canon = _normalize_term(_safe_str(raw), synonyms, stopwords)
            if canon:
                exp_terms.add(canon)

        # 2. Topics (use concise topic names or split compound 'X and Y' names cleanly)
        for tp in w.get("topics") or []:
            raw_tp = _safe_str(tp.get("name") if isinstance(tp, dict) else tp)
            if not raw_tp:
                continue
            parts = re.split(r"\s+and\s+|[,:;]", raw_tp, flags=re.IGNORECASE)
            for part in parts:
                canon = _normalize_term(part, synonyms, stopwords)
                if canon and len(canon.split(" ")) <= 4:
                    exp_terms.add(canon)

        # 3. High-confidence specific concepts (if present in OpenAlex exports)
        for cp in w.get("concepts") or []:
            if isinstance(cp, dict):
                score = float(cp.get("score") or 0.0)
                level = int(cp.get("level") or 0)
                raw_cp = _safe_str(cp.get("name") or cp.get("display_name"))
                if level >= 2 and score >= 0.55 and "(" not in raw_cp:
                    canon = _normalize_term(raw_cp, synonyms, stopwords)
                    if canon:
                        exp_terms.add(canon)

        explicit_per_doc.append(exp_terms)
        for t in exp_terms:
            explicit_df[t] += 1

        # 4. Title + abstract bi-grams & tri-grams
        title = _safe_str(w.get("title"))
        abstract = _safe_str(w.get("abstract"))
        ng_set = _extract_ngrams_from_text(f"{title}. {abstract}", stopwords)
        # Apply user synonyms to mined n-grams too
        ng_norm: set[str] = set()
        for ng in ng_set:
            mapped = synonyms.get(ng, ng)
            if mapped not in stopwords:
                ng_norm.add(mapped)
        ngram_per_doc.append(ng_norm)
        for ng in ng_norm:
            ngram_df[ng] += 1

    # Promote corpus-significant multi-word n-grams (DF >= max(2, 1.5% of corpus))
    ng_min_df = max(2, int(round(n_works * 0.015)))
    # Keep top 160 strongest multi-word n-grams (favoring tri-grams & clean bi-grams)
    strong_ngrams = {
        ng for ng, df in ngram_df.most_common(180)
        if df >= ng_min_df
    }

    # Combine explicit terms + promoted n-grams per work
    doc_terms: list[set[str]] = []
    combined_df: Counter[str] = Counter()
    for exp_t, ng_t in zip(explicit_per_doc, ngram_per_doc):
        merged_t = exp_t | (ng_t & strong_ngrams)
        doc_terms.append(merged_t)
        for t in merged_t:
            combined_df[t] += 1

    # Suppress redundant sub-phrases that almost exclusively appear inside a longer phrase
    # e.g., if "heat island" appears in 90 docs and "urban heat island" appears in 85 of them -> prune "heat island"
    all_terms = [t for t, c in combined_df.items() if c >= 2]
    all_terms.sort(key=lambda t: (-len(t.split(" ")), -combined_df[t]))
    pruned: set[str] = set()
    longer_terms = [t for t in all_terms if len(t.split(" ")) >= 2]
    for short_t in all_terms:
        if short_t in pruned:
            continue
        sw = short_t.split(" ")
        for long_t in longer_terms:
            if len(long_t.split(" ")) <= len(sw):
                continue
            if f" {short_t} " in f" {long_t} ":
                if combined_df[long_t] >= 0.72 * combined_df[short_t]:
                    pruned.add(short_t)
                    break

    term_docs: dict[str, list[int]] = defaultdict(list)
    cleaned_doc_terms: list[set[str]] = []
    for idx, tset in enumerate(doc_terms):
        kept = {t for t in tset if t not in pruned}
        cleaned_doc_terms.append(kept)
        for t in kept:
            term_docs[t].append(idx)

    term_occ = {t: len(dlist) for t, dlist in term_docs.items()}
    return cleaned_doc_terms, term_docs, term_occ


# =============================================================================
# Pure-Stdlib VOSviewer Math: Louvain Modularity + VOS LinLog 2D Layout
# =============================================================================

def _louvain_communities_stdlib(
    n: int,
    adj: list[dict[int, float]],
    resolution: float = 1.0,
    seed: int = 42,
) -> tuple[list[int], float]:
    """
    Deterministic pure-Python 2-phase Louvain modularity optimization (Blondel et al., 2008)
    over undirected weighted adjacency lists.
    """
    if n == 0:
        return [], 0.0
    if n == 1:
        return [1], 0.0

    rng = random.Random(seed)
    two_m = sum(sum(nbrs.values()) for nbrs in adj)
    if two_m <= 0.0:
        return [1] * n, 0.0

    def compute_modularity(labels: list[int]) -> float:
        comm_nodes: dict[int, list[int]] = defaultdict(list)
        for i, c in enumerate(labels):
            comm_nodes[c].append(i)
        q = 0.0
        for members in comm_nodes.values():
            mset = set(members)
            in_w = 0.0
            tot_w = 0.0
            for u in members:
                for v, w in adj[u].items():
                    tot_w += w
                    if v in mset:
                        in_w += w
            q += (in_w / two_m) - resolution * ((tot_w / two_m) ** 2)
        return q

    # Hierarchical Louvain
    cur_n = n
    cur_adj: list[dict[int, float]] = [dict(d) for d in adj]
    node_to_orig: list[list[int]] = [[i] for i in range(n)]
    final_labels = list(range(n))

    for _level in range(12):
        deg = [sum(cur_adj[i].values()) for i in range(cur_n)]
        comm = list(range(cur_n))
        sigma_tot = list(deg)
        order = list(range(cur_n))
        rng.shuffle(order)

        moved_any_level = False
        for _pass in range(40):
            moved = False
            for i in order:
                c_old = comm[i]
                ki = deg[i]
                if ki <= 0.0:
                    continue
                # Weight from i to each neighboring community (excluding self-loop)
                c_weights: dict[int, float] = defaultdict(float)
                self_loop = cur_adj[i].get(i, 0.0)
                for j, w in cur_adj[i].items():
                    if j == i:
                        continue
                    c_weights[comm[j]] += w

                # Temporarily remove i from c_old
                sigma_tot[c_old] -= ki
                k_i_old = c_weights.get(c_old, 0.0)
                best_c = c_old
                best_gain = 0.0

                # Evaluate moving i into each candidate neighboring community
                # Exact Blondel et al. (2008) modularity gain (half-delta Q):
                # (k_i_in - k_i_old)/two_m - resolution * k_i * (sigma_tot[c_cand] - sigma_tot[c_old]) / two_m^2
                for c_cand, k_i_in in sorted(c_weights.items()):
                    if c_cand == c_old:
                        continue
                    gain = (k_i_in - k_i_old) / two_m - resolution * ki * (sigma_tot[c_cand] - sigma_tot[c_old]) / (two_m * two_m)
                    if gain > best_gain + 1e-12:
                        best_gain = gain
                        best_c = c_cand

                comm[i] = best_c
                sigma_tot[best_c] += ki
                if best_c != c_old:
                    moved = True
                    moved_any_level = True
            if not moved:
                break

        if not moved_any_level:
            break

        # Renumber communities compactly
        unique_c = sorted(set(comm))
        remap = {c: idx for idx, c in enumerate(unique_c)}
        comm = [remap[c] for c in comm]

        # Project back to original nodes
        new_node_to_orig: list[list[int]] = [[] for _ in range(len(unique_c))]
        for super_u, cid in enumerate(comm):
            for orig_u in node_to_orig[super_u]:
                final_labels[orig_u] = cid
                new_node_to_orig[cid].append(orig_u)

        if len(unique_c) == cur_n or len(unique_c) <= 1:
            break

        # Phase 2: contract communities into super-nodes
        next_adj: list[dict[int, float]] = [defaultdict(float) for _ in range(len(unique_c))]
        for u in range(cur_n):
            cu = comm[u]
            for v, w in cur_adj[u].items():
                cv = comm[v]
                next_adj[cu][cv] += w

        cur_n = len(unique_c)
        cur_adj = [dict(d) for d in next_adj]
        node_to_orig = new_node_to_orig

    # Enforce minimum cluster size (merge tiny < min_cl clusters into strongest neighbor cluster)
    min_cl = max(3, n // 18)
    groups: dict[int, set[int]] = defaultdict(set)
    for i, c in enumerate(final_labels):
        groups[c].add(i)

    big = [g for g in groups.values() if len(g) >= min_cl]
    small = [g for g in groups.values() if len(g) < min_cl]
    if not big:
        big = list(groups.values())
        small = []
    for sm in small:
        for u in sm:
            best_idx = 0
            best_conn = -1.0
            for bi, bg in enumerate(big):
                conn = sum(adj[u].get(v, 0.0) for v in bg)
                if conn > best_conn:
                    best_conn = conn
                    best_idx = bi
            big[best_idx].add(u)

    # Sort descending by cluster size (classic VOSviewer numbering: Cluster 1 = largest)
    big.sort(key=lambda g: (-len(g), min(g)))
    out_labels = [1] * n
    for cid, members in enumerate(big, start=1):
        for u in members:
            out_labels[u] = cid

    mod_q = compute_modularity(out_labels) if len(big) > 1 else 0.0
    return out_labels, mod_q


def _vos_layout_stdlib(
    n: int,
    S: list[list[float]],
    clusters: list[int],
    seed: int = 42,
    n_restarts: int = 3,
) -> list[tuple[float, float]]:
    """
    Pure-Python VOS LinLog attraction-repulsion layout optimizer:
    Minimizes V(X) = sum_{i<j} [ 0.5 * s_ij * ||x_i - x_j||^2 - log(||x_i - x_j||) ]
    via momentum gradient descent, closed-form 2D PCA rotation, overlap separation,
    and normalization into [-1.0, 1.0].
    """
    if n == 0:
        return []
    if n == 1:
        return [(0.0, 0.0)]

    # Normalize similarity matrix + subtle intra-cluster cohesion (+10%)
    total_s = 0.0
    for i in range(n):
        for j in range(i + 1, n):
            total_s += 2.0 * S[i][j]
    mean_s = total_s / max(1, n * (n - 1))
    scale = (1.0 / mean_s) if mean_s > 0.0 else 1.0

    S_eff = [[0.0] * n for _ in range(n)]
    eff_sum = 0.0
    for i in range(n):
        ci = clusters[i]
        for j in range(i + 1, n):
            same = 1.0 if ci == clusters[j] else 0.0
            v = (S[i][j] * scale) * (1.0 + 0.12 * same) + 0.04 * same
            S_eff[i][j] = v
            S_eff[j][i] = v
            eff_sum += 2.0 * v
    eff_mean = eff_sum / max(1, n * (n - 1))
    if eff_mean > 0.0:
        inv_m = 1.0 / eff_mean
        for i in range(n):
            for j in range(n):
                S_eff[i][j] *= inv_m

    unique_cl = sorted(set(clusters))
    cl_angles = {c: 2.0 * math.pi * idx / max(1, len(unique_cl)) for idx, c in enumerate(unique_cl)}
    rng = random.Random(seed)
    eps = 1e-4

    best_coords: list[tuple[float, float]] = [(0.0, 0.0)] * n
    best_energy = float("inf")

    for r in range(n_restarts):
        xs = [0.0] * n
        ys = [0.0] * n
        angle_off = r * 0.85
        for i in range(n):
            ang = cl_angles[clusters[i]] + angle_off + rng.gauss(0.0, 0.35)
            rad = 1.15 + rng.gauss(0.0, 0.32)
            xs[i] = rad * math.cos(ang)
            ys[i] = rad * math.sin(ang)

        vx = [0.0] * n
        vy = [0.0] * n
        lr = 0.035 / max(1.0, math.sqrt(n / 25.0))
        momentum = 0.78

        for it in range(280):
            gx = [0.0] * n
            gy = [0.0] * n
            for i in range(n):
                xi, yi = xs[i], ys[i]
                row_s = S_eff[i]
                gxi = 0.0
                gyi = 0.0
                for j in range(i + 1, n):
                    dx = xi - xs[j]
                    dy = yi - ys[j]
                    d2 = dx * dx + dy * dy + eps
                    coeff = row_s[j] - (1.0 / d2)
                    fx = coeff * dx
                    fy = coeff * dy
                    gxi += fx
                    gyi += fy
                    gx[j] -= fx
                    gy[j] -= fy
                gx[i] += gxi
                gy[i] += gyi

            # Adaptive step decay + gradient clipping for stability
            step = lr * (0.992 ** it)
            mx = sum(xs) / n
            my = sum(ys) / n
            for i in range(n):
                gi_x = gx[i] + 0.02 * (xs[i] - mx)
                gi_y = gy[i] + 0.02 * (ys[i] - my)
                gnorm = math.hypot(gi_x, gi_y)
                if gnorm > 12.0:
                    gi_x *= 12.0 / gnorm
                    gi_y *= 12.0 / gnorm
                vx[i] = momentum * vx[i] - step * gi_x
                vy[i] = momentum * vy[i] - step * gi_y
                xs[i] += vx[i]
                ys[i] += vy[i]

        # Evaluate final VOS energy
        energy = 0.0
        for i in range(n):
            xi, yi = xs[i], ys[i]
            row_s = S_eff[i]
            for j in range(i + 1, n):
                dx = xi - xs[j]
                dy = yi - ys[j]
                d2 = dx * dx + dy * dy + eps
                energy += 0.5 * row_s[j] * d2 - 0.5 * math.log(d2)
        if energy < best_energy:
            best_energy = energy
            best_coords = list(zip(xs, ys))

    # Center at origin
    mx = sum(p[0] for p in best_coords) / n
    my = sum(p[1] for p in best_coords) / n
    pts = [[p[0] - mx, p[1] - my] for p in best_coords]

    # Closed-form 2D PCA rotation so principal axis aligns horizontally
    cxx = sum(p[0] * p[0] for p in pts) / n
    cyy = sum(p[1] * p[1] for p in pts) / n
    cxy = sum(p[0] * p[1] for p in pts) / n
    theta = 0.5 * math.atan2(2.0 * cxy, cxx - cyy)
    ct, st = math.cos(-theta), math.sin(-theta)
    rot = [[p[0] * ct - p[1] * st, p[0] * st + p[1] * ct] for p in pts]

    # Deterministic reflection sign (put Cluster 1 centroid on left/upper side)
    c1_pts = [rot[i] for i in range(n) if clusters[i] == 1]
    if c1_pts:
        if sum(p[0] for p in c1_pts) > 0:
            for p in rot:
                p[0] = -p[0]
        if sum(p[1] for p in c1_pts) < 0:
            for p in rot:
                p[1] = -p[1]

    # Soft tanh compression of extreme outliers
    std_x = math.sqrt(sum(p[0] * p[0] for p in rot) / n) or 1.0
    std_y = math.sqrt(sum(p[1] * p[1] for p in rot) / n) or 1.0
    for p in rot:
        p[0] = 2.5 * math.tanh(p[0] / (2.5 * std_x))
        p[1] = 2.1 * math.tanh(p[1] / (2.1 * std_y))

    # Initial normalization into [-1.0, 1.0] x [-0.72, 0.72] (landscape aspect inside [-1, 1])
    max_x = max(abs(p[0]) for p in rot) or 1.0
    max_y = max(abs(p[1]) for p in rot) or 1.0
    for p in rot:
        p[0] = (p[0] / max_x) * 0.96
        p[1] = (p[1] / max_y) * 0.70

    # Gentle deterministic minimum-distance node repulsion so circles never overlap
    min_sep = 0.115 if n <= 65 else 0.102
    for _ in range(140):
        moved = False
        for i in range(n):
            for j in range(i + 1, n):
                dx = rot[i][0] - rot[j][0]
                dy = rot[i][1] - rot[j][1]
                d = math.hypot(dx, dy)
                if d < min_sep:
                    if d < 1e-6:
                        dx = 0.01 * ((i % 3) - 1 or 1)
                        dy = 0.01 * ((j % 3) - 1 or -1)
                        d = math.hypot(dx, dy)
                    push = 0.5 * (min_sep - d) * 0.42
                    ux, uy = dx / d, dy / d
                    rot[i][0] += ux * push
                    rot[i][1] += uy * push
                    rot[j][0] -= ux * push
                    rot[j][1] -= uy * push
                    moved = True
        if not moved:
            break

    # Final recenter & strict normalization inside [-1.0, 1.0]
    mx = sum(p[0] for p in rot) / n
    my = sum(p[1] for p in rot) / n
    for p in rot:
        p[0] -= mx
        p[1] -= my
    max_x = max(abs(p[0]) for p in rot) or 1.0
    max_y = max(abs(p[1]) for p in rot) or 1.0
    return [
        (round((p[0] / max_x) * 0.98, 5), round((p[1] / max_y) * 0.72, 5))
        for p in rot
    ]


# =============================================================================
# Cluster Naming, Gap Classification & Structural-Hole Detector
# =============================================================================

def _auto_name_cluster(top_labels: list[str], cluster_id: int) -> str:
    """Create a concise, domain-agnostic title from a cluster's top 3 weighted terms."""
    clean = [t.strip().title() for t in top_labels[:4] if t.strip()]
    if not clean:
        return f"Cluster {cluster_id}"
    if len(clean) == 1:
        return clean[0]
    if len(clean) == 2:
        cand = f"{clean[0]} & {clean[1]}"
        return cand if len(cand) <= 54 else cand[:52] + "…"
    cand3 = f"{clean[0]}, {clean[1]} & {clean[2]}"
    if len(cand3) <= 54:
        return cand3
    cand2 = f"{clean[0]} & {clean[1]}"
    return cand2 if len(cand2) <= 54 else cand2[:52] + "…"


def _classify_structural_hole_category(term_a: str, term_b: str) -> str:
    """Classify a cross-cluster structural hole into canonical 4-category enum."""
    pair = f"{term_a} {term_b}".lower()
    if any(c in pair for c in METHODOLOGICAL_CUES):
        return "methodological"
    if any(c in pair for c in THEORETICAL_CUES):
        return "theoretical"
    if any(c in pair for c in APPLICATION_CUES):
        return "application"
    return "interdisciplinary"


def _detect_cross_cluster_holes(
    items: list[dict[str, Any]],
    C: list[list[int]],
    total_docs: int,
    cluster_name_map: dict[int, str],
    node_papers: dict[str, list[dict[str, Any]]],
) -> list[dict[str, Any]]:
    """
    Domain-agnostic structural-hole detector:
    Finds prominent, recent cross-cluster term pairs whose observed co-occurrence
    is sharply below document-independence expectation E_ij = (o_i * o_j) / N.
    """
    n = len(items)
    if n < 4 or total_docs < 5:
        return []

    occs = [it["weights"]["Occurrences"] for it in items]
    degrees = [it["weights"]["Links"] for it in items]
    years = [it["scores"]["Avg. pub. year"] for it in items]
    norm_c = [it["scores"]["Avg. norm. citations"] for it in items]

    y_min, y_max = min(years), max(years)
    y_span = max(0.5, y_max - y_min)
    sorted_nc = sorted(norm_c)
    nc_p95 = max(1.0, sorted_nc[min(n - 1, int(0.95 * n))])
    max_log_occ = math.log1p(max(occs)) or 1.0
    nbrs = [{j for j in range(n) if C[i][j] > 0} for i in range(n)]

    raw_cands: list[dict[str, Any]] = []
    for i in range(n):
        for j in range(i + 1, n):
            if items[i]["cluster"] == items[j]["cluster"]:
                continue
            obs = C[i][j]
            exp_val = (occs[i] * occs[j]) / max(1, total_docs)
            if exp_val < 0.65:
                continue
            oe_ratio = obs / exp_val
            if obs > 2 or oe_ratio >= 0.35:
                continue

            deficit = max(0.0, min(1.0, 1.0 - oe_ratio))
            if obs == 0:
                deficit = min(1.0, deficit + 0.10)

            prom = math.sqrt(math.log1p(occs[i]) * math.log1p(occs[j])) / max_log_occ
            shared = nbrs[i] & nbrs[j]
            aa_raw = sum(1.0 / math.log(2.0 + degrees[k]) for k in shared)
            shared_ranked = sorted(shared, key=lambda k: math.sqrt(C[i][k] * C[j][k]), reverse=True)
            shared_names = [items[k]["label"] for k in shared_ranked[:5]]

            avg_y = 0.5 * (years[i] + years[j])
            recency = max(0.0, min(1.0, (avg_y - y_min) / y_span))
            avg_nc = 0.5 * (norm_c[i] + norm_c[j])
            impact = max(0.0, min(1.0, avg_nc / nc_p95))

            raw_cands.append({
                "i": i, "j": j, "obs": obs, "exp": exp_val, "oe": oe_ratio,
                "deficit": deficit, "prom": prom, "aa_raw": aa_raw,
                "shared_count": len(shared), "shared_names": shared_names,
                "avg_y": avg_y, "recency": recency, "avg_nc": avg_nc, "impact": impact,
            })

    if not raw_cands:
        return []

    max_aa = max(c["aa_raw"] for c in raw_cands) or 1.0
    scored: list[dict[str, Any]] = []
    for c in raw_cands:
        aa_norm = min(1.0, c["aa_raw"] / max_aa)
        opp = (
            0.34 * c["deficit"]
            + 0.24 * c["prom"]
            + 0.18 * aa_norm
            + 0.14 * c["recency"]
            + 0.10 * c["impact"]
        )
        score_100 = round(min(99.5, opp * 100.0), 1)
        it_a, it_b = items[c["i"]], items[c["j"]]
        cat = _classify_structural_hole_category(it_a["label"], it_b["label"])
        sev = "high" if score_100 >= 70.0 else ("medium" if score_100 >= 55.0 else "low")
        ev_a = [p["evidence_id"] for p in node_papers.get(it_a["label"], [])[:3] if p.get("evidence_id")]
        ev_b = [p["evidence_id"] for p in node_papers.get(it_b["label"], [])[:3] if p.get("evidence_id")]
        bridges = ", ".join(c["shared_names"][:3]) if c["shared_names"] else "indirect corpus neighbors"

        scored.append({
            "rank": 0,
            "gap_category": cat,
            "severity": sev,
            "term_a": it_a["label"],
            "term_a_id": it_a["id"],
            "cluster_a": it_a["cluster"],
            "cluster_a_name": cluster_name_map[it_a["cluster"]],
            "term_a_occurrences": it_a["weights"]["Occurrences"],
            "term_b": it_b["label"],
            "term_b_id": it_b["id"],
            "cluster_b": it_b["cluster"],
            "cluster_b_name": cluster_name_map[it_b["cluster"]],
            "term_b_occurrences": it_b["weights"]["Occurrences"],
            "observed_cooccurrences": int(c["obs"]),
            "expected_cooccurrences": round(c["exp"], 2),
            "oe_ratio": round(c["oe"], 3),
            "deficit_ratio": round(c["deficit"], 3),
            "shared_bridge_count": c["shared_count"],
            "shared_bridge_neighbors": c["shared_names"],
            "avg_year_pair": round(c["avg_y"], 2),
            "avg_norm_citations_pair": round(c["avg_nc"], 2),
            "opportunity_score": score_100,
            "evidence_ids": {"term_a": ev_a, "term_b": ev_b},
            "rationale": (
                f"'{it_a['label']}' (C{it_a['cluster']}, n={it_a['weights']['Occurrences']}, avg {it_a['scores']['Avg. pub. year']:.1f}) "
                f"and '{it_b['label']}' (C{it_b['cluster']}, n={it_b['weights']['Occurrences']}, avg {it_b['scores']['Avg. pub. year']:.1f}) "
                f"co-occur {c['obs']} time(s) vs {c['exp']:.1f} expected (O/E={c['oe']:.2f}) despite sharing "
                f"{c['shared_count']} mediating terms ({bridges})."
            ),
        })

    scored.sort(key=lambda x: (-x["opportunity_score"], x["observed_cooccurrences"], -x["expected_cooccurrences"]))
    # Diversify so no single term consumes > 3 of top 25 slots
    selected: list[dict[str, Any]] = []
    usage: Counter[str] = Counter()
    for row in scored:
        if usage[row["term_a"]] >= 3 or usage[row["term_b"]] >= 3:
            continue
        usage[row["term_a"]] += 1
        usage[row["term_b"]] += 1
        row["rank"] = len(selected) + 1
        selected.append(row)
        if len(selected) >= 25:
            break
    return selected


# =============================================================================
# Main Model Builder
# =============================================================================

def build_model(
    works: list[dict[str, Any]],
    corpus_meta: dict[str, Any],
    min_occurrences: int,
    max_terms: int = 75,
    resolution: float = 1.0,
    synonyms: dict[str, str] | None = None,
    extra_stops: set[str] | None = None,
    seed: int = 42,
) -> dict[str, Any]:
    """Build complete domain-agnostic VOSviewer scientometric model using pure stdlib."""
    synonyms = synonyms or {}
    extra_stops = extra_stops or set()

    # 1. Corpus annual trends & year-mean citations for VOSviewer normalized citations
    year_cites: dict[int, list[int]] = defaultdict(list)
    year_counts: Counter[int] = Counter()
    year_facet_counts: dict[int, Counter[str]] = defaultdict(Counter)
    facet_totals: Counter[str] = Counter()

    for w in works:
        y = _extract_year(w)
        c = _extract_citations(w)
        if y is not None:
            year_counts[y] += 1
            year_cites[y].append(c)
            facets = w.get("query_facets") or ["primary"]
            if isinstance(facets, str):
                facets = [facets]
            primary_f = _safe_str(facets[0]) or "primary"
            year_facet_counts[y][primary_f] += 1
            for f in facets:
                facet_totals[_safe_str(f) or "primary"] += 1

    years_sorted = sorted(year_counts.keys())
    year_mean_cites = {
        y: (sum(vals) / len(vals) if vals and sum(vals) > 0 else 1.0)
        for y, vals in year_cites.items()
    }
    annual_trends = []
    for y in years_sorted:
        vals = sorted(year_cites[y])
        med = vals[len(vals) // 2] if vals else 0
        annual_trends.append({
            "year": y,
            "publications": int(year_counts[y]),
            "total_citations": int(sum(vals)),
            "mean_citations": round(sum(vals) / max(1, len(vals)), 2),
            "median_citations": float(med),
            "facets": dict(year_facet_counts[y]),
        })

    # 2. Term extraction & transparent --min-occurrences step-down if < 15 terms qualify
    doc_terms, term_docs, term_occ = extract_corpus_terms(works, synonyms, extra_stops)
    requested_min_occ = max(1, int(min_occurrences))
    eff_min_occ = requested_min_occ
    stepped_down = False

    candidates = [t for t, c in term_occ.items() if c >= eff_min_occ]
    while len(candidates) < 15 and eff_min_occ > 2:
        eff_min_occ -= 1
        candidates = [t for t, c in term_occ.items() if c >= eff_min_occ]
        stepped_down = True
    if len(candidates) < 8 and eff_min_occ > 1:
        eff_min_occ = 1
        candidates = [t for t, c in term_occ.items() if c >= eff_min_occ]
        stepped_down = True

    # Sort descending by occurrences, prefer multi-word substantive phrases on ties
    candidates.sort(key=lambda t: (-term_occ[t], -len(t.split(" ")), t))
    if len(candidates) > max_terms:
        candidates = candidates[:max_terms]
        eff_min_occ = min(term_occ[t] for t in candidates)

    selected_set = set(candidates)

    # 3. Full-counting co-occurrence matrix
    cooc: Counter[tuple[str, str]] = Counter()
    for tset in doc_terms:
        present = sorted(tset & selected_set)
        for u, v in combinations(present, 2):
            cooc[(u, v)] += 1

    # Extract giant connected component via pure-stdlib BFS
    raw_adj: dict[str, set[str]] = {t: set() for t in candidates}
    for (u, v), w in cooc.items():
        if w > 0:
            raw_adj[u].add(v)
            raw_adj[v].add(u)

    visited: set[str] = set()
    components: list[set[str]] = []
    for t in candidates:
        if t in visited:
            continue
        comp: set[str] = set()
        stack = [t]
        while stack:
            cur = stack.pop()
            if cur in comp:
                continue
            comp.add(cur)
            visited.add(cur)
            for nb in raw_adj[cur]:
                if nb not in comp:
                    stack.append(nb)
        components.append(comp)

    if components:
        largest_cc = max(components, key=len)
        terms_final = sorted(largest_cc, key=lambda t: (-term_occ[t], t))
    else:
        terms_final = []

    n = len(terms_final)
    t2i = {t: i for i, t in enumerate(terms_final)}

    C = [[0] * n for _ in range(n)]
    for (u, v), w in cooc.items():
        if u in t2i and v in t2i:
            i, j = t2i[u], t2i[v]
            C[i][j] = int(w)
            C[j][i] = int(w)

    tls = [sum(C[i]) for i in range(n)]
    two_m = float(sum(tls)) or 1.0
    links_cnt = [sum(1 for v in C[i] if v > 0) for i in range(n)]

    # 4. VOSviewer Association Strength: s_ij = c_ij / (w_i * w_j) (and 2m-scaled for Louvain/VOS)
    S = [[0.0] * n for _ in range(n)]
    adj_norm: list[dict[int, float]] = [{} for _ in range(n)]
    for i in range(n):
        for j in range(i + 1, n):
            if C[i][j] > 0 and tls[i] > 0 and tls[j] > 0:
                s_val = (two_m * C[i][j]) / (tls[i] * tls[j])
                S[i][j] = s_val
                S[j][i] = s_val
                adj_norm[i][j] = s_val
                adj_norm[j][i] = s_val

    # 5. Pure-Python Louvain Community Detection
    cluster_ids, modularity_q = _louvain_communities_stdlib(n, adj_norm, resolution=resolution, seed=seed)

    # 6. Pure-Python VOS 2D Layout normalized to [-1.0, 1.0]
    coords = _vos_layout_stdlib(n, S, cluster_ids, seed=seed, n_restarts=3)

    # 7. Per-node scores & verified matching papers
    max_yr_global = max(years_sorted) if years_sorted else 2026
    recent_cutoff = max_yr_global - 3  # Last ~4 years = emerging window

    items: list[dict[str, Any]] = []
    node_papers: dict[str, list[dict[str, Any]]] = {}

    for i, term in enumerate(terms_final):
        d_idxs = term_docs[term]
        yrs: list[int] = []
        cites: list[int] = []
        norm_cites: list[float] = []
        recent_n = 0
        papers_m: list[dict[str, Any]] = []

        for di in d_idxs:
            w = works[di]
            y = _extract_year(w)
            c = _extract_citations(w)
            if y is not None:
                yrs.append(y)
                if y >= recent_cutoff:
                    recent_n += 1
                norm_cites.append(c / year_mean_cites.get(y, 1.0))
            else:
                norm_cites.append(1.0)
            cites.append(c)
            papers_m.append({
                "title": _safe_str(w.get("title")),
                "year": y,
                "cited_by_count": c,
                "journal": _safe_str(w.get("journal")),
                "doi": _clean_doi(w.get("doi")),
                "pmid": _safe_str(w.get("pmid")),
                "arxiv_id": _safe_str(w.get("arxiv_id")),
                "evidence_id": _extract_primary_id(w),
                "url": _extract_paper_url(w),
                "authors": _extract_authors(w)[:4],
            })

        avg_y = sum(yrs) / len(yrs) if yrs else float(max_yr_global - 2)
        avg_c = sum(cites) / len(cites) if cites else 0.0
        avg_nc = sum(norm_cites) / len(norm_cites) if norm_cites else 1.0
        rec_share = recent_n / max(1, len(yrs))

        papers_m.sort(
            key=lambda p: (p["cited_by_count"] * (1.25 if (p["year"] or 0) >= recent_cutoff else 1.0), p["year"] or 0),
            reverse=True,
        )
        node_papers[term] = papers_m[:10]

        items.append({
            "id": i + 1,
            "label": term,
            "x": coords[i][0],
            "y": coords[i][1],
            "cluster": int(cluster_ids[i]),
            "weights": {
                "Links": int(links_cnt[i]),
                "Total link strength": int(tls[i]),
                "Occurrences": int(term_occ[term]),
            },
            "scores": {
                "Avg. pub. year": round(avg_y, 2),
                "Avg. citations": round(avg_c, 2),
                "Avg. norm. citations": round(avg_nc, 3),
            },
            "extra": {
                "recent_count": int(recent_n),
                "recent_share": round(rec_share, 3),
                "recent_window_start": int(recent_cutoff),
            },
        })

    # 8. Build Cluster Metadata
    cl_groups: dict[int, list[dict[str, Any]]] = defaultdict(list)
    for it in items:
        cl_groups[it["cluster"]].append(it)

    clusters_meta: list[dict[str, Any]] = []
    for cid in sorted(cl_groups.keys()):
        members = sorted(
            cl_groups[cid],
            key=lambda x: (-x["weights"]["Occurrences"], -x["weights"]["Total link strength"]),
        )
        cname = _auto_name_cluster([m["label"] for m in members], cid)
        color = VOS_CLUSTER_COLORS[(cid - 1) % len(VOS_CLUSTER_COLORS)]
        tot_occ = sum(m["weights"]["Occurrences"] for m in members) or 1
        w_yr = sum(m["scores"]["Avg. pub. year"] * m["weights"]["Occurrences"] for m in members) / tot_occ
        w_ct = sum(m["scores"]["Avg. citations"] * m["weights"]["Occurrences"] for m in members) / tot_occ
        w_nc = sum(m["scores"]["Avg. norm. citations"] * m["weights"]["Occurrences"] for m in members) / tot_occ

        cl_set = {m["label"] for m in members}
        scored_p: list[tuple[float, dict[str, Any]]] = []
        for wi, tset in enumerate(doc_terms):
            ov = len(tset & cl_set)
            if ov >= 2:
                w = works[wi]
                c = _extract_citations(w)
                y = _extract_year(w) or max_yr_global - 2
                sc = ov * 3.0 + math.log1p(c) * 1.4 + (0.6 if y >= recent_cutoff else 0.0)
                scored_p.append((sc, {
                    "title": _safe_str(w.get("title")),
                    "year": y,
                    "journal": _safe_str(w.get("journal")),
                    "cited_by_count": c,
                    "evidence_id": _extract_primary_id(w),
                    "doi": _clean_doi(w.get("doi")),
                    "authors": _extract_authors(w)[:4],
                    "matched_terms": sorted(tset & cl_set)[:6],
                }))
        scored_p.sort(key=lambda x: -x[0])

        clusters_meta.append({
            "cluster_id": cid,
            "name": cname,
            "color": color,
            "size": len(members),
            "total_occurrences": int(tot_occ),
            "avg_pub_year": round(w_yr, 2),
            "avg_citations": round(w_ct, 2),
            "avg_norm_citations": round(w_nc, 3),
            "top_terms": [
                {
                    "label": m["label"],
                    "occurrences": m["weights"]["Occurrences"],
                    "total_link_strength": m["weights"]["Total link strength"],
                    "avg_pub_year": m["scores"]["Avg. pub. year"],
                    "avg_citations": m["scores"]["Avg. citations"],
                    "avg_norm_citations": m["scores"]["Avg. norm. citations"],
                }
                for m in members[:10]
            ],
            "top_papers": [p for _, p in scored_p[:8]],
        })

    cl_name_map = {c["cluster_id"]: c["name"] for c in clusters_meta}
    for it in items:
        cid = it["cluster"]
        it["description"] = (
            f"<strong>{html.escape(it['label'])}</strong><br>"
            f"Cluster {cid}: {html.escape(cl_name_map[cid])}<br>"
            f"Occurrences: {it['weights']['Occurrences']} | "
            f"Links: {it['weights']['Links']} | "
            f"Total link strength: {it['weights']['Total link strength']}<br>"
            f"Avg. pub. year: {it['scores']['Avg. pub. year']:.2f} | "
            f"Avg. citations: {it['scores']['Avg. citations']:.1f} | "
            f"Avg. norm. citations: {it['scores']['Avg. norm. citations']:.2f}"
        )

    # 9. Links list
    links: list[dict[str, Any]] = []
    for i in range(n):
        for j in range(i + 1, n):
            if C[i][j] > 0:
                links.append({
                    "source_id": i + 1,
                    "target_id": j + 1,
                    "strength": int(C[i][j]),
                    "association_strength": round(S[i][j] / two_m, 6),
                })
    links.sort(key=lambda l: (-l["strength"], l["source_id"], l["target_id"]))

    # 10. Inter-cluster density matrix
    inter_cluster: list[dict[str, Any]] = []
    cids_sorted = sorted(cl_groups.keys())
    for idx_a, ca in enumerate(cids_sorted):
        na = [m["id"] - 1 for m in cl_groups[ca]]
        for cb in cids_sorted[idx_a:]:
            nb = [m["id"] - 1 for m in cl_groups[cb]]
            poss = (len(na) * (len(na) - 1) // 2) if ca == cb else (len(na) * len(nb))
            obs_l = 0
            sum_c = 0
            for ia in na:
                for ib in nb:
                    if ca == cb and ib <= ia:
                        continue
                    if C[ia][ib] > 0:
                        obs_l += 1
                        sum_c += C[ia][ib]
            inter_cluster.append({
                "cluster_a": ca,
                "cluster_a_name": cl_name_map[ca],
                "cluster_b": cb,
                "cluster_b_name": cl_name_map[cb],
                "is_intra": ca == cb,
                "observed_links": obs_l,
                "possible_links": poss,
                "link_density": round(obs_l / max(1, poss), 3),
                "total_cooccurrences": int(sum_c),
            })

    # 11. Structural Holes & Strategic Frontiers
    structural_holes = _detect_cross_cluster_holes(items, C, len(works), cl_name_map, node_papers)

    def _median(vals: list[float]) -> float:
        if not vals:
            return 0.0
        s = sorted(vals)
        m = len(s) // 2
        return s[m] if len(s) % 2 == 1 else 0.5 * (s[m - 1] + s[m])

    all_occ = [float(it["weights"]["Occurrences"]) for it in items]
    all_yr = [it["scores"]["Avg. pub. year"] for it in items]
    all_nc = [it["scores"]["Avg. norm. citations"] for it in items]
    med_occ = _median(all_occ)
    med_yr = _median(all_yr)
    med_nc = _median(all_nc)
    yr_span = max(0.5, (max(all_yr) - min(all_yr)) if all_yr else 1.0)
    yr_min_val = min(all_yr) if all_yr else 2020.0

    emerging = sorted(
        items,
        key=lambda x: (x["scores"]["Avg. pub. year"], x["extra"]["recent_share"], x["weights"]["Occurrences"]),
        reverse=True,
    )[:20]

    saturated = sorted(
        [it for it in items if it["weights"]["Occurrences"] >= med_occ and it["scores"]["Avg. pub. year"] <= med_yr],
        key=lambda x: (-x["weights"]["Occurrences"], x["scores"]["Avg. pub. year"]),
    )[:15]

    high_impact = sorted(
        items,
        key=lambda x: (x["scores"]["Avg. norm. citations"], x["scores"]["Avg. citations"]),
        reverse=True,
    )[:20]

    blue_ocean = sorted(
        [
            it for it in items
            if it["weights"]["Occurrences"] <= med_occ * 1.15
            and (it["scores"]["Avg. norm. citations"] >= med_nc or it["scores"]["Avg. pub. year"] >= med_yr + 0.3)
        ],
        key=lambda x: (
            (x["scores"]["Avg. norm. citations"] / max(0.2, med_nc)) * 0.55
            + ((x["scores"]["Avg. pub. year"] - yr_min_val) / yr_span) * 0.45
        ),
        reverse=True,
    )[:18]

    return {
        "metadata": {
            "topic": corpus_meta.get("topic") or "Research Corpus",
            "sources": corpus_meta.get("sources") or [],
            "total_works": len(works),
            "year_range": [min(years_sorted), max(years_sorted)] if years_sorted else [2015, 2026],
            "requested_min_occurrences": requested_min_occ,
            "effective_min_occurrences": int(eff_min_occ),
            "stepped_down": stepped_down,
            "num_items": n,
            "num_links": len(links),
            "total_link_strength": int(round(two_m / 2.0)),
            "network_density": round(len(links) / max(1, n * (n - 1) / 2), 4),
            "num_clusters": len(clusters_meta),
            "resolution": round(float(resolution), 3),
            "modularity_q": round(modularity_q, 4),
            "normalization_method": "VOSviewer Association Strength (s_ij = c_ij / (w_i * w_j))",
            "counting_method": "Full counting",
            "medians": {
                "occurrences": round(med_occ, 2),
                "avg_norm_citations": round(med_nc, 3),
                "avg_pub_year": round(med_yr, 2),
            },
        },
        "items": items,
        "links": links,
        "clusters": clusters_meta,
        "inter_cluster_matrix": inter_cluster,
        "structural_holes": structural_holes,
        "emerging_frontiers": [
            {
                "label": it["label"],
                "cluster": it["cluster"],
                "cluster_name": cl_name_map[it["cluster"]],
                "occurrences": it["weights"]["Occurrences"],
                "avg_pub_year": it["scores"]["Avg. pub. year"],
                "recent_share": it["extra"]["recent_share"],
                "avg_citations": it["scores"]["Avg. citations"],
                "avg_norm_citations": it["scores"]["Avg. norm. citations"],
            }
            for it in emerging
        ],
        "saturated_mature_topics": [
            {
                "label": it["label"],
                "cluster": it["cluster"],
                "cluster_name": cl_name_map[it["cluster"]],
                "occurrences": it["weights"]["Occurrences"],
                "avg_pub_year": it["scores"]["Avg. pub. year"],
                "recent_share": it["extra"]["recent_share"],
                "avg_citations": it["scores"]["Avg. citations"],
                "avg_norm_citations": it["scores"]["Avg. norm. citations"],
            }
            for it in saturated
        ],
        "high_impact_zones": [
            {
                "label": it["label"],
                "cluster": it["cluster"],
                "cluster_name": cl_name_map[it["cluster"]],
                "occurrences": it["weights"]["Occurrences"],
                "avg_citations": it["scores"]["Avg. citations"],
                "avg_norm_citations": it["scores"]["Avg. norm. citations"],
                "avg_pub_year": it["scores"]["Avg. pub. year"],
            }
            for it in high_impact
        ],
        "blue_ocean_topics": [
            {
                "label": it["label"],
                "cluster": it["cluster"],
                "cluster_name": cl_name_map[it["cluster"]],
                "occurrences": it["weights"]["Occurrences"],
                "avg_pub_year": it["scores"]["Avg. pub. year"],
                "avg_citations": it["scores"]["Avg. citations"],
                "avg_norm_citations": it["scores"]["Avg. norm. citations"],
            }
            for it in blue_ocean
        ],
        "temporal_trends": annual_trends,
        "facet_totals": dict(facet_totals),
        "node_papers": node_papers,
        "doc_terms": doc_terms,
    }


# =============================================================================
# Exporters: VOSviewer JSON, Map/Network TXT, Scopus CSV, RIS, Cluster JSON, HTML
# =============================================================================

def export_vosviewer_json(model: dict[str, Any], out_path: Path) -> None:
    payload = {
        "network": {
            "items": [
                {
                    "id": it["id"],
                    "label": it["label"],
                    "description": it["description"],
                    "x": it["x"],
                    "y": it["y"],
                    "cluster": it["cluster"],
                    "weights": it["weights"],
                    "scores": it["scores"],
                }
                for it in model["items"]
            ],
            "links": [
                {
                    "source_id": lk["source_id"],
                    "target_id": lk["target_id"],
                    "strength": lk["strength"],
                }
                for lk in model["links"]
            ],
        },
        "config": {
            "terminology": {
                "item": "keyword",
                "items": "keywords",
                "link": "co-occurrence link",
                "links": "co-occurrence links",
                "link_strength": "co-occurrence strength",
                "total_link_strength": "total link strength",
            },
            "color_schemes": {
                "cluster_colors": [
                    {"cluster": c["cluster_id"], "color": c["color"]}
                    for c in model["clusters"]
                ]
            },
            "clusters": [
                {"cluster": c["cluster_id"], "label": c["name"], "color": c["color"]}
                for c in model["clusters"]
            ],
        },
    }
    out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


def export_vosviewer_txt(model: dict[str, Any], map_path: Path, net_path: Path) -> None:
    headers = [
        "id", "label", "description", "x", "y", "cluster",
        "weight<Links>", "weight<Total link strength>", "weight<Occurrences>",
        "score<Avg. pub. year>", "score<Avg. citations>", "score<Avg. norm. citations>",
    ]
    lines = ["\t".join(headers)]
    for it in model["items"]:
        desc_clean = re.sub(r"[\t\r\n]+", " ", it["description"])
        lines.append("\t".join([
            str(it["id"]),
            it["label"].replace("\t", " "),
            desc_clean,
            f"{it['x']:.5f}",
            f"{it['y']:.5f}",
            str(it["cluster"]),
            str(it["weights"]["Links"]),
            str(it["weights"]["Total link strength"]),
            str(it["weights"]["Occurrences"]),
            f"{it['scores']['Avg. pub. year']:.2f}",
            f"{it['scores']['Avg. citations']:.2f}",
            f"{it['scores']['Avg. norm. citations']:.3f}",
        ]))
    map_path.write_text("\n".join(lines) + "\n", encoding="utf-8")

    net_lines = [f"{lk['source_id']}\t{lk['target_id']}\t{lk['strength']}" for lk in model["links"]]
    net_path.write_text("\n".join(net_lines) + ("\n" if net_lines else ""), encoding="utf-8")


def export_scopus_csv(works: list[dict[str, Any]], doc_terms: list[set[str]], out_path: Path) -> None:
    fieldnames = [
        "Authors", "Title", "Year", "Source title", "Cited by", "DOI",
        "Link", "Abstract", "Author Keywords", "Index Keywords", "Document Type", "Source",
    ]
    with out_path.open("w", encoding="utf-8-sig", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        for idx, w in enumerate(works):
            kws = [
                _safe_str(k.get("display_name") or k.get("name") if isinstance(k, dict) else k)
                for k in (w.get("keywords") or [])
            ]
            kws = [k for k in kws if k]
            dtype_raw = _safe_str(w.get("type")).lower()
            dtype = "Review" if "review" in dtype_raw else "Article"
            writer.writerow({
                "Authors": ", ".join(_extract_authors(w)),
                "Title": re.sub(r"\s+", " ", _safe_str(w.get("title"))),
                "Year": _extract_year(w) or "",
                "Source title": _safe_str(w.get("journal")),
                "Cited by": _extract_citations(w),
                "DOI": _clean_doi(w.get("doi")),
                "Link": _extract_paper_url(w),
                "Abstract": re.sub(r"\s+", " ", _safe_str(w.get("abstract"))),
                "Author Keywords": "; ".join(kws),
                "Index Keywords": "; ".join(sorted(doc_terms[idx])) if idx < len(doc_terms) else "",
                "Document Type": dtype,
                "Source": _safe_str(w.get("source_db")) or "OpenAlex",
            })


def export_ris(works: list[dict[str, Any]], doc_terms: list[set[str]], out_path: Path) -> None:
    chunks: list[str] = []
    for idx, w in enumerate(works):
        rec = ["TY  - JOUR"]
        title = re.sub(r"\s+", " ", _safe_str(w.get("title")))
        if title:
            rec.append(f"TI  - {title}")
        for au in _extract_authors(w):
            rec.append(f"AU  - {au}")
        y = _extract_year(w)
        if y:
            rec.append(f"PY  - {y}")
        journal = _safe_str(w.get("journal"))
        if journal:
            rec.append(f"JO  - {journal}")
            rec.append(f"T2  - {journal}")
        issn = _safe_str(w.get("issn"))
        if issn:
            rec.append(f"SN  - {issn}")
        doi = _clean_doi(w.get("doi"))
        if doi:
            rec.append(f"DO  - {doi}")
        url = _extract_paper_url(w)
        if url:
            rec.append(f"UR  - {url}")
        abstract = re.sub(r"\s+", " ", _safe_str(w.get("abstract")))
        if abstract:
            rec.append(f"AB  - {abstract}")
        if idx < len(doc_terms):
            for kw in sorted(doc_terms[idx]):
                rec.append(f"KW  - {kw}")
        rec.append(f"N1  - Cited by: {_extract_citations(w)}; ID: {_extract_primary_id(w)}")
        rec.append("ER  - ")
        chunks.append("\n".join(rec))
    out_path.write_text("\n\n".join(chunks) + ("\n" if chunks else ""), encoding="utf-8")


def export_cluster_analysis(model: dict[str, Any], out_path: Path) -> None:
    payload = {
        "metadata": model["metadata"],
        "clusters": model["clusters"],
        "inter_cluster_matrix": model["inter_cluster_matrix"],
        "structural_holes": model["structural_holes"],
        "emerging_frontiers": model["emerging_frontiers"],
        "saturated_mature_topics": model["saturated_mature_topics"],
        "high_impact_zones": model["high_impact_zones"],
        "blue_ocean_topics": model["blue_ocean_topics"],
        "temporal_trends": model["temporal_trends"],
        "facet_totals": model["facet_totals"],
    }
    out_path.write_text(json.dumps(payload, indent=2, ensure_ascii=False), encoding="utf-8")


# =============================================================================
# Self-Contained Offline Interactive VOSviewer HTML Explorer (Domain-Agnostic)
# =============================================================================

_HTML_TEMPLATE = r"""<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="UTF-8" />
<meta name="viewport" content="width=device-width, initial-scale=1.0" />
<title>VOSviewer Interactive Explorer — __TOPIC_TITLE__</title>
<style>
  :root {
    --bg: #f6f8fb; --panel: #ffffff; --border: #dce3ee;
    --ink: #0f172a; --muted: #475569; --accent: #1d4ed8; --hole: #db2777;
  }
  * { box-sizing: border-box; }
  html, body {
    margin: 0; padding: 0; height: 100%; overflow: hidden;
    font-family: -apple-system, BlinkMacSystemFont, "Segoe UI", Roboto, Helvetica, Arial, sans-serif;
    background: var(--bg); color: var(--ink);
  }
  .app { display: grid; grid-template-rows: 58px 1fr; height: 100vh; width: 100vw; }
  header {
    display: flex; align-items: center; justify-content: space-between; gap: 12px;
    padding: 0 16px; background: #0f172a; color: #f8fafc; border-bottom: 1px solid #1e293b; z-index: 20;
  }
  .brand { display: flex; align-items: center; gap: 9px; min-width: 0; }
  .brand-dot {
    width: 11px; height: 11px; border-radius: 50%; flex-shrink: 0;
    background: linear-gradient(135deg, #38bdf8, #facc15); box-shadow: 0 0 10px rgba(56,189,248,0.65);
  }
  .brand h1 { margin: 0; font-size: 14px; font-weight: 700; white-space: nowrap; overflow: hidden; text-overflow: ellipsis; max-width: 300px; }
  .stats-pill { font-size: 11.2px; color: #cbd5e1; background: #1e293b; padding: 3px 9px; border-radius: 999px; white-space: nowrap; }
  .mode-group { display: flex; background: #1e293b; border-radius: 8px; padding: 3px; gap: 2px; }
  .mode-btn {
    border: none; background: transparent; color: #cbd5e1; padding: 6px 10px; border-radius: 6px;
    font-size: 11.8px; font-weight: 600; cursor: pointer; white-space: nowrap; transition: all 0.14s;
  }
  .mode-btn:hover { color: #fff; background: rgba(255,255,255,0.08); }
  .mode-btn.active { background: #2563eb; color: #fff; }
  .header-actions { display: flex; align-items: center; gap: 7px; }
  .search-wrap { position: relative; width: 205px; }
  .search-wrap input {
    width: 100%; padding: 6px 10px 6px 27px; border-radius: 7px; border: 1px solid #334155;
    background: #1e293b; color: #f8fafc; font-size: 12px; outline: none;
  }
  .search-wrap input:focus { border-color: #38bdf8; }
  .search-icon { position: absolute; left: 9px; top: 50%; transform: translateY(-50%); color: #94a3b8; font-size: 12px; pointer-events: none; }
  .search-results {
    position: absolute; top: 34px; left: 0; right: 0; background: #fff; color: var(--ink);
    border: 1px solid var(--border); border-radius: 8px; box-shadow: 0 10px 28px rgba(15,23,42,0.18);
    max-height: 230px; overflow-y: auto; display: none; z-index: 40;
  }
  .search-results.open { display: block; }
  .search-item { padding: 7px 10px; font-size: 12px; cursor: pointer; display: flex; justify-content: space-between; border-bottom: 1px solid #f1f5f9; }
  .search-item:hover { background: #eff6ff; }
  .hdr-btn {
    border: 1px solid #334155; background: #1e293b; color: #e2e8f0; padding: 6px 10px;
    border-radius: 7px; font-size: 11.6px; font-weight: 600; cursor: pointer; white-space: nowrap;
  }
  .hdr-btn:hover { background: #334155; color: #fff; }
  .hdr-btn.active-hole { background: #be185d; border-color: #ec4899; color: #fff; }

  .main { display: grid; grid-template-columns: 1fr 365px; min-height: 0; height: 100%; }
  .stage-wrap { position: relative; overflow: hidden; background: #fafbfd; display: flex; flex-direction: column; }
  canvas#vosCanvas { width: 100%; height: 100%; display: block; cursor: grab; }
  canvas#vosCanvas:active { cursor: grabbing; }

  .controls-bar {
    position: absolute; top: 12px; left: 12px; right: 12px;
    display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between;
    gap: 8px; pointer-events: none; z-index: 10;
  }
  .pill-row { display: flex; flex-wrap: wrap; gap: 5px; pointer-events: auto; }
  .cluster-pill {
    display: inline-flex; align-items: center; gap: 6px; background: rgba(255,255,255,0.93);
    border: 1px solid var(--border); padding: 4px 9px; border-radius: 999px; font-size: 11.2px;
    font-weight: 600; color: var(--ink); cursor: pointer; box-shadow: 0 2px 6px rgba(15,23,42,0.06);
  }
  .cluster-pill.inactive { opacity: 0.42; }
  .cluster-pill .dot { width: 9px; height: 9px; border-radius: 50%; flex-shrink: 0; }
  .sliders-box {
    display: flex; align-items: center; gap: 12px; pointer-events: auto; background: rgba(255,255,255,0.93);
    border: 1px solid var(--border); padding: 5px 11px; border-radius: 9px; font-size: 11.2px; color: var(--muted);
  }
  .sliders-box label { display: flex; align-items: center; gap: 5px; font-weight: 600; white-space: nowrap; }
  .sliders-box input[type="range"] { width: 74px; accent-color: #2563eb; cursor: pointer; }

  .legend-strip {
    position: absolute; left: 12px; bottom: 12px; background: rgba(255,255,255,0.94);
    border: 1px solid var(--border); border-radius: 9px; padding: 8px 12px; font-size: 11.2px;
    pointer-events: auto; max-width: 440px; z-index: 10; box-shadow: 0 4px 16px rgba(15,23,42,0.06);
  }
  .legend-strip.dark { background: rgba(12,33,82,0.92); border-color: #244685; color: #e2e8f0; }
  .gradient-bar { height: 11px; width: 240px; border-radius: 5px; margin: 5px 0 3px; border: 1px solid rgba(0,0,0,0.12); }
  .grad-ticks { display: flex; justify-content: space-between; font-size: 10.4px; font-weight: 600; }

  .tooltip {
    position: absolute; pointer-events: none; display: none; z-index: 30;
    background: rgba(15,23,42,0.95); color: #f8fafc; padding: 9px 12px; border-radius: 8px;
    font-size: 11.6px; line-height: 1.45; box-shadow: 0 8px 24px rgba(0,0,0,0.28); max-width: 280px;
  }
  .tt-title { font-weight: 700; font-size: 13px; margin-bottom: 3px; }
  .tt-sub { color: #94a3b8; font-size: 11px; margin-bottom: 5px; }
  .tt-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 3px 12px; font-size: 11px; }

  aside.sidebar { background: var(--panel); border-left: 1px solid var(--border); display: flex; flex-direction: column; min-height: 0; overflow: hidden; }
  .tabs { display: grid; grid-template-columns: 1fr 1fr; border-bottom: 1px solid var(--border); background: #f8fafc; }
  .tab-btn { border: none; background: transparent; padding: 11px 8px; font-size: 12px; font-weight: 700; color: var(--muted); cursor: pointer; border-bottom: 2.5px solid transparent; }
  .tab-btn.active { color: var(--accent); border-bottom-color: var(--accent); background: #fff; }
  .tab-body { flex: 1; overflow-y: auto; padding: 14px 15px 24px; }
  .badge { display: inline-block; font-size: 10.2px; font-weight: 700; padding: 2px 7px; border-radius: 999px; text-transform: uppercase; }
  .badge-high { background: #fee2e2; color: #991b1b; }
  .badge-medium { background: #fef3c7; color: #92400e; }
  .badge-low { background: #e2e8f0; color: #334155; }
  .badge-cat { background: #e0f2fe; color: #075985; }
  .node-title { font-size: 17px; font-weight: 800; margin: 4px 0; text-transform: capitalize; }
  .node-cluster-line { font-size: 11.8px; color: var(--muted); display: flex; align-items: center; gap: 6px; margin-bottom: 12px; }
  .metrics-grid { display: grid; grid-template-columns: repeat(3, 1fr); gap: 7px; margin-bottom: 14px; }
  .metric-card { background: #f8fafc; border: 1px solid #e2e8f0; border-radius: 8px; padding: 7px 6px; text-align: center; }
  .metric-val { font-size: 14px; font-weight: 800; }
  .metric-lbl { font-size: 10px; color: var(--muted); margin-top: 2px; font-weight: 600; }
  .sec-hdr { font-size: 10.8px; font-weight: 800; color: var(--muted); text-transform: uppercase; letter-spacing: 0.05em; margin: 14px 0 7px; display: flex; justify-content: space-between; }
  .chip-list { display: flex; flex-wrap: wrap; gap: 5px; }
  .chip { background: #f1f5f9; border: 1px solid #e2e8f0; border-radius: 6px; padding: 4px 8px; font-size: 11.2px; cursor: pointer; color: #1e293b; display: inline-flex; align-items: center; gap: 5px; }
  .chip:hover { background: #dbeafe; border-color: #93c5fd; color: #1e3a8a; }
  .chip .cnt { font-weight: 700; color: #475569; font-size: 10.4px; }
  .paper-card { background: #fff; border: 1px solid #e2e8f0; border-radius: 8px; padding: 9px 10px; margin-bottom: 8px; }
  .paper-title { font-size: 12px; font-weight: 700; line-height: 1.35; margin-bottom: 4px; }
  .paper-meta { font-size: 11px; color: var(--muted); line-height: 1.35; }
  .paper-doi { display: inline-block; margin-top: 4px; font-size: 11px; font-weight: 600; color: var(--accent); text-decoration: none; }
  .paper-doi:hover { text-decoration: underline; }
  .hole-card { background: #fff; border: 1px solid #e2e8f0; border-left: 3.5px solid var(--hole); border-radius: 8px; padding: 9px 10px; margin-bottom: 8px; cursor: pointer; }
  .hole-card:hover, .hole-card.selected-hole { background: #fdf2f8; border-color: #f472b6; }
  .hole-pair { font-size: 12px; font-weight: 800; margin-bottom: 4px; }
  .hole-meta { display: flex; flex-wrap: wrap; gap: 4px; margin-bottom: 4px; align-items: center; }
  .hole-rat { font-size: 11px; color: #475569; line-height: 1.38; }
  .empty-state { background: #f8fafc; border: 1px dashed #cbd5e1; border-radius: 10px; padding: 16px; text-align: center; color: var(--muted); font-size: 12px; line-height: 1.5; }
  @media (max-width: 980px) {
    .main { grid-template-columns: 1fr; grid-template-rows: 1fr 300px; }
    aside.sidebar { border-left: none; border-top: 1px solid var(--border); }
  }
</style>
</head>
<body>
<div class="app">
  <header>
    <div class="brand">
      <div class="brand-dot"></div>
      <h1 id="brandTitle">VOSviewer Explorer</h1>
      <span class="stats-pill" id="headerStats">Loading…</span>
    </div>
    <div class="mode-group">
      <button class="mode-btn active" data-mode="network">Network (Clusters)</button>
      <button class="mode-btn" data-mode="year">Overlay (Avg. Year)</button>
      <button class="mode-btn" data-mode="citations">Overlay (Avg. Citations)</button>
      <button class="mode-btn" data-mode="density">Density Heatmap</button>
    </div>
    <div class="header-actions">
      <div class="search-wrap">
        <span class="search-icon">⌕</span>
        <input id="searchInput" type="text" placeholder="Search keyword…" autocomplete="off" />
        <div class="search-results" id="searchResults"></div>
      </div>
      <button class="hdr-btn" id="toggleHolesBtn">Structural Holes</button>
      <button class="hdr-btn" id="resetBtn">Fit View</button>
      <button class="hdr-btn" id="exportPngBtn">Save PNG</button>
    </div>
  </header>

  <div class="main">
    <div class="stage-wrap">
      <div class="controls-bar">
        <div class="pill-row" id="clusterPills"></div>
        <div class="sliders-box">
          <label>Min Occ: <span id="minOccVal">0</span>
            <input type="range" id="minOccSlider" min="1" max="50" value="1" />
          </label>
          <label>Links: <span id="maxLinksVal">320</span>
            <input type="range" id="maxLinksSlider" min="40" max="800" step="20" value="320" />
          </label>
          <label>Labels:
            <input type="range" id="labelScaleSlider" min="0.7" max="1.45" step="0.05" value="1.0" />
          </label>
        </div>
      </div>
      <canvas id="vosCanvas"></canvas>
      <div class="legend-strip" id="legendStrip"></div>
      <div class="tooltip" id="tooltip"></div>
    </div>

    <aside class="sidebar">
      <div class="tabs">
        <button class="tab-btn active" data-tab="inspector">Node Inspector</button>
        <button class="tab-btn" data-tab="holes">Structural Holes (<span id="holesCount">0</span>)</button>
      </div>
      <div class="tab-body" id="tabInspector"></div>
      <div class="tab-body" id="tabHoles" style="display:none;"></div>
    </aside>
  </div>
</div>

<script>
const VOS_DATA = __VOS_DATA_JSON__;

(function() {
  const items = VOS_DATA.items || [];
  const links = VOS_DATA.links || [];
  const clusters = VOS_DATA.clusters || [];
  const holes = VOS_DATA.structural_holes || [];
  const frontiers = VOS_DATA.emerging_frontiers || [];
  const nodePapers = VOS_DATA.node_papers || {};
  const meta = VOS_DATA.metadata || {};

  const itemById = new Map(items.map(it => [it.id, it]));
  const clusterById = new Map(clusters.map(c => [c.cluster_id, c]));

  const adj = new Map();
  items.forEach(it => adj.set(it.id, []));
  links.forEach(lk => {
    adj.get(lk.source_id)?.push({ id: lk.target_id, strength: lk.strength });
    adj.get(lk.target_id)?.push({ id: lk.source_id, strength: lk.strength });
  });
  adj.forEach(arr => arr.sort((a, b) => b.strength - a.strength));

  // Dynamic coordinate bounds from actual data
  const xsAll = items.map(it => it.x), ysAll = items.map(it => it.y);
  const xMinData = xsAll.length ? Math.min(...xsAll) : -1, xMaxData = xsAll.length ? Math.max(...xsAll) : 1;
  const yMinData = ysAll.length ? Math.min(...ysAll) : -0.7, yMaxData = ysAll.length ? Math.max(...ysAll) : 0.7;
  const xSpanData = Math.max(0.5, xMaxData - xMinData);
  const ySpanData = Math.max(0.4, yMaxData - yMinData);
  const xMidData = 0.5 * (xMinData + xMaxData), yMidData = 0.5 * (yMinData + yMaxData);
  const D_XMIN = xMinData - 0.24 * xSpanData, D_XMAX = xMaxData + 0.24 * xSpanData;
  const D_YMIN = yMinData - 0.28 * ySpanData, D_YMAX = yMaxData + 0.28 * ySpanData;

  const occVals = items.map(it => it.weights.Occurrences);
  const occMin = occVals.length ? Math.min(...occVals) : 1;
  const occMax = occVals.length ? Math.max(...occVals) : 10;
  const yrVals = items.map(it => it.scores["Avg. pub. year"]).sort((a, b) => a - b);
  const yrMin = yrVals.length ? (yrVals[Math.floor(yrVals.length * 0.05)] ?? yrVals[0]) : 2020;
  const yrMax = yrVals.length ? (yrVals[Math.floor(yrVals.length * 0.96)] ?? yrVals[yrVals.length - 1]) : 2025;
  const ctVals = items.map(it => it.scores["Avg. citations"]).sort((a, b) => a - b);
  const ctMin = ctVals.length ? ctVals[0] : 0;
  const ctMax = Math.max(1, ctVals.length ? (ctVals[Math.floor(ctVals.length * 0.95)] ?? ctVals[ctVals.length - 1]) : 10);

  const state = {
    mode: "network",
    activeClusters: new Set(clusters.map(c => c.cluster_id)),
    minOcc: occMin,
    maxLinks: Math.min(360, links.length),
    labelScale: 1.0,
    showHoles: false,
    hoveredId: null,
    selectedId: items[0]?.id ?? null,
    selectedHoleIdx: null,
    camX: xMidData, camY: yMidData, zoom: 1.0,
    dragging: false, dragMoved: false, lastMX: 0, lastMY: 0
  };

  const canvas = document.getElementById("vosCanvas");
  const ctx = canvas.getContext("2d");
  const tooltip = document.getElementById("tooltip");
  const legendStrip = document.getElementById("legendStrip");
  const tabInspector = document.getElementById("tabInspector");
  const tabHoles = document.getElementById("tabHoles");

  const topicLabel = (meta.topic || "Scientometric Network").replace(/"/g, "");
  document.getElementById("brandTitle").textContent = `VOSviewer — ${topicLabel}`;
  document.getElementById("brandTitle").title = topicLabel;
  document.getElementById("headerStats").textContent =
    `${(meta.total_works || 0).toLocaleString()} papers • ${meta.num_items || 0} terms • ${(meta.num_links || 0).toLocaleString()} links • ${meta.num_clusters || 0} clusters`;
  document.getElementById("holesCount").textContent = String(holes.length);

  const minOccSlider = document.getElementById("minOccSlider");
  const minOccVal = document.getElementById("minOccVal");
  minOccSlider.min = String(occMin);
  minOccSlider.max = String(Math.max(occMin + 1, Math.floor(occMax * 0.65)));
  minOccSlider.value = String(occMin);
  minOccVal.textContent = String(occMin);

  const maxLinksSlider = document.getElementById("maxLinksSlider");
  const maxLinksVal = document.getElementById("maxLinksVal");
  maxLinksSlider.max = String(Math.max(80, Math.min(1000, links.length)));
  maxLinksSlider.value = String(state.maxLinks);
  maxLinksVal.textContent = String(state.maxLinks);

  function lerpColor(stops, t) {
    const tc = Math.max(0, Math.min(1, t));
    for (let i = 0; i < stops.length - 1; i++) {
      const a = stops[i], b = stops[i + 1];
      if (tc >= a[0] && tc <= b[0]) {
        const u = (tc - a[0]) / Math.max(1e-6, b[0] - a[0]);
        return [Math.round(a[1]+(b[1]-a[1])*u), Math.round(a[2]+(b[2]-a[2])*u), Math.round(a[3]+(b[3]-a[3])*u)];
      }
    }
    const last = stops[stops.length - 1];
    return [last[1], last[2], last[3]];
  }
  const YEAR_STOPS = [[0,39,41,118],[0.25,36,90,168],[0.5,29,155,139],[0.75,127,210,71],[1,253,231,37]];
  const CITE_STOPS = [[0,44,30,110],[0.28,122,41,148],[0.58,212,72,102],[0.82,249,155,42],[1,253,235,86]];
  const DENS_STOPS = [[0,7,22,59],[0.2,15,56,125],[0.4,22,110,154],[0.6,36,165,100],[0.8,141,214,49],[1,251,242,54]];
  function rgbStr(rgb, a = 1) { return `rgba(${rgb[0]},${rgb[1]},${rgb[2]},${a})`; }
  function hexToRgb(hex) { const c = hex.replace("#",""); return [parseInt(c.slice(0,2),16), parseInt(c.slice(2,4),16), parseInt(c.slice(4,6),16)]; }

  function nodeColorRgb(it) {
    if (state.mode === "year") return lerpColor(YEAR_STOPS, (it.scores["Avg. pub. year"] - yrMin) / Math.max(0.5, yrMax - yrMin));
    if (state.mode === "citations") return lerpColor(CITE_STOPS, (it.scores["Avg. citations"] - ctMin) / Math.max(1, ctMax - ctMin));
    const cl = clusterById.get(it.cluster);
    return hexToRgb(cl ? cl.color : "#1f77b4");
  }
  function nodeRadiusWorld(it) {
    const t = (Math.sqrt(it.weights.Occurrences) - Math.sqrt(occMin)) / Math.max(1e-5, Math.sqrt(occMax) - Math.sqrt(occMin));
    return (0.011 + t * 0.025) * xSpanData;
  }

  let viewW = 800, viewH = 600, baseScale = 240;
  function resizeCanvas() {
    const rect = canvas.parentElement.getBoundingClientRect();
    const dpr = window.devicePixelRatio || 1;
    viewW = rect.width; viewH = rect.height;
    canvas.width = Math.round(viewW * dpr);
    canvas.height = Math.round(viewH * dpr);
    ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    baseScale = Math.min(viewW / (xSpanData * 1.38), viewH / (ySpanData * 1.50));
    densityDirty = true;
    draw();
  }
  function worldToScreen(wx, wy) {
    const s = baseScale * state.zoom;
    return [viewW * 0.5 + (wx - state.camX) * s, viewH * 0.5 - (wy - state.camY) * s];
  }
  function screenToWorld(sx, sy) {
    const s = baseScale * state.zoom;
    return [(sx - viewW * 0.5) / s + state.camX, -(sy - viewH * 0.5) / s + state.camY];
  }

  const densCanvas = document.createElement("canvas");
  let densityDirty = true, densityGridW = 240, densityGridH = 165, densityValues = null;

  function computeDensityOffscreen() {
    const visItems = getVisibleItems();
    densCanvas.width = densityGridW; densCanvas.height = densityGridH;
    const dctx = densCanvas.getContext("2d");
    const img = dctx.createImageData(densityGridW, densityGridH);
    const Z = new Float32Array(densityGridW * densityGridH);
    const maxO = Math.max(1, ...visItems.map(i => i.weights.Occurrences));
    const maxT = Math.max(1, ...visItems.map(i => i.weights["Total link strength"]));
    const sx = 0.092 * xSpanData, sy = 0.115 * ySpanData;
    const sx2 = 2 * sx * sx, sy2 = 2 * sy * sy;

    let zMax = 1e-6;
    for (let gy = 0; gy < densityGridH; gy++) {
      const wy = D_YMAX - (gy / (densityGridH - 1)) * (D_YMAX - D_YMIN);
      for (let gx = 0; gx < densityGridW; gx++) {
        const wx = D_XMIN + (gx / (densityGridW - 1)) * (D_XMAX - D_XMIN);
        let acc = 0;
        for (let k = 0; k < visItems.length; k++) {
          const it = visItems[k];
          const w = 0.28 + 0.72 * Math.pow(0.65 * (it.weights.Occurrences / maxO) + 0.35 * (it.weights["Total link strength"] / maxT), 0.72);
          const dx = wx - it.x, dy = wy - it.y;
          const d2 = dx * dx / sx2 + dy * dy / sy2;
          if (d2 < 9.5) acc += w * Math.exp(-d2);
        }
        Z[gy * densityGridW + gx] = acc;
        if (acc > zMax) zMax = acc;
      }
    }
    densityValues = new Float32Array(Z.length);
    for (let i = 0; i < Z.length; i++) {
      const v = Math.pow(Math.min(1, Z[i] / (zMax * 0.96)), 0.82);
      densityValues[i] = v;
      const [r, g, b] = lerpColor(DENS_STOPS, v);
      img.data[i * 4] = r; img.data[i * 4 + 1] = g; img.data[i * 4 + 2] = b; img.data[i * 4 + 3] = 255;
    }
    dctx.putImageData(img, 0, 0);
    densityDirty = false;
  }
  function sampleDensity(wx, wy) {
    if (!densityValues) return 0;
    const gx = Math.max(0, Math.min(densityGridW - 1, Math.round((wx - D_XMIN) / (D_XMAX - D_XMIN) * (densityGridW - 1))));
    const gy = Math.max(0, Math.min(densityGridH - 1, Math.round((D_YMAX - wy) / (D_YMAX - D_YMIN) * (densityGridH - 1))));
    return densityValues[gy * densityGridW + gx];
  }
  function getVisibleItems() {
    return items.filter(it => state.activeClusters.has(it.cluster) && it.weights.Occurrences >= state.minOcc);
  }

  function draw() {
    const isDens = state.mode === "density";
    ctx.fillStyle = isDens ? "#07163B" : "#FAFBFD";
    ctx.fillRect(0, 0, viewW, viewH);

    const visItems = getVisibleItems();
    const visSet = new Set(visItems.map(it => it.id));
    if (isDens) {
      if (densityDirty) computeDensityOffscreen();
      const [x0, y0] = worldToScreen(D_XMIN, D_YMAX);
      const [x1, y1] = worldToScreen(D_XMAX, D_YMIN);
      ctx.imageSmoothingEnabled = true;
      ctx.drawImage(densCanvas, x0, y0, x1 - x0, y1 - y0);
    }

    const focusId = state.hoveredId ?? (state.selectedHoleIdx !== null ? null : state.selectedId);
    const focusNeighbors = new Set();
    if (focusId !== null && visSet.has(focusId)) {
      focusNeighbors.add(focusId);
      (adj.get(focusId) || []).forEach(nb => { if (visSet.has(nb.id)) focusNeighbors.add(nb.id); });
    }
    const selHole = state.selectedHoleIdx !== null ? holes[state.selectedHoleIdx] : null;
    const holeFocusSet = selHole ? new Set([selHole.term_a_id, selHole.term_b_id]) : null;

    if (!isDens) {
      const visLinks = links.filter(lk => visSet.has(lk.source_id) && visSet.has(lk.target_id)).slice(0, state.maxLinks);
      const maxS = visLinks[0]?.strength || 1;
      const minS = visLinks[visLinks.length - 1]?.strength || 1;
      const sSpan = Math.max(1, Math.sqrt(maxS) - Math.sqrt(minS));
      for (let k = visLinks.length - 1; k >= 0; k--) {
        const lk = visLinks[k];
        const u = itemById.get(lk.source_id), v = itemById.get(lk.target_id);
        const [x0, y0] = worldToScreen(u.x, u.y), [x1, y1] = worldToScreen(v.x, v.y);
        const mx = 0.5 * (x0 + x1), my = 0.5 * (y0 + y1);
        const dx = x1 - x0, dy = y1 - y0;
        const curv = ((lk.source_id + lk.target_id) % 2 === 0 ? 0.13 : -0.13);
        const t = (Math.sqrt(lk.strength) - Math.sqrt(minS)) / sSpan;
        let alpha = 0.08 + t * 0.34;
        let lw = (0.55 + t * 2.5) * Math.min(1.5, Math.sqrt(state.zoom));
        if (holeFocusSet) { alpha *= 0.16; }
        else if (focusId !== null && state.hoveredId !== null) {
          const inc = (lk.source_id === focusId || lk.target_id === focusId);
          alpha = inc ? Math.min(0.85, 0.35 + t * 0.5) : 0.03;
          if (inc) lw *= 1.35;
        }
        const c1 = nodeColorRgb(u), c2 = nodeColorRgb(v);
        ctx.strokeStyle = rgbStr([Math.round((c1[0]+c2[0])/2), Math.round((c1[1]+c2[1])/2), Math.round((c1[2]+c2[2])/2)], alpha);
        ctx.lineWidth = lw;
        ctx.beginPath(); ctx.moveTo(x0, y0); ctx.quadraticCurveTo(mx - curv * dy, my + curv * dx, x1, y1); ctx.stroke();
      }
    }

    const holesToDraw = selHole ? [selHole] : (state.showHoles ? holes.slice(0, 10) : []);
    if (holesToDraw.length > 0) {
      ctx.save();
      holesToDraw.forEach(sh => {
        const u = itemById.get(sh.term_a_id), v = itemById.get(sh.term_b_id);
        if (!u || !v || !visSet.has(u.id) || !visSet.has(v.id)) return;
        const [x0, y0] = worldToScreen(u.x, u.y), [x1, y1] = worldToScreen(v.x, v.y);
        const mx = 0.5 * (x0 + x1), my = 0.5 * (y0 + y1);
        const cx = mx - 0.19 * (y1 - y0), cy = my + 0.19 * (x1 - x0);
        ctx.setLineDash([7, 5]);
        ctx.strokeStyle = selHole ? "#ec4899" : "rgba(219,39,119,0.72)";
        ctx.lineWidth = selHole ? 3.2 : 1.9;
        ctx.beginPath(); ctx.moveTo(x0, y0); ctx.quadraticCurveTo(cx, cy, x1, y1); ctx.stroke();
        if (selHole) {
          ctx.setLineDash([]);
          const bx = 0.25*x0 + 0.5*cx + 0.25*x1, by = 0.25*y0 + 0.5*cy + 0.25*y1;
          const label = `Structural Hole #${sh.rank} • Score ${sh.opportunity_score} (obs=${sh.observed_cooccurrences})`;
          ctx.font = "700 11.4px -apple-system, sans-serif";
          const tw = ctx.measureText(label).width + 16;
          ctx.fillStyle = "#be185d";
          ctx.beginPath(); ctx.roundRect(bx - tw/2, by - 12, tw, 24, 12); ctx.fill();
          ctx.fillStyle = "#ffffff"; ctx.textAlign = "center"; ctx.textBaseline = "middle";
          ctx.fillText(label, bx, by);
        }
      });
      ctx.restore();
    }

    const s = baseScale * state.zoom;
    visItems.forEach(it => {
      const [sx, sy] = worldToScreen(it.x, it.y);
      const r = Math.max(4.5, nodeRadiusWorld(it) * s);
      const dimmed = holeFocusSet ? !holeFocusSet.has(it.id) : (state.hoveredId !== null && !focusNeighbors.has(it.id));
      if (isDens) {
        ctx.beginPath(); ctx.arc(sx, sy, Math.max(2.5, r * 0.22), 0, Math.PI * 2);
        ctx.fillStyle = dimmed ? "rgba(255,255,255,0.2)" : "rgba(255,255,255,0.68)"; ctx.fill();
        return;
      }
      const rgb = nodeColorRgb(it);
      ctx.beginPath(); ctx.arc(sx + 1.5, sy + 2, r, 0, Math.PI * 2);
      ctx.fillStyle = dimmed ? "rgba(15,23,42,0.03)" : "rgba(15,23,42,0.13)"; ctx.fill();
      ctx.beginPath(); ctx.arc(sx, sy, r, 0, Math.PI * 2);
      ctx.fillStyle = rgbStr(rgb, dimmed ? 0.22 : 0.94); ctx.fill();
      ctx.lineWidth = (it.id === state.selectedId || holeFocusSet?.has(it.id)) ? 3.2 : 1.5;
      ctx.strokeStyle = holeFocusSet?.has(it.id) ? "#ec4899" : (it.id === state.selectedId ? "#0f172a" : "#ffffff");
      ctx.stroke();
    });

    const sortedLabels = [...visItems].sort((a, b) => b.weights.Occurrences - a.weights.Occurrences);
    const placedRects = [];
    ctx.textAlign = "center"; ctx.textBaseline = "middle";
    sortedLabels.forEach((it, rank) => {
      const [sx, sy] = worldToScreen(it.x, it.y);
      if (sx < -80 || sx > viewW + 80 || sy < -40 || sy > viewH + 40) return;
      const r = Math.max(4.5, nodeRadiusWorld(it) * s);
      const t = (Math.sqrt(it.weights.Occurrences) - Math.sqrt(occMin)) / Math.max(1e-5, Math.sqrt(occMax) - Math.sqrt(occMin));
      const fs = (9.5 + t * 6.2) * state.labelScale * Math.min(1.3, Math.pow(state.zoom, 0.25));
      const isHi = it.id === state.hoveredId || it.id === state.selectedId || holeFocusSet?.has(it.id);
      const dimmed = holeFocusSet ? !holeFocusSet.has(it.id) : (state.hoveredId !== null && !focusNeighbors.has(it.id));
      ctx.font = `${(rank < 15 || isHi) ? 700 : 600} ${fs.toFixed(1)}px -apple-system, BlinkMacSystemFont, sans-serif`;
      const tw = ctx.measureText(it.label).width + 10, th = fs + 5;
      const lx = sx, ly = isDens ? sy : (sy - r - th * 0.55);
      const rect = [lx - tw/2, ly - th/2, lx + tw/2, ly + th/2];
      if (!isHi) {
        for (let p = 0; p < placedRects.length; p++) {
          const b = placedRects[p];
          if (rect[0] < b[2] && rect[2] > b[0] && rect[1] < b[3] && rect[3] > b[1]) return;
        }
      }
      placedRects.push(rect);
      ctx.save(); ctx.globalAlpha = dimmed ? 0.24 : 1.0;
      if (isDens) {
        const dv = sampleDensity(it.x, it.y);
        ctx.lineWidth = 3.2;
        ctx.strokeStyle = dv >= 0.47 ? "rgba(247,248,168,0.88)" : "rgba(7,22,59,0.92)";
        ctx.fillStyle = dv >= 0.47 ? "#0a1526" : "#f8fafc";
      } else {
        ctx.lineWidth = 3.5; ctx.strokeStyle = "rgba(250,251,253,0.94)";
        ctx.fillStyle = isHi ? "#1d4ed8" : "#0f172a";
      }
      ctx.lineJoin = "round"; ctx.strokeText(it.label, lx, ly); ctx.fillText(it.label, lx, ly);
      ctx.restore();
    });
  }

  function escapeHtml(s) { return String(s).replace(/&/g,"&amp;").replace(/</g,"&lt;").replace(/>/g,"&gt;").replace(/"/g,"&quot;"); }

  function renderLegend() {
    legendStrip.className = state.mode === "density" ? "legend-strip dark" : "legend-strip";
    if (state.mode === "network") {
      legendStrip.innerHTML = `<div style="font-weight:700;margin-bottom:4px;">Network View — Louvain Clusters (Modularity Q = ${(meta.modularity_q || 0).toFixed(3)})</div>
        <div style="color:#475569;font-size:11px;">Circle size = Occurrences • Curved links = Co-occurrence strength • Scroll to zoom, drag to pan, click any node.</div>`;
    } else if (state.mode === "year") {
      legendStrip.innerHTML = `<div style="font-weight:700;">Overlay View — Average Publication Year</div>
        <div class="gradient-bar" style="background:linear-gradient(90deg,#272976,#245aa8,#1d9b8b,#7fd247,#fde725);"></div>
        <div class="grad-ticks"><span>${yrMin.toFixed(1)} (Established)</span><span>${((yrMin+yrMax)/2).toFixed(1)}</span><span>${yrMax.toFixed(1)} (Emerging)</span></div>`;
    } else if (state.mode === "citations") {
      legendStrip.innerHTML = `<div style="font-weight:700;">Overlay View — Average Citations per Document</div>
        <div class="gradient-bar" style="background:linear-gradient(90deg,#2c1e6e,#7a2994,#d44866,#f99b2a,#fdeb56);"></div>
        <div class="grad-ticks"><span>${ctMin.toFixed(1)}</span><span>${((ctMin+ctMax)/2).toFixed(1)}</span><span>${ctMax.toFixed(1)}+ (High Impact)</span></div>`;
    } else {
      legendStrip.innerHTML = `<div style="font-weight:700;">Density View — Gaussian Kernel Concentration</div>
        <div class="gradient-bar" style="background:linear-gradient(90deg,#07163b,#0f387d,#166e9a,#24a564,#8dd631,#fbf236);"></div>
        <div class="grad-ticks"><span>Sparse / White Space</span><span>Moderate</span><span>Hotspot Core</span></div>`;
    }
  }

  function renderClusterPills() {
    const wrap = document.getElementById("clusterPills");
    wrap.innerHTML = "";
    const allBtn = document.createElement("button");
    allBtn.className = "cluster-pill" + (state.activeClusters.size === clusters.length ? "" : " inactive");
    allBtn.innerHTML = `<span>All (${clusters.length})</span>`;
    allBtn.onclick = () => { state.activeClusters = new Set(clusters.map(c => c.cluster_id)); densityDirty = true; renderClusterPills(); draw(); };
    wrap.appendChild(allBtn);

    clusters.forEach(cl => {
      const btn = document.createElement("button");
      btn.className = "cluster-pill" + (state.activeClusters.has(cl.cluster_id) ? "" : " inactive");
      const shortN = cl.name.length > 26 ? cl.name.slice(0, 24) + "…" : cl.name;
      btn.innerHTML = `<span class="dot" style="background:${cl.color}"></span><span>C${cl.cluster_id}: ${escapeHtml(shortN)} (${cl.size})</span>`;
      btn.title = `${cl.name} — Click to toggle; double-click to isolate`;
      btn.onclick = () => {
        if (state.activeClusters.has(cl.cluster_id)) { if (state.activeClusters.size > 1) state.activeClusters.delete(cl.cluster_id); }
        else state.activeClusters.add(cl.cluster_id);
        densityDirty = true; renderClusterPills(); draw();
      };
      btn.ondblclick = () => { state.activeClusters = new Set([cl.cluster_id]); densityDirty = true; renderClusterPills(); draw(); };
      wrap.appendChild(btn);
    });
  }

  function renderInspector() {
    const it = itemById.get(state.selectedId);
    if (!it) { tabInspector.innerHTML = `<div class="empty-state">Click any node to inspect metrics, neighbors, structural holes, and matching papers.</div>`; return; }
    const cl = clusterById.get(it.cluster);
    const nbrHtml = (adj.get(it.id) || []).slice(0, 12).map(nb => {
      const nit = itemById.get(nb.id);
      return `<button class="chip" data-jump="${nit.id}">${escapeHtml(nit.label)} <span class="cnt">${nb.strength}</span></button>`;
    }).join("");

    const relHoles = holes.filter(h => h.term_a_id === it.id || h.term_b_id === it.id).slice(0, 4);
    const holesHtml = relHoles.length
      ? relHoles.map(h => {
          const partner = h.term_a_id === it.id ? h.term_b : h.term_a;
          const hIdx = holes.indexOf(h);
          return `<div class="hole-card" data-hole="${hIdx}">
            <div class="hole-pair">↔ ${escapeHtml(partner)}</div>
            <div class="hole-meta">
              <span class="badge badge-cat">${h.gap_category}</span>
              <span class="badge badge-${h.severity}">${h.severity}</span>
              <span style="font-size:11px;font-weight:700;color:#be185d;">Score ${h.opportunity_score}</span>
              <span style="font-size:10.6px;color:#64748b;">obs=${h.observed_cooccurrences} / exp=${h.expected_cooccurrences}</span>
            </div>
            <div class="hole-rat">${escapeHtml(h.rationale)}</div>
          </div>`;
        }).join("")
      : `<div style="font-size:11.5px;color:#64748b;">No severe cross-cluster hole flagged directly for this term (see Structural Holes tab).</div>`;

    const papers = (nodePapers[it.label] || []).slice(0, 8);
    const papersHtml = papers.length
      ? papers.map(p => {
          const au = (p.authors || []).join(", ") || "Author(s)";
          const linkHtml = p.url
            ? `<a class="paper-doi" href="${escapeHtml(p.url)}" target="_blank" rel="noopener">${escapeHtml(p.evidence_id || "Open Paper")} ↗</a>`
            : "";
          return `<div class="paper-card">
            <div class="paper-title">${escapeHtml(p.title || "Untitled")}</div>
            <div class="paper-meta">${escapeHtml(au)} (${p.year || "n.d."}) • <em>${escapeHtml(p.journal || "Venue")}</em> • <strong>${p.cited_by_count} citations</strong></div>
            ${linkHtml}
          </div>`;
        }).join("")
      : `<div style="font-size:11.5px;color:#64748b;">No papers attached.</div>`;

    tabInspector.innerHTML = `
      <div class="node-title">${escapeHtml(it.label)}</div>
      <div class="node-cluster-line">
        <span style="width:10px;height:10px;border-radius:50%;background:${cl?.color || '#1f77b4'};display:inline-block;"></span>
        <span>Cluster ${it.cluster}: ${escapeHtml(cl?.name || "")}</span>
      </div>
      <div class="metrics-grid">
        <div class="metric-card"><div class="metric-val">${it.weights.Occurrences}</div><div class="metric-lbl">Occurrences</div></div>
        <div class="metric-card"><div class="metric-val">${it.weights.Links}</div><div class="metric-lbl">Links</div></div>
        <div class="metric-card"><div class="metric-val">${it.weights["Total link strength"]}</div><div class="metric-lbl">Link Strength</div></div>
        <div class="metric-card"><div class="metric-val">${it.scores["Avg. pub. year"].toFixed(1)}</div><div class="metric-lbl">Avg. Year</div></div>
        <div class="metric-card"><div class="metric-val">${it.scores["Avg. citations"].toFixed(1)}</div><div class="metric-lbl">Avg. Cites</div></div>
        <div class="metric-card"><div class="metric-val">${it.scores["Avg. norm. citations"].toFixed(2)}</div><div class="metric-lbl">Norm. Cites</div></div>
      </div>
      <div class="sec-hdr"><span>Strongest Connected Neighbors</span><span>Co-occ</span></div>
      <div class="chip-list">${nbrHtml}</div>
      <div class="sec-hdr"><span>Cross-Cluster Structural Holes</span></div>
      ${holesHtml}
      <div class="sec-hdr"><span>Top Matching Papers</span><span>${papers.length} shown</span></div>
      ${papersHtml}`;

    tabInspector.querySelectorAll("[data-jump]").forEach(btn => { btn.onclick = () => selectNode(Number(btn.dataset.jump), true); });
    tabInspector.querySelectorAll("[data-hole]").forEach(card => { card.onclick = () => focusHole(Number(card.dataset.hole)); });
  }

  function renderHolesTab() {
    const fChips = frontiers.slice(0, 8).map(f => {
      const it = items.find(x => x.label === f.label);
      return it ? `<button class="chip" data-jump="${it.id}">${escapeHtml(f.label)} <span class="cnt">${f.avg_pub_year.toFixed(1)}</span></button>` : "";
    }).join("");
    const hCards = holes.map((h, idx) => `
      <div class="hole-card ${state.selectedHoleIdx === idx ? 'selected-hole' : ''}" data-hole="${idx}">
        <div class="hole-pair">#${h.rank}. ${escapeHtml(h.term_a)} × ${escapeHtml(h.term_b)}</div>
        <div class="hole-meta">
          <span class="badge badge-cat">${h.gap_category}</span>
          <span class="badge badge-${h.severity}">${h.severity}</span>
          <span style="font-size:11px;font-weight:700;color:#be185d;">Opp: ${h.opportunity_score}</span>
          <span style="font-size:10.5px;color:#64748b;">obs=${h.observed_cooccurrences} / exp=${h.expected_cooccurrences}</span>
        </div>
        <div class="hole-rat">${escapeHtml(h.rationale)}</div>
      </div>`).join("");
    tabHoles.innerHTML = `
      <div class="sec-hdr"><span>Fastest-Emerging Temporal Frontiers</span></div>
      <div class="chip-list" style="margin-bottom:12px;">${fChips}</div>
      <div class="sec-hdr"><span>Top Cross-Cluster Structural Holes</span><span>Click to map</span></div>
      ${hCards || '<div class="empty-state">No severe cross-cluster structural holes detected at current threshold.</div>'}`;
    tabHoles.querySelectorAll("[data-jump]").forEach(btn => { btn.onclick = () => { switchTab("inspector"); selectNode(Number(btn.dataset.jump), true); }; });
    tabHoles.querySelectorAll("[data-hole]").forEach(card => { card.onclick = () => focusHole(Number(card.dataset.hole)); });
  }

  function selectNode(id, center = false) {
    state.selectedId = id; state.selectedHoleIdx = null;
    const it = itemById.get(id);
    if (it) {
      state.activeClusters.add(it.cluster);
      if (it.weights.Occurrences < state.minOcc) {
        state.minOcc = it.weights.Occurrences;
        minOccSlider.value = String(state.minOcc); minOccVal.textContent = String(state.minOcc);
      }
      if (center) { state.camX = it.x; state.camY = it.y; state.zoom = Math.max(state.zoom, 1.45); }
    }
    renderClusterPills(); renderInspector(); renderHolesTab(); draw();
  }
  function focusHole(idx) {
    if (state.selectedHoleIdx === idx) { state.selectedHoleIdx = null; }
    else {
      state.selectedHoleIdx = idx;
      const sh = holes[idx], u = itemById.get(sh.term_a_id), v = itemById.get(sh.term_b_id);
      if (u && v) {
        state.activeClusters.add(u.cluster); state.activeClusters.add(v.cluster);
        state.camX = 0.5 * (u.x + v.x); state.camY = 0.5 * (u.y + v.y); state.zoom = 1.15;
      }
    }
    renderClusterPills(); renderHolesTab(); draw();
  }
  function switchTab(t) {
    document.querySelectorAll(".tab-btn").forEach(b => b.classList.toggle("active", b.dataset.tab === t));
    tabInspector.style.display = t === "inspector" ? "block" : "none";
    tabHoles.style.display = t === "holes" ? "block" : "none";
  }
  function hitTest(mx, my) {
    const s = baseScale * state.zoom;
    let best = null, bestD = Infinity;
    for (const it of getVisibleItems()) {
      const [sx, sy] = worldToScreen(it.x, it.y);
      const r = Math.max(8, nodeRadiusWorld(it) * s + 4);
      const d = Math.hypot(mx - sx, my - sy);
      if (d <= r && d < bestD) { best = it; bestD = d; }
    }
    return best;
  }

  canvas.addEventListener("mousedown", e => { state.dragging = true; state.dragMoved = false; state.lastMX = e.offsetX; state.lastMY = e.offsetY; });
  window.addEventListener("mouseup", () => { state.dragging = false; });
  canvas.addEventListener("mousemove", e => {
    const mx = e.offsetX, my = e.offsetY;
    if (state.dragging) {
      const dx = mx - state.lastMX, dy = my - state.lastMY;
      if (Math.hypot(dx, dy) > 2) state.dragMoved = true;
      const s = baseScale * state.zoom;
      state.camX -= dx / s; state.camY += dy / s;
      state.lastMX = mx; state.lastMY = my; tooltip.style.display = "none"; draw(); return;
    }
    const hit = hitTest(mx, my), nh = hit ? hit.id : null;
    if (nh !== state.hoveredId) { state.hoveredId = nh; canvas.style.cursor = hit ? "pointer" : "grab"; draw(); }
    if (hit) {
      const cl = clusterById.get(hit.cluster);
      tooltip.innerHTML = `<div class="tt-title">${escapeHtml(hit.label)}</div>
        <div class="tt-sub">C${hit.cluster}: ${escapeHtml(cl?.name || "")}</div>
        <div class="tt-grid"><span>Occurrences: <b>${hit.weights.Occurrences}</b></span><span>Links: <b>${hit.weights.Links}</b></span>
        <span>Avg. Year: <b>${hit.scores["Avg. pub. year"].toFixed(1)}</b></span><span>Avg. Cites: <b>${hit.scores["Avg. citations"].toFixed(1)}</b></span></div>`;
      tooltip.style.display = "block";
      tooltip.style.left = Math.min(viewW - 290, mx + 14) + "px";
      tooltip.style.top = Math.min(viewH - 120, my + 14) + "px";
    } else tooltip.style.display = "none";
  });
  canvas.addEventListener("click", e => {
    if (state.dragMoved) return;
    const hit = hitTest(e.offsetX, e.offsetY);
    if (hit) { switchTab("inspector"); selectNode(hit.id, false); }
    else if (state.selectedHoleIdx !== null) { state.selectedHoleIdx = null; renderHolesTab(); draw(); }
  });
  canvas.addEventListener("wheel", e => {
    e.preventDefault();
    const [wxB, wyB] = screenToWorld(e.offsetX, e.offsetY);
    state.zoom = Math.max(0.45, Math.min(6.0, state.zoom * (e.deltaY < 0 ? 1.13 : 0.885)));
    const [wxA, wyA] = screenToWorld(e.offsetX, e.offsetY);
    state.camX += (wxB - wxA); state.camY += (wyB - wyA); draw();
  }, { passive: false });

  document.querySelectorAll(".mode-btn").forEach(btn => {
    btn.onclick = () => {
      document.querySelectorAll(".mode-btn").forEach(b => b.classList.remove("active"));
      btn.classList.add("active"); state.mode = btn.dataset.mode; renderLegend(); draw();
    };
  });
  document.querySelectorAll(".tab-btn").forEach(btn => { btn.onclick = () => switchTab(btn.dataset.tab); });
  minOccSlider.oninput = () => { state.minOcc = Number(minOccSlider.value); minOccVal.textContent = String(state.minOcc); densityDirty = true; draw(); };
  maxLinksSlider.oninput = () => { state.maxLinks = Number(maxLinksSlider.value); maxLinksVal.textContent = String(state.maxLinks); draw(); };
  document.getElementById("labelScaleSlider").oninput = e => { state.labelScale = Number(e.target.value); draw(); };

  const toggleHolesBtn = document.getElementById("toggleHolesBtn");
  toggleHolesBtn.onclick = () => {
    state.showHoles = !state.showHoles;
    toggleHolesBtn.classList.toggle("active-hole", state.showHoles);
    if (state.showHoles) switchTab("holes");
    draw();
  };
  document.getElementById("resetBtn").onclick = () => { state.camX = xMidData; state.camY = yMidData; state.zoom = 1.0; state.selectedHoleIdx = null; renderHolesTab(); draw(); };
  document.getElementById("exportPngBtn").onclick = () => { const a = document.createElement("a"); a.download = `vosviewer_${state.mode}.png`; a.href = canvas.toDataURL("image/png"); a.click(); };

  const searchInput = document.getElementById("searchInput"), searchResults = document.getElementById("searchResults");
  searchInput.addEventListener("input", () => {
    const q = searchInput.value.trim().toLowerCase();
    if (!q) { searchResults.classList.remove("open"); return; }
    const matches = items.filter(it => it.label.toLowerCase().includes(q)).slice(0, 12);
    searchResults.innerHTML = matches.length
      ? matches.map(it => `<div class="search-item" data-id="${it.id}"><span>${escapeHtml(it.label)}</span><span style="font-size:11px;color:#64748b;">n=${it.weights.Occurrences}</span></div>`).join("")
      : `<div class="search-item" style="color:#94a3b8;">No matching term</div>`;
    searchResults.querySelectorAll("[data-id]").forEach(el => {
      el.onclick = () => { switchTab("inspector"); selectNode(Number(el.dataset.id), true); searchResults.classList.remove("open"); searchInput.value = ""; };
    });
    searchResults.classList.add("open");
  });
  document.addEventListener("click", e => { if (!e.target.closest(".search-wrap")) searchResults.classList.remove("open"); });

  window.addEventListener("resize", resizeCanvas);
  renderClusterPills(); renderLegend(); renderInspector(); renderHolesTab(); resizeCanvas();
})();
</script>
</body>
</html>
"""


def export_interactive_html(model: dict[str, Any], out_path: Path) -> None:
    embedded = {
        "metadata": model["metadata"],
        "items": model["items"],
        "links": model["links"][:1500],
        "clusters": model["clusters"],
        "structural_holes": model["structural_holes"],
        "emerging_frontiers": model["emerging_frontiers"],
        "blue_ocean_topics": model["blue_ocean_topics"],
        "node_papers": model["node_papers"],
    }
    data_json = json.dumps(embedded, ensure_ascii=False, separators=(",", ":")).replace("</", "<\\/")
    topic_title = html.escape(_safe_str(model["metadata"].get("topic") or "Scientometric Network").replace('"', ""))
    html_out = _HTML_TEMPLATE.replace("__TOPIC_TITLE__", topic_title).replace("__VOS_DATA_JSON__", data_json)
    out_path.write_text(html_out, encoding="utf-8")


# =============================================================================
# CLI Entry Point & Dispatcher Hook `run(args)`
# =============================================================================

def run(args: argparse.Namespace) -> int:
    """Dispatcher entry point invoked by `research_discovery.py vosviewer` or standalone CLI."""
    try:
        raw_inputs = getattr(args, "input", None)
        if not raw_inputs:
            print("ERROR: --input is required.", file=sys.stderr)
            return 1
        input_paths = [Path(p) for p in (raw_inputs if isinstance(raw_inputs, list) else [raw_inputs])]
        out_dir = Path(getattr(args, "output_dir"))
        min_occ = int(getattr(args, "min_occurrences"))
        max_terms = int(getattr(args, "max_terms", 75) or 75)
        resolution = float(getattr(args, "resolution", 1.0) or 1.0)
        thesaurus_arg = getattr(args, "thesaurus", None)
        thesaurus_path = Path(thesaurus_arg) if thesaurus_arg else None
        cluster_out_arg = getattr(args, "cluster_summary_output", None)
        seed = int(getattr(args, "seed", 42) or 42)

        works, corpus_meta = load_and_merge_corpora(input_paths)
        if not works:
            print("ERROR: Input corpus contains 0 works.", file=sys.stderr)
            return 1

        synonyms, extra_stops = load_thesaurus(thesaurus_path)
        model = build_model(
            works=works,
            corpus_meta=corpus_meta,
            min_occurrences=min_occ,
            max_terms=max_terms,
            resolution=resolution,
            synonyms=synonyms,
            extra_stops=extra_stops,
            seed=seed,
        )
        meta = model["metadata"]
        if meta["num_items"] == 0:
            print("ERROR: Unable to extract connected co-occurring terms from corpus.", file=sys.stderr)
            return 1

        out_dir.mkdir(parents=True, exist_ok=True)
        cluster_out_path = Path(cluster_out_arg) if cluster_out_arg else (out_dir / "cluster_analysis.json")
        cluster_out_path.parent.mkdir(parents=True, exist_ok=True)

        export_vosviewer_json(model, out_dir / "vosviewer_network.json")
        export_vosviewer_txt(model, out_dir / "vosviewer_map.txt", out_dir / "vosviewer_network.txt")
        export_scopus_csv(works, model["doc_terms"], out_dir / "bibliographic_export.csv")
        export_ris(works, model["doc_terms"], out_dir / "bibliographic_export.ris")
        export_cluster_analysis(model, cluster_out_path)
        export_interactive_html(model, out_dir / "interactive_vosviewer.html")

        step_note = (
            f" (auto stepped down from {meta['requested_min_occurrences']})"
            if meta["stepped_down"]
            else ""
        )
        print(
            f"[vosviewer] Built network from {meta['total_works']} works -> "
            f"{meta['num_items']} terms (min_occ={meta['effective_min_occurrences']}{step_note}), "
            f"{meta['num_links']} links, {meta['num_clusters']} clusters (Q={meta['modularity_q']:.3f}), "
            f"{len(model['structural_holes'])} structural holes."
        )
        print(f"[vosviewer] Wrote VOSviewer JSON/TXT/CSV/RIS, HTML explorer, and {cluster_out_path.name} -> {out_dir}")
        return 0
    except Exception as exc:
        print(f"ERROR [vosviewer]: {exc}", file=sys.stderr)
        return 1


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Build authentic VOSviewer exports, structural-hole analysis, and offline interactive HTML (stdlib-only)."
    )
    parser.add_argument("--input", nargs="+", required=True, help="One or more normalized corpus JSON file(s)")
    parser.add_argument("--min-occurrences", type=int, required=True, help="Minimum term occurrence threshold (explicit)")
    parser.add_argument("--output-dir", required=True, help="Directory for VOSviewer exports and HTML explorer")
    parser.add_argument("--max-terms", type=int, default=75, help="Maximum canonical terms retained (default: 75)")
    parser.add_argument("--resolution", type=float, default=1.0, help="Louvain modularity resolution (default: 1.0)")
    parser.add_argument("--thesaurus", default=None, help="Optional JSON thesaurus {'synonyms': {...}, 'stopwords': [...]}")
    parser.add_argument("--cluster-summary-output", default=None, help="Optional custom path for cluster_analysis.json")
    parser.add_argument("--seed", type=int, default=42, help="Deterministic random seed (default: 42)")
    return parser


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()
    return run(args)


if __name__ == "__main__":
    sys.exit(main())
