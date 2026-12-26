# -*- coding: utf-8 -*-
"""交换图 / 因果框图 / 机制框图：JSON 网格布局 → SVG → 高清 PNG（不依赖 LaTeX）。"""
from __future__ import annotations

import html
import math
from pathlib import Path

from fk_browser import render_html_to_png


def _svg(spec: dict) -> str:
    nodes = spec.get("nodes") or []
    arrows = spec.get("arrows") or []
    if not nodes:
        raise ValueError("commdiag 至少需要 1 个 nodes")
    by_id = {}
    for n in nodes:
        nid = str(n["id"])
        if nid in by_id:
            raise ValueError("节点 id 重复：%s" % nid)
        by_id[nid] = n
    cols = int(spec.get("cols") or (max(int(n.get("col", i)) for i, n in enumerate(nodes)) + 1))
    rows = int(spec.get("rows") or (max(int(n.get("row", 0)) for n in nodes) + 1))
    margin = 54
    col_w = int(spec.get("col_w", 200))
    row_h = int(spec.get("row_h", 104))
    W = int(spec.get("width") or margin * 2 + cols * col_w)
    H = int(spec.get("height") or margin * 2 + rows * row_h)
    nodes = spec.get("nodes") or []

    def pos(n):
        cx = margin + int(n.get("col", 0)) * col_w + col_w / 2
        cy = margin + int(n.get("row", 0)) * row_h + row_h / 2
        if "x" in n or "y" in n:
            cx = float(n.get("x", cx)); cy = float(n.get("y", cy))
        return cx, cy

    parts = []
    parts.append('<svg xmlns="http://www.w3.org/2000/svg" width="%d" height="%d" viewBox="0 0 %d %d">' % (W, H, W, H))
    parts.append('''<defs>
<marker id="aend" viewBox="0 0 10 10" refX="9" refY="5" markerWidth="7.5" markerHeight="7.5" orient="auto-start-reverse"><path d="M 0 0 L 10 5 L 0 10 z" fill="#1f2937"/></marker>
<marker id="astart" viewBox="0 0 10 10" refX="1" refY="5" markerWidth="7.5" markerHeight="7.5" orient="auto"><path d="M 10 0 L 0 5 L 10 10 z" fill="#1f2937"/></marker>
</defs>''')
    parts.append('<rect x="0" y="0" width="%d" height="%d" fill="#ffffff"/>' % (W, H))
    # node geometry cache for arrow trimming
    geom = {}
    for n in nodes:
        cx, cy = pos(n)
        col = str(n.get("color", "#111827"))
        label = html.escape(str(n.get("label", n.get("id"))))
        box = bool(n.get("box", False))
        if box:
            fs = int(n.get("font_size", 21))
            bw = max(52, int(len(str(n.get("label", ""))) * fs * 0.72 + 28))
            if n.get("width"):
                bw = int(n["width"])
            bh = int(n.get("height", 40))
            geom[str(n["id"])] = (cx, cy, bw / 2, bh / 2)
            parts.append('<rect x="%.1f" y="%.1f" width="%d" height="%d" rx="8" fill="#f8fafc" stroke="%s" stroke-width="1.8"/>' % (cx - bw / 2, cy - bh / 2, bw, bh, col))
            parts.append('<text x="%.1f" y="%.1f" text-anchor="middle" dominant-baseline="central" font-family="Microsoft YaHei, Segoe UI, sans-serif" font-size="%d" fill="%s">%s</text>' % (cx, cy + 1, fs, col, label))
        else:
            fs = int(n.get("font_size", 30))
            geom[str(n["id"])] = (cx, cy, 18 if len(str(n.get("label", ""))) <= 1 else 28, 20)
            style = "italic" if n.get("italic", True) else "normal"
            parts.append('<text x="%.1f" y="%.1f" text-anchor="middle" dominant-baseline="central" font-family="Cambria Math, Times New Roman, SimSun, serif" font-style="%s" font-size="%d" fill="%s">%s</text>' % (cx, cy, style, fs, col, label))
    for a in arrows:
        frm, to = str(a["from"]), str(a["to"])
        if frm not in by_id or to not in by_id:
            raise ValueError("箭头引用了不存在的节点：%s -> %s" % (frm, to))
        ax, ay, ahw, ahh = geom[frm]
        bx, by, bhw, bhh = geom[to]
        dx, dy = bx - ax, by - ay
        dist = math.hypot(dx, dy)
        if dist < 1:
            continue
        ux, uy = dx / dist, dy / dist
        # trim at node bounding boxes
        def trim(hw, hh):
            tx = hw / abs(ux) if abs(ux) > 1e-6 else 1e9
            ty = hh / abs(uy) if abs(uy) > 1e-6 else 1e9
            return min(tx, ty) + 5
        s = trim(ahw, ahh); e = trim(bhw, bhh)
        if e > dist - 8:
            e = max(0, dist - s - 8)
        x1, y1 = ax + ux * s, ay + uy * s
        x2, y2 = bx - ux * e, by - uy * e
        direction = a.get("dir", "->")
        dash = ' stroke-dasharray="6 5"' if a.get("style") == "dashed" else ''
        color = a.get("color", "#1f2937")
        ms = ''
        ms_end = ''
        if direction in ("->", "<->"):
            ms_end = ' marker-end="url(#aend)"'
        if direction in ("<-", "<->"):
            ms = ' marker-start="url(#astart)"'
        parts.append('<line x1="%.1f" y1="%.1f" x2="%.1f" y2="%.1f" stroke="%s" stroke-width="1.9"%s%s%s/>' % (x1, y1, x2, y2, color, dash, ms, ms_end))
        lab = a.get("label", "")
        if lab:
            lx, ly = (x1 + x2) / 2, (y1 + y2) / 2
            # offset label perpendicular; horizontal -> above, vertical -> right
            if abs(uy) < 0.35:
                lx += float(a.get("label_dx", 0)); ly += -14 + float(a.get("label_dy", 0))
            elif abs(ux) < 0.35:
                lx += 14 + float(a.get("label_dx", 0)); ly += float(a.get("label_dy", 0))
            else:
                px, py = -uy, ux
                lx += px * 15 + float(a.get("label_dx", 0)); ly += py * 15 + float(a.get("label_dy", 0))
            lfs = int(a.get("label_size", 21))
            parts.append('<text x="%.1f" y="%.1f" text-anchor="middle" dominant-baseline="central" font-family="Cambria Math, Times New Roman, SimSun, serif" font-style="italic" font-size="%d" fill="#111827" stroke="#ffffff" stroke-width="5" paint-order="stroke">%s</text>' % (lx, ly, lfs, html.escape(str(lab))))
    parts.append('</svg>')
    return "\n".join(parts)


def render_commdiag(spec: dict, out_png: str | Path) -> Path:
    svg = _svg(spec)
    out = Path(out_png)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.with_suffix(".svg").write_text(svg, encoding="utf-8")
    html_doc = '<!doctype html><html><head><meta charset="utf-8"><style>html,body{margin:0;padding:0;background:#fff;} svg{display:block;margin:20px;}</style></head><body>' + svg + '</body></html>'
    # window must fit svg + margins; parse width/height from svg
    import re
    m = re.search(r'width="(\d+)" height="(\d+)"', svg)
    w, h = (int(m.group(1)), int(m.group(2))) if m else (900, 500)
    return render_html_to_png(html_doc, out, width=w + 60, height=h + 60, scale=2.0, crop=True, pad=14)
