#!/usr/bin/env python3
# /// script
# requires-python = ">=3.9"
# dependencies = []
# ///
"""Portable, zero-dependency CLI for the research-discovery Agent Skill.

Subcommands:
  fetch      Mine and normalize corpora from OpenAlex, PubMed, Europe PMC,
             arXiv, or local RIS/BibTeX files with cross-process rate limiting,
             deduplication, transparent recalibration, and fallback logging.
  analyze    Compute annual trends, CAGR, citation velocity, venue & geographic
             disparities, methodological profiles, and structural-hole matrices
             across one or more normalized corpus JSON files.
  vosviewer  Generate authentic VOSviewer exports (JSON, map.txt, network.txt,
             Scopus CSV, RIS), offline interactive HTML explorer, and
             cluster_analysis.json.
  verify     Strictly audit reports, JSON gaps/hypotheses, VOSviewer exports,
             citation provenance (DOI/PMID/arXiv), rubric arithmetic, and
             Markdown-JSON parity (exits 1 on any defect).

Runs via `uv run scripts/research_discovery.py ...` or plain `python3`.
Python 3.9+ standard library only.
"""

from __future__ import annotations

import argparse
import importlib
import sys
from pathlib import Path
from typing import Optional, Sequence

SCRIPT_DIR = Path(__file__).resolve().parent
if str(SCRIPT_DIR) not in sys.path:
    sys.path.insert(0, str(SCRIPT_DIR))

from rd_common import APIRequestError, RateLimitError, eprint  # noqa: E402


def _positive_int(value: str) -> int:
    try:
        ival = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"Expected integer, got {value!r}") from exc
    if ival < 1:
        raise argparse.ArgumentTypeError(f"Value must be >= 1, got {ival}")
    return ival


