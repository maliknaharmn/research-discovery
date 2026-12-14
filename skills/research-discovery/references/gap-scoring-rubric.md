# Gap Taxonomy, Testability Gate & Scoring Rubric

Use this rubric whenever producing **Ranked Research Gaps** and **Testable Hypotheses** (`02_topN_research_gaps.md` and `research_gaps_hypotheses.json`). It adapts the core taxonomy and quality gates of `research-gap-finder` into a purely scientific, domain-agnostic 5-axis ranking system.

---

## 1. Canonical 4-Category Gap Taxonomy

Every identified research gap **must** carry exactly one primary category from this enum:

| Category | Definition | Typical Signals in Scientometrics & Literature |
| :--- | :--- | :--- |
| `methodological` | Limitations in study design, causal identification, measurement instruments, datasets, or analytic algorithms. | High descriptive/qualitative share with <5% causal/experimental designs; high risk-of-bias reviews; measurement paradoxes. |
| `theoretical` | Unexplained mechanisms, conceptual blind spots, competing/contradictory findings, or frameworks that fail across contexts. | Contradictory meta-analytic results; dominant model ignores key moderating context or scale. |
| `application` | Unvalidated translation of evidence into real-world systems, populations, settings, or operational workflows. | Strong lab/efficacy signal with near-zero implementation, field evaluation, or underrepresented regional/population data. |
| `interdisciplinary` | Structural disconnect between two active research fronts or topic clusters that rarely cite or bridge one another. | VOSviewer structural holes (`observed << expected` co-occurrence between prominent clusters); severe venue citation silos. |

Each gap also receives a `severity` tag: `high`, `medium`, or `low`.

---

## 2. Mandatory 4-Part Testability Gate (Hypotheses)

Every hypothesis linked to a research gap **must** explicitly document all 4 elements before it can be scored:

1. **Clear Independent Variable / Mechanism (`independent_variable`):** What specific intervention, exposure, parameter, mechanism, or structural factor varies?
2. **Measurable Dependent Variable / Outcome (`dependent_variable`):** What quantitative or rigorously operationalized outcome changes?
3. **Explicit Falsification Condition (`falsification_condition`):** What concrete empirical observation would prove the hypothesis **false**?
4. **Practical Verification Method (`verification_method`):** What specific study design, dataset, experiment, benchmark, or causal identification strategy tests it?

---

## 3. Anchored 5-Axis Scientific Scoring Rubric (1–5 Scale)

Score every gap and hypothesis strictly on integers `1` to `5` using these anchors:

### Core Axes (Adapted from `research-gap-finder`)
- **Innovation (`I`, weight `0.25`):**
  - `5` = Paradigm-challenging synthesis, novel mechanism/method, or first-of-kind bridge across disconnected fronts.
  - `4` = Clear conceptual, methodological, or cross-topic leap beyond incremental extensions.
  - `3` = Meaningful adaptation to an under-studied context or improved design.
  - `2` = Incremental variation on well-established approaches.
  - `1` = Replicates existing descriptive or saturated findings.
- **Feasibility (`F`, weight `0.20`):**
  - `5` = Executable immediately using open/existing data, established methods, and modest resources.
  - `4` = Realistic within a standard research cycle using accessible data or straightforward collection.
  - `3` = Challenging but achievable with structured multi-step design or moderate resource coordination.
  - `2` = High operational, technical, ethical, or data-access barriers ("Moonshot").
  - `1` = Currently impractical without major unavailable infrastructure.
- **Scientific Impact (`Imp`, weight `0.25`):**
  - `5` = Resolves a major field bottleneck, contradicts a widely held assumption, or unlocks a broad new line of inquiry.
  - `4` = High significance to core theory, methodology, or real-world scientific practice.
  - `3` = Solid contribution within a defined subfield.
  - `2` = Narrow or localized contribution.
  - `1` = Marginal scientific contribution.

### Scientometric Extensions
- **Citation Potential (`C`, weight `0.15`):**
  - `5` = Sits in a rapidly accelerating frontier (high recent CAGR / citation velocity), bridges high-impact venues, and introduces reusable data/methods/frameworks.
  - `4` = Strong multi-community citation appeal across rising clusters or Q1 journals.
  - `3` = Moderate citation trajectory aligned with standard subfield baselines.
  - `2` = Niche readership or declining citation velocity.
  - `1` = Saturated low-citation venue/design trap.
- **Evidence Scarcity / Structural-Hole Strength (`S`, weight `0.15`):**
  - `5` = Verified near-zero empirical bridge (`O/E < 0.2` or 0–2 causal studies globally) despite high prominence of constituent topics.
  - `4` = Pronounced evidence deficit or strong regional/methodological asymmetry documented in `corpus_summary.json` / `cluster_analysis.json`.
  - `3` = Partial literature coverage with clear unresolved sub-questions.
  - `2` = Growing body of similar studies already underway.
  - `1` = Heavily crowded literature.

---

## 4. Composite Formula & Disambiguated Priority Tiering

### Composite Score (0–100)
```text
weighted_mean = 0.25 * I + 0.20 * F + 0.25 * Imp + 0.15 * C + 0.15 * S
composite_score = round(20.0 * weighted_mean, 1)
```
Rank gaps strictly in **descending order** of `composite_score` (break ties by `Imp`, then `I`, then `F`).

### Priority Tier Precedence (Zero Ambiguity)
Evaluate rules strictly in this exact order:
1. **Veto check (`LOW`):** If `I <= 2` **OR** `F <= 2` → assign `LOW` (if `I >= 4` and `Imp >= 4` while `F <= 2`, label `LOW (Moonshot)` in prose and `"LOW"` in JSON `priority_tier` with `"moonshot": true`).
2. **High-priority check (`HIGH`):** Else if `I >= 4` **AND** `F >= 3` **AND** `Imp >= 4` → assign `HIGH`.
3. **Default (`MEDIUM`):** Otherwise → assign `MEDIUM`.

---

## 5. Required JSON Schema (`research_gaps_hypotheses.json`)

```json
{
  "metadata": {
    "topic": "string",
    "generated_at": "ISO-8601 UTC timestamp",
    "corpus_size": 200,
    "scoring_formula": "20 * (0.25*I + 0.20*F + 0.25*Imp + 0.15*C + 0.15*S)",
    "weights": {"innovation": 0.25, "feasibility": 0.20, "impact": 0.25, "citation_potential": 0.15, "evidence_scarcity": 0.15}
  },
  "gaps": [
    {
      "rank": 1,
      "id": "GAP-01",
      "title": "string",
      "category": "methodological|theoretical|application|interdisciplinary",
      "severity": "high|medium|low",
      "scores": {
        "innovation": 5,
        "feasibility": 4,
        "impact": 5,
        "citation_potential": 5,
        "evidence_scarcity": 4
      },
      "composite_score": 93.0,
      "priority_tier": "HIGH",
      "evidence_ids": ["10.xxxx/...", "PMID:12345678"],
      "hypothesis_ids": ["HYP-01a"]
    }
  ],
  "hypotheses": [
    {
      "id": "HYP-01a",
      "gap_id": "GAP-01",
      "statement": "string",
      "testability_gate": {
        "independent_variable": "string",
        "dependent_variable": "string",
        "falsification_condition": "string",
        "verification_method": "string"
      },
      "scores": {
        "innovation": 5,
        "feasibility": 4,
        "impact": 5,
        "citation_potential": 4,
        "evidence_scarcity": 4
      },
      "composite_score": 90.0,
      "priority_tier": "HIGH"
    }
  ]
}
```
