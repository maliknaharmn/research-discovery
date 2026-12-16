<h1 align="center">Research Discovery</h1>

<p align="center">
  <strong>AI research discovery that cannot hallucinate a fake DOI.</strong><br/>
  Auto-VOSviewer scientometric maps, saturated vs. Blue Ocean gap detection, and verified research hypotheses for <strong>Claude Code</strong>, <strong>Antigravity</strong>, and <strong>Codex</strong> — <strong>100% free, MIT open-source, zero paid API keys</strong>.
</p>

<p align="center">
  <a href="https://maliknaharmn.github.io/research-discovery/"><img src="https://img.shields.io/badge/%E2%96%B6_Try_Live_Interactive_VOSviewer_Demo-2563EB?style=for-the-badge" alt="Try Live Interactive VOSviewer Demo" /></a>
</p>

<p align="center">
  <a href="LICENSE"><img src="https://img.shields.io/badge/License-MIT-blue.svg" alt="License: MIT" /></a>
  <img src="https://img.shields.io/badge/Works_with-Claude_Code_%7C_Antigravity_%7C_Codex-0EA5E9" alt="Works with Claude Code, Antigravity, Codex" />
  <img src="https://img.shields.io/badge/Validated-4_Disciplines_%C2%B7_0_Fake_DOIs-10B981" alt="Validated: 4 Disciplines, 0 Fake DOIs" />
  <img src="https://img.shields.io/badge/Python-3.9%2B_(Stdlib_Only)-3776AB?logo=python&logoColor=white" alt="Python 3.9+ Stdlib Only" />
  <a href="CHANGELOG.md"><img src="https://img.shields.io/badge/Version-1.0.0-6E56CF" alt="Version 1.0.0" /></a>
  <a href="CONTRIBUTING.md"><img src="https://img.shields.io/badge/PRs-welcome-brightgreen.svg" alt="PRs Welcome" /></a>
</p>

<p align="center">
  <a href="#quick-start-just-1-prompt">Quick Start (1 Prompt)</a> ·
  <a href="#why-researchers-use-this">Why Zero Fake DOIs</a> ·
  <a href="#cross-disciplinary-validation-examples">4-Discipline Validation</a> ·
  <a href="#technical-reference">CLI &amp; Architecture</a> ·
  <a href="https://maliknaharmn.github.io/research-discovery/">Live Interactive Demo ↗</a>
</p>

---

### Real Output Preview (No Setup Needed to Explore)

