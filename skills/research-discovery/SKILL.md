---
name: research-discovery
description: >-
  End-to-end scientific research discovery and gap-finding workflow for
  researchers across any discipline—supporting single-topic, cross-topic, and
  interdisciplinary inquiries. Mines bibliographic corpora (OpenAlex plus
  optional domain databases or local BibTeX/RIS files), computes scientometric
  trends and structural holes, exports VOSviewer-compatible networks and
  visualizations, ranks testable research gaps and topic ideas, and enforces a
  strict zero-hallucination citation provenance audit. Works in single-agent or
  multi-agent modes across Claude Code, Antigravity, and Codex.
metadata:
  version: "1.0.0"
  license: MIT
  agents: ["claude-code", "antigravity", "codex"]
---

# Research Discovery

## Overview

`research-discovery` turns one or more research topics, keywords, questions, or local bibliographic files into an evidence-backed, reproducible research discovery package. It works for **single-topic deep dives**, **cross-topic intersections**, and **interdisciplinary research** across any scholarly field, in either **single-agent (sequential)** or **multi-agent (parallel)** mode, and runs portably across **Claude Code**, **Antigravity**, and **Codex**.

Key guarantees:
- **User-selected outputs:** Ask the researcher which deliverables to generate upfront unless already specified in the prompt.
- **Evidence-first & reproducible:** All corpus metrics, VOSviewer networks, and gap rankings derive from real bibliographic records written to files.
- **Strict zero-hallucination provenance:** Every DOI, PMID, arXiv ID, metric, and rubric score in final reports must pass automated verification against raw API/local corpora before delivery.

## Dependencies

This skill integrates with existing scientific skills when installed in your environment, while keeping a **portable zero-dependency Python 3 CLI (`uv run`)** so it also works standalone in Claude Code, Codex, and minimal setups:

- **`uv`** — Recommended runner for deterministic execution (`uv run scripts/research_discovery.py ...` and PEP 723 figure rendering).
- **`literature-search-openalex`** *(optional ecosystem skill)* — Primary multidisciplinary bibliometric conventions and OpenAlex filter patterns; falls back to `scripts/research_discovery.py fetch --source openalex`.
- **`pubmed-database`** & **`literature-search-europepmc`** *(optional)* — Deep biomedical, clinical, and public-health retrieval; falls back to `--source pubmed` / `--source europepmc`.
- **`literature-search-arxiv`** & **`literature-search-biorxiv`** *(optional)* — Rapid preprint discovery in CS, AI, physics, math, economics, and life sciences; falls back to `--source arxiv` or OpenAlex preprint filters.
- **`research-gap-finder`** *(optional)* — Canonical 4-category gap taxonomy, 4-part Testability Gate, anchored scoring rubric, and dual Markdown + JSON deliverable contract (distilled for standalone portability in `references/gap-scoring-rubric.md`).

## Quick Start

```bash
# 1. Fetch a deduplicated OpenAlex corpus (explicit --limit required)
uv run scripts/research_discovery.py fetch \
  --source openalex \
  --query '"urban heat island" AND "green infrastructure"' \
  --year-from 2018 --year-to 2026 --limit 200 \
  --output out/data/corpus_raw.json \
  --log-output out/data/queries_log.json

# 2. Compute scientometric trends, velocity, silos, and structural holes
uv run scripts/research_discovery.py analyze \
  --input out/data/corpus_raw.json \
  --top-n 25 \
  --output out/data/corpus_summary.json

# 3. Export VOSviewer files (JSON, map/network txt, CSV, RIS) + offline HTML explorer
uv run scripts/research_discovery.py vosviewer \
  --input out/data/corpus_raw.json \
  --min-occurrences 4 \
  --output-dir out/vosviewer

# 4. (Optional) Render 4 publication-grade 300-DPI PNG figures
uv run scripts/render_figures.py \
  --vosviewer-json out/vosviewer/vosviewer_network.json \
  --cluster-analysis out/vosviewer/cluster_analysis.json \
  --corpus-summary out/data/corpus_summary.json \
  --output-dir out/vosviewer/figures

# 5. Strictly audit all reports, DOIs/PMIDs/arXiv IDs, rubric math, and VOSviewer exports
uv run scripts/research_discovery.py verify \
  --corpus out/data/corpus_raw.json \
  --reports-dir out/reports \
  --gaps-json out/reports/research_gaps_hypotheses.json \
  --vosviewer-dir out/vosviewer \
  --output out/qa/verification_audit.json
```

