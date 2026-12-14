# End-to-End Workflow Walkthrough

This walkthrough illustrates a complete, domain-agnostic `research-discovery` session on **Environmental Science & Urban Planning**: `"urban heat island" AND "green infrastructure"`. It demonstrates Phase 0 deliverable selection, both **Single-Agent Sequential** and **Multi-Agent Parallel** execution, scientometric and VOSviewer outputs, 5-axis gap scoring, and the mandatory Stage 5 zero-hallucination audit.

---

## Phase 0 — Upfront Deliverable Selection

A researcher prompts their agent (in **Claude Code**, **Antigravity**, or **Codex**):

> **User:** *"Help me discover high-novelty research gaps and map the literature on urban heat islands and green infrastructure."*

Because the user did not specify every artifact, the agent presents the concise **Phase 0 Deliverable Menu** before running heavy queries:

> **Agent:** Before mining the literature, please confirm which deliverables you want (defaults shown in parentheses):
> 1. **Topic Ideas Portfolio** (`01_topic_ideas_portfolio.md`)
> 2. **VOSviewer Network, Exports & Visualizations** (`vosviewer/` — official JSON, `map.txt`/`network.txt`, `.csv`, `.ris`, offline HTML explorer, optional 300-DPI PNGs)
> 3. **Top-N Ranked Research Gaps & Testable Hypotheses** (`02_topN_research_gaps.md` + `research_gaps_hypotheses.json`, default Top 10)
> 4. **Executive Methodology & Reproducibility Brief** (`03_methodology_brief.md`)
>
> Optional: preferred time window (`2018–2026`), execution mode (**single-agent** vs. **multi-agent**), or any local `.ris`/`.bib` files to merge?

> **User:** *"Generate all 4 deliverables, 2018–2026, Top 10 gaps."*

