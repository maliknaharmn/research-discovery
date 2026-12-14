#!/usr/bin/env python3
# /// script
# requires-python = ">=3.9"
# dependencies = [
#     "matplotlib>=3.8",
#     "numpy>=1.26",
#     "scipy>=1.11",
# ]
# ///
"""
render_figures.py — Publication-grade 300-DPI VOSviewer-style static figure renderer
for `research-discovery` (domain-agnostic, PEP 723 `uv run` ready).

Renders 4 high-resolution PNG figures from `vosviewer_network.json`,
`cluster_analysis.json`, and optional `corpus_summary.json`:
  1. vos_network_clusters.png  — Co-occurrence Cluster Network Map
  2. vos_overlay_year.png      — Temporal Overlay Map (Avg. Publication Year)
  3. vos_density_map.png       — Gaussian Kernel Density Heatmap
  4. trend_and_gap_matrix.png  — Annual Trajectory & Strategic Opportunity Quadrant

Exits gracefully with an advisory message if optional plotting packages are unavailable.
"""

from __future__ import annotations

import argparse
import json
import math
import os
import sys
import tempfile
from collections import Counter
from pathlib import Path
from typing import Any

# Fast writable Matplotlib cache inside cross-platform temp directory
os.environ.setdefault("MPLCONFIGDIR", str(Path(tempfile.gettempdir()) / "mpl_rd_cache"))

try:
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.colors as mcolors
    import matplotlib.patheffects as pe
    import matplotlib.pyplot as plt
    from matplotlib.collections import LineCollection
    from matplotlib.patches import Rectangle
    import numpy as np
    from scipy import ndimage  # noqa: F401 — verify scipy availability per PEP 723 contract
    _DEPS_OK = True
    _MISSING_ERR = ""
except ImportError as exc:
    _DEPS_OK = False
    _MISSING_ERR = str(exc)


DEFAULT_CLUSTER_COLORS: list[str] = [
    "#D62728", "#2CA02C", "#1F77B4", "#D9A013",
    "#8E5EA2", "#17A2B8", "#E67E22", "#7F8C8D",
]


def _setup_rcparams(dpi: int) -> None:
    plt.rcParams.update({
        "font.family": "sans-serif",
        "font.sans-serif": ["DejaVu Sans", "Arial", "Helvetica"],
        "axes.edgecolor": "#CBD5E1",
        "axes.linewidth": 0.9,
        "figure.dpi": 150,
        "savefig.dpi": dpi,
    })


def _hex_to_rgb(h: str) -> tuple[float, float, float]:
    return mcolors.to_rgb(h)


def _blend_hex(c1: str, c2: str, t: float = 0.5) -> tuple[float, float, float]:
    r1, g1, b1 = _hex_to_rgb(c1)
    r2, g2, b2 = _hex_to_rgb(c2)
    return (r1 * (1 - t) + r2 * t, g1 * (1 - t) + g2 * t, b1 * (1 - t) + b2 * t)


def _wrap_label(label: str, max_line: int = 19) -> str:
    if len(label) <= max_line or " " not in label:
        return label
    words = label.split(" ")
    best_split = 1
    best_score = 10**9
    for k in range(1, len(words)):
        l1 = " ".join(words[:k])
        l2 = " ".join(words[k:])
        score = max(len(l1), len(l2)) + 0.35 * abs(len(l1) - len(l2))
        if score < best_score:
            best_score = score
            best_split = k
    l1 = " ".join(words[:best_split])
    l2 = " ".join(words[best_split:])
    if len(l1) <= 3 or len(l2) <= 3:
        return label
    return f"{l1}\n{l2}"


def _short_topic(raw: str, max_len: int = 62) -> str:
    s = str(raw or "").replace('"', "").replace("\n", " ").strip()
    if not s:
        return "Research Corpus"
    return s if len(s) <= max_len else s[: max_len - 1].rstrip() + "…"


def _vos_overlay_cmap() -> mcolors.LinearSegmentedColormap:
    return mcolors.LinearSegmentedColormap.from_list(
        "vos_overlay",
        [
            (0.00, "#272976"),
            (0.25, "#245AA8"),
            (0.50, "#1D9B8B"),
            (0.75, "#7FD247"),
            (1.00, "#FDE725"),
        ],
    )


def _vos_density_cmap() -> mcolors.LinearSegmentedColormap:
    return mcolors.LinearSegmentedColormap.from_list(
        "vos_density",
        [
            (0.00, "#07163B"),
            (0.18, "#0F387D"),
            (0.36, "#166E9A"),
            (0.54, "#24A564"),
            (0.74, "#8DD631"),
            (0.90, "#F6EC29"),
            (1.00, "#FFF970"),
        ],
    )


def _compute_bounds(items: list[dict[str, Any]]) -> tuple[tuple[float, float], tuple[float, float]]:
    xs = [float(it["x"]) for it in items]
    ys = [float(it["y"]) for it in items]
    xmin, xmax = (min(xs), max(xs)) if xs else (-1.0, 1.0)
    ymin, ymax = (min(ys), max(ys)) if ys else (-0.75, 0.75)
    xspan = max(0.5, xmax - xmin)
    yspan = max(0.4, ymax - ymin)
    return (xmin - 0.19 * xspan, xmax + 0.19 * xspan), (ymin - 0.22 * yspan, ymax + 0.22 * yspan)


def _quadratic_bezier(
    p0: tuple[float, float],
    p1: tuple[float, float],
    curvature: float = 0.13,
    n_pts: int = 16,
) -> np.ndarray:
    x0, y0 = p0
    x1, y1 = p1
    mx, my = 0.5 * (x0 + x1), 0.5 * (y0 + y1)
    dx, dy = x1 - x0, y1 - y0
    cx, cy = mx - curvature * dy, my + curvature * dx
    t = np.linspace(0.0, 1.0, n_pts)[:, None]
    return ((1 - t) ** 2) * np.array([x0, y0]) + 2 * (1 - t) * t * np.array([cx, cy]) + (t ** 2) * np.array([x1, y1])


def _compute_node_visuals(
    items: list[dict[str, Any]],
    xlim: tuple[float, float],
    ylim: tuple[float, float],
    ax_w_in: float,
    ax_h_in: float,
) -> tuple[list[float], list[float], list[float], list[float]]:
    occs = np.array([float(it["weights"]["Occurrences"]) for it in items], dtype=float)
    o_min, o_max = float(np.min(occs)), float(np.max(occs))
    o_span = max(1e-5, math.sqrt(o_max) - math.sqrt(o_min))

    xspan = xlim[1] - xlim[0]
    yspan = ylim[1] - ylim[0]
    ax_w_pts = ax_w_in * 72.0
    ax_h_pts = ax_h_in * 72.0

    areas, font_sizes, rx_list, ry_list = [], [], [], []
    for occ in occs:
        t = (math.sqrt(occ) - math.sqrt(o_min)) / o_span
        area = 95.0 + t * 1120.0
        fs = 7.4 + t * 5.0
        r_pts = math.sqrt(area / math.pi)
        areas.append(area)
        font_sizes.append(fs)
        rx_list.append((r_pts / ax_w_pts) * xspan)
        ry_list.append((r_pts / ax_h_pts) * yspan)
    return areas, font_sizes, rx_list, ry_list


