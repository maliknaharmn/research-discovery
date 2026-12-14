# Execution Modes & Multi-Agent Playbook

`research-discovery` is designed to work seamlessly in **both single-agent and multi-agent** setups across **Claude Code**, **Antigravity**, and **Codex**.

---

## Choosing an Execution Mode

| Mode | Best When | Cost / Speed Profile |
| :--- | :--- | :--- |
| **Single-Agent Sequential** *(default)* | Small-to-medium corpus (`50–400` papers), 1–2 selected deliverables, tighter token/quota budget, or simple single-topic discovery. | Lowest token overhead; linear wall-clock runtime. |
| **Multi-Agent Parallel** | Large multi-database corpus (`500–2,000+` papers), full 4-deliverable package (Topic Ideas + VOSviewer + Top 10 Gaps + Methodology Brief), or strict independent QA separation. | Fastest wall-clock time; independent verification catches subtle errors. |

---

## Single-Agent Sequential Runbook

Execute inside one workspace directory (`<work_dir>/`) with clean file handoffs so large datasets never bloat the conversation context:

1. **Phase 0:** Confirm selected deliverables (skip if already specified in user prompt).
2. **Phase 1 (`data/`):** Run `fetch` (OpenAlex + optional domain DB / local file) → write `corpus_raw.json` & `queries_log.json`.
3. **Phase 2 (`data/`):** Run `analyze` → read only key fields of `corpus_summary.json`.
4. **Phase 3 (`vosviewer/`):** *(If selected)* Run `vosviewer` + optional `render_figures.py` → inspect `cluster_analysis.json` and PNGs.
5. **Phase 4 (`reports/`):** Draft only the selected Markdown reports + `research_gaps_hypotheses.json`, citing strictly from `data/` and `vosviewer/cluster_analysis.json`.
6. **Phase 5 (`qa/`):** Run `verify` (mandatory). Fix any reported citation, math, parity, or VOSviewer schema defects and re-run until exit code `0`.

---

## Multi-Agent Parallel Runbook (2-Wave Disjoint Ownership)

To prevent file collisions, enforce strict directory ownership per worker:

```text
<work_dir>/
├── data/openalex/          ← Worker 1: bibliometrics
├── data/domain_db/         ← Worker 2: domain-miner (optional: PubMed/EPMC/arXiv/local)
├── vosviewer/              ← Worker 3: vosviewer-viz
├── reports/                ← Worker 4: gap-strategist
└── qa/                     ← Worker 5: verifier (read-only on all other folders)
```

### Wave 1 (Run in Parallel)
- **`bibliometrics`**: Runs `fetch --source openalex` + `analyze` → writes `data/openalex/corpus_raw.json`, `queries_log.json`, `corpus_summary.json`.
- **`domain-miner`** *(optional when a discipline DB applies)*: Runs `fetch --source <pubmed|europepmc|arxiv|local>` (or invokes installed discipline skill) and writes `data/domain_db/evidence_corpus.json` + `domain_gaps_raw.md`.
- **`vosviewer-viz`** *(if VOSviewer selected)*: Once `corpus_raw.json` is ready, runs `vosviewer` + `render_figures.py`, visually inspects generated PNGs, and outputs `vosviewer/*`.

### Wave 2 (After Wave 1 Completes)
- **`gap-strategist`**: Reads `data/*/corpus_summary.json`, `data/domain_db/domain_gaps_raw.md` (if present), `vosviewer/cluster_analysis.json` (if selected), and `references/gap-scoring-rubric.md`. Produces selected reports in `reports/` + `research_gaps_hypotheses.json`.
- **`verifier`**: Runs `research_discovery.py verify` across `data/`, `vosviewer/`, and `reports/`, visually checks PNGs, audits rubric arithmetic & Markdown↔JSON parity, and writes `qa/verification_report.md`. Never edits another worker's files—sends precise line-level fix requests back to the owning author, then re-verifies to `0 defects`.

---

## Harness-Specific Mapping

| Agent Harness | Parallel Delegation Mechanism | Notes |
| :--- | :--- | :--- |
| **Antigravity** | `/swarm` shared message board (`swarm`, `post_message`, `swarm_wait`) or `invoke_subagent` | Keep coordinator turns short; never duplicate work across `/swarm` and `/teamwork`. |
| **Claude Code** | Native Subagents (`Agent` tool / parallel Task tool calls) | Give each subagent its exact owned directory and shared JSON schema contract. |
| **Codex** | Multi-agent task delegation or sequential CLI workflow | Always enforce `--output` file handoffs and `verify` gate before finishing. |
