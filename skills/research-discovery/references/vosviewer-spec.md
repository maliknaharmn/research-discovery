# VOSviewer Exports & Visualization Specification

`scripts/research_discovery.py vosviewer` produces authentic, VOSviewer-compatible network and bibliographic files using pure Python stdlib, plus an offline interactive explorer. Optional static 300-DPI PNG maps are produced by `scripts/render_figures.py`.

---

## 1. Mathematical Pipeline

1. **Term Extraction & Normalization:**
   - Extracts candidate terms from `keywords`, `topics`, and high-signal title/abstract bi-grams/tri-grams.
   - Applies lowercase canonicalization, universal stop-term filtering (e.g., `article`, `study`, `review`, `analysis`, `research`, `method`, `result`, `paper`, `model`, `data`, `human`, `adult`, `male`, `female`), and optional user-supplied `--thesaurus` JSON (`{"synonyms": {"alias": "canonical"}, "stopwords": ["..."]}`).
   - Retains terms meeting `--min-occurrences` (auto-stepping down transparently if `< 15` terms pass, capped at `--max-terms`).
2. **Association Strength Normalization (van Eck & Waltman):**
   For co-occurrence count $c_{ij}$ and term occurrence weights $w_i, w_j$:
   $$s_{ij} = \frac{c_{ij}}{w_i \cdot w_j}$$
3. **Modularity Clustering:** Deterministic Louvain modularity optimization with configurable `--resolution` (default `1.0`).
4. **2D Layout (`x`, `y`):** VOS-inspired attraction-repulsion force layout on association-strength weights with cluster cohesion and collision spacing, normalized to `[-1.0, 1.0]`.
5. **Structural-Hole Detector:** Identifies cross-cluster term pairs with high individual prominence/recency where observed co-occurrence is far below random independence expectation $E_{ij} = \frac{w_i w_j}{N}$ (`O/E` ratio near zero).

---

## 2. Output File Contract (`--output-dir`)

| File | Compatibility | Contents |
| :--- | :--- | :--- |
| `vosviewer_network.json` | VOSviewer Desktop & **VOSviewer Online** (`app.vosviewer.com`) | Official `{"network": {"items": [...], "links": [...]}, "config": {...}}` schema with `weights` (`Links`, `Total link strength`, `Occurrences`) and `scores` (`Avg. pub. year`, `Avg. citations`, `Avg. norm. citations`). |
| `vosviewer_map.txt` | VOSviewer Desktop ("Create a map based on network data") | Tab-separated columns: `id`, `label`, `x`, `y`, `cluster`, `weight<Links>`, `weight<Total link strength>`, `weight<Occurrences>`, `score<Avg. pub. year>`, `score<Avg. citations>`, `score<Avg. norm. citations>`. |
| `vosviewer_network.txt` | VOSviewer Desktop (paired with `vosviewer_map.txt`) | Tab-separated `source_id\ttarget_id\tstrength` edge list. |
| `bibliographic_export.csv` | VOSviewer Desktop (Scopus bibliographic import) & Excel | Standard Scopus-style headers (`Authors`, `Title`, `Year`, `Source title`, `Cited by`, `DOI`, `Abstract`, `Author Keywords`, `Index Keywords`, `Document Type`). |
| `bibliographic_export.ris` | VOSviewer Desktop, Zotero, Mendeley, EndNote | Valid RIS records (`TY  - JOUR` ... `ER  -`). |
| `interactive_vosviewer.html` | Any modern browser (100% offline, zero external CDNs) | Interactive Canvas explorer with Network, Year Overlay, Citation Overlay, Density Heatmap, Structural-Hole overlay, cluster filters, search, and clickable verified DOIs. |
| `cluster_analysis.json` | Downstream synthesis & `verify` | Cluster summaries, emerging temporal frontiers, Blue Ocean quadrant terms, and ranked cross-cluster structural holes. |
| `figures/*.png` *(optional via `render_figures.py`)* | Manuscripts, presentations, reports | 4 publication-grade 300-DPI PNGs: `vos_network_clusters.png`, `vos_overlay_year.png`, `vos_density_map.png`, `trend_and_gap_matrix.png`. |