def _place_labels_collision_free(
    items: list[dict[str, Any]],
    font_sizes: list[float],
    node_radii_x: list[float],
    node_radii_y: list[float],
    xlim: tuple[float, float],
    ylim: tuple[float, float],
    ax_w_in: float,
    ax_h_in: float,
) -> list[dict[str, Any]]:
    """Aspect-aware bounding-box collision resolver clearing ALL node circles and labels."""
    n = len(items)
    xspan = xlim[1] - xlim[0]
    yspan = ylim[1] - ylim[0]
    ax_w_pts = ax_w_in * 72.0
    ax_h_pts = ax_h_in * 72.0

    order = sorted(
        range(n),
        key=lambda i: (-items[i]["weights"]["Occurrences"], -items[i]["weights"]["Total link strength"]),
    )

    placed_boxes: list[tuple[float, float, float, float]] = []
    placements: dict[int, dict[str, Any]] = {}
    all_circles = [
        (
            float(items[i]["x"]),
            float(items[i]["y"]),
            max(node_radii_x[i] * 1.12, 0.012 * xspan),
            max(node_radii_y[i] * 1.12, 0.012 * yspan),
            i,
        )
        for i in range(n)
    ]

    pad_x = 0.015 * xspan
    pad_y = 0.016 * yspan

    def box_ov(b1: tuple[float, float, float, float], b2: tuple[float, float, float, float]) -> float:
        ox = max(0.0, min(b1[2], b2[2]) - max(b1[0], b2[0]))
        oy = max(0.0, min(b1[3], b2[3]) - max(b1[1], b2[1]))
        return ox * oy

    for rank, idx in enumerate(order):
        it = items[idx]
        lbl_wrapped = _wrap_label(it["label"], max_line=19)
        lines = lbl_wrapped.split("\n")
        fs = font_sizes[idx]

        max_chars = max(len(ln) for ln in lines)
        bw = (max_chars * 0.56 * fs / ax_w_pts) * xspan + 0.011 * xspan
        bh = (len(lines) * 1.28 * fs / ax_h_pts) * yspan + 0.008 * yspan

        nx_c, ny_c = float(it["x"]), float(it["y"])
        rx, ry = node_radii_x[idx], node_radii_y[idx]
        rad_ang = math.atan2(ny_c, nx_c + 1e-6)
        dy_up = ry + 0.5 * bh + 0.006 * yspan
        dy_dn = -(ry + 0.5 * bh + 0.006 * yspan)
        dx_rt = rx + 0.5 * bw + 0.006 * xspan
        dx_lt = -(rx + 0.5 * bw + 0.006 * xspan)

        candidates = [
            (0.0, dy_up, 0.0), (0.0, dy_dn, 0.04), (dx_rt, 0.0, 0.08), (dx_lt, 0.0, 0.08),
            (0.62 * dx_rt, 0.85 * dy_up, 0.10), (0.62 * dx_lt, 0.85 * dy_up, 0.10),
            (0.62 * dx_rt, 0.85 * dy_dn, 0.12), (0.62 * dx_lt, 0.85 * dy_dn, 0.12),
        ]
        for mult in (1.45, 2.05, 2.75):
            for k in range(12):
                ang = rad_ang + (2.0 * math.pi * k / 12.0)
                ox = (rx + 0.45 * bw) * mult * 0.72 * math.cos(ang)
                oy = (ry + 0.55 * bh) * mult * 0.92 * math.sin(ang)
                candidates.append((ox, oy, 0.22 * mult))

        best_pos = (nx_c, ny_c + dy_up)
        best_cost = 1e18
        area_scale = max(1e-6, xspan * yspan)

        for ox, oy, dist_pen in candidates:
            cx = max(xlim[0] + pad_x + 0.5 * bw, min(xlim[1] - pad_x - 0.5 * bw, nx_c + ox))
            cy = max(ylim[0] + pad_y + 0.5 * bh, min(ylim[1] - pad_y - 0.5 * bh, ny_c + oy))
            cand_box = (cx - 0.5 * bw, cy - 0.5 * bh, cx + 0.5 * bw, cy + 0.5 * bh)
            cost = dist_pen * 0.18 + 0.25 * math.hypot((cx - nx_c) / xspan, (cy - ny_c) / yspan)

            for pb in placed_boxes:
                ov = box_ov(cand_box, pb) / area_scale
                if ov > 0:
                    cost += 2400.0 * ov + 3.5

            for hx, hy, hrx, hry, hidx in all_circles:
                pm = 1.05 if hidx == idx else 1.12
                hbox = (hx - hrx * pm, hy - hry * pm, hx + hrx * pm, hy + hry * pm)
                ov = box_ov(cand_box, hbox) / area_scale
                if ov > 0:
                    cost += (1200.0 * ov + 1.8) if hidx == idx else (800.0 * ov + 1.15)

            if cost < best_cost:
                best_cost = cost
                best_pos = (cx, cy)
                if cost < 0.12:
                    break

        bx, by = best_pos
        placed_boxes.append((bx - 0.5 * bw, by - 0.5 * bh, bx + 0.5 * bw, by + 0.5 * bh))
        placements[idx] = {
            "idx": idx, "text": lbl_wrapped, "x": bx, "y": by, "bw": bw, "bh": bh,
            "fs": fs, "nx": nx_c, "ny": ny_c, "rx": rx, "ry": ry, "rank": rank,
        }

    plist = [placements[i] for i in order]
    m = len(plist)
    for _ in range(70):
        any_ov = False
        for a in range(m):
            pa = plist[a]
            for b in range(a + 1, m):
                pb = plist[b]
                dx, dy = pa["x"] - pb["x"], pa["y"] - pb["y"]
                ox = 0.5 * (pa["bw"] + pb["bw"]) - abs(dx)
                oy = 0.5 * (pa["bh"] + pb["bh"]) - abs(dy)
                if ox > 0 and oy > 0:
                    any_ov = True
                    wa = 0.25 if a < b else 0.75
                    if oy < ox * 0.72:
                        sh = 0.54 * oy * (1.0 if dy >= 0 else -1.0)
                        pa["y"] += sh * wa
                        pb["y"] -= sh * (1.0 - wa)
                    else:
                        sh = 0.54 * ox * (1.0 if dx >= 0 else -1.0)
                        pa["x"] += sh * wa
                        pb["x"] -= sh * (1.0 - wa)
        for p in plist:
            p["x"] = max(xlim[0] + pad_x + 0.5 * p["bw"], min(xlim[1] - pad_x - 0.5 * p["bw"], p["x"]))
            p["y"] = max(ylim[0] + pad_y + 0.5 * p["bh"], min(ylim[1] - pad_y - 0.5 * p["bh"], p["y"]))
        if not any_ov:
            break
    return plist


def _draw_bezier_links(
    ax: plt.Axes,
    items: list[dict[str, Any]],
    links: list[dict[str, Any]],
    color_fn,
    max_links: int = 380,
    base_alpha_min: float = 0.07,
    base_alpha_max: float = 0.40,
) -> None:
    if not links:
        return
    id_map = {it["id"]: it for it in items}
    top_links = sorted(links, key=lambda l: -l["strength"])[:max_links]
    top_links.reverse()
    s_vals = [float(l["strength"]) for l in top_links]
    s_min, s_max = min(s_vals), max(s_vals)
    s_span = max(1e-5, math.sqrt(s_max) - math.sqrt(s_min))

    segs, cols, widths = [], [], []
    for lk in top_links:
        u, v = id_map.get(lk["source_id"]), id_map.get(lk["target_id"])
        if not u or not v:
            continue
        t = (math.sqrt(float(lk["strength"])) - math.sqrt(s_min)) / s_span
        curv = 0.13 if (int(lk["source_id"]) + int(lk["target_id"])) % 2 == 0 else -0.13
        segs.append(_quadratic_bezier((float(u["x"]), float(u["y"])), (float(v["x"]), float(v["y"])), curvature=curv))
        r, g, b = color_fn(u, v)
        cols.append((r, g, b, base_alpha_min + (t ** 1.15) * (base_alpha_max - base_alpha_min)))
        widths.append(0.45 + (t ** 1.2) * 2.75)

    ax.add_collection(LineCollection(segs, colors=cols, linewidths=widths, capstyle="round", zorder=2))


