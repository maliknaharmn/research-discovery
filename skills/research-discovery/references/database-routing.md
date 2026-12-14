# Discipline-to-Database Routing & API Limits

Always anchor corpus discovery on **OpenAlex** (which spans 250M+ works across sciences, social sciences, humanities, law, engineering, and medicine with citation graphs, abstracts, concepts, and topics), then pair with optional discipline-specific sources when deeper domain precision is valuable.

---

## 1. Discipline Routing Matrix

| Research Domain | Primary Universal Core | Optional Secondary Source(s) | Ecosystem Skill (if installed) |
| :--- | :--- | :--- | :--- |
| **Any / Multidisciplinary / Social Sciences / Law / Economics / Education / Management** | `openalex` | `local` (`.bib`/`.ris` from Scopus/WoS/Zotero) | `literature-search-openalex` |
| **Medicine / Public Health / Epidemiology / Nursing / Psychology** | `openalex` | `pubmed`, `europepmc` | `pubmed-database`, `literature-search-europepmc` |
| **Computer Science / AI / ML / Physics / Mathematics / Quantitative Finance** | `openalex` | `arxiv` | `literature-search-arxiv` |
| **Biology / Genomics / Neuroscience / Bioengineering** | `openalex` | `pubmed`, `europepmc`, `biorxiv` | `literature-search-biorxiv`, `pubmed-database` |
| **Climate / Environment / Earth Sciences / Engineering** | `openalex` | `arxiv` (selected subfields) or `local` | `literature-search-openalex` |

---

## 2. Documented Rate Limits (Enforced by File-Lock Limiter)

`scripts/research_discovery.py` uses a cross-process file lock + `time.monotonic()` so concurrent agents on the same machine never violate rate limits:

| Source | Official Limit | CLI Default Spacing | Environment Variable (Optional) |
| :--- | :--- | :--- | :--- |
| `openalex` | 10 req/s (polite pool with `mailto`) | `0.20s` (5.0 req/s) | `OPENALEX_MAILTO` (or `--mailto`) |
| `pubmed` | 3 req/s (no key) / 10 req/s (with key) | `0.40s` (no key) / `0.125s` (key) | `NCBI_API_KEY` |
| `europepmc` | Fair-use (~5–10 req/s) | `0.25s` (4.0 req/s) | — |
| `arxiv` | 1 req / 3 seconds (strict ToU) | `3.10s` (0.32 req/s) | — |
| `other` | Undocumented default | `1.00s` (1.0 req/s) | — |

---

## 3. Shared Normalized Corpus Schema (`corpus_raw.json`)

Every `fetch` source normalizes records into this exact schema so `analyze`, `vosviewer`, and `verify` work identically across all disciplines and databases:

```json
{
  "metadata": {
    "generated_at": "2026-12-14T00:00:00Z",
    "source": "openalex",
    "query": "...",
    "year_range": [2018, 2026],
    "requested_limit": 200,
    "total_works": 185,
    "fallback_used": false,
    "recalibration_notes": []
  },
  "works": [
    {
      "id": "https://openalex.org/W...",
      "doi": "10.1000/xyz123",
      "pmid": null,
      "pmcid": null,
      "arxiv_id": null,
      "title": "Paper title",
      "publication_year": 2024,
      "cited_by_count": 28,
      "fwci": 1.92,
      "type": "article",
      "journal": "Journal Name",
      "authors": ["Author A", "Author B"],
      "countries": ["US", "GB"],
      "keywords": ["term 1", "term 2"],
      "topics": [{"name": "Topic", "subfield": "Subfield", "field": "Field", "domain": "Domain"}],
      "abstract": "Clean plain-text abstract...",
      "source_db": "openalex",
      "query_facets": ["primary"],
      "is_oa": true,
      "oa_url": "https://..."
    }
  ]
}
```
