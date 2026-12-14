# Top {{N}} Ranked Research Gaps & Testable Hypotheses: {{TOPIC_TITLE}}

## 1. Executive Summary
- **Scope & Corpus:** {{TOTAL_WORKS}} deduplicated works ({{YEAR_FROM}}–{{YEAR_TO}}), {{CLUSTER_COUNT}} VOSviewer clusters.
- **Scoring Formula:** `Composite (0–100) = 20 × (0.25·I + 0.20·F + 0.25·Imp + 0.15·C + 0.15·S)`
- **Priority Tier Rule:** `LOW` if `I ≤ 2` or `F ≤ 2`; `HIGH` if `I ≥ 4`, `F ≥ 3`, `Imp ≥ 4`; else `MEDIUM`.

## 2. Master Ranking Table (Strictly Descending)

| Rank | Gap ID | Research Gap Title | Category | Severity | I / F / Imp | C / S | Composite | Priority Tier |
| :---: | :---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| #1 | `GAP-01` | ... | `methodological` | `high` | 5 / 4 / 5 | 5 / 5 | **95.0** | **HIGH** |

## 3. Multi-Paper & Scientometric Synthesis
- **Field Evolution (Saturated vs. Emerging Frontiers):** *(Exact yearly growth, CAGR, emerging keywords from `corpus_summary.json` / `cluster_analysis.json`.)*
- **Recurring Limitations & Empirical Contradictions:** *(Verified findings & conflicting results with exact DOIs/PMIDs.)*
- **Methodological & Structural-Hole Map:** *(Observed vs. expected co-occurrence gaps.)*

## 4. Detailed Top {{N}} Research Gap Blueprints

### Rank #1 — `GAP-01`: {{GAP_TITLE}}
- **Category:** `{{CATEGORY}}` | **Severity:** `{{SEVERITY}}` | **Composite:** `{{SCORE}}/100` | **Tier:** `{{TIER}}`
- **Score Breakdown:** Innovation `{{I}}/5`, Feasibility `{{F}}/5`, Impact `{{Imp}}/5`, Citation Potential `{{C}}/5`, Evidence Scarcity `{{S}}/5`
- **Quantitative Scientometric Signal:** *(Exact cluster, O/E ratio, citation velocity, or volume deficit.)*
- **Verified Literature Evidence:** *(Key papers with exact verified DOI/PMID links.)*
- **Why High-Citation Potential:** *(Specific venue, methodological, or theoretical leverage.)*
- **Testable Hypotheses:**
  - **`HYP-01a`** *(Scores: I/F/Imp/C/S → Composite → Tier)*:
    - *Statement:* ...
    - *Independent Variable / Mechanism:* ...
    - *Dependent Variable / Outcome:* ...
    - *Falsification Condition:* ...
    - *Verification Method:* ...
- **Ready-to-Write Paper Blueprint:**
  - *Candidate Titles:* (1) ... (2) ...
  - *Core Research Questions:* ...
  - *Recommended Design & Data Sources:* ...
  - *Target Venues:* ...
  - *Key Risks & Mitigations:* ...

*(Repeat for `GAP-01` through `GAP-N`.)*

## 5. Hypothesis Ranking Matrix

| Hyp ID | Linked Gap | Statement (Short) | I / F / Imp / C / S | Composite | Tier |
| :---: | :---: | :--- | :---: | :---: | :---: |
| `HYP-01a` | `GAP-01` | ... | 5 / 4 / 5 / 4 / 5 | **92.0** | **HIGH** |

## 6. Strategic Recommendations & Next Steps
- Immediate execution priorities (`HIGH` tier) vs. longer-horizon investments (`MEDIUM` / `LOW [Moonshot]`).

## 7. Saturation Warnings
- Specific over-studied or low-leverage framing patterns to avoid based on the corpus.

## 8. Analysis Quality & Provenance Notes
- Corpus coverage, metadata completeness, fallback/recalibration notes from `queries_log.json`, and confirmation of `research_discovery.py verify` pass (`0` unverified identifiers).
