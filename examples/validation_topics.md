# Cross-Disciplinary Validation Topics

To verify that `research-discovery` operates cleanly across **any scholarly discipline** without hardcoded domain assumptions, run the pipeline on the four benchmark topics below. Each topic exercises a different database routing path from `skills/research-discovery/references/database-routing.md`, distinct terminology distributions, and full end-to-end verification (`fetch` → `analyze` → `vosviewer` → optional `render_figures.py` → `verify`).

---

## Validation Matrix Overview

| # | Discipline | Benchmark Query | Database Sources | Key Capabilities Exercised |
| :-: | :--- | :--- | :--- | :--- |
| **1** | **Environmental Science & Urban Planning** | `"urban heat island" AND "green infrastructure"` | `openalex` | Single-database core pipeline, spatial/climate-design clustering, rapid end-to-end smoke test |
| **2** | **Computer Science & AI** | `"large language model" AND ("scientific discovery" OR "hallucination mitigation")` | `openalex` + `arxiv` | Cross-database merge (`analyze --input A B`), arXiv `3.10s` rate limiting & arXiv ID provenance verification, extreme 2023–2026 citation velocity |
| **3** | **Toxicology & Medicine** | `"microplastics" AND "human health"` | `openalex` + `pubmed` + `europepmc` | Multi-database biomedical merge, PMID + DOI provenance verification, clinical vs. environmental-chemistry silo contrast |
| **4** | **Economics & Finance** | `"central bank digital currency" AND "financial inclusion"` | `openalex` + optional `local` (`.ris`/`.bib`) | Social-science / policy corpus, custom `--thesaurus` synonym merging (`cbdc` → `central bank digital currency`), regional disparity analysis |

---

## Topic 1 — Environmental Science & Urban Planning

**Query:** `"urban heat island" AND "green infrastructure"`  
**Recommended Window:** `2018–2026` | **Recommended Routing:** `openalex` (universal multidisciplinary core)

### Reproducible CLI Commands

```bash
# 1. Fetch corpus from OpenAlex
uv run skills/research-discovery/scripts/research_discovery.py fetch \
  --source openalex \
  --query '"urban heat island" AND "green infrastructure"' \
  --year-from 2018 --year-to 2026 --limit 150 \
  --output out/uhi_green/data/corpus_raw.json \
  --log-output out/uhi_green/data/queries_log.json

# 2. Scientometric & structural-hole analysis
uv run skills/research-discovery/scripts/research_discovery.py analyze \
  --input out/uhi_green/data/corpus_raw.json \
  --top-n 25 \
  --output out/uhi_green/data/corpus_summary.json

# 3. VOSviewer network, bibliographic exports & offline interactive HTML
uv run skills/research-discovery/scripts/research_discovery.py vosviewer \
  --input out/uhi_green/data/corpus_raw.json \
  --min-occurrences 4 --max-terms 70 --resolution 1.0 \
  --output-dir out/uhi_green/vosviewer

# 4. Optional 300-DPI static PNG figures
uv run skills/research-discovery/scripts/render_figures.py \
  --vosviewer-json out/uhi_green/vosviewer/vosviewer_network.json \
  --cluster-analysis out/uhi_green/vosviewer/cluster_analysis.json \
  --corpus-summary out/uhi_green/data/corpus_summary.json \
  --output-dir out/uhi_green/vosviewer/figures

# 5. Strict verification gate (after drafting reports/)
uv run skills/research-discovery/scripts/research_discovery.py verify \
  --corpus out/uhi_green/data/corpus_raw.json \
  --reports-dir out/uhi_green/reports \
  --gaps-json out/uhi_green/reports/research_gaps_hypotheses.json \
  --vosviewer-dir out/uhi_green/vosviewer \
  --output out/uhi_green/qa/verification_audit.json
```