# =============================================================================
# FIGURE 1: Co-Occurrence Cluster Network Map
# =============================================================================

def render_network_clusters(
    items: list[dict[str, Any]],
    links: list[dict[str, Any]],
    clusters: list[dict[str, Any]],
    meta: dict[str, Any],
    out_path: Path,
    dpi: int,
) -> None:
    cl_colors = {c["cluster_id"]: c.get("color", DEFAULT_CLUSTER_COLORS[(c["cluster_id"] - 1) % len(DEFAULT_CLUSTER_COLORS)]) for c in clusters}
    fig_w, fig_h = 16.5, 11.0
    fig = plt.figure(figsize=(fig_w, fig_h), facecolor="#FAFBFD")
    ax_rect = [0.022, 0.155, 0.956, 0.735]
    ax = fig.add_axes(ax_rect, facecolor="#FAFBFD")

    xlim, ylim = _compute_bounds(items)
    ax.set_xlim(*xlim)
    ax.set_ylim(*ylim)
    ax.set_xticks([])
    ax.set_yticks([])
    for sp in ax.spines.values():
        sp.set_edgecolor("#DCE3EE")
        sp.set_linewidth(1.0)

    ax_w_in, ax_h_in = fig_w * ax_rect[2], fig_h * ax_rect[3]
    areas, font_sizes, rx_list, ry_list = _compute_node_visuals(items, xlim, ylim, ax_w_in, ax_h_in)

    def link_col(u: dict, v: dict) -> tuple[float, float, float]:
        c1, c2 = cl_colors.get(u["cluster"], "#1F77B4"), cl_colors.get(v["cluster"], "#1F77B4")
        return _hex_to_rgb(c1) if u["cluster"] == v["cluster"] else _blend_hex(c1, c2, 0.5)

    _draw_bezier_links(ax, items, links, link_col, max_links=380)

    xs = [float(it["x"]) for it in items]
    ys = [float(it["y"]) for it in items]
    xspan, yspan = xlim[1] - xlim[0], ylim[1] - ylim[0]
    node_cols = [cl_colors.get(it["cluster"], "#1F77B4") for it in items]

    ax.scatter([x + 0.0025 * xspan for x in xs], [y - 0.003 * yspan for y in ys], s=[a * 1.06 for a in areas], c="#0F172A", alpha=0.10, linewidths=0, zorder=3)
    ax.scatter(xs, ys, s=areas, c=node_cols, edgecolors="#FFFFFF", linewidths=1.5, alpha=0.95, zorder=4)

    placements = _place_labels_collision_free(items, font_sizes, rx_list, ry_list, xlim, ylim, ax_w_in, ax_h_in)
    for p in placements:
        dist = math.hypot(p["x"] - p["nx"], p["y"] - p["ny"])
        if dist > math.hypot(p["rx"], p["ry"]) + 0.032 * xspan:
            ax.plot([p["nx"], p["x"]], [p["ny"], p["y"]], color="#64748B", linewidth=0.65, alpha=0.42, zorder=5)
        ax.text(
            p["x"], p["y"], p["text"], fontsize=p["fs"],
            fontweight="bold" if p["rank"] < 18 else "normal",
            color="#0F172A", ha="center", va="center", linespacing=0.96, zorder=7,
            path_effects=[pe.withStroke(linewidth=3.0, foreground="#FAFBFD", alpha=0.94)],
        )

    topic_lbl = _short_topic(meta.get("topic", "Research Corpus"), max_len=58)
    yr_lo, yr_hi = meta.get("year_range", [2015, 2026])
    eff_min = meta.get("effective_min_occurrences", meta.get("min_occurrences", 2))
    fig.text(0.025, 0.958, f"VOSviewer Keyword Co-Occurrence Network: {topic_lbl}", fontsize=16.6, fontweight="bold", color="#0F172A", va="top")
    fig.text(
        0.025, 0.922,
        f"Corpus ({yr_lo}–{yr_hi}, N = {meta.get('total_works', 0):,} works)  •  "
        f"{len(items)} terms (min. {eff_min} occurrences)  •  {len(links):,} links  •  "
        f"{len(clusters)} Louvain clusters (Modularity Q = {meta.get('modularity_q', 0.0):.3f})  •  Association Strength",
        fontsize=10.1, color="#475569", va="top",
    )

    occ_vals = [int(it["weights"]["Occurrences"]) for it in items]
    ax.text(
        0.992, 0.985,
        f"Node size = Occurrences ({min(occ_vals)}–{max(occ_vals)})   |   Link thickness = Co-occurrence strength",
        transform=ax.transAxes, ha="right", va="top", fontsize=8.5, color="#475569",
        bbox=dict(boxstyle="round,pad=0.35", facecolor="#FFFFFF", edgecolor="#E2E8F0", alpha=0.92), zorder=9,
    )

    leg_ax = fig.add_axes([0.022, 0.012, 0.956, 0.128], facecolor="#FFFFFF")
    leg_ax.set_xlim(0, 1)
    leg_ax.set_ylim(0, 1)
    leg_ax.set_xticks([])
    leg_ax.set_yticks([])
    for sp in leg_ax.spines.values():
        sp.set_edgecolor("#DCE3EE")
        sp.set_linewidth(0.9)

    leg_ax.text(0.012, 0.89, "THEMATIC CLUSTERS (LOUVAIN COMMUNITY DETECTION)", fontsize=8.4, fontweight="bold", color="#334155", va="center")
    shown_clusters = clusters[:6]
    n_cl = len(shown_clusters)
    n_cols = 3 if n_cl >= 5 else max(1, min(2, n_cl))
    n_rows = max(1, math.ceil(n_cl / n_cols))
    for idx_c, cl in enumerate(shown_clusters):
        col, row = idx_c % n_cols, idx_c // n_cols
        x0 = 0.014 + col * (0.975 / n_cols)
        y0 = (0.63 - row * 0.39) if n_rows >= 2 else 0.45
        leg_ax.scatter([x0 + 0.008], [y0 - 0.01], s=105, c=cl_colors.get(cl["cluster_id"], "#1F77B4"), edgecolors="#FFFFFF", linewidths=1.0, zorder=5)
        sn = cl["name"]
        max_chars_leg = 48 if n_cols == 3 else 68
        if len(sn) > max_chars_leg:
            sn = sn[: max_chars_leg - 2] + "…"
        leg_ax.text(x0 + 0.019, y0 + 0.045, f"C{cl['cluster_id']}: {sn}", fontsize=8.3, fontweight="bold", color="#0F172A", va="center")
        leg_ax.text(
            x0 + 0.019, y0 - 0.105,
            f"{cl['size']} terms  •  Avg. year {cl['avg_pub_year']:.1f}  •  Avg. cites {cl['avg_citations']:.1f}",
            fontsize=7.6, color="#64748B", va="center",
        )

    fig.savefig(out_path, dpi=dpi, facecolor=fig.get_facecolor())
    plt.close(fig)


# =============================================================================
# FIGURE 2: Temporal Overlay Map (Avg. Publication Year)
# =============================================================================

