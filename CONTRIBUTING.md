# Contributing to `research-discovery`

Thank you for your interest in improving `research-discovery`! Contributions from researchers, scientometricians, software engineers, and agent-skill builders across all disciplines are warmly welcome.

---

## Core Design Principles

Before opening a pull request, please keep these architectural invariants in mind:

1. **Strictly Domain-Agnostic**: Nothing in `SKILL.md`, `scripts/`, `references/`, `templates/`, or `README.md` may hardcode terminology, stop-lists, or assumptions specific to a single discipline. Domain customization belongs in user-supplied `--query`, `--facets-file`, or `--thesaurus` inputs.
2. **Pure Python 3 Stdlib Core**: `scripts/research_discovery.py` and its sibling `rd_*.py` modules MUST remain **zero external dependencies** (Python 3.9+ standard library only) so they run cleanly via `uv run` or plain `python3` in any environment. Optional visual rendering dependencies (`matplotlib`, `numpy`, `scipy`) remain isolated inside PEP 723 inline metadata in `scripts/render_figures.py`.
3. **Explicit Parameters, Zero Silent Caps**: CLI commands that retrieve or threshold literature must keep explicit required parameters (`--limit`, `--top-n`, `--min-occurrences`, `--output`/`--output-dir`). Never introduce hidden truncation defaults.
4. **Respectful API Rate Limiting**: Any new bibliographic connector must route HTTP calls through the cross-process file-lock rate limiter in `rd_common.py` (`time.monotonic()` + `fcntl.flock`/`msvcrt`), respect documented official limits (or `1.0 req/s` when undocumented), use exponential backoff on `429`/`5xx`, and surface `4xx` response bodies clearly.
5. **Strict Zero-Hallucination Verification**: Never weaken `verify`. Any unverified DOI, PMID, or arXiv ID, broken score arithmetic, Markdown↔JSON parity mismatch, or invalid VOSviewer schema must exit with code `1` and report exact file/line details.
6. **Cross-Agent Portability**: All skill documentation and workflows must stay compatible with **Claude Code**, **Antigravity**, and **Codex** in both single-agent and multi-agent execution modes.

---

## Setting Up Your Local Environment

```bash
git clone https://github.com/maliknaharmn/research-discovery.git
cd research-discovery

# Verify Python 3.9+ and optional uv
python3 --version
uv --version  # optional but recommended

# Compile-check all Python scripts
python3 -m py_compile skills/research-discovery/scripts/*.py

# Verify CLI help text for every subcommand
uv run skills/research-discovery/scripts/research_discovery.py --help
uv run skills/research-discovery/scripts/research_discovery.py fetch --help
uv run skills/research-discovery/scripts/research_discovery.py analyze --help
uv run skills/research-discovery/scripts/research_discovery.py vosviewer --help
uv run skills/research-discovery/scripts/research_discovery.py verify --help
```

---

## Pull Request Checklist

Before submitting a PR, confirm that:

- [ ] **Syntax & CLI checks pass**: `python3 -m py_compile skills/research-discovery/scripts/*.py` exits `0` and all `--help` flags render cleanly.
- [ ] **No third-party imports in core CLI**: `research_discovery.py` and `rd_*.py` run under plain `python3` without a virtual environment.
- [ ] **Self-test & validation pass**:
  - `verify` rejects a deliberately injected fake DOI/PMID with exit code `1`.
  - End-to-end test on at least one validation topic in `examples/validation_topics.md` (`fetch` → `analyze` → `vosviewer` → `verify`) completes cleanly with exit code `0`.
- [ ] **Documentation stays in sync**: Any CLI flag, output schema, or rubric change is reflected across `SKILL.md`, `references/*.md`, `templates/*.md`, `README.md`, and `CHANGELOG.md`.
- [ ] **No generated run artifacts committed**: Keep `out/`, cache directories, and `.env` files out of Git (verify with `git status`).
- [ ] **Clean Markdown & Mermaid diagrams**: Check that all relative links resolve and Mermaid labels containing special characters are quoted.

---

## Ideas for High-Value Contributions

- **New Bibliographic Connectors**: CrossRef, Semantic Scholar, Dimensions, bioRxiv/medRxiv, or institutional repository adapters conforming to the normalized corpus schema (`references/database-routing.md` §3).
- **Local Importers**: Improved parsers for EndNote XML, CSV exports from Web of Science / Scopus / Dimensions, or Zotero CSL-JSON.
- **VOSviewer & Scientometric Enhancements**: Co-authorship networks, bibliographic coupling, temporal burst detection, or additional interactive filters in `interactive_vosviewer.html` (maintaining zero external CDNs).
- **Verification Extensions**: Automated arXiv ID format normalization, reference-list cross-checks, or optional JATS/LaTeX report auditing.

---

## Reporting Issues

When filing a bug report or feature request, please include:
- Your agent harness (`Claude Code`, `Antigravity`, `Codex`, or standalone CLI) and OS/Python version.
- The exact command run (redacting any private API keys).
- Relevant log excerpts from `queries_log.json` or `verification_audit.json`.

---

## Code of Conduct

Be constructive, rigorous, and welcoming. Debate technical and methodological choices on evidence, credit upstream scholarship accurately, and help keep this tool accessible to researchers everywhere.