## Deliverable Selection Protocol (Phase 0 — Mandatory)

Before mining data, inspect the user's prompt:
- **If the user already named specific outputs** (e.g., "give me VOSviewer maps and Top 10 research gaps"), proceed directly with those outputs—do not ask redundant questions.
- **Otherwise**, present this concise menu and ask which deliverables (and optional scope modifiers) they want:
  1. **Topic Ideas Portfolio** (`01_topic_ideas_portfolio.md`) — Non-overlapping, high-novelty research topic ideas mapped to clusters, methods, and target venues.
  2. **VOSviewer Network, Exports & Visualizations** (`vosviewer/`) — Official VOSviewer JSON, `map.txt`/`network.txt`, Scopus-compatible `.csv`, `.ris`, offline `interactive_vosviewer.html`, and 300-DPI PNG maps.
  3. **Top-N Ranked Research Gaps & Testable Hypotheses** (`02_topN_research_gaps.md` + `research_gaps_hypotheses.json`) — Transparently scored gaps (default Top 10) passing the 4-part Testability Gate.
  4. **Executive Methodology & Reproducibility Brief** (`03_methodology_brief.md`) — PRISMA-ScR/bibliometric search log, VOSviewer usage instructions, and audit summary.

Also ask (only if ambiguous): target time window (default last 10 years), execution preference (**single-agent** vs. **multi-agent** when supported), and whether they have local `.ris`/`.bib` files to merge.

## Workflow Architecture

Consult `references/multi-agent-playbook.md` to choose between **Single-Agent Sequential** (token-efficient default) and **Multi-Agent Parallel** (Claude Code subagents, Antigravity `/swarm`, or Codex parallel workers).

### Stage 1: Query Scoping & Corpus Acquisition
1. Translate the researcher's topic(s) into focused Boolean/facet queries. Consult `references/database-routing.md` to pair **OpenAlex** (universal core) with optional discipline databases (`pubmed`, `europepmc`, `arxiv`) or `--source local` (`.ris`/`.bib`).
2. Run `fetch` (or delegate to installed ecosystem skills and normalize into the shared corpus schema). Always specify `--limit` explicitly.
3. **Automatic transparent recalibration:** If raw hits `< 50`, broaden synonyms or relax `--year-from`; if noisy (`> 5,000` or off-topic drift), tighten title/abstract facets. Log every adjustment in `queries_log.json`.

### Stage 2: Scientometric & Structural-Hole Analysis
Run `analyze` on one or more corpus files (`--input` accepts multiple paths for cross-database merging). Review `corpus_summary.json` for:
- Annual publication volume, CAGR, and recent emergence share.
- High-citation anchor papers and high **citation-velocity** (`citations / age_years`) emerging leaders.
- Journal & venue citation asymmetries, geographic disparities, and methodological distribution.
- **Structural holes:** Term/cluster pairs with high individual prominence/recency but near-zero observed vs. expected co-occurrence (`O/E` ratio).

### Stage 3: VOSviewer Mapping & Visualization (If Selected)
1. Run `vosviewer` with an explicit `--min-occurrences` (targeting 40–85 legible canonical terms; the CLI transparently steps down if `< 15` terms qualify and records the adjusted threshold).
2. Review `vosviewer/cluster_analysis.json` for Louvain cluster themes, emerging temporal fronts, Blue Ocean quadrant terms, and under-bridged structural holes.
3. Optionally run `scripts/render_figures.py` for 4 static 300-DPI PNGs (`vos_network_clusters.png`, `vos_overlay_year.png`, `vos_density_map.png`, `trend_and_gap_matrix.png`). Visually inspect generated PNGs when image reading is available and re-render if labels collide. See `references/vosviewer-spec.md`.