### Expected Output Structure & Pass Criteria
- **Corpus & Growth (`corpus_summary.json`)**: `100–150` deduplicated peer-reviewed works (`0` duplicate IDs/DOIs), steady multi-year positive growth, clear top-journal breakdown (e.g., urban climate, sustainability, landscape planning venues), and geographic output distribution.
- **VOSviewer Map (`vosviewer/`)**: `30–70` canonical terms across `3–6` distinct Louvain clusters (typically separating remote-sensing/land-surface-temperature measurement, urban forestry/green-roof cooling physics, stormwater/ecosystem services, and urban equity/thermal-comfort planning).
- **Typical Structural Holes & Gap Categories**:
  - `methodological`: Over-reliance on cross-sectional satellite land-surface temperature (LST) imagery vs. scarce causal before–after quasi-experiments or multi-year microclimate sensor panels.
  - `application`: Under-representation of rapidly urbanizing tropical and Global South cities compared to temperate North American/European/Chinese cities.
  - `interdisciplinary`: Sparse co-occurrence between engineering/hydrological design clusters and thermal-equity or heat-morbidity exposure clusters.
- **Verification Gate**: `verify` exits `0` with `100%` verified DOIs, exact composite score arithmetic, and valid VOSviewer JSON/map/network/CSV/RIS/HTML files.

---

## Topic 2 — Computer Science & Artificial Intelligence

**Query:** `"large language model" AND ("scientific discovery" OR "hallucination mitigation")`  
**Recommended Window:** `2022–2026` | **Recommended Routing:** `openalex` + `arxiv` (capturing fast-moving preprints and peer-reviewed venues)

### Reproducible CLI Commands

```bash
# 1a. Fetch peer-reviewed & indexed records from OpenAlex
uv run skills/research-discovery/scripts/research_discovery.py fetch \
  --source openalex \
  --query '"large language model" AND ("scientific discovery" OR "hallucination mitigation")' \
  --year-from 2022 --year-to 2026 --limit 150 \
  --output out/llm_sci/data/openalex_raw.json \
  --log-output out/llm_sci/data/openalex_log.json

# 1b. Fetch preprints from arXiv (automatically spaced at 3.10s per request)
uv run skills/research-discovery/scripts/research_discovery.py fetch \
  --source arxiv \
  --query '"large language model" AND ("scientific discovery" OR "hallucination mitigation")' \
  --year-from 2022 --year-to 2026 --limit 100 \
  --output out/llm_sci/data/arxiv_raw.json \
  --log-output out/llm_sci/data/arxiv_log.json

# 2. Merge and analyze both corpora jointly
uv run skills/research-discovery/scripts/research_discovery.py analyze \
  --input out/llm_sci/data/openalex_raw.json out/llm_sci/data/arxiv_raw.json \
  --top-n 25 --recent-from 2024 \
  --output out/llm_sci/data/corpus_summary.json

# 3. Build VOSviewer exports across the merged corpus
uv run skills/research-discovery/scripts/research_discovery.py vosviewer \
  --input out/llm_sci/data/openalex_raw.json out/llm_sci/data/arxiv_raw.json \
  --min-occurrences 4 --max-terms 75 --resolution 1.0 \
  --output-dir out/llm_sci/vosviewer

# 4. Verify all cited DOIs and arXiv IDs against both raw corpora
uv run skills/research-discovery/scripts/research_discovery.py verify \
  --corpus out/llm_sci/data/openalex_raw.json out/llm_sci/data/arxiv_raw.json \
  --reports-dir out/llm_sci/reports \
  --gaps-json out/llm_sci/reports/research_gaps_hypotheses.json \
  --vosviewer-dir out/llm_sci/vosviewer \
  --output out/llm_sci/qa/verification_audit.json
```

### Expected Output Structure & Pass Criteria
- **Cross-Database Merge & Velocity**: Combined corpus deduplicates overlapping OpenAlex/arXiv preprints, preserves both `doi` and `arxiv_id` fields, and highlights extreme `2024–2026` publication surge and citation velocity (`citations / age_years`).
- **Rate-Limit Compliance**: `arxiv` requests strictly observe `>= 3.10s` spacing without HTTP `429`/`503` errors; any transient fallback is logged transparently in `arxiv_log.json`.
- **VOSviewer Map**: `3–6` clusters separating retrieval-augmented generation (RAG) / factuality verification, autonomous hypothesis/experiment agents, domain-specific scientific benchmarks, and uncertainty calibration / faithfulness evaluation.
- **Typical Structural Holes & Gap Categories**:
  - `methodological`: Saturated static QA hallucination benchmarks vs. scarce wet-lab or closed-loop reproducible scientific verification protocols.
  - `theoretical`: Disconnect between uncertainty-quantification / mechanistic-interpretability clusters and multi-step scientific reasoning agents.
  - `interdisciplinary`: Low bridge density linking general NLP faithfulness methods to domain-specific citation provenance and experimental falsification.