def render_overlay_year(
    items: list[dict[str, Any]],
    links: list[dict[str, Any]],
    emerging: list[dict[str, Any]],
    meta: dict[str, Any],
    out_path: Path,
    dpi: int,
) -> None:
    fig_w, fig_h = 16.5, 11.0
    fig = plt.figure(figsize=(fig_w, fig_h), facecolor="#FAFBFD")
    ax_rect = [0.022, 0.152, 0.956, 0.738]
    ax = fig.add_axes(ax_rect, facecolor="#FAFBFD")

    xlim, ylim = _compute_bounds(items)
    ax.set_xlim(*xlim)
    ax.set_ylim(*ylim)
    ax.set_xticks([])
    ax.set_yticks([])
    for sp in ax.spines.values():
        sp.set_edgecolor("#DCE3EE")
        sp.set_linewidth(1.0)

    ax_w_in, ax_h_in = fig_w * ax_rect[2], fig_h * ax_rect[3]
    areas, font_sizes, rx_list, ry_list = _compute_node_visuals(items, xlim, ylim, ax_w_in, ax_h_in)

    years = np.array([float(it["scores"]["Avg. pub. year"]) for it in items], dtype=float)
    vmin, vmax = float(np.percentile(years, 5)), float(np.percentile(years, 96))
    if vmax - vmin < 0.8:
        vmin, vmax = float(np.min(years)) - 0.3, float(np.max(years)) + 0.3
    norm = mcolors.Normalize(vmin=vmin, vmax=vmax, clip=True)
    cmap = _vos_overlay_cmap()

    def link_yr_col(u: dict, v: dict) -> tuple[float, float, float]:
        ym = 0.5 * (float(u["scores"]["Avg. pub. year"]) + float(v["scores"]["Avg. pub. year"]))
        r, g, b, _ = cmap(norm(ym))
        return (r, g, b)

    _draw_bezier_links(ax, items, links, link_yr_col, max_links=360, base_alpha_max=0.38)

    # Exact K-for-K match (K = min(6, len(emerging))) between amber rings, subtitle, and bottom box!
    top_em = emerging[:6]
    em_labels = {e["label"] for e in top_em}
    em_ids = {it["id"] for it in items if it["label"] in em_labels}
    k_em = len(em_ids)

    xs = [float(it["x"]) for it in items]
    ys = [float(it["y"]) for it in items]
    xspan, yspan = xlim[1] - xlim[0], ylim[1] - ylim[0]
    node_rgba = [cmap(norm(float(it["scores"]["Avg. pub. year"]))) for it in items]

    ax.scatter([x + 0.0025 * xspan for x in xs], [y - 0.003 * yspan for y in ys], s=[a * 1.06 for a in areas], c="#0F172A", alpha=0.10, linewidths=0, zorder=3)
    em_x = [float(it["x"]) for it in items if it["id"] in em_ids]
    em_y = [float(it["y"]) for it in items if it["id"] in em_ids]
    em_s = [areas[i] * 1.52 for i, it in enumerate(items) if it["id"] in em_ids]
    if em_x:
        ax.scatter(em_x, em_y, s=em_s, facecolors="none", edgecolors="#D97706", linewidths=2.2, alpha=0.92, zorder=3.8)
    ax.scatter(xs, ys, s=areas, c=node_rgba, edgecolors="#FFFFFF", linewidths=1.5, alpha=0.97, zorder=4)

    placements = _place_labels_collision_free(items, font_sizes, rx_list, ry_list, xlim, ylim, ax_w_in, ax_h_in)
    for p in placements:
        it = items[p["idx"]]
        is_em = it["id"] in em_ids
        dist = math.hypot(p["x"] - p["nx"], p["y"] - p["ny"])
        if dist > math.hypot(p["rx"], p["ry"]) + 0.032 * xspan:
            ax.plot([p["nx"], p["x"]], [p["ny"], p["y"]], color="#64748B", linewidth=0.65, alpha=0.42, zorder=5)
        ax.text(
            p["x"], p["y"], p["text"], fontsize=p["fs"],
            fontweight="bold" if (is_em or p["rank"] < 16) else "normal",
            color="#92400E" if is_em else "#0F172A",
            ha="center", va="center", linespacing=0.96, zorder=7,
            path_effects=[pe.withStroke(linewidth=3.0, foreground="#FAFBFD", alpha=0.95)],
        )

    yr_lo, yr_hi = meta.get("year_range", [2015, 2026])
    fig.text(0.025, 0.958, "VOSviewer Temporal Overlay Visualization: Emerging Research Frontiers (Avg. Pub. Year)", fontsize=16.8, fontweight="bold", color="#0F172A", va="top")
    fig.text(
        0.025, 0.922,
        f"Color encodes average publication year per keyword ({yr_lo}–{yr_hi})  •  "
        f"Deep blue = established core   →   Green/Yellow = emerging frontiers (amber rings = top {k_em} newest topics)",
        fontsize=10.1, color="#475569", va="top",
    )

    bar_bg = fig.add_axes([0.022, 0.012, 0.956, 0.124], facecolor="#FFFFFF")
    bar_bg.set_xlim(0, 1)
    bar_bg.set_ylim(0, 1)
    bar_bg.set_xticks([])
    bar_bg.set_yticks([])
    for sp in bar_bg.spines.values():
        sp.set_edgecolor("#DCE3EE")
        sp.set_linewidth(0.9)

    cax = fig.add_axes([0.048, 0.056, 0.35, 0.026])
    sm = plt.cm.ScalarMappable(cmap=cmap, norm=norm)
    sm.set_array([])
    cbar = fig.colorbar(sm, cax=cax, orientation="horizontal")
    cbar.outline.set_edgecolor("#CBD5E1")
    cbar.ax.tick_params(labelsize=8.6, colors="#334155")
    bar_bg.text(0.028, 0.84, "AVERAGE PUBLICATION YEAR SCALE", fontsize=8.4, fontweight="bold", color="#334155", va="center")

    bar_bg.text(0.445, 0.84, f"FASTEST-EMERGING RESEARCH FRONTS (TOP {k_em} BY AVG. PUB. YEAR)", fontsize=8.4, fontweight="bold", color="#92400E", va="center")
    for k, ef in enumerate(top_em):
        col, row = k % 2, k // 2
        lbl = ef["label"] if len(ef["label"]) <= 28 else ef["label"][:26] + "…"
        bar_bg.text(
            0.445 + col * 0.278, 0.61 - row * 0.22,
            f"• {lbl}  ({ef['avg_pub_year']:.1f}, n={ef['occurrences']})",
            fontsize=8.3, color="#1E293B", va="center",
        )

    fig.savefig(out_path, dpi=dpi, facecolor=fig.get_facecolor())
    plt.close(fig)


# =============================================================================
# FIGURE 3: Gaussian Kernel Density Heatmap
# =============================================================================

