# -*- coding: utf-8 -*-
"""工程/物理起步模板：受力图（斜面）、杠杆示意、简单三视图。JSON spec → PNG。
CLI: python figkit.py mech SPEC.json OUT.png
kind: incline | lever | threeview
"""
from __future__ import annotations

import math
from pathlib import Path

import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon, Rectangle, Arc, FancyArrowPatch


def _setup():
    plt.rcParams.update({
        "font.sans-serif": ["Microsoft YaHei", "SimHei", "DejaVu Sans"], "font.family": "sans-serif",
        "axes.unicode_minus": False, "figure.facecolor": "white", "axes.facecolor": "white",
    })


def _arrow(ax, p, q, color="#1f2937", lw=1.9, style="-|>", ls="-"):
    ax.add_patch(FancyArrowPatch(p, q, arrowstyle=style, mutation_scale=14, color=color, lw=lw, linestyle=ls, shrinkA=0, shrinkB=0, zorder=5))


def _incline(spec, out, dpi):
    fig, ax = plt.subplots(figsize=(7.6, 4.8), dpi=dpi)
    angle = math.radians(float(spec.get("angle_deg", 30)))
    L = float(spec.get("length", 4.2))
    bx, by = L * math.cos(angle), L * math.sin(angle)
    ax.add_patch(Polygon([(0, 0), (bx, 0), (bx, by)], closed=True, facecolor="#e9eff1", edgecolor="#374151", lw=1.6))
    ax.plot([0, bx], [0, by], color="#111827", lw=2.0)
    ax.add_patch(Arc((0, 0), 1.35, 1.35, theta1=0, theta2=math.degrees(angle), color="#374151", lw=1.4))
    ax.text(0.85, 0.15, f"{math.degrees(angle):g}°", fontsize=13)
    # block
    u = (math.cos(angle), math.sin(angle)); n = (-math.sin(angle), math.cos(angle))
    s = float(spec.get("block_pos", 0.55)) * L
    hw, hh = float(spec.get("block_w", 0.5)), float(spec.get("block_h", 0.3))
    base = (s * math.cos(angle), s * math.sin(angle))
    center = (base[0] + n[0] * hh, base[1] + n[1] * hh)
    corners = [(center[0] + a * u[0] * hw + b * n[0] * hh, center[1] + a * u[1] * hw + b * n[1] * hh) for a, b in [(-1, -1), (1, -1), (1, 1), (-1, 1)]]
    ax.add_patch(Polygon(corners, closed=True, facecolor="#f9d9b8", edgecolor="#8a4b24", lw=1.8, zorder=4))
    ax.text(center[0], center[1], str(spec.get("mass", "m")), ha="center", va="center", fontsize=13, zorder=6)
    # forces
    G = float(spec.get("gravity_len", 1.05))
    ax_g = (center[0], center[1] - G)
    _arrow(ax, center, ax_g, "#b23a2e"); ax.text(ax_g[0] + 0.08, ax_g[1] - 0.08, str(spec.get("gravity_label", "G = mg")), color="#b23a2e", fontsize=12.5)
    if spec.get("show_normal", True):
        q = (center[0] + n[0] * 1.05, center[1] + n[1] * 1.05)
        _arrow(ax, center, q, "#1f5663"); ax.text(q[0] + 0.05, q[1] + 0.06, str(spec.get("normal_label", "N")), color="#1f5663", fontsize=12.5)
    if spec.get("show_friction", False):
        fsign = -1.0 if spec.get("friction_dir", "up") == "down" else 1.0
        q = (center[0] + fsign * u[0] * 1.0, center[1] + fsign * u[1] * 1.0)
        _arrow(ax, center, q, "#3a7a5a")
        ax.text(q[0] + 0.04, q[1] + 0.22, str(spec.get("friction_label", "f")), color="#3a7a5a", fontsize=12.5)
    if spec.get("show_components", False):
        # components of gravity: along down-slope and into slope
        p1 = (center[0] - u[0] * G * math.sin(angle), center[1] - u[1] * G * math.sin(angle))
        p2 = (center[0] - n[0] * G * math.cos(angle), center[1] - n[1] * G * math.cos(angle))
        _arrow(ax, center, p1, "#9ca3af", lw=1.4, style="-|>", ls="--")
        _arrow(ax, center, p2, "#9ca3af", lw=1.4, style="-|>", ls="--")
        ax.text(p1[0] - 0.04, p1[1] - 0.25, "mg sinθ", color="#6b7280", fontsize=10.5, ha="right")
        ax.text(p2[0] + 0.05, p2[1] + 0.02, "mg cosθ", color="#6b7280", fontsize=10.5)
    ax.set_xlim(-0.45, L + 0.4); ax.set_ylim(-0.35, by + 1.55)
    ax.set_aspect("equal"); ax.axis("off")
    if spec.get("title"):
        ax.set_title(str(spec["title"]), fontsize=14, pad=6)
    fig.tight_layout(); fig.savefig(out, dpi=dpi, bbox_inches="tight", facecolor="white"); plt.close(fig)


