# -*- coding: utf-8 -*-
"""离线示意地图：world-atlas countries-110m (Natural Earth, public domain) + Matplotlib。
仅用于教学示意（经纬网、海陆轮廓、国家/地区着色、标注点线）；涉及中国标准行政边界/审图号的专题图不在此擅自绘制。"""
from __future__ import annotations

import json
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon as MplPolygon
from matplotlib.collections import PatchCollection

from fk_browser import HERE

DATA = HERE / "vendor" / "map" / "countries-110m.json"


def _load_countries():
    data = json.loads(DATA.read_text(encoding="utf-8"))
    tr = data.get("transform")
    arcs_raw = data["arcs"]
    cache = {}

    def arc(i):
        if i in cache:
            return cache[i]
        rev = i < 0
        j = ~i if rev else i
        x = y = 0
        pts = []
        for dx, dy in arcs_raw[j]:
            x += dx; y += dy
            if tr:
                pts.append((x * tr["scale"][0] + tr["translate"][0], y * tr["scale"][1] + tr["translate"][1]))
            else:
                pts.append((x, y))
        if rev:
            pts.reverse()
        cache[i] = pts
        return pts

    def ring(indices):
        pts = []
        for k in indices:
            seg = arc(k)
            if pts and seg and pts[-1] == seg[0]:
                pts.extend(seg[1:])
            else:
                pts.extend(seg)
        return pts

    out = []
    for g in data["objects"]["countries"]["geometries"]:
        name = g.get("properties", {}).get("name", "")
        geoms = []
        typ = g.get("type")
        if typ == "Polygon":
            for r in g["arcs"]:
                geoms.append(ring(r))
        elif typ == "MultiPolygon":
            for poly in g["arcs"]:
                for r in poly:
                    geoms.append(ring(r))
        out.append({"name": name, "rings": geoms})
    return out


def render_map(spec: dict, out_png: str | Path, dpi: int = 220) -> Path:
    plt.rcParams.update({
        "font.sans-serif": ["Microsoft YaHei", "SimHei", "Noto Sans CJK SC", "DejaVu Sans"],
        "font.family": "sans-serif", "axes.unicode_minus": False,
    })
    countries = _load_countries()
    highlight = set(spec.get("highlight") or [])
    color_map = spec.get("color_map") or {}
    land = spec.get("land", "#e8e2d2")
    hl_color = spec.get("highlight_color", "#C25B3F")
    border = spec.get("border", "#9ca3af")
    ocean = spec.get("ocean", "#eef4f6")
    figsize = spec.get("figsize") or [8.6, 5.2]
    fig, ax = plt.subplots(figsize=figsize, dpi=dpi)
    fig.patch.set_facecolor(ocean); ax.set_facecolor(ocean)
    for c in countries:
        face = land
        if c["name"] in highlight:
            face = color_map.get(c["name"], hl_color)
        elif c["name"] in color_map:
            face = color_map[c["name"]]
        edge = border
        for r in c["rings"]:
            if len(r) >= 3:
                ax.add_patch(MplPolygon(r, closed=True, facecolor=face, edgecolor=edge, linewidth=0.55))
    for p in spec.get("points") or []:
        lon = float(p["lon"]); lat = float(p["lat"])
        pc = p.get("color", "#B23A2E")
        ax.plot(lon, lat, marker="o", color=pc, markersize=float(p.get("size", 6)), zorder=6)
        if p.get("label"):
            dx = float(p.get("dx", 3)); dy = float(p.get("dy", 3))
            ax.annotate(str(p["label"]), (lon, lat), xytext=(dx, dy), textcoords="offset points",
                        fontsize=float(p.get("font_size", 10.5)), color="#111827", zorder=7,
                        bbox=dict(boxstyle="round,pad=0.15", fc="white", ec="none", alpha=0.65))
    for ln in spec.get("lines") or []:
        ax.plot([float(q["lon"]) for q in ln["points"]], [float(q["lat"]) for q in ln["points"]],
                color=ln.get("color", "#1F5663"), linewidth=float(ln.get("lw", 1.8)), linestyle=ln.get("style", "-"), zorder=5)
    if spec.get("xlim"):
        ax.set_xlim(spec["xlim"])
    if spec.get("ylim"):
        ax.set_ylim(spec["ylim"])
    if spec.get("show_graticule", True):
        from matplotlib.ticker import MultipleLocator
        import numpy as np
        step = float(spec.get("grid_step", 30))
        ax.xaxis.set_major_locator(MultipleLocator(step)); ax.yaxis.set_major_locator(MultipleLocator(step))
        ax.grid(color="#9ca3af", linewidth=0.5, alpha=0.45)
        ax.set_xlabel("经度 (°)"); ax.set_ylabel("纬度 (°)")
    else:
        ax.set_xticks([]); ax.set_yticks([])
    ax.set_aspect("equal", adjustable="box")
    if spec.get("title"):
        ax.set_title(str(spec["title"]), fontsize=float(spec.get("title_size", 15)), pad=10)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.tick_params(labelsize=9)
    src = spec.get("source_text", "地图数据：Natural Earth 1:110m（教学示意）")
    fig.text(0.01, 0.008, src, fontsize=7.5, color="#6b7280")
    fig.tight_layout(rect=(0, 0.02, 1, 1))
    out = Path(out_png); out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=dpi, facecolor=ocean, bbox_inches="tight")
    plt.close(fig)
    return out