def render_density_map(
    items: list[dict[str, Any]],
    holes: list[dict[str, Any]],
    meta: dict[str, Any],
    out_path: Path,
    dpi: int,
) -> None:
    fig_w, fig_h = 16.5, 11.0
    bg_dark = "#07163B"
    fig = plt.figure(figsize=(fig_w, fig_h), facecolor=bg_dark)
    ax_rect = [0.022, 0.145, 0.956, 0.745]
    ax = fig.add_axes(ax_rect, facecolor=bg_dark)

    xlim, ylim = _compute_bounds(items)
    xspan, yspan = xlim[1] - xlim[0], ylim[1] - ylim[0]
    ax.set_xlim(*xlim)
    ax.set_ylim(*ylim)
    ax.set_xticks([])
    ax.set_yticks([])
    for sp in ax.spines.values():
        sp.set_edgecolor("#1E3A6E")
        sp.set_linewidth(1.1)

    ax_w_in, ax_h_in = fig_w * ax_rect[2], fig_h * ax_rect[3]
    areas, font_sizes, rx_list, ry_list = _compute_node_visuals(items, xlim, ylim, ax_w_in, ax_h_in)

    gx = np.linspace(xlim[0], xlim[1], 720)
    gy = np.linspace(ylim[0], ylim[1], 480)
    XX, YY = np.meshgrid(gx, gy)
    Z = np.zeros_like(XX)

    occs = np.array([float(it["weights"]["Occurrences"]) for it in items], dtype=float)
    tlss = np.array([float(it["weights"]["Total link strength"]) for it in items], dtype=float)
    weights = 0.28 + 0.72 * np.power(0.65 * (occs / (np.max(occs) or 1.0)) + 0.35 * (tlss / (np.max(tlss) or 1.0)), 0.72)

    sigma_x = 0.072 * xspan
    sigma_y = 0.088 * yspan
    inv_2sx2 = 1.0 / (2.0 * sigma_x * sigma_x)
    inv_2sy2 = 1.0 / (2.0 * sigma_y * sigma_y)

    for i, it in enumerate(items):
        Z += weights[i] * np.exp(-(((XX - float(it["x"])) ** 2) * inv_2sx2 + ((YY - float(it["y"])) ** 2) * inv_2sy2))

    z_max = float(np.percentile(Z, 99.6)) or 1.0
    Z_disp = np.power(np.clip(Z / z_max, 0.0, 1.0), 0.82)

    cmap = _vos_density_cmap()
    ax.imshow(Z_disp, extent=[xlim[0], xlim[1], ylim[0], ylim[1]], origin="lower", cmap=cmap, aspect="auto", interpolation="bilinear", zorder=1)
    ax.scatter([float(it["x"]) for it in items], [float(it["y"]) for it in items], s=[max(14.0, a * 0.045) for a in areas], c="#FFFFFF", alpha=0.45, edgecolors="#07163B", linewidths=0.5, zorder=3)

    placements = _place_labels_collision_free(items, font_sizes, rx_list, ry_list, xlim, ylim, ax_w_in, ax_h_in)
    for p in placements:
        ix = int(np.clip((p["x"] - xlim[0]) / xspan * (len(gx) - 1), 0, len(gx) - 1))
        iy = int(np.clip((p["y"] - ylim[0]) / yspan * (len(gy) - 1), 0, len(gy) - 1))
        lv = float(Z_disp[iy, ix])
        if lv >= 0.47:
            fg_col, st_col, st_w = "#0A1526", ("#F7F8A8" if lv >= 0.76 else "#C8EC98"), 2.5
        else:
            fg_col, st_col, st_w = "#F8FAFC", "#07163B", 3.0
        ax.text(
            p["x"], p["y"], p["text"], fontsize=p["fs"],
            fontweight="bold" if p["rank"] < 20 else "normal",
            color=fg_col, ha="center", va="center", linespacing=0.96, zorder=7,
            path_effects=[pe.withStroke(linewidth=st_w, foreground=st_col, alpha=0.88)],
        )

    fig.text(0.025, 0.958, "VOSviewer Item Density Visualization: Research Concentration & Structural Cold Zones", fontsize=16.8, fontweight="bold", color="#F8FAFC", va="top")
    fig.text(
        0.025, 0.922,
        f"Gaussian kernel density weighted by keyword occurrences & total link strength (N = {meta.get('total_works', 0):,} works)  •  "
        f"Yellow cores = dense hotspots   |   Dark-blue valleys = under-bridged cross-cluster white space",
        fontsize=10.0, color="#CBD5E1", va="top",
    )

    bar_ax = fig.add_axes([0.022, 0.014, 0.956, 0.114], facecolor="#0C2152")
    bar_ax.set_xlim(0, 1)
    bar_ax.set_ylim(0, 1)
    bar_ax.set_xticks([])
    bar_ax.set_yticks([])
    for sp in bar_ax.spines.values():
        sp.set_edgecolor("#1E3A6E")
        sp.set_linewidth(0.9)

    cax = fig.add_axes([0.044, 0.056, 0.30, 0.026])
    sm = plt.cm.ScalarMappable(cmap=cmap, norm=mcolors.Normalize(0, 1))
    sm.set_array([])
    cbar = fig.colorbar(sm, cax=cax, orientation="horizontal")
    cbar.set_ticks([0.06, 0.50, 0.94])
    cbar.set_ticklabels(["Sparse / White Space", "Moderate", "Hotspot Core"])
    cbar.ax.tick_params(labelsize=8.2, colors="#E2E8F0")
    cbar.outline.set_edgecolor("#33538A")
    bar_ax.text(0.024, 0.82, "KERNEL DENSITY INTENSITY SCALE", fontsize=8.2, fontweight="bold", color="#93C5FD", va="center")

    bar_ax.text(0.385, 0.82, "TOP UNDER-BRIDGED CROSS-CLUSTER STRUCTURAL HOLES", fontsize=8.2, fontweight="bold", color="#FDE047", va="center")
    for idx_h, sh in enumerate(holes[:4]):
        col, row = idx_h % 2, idx_h // 2
        ta = sh.get("term_a") or sh.get("law_term") or ""
        tb = sh.get("term_b") or sh.get("health_term") or ""
        ta_s = ta if len(ta) <= 23 else ta[:21] + "…"
        tb_s = tb if len(tb) <= 23 else tb[:21] + "…"
        txt = f"{idx_h+1}. {ta_s} × {tb_s} (obs={sh.get('observed_cooccurrences', 0)})"
        bar_ax.text(0.385 + col * 0.308, 0.52 - row * 0.28, txt, fontsize=7.75, color="#E2E8F0", va="center")

    fig.savefig(out_path, dpi=dpi, facecolor=bg_dark)
    plt.close(fig)


# =============================================================================
# FIGURE 4: 2-Panel Annual Growth & Strategic Research Opportunity Quadrant
# =============================================================================

def _extract_annual_and_cagr(
    cluster_data: dict[str, Any],
    summary_data: dict[str, Any] | None,
) -> tuple[list[dict[str, Any]], float | None, str | None]:
    """Extract annual publication series cleanly from cluster_analysis and/or corpus_summary."""
    annual = list(cluster_data.get("temporal_trends") or [])
    cagr_override: float | None = None
    cagr_label_override: str | None = None

    if summary_data and isinstance(summary_data, dict):
        # Support multiple structured summary shapes produced by `analyze`
        trends = (
            summary_data.get("publication_trend")
            or summary_data.get("publication_trends")
            or summary_data.get("trends")
            or summary_data
        )
        if isinstance(trends, dict):
            for k in ("cagr_pct", "cagr_full_years_pct", "cagr_2015_2025_pct", "cagr"):
                if isinstance(trends.get(k), (int, float)):
                    cagr_override = float(trends[k])
                    break
            if isinstance(trends.get("cagr_span"), str):
                cagr_label_override = trends["cagr_span"]
            elif isinstance(trends.get("cagr_years"), list) and len(trends["cagr_years"]) == 2:
                cagr_label_override = f"{trends['cagr_years'][0]}–{trends['cagr_years'][1]}"
            if not annual:
                by_yr = trends.get("by_year") or trends.get("annual") or []
                if isinstance(by_yr, list):
                    for row in by_yr:
                        if isinstance(row, dict) and "year" in row:
                            annual.append({
                                "year": int(row["year"]),
                                "publications": int(row.get("publications") or row.get("count") or 0),
                                "facets": row.get("facets") or {"primary": int(row.get("publications") or row.get("count") or 0)},
                            })
                elif isinstance(by_yr, dict):
                    for yk, cnt in sorted(by_yr.items()):
                        if str(yk).isdigit():
                            annual.append({"year": int(yk), "publications": int(cnt), "facets": {"primary": int(cnt)}})

    annual.sort(key=lambda r: int(r["year"]))
    return annual, cagr_override, cagr_label_override


