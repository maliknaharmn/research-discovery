# End-to-End Cross-Disciplinary Validation Results

This document records the live end-to-end validation of the `research-discovery` skill (`v1.0.0`) across **4 distinct scientific disciplines**, **10 strict negative/positive audit controls**, and a **static Python 3.9 / Windows portability review** of all bundled CLI scripts.

All runs executed the repository's pure-stdlib CLI (`skills/research-discovery/scripts/research_discovery.py`) and optional PEP 723 static figure renderer (`skills/research-discovery/scripts/render_figures.py`) end-to-end:

```text
fetch → analyze → vosviewer → render_figures (optional) → gap synthesis → verify (strict exit-0 gate)
```

---

## 1. Cross-Disciplinary End-to-End Validation Matrix

| Discipline | Topic Query & Sources | Raw / Dedup / Kept Works | Recalibration & Fallback Behavior | VOSviewer Network & Figures | Synthesis & `verify` Audit |
| :--- | :--- | :--- | :--- | :--- | :--- |
| **Environmental Science** (`urban-heat-island`) | `"urban heat island" AND "green infrastructure"` (`2016–2026`; **OpenAlex**) | `1,002` raw hits → `180` fetched → **`180` unique** (`CAGR 27.33%`, `h=56`) | None needed (`recalibration_notes=[]`, `fallback_used=false`) | `75` terms (`min_occ=10`), `2,455` links, `5` clusters (`Q=0.107`), `25` structural holes; **4 × 300-DPI PNGs** visually verified (0 collisions) | **PASS (`exit 0`, `0` defects)** — `27` DOI mentions (`19` unique, incl. parenthesized Lancet DOI), `5` gaps (`96.0→76.0`), `5` hypotheses (`HIGH`/`MEDIUM`), `7/7` VOSviewer exports |
| **Toxicology / Medicine** (`microplastics-health`) | `"microplastics" AND "human health"` (`2018–2026`; **OpenAlex + PubMed** merged + `--thesaurus`) | OA: `5,246` hits → `149` unique; PM: `2,935` hits → `149` unique; merged: `298` → **`278` unique** (`20` cross-DB dups merged; `CAGR 34.59%`, `h=66`) | High-volume recalibration triggered cleanly on OpenAlex (`5,246 > 5,000` → re-ranked by query-token density); `fallback_used=false` | `60` terms (`eff_min_occ=9`), `1,234` links, `5` clusters (`Q=0.155`), `25` structural holes; offline `render_figures.py` graceful advisory verified (`exit 0`) | **PASS (`exit 0`, `0` defects)** — `45` DOI mentions (`29` unique), `43` PMID mentions (`28` unique), `43` inline DOI↔PMID pairs, `5` gaps (`96.0→75.0`, all 4 categories + `LOW [Moonshot]`), `5` hypotheses, `7/7` VOSviewer exports |
| **Computer Science / AI** (`llm-hallucination`) | `"large language model" AND (hallucination OR "scientific discovery")` (`2019–2026`; **OpenAlex + arXiv** merged) | OA: `5,461` hits → `149` unique; arXiv: `50` via fallback; merged: `199` → **`149` unique** (`2023–2026`, `CAGR +239.12%`, `h=36`, `26` arXiv IDs) | High-volume recalibration (`5,461 > 5,000`) **and** transparent secondary-API fallback (`export.arxiv.org` HTTP 403 → OpenAlex, `fallback_used=true` + error body logged) | `65` terms (`eff_min_occ=5`), `1,018` links, `6` clusters (`Q=0.215`), `25` structural holes; **4 × 300-DPI PNGs** visually verified (0 collisions) | **PASS (`exit 0`, `0` defects)** — `30` DOI mentions (`17` unique), `5` gaps (`96.0→76.0`), `6` hypotheses (`HIGH` + `LOW [Moonshot]` `F=2` veto), `7/7` VOSviewer exports *(50 expected cross-file dedup warnings from fallback overlap)* |
| **Economics & Finance** (`cbdc-inclusion`) | `"central bank digital currency" AND "financial inclusion"` (`2019–2026`; **OpenAlex + local `.ris`/`.bib`** + `--thesaurus`) | OA: `464` hits → `157` unique; Local: `5` (`3 .ris` + `2 .bib`); merged: `162` → **`157` unique** (`CAGR 85.69%`, `h=25`) | None needed (`recalibration_notes=[]`, `fallback_used=false`); custom thesaurus merged `cbdc`/`cbdcs`/`retail cbdc` cleanly | `70` terms (`eff_min_occ=8`), `1,817` links, `4` clusters (`Q=0.137`), `25` structural holes; offline `render_figures.py` graceful advisory verified (`exit 0`) | **PASS (`exit 0`, `0` defects)** — `21/21` unique verified DOIs, `5` gaps (`96.0→74.0`, `4 HIGH` + `1 MEDIUM`), `5` hypotheses, `7/7` VOSviewer exports |

