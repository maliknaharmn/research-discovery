# Executive Methodology & Reproducibility Brief: {{TOPIC_TITLE}}

## 1. Discovery Protocol Summary
- **Inquiry Mode:** Single-topic / Cross-topic / Interdisciplinary
- **Databases Queried:** {{DATABASES}}
- **Time Window:** {{YEAR_FROM}}–{{YEAR_TO}}
- **Screening Funnel:** Raw fetched (`{{RAW}}`) → Deduplicated (`{{DEDUP}}`) → Final kept (`{{KEPT}}`)
- **Query Recalibrations / Fallbacks:** *(Verbatim log from `queries_log.json`.)*

## 2. Reproducing This Analysis
```bash
# Exact CLI commands used for this run
uv run scripts/research_discovery.py fetch ...
uv run scripts/research_discovery.py analyze ...
uv run scripts/research_discovery.py vosviewer ...
uv run scripts/research_discovery.py verify ...
```

## 3. Using the VOSviewer Outputs *(If Generated)*
- **Interactive Offline Explorer:** Open `vosviewer/interactive_vosviewer.html` directly in any browser (no internet required).
- **VOSviewer Online / Desktop (JSON):** Upload `vosviewer/vosviewer_network.json` at `app.vosviewer.com` or open in VOSviewer Desktop (`Open -> Map/JSON`).
- **VOSviewer Desktop (Map & Network TXT):** `Create -> Create a map based on network data -> VOSviewer files` → select `vosviewer_map.txt` and `vosviewer_network.txt`.
- **VOSviewer Desktop / Reference Managers (CSV / RIS):** Import `bibliographic_export.csv` (Scopus format) or `bibliographic_export.ris` (Zotero/VOSviewer).

## 4. Verification & Audit Summary
- **Provenance Check:** `{{VERIFIED_IDS}}/{{TOTAL_IDS}}` identifiers verified verbatim against raw corpora (`0` hallucinations).
- **Rubric & Parity Check:** All composite scores, priority tiers, and Markdown↔JSON entries passed `verify` with `0` defects.