def render_trend_and_gap_matrix(
    items: list[dict[str, Any]],
    cluster_data: dict[str, Any],
    summary_data: dict[str, Any] | None,
    meta: dict[str, Any],
    out_path: Path,
    dpi: int,
) -> None:
    annual, cagr_override, cagr_span_override = _extract_annual_and_cagr(cluster_data, summary_data)

    fig_w, fig_h = 17.5, 8.2
    fig = plt.figure(figsize=(fig_w, fig_h), facecolor="#FFFFFF")
    ax1 = fig.add_axes([0.055, 0.145, 0.405, 0.685], facecolor="#FAFBFD")
    ax2 = fig.add_axes([0.545, 0.145, 0.375, 0.685], facecolor="#FAFBFD")
    cax = fig.add_axes([0.935, 0.22, 0.014, 0.52])

    # -------------------------------------------------------------------------
    # PANEL A: Annual Growth Trajectory
    # -------------------------------------------------------------------------
    years = [int(r["year"]) for r in annual]
    pubs = [int(r["publications"]) for r in annual]
    x_pos = np.arange(len(years))

    facet_counts = Counter()
    for row in annual:
        for f, cnt in (row.get("facets") or {"primary": row["publications"]}).items():
            facet_counts[str(f)] += int(cnt)

    top_facets = [f for f, _ in facet_counts.most_common(6)]
    has_multi_facet = len(top_facets) > 1
    if len(facet_counts) > 6:
        top_facets.append("Other")

    palette = ["#1F77B4", "#D62728", "#2CA02C", "#D9A013", "#8E5EA2", "#17A2B8", "#94A3B8"]

    def pretty_facet(f: str) -> str:
        s = f.replace("_", " ").replace("-", " ").strip()
        return (s[:26].title() + "…") if len(s) > 26 else s.title()

    if years:
        if has_multi_facet:
            bottoms = np.zeros(len(years), dtype=float)
            for fi, fname in enumerate(top_facets):
                vals = []
                for row in annual:
                    fdict = row.get("facets") or {}
                    if fname == "Other":
                        v = sum(c for k, c in fdict.items() if k not in top_facets[:-1])
                    else:
                        v = fdict.get(fname, 0)
                    vals.append(v)
                arr = np.array(vals, dtype=float)
                ax1.bar(x_pos, arr, bottom=bottoms, width=0.68, color=palette[fi % len(palette)], edgecolor="#FFFFFF", linewidth=0.6, alpha=0.90, label=pretty_facet(fname), zorder=3)
                bottoms += arr
        else:
            ax1.bar(x_pos, pubs, width=0.66, color="#2563EB", edgecolor="#FFFFFF", linewidth=0.6, alpha=0.88, label="Annual Publications", zorder=3)

    max_pub = max(pubs) if pubs else 10
    has_ytd_last = len(years) >= 3 and (years[-1] >= 2026 or pubs[-1] < 0.72 * pubs[-2])

    ax1.set_xticks(x_pos)
    ax1.set_xticklabels([f"{y}*" if (i == len(years) - 1 and has_ytd_last) else str(y) for i, y in enumerate(years)], fontsize=8.8, color="#334155")
    ax1.set_ylabel("Annual Publications" + (" (by Facet)" if has_multi_facet else ""), fontsize=10.2, fontweight="bold", color="#1E293B")
    y1_top = max_pub * 1.44
    ax1.set_ylim(0, y1_top)
    ax1.grid(axis="y", linestyle="--", color="#E2E8F0", alpha=0.85, zorder=1)
    ax1.spines["top"].set_visible(False)

    ax1_r = ax1.twinx()
    cum_pubs = np.cumsum(pubs) if pubs else np.array([0])
    y2_top = float(max(cum_pubs) * 1.12) if max(cum_pubs) > 0 else 10.0
    if years:
        ax1_r.plot(x_pos, cum_pubs, color="#0F172A", linewidth=2.1, marker="o", markersize=4.5, markerfacecolor="#FFFFFF", markeredgewidth=1.7, label="Cumulative Corpus", zorder=5)
    ax1_r.set_ylabel("Cumulative Publications", fontsize=9.8, fontweight="bold", color="#0F172A")
    ax1_r.set_ylim(0, y2_top)
    ax1_r.spines["top"].set_visible(False)
    ax1_r.tick_params(axis="y", labelsize=8.8, colors="#334155")

    # Bar totals on top-most axis with automatic collision avoidance against cumulative markers
    for xi, (yr, tot) in enumerate(zip(years, pubs)):
        bar_y_r = (tot / y1_top) * y2_top
        cum_y_r = float(cum_pubs[xi])
        y_txt = bar_y_r + y2_top * 0.015
        if abs(y_txt - cum_y_r) < y2_top * 0.055:
            y_txt = max(bar_y_r + y2_top * 0.015, cum_y_r + y2_top * 0.042)
        ax1_r.text(
            xi, y_txt, str(tot), ha="center", va="bottom", fontsize=8.1, fontweight="bold", color="#1E293B", zorder=12,
            path_effects=[pe.withStroke(linewidth=3.0, foreground="#FAFBFD", alpha=0.96)],
        )

    full_rows = annual[:-1] if has_ytd_last else annual
    if len(full_rows) >= 2 and full_rows[0]["publications"] > 0:
        span_y = max(1, full_rows[-1]["year"] - full_rows[0]["year"])
        cagr_calc = ((full_rows[-1]["publications"] / full_rows[0]["publications"]) ** (1.0 / span_y) - 1.0) * 100.0
        cagr_val = cagr_override if cagr_override is not None else cagr_calc
        span_lbl = cagr_span_override or f"{full_rows[0]['year']}–{full_rows[-1]['year']}"
        rec_cut = years[-1] - 3
        rec_share = sum(r["publications"] for r in annual if r["year"] >= rec_cut) / max(1, sum(pubs)) * 100.0
        ytd_line = f"\n{years[-1]}* YTD: {pubs[-1]} works" if has_ytd_last else ""
        badge = f"CAGR ({span_lbl}): {cagr_val:+.1f}%/yr\n{rec_cut}–{years[-1]} Share: {rec_share:.1f}%{ytd_line}"
        ax1.text(
            0.025, 0.96, badge, transform=ax1.transAxes, ha="left", va="top", fontsize=8.5, fontweight="bold", color="#0F172A",
            bbox=dict(boxstyle="round,pad=0.4", facecolor="#FFFFFF", edgecolor="#CBD5E1", alpha=0.95), zorder=8,
        )

    ax1.set_title("A. Annual Research Growth & Corpus Trajectory", fontsize=12.3, fontweight="bold", color="#0F172A", loc="left", pad=12)
    h1, l1 = ax1.get_legend_handles_labels()
    h2, l2 = ax1_r.get_legend_handles_labels()
    ax1.legend(h1 + h2, l1 + l2, loc="upper center", bbox_to_anchor=(0.5, -0.10), ncol=3 if has_multi_facet else 2, frameon=False, fontsize=8.0, columnspacing=0.9)

    # -------------------------------------------------------------------------
    # PANEL B: Strategic Research Opportunity Quadrant (Physically-Calibrated Zero-Overlap)
    # -------------------------------------------------------------------------
    occs = np.array([float(it["weights"]["Occurrences"]) for it in items], dtype=float)
    norm_c = np.array([float(it["scores"]["Avg. norm. citations"]) for it in items], dtype=float)
    yrs_it = np.array([float(it["scores"]["Avg. pub. year"]) for it in items], dtype=float)
    tlss = np.array([float(it["weights"]["Total link strength"]) for it in items], dtype=float)

    y_cap = max(1.8, float(np.percentile(norm_c, 98)) * 1.15)
    norm_c_plot = np.clip(norm_c, 0.0, y_cap)
    med_x = float(np.median(occs))
    med_y = float(np.median(norm_c_plot))

    x_lo = max(0.8, float(np.min(occs)) * 0.72)
    x_hi = float(np.max(occs)) * 1.38
    # Reserve proportional bottom clearance (~14% of y_cap) so low-citation markers never collide with bottom quadrant labels!
    y_lo = float(np.min(norm_c_plot)) - max(0.34, 0.145 * y_cap)
    y_hi = y_cap * 1.12

    ax2.set_xscale("log")
    ax2.set_xlim(x_lo, x_hi)
    ax2.set_ylim(y_lo, y_hi)
    # Hide negative y-axis tick labels while preserving clean bottom visual padding
    ax2.yaxis.set_major_formatter(plt.FuncFormatter(lambda v, _: "" if v < -1e-6 else f"{v:g}"))
    ax2.add_patch(Rectangle((x_lo, med_y), med_x - x_lo, y_hi - med_y, facecolor="#FEF9C3", alpha=0.42, edgecolor="none", zorder=0))
    ax2.axvline(med_x, color="#64748B", linestyle="--", linewidth=1.1, alpha=0.72, zorder=2)
    ax2.axhline(med_y, color="#64748B", linestyle="--", linewidth=1.1, alpha=0.72, zorder=2)

    yv_min, yv_max = float(np.percentile(yrs_it, 5)), float(np.percentile(yrs_it, 96))
    if yv_max - yv_min < 0.8:
        yv_min, yv_max = float(np.min(yrs_it)) - 0.3, float(np.max(yrs_it)) + 0.3
    ynorm = mcolors.Normalize(vmin=yv_min, vmax=yv_max, clip=True)
    ycmap = _vos_overlay_cmap()
    tls_max = float(np.max(tlss)) or 1.0

    ax2.scatter(
        occs, norm_c_plot,
        s=[55.0 + 290.0 * math.sqrt(tlss[i] / tls_max) for i in range(len(items))],
        c=[ycmap(ynorm(yrs_it[i])) for i in range(len(items))],
        edgecolors="#0F172A", linewidths=0.85, alpha=0.90, zorder=4,
    )

    q_style = dict(fontsize=8.1, fontweight="bold", alpha=0.88, zorder=3)
    ax2.text(0.025, 0.97, "BLUE OCEAN FRONTIER\nLow Volume • High Impact", transform=ax2.transAxes, ha="left", va="top", color="#92400E", **q_style)
    ax2.text(0.975, 0.97, "CORE HIGH-IMPACT\nHigh Volume • High Impact", transform=ax2.transAxes, ha="right", va="top", color="#1E3A8A", **q_style)
    ax2.text(0.025, 0.03, "EMERGING / NICHE SEEDS\nLow Volume • Lower Impact", transform=ax2.transAxes, ha="left", va="bottom", color="#475569", **q_style)
    ax2.text(0.975, 0.03, "MATURE / SATURATED CORE\nHigh Volume • Lower Marginal Impact", transform=ax2.transAxes, ha="right", va="bottom", color="#64748B", **q_style)

    # Select up to 15 strategic flagship terms across all 4 quadrants automatically
    q_buckets: dict[str, list[int]] = {"bo": [], "core": [], "em": [], "sat": []}
    for i in range(len(items)):
        if occs[i] <= med_x and norm_c_plot[i] >= med_y:
            q_buckets["bo"].append(i)
        elif occs[i] > med_x and norm_c_plot[i] >= med_y:
            q_buckets["core"].append(i)
        elif occs[i] <= med_x and norm_c_plot[i] < med_y:
            q_buckets["em"].append(i)
        else:
            q_buckets["sat"].append(i)

    q_buckets["bo"].sort(key=lambda i: -(norm_c_plot[i] * 0.6 + (yrs_it[i] - yv_min) * 0.4))
    q_buckets["core"].sort(key=lambda i: -(norm_c_plot[i] * 30.0 + (yrs_it[i] - yv_min) * 25.0 + occs[i] * 0.2))
    q_buckets["em"].sort(key=lambda i: -yrs_it[i])
    q_buckets["sat"].sort(key=lambda i: -occs[i])

    bo_set = set(q_buckets["bo"][:6])
    chosen_idxs: list[int] = []
    for cand in (q_buckets["bo"][:6] + q_buckets["core"][:4] + q_buckets["em"][:2] + q_buckets["sat"][:3]):
        if cand not in chosen_idxs and len(chosen_idxs) < 15:
            chosen_idxs.append(cand)

    lx_min, lx_max = math.log10(x_lo), math.log10(x_hi)
    ax2_w_pts, ax2_h_pts = (fig_w * 0.375) * 72.0, (fig_h * 0.685) * 72.0
    med_y_u = (med_y - y_lo) / max(1e-6, y_hi - y_lo)

    marker_boxes = []
    for i in range(len(items)):
        mx_u = (math.log10(occs[i]) - lx_min) / max(1e-6, lx_max - lx_min)
        my_u = (norm_c_plot[i] - y_lo) / max(1e-6, y_hi - y_lo)
        r_pts = math.sqrt((55.0 + 290.0 * math.sqrt(tlss[i] / tls_max)) / math.pi) + 6.5
        rx_u, ry_u = r_pts / ax2_w_pts, r_pts / ax2_h_pts
        marker_boxes.append((mx_u - rx_u, my_u - ry_u, mx_u + rx_u, my_u + ry_u))

    quad_boxes = [
        (0.00, 0.88, 0.36, 1.00), (0.62, 0.88, 1.00, 1.00),
        (0.00, 0.00, 0.37, 0.11), (0.58, 0.00, 1.00, 0.11),
    ]

    def _ov(b1: tuple[float, float, float, float], b2: tuple[float, float, float, float]) -> float:
        return max(0.0, min(b1[2], b2[2]) - max(b1[0], b2[0])) * max(0.0, min(b1[3], b2[3]) - max(b1[1], b2[1]))

    def _cross(a1: tuple[float, float], a2: tuple[float, float], b1: tuple[float, float], b2: tuple[float, float]) -> bool:
        def ccw(p: tuple[float, float], q: tuple[float, float], r: tuple[float, float]) -> bool:
            return (r[1] - p[1]) * (q[0] - p[0]) > (q[1] - p[1]) * (r[0] - p[0])
        return ccw(a1, b1, b2) != ccw(a2, b1, b2) and ccw(a1, a2, b1) != ccw(a1, a2, b2)

    grid_xs = np.linspace(0.03, 0.97, 48)
    grid_ys = np.linspace(0.125, 0.875, 48)
    placed_q: list[tuple[float, float, float, float]] = []
    placed_segs: list[tuple[tuple[float, float], tuple[float, float]]] = []
    chosen_idxs.sort(key=lambda idx: (-norm_c_plot[idx], occs[idx]))

    for idx in chosen_idxs:
        nx_u = (math.log10(occs[idx]) - lx_min) / max(1e-6, lx_max - lx_min)
        ny_u = (norm_c_plot[idx] - y_lo) / max(1e-6, y_hi - y_lo)
        lbl = _wrap_label(items[idx]["label"], max_line=17)
        n_lines = lbl.count("\n") + 1
        max_len = max(len(ln) for ln in lbl.split("\n"))
        bw = max_len * 0.0098 + 0.020
        bh = n_lines * 0.026 + 0.018

        best_xy: tuple[float, float] | None = None
        best_c = 1e18

        for gx in grid_xs:
            if abs(gx - nx_u) > 0.24 or gx - 0.5 * bw < 0.012 or gx + 0.5 * bw > 0.988:
                continue
            for gy in grid_ys:
                if abs(gy - ny_u) > 0.22 or gy - 0.5 * bh < 0.112 or gy + 0.5 * bh > 0.885:
                    continue
                dist = math.hypot(gx - nx_u, gy - ny_u)
                if dist > 0.23 or dist < 0.028:
                    continue
                box = (gx - 0.5 * bw, gy - 0.5 * bh, gx + 0.5 * bw, gy + 0.5 * bh)
                if any(_ov(box, pb) > 0 for pb in placed_q):
                    continue
                if any(_ov(box, mb) > 0 for mb in marker_boxes):
                    continue
                if any(_ov(box, qb) > 0 for qb in quad_boxes):
                    continue
                pen = dist * 5.0
                for sa, sb in placed_segs:
                    if _cross((nx_u, ny_u), (gx, gy), sa, sb):
                        pen += 4.5
                if box[1] < med_y_u < box[3]:
                    pen += 0.5
                if pen < best_c:
                    best_c = pen
                    best_xy = (float(gx), float(gy))

        if best_xy is None:
            best_xy = (nx_u, min(0.86, ny_u + 0.07))
            for gx in grid_xs[::2]:
                if abs(gx - nx_u) > 0.26 or gx - 0.5 * bw < 0.012 or gx + 0.5 * bw > 0.988:
                    continue
                for gy in grid_ys[::2]:
                    if abs(gy - ny_u) > 0.24 or gy - 0.5 * bh < 0.112 or gy + 0.5 * bh > 0.885:
                        continue
                    box = (gx - 0.5 * bw, gy - 0.5 * bh, gx + 0.5 * bw, gy + 0.5 * bh)
                    pen = math.hypot(gx - nx_u, gy - ny_u) * 4.0
                    pen += sum(1200.0 * _ov(box, pb) + 30.0 for pb in placed_q if _ov(box, pb) > 0)
                    pen += sum(600.0 * _ov(box, mb) + 12.0 for mb in marker_boxes if _ov(box, mb) > 0)
                    pen += sum(800.0 * _ov(box, qb) + 20.0 for qb in quad_boxes if _ov(box, qb) > 0)
                    if pen < best_c:
                        best_c = pen
                        best_xy = (float(gx), float(gy))

        bx, by = best_xy
        placed_q.append((bx - 0.5 * bw, by - 0.5 * bh, bx + 0.5 * bw, by + 0.5 * bh))
        placed_segs.append(((nx_u, ny_u), (bx, by)))
        tx_data = 10 ** (lx_min + bx * (lx_max - lx_min))
        ty_data = y_lo + by * (y_hi - y_lo)
        ax2.annotate(
            lbl, xy=(occs[idx], norm_c_plot[idx]), xytext=(tx_data, ty_data),
            fontsize=7.6, fontweight="bold" if idx in bo_set else "normal",
            color="#0F172A", ha="center", va="center", linespacing=0.94,
            arrowprops=dict(arrowstyle="-", color="#64748B", lw=0.85, alpha=0.82, shrinkA=3, shrinkB=5),
            zorder=8, path_effects=[pe.withStroke(linewidth=2.8, foreground="#FFFFFF", alpha=0.95)],
        )

    ax2.set_xlabel("Research Volume (Keyword Occurrences, log scale)", fontsize=10.2, fontweight="bold", color="#1E293B")
    ax2.set_ylabel("Citation Impact (Avg. Normalized Citations)", fontsize=10.2, fontweight="bold", color="#1E293B")
    ax2.grid(True, which="major", linestyle="--", color="#E2E8F0", alpha=0.75, zorder=1)
    ax2.spines["top"].set_visible(False)
    ax2.spines["right"].set_visible(False)
    ax2.set_title("B. Strategic Research Opportunity Quadrant", fontsize=12.3, fontweight="bold", color="#0F172A", loc="left", pad=12)

    sm2 = plt.cm.ScalarMappable(cmap=ycmap, norm=ynorm)
    sm2.set_array([])
    cb2 = fig.colorbar(sm2, cax=cax)
    cb2.set_label("Avg. Publication Year", fontsize=9.2, fontweight="bold", color="#334155")
    cb2.ax.tick_params(labelsize=8.4, colors="#334155")
    cb2.outline.set_edgecolor("#CBD5E1")

    topic_lbl = _short_topic(meta.get("topic", "Research Corpus"), max_len=56)
    yr_lo, yr_hi = meta.get("year_range", [2015, 2026])
    ytd_note = f"; *{years[-1]} YTD indexing" if (years and has_ytd_last) else ""
    fig.text(0.055, 0.955, f"Scientometric Growth Trajectory & Strategic Opportunity Matrix: {topic_lbl}", fontsize=15.8, fontweight="bold", color="#0F172A", va="top")
    fig.text(
        0.055, 0.912,
        f"Corpus ({yr_lo}–{yr_hi}, N = {meta.get('total_works', 0):,} works{ytd_note})  •  "
        f"Bubble size = Total link strength; Color = Recency (Avg. Pub. Year)",
        fontsize=9.7, color="#475569", va="top",
    )

    fig.savefig(out_path, dpi=dpi, facecolor="#FFFFFF")
    plt.close(fig)