---

## 2. Strict Verification Controls (Negative & Positive Control Suite)

Every control ran directly through `research_discovery.py verify` in strict mode (default) under stock Python `3.9.6`. All **10/10** controls matched expected exit codes and defect categories:

| Control Case | Injected Condition | Expected Exit | Actual Exit | Defect Category Caught | Result |
| :--- | :--- | :---: | :---: | :--- | :---: |
| `00_positive_control_clean` | Clean baseline corpus (DOI + PMID + arXiv), valid 5-axis JSON, synced Markdown, valid 7 VOSviewer files | `0` | `0` | *(none — 0 defects)* | **PASS** |
| `01_fake_doi` | Fabricated DOI `10.9999/fabricated.2026` injected in report | `1` | `1` | `unverified_doi` (exact `file:line`) | **PASS** |
| `02_fake_pmid` | Fabricated `PMID:99999999` injected in report | `1` | `1` | `unverified_pmid` (exact `file:line`) | **PASS** |
| `03_fake_arxiv` | Fabricated `arXiv:2501.99999` injected in report | `1` | `1` | `unverified_arxiv_id` (exact `file:line`) | **PASS** |
| `04_bad_composite_math` | `GAP-01` (`I=5, F=4, Imp=5, C=5, S=4` → `93.0`) altered to `88.0` | `1` | `1` | `rubric_composite_mismatch` + `md_json_score_mismatch` | **PASS** |
| `05_tier_veto_violation` | `GAP-02` (`I=4, F=2, Imp=4`, `F <= 2` veto) altered from `LOW` to `HIGH` | `1` | `1` | `rubric_tier_mismatch` + `md_json_tier_mismatch` | **PASS** |
| `06_md_json_score_mismatch` | `HYP-01a` Markdown table score changed from `90.0` to `99.0` while JSON remained `90.0` | `1` | `1` | `md_json_score_mismatch` (exact `file:line`) | **PASS** |
| `07_incomplete_testability_gate` | `HYP-01a` `falsification_condition` cleared to `""` | `1` | `1` | `testability_gate_incomplete` | **PASS** |
| `08_vos_external_cdn` | External `<script src="https://cdn.example.com/d3.js">` injected into `interactive_vosviewer.html` | `1` | `1` | `vosviewer_html_external_cdn` | **PASS** |
| `09_vos_dangling_link` | Edge referencing non-existent `target_id=999` injected into `vosviewer_network.json` | `1` | `1` | `vosviewer_bad_link` | **PASS** |

Built-in self-test (`research_discovery.py verify --selftest`) also passes under both `uv run` and plain `python3` (`clean_case=0 defects`, `poisoned_case` catches all 6 core injected classes).

---

## 3. Bugs Discovered & Remediated During Validation

Live multi-discipline testing uncovered **8 concrete real-world defects**, all fixed and re-verified prior to `v1.0.0` sign-off:

1. **Balanced-parenthesis DOI truncation (`rd_common.py`):** Elsevier/Lancet DOIs containing parentheses (e.g., `10.1016/s0140-6736(22)02585-5`) were truncated at `)`. Updated `normalize_doi()` to preserve balanced parentheses while stripping outer punctuation.
2. **Cross-database journal splitting (`rd_analyze.py`):** Merging OpenAlex (Title Case) and PubMed (sentence case + NLM `(City : YYYY)` suffixes) split identical venues into separate rows. Added case-insensitive, `&`→`and`, NLM-suffix-normalized grouping with Title Case display selection (`0` duplicates verified on `microplastics-health`).
3. **Function-word bigram noise & redundant structural-hole pairs (`rd_analyze.py`):** Added English function-word filtering for auto-extracted bigrams and filtered overlapping/substring term pairs (`>= 0.5` token overlap) from structural holes.
4. **Local-source query metadata label (`rd_fetch.py`):** Replaced `queries_file:None` with `local:<filenames>` when `--source local` runs without `--query`.
5. **Windows `MPLCONFIGDIR` temp path (`render_figures.py`):** Replaced `os.environ.get("TMPDIR", "/tmp")` with cross-platform `tempfile.gettempdir()`.
6. **Windows `file:///` drive-letter resolution (`rd_verify.py`):** Updated local `file:///` link verification to preserve Windows drive prefixes (`C:/...`) instead of prepending `/`.
7. **Highly skewed Y-axis bottom clearance in Panel B (`render_figures.py`):** Added proportional negative bottom headroom (with hidden negative y-ticks) so low-impact bubbles no longer touch bottom quadrant labels when top outliers exceed `5×` normalized citations.
8. **Singular `publication_trend` / `cagr_span` lookup (`render_figures.py`):** Aligned Panel A CAGR extraction directly with `rd_analyze.py`'s `corpus_summary.json` schema.

---

## 4. Portability & Packaging Audit

- **Python 3.9+ Compatibility:** All 7 scripts under `skills/research-discovery/scripts/` (`research_discovery.py`, `rd_common.py`, `rd_fetch.py`, `rd_analyze.py`, `rd_vosviewer.py`, `rd_verify.py`, `render_figures.py`) pass `/usr/bin/python3` (Python `3.9.6`) `py_compile`, `--help`, and runtime checks with zero third-party dependencies in the core CLI.
- **Cross-Platform Safety:** `fcntl` is cleanly guarded with `msvcrt.locking` fallback for Windows; `tempfile.gettempdir()` is used everywhere for lockfiles and caches; UTF-8 encoding is explicitly declared across text I/O; zero hardcoded `/tmp` paths remain.
- **Repository Hygiene:** `0` broken relative Markdown links; `SKILL.md` frontmatter and progressive-disclosure layout comply with the open Agent Skills specification for Claude Code, Antigravity, and Codex.

---

## 5. Known Limitations & Practical Notes

1. **PubMed-Only Citation Counts:** PubMed E-utilities does not return citation counts; when merging OpenAlex + PubMed corpora, PubMed-only records carry `cited_by_count = 0`, which lowers merged median citation counts while OpenAlex FWCI and velocity metrics remain unaffected.
2. **Mixed Vocabulary Noise Across Databases:** Combining OpenAlex Topics with PubMed MeSH headings can surface broad indexing terms (e.g., `animal`, `water pollutants, chemical`). Supplying a lightweight `--thesaurus` JSON (`synonyms` + `stopwords`) cleanly sharpens VOSviewer clusters.
3. **Restricted / Offline Network Environments:** Strict egress firewalls may block secondary endpoints (such as `export.arxiv.org`). The fetcher automatically falls back to OpenAlex and logs `fallback_used: true` with exact HTTP status details in `queries_log.json`; when merging an OpenAlex corpus with an OpenAlex-fallback corpus, `verify` logs informational `corpus_duplicate_id` warnings (`0` defects) while `analyze`/`vosviewer` deduplicate cleanly.
4. **Optional 300-DPI Static PNG Dependencies:** In air-gapped environments where `matplotlib`/`numpy`/`scipy` cannot be downloaded by `uv`, `render_figures.py` exits cleanly (`exit 0`) with an advisory notice while all 7 pure-stdlib VOSviewer files and the offline `interactive_vosviewer.html` explorer remain fully functional.
