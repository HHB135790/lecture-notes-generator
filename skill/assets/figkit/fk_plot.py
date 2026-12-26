# -*- coding: utf-8 -*-
"""Matplotlib 函数图 / 统计图 / 几何示意图：JSON spec → 白底高清 PNG。"""
from __future__ import annotations

import json
import math
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
import numpy as np

PALETTE = ["#1F5663", "#C25B3F", "#3A7A5A", "#7A5EA7", "#B8862B", "#3D6FA3", "#8A4B66", "#4C7A74"]


def _setup():
    plt.rcParams.update({
        "font.sans-serif": ["Microsoft YaHei", "SimHei", "Noto Sans CJK SC", "DejaVu Sans"],
        "font.family": "sans-serif",
        "axes.unicode_minus": False,
        "figure.facecolor": "white",
        "axes.facecolor": "white",
        "axes.edgecolor": "#374151",
        "axes.labelcolor": "#111827",
        "xtick.color": "#374151",
        "ytick.color": "#374151",
        "axes.grid": True,
        "grid.color": "#d1d5db",
        "grid.linewidth": 0.7,
        "grid.alpha": 0.55,
        "savefig.facecolor": "white",
    })


def render_plot(spec: dict, out_png: str | Path, dpi: int = 220) -> Path:
    _setup()
    series = spec.get("series") or []
    if not series:
        raise ValueError("plot spec 需要至少一条 series")
    figsize = spec.get("figsize") or [7.8, 4.6]
    fig, ax = plt.subplots(figsize=figsize, dpi=dpi)
    fn_names = {k: getattr(np, k) for k in ("sin", "cos", "tan", "exp", "log", "log10", "sqrt", "abs", "arctan", "arcsin", "arccos", "sinh", "cosh", "tanh", "pi", "e")}
    x_categories = None
    for i, s in enumerate(series):
        typ = s.get("type", "function")
        color = s.get("color") or PALETTE[i % len(PALETTE)]
        label = s.get("label")
        if typ == "function":
            a = float(s.get("from", -5)); b = float(s.get("to", 5)); n = int(s.get("samples", 500))
            if s.get("domain"):
                a, b = map(float, s["domain"])
            xs = np.linspace(a, b, n)
            env = dict(fn_names); env.update({"x": xs, "np": np})
            if "expr" not in s:
                raise ValueError("function series 需要 expr，例如 \"x**2 - 2*x\"")
            ys = eval(str(s["expr"]), {"__builtins__": {}}, env)
            ys = np.asarray(ys, dtype=float) * np.ones_like(xs)
            ax.plot(xs, ys, color=color, linewidth=float(s.get("lw", 2.2)), label=label)
        elif typ == "line":
            ax.plot(s["x"], s["y"], color=color, linewidth=float(s.get("lw", 2.0)), linestyle=s.get("linestyle", "-"),
                    marker=s.get("marker"), markersize=float(s.get("markersize", 5)), label=label)
        elif typ == "scatter":
            ax.scatter(s["x"], s["y"], color=color, s=float(s.get("size", 34)), label=label, zorder=3)
        elif typ == "bar":
            xs = list(s["x"]); ys = list(s["y"])
            if all(isinstance(v, str) for v in xs):
                if x_categories is None:
                    x_categories = xs
                pos = np.arange(len(xs))
            else:
                pos = np.array(xs, dtype=float)
            ax.bar(pos, ys, color=color, width=float(s.get("width", 0.55)), alpha=float(s.get("alpha", 0.9)), label=label, edgecolor="white")
            if x_categories is not None and len(x_categories) == len(pos):
                ax.set_xticks(np.arange(len(x_categories))); ax.set_xticklabels(x_categories)
        elif typ == "hline":
            ax.axhline(float(s["y"]), color=color, linestyle=s.get("linestyle", "--"), linewidth=float(s.get("lw", 1.5)), label=label)
        elif typ == "vline":
            ax.axvline(float(s["x"]), color=color, linestyle=s.get("linestyle", "--"), linewidth=float(s.get("lw", 1.5)), label=label)
        elif typ == "fill_between":
            xs = s["x"]; ax.fill_between(xs, s["y1"], s.get("y2", 0), color=color, alpha=float(s.get("alpha", 0.15)), label=label)
        elif typ == "polygon":
            pts = s["points"]
            ax.add_patch(plt.Polygon(pts, closed=True, fill=bool(s.get("fill", True)), facecolor=color if s.get("fill", True) else "none", edgecolor=s.get("edgecolor", "#111827"), linewidth=float(s.get("lw", 1.8)), alpha=float(s.get("alpha", 0.25)), label=label))
        else:
            raise ValueError("未知 series.type: %r" % typ)
    if spec.get("title"):
        ax.set_title(str(spec["title"]), fontsize=float(spec.get("title_size", 15)), pad=12)
    if spec.get("xlabel"):
        ax.set_xlabel(str(spec["xlabel"]), fontsize=float(spec.get("label_size", 12)))
    if spec.get("ylabel"):
        ax.set_ylabel(str(spec["ylabel"]), fontsize=float(spec.get("label_size", 12)))
    if spec.get("xlim"):
        ax.set_xlim(spec["xlim"])
    if spec.get("ylim"):
        ax.set_ylim(spec["ylim"])
    if spec.get("grid") is False:
        ax.grid(False)
    if spec.get("legend") or any(s.get("label") for s in series):
        ax.legend(frameon=bool(spec.get("legend_frame", False)), fontsize=float(spec.get("legend_size", 10.5)))
    if spec.get("axhline0", False):
        ax.axhline(0, color="#6b7280", linewidth=0.9)
    if spec.get("axvline0", False):
        ax.axvline(0, color="#6b7280", linewidth=0.9)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.tick_params(labelsize=float(spec.get("tick_size", 10.5)))
    fig.tight_layout()
    out = Path(out_png); out.parent.mkdir(parents=True, exist_ok=True)
    fig.savefig(out, dpi=dpi, bbox_inches="tight", facecolor="white")
    plt.close(fig)
    return out