def _lever(spec, out, dpi):
    fig, ax = plt.subplots(figsize=(7.2, 3.2), dpi=dpi)
    L = float(spec.get("length", 5.0)); f = float(spec.get("fulcrum", 0.4)) * L
    ax.plot([0, L], [0, 0], color="#374151", lw=4, solid_capstyle="round")
    ax.add_patch(Polygon([(f, -0.03), (f - 0.35, -0.62), (f + 0.35, -0.62)], closed=True, facecolor="#e9eff1", edgecolor="#374151", lw=1.5))
    ax.plot([f], [0], marker="o", color="#111827", ms=5)
    F1 = float(spec.get("F1", 1.0)); F2 = float(spec.get("F2", 1.0))
    _arrow(ax, (0, 0), (0, -F1), "#b23a2e"); ax.text(0, -F1 - 0.30, str(spec.get("left_label", r"$F_1$")), ha="center", color="#b23a2e", fontsize=13)
    _arrow(ax, (L, 0), (L, -F2), "#1f5663"); ax.text(L, -F2 - 0.30, str(spec.get("right_label", r"$F_2$")), ha="center", color="#1f5663", fontsize=13)
    y = 0.32
    ax.annotate("", (0, y), (f, y), arrowprops=dict(arrowstyle="<->", color="#6b7280", lw=1.3))
    ax.annotate("", (f, y), (L, y), arrowprops=dict(arrowstyle="<->", color="#6b7280", lw=1.3))
    ax.text(f / 2, y + 0.1, str(spec.get("l1_label", r"$\ell_1$")), ha="center", fontsize=13)
    ax.text((f + L) / 2, y + 0.1, str(spec.get("l2_label", r"$\ell_2$")), ha="center", fontsize=13)
    ax.set_xlim(-0.6, L + 0.6); ax.set_ylim(-max(F1, F2) - 0.65, 0.95)
    ax.set_aspect("equal"); ax.axis("off")
    if spec.get("title"):
        ax.set_title(str(spec["title"]), fontsize=14, pad=6)
    fig.tight_layout(); fig.savefig(out, dpi=dpi, bbox_inches="tight", facecolor="white"); plt.close(fig)


def _threeview(spec, out, dpi):
    fig, ax = plt.subplots(figsize=(6.6, 5.0), dpi=dpi)
    w = float(spec.get("width", 5.0)); h = float(spec.get("height", 3.0)); d = float(spec.get("depth", 2.0)); gap = float(spec.get("gap", 0.9))
    lw = 1.8; col = "#1f2937"; fill = "#edf3f4"
    def rect(x, y, rw, rh):
        ax.add_patch(Rectangle((x, y), rw, rh, facecolor=fill, edgecolor=col, lw=lw))
    rect(0, 0, w, h)              # 正视图
    rect(0, h + gap, w, d)        # 俯视图（长对正）
    rect(w + gap, 0, d, h)        # 左视图（高平齐）
    ax.text(w / 2, -0.62, str(spec.get("front_label", "正视图（长 × 高）")), ha="center", fontsize=11)
    ax.text(w / 2, h + gap + d + 0.28, str(spec.get("top_label", "俯视图（长 × 宽）")), ha="center", fontsize=11)
    ax.text(w + gap + d / 2, -0.62, str(spec.get("side_label", "左视图（宽 × 高）")), ha="center", fontsize=11)
    # 尺寸：长在正视图下方、高在正视图左侧、宽在左视图下方、深在俯视图右侧
    ax.text(w / 2, -0.08, f"{w:g}", ha="center", va="top", fontsize=10, color="#4b5563")
    ax.text(-0.18, h / 2, f"{h:g}", ha="right", va="center", fontsize=10, color="#4b5563")
    ax.text(w + gap + d / 2, -0.08, f"{d:g}", ha="center", va="top", fontsize=10, color="#4b5563")
    ax.text(w + 0.14, h + gap + d / 2, f"{d:g}", ha="left", va="center", fontsize=10, color="#4b5563")
    # dashed projection guides (长对正 / 高平齐)
    ax.plot([0, w], [h + 0.15, h + 0.15], ls=(0, (4, 4)), color="#9ca3af", lw=0.8)
    ax.set_xlim(-0.7, w + gap + d + 0.9); ax.set_ylim(-1.15, h + gap + d + 0.9)
    ax.set_aspect("equal"); ax.axis("off")
    if spec.get("title"):
        ax.set_title(str(spec["title"]), fontsize=14, pad=6)
    fig.tight_layout(); fig.savefig(out, dpi=dpi, bbox_inches="tight", facecolor="white"); plt.close(fig)


def render_mech(spec: dict, out_png: str | Path, dpi: int = 220) -> Path:
    _setup()
    kind = spec.get("kind", "incline")
    out = Path(out_png); out.parent.mkdir(parents=True, exist_ok=True)
    if kind == "incline":
        _incline(spec, out, dpi)
    elif kind == "lever":
        _lever(spec, out, dpi)
    elif kind == "threeview":
        _threeview(spec, out, dpi)
    else:
        raise ValueError("未知 mech.kind: %r（可用 incline / lever / threeview）" % kind)
    return out