*(If the user's initial prompt had already named specific outputs—for example, "Give me VOSviewer maps and Top 5 research gaps for 2020–2026"—the agent skips the menu and starts Stage 1 immediately.)*

---

## Mode A — Single-Agent Sequential Execution

Ideal for small-to-medium corpora (`50–400` works) or tighter token budgets. All artifacts flow cleanly through files inside `out/uhi_green/` without dumping raw JSON into the conversation context.

### Stage 1: Fetch & Normalize Corpus

```bash
uv run skills/research-discovery/scripts/research_discovery.py fetch \
  --source openalex \
  --query '"urban heat island" AND "green infrastructure"' \
  --year-from 2018 --year-to 2026 --limit 200 \
  --output out/uhi_green/data/corpus_raw.json \
  --log-output out/uhi_green/data/queries_log.json
```

**Expected concise stdout:**
```text
[fetch] source=openalex kept=188 raw=200 duplicates=12 recalibrated=false -> out/uhi_green/data/corpus_raw.json
```

If raw hits were `< 50` (too narrow) or `> 5,000` (too noisy), the CLI runs one transparent recalibration pass and records exact before/after counts in `out/uhi_green/data/queries_log.json`.

### Stage 2: Scientometric & Structural-Hole Analysis

```bash
uv run skills/research-discovery/scripts/research_discovery.py analyze \
  --input out/uhi_green/data/corpus_raw.json \
  --top-n 25 \
  --output out/uhi_green/data/corpus_summary.json
```

The agent inspects targeted sections of `out/uhi_green/data/corpus_summary.json`:
- Annual growth trajectory, CAGR, and recent emergence share.
- Top-cited anchor papers and highest **citation-velocity** (`citations / age_years`) works with verified DOIs.
- Venue citation asymmetries, geographic distribution, and methodological breakdown (e.g., satellite observational vs. causal quasi-experimental vs. controlled field studies).
- Cross-term **structural holes** (`observed << expected` co-occurrence) tagged with canonical categories (`methodological`, `theoretical`, `application`, `interdisciplinary`).

### Stage 3: VOSviewer Mapping & Optional 300-DPI Figures

```bash
uv run skills/research-discovery/scripts/research_discovery.py vosviewer \
  --input out/uhi_green/data/corpus_raw.json \
  --min-occurrences 4 --max-terms 70 --resolution 1.0 \
  --output-dir out/uhi_green/vosviewer

# Optional: render 4 static 300-DPI PNG figures via PEP 723 uv script
uv run skills/research-discovery/scripts/render_figures.py \
  --vosviewer-json out/uhi_green/vosviewer/vosviewer_network.json \
  --cluster-analysis out/uhi_green/vosviewer/cluster_analysis.json \
  --corpus-summary out/uhi_green/data/corpus_summary.json \
  --output-dir out/uhi_green/vosviewer/figures
```

Outputs created in `out/uhi_green/vosviewer/`:
- `vosviewer_network.json` — Drag-and-drop into **VOSviewer Online** (`https://app.vosviewer.com`) or open in VOSviewer Desktop.
- `vosviewer_map.txt` + `vosviewer_network.txt` — Classic VOSviewer Desktop network import pair.
- `bibliographic_export.csv` + `bibliographic_export.ris` — Scopus-format CSV and Zotero/Mendeley/VOSviewer RIS export.
- `interactive_vosviewer.html` — Zero-CDN standalone offline HTML explorer (double-click in any browser).
- `cluster_analysis.json` — Cluster summaries, emerging temporal fronts, Blue Ocean quadrant terms, and ranked cross-cluster structural holes.
- `figures/` *(when `render_figures.py` runs)* — `vos_network_clusters.png`, `vos_overlay_year.png`, `vos_density_map.png`, `trend_and_gap_matrix.png`.

### Stage 4: Evidence-Backed Synthesis & 5-Axis Scoring

Following `skills/research-discovery/references/gap-scoring-rubric.md` and `skills/research-discovery/templates/*.md`, the agent synthesizes:
- `out/uhi_green/reports/01_topic_ideas_portfolio.md`
- `out/uhi_green/reports/02_top10_research_gaps.md`
- `out/uhi_green/reports/03_methodology_brief.md`
- `out/uhi_green/reports/research_gaps_hypotheses.json`

Every gap and hypothesis is scored strictly on integers `1–5` across the **5 scientific axes**:

```text
weighted_mean   = 0.25 * I + 0.20 * F + 0.25 * Imp + 0.15 * C + 0.15 * S
composite_score = round(20.0 * weighted_mean, 1)
```

Illustrative JSON schema excerpt (real runs populate `evidence_ids` strictly with DOIs/PMIDs/arXiv IDs present verbatim in `corpus_raw.json`):

```json
{
  "rank": 1,
  "id": "GAP-01",
  "title": "Quasi-Experimental Causal Attribution of Street-Scale Green Infrastructure Cooling vs. Land-Surface Temperature Confounding",
  "category": "methodological",
  "severity": "high",
  "scores": {
    "innovation": 5,
    "feasibility": 4,
    "impact": 5,
    "citation_potential": 5,
    "evidence_scarcity": 4
  },
  "composite_score": 93.0,
  "priority_tier": "HIGH",
  "evidence_ids": ["<verified-doi-1-from-corpus_raw.json>", "<verified-doi-2-from-corpus_raw.json>"],
  "hypothesis_ids": ["HYP-01a"]
}
```

Check the arithmetic and tier precedence:
- `weighted_mean = 0.25(5) + 0.20(4) + 0.25(5) + 0.15(5) + 0.15(4) = 1.25 + 0.80 + 1.25 + 0.75 + 0.60 = 4.65`
- `composite_score = 20.0 × 4.65 = 93.0`
- `priority_tier`: Not `LOW` (`I=5 > 2`, `F=4 > 2`), meets `HIGH` (`I >= 4`, `F >= 3`, `Imp >= 4`) → **`HIGH`**.

Each linked hypothesis passes the **Mandatory 4-Part Testability Gate**:
1. **Independent Variable / Mechanism:** Staggered neighborhood-level installation of tree canopy / permeable green corridors (paired with before–after municipal planting records).
2. **Dependent Variable / Outcome:** Continuous pedestrian-level air temperature (`T_air`) and Wet-Bulb Globe Temperature (`WBGT`) measured by calibrated mobile/fixed sensor arrays (contrasted with satellite LST).
3. **Explicit Falsification Condition:** Falsified if staggered difference-in-differences estimates show `|ATT| < 0.5 °C` on daytime pedestrian `WBGT` (or 95% CI spans zero) over 24 post-installation months relative to propensity-matched untreated blocks.
4. **Practical Verification Method:** Staggered Callaway–Sant'Anna difference-in-differences combining municipal green-infrastructure deployment registries with dense ground sensor transects and pre-trend placebo tests.

### Stage 5: Mandatory Zero-Hallucination Audit

```bash
uv run skills/research-discovery/scripts/research_discovery.py verify \
  --corpus out/uhi_green/data/corpus_raw.json \
  --reports-dir out/uhi_green/reports \
  --gaps-json out/uhi_green/reports/research_gaps_hypotheses.json \
  --vosviewer-dir out/uhi_green/vosviewer \
  --output out/uhi_green/qa/verification_audit.json
```

**How `verify` catches errors before delivery:**
- If a draft report accidentally cites a DOI from memory (e.g., `10.9999/hallucinated-2025`), `verify` **exits with code `1`** and reports the exact file, line number, and offending identifier:
  ```text
  [verify] FAIL defects=1 -> out/uhi_green/qa/verification_audit.json
    - reports/02_top10_research_gaps.md:84 unverified DOI: 10.9999/hallucinated-2025
  ```
- Similarly, if a Markdown table displays `92.0` while the sub-scores compute to `93.0`, or if a `F=2` gap is mislabeled `HIGH` instead of `LOW`, `verify` exits `1` with line-level diagnostics.
- The agent repairs every flagged defect and re-runs `verify` until:
  ```text
  [verify] PASS defects=0 verified_ids=42 -> out/uhi_green/qa/verification_audit.json
  ```

---

## Mode B — Multi-Agent Parallel Execution

For large multi-database corpora (`500–2,000+` works) or full 4-deliverable packages with independent QA separation, delegate across **2 waves with strict disjoint directory ownership** (see `skills/research-discovery/references/multi-agent-playbook.md`):

```text
out/uhi_green/
├── data/openalex/      ← Wave 1: bibliometrics (fetch OpenAlex + analyze)
├── data/domain_db/     ← Wave 1: domain-miner  (optional PubMed/EPMC/arXiv/local)
├── vosviewer/          ← Wave 1: vosviewer-viz (vosviewer + render_figures.py + visual QA)
├── reports/            ← Wave 2: gap-strategist (Markdown reports + JSON)
└── qa/                 ← Wave 2: verifier      (read-only verify gate + verification_report.md)
```

- **Claude Code:** Spawn parallel subagents via the `Agent` tool, giving each worker its owned folder and expected file contract.
- **Antigravity:** Run `/swarm` with a shared message board (`swarm`, `post_message`, `swarm_wait`) so `vosviewer-viz` triggers immediately when `bibliometrics` finishes `corpus_raw.json`, and `verifier` sends line-level fix requests back to owners without editing their files.
- **Codex:** Dispatch parallel workers (or execute sequentially when running in single-agent mode), always passing `--output` file paths between stages and running `verify` as the final mandatory gate.