> Generated end-to-end from a live 180-paper corpus (`"urban heat island" AND "green infrastructure"`, 2016–2026) — **0 fabricated citations, 0 score defects**.  
> 👉 **[Open the Live Interactive VOSviewer Explorer →](https://maliknaharmn.github.io/research-discovery/)** *(zoom, hover clusters, switch Year/Citation/Density overlays, inspect Structural Holes, and click real verified DOIs directly in your browser — works on desktop & mobile)*.

<table>
  <tr>
    <td width="50%" align="center">
      <a href="docs/assets/vos_network_clusters.png">
        <img src="docs/assets/vos_network_clusters.png" alt="VOSviewer Keyword Co-Occurrence Network and Louvain Clusters" />
      </a>
      <sub><strong>Auto-VOSviewer Co-Occurrence Map</strong> — Association Strength normalization &amp; Louvain thematic clusters (also exports to VOSviewer Desktop/Online, Scopus CSV &amp; Zotero RIS).</sub>
    </td>
    <td width="50%" align="center">
      <a href="docs/assets/trend_and_gap_matrix.png">
        <img src="docs/assets/trend_and_gap_matrix.png" alt="Scientometric Growth Trajectory and Blue Ocean Strategic Opportunity Quadrant" />
      </a>
      <sub><strong>Saturated vs. Blue Ocean Detector</strong> — Separates crowded low-margin topics from high-impact, low-volume <em>Blue Ocean</em> frontiers and growth trajectories (CAGR).</sub>
    </td>
  </tr>
</table>

---

## Why Researchers Use This

Unlike generic AI chat tools that invent references or only summarize isolated papers, **`research-discovery`** turns any single-topic, cross-topic, or interdisciplinary question into an **auditable, publication-ready discovery package**:

- **Zero Fake DOIs — Enforced by Code:** Stage 5 (`verify`) parses every cited DOI, PMID, and arXiv ID across all reports and JSON files and **automatically fails (`exit 1`)** if even one identifier is missing from the raw retrieved corpus or if any score calculation diverges.
- **Auto-VOSviewer + Saturated vs. Blue Ocean Detector:** Mathematically identifies crowded subfields to avoid, emerging growth trajectories (CAGR & citation velocity), and cross-cluster **structural holes** (`observed << expected` co-occurrence).
- **Fits Your Existing Research Workflow:** Mine live from **OpenAlex**, **PubMed**, **Europe PMC**, and **arXiv** — or import `.ris` / `.bib` exports directly from **Zotero**, **Publish or Perish**, **Scopus**, **Web of Science**, or **Mendeley**. Works in **English, Bahasa Indonesia, or any language** you prompt in.
- **100% Free Forever, Zero Paywalls:** MIT open-source, no paid subscriptions, no paid API keys required, and zero third-party dependencies for the core CLI.
- **Proven Across 4 Disciplines:** End-to-end live validation across Environmental Science, AI/CS, Toxicology/Medicine, and Economics/Finance, plus **10/10** negative/positive audit controls (`0` fake DOIs passed).

### Built-In Zero-Hallucination Gate (`verify`)

Every run ends with a mandatory programmatic audit — fabricated citations are caught down to the exact `file:line` and blocked before delivery:

<p align="center">
  <img src="docs/assets/verify_gate_preview.svg" alt="Verification gate blocking an injected fake DOI with exit code 1, and passing a verified 180-work corpus with exit code 0" width="880" />
</p>

---

## Quick Start (Just 1 Prompt)

You don't need to write code or memorize CLI flags. Install the skill once, then talk to your AI agent naturally.

### Step 1 — Install the Skill

```bash
npx skills add maliknaharmn/research-discovery
```

<details>
<summary><strong>Manual Install by Agent Harness (Claude Code · Antigravity · Codex) &amp; Requirements</strong></summary>

First clone the repository:

```bash
git clone https://github.com/maliknaharmn/research-discovery.git
```

Then copy (or symlink) `research-discovery/skills/research-discovery` into your agent's skill directory:

| Agent Harness | Project / Workspace Install | Global User Install |
| :--- | :--- | :--- |
| **Claude Code** | `mkdir -p .claude/skills && cp -r research-discovery/skills/research-discovery .claude/skills/` | `mkdir -p ~/.claude/skills && cp -r research-discovery/skills/research-discovery ~/.claude/skills/` |
| **Antigravity** | `mkdir -p .agents/skills && cp -r research-discovery/skills/research-discovery .agents/skills/` | `mkdir -p ~/.gemini/config/skills && cp -r research-discovery/skills/research-discovery ~/.gemini/config/skills/` |
| **Codex** | `mkdir -p .agents/skills && cp -r research-discovery/skills/research-discovery .agents/skills/` | `mkdir -p ~/.agents/skills && cp -r research-discovery/skills/research-discovery ~/.agents/skills/` |

**Runtime Requirements:**
- **Required:** Python **3.9+** (`python3` standard library only for the entire `research_discovery.py` CLI).
- **Recommended:** [`uv`](https://docs.astral.sh/uv/) for deterministic execution (`uv run ...`) and zero-setup isolated dependencies when rendering optional 300-DPI PNG figures (`render_figures.py`).
- **Optional free environment variables:**
  - `OPENALEX_MAILTO="you@institution.edu"` — enters OpenAlex's faster polite pool.
  - `NCBI_API_KEY="..."` — raises PubMed E-utilities throughput from `2.5 req/s` to `8.0 req/s`.

</details>

### Step 2 — Prompt Your Agent (No Coding Required)

Paste a single prompt into **Claude Code**, **Antigravity**, or **Codex** (in English, Bahasa Indonesia, or any language):

```text
Use the research-discovery skill to map the literature and find the Top 5 ranked
research gaps for "urban heat island" AND "green infrastructure" (2018-2026).
Produce VOSviewer exports, an interactive map, and verified testable hypotheses.
```

**Analyzing your own Zotero / Scopus / Publish or Perish export?** Just point to the file:

```text
Use the research-discovery skill on my local Zotero/Scopus export (refs.ris) to
generate VOSviewer clusters, spot under-researched Blue Ocean topics, and write
the report in Bahasa Indonesia with 100% verified DOIs.
```

> **Tip (Phase 0 Opt-In Menu):** If you don't specify deliverables, the skill opens with a short menu so you only generate what you actually need (Topic Ideas, VOSviewer Maps, Ranked Research Gaps + JSON, or Methodology Brief).

---

## Cross-Disciplinary Validation Examples

Every claim above is backed by live end-to-end runs across **4 distinct disciplines** and **10 strict audit controls** (fabricated DOI, fake PMID, fake arXiv ID, altered score arithmetic, feasibility-veto violation, Markdown↔JSON mismatch, incomplete testability gate, external CDN injection, and dangling network links). See full reproducible logs in [`examples/validation_results.md`](examples/validation_results.md), [`examples/validation_topics.md`](examples/validation_topics.md), and [`examples/sample_workflow_walkthrough.md`](examples/sample_workflow_walkthrough.md):

| # | Discipline | Benchmark Query | Database Sources | Audit Result |
| :-: | :--- | :--- | :--- | :---: |
| **1** | Environmental Science & Urban Planning | `"urban heat island" AND "green infrastructure"` | `openalex` *(180 works)* | **PASS · 0 defects** |
| **2** | Computer Science & AI | `"large language model" AND ("scientific discovery" OR "hallucination mitigation")` | `openalex` + `arxiv` *(149 works)* | **PASS · 0 defects** |
| **3** | Toxicology & Medicine | `"microplastics" AND "human health"` | `openalex` + `pubmed` + `europepmc` *(278 works)* | **PASS · 0 defects** |
| **4** | Economics & Finance | `"central bank digital currency" AND "financial inclusion"` | `openalex` + local `.ris`/`.bib` *(157 works)* | **PASS · 0 defects** |

---

## Technical Reference

Expand any section below for the full pipeline diagram, standalone CLI commands, output schemas, multi-agent playbooks, and API rate-limiting specs.

<details>
<summary><strong>1. Pipeline Architecture &amp; Generated Outputs Table</strong></summary>

```mermaid
flowchart LR
    P0["Phase 0: Scope &<br/>Deliverable Selection"] --> S1["Stage 1: fetch<br/>OpenAlex / PubMed /<br/>Europe PMC / arXiv / Local"]
    S1 --> S2["Stage 2: analyze<br/>CAGR, Velocity, Venues,<br/>Methods, Structural Holes"]
    S1 --> S3["Stage 3: vosviewer<br/>Association Strength, Louvain,<br/>JSON / TXT / CSV / RIS / HTML"]
    S3 --> F4["Optional: render_figures.py<br/>4x 300-DPI PNG Maps"]
    S2 --> S4["Stage 4: Synthesis<br/>Topic Ideas + Top-N Gaps +<br/>Testable Hypotheses + JSON"]
    S3 --> S4
    S4 --> S5["Stage 5: verify (Mandatory)<br/>100% DOI/PMID/arXiv Provenance,<br/>Rubric Math & Schema Audit"]
    S5 -->|0 defects| OUT["Certified Discovery Package"]
    S5 -->|Defects found| S4
```

Depending on your Phase 0 selection, the workflow writes a clean, self-contained directory tree:

| Path | Format | Description & Downstream Tool Compatibility |
| :--- | :--- | :--- |
| `data/corpus_raw.json` | JSON | Normalized, deduplicated bibliographic corpus (`id`, `doi`, `pmid`, `pmcid`, `arxiv_id`, `title`, `publication_year`, `cited_by_count`, `fwci`, `journal`, `authors`, `countries`, `keywords`, `topics`, `abstract`, `source_db`). |
| `data/queries_log.json` | JSON | Reproducible PRISMA-ScR audit trail: exact queries, hit counts, deduplication counts, recalibration passes, and any fallback notes. |
| `data/corpus_summary.json` | JSON | Scientometric analytics: yearly trend/CAGR, top cited & citation-velocity papers, venue distribution, geographic spread, methodology profile, and 4-category structural-hole matrix. |
| `vosviewer/vosviewer_network.json` | JSON | Official VOSviewer network schema — open directly in **VOSviewer Online** (`app.vosviewer.com`) or **VOSviewer Desktop**. |
| `vosviewer/vosviewer_map.txt` + `vosviewer_network.txt` | TSV | Paired map and edge-list files for VOSviewer Desktop (*Create a map based on network data*). |
| `vosviewer/bibliographic_export.csv` | CSV | Scopus-compatible bibliographic export for VOSviewer Desktop, Excel, or Bibliometrix (R). |
| `vosviewer/bibliographic_export.ris` | RIS | Standard reference export for **Zotero**, **Mendeley**, **EndNote**, Rayyan, and VOSviewer. |
| `vosviewer/interactive_vosviewer.html` | HTML | Standalone **100% offline** browser explorer (Network, Year Overlay, Citation Overlay, Density Heatmap, Structural Holes, search, clickable verified DOIs; zero external CDNs). |
| `vosviewer/cluster_analysis.json` | JSON | Louvain cluster themes, emerging temporal frontiers, Blue Ocean quadrant terms, and ranked cross-cluster structural holes. |
| `vosviewer/figures/*.png` | PNG (300 DPI) | Optional publication-ready static maps: `vos_network_clusters.png`, `vos_overlay_year.png`, `vos_density_map.png`, `trend_and_gap_matrix.png`. |
| `reports/01_topic_ideas_portfolio.md` | Markdown | Non-overlapping high-novelty topic portfolio organized by cluster with saturation warnings and sequencing roadmap. |
| `reports/02_topN_research_gaps.md` | Markdown | Ranked research gaps (`#1..#N`) using the 5-axis scientific formula (`20 × (0.25·I + 0.20·F + 0.25·Imp + 0.15·C + 0.15·S)`), 4-part Testability Gate, and paper blueprints. |
| `reports/research_gaps_hypotheses.json` | JSON | Machine-readable dual output synchronized 1:1 with `02_topN_research_gaps.md`. |
| `reports/03_methodology_brief.md` | Markdown | Reproducible PRISMA-ScR/bibliometric protocol, exact CLI commands, VOSviewer usage guide, and audit summary. |
| `qa/verification_audit.json` | JSON | Machine-readable provenance, arithmetic, parity, and VOSviewer schema audit log (`0` defects required to pass). |

</details>

<details>
<summary><strong>2. Direct CLI Walkthrough &amp; Full CLI Reference (Standalone Python 3.9+ / uv)</strong></summary>

Every stage can also be run directly from the terminal without an AI agent (uses Python 3.9+ standard library only; works with `uv run` or plain `python3`):

```bash
# Stage 1: Fetch a deduplicated OpenAlex corpus (explicit --limit required)
uv run skills/research-discovery/scripts/research_discovery.py fetch \
  --source openalex \
  --query '"urban heat island" AND "green infrastructure"' \
  --year-from 2018 --year-to 2026 --limit 200 \
  --output out/data/corpus_raw.json \
  --log-output out/data/queries_log.json

# Stage 2: Compute scientometric trends, citation velocity, silos & structural holes
uv run skills/research-discovery/scripts/research_discovery.py analyze \
  --input out/data/corpus_raw.json \
  --top-n 25 \
  --output out/data/corpus_summary.json

# Stage 3: Build VOSviewer exports + offline interactive HTML explorer
uv run skills/research-discovery/scripts/research_discovery.py vosviewer \
  --input out/data/corpus_raw.json \
  --min-occurrences 4 --max-terms 70 --resolution 1.0 \
  --output-dir out/vosviewer

# Stage 3b (Optional): Render 4 publication-grade 300-DPI PNG figures
uv run skills/research-discovery/scripts/render_figures.py \
  --vosviewer-json out/vosviewer/vosviewer_network.json \
  --cluster-analysis out/vosviewer/cluster_analysis.json \
  --corpus-summary out/data/corpus_summary.json \
  --output-dir out/vosviewer/figures

# Stage 5: Enforce strict zero-hallucination provenance, rubric & schema verification
uv run skills/research-discovery/scripts/research_discovery.py verify \
  --corpus out/data/corpus_raw.json \
  --reports-dir out/reports \
  --gaps-json out/reports/research_gaps_hypotheses.json \
  --vosviewer-dir out/vosviewer \
  --output out/qa/verification_audit.json
```

#### CLI Reference

All commands write structured artifacts to disk (`--output` / `--output-dir`), print concise status summaries to stdout, and exit with status `1` on fatal errors.

| Command | Required Arguments | Optional Arguments | Purpose |
| :--- | :--- | :--- | :--- |
| `research_discovery.py fetch` | `--source <openalex\|pubmed\|europepmc\|arxiv\|local>`, `--query <STR>` *(or `--queries-file` / `--local-file`)*, `--limit <INT>`, `--output <JSON>` | `--year-from <INT>`, `--year-to <INT>`, `--mailto <EMAIL>`, `--local-file <PATH>`, `--queries-file <JSON>`, `--log-output <JSON>` | Fetches, deduplicates, and normalizes bibliographic records into the shared corpus schema; logs recalibrations and fallbacks. |
| `research_discovery.py analyze` | `--input <JSON...>` *(accepts 1+ corpus files)*, `--top-n <INT>`, `--output <JSON>` | `--facets-file <JSON>`, `--recent-from <INT>` | Merges corpora and computes yearly growth/CAGR, citation velocity, journal/venue profiles, geographic coverage, methodology mix, and structural holes. |
| `research_discovery.py vosviewer` | `--input <JSON...>`, `--min-occurrences <INT>`, `--output-dir <DIR>` | `--max-terms <INT>` *(default 75)*, `--resolution <FLOAT>` *(default 1.0)*, `--thesaurus <JSON>` | Builds Association Strength co-occurrence network, Louvain clusters, VOSviewer JSON/TXT/CSV/RIS exports, offline HTML explorer, and `cluster_analysis.json`. |
| `research_discovery.py verify` | `--corpus <JSON...>`, `--output <JSON>` | `--reports-dir <DIR>`, `--report-file <FILE...>`, `--gaps-json <JSON>`, `--vosviewer-dir <DIR>`, `--selftest` | Strict audit verifying 100% DOI/PMID/arXiv ID provenance, 5-axis composite/tier arithmetic, Markdown↔JSON parity, and VOSviewer schemas. Exits `1` on any defect. |
| `render_figures.py` *(optional)* | `--vosviewer-json <JSON>`, `--cluster-analysis <JSON>`, `--corpus-summary <JSON>`, `--output-dir <DIR>` | `--dpi <INT>` *(default 300)* | PEP 723 (`uv run`) script generating 4 collision-free 300-DPI PNG figures; exits gracefully with advisory message if offline without `matplotlib`/`scipy`. |

</details>

<details>
<summary><strong>3. Single-Agent vs. Multi-Agent Parallel Execution</strong></summary>

See [`skills/research-discovery/references/multi-agent-playbook.md`](skills/research-discovery/references/multi-agent-playbook.md) for detailed runbooks.

| Dimension | Single-Agent Sequential *(Default)* | Multi-Agent Parallel |
| :--- | :--- | :--- |
| **Best Fit** | `50–400` papers, 1–2 deliverables, lower token budget, single-topic exploration | `500–2,000+` papers, multi-database merges, full 4-deliverable package, independent QA separation |
| **How It Runs** | Executes Stages 1 → 5 sequentially inside one workspace directory using file-based handoffs | Fans out across **Wave 1** (`bibliometrics`, optional `domain-miner`, `vosviewer-viz`) and **Wave 2** (`gap-strategist`, read-only `verifier`) |
| **Harness Support** | Claude Code, Antigravity, Codex, or standalone CLI | **Claude Code** (native Subagents / `Agent` tool), **Antigravity** (`/swarm` shared board or `invoke_subagent`), **Codex** (multi-agent delegation) |

Disjoint directory ownership in multi-agent mode prevents edit conflicts:

```text
<work_dir>/
├── data/openalex/      ← bibliometrics (Wave 1)
├── data/domain_db/     ← domain-miner  (Wave 1, optional: PubMed/EPMC/arXiv/local)
├── vosviewer/          ← vosviewer-viz (Wave 1)
├── reports/            ← gap-strategist (Wave 2)
└── qa/                 ← verifier       (Wave 2, read-only on all other folders)
```

</details>

<details>
<summary><strong>4. Rate Limiting, API Etiquette &amp; Scoring Methodology</strong></summary>

`research_discovery.py` coordinates machine-wide API pacing via a **cross-process file lock** (`fcntl.flock` on macOS/Linux, `msvcrt.locking` on Windows) with `time.monotonic()` timestamps stored in `tempfile.gettempdir()`. Parallel workers automatically share the same per-source budget without collisions:

| Source | Official Documented Limit | CLI Default Spacing | Effective Safe Rate | Optional Env Var |
| :--- | :--- | :---: | :---: | :--- |
| **OpenAlex** | 10 req/s (polite pool with `mailto`) | `0.20s` | `5.0 req/s` | `OPENALEX_MAILTO` (or `--mailto`) |
| **NCBI PubMed E-utilities** | 3 req/s (no key) / 10 req/s (with key) | `0.40s` / `0.125s` | `2.5 req/s` / `8.0 req/s` | `NCBI_API_KEY` |
| **Europe PMC REST API** | Fair-use (~5–10 req/s) | `0.25s` | `4.0 req/s` | — |
| **arXiv API** | 1 req / 3 seconds (strict ToU) | `3.10s` | `0.32 req/s` | — |
| **Other / Undocumented** | Conservative default | `1.00s` | `1.0 req/s` | — |

- HTTP `429` and `5xx` responses trigger exponential backoff; exhausted retries raise an explicit `RateLimitError` containing the URL and active rate limit.
- HTTP `4xx` client errors surface the upstream response body immediately so queries can be corrected rather than failing silently.
- **5-Axis Purely Scientific Rubric:** Combines canonical 4-category gap taxonomy (`methodological`, `theoretical`, `application`, `interdisciplinary`), mandatory 4-part Testability Gate, anchored 1–5 scores (`Innovation`, `Feasibility`, `Scientific Impact`, `Citation Potential`, `Evidence Scarcity`), and disambiguated `HIGH` / `MEDIUM` / `LOW` priority tier precedence (see [`skills/research-discovery/references/gap-scoring-rubric.md`](skills/research-discovery/references/gap-scoring-rubric.md)).

</details>

---

## FAQ

**Do I need paid API keys or a subscription to use `research-discovery`?**  
No. OpenAlex, PubMed, Europe PMC, and arXiv all work completely free with zero subscriptions. Setting a free `OPENALEX_MAILTO` email or free `NCBI_API_KEY` simply increases polite-pool throughput.

**Can I analyze my own Zotero, Publish or Perish, Scopus, or Web of Science export offline?**  
Yes. Export your references as `.ris` or `.bib`, then prompt your agent (or run `fetch --source local --local-file export.ris`) to run `analyze`, `vosviewer`, and `verify` completely offline.

**Can it write reports in Bahasa Indonesia or other languages?**  
Yes. All bibliometric analytics and verified identifiers come straight from raw metadata, and your AI agent can synthesize the Topic Ideas, Research Gaps, Hypotheses, and Methodology Brief in English, Bahasa Indonesia, or any language you request while keeping 100% verified DOIs/PMIDs intact.

**Can I ask for only VOSviewer maps or only Top 5 research gaps?**  
Yes. Phase 0 is explicitly opt-in. Specify your desired outputs in the prompt (e.g., *"VOSviewer exports and Top 5 gaps only"*) to skip unneeded deliverables and save time/tokens.

**How does `research-discovery` prevent hallucinated references?**  
Stage 5 (`verify`) parses every DOI, PMID, and arXiv ID in all Markdown reports and `research_gaps_hypotheses.json`, cross-checking 100% of them against the raw `corpus_raw.json` files. It also recomputes every 5-axis composite score and priority tier from raw integers and checks Markdown↔JSON parity. Any mismatch exits with code `1` and pinpoints the exact file and line number.

**What happens if `matplotlib` or `scipy` is unavailable offline?**  
The core CLI (`fetch`, `analyze`, `vosviewer`, `verify`) has **zero third-party dependencies** and still produces all VOSviewer Desktop/Online files, `.csv`, `.ris`, `cluster_analysis.json`, and the offline `interactive_vosviewer.html` explorer. Only optional `render_figures.py` uses `matplotlib`/`numpy`/`scipy` (auto-managed by `uv run`) and exits gracefully if unavailable.

**How does this relate to `LengFeng00/research-gap-finder`?**  
`research-discovery` directly credits and builds upon `research-gap-finder`'s canonical 4-category gap taxonomy, 4-part Testability Gate, anchored 1–5 scoring rubric, and dual Markdown + JSON contract—extending it with automated multi-database bibliographic mining, VOSviewer scientometrics, structural-hole detection, multi-agent playbooks, and programmatic zero-hallucination verification.

---

## Author

Created and maintained by **Muhammad Malik Nahar** ([@maliknaharmn](https://github.com/maliknaharmn)).

---

## Citation & Acknowledgements

If you use `research-discovery` in scholarly work, software, or teaching, please cite it as:

```bibtex
@software{nahar_2026_research_discovery,
  title   = {research-discovery: Domain-Agnostic Scientific Literature Mining, VOSviewer Mapping, and Verified Research-Gap Discovery Skill},
  author  = {Nahar, Muhammad Malik},
  year    = {2026},
  version = {1.0.0},
  license = {MIT},
  url     = {https://github.com/maliknaharmn/research-discovery}
}
```

### Upstream Acknowledgements
- **[`LengFeng00/research-gap-finder`](https://github.com/LengFeng00/research-gap-finder)** (MIT License) — Inspiration for the canonical 4-category research-gap taxonomy (`methodological`, `theoretical`, `application`, `interdisciplinary`), 4-part hypothesis testability gate, anchored 1–5 scoring rubric, and dual Markdown + JSON deliverable contract.
- **VOSviewer** (Nees Jan van Eck & Ludo Waltman, Centre for Science and Technology Studies [CWTS], Leiden University) — Association Strength normalization (`s_ij = c_ij / (w_i * w_j)`), modularity clustering paradigm, and official JSON/map/network file format specifications.
- **Open Bibliographic Infrastructures** — [OpenAlex](https://openalex.org/) (CC0 metadata), [NCBI PubMed E-utilities](https://www.ncbi.nlm.nih.gov/home/about/policies/), [Europe PMC](https://europepmc.org/), and [arXiv](https://info.arxiv.org/help/api/tou.html). Please review individual article licenses before full-text reuse.

---

## Roadmap

- **`v1.1`**: Standalone manuscript citation auditor (`check-citations --file draft.md/.docx`) verifying existing drafts live against CrossRef/OpenAlex/PubMed; native CrossRef, Semantic Scholar, and bioRxiv/medRxiv fetch connectors; Zotero CSL-JSON and Web of Science/Scopus CSV local importers.
- **`v1.2`**: Co-authorship and bibliographic-coupling VOSviewer network modes; Kleinberg burst detection for emerging keywords; customizable rubric weight profiles.
- **`v2.0`**: Automated PRISMA-ScR SVG/PNG flow-diagram generator; multi-corpus longitudinal drift tracking; interactive citation-provenance viewer embedded in HTML reports.

---

## License

Released under the [MIT License](LICENSE) (`Copyright (c) 2026 Muhammad Malik Nahar`).
