# Changelog

All notable changes to `research-discovery` will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.0.0] - 2026-12-14

### Added
- **Cross-Agent Skill Specification (`skills/research-discovery/SKILL.md`)**:
  - Open Agent Skills metadata compatible with **Claude Code**, **Antigravity**, and **Codex**.
  - Phase 0 opt-in deliverable selection menu allowing researchers to request any subset of Topic Ideas Portfolio, VOSviewer Exports & Visualizations, Top-N Ranked Research Gaps + JSON, and Executive Methodology Brief.
  - Dual execution modes: **Single-Agent Sequential** (token-efficient default) and **Multi-Agent Parallel** (2-wave disjoint directory ownership via native subagents or `/swarm`).
- **Zero-Dependency Python 3 Stdlib CLI (`skills/research-discovery/scripts/research_discovery.py`)**:
  - `fetch`: Multi-source bibliographic retrieval and normalization across **OpenAlex**, **PubMed**, **Europe PMC**, **arXiv**, and **local `.ris`/`.bib` exports** with cross-process file-lock rate limiting (`fcntl.flock`/`msvcrt` + `time.monotonic()`), exponential backoff on `429`/`5xx`, explicit required `--limit`, deduplication, and transparent query recalibration/fallback logging (`queries_log.json`).
  - `analyze`: Multi-corpus scientometric analysis computing yearly growth/CAGR, citation velocity, journal/venue landscapes, geographic distribution, methodological profiles, and cross-term structural-hole matrices tagged with canonical gap categories.
  - `vosviewer`: Pure-stdlib VOSviewer Association Strength normalization, deterministic Louvain modularity clustering, 2D force-directed layout, automatic `--min-occurrences` step-down, optional `--thesaurus` support, official `vosviewer_network.json`, `vosviewer_map.txt`/`vosviewer_network.txt`, Scopus-compatible `bibliographic_export.csv`, `bibliographic_export.ris`, standalone zero-CDN offline `interactive_vosviewer.html`, and `cluster_analysis.json`.
  - `verify`: Strict zero-hallucination provenance and quality gate certifying 100% DOI/PMID/arXiv ID presence against raw corpora, 5-axis composite score & priority-tier arithmetic, Markdown↔JSON parity, and VOSviewer export schema validity (non-zero exit with exact file and line on any defect).
- **Optional Publication-Grade Figure Renderer (`skills/research-discovery/scripts/render_figures.py`)**:
  - PEP 723 inline-dependency script (`uv run`) generating 4 collision-free 300-DPI PNG figures (`vos_network_clusters.png`, `vos_overlay_year.png`, `vos_density_map.png`, `trend_and_gap_matrix.png`) with graceful offline fallback.
- **Reference Guides & Templates (`skills/research-discovery/references/`, `templates/`)**:
  - `gap-scoring-rubric.md`: Canonical 4-category gap taxonomy (`methodological`, `theoretical`, `application`, `interdisciplinary`), mandatory 4-part Testability Gate, purely scientific 5-axis scoring formula (`20 × (0.25·I + 0.20·F + 0.25·Imp + 0.15·C + 0.15·S)`), disambiguated priority tier precedence, and JSON schema.
  - `database-routing.md`: Discipline-to-database routing matrix, API rate limits, and normalized corpus JSON schema.
  - `multi-agent-playbook.md`: Sequential vs. parallel delegation runbooks across Claude Code, Antigravity, and Codex.
  - `vosviewer-spec.md`: Association Strength, Louvain clustering, and VOSviewer file format contracts.
  - Reusable Markdown report templates (`topic-ideas-template.md`, `research-gaps-template.md`, `methodology-brief-template.md`).
- **Documentation & Validation Examples**:
  - Comprehensive `README.md`, MIT `LICENSE`, `CONTRIBUTING.md`, `examples/sample_workflow_walkthrough.md`, and `examples/validation_topics.md` covering 4 distinct scholarly disciplines.