# =============================================================================
# CLI Entry Point
# =============================================================================

def main() -> int:
    parser = argparse.ArgumentParser(
        description="Render 4 publication-grade 300-DPI VOSviewer & scientometric PNG figures."
    )
    parser.add_argument("--vosviewer-json", required=True, help="Path to vosviewer_network.json")
    parser.add_argument("--cluster-analysis", required=True, help="Path to cluster_analysis.json")
    parser.add_argument("--corpus-summary", default=None, help="Optional path to corpus_summary.json")
    parser.add_argument("--output-dir", required=True, help="Output directory for PNG figures")
    parser.add_argument("--dpi", type=int, default=300, help="Output figure resolution in DPI (default: 300)")
    args = parser.parse_args()

    if not _DEPS_OK:
        print(
            f"ADVISORY [render_figures]: Optional plotting dependency missing ({_MISSING_ERR}). "
            f"Skipping static PNG rendering; all stdlib VOSviewer exports (.json/.txt/.csv/.ris) "
            f"and offline interactive_vosviewer.html remain intact. "
            f"To render PNGs, run via: uv run {Path(__file__).name} ...",
            file=sys.stderr,
        )
        return 0

    try:
        vos_path = Path(args.vosviewer_json)
        cl_path = Path(args.cluster_analysis)
        if not vos_path.exists():
            print(f"ERROR [render_figures]: File not found: {vos_path}", file=sys.stderr)
            return 1
        if not cl_path.exists():
            print(f"ERROR [render_figures]: File not found: {cl_path}", file=sys.stderr)
            return 1

        vos_data = json.loads(vos_path.read_text(encoding="utf-8"))
        cl_data = json.loads(cl_path.read_text(encoding="utf-8"))
        summary_data = None
        if args.corpus_summary:
            sp = Path(args.corpus_summary)
            if sp.exists():
                summary_data = json.loads(sp.read_text(encoding="utf-8"))

        items = (vos_data.get("network") or {}).get("items") or []
        links = (vos_data.get("network") or {}).get("links") or []
        if not items:
            print("ERROR [render_figures]: vosviewer_network.json contains 0 items.", file=sys.stderr)
            return 1

        clusters = cl_data.get("clusters") or []
        emerging = cl_data.get("emerging_frontiers") or []
        holes = cl_data.get("structural_holes") or []
        meta = cl_data.get("metadata") or {}

        out_dir = Path(args.output_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        _setup_rcparams(args.dpi)

        p1 = out_dir / "vos_network_clusters.png"
        p2 = out_dir / "vos_overlay_year.png"
        p3 = out_dir / "vos_density_map.png"
        p4 = out_dir / "trend_and_gap_matrix.png"

        render_network_clusters(items, links, clusters, meta, p1, args.dpi)
        render_overlay_year(items, links, emerging, meta, p2, args.dpi)
        render_density_map(items, holes, meta, p3, args.dpi)
        render_trend_and_gap_matrix(items, cl_data, summary_data, meta, p4, args.dpi)

        print(f"[render_figures] Rendered 4 figures at {args.dpi} DPI -> {out_dir}")
        for p in (p1, p2, p3, p4):
            print(f"  - {p.name} ({p.stat().st_size // 1024} KB)")
        return 0
    except Exception as exc:
        print(f"ERROR [render_figures]: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