def _positive_float(value: str) -> float:
    try:
        fval = float(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(f"Expected float, got {value!r}") from exc
    if fval <= 0.0:
        raise argparse.ArgumentTypeError(f"Value must be > 0, got {fval}")
    return fval


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="research_discovery.py",
        description=(
            "Domain-agnostic scientific research discovery CLI: fetch, analyze, "
            "vosviewer, and verify (pure Python 3 stdlib)."
        ),
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # --- fetch ---
    p_fetch = sub.add_parser(
        "fetch",
        help="Fetch and normalize bibliographic records into corpus_raw.json",
    )
    p_fetch.add_argument(
        "--source",
        required=True,
        choices=["openalex", "pubmed", "europepmc", "arxiv", "local"],
        help="Bibliographic database or local file source.",
    )
    p_fetch.add_argument(
        "--query",
        type=str,
        default=None,
        help="Boolean/keyword search query (required unless --queries-file or --source local).",
    )
    p_fetch.add_argument(
        "--queries-file",
        type=Path,
        default=None,
        help="Optional JSON file defining multiple facet queries.",
    )
    p_fetch.add_argument(
        "--limit",
        required=True,
        type=_positive_int,
        help="Explicit maximum number of deduplicated works to retain (no silent default).",
    )
    p_fetch.add_argument(
        "--output",
        required=True,
        type=Path,
        help="Output path for normalized corpus JSON (e.g. out/data/corpus_raw.json).",
    )
    p_fetch.add_argument(
        "--log-output",
        type=Path,
        default=None,
        help="Output path for queries_log.json (default: <output-dir>/queries_log.json).",
    )
    p_fetch.add_argument("--year-from", type=int, default=None, help="Inclusive start publication year.")
    p_fetch.add_argument("--year-to", type=int, default=None, help="Inclusive end publication year.")
    p_fetch.add_argument(
        "--mailto",
        type=str,
        default=None,
        help="Contact email for OpenAlex/NCBI polite pool (falls back to OPENALEX_MAILTO).",
    )
    p_fetch.add_argument(
        "--api-key",
        type=str,
        default=None,
        help="Optional API key (falls back to OPENALEX_API_KEY / NCBI_API_KEY).",
    )
    p_fetch.add_argument(
        "--local-file",
        type=Path,
        nargs="+",
        default=None,
        help="Path(s) to local .ris or .bib file(s) for --source local (or merging).",
    )
    p_fetch.add_argument(
        "--facet",
        type=str,
        default="primary",
        help="Facet label attached to fetched works (default: primary).",
    )
    p_fetch.add_argument(
        "--types",
        type=str,
        default="article|review",
        help="OpenAlex work type filter (default: article|review; pass 'all' to disable).",
    )
    p_fetch.add_argument(
        "--language",
        type=str,
        default="en",
        help="OpenAlex language filter (default: en; pass 'all' to disable).",
    )
    p_fetch.add_argument(
        "--no-recalibrate",
        action="store_true",
        help="Disable automatic recalibration when raw hits < 50 or > 5000.",
    )
    p_fetch.add_argument(
        "--no-fallback",
        action="store_true",
        help="Disable automatic OpenAlex fallback when a secondary API fails.",
    )

    # --- analyze ---
    p_analyze = sub.add_parser(
        "analyze",
        help="Compute scientometric trends, citation velocity, silos, and structural holes",
    )
    p_analyze.add_argument(
        "--input",
        required=True,
        nargs="+",
        type=Path,
        help="One or more normalized corpus JSON files (merged and deduplicated).",
    )
    p_analyze.add_argument(
        "--top-n",
        required=True,
        type=_positive_int,
        help="Explicit number of top papers, venues, countries, and structural holes to output.",
    )
    p_analyze.add_argument(
        "--output",
        required=True,
        type=Path,
        help="Output path for corpus_summary.json.",
    )
    p_analyze.add_argument(
        "--facets-file",
        type=Path,
        default=None,
        help="Optional JSON defining custom construct/term groups for structural-hole matrix.",
    )
    p_analyze.add_argument(
        "--recent-from",
        type=int,
        default=None,
        help="Start year for recent emergence/velocity window (default: max_year - 3).",
    )

    # --- vosviewer ---
    p_vos = sub.add_parser(
        "vosviewer",
        help="Export VOSviewer JSON/map/network/CSV/RIS, offline HTML explorer, and cluster_analysis.json",
    )
    p_vos.add_argument(
        "--input",
        required=True,
        nargs="+",
        type=Path,
        help="One or more normalized corpus JSON files.",
    )
    p_vos.add_argument(
        "--min-occurrences",
        required=True,
        type=_positive_int,
        help="Minimum term occurrence threshold (auto-steps down transparently if <15 terms qualify).",
    )
    p_vos.add_argument(
        "--output-dir",
        required=True,
        type=Path,
        help="Directory for VOSviewer exports, interactive_vosviewer.html, and cluster_analysis.json.",
    )
    p_vos.add_argument(
        "--max-terms",
        type=_positive_int,
        default=75,
        help="Maximum canonical terms retained in the network (default: 75).",
    )
    p_vos.add_argument(
        "--resolution",
        type=_positive_float,
        default=1.0,
        help="Louvain modularity resolution parameter (default: 1.0).",
    )
    p_vos.add_argument(
        "--thesaurus",
        type=Path,
        default=None,
        help="Optional JSON thesaurus: {'synonyms': {'alias': 'canonical'}, 'stopwords': [...]}",
    )
    p_vos.add_argument(
        "--cluster-summary-output",
        type=Path,
        default=None,
        help="Optional override path for cluster_analysis.json (default: <output-dir>/cluster_analysis.json).",
    )

    # --- verify ---
    p_verify = sub.add_parser(
        "verify",
        help="Strictly audit citations (DOI/PMID/arXiv), rubric math, parity, and VOSviewer schemas",
    )
    p_verify.add_argument(
        "--corpus",
        required=False,
        nargs="+",
        type=Path,
        default=None,
        help="One or more raw normalized corpus JSON files (required unless --selftest).",
    )
    p_verify.add_argument(
        "--output",
        required=False,
        type=Path,
        default=None,
        help="Output path for verification_audit.json (required unless --selftest).",
    )
    p_verify.add_argument(
        "--reports-dir",
        type=Path,
        default=None,
        help="Directory containing Markdown/JSON report files to audit.",
    )
    p_verify.add_argument(
        "--report-file",
        nargs="+",
        type=Path,
        default=None,
        help="Specific report file(s) to audit.",
    )
    p_verify.add_argument(
        "--gaps-json",
        type=Path,
        default=None,
        help="Path to research_gaps_hypotheses.json for rubric math, Testability Gate, and parity checks.",
    )
    p_verify.add_argument(
        "--vosviewer-dir",
        type=Path,
        default=None,
        help="Directory containing VOSviewer exports to schema-validate.",
    )
    p_verify.add_argument(
        "--selftest",
        action="store_true",
        help="Run built-in verification self-test confirming strict rejection of fabricated DOIs/scores.",
    )

    return parser


MODULE_MAP = {
    "fetch": "rd_fetch",
    "analyze": "rd_analyze",
    "vosviewer": "rd_vosviewer",
    "verify": "rd_verify",
}


def main(argv: Optional[Sequence[str]] = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    mod_name = MODULE_MAP[args.command]

    try:
        mod = importlib.import_module(mod_name)
    except ImportError as exc:
        eprint(f"ERROR: Could not import subcommand module '{mod_name}': {exc}")
        return 1

    run_fn = getattr(mod, "run", None)
    if not callable(run_fn):
        eprint(f"ERROR: Module '{mod_name}' does not expose callable run(args).")
        return 1

    try:
        result = run_fn(args)
        return int(result) if isinstance(result, int) else 0
    except RateLimitError as exc:
        eprint(f"RATE LIMIT ERROR: {exc}")
        return 1
    except APIRequestError as exc:
        eprint(f"API REQUEST ERROR: {exc}")
        return 1
    except (FileNotFoundError, ValueError, RuntimeError) as exc:
        eprint(f"ERROR: {exc}")
        return 1
    except KeyboardInterrupt:
        eprint("Interrupted.")
        return 130


if __name__ == "__main__":
    sys.exit(main())