### Stage 4: Synthesis — Topic Ideas & Top-N Research Gaps (If Selected)
Follow `references/gap-scoring-rubric.md` and the templates in `templates/`:
- Classify every gap into the 4 canonical categories: `methodological`, `theoretical`, `application`, or `interdisciplinary`.
- Separate **saturated/descriptive** zones from **emerging/high-leverage** frontiers.
- Enforce the **4-part Testability Gate** on every hypothesis (clear variable/mechanism, measurable outcome, explicit falsification condition, feasible verification design).
- Score every gap and hypothesis using the **purely scientific 5-axis rubric (1–5 anchored)**:
  `Composite (0–100) = 20 × (0.25·Innovation + 0.20·Feasibility + 0.25·Impact + 0.15·CitationPotential + 0.15·EvidenceScarcity)`
- Enforce disambiguated priority tiering: `LOW` veto if `Innovation ≤ 2` or `Feasibility ≤ 2`; `HIGH` if `Innovation ≥ 4`, `Feasibility ≥ 3`, `Impact ≥ 4`; otherwise `MEDIUM`.
- Write both human-readable Markdown and synchronized `research_gaps_hypotheses.json`.

### Stage 5: Strict Zero-Hallucination Audit (Mandatory — Always Run)
Run `scripts/research_discovery.py verify` against all generated reports, JSON files, and VOSviewer exports.
- **Zero silent bypass:** `verify` exits with code `1` if **any** DOI, PMID, or arXiv ID cited in a report is absent from the raw corpus, if any composite score or priority tier fails arithmetic verification, if Markdown↔JSON parity diverges, or if VOSviewer files fail schema checks.
- Repair every flagged defect and re-run `verify` until **0 defects** before presenting final outputs.

## Utility Scripts

All commands write structured data to files (`--output` / `--output-dir`) and emit only concise status lines to stdout.

- `uv run scripts/research_discovery.py fetch --source <openalex|pubmed|europepmc|arxiv|local> --query <STR> --limit <INT> --output <JSON> [--year-from INT] [--year-to INT] [--mailto EMAIL] [--local-file PATH] [--log-output JSON]`
- `uv run scripts/research_discovery.py analyze --input <JSON...> --top-n <INT> --output <JSON> [--facets-file JSON] [--recent-from INT]`
- `uv run scripts/research_discovery.py vosviewer --input <JSON...> --min-occurrences <INT> --output-dir <DIR> [--max-terms INT] [--resolution FLOAT] [--thesaurus JSON]`
- `uv run scripts/research_discovery.py verify --corpus <JSON...> --output <JSON> [--reports-dir DIR] [--report-file FILE...] [--gaps-json JSON] [--vosviewer-dir DIR]`
- `uv run scripts/render_figures.py --vosviewer-json <JSON> --cluster-analysis <JSON> --corpus-summary <JSON> --output-dir <DIR> [--dpi 300]`

## Rate Limiting

`scripts/research_discovery.py` enforces documented limits via a **cross-process file-lock rate limiter** (`fcntl.flock` / `msvcrt`) using `time.monotonic()`, so parallel subagents safely share machine-wide quotas:
- **OpenAlex:** `5.0 req/s` polite spacing (official max 10 req/s with `mailto`).
- **PubMed E-utilities:** `2.5 req/s` (no key; official max 3 req/s) or `8.0 req/s` when `NCBI_API_KEY` is set (official max 10 req/s).
- **Europe PMC:** `4.0 req/s` polite spacing.
- **arXiv API:** `0.32 req/s` (`3.10s` spacing; official limit 1 req / 3s).
- **Fallback / unspecified APIs:** `1.0 req/s`.
- HTTP `429` triggers exponential backoff and raises `RateLimitError` with URL and rate limit if exhausted; `5xx` retries with exponential backoff; `4xx` surfaces the API response body for self-correction.

## Common Mistakes

1. **Citing papers from model memory:** Never cite a paper, DOI, PMID, or statistic not present in the fetched corpus files. Always let `verify` certify 100% provenance.
2. **Silently capping retrieval:** Never rely on implicit result limits. Always pass explicit `--limit` to `fetch` and document raw vs. kept counts in `queries_log.json`.
3. **Treating descriptive saturation as a high-novelty gap:** Check `corpus_summary.json` and `cluster_analysis.json` for saturated clusters and methodological deficits before ranking gaps.
4. **Dumping raw JSON into context:** Never print full corpora to stdout; read targeted fields from summary JSON files to keep context lean.