- **Verification Gate**: Both `DOI` and `arXiv:` identifiers cited in `reports/` pass `100%` provenance checks against the merged corpora (`exit 0`).

---

## Topic 3 — Toxicology & Medicine

**Query:** `"microplastics" AND "human health"`  
**Recommended Window:** `2018–2026` | **Recommended Routing:** `openalex` + `pubmed` + `europepmc`

### Reproducible CLI Commands

```bash
# 1a. OpenAlex broad multidisciplinary core
uv run skills/research-discovery/scripts/research_discovery.py fetch \
  --source openalex \
  --query '"microplastics" AND "human health"' \
  --year-from 2018 --year-to 2026 --limit 150 \
  --output out/microplastics/data/openalex_raw.json \
  --log-output out/microplastics/data/openalex_log.json

# 1b. PubMed MEDLINE biomedical core (set NCBI_API_KEY for 8 req/s; defaults to 2.5 req/s)
uv run skills/research-discovery/scripts/research_discovery.py fetch \
  --source pubmed \
  --query '"microplastics" AND "human health"' \
  --year-from 2018 --year-to 2026 --limit 100 \
  --output out/microplastics/data/pubmed_raw.json \
  --log-output out/microplastics/data/pubmed_log.json

# 1c. Europe PMC open-access biomedical & citation layer
uv run skills/research-discovery/scripts/research_discovery.py fetch \
  --source europepmc \
  --query '"microplastics" AND "human health"' \
  --year-from 2018 --year-to 2026 --limit 100 \
  --output out/microplastics/data/epmc_raw.json \
  --log-output out/microplastics/data/epmc_log.json

# 2. Combined scientometric analysis
uv run skills/research-discovery/scripts/research_discovery.py analyze \
  --input out/microplastics/data/openalex_raw.json out/microplastics/data/pubmed_raw.json out/microplastics/data/epmc_raw.json \
  --top-n 25 \
  --output out/microplastics/data/corpus_summary.json

# 3. VOSviewer network & structural-hole extraction
uv run skills/research-discovery/scripts/research_discovery.py vosviewer \
  --input out/microplastics/data/openalex_raw.json out/microplastics/data/pubmed_raw.json out/microplastics/data/epmc_raw.json \
  --min-occurrences 5 --max-terms 75 --resolution 1.0 \
  --output-dir out/microplastics/vosviewer

# 4. Strict multi-corpus provenance verification (DOIs + PMIDs)
uv run skills/research-discovery/scripts/research_discovery.py verify \
  --corpus out/microplastics/data/openalex_raw.json out/microplastics/data/pubmed_raw.json out/microplastics/data/epmc_raw.json \
  --reports-dir out/microplastics/reports \
  --gaps-json out/microplastics/reports/research_gaps_hypotheses.json \
  --vosviewer-dir out/microplastics/vosviewer \
  --output out/microplastics/qa/verification_audit.json
```

### Expected Output Structure & Pass Criteria
- **Biomedical Provenance & Deduplication**: Deduplication merges matching records across OpenAlex, PubMed, and Europe PMC while retaining `doi`, `pmid`, and `pmcid` fields.
- **VOSviewer Map**: `4–6` clusters typically distinguishing environmental exposure routes (ingestion/inhalation/food chain), analytical detection methods (Raman/FTIR/pyrolysis-GC-MS), in-vitro/animal toxicology (oxidative stress, inflammation, gut microbiota), and emerging human biomonitoring/clinical endpoints (placenta, blood, cardiovascular tissue).
- **Typical Structural Holes & Gap Categories**:
  - `methodological`: Dominance of narrative reviews and high-dose animal/cell assays vs. scarcity of standardized contamination-controlled human longitudinal cohorts and nanoplastic quantification methods.
  - `theoretical`: Unresolved dose–response and translocation mechanisms connecting polymer size/additives to chronic systemic endpoints.
  - `application`: Gap between laboratory exposure detection and standardized clinical risk-assessment thresholds.
- **Verification Gate**: `verify` confirms `100%` of both `DOI` and `PMID` references in `reports/` exist verbatim across the three raw corpora (`exit 0`).

---

## Topic 4 — Economics & Finance

**Query:** `"central bank digital currency" AND "financial inclusion"`  
**Recommended Window:** `2019–2026` | **Recommended Routing:** `openalex` (+ optional `--source local` for Scopus/WoS/RePEc `.ris` or `.bib` exports)

### Optional Custom Thesaurus (`out/cbdc/thesaurus.json`)

This topic also validates custom `--thesaurus` synonym normalization:

```json
{
  "synonyms": {
    "cbdc": "central bank digital currency",
    "cbdcs": "central bank digital currency",
    "central bank digital currencies": "central bank digital currency",
    "retail cbdc": "central bank digital currency",
    "unbanked population": "financial inclusion"
  },
  "stopwords": [
    "economy",
    "country",
    "policy"
  ]
}
```

### Reproducible CLI Commands

```bash
# 1. Fetch from OpenAlex
uv run skills/research-discovery/scripts/research_discovery.py fetch \
  --source openalex \
  --query '"central bank digital currency" AND "financial inclusion"' \
  --year-from 2019 --year-to 2026 --limit 150 \
  --output out/cbdc/data/corpus_raw.json \
  --log-output out/cbdc/data/queries_log.json

# (Optional) Import a local BibTeX or RIS export from Zotero/Scopus/WoS
# uv run skills/research-discovery/scripts/research_discovery.py fetch \
#   --source local --local-file my_exports/cbdc_scopus.ris --limit 200 \
#   --output out/cbdc/data/local_raw.json

# 2. Scientometric analysis (venue silos, geographic coverage, methods)
uv run skills/research-discovery/scripts/research_discovery.py analyze \
  --input out/cbdc/data/corpus_raw.json \
  --top-n 25 \
  --output out/cbdc/data/corpus_summary.json

# 3. VOSviewer map with custom --thesaurus synonym merging
uv run skills/research-discovery/scripts/research_discovery.py vosviewer \
  --input out/cbdc/data/corpus_raw.json \
  --min-occurrences 3 --max-terms 70 --resolution 1.0 \
  --thesaurus out/cbdc/thesaurus.json \
  --output-dir out/cbdc/vosviewer

# 4. Strict verification gate
uv run skills/research-discovery/scripts/research_discovery.py verify \
  --corpus out/cbdc/data/corpus_raw.json \
  --reports-dir out/cbdc/reports \
  --gaps-json out/cbdc/reports/research_gaps_hypotheses.json \
  --vosviewer-dir out/cbdc/vosviewer \
  --output out/cbdc/qa/verification_audit.json
```

### Expected Output Structure & Pass Criteria
- **Thesaurus Merging**: `cbdc` / `cbdcs` / `retail cbdc` cleanly merge into a single canonical `central bank digital currency` node in `vosviewer_network.json` and `cluster_analysis.json`.
- **VOSviewer Map**: `3–5` clusters distinguishing monetary policy / bank disintermediation, distributed-ledger / offline payment architecture, regulatory/privacy design, and emerging-market payment adoption.
- **Typical Structural Holes & Gap Categories**:
  - `methodological`: High proportion of conceptual essays and theoretical macroeconomic simulations vs. very few quasi-experimental empirical evaluations of live retail CBDC rollouts (e.g., offline-transaction uptake, merchant adoption).
  - `application`: Disconnect between privacy-preserving cryptographic architecture literature and low-literacy / low-connectivity rural user adoption studies.
  - `interdisciplinary`: Weak links between computer-security / offline-token design clusters and empirical household-finance behavioral studies.
- **Verification Gate**: `verify` exits `0` with `0` unverified DOIs, valid 5-axis rubric arithmetic, and full VOSviewer file schema parity.

---

## Negative Control Test (Fake-Identifier Rejection)

For any validation topic above, confirm the strict zero-hallucination guarantee by running a negative test:

1. Copy a verified report to a temporary file and insert a non-existent DOI (e.g., `10.9999/nonexistent-fake-doi-2026`).
2. Re-run `research_discovery.py verify --corpus <corpus.json> --report-file <temp_report.md> --output <temp_audit.json>`.
3. **Required result**: The command **must** exit with status code `1` and report the exact filename, line number, and offending identifier (`10.9999/nonexistent-fake-doi-2026`).
