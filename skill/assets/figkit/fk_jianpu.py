# -*- coding: utf-8 -*-
"""基础简谱（数字谱）排版：JSON spec → SVG → 高清 PNG（不依赖音乐字体/abcjs）。
支持：1-7、0 休止、- 延长、| 小节线、#/b 变音、^/v 高/低八度（可叠加）、_ 减时线（一条=八分，两条=十六分）。
"""
from __future__ import annotations

import html
import re
from pathlib import Path

from fk_browser import render_html_to_png


def _parse_token(tok: str) -> dict:
    if tok == "|":
        return {"kind": "bar"}
    if tok == "-":
        return {"kind": "dash"}
    m = re.match(r"^([#b]?)([0-7])([\^v_]*)$", tok)
    if not m:
        raise ValueError("简谱 token 不认识：%r（例：1、5^、3v_、#4、0、-、|）" % tok)
    acc, digit, marks = m.groups()
    return {"kind": "rest" if digit == "0" else "note", "digit": digit, "acc": acc,
            "oct": marks.count("^") - marks.count("v"), "under": marks.count("_")}


def _build_svg(spec: dict) -> str:
    lines = spec.get("lines") or []
    if not lines:
        raise ValueError("简谱需要 lines")
    parsed_lines = []
    for ln in lines:
        toks = ln.split() if isinstance(ln, str) else [str(x) for x in ln]
        parsed_lines.append([_parse_token(t) for t in toks if t.strip()])
    W = int(spec.get("width", 1100))
    margin_l, margin_r = 72, 52
    head_h = 112 if spec.get("title") else 66
    line_h = 118
    H = head_h + line_h * len(parsed_lines) + 30
    parts = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}">',
             f'<rect width="{W}" height="{H}" fill="#ffffff"/>']
    if spec.get("title"):
        parts.append(f'<text x="{W/2}" y="48" text-anchor="middle" font-family="Microsoft YaHei, SimHei, sans-serif" font-size="28" font-weight="700" fill="#111827">{html.escape(str(spec["title"]))}</text>')
    meta = "　".join(str(spec[k]) for k in ("key", "time", "tempo") if spec.get(k))
    if meta:
        parts.append(f'<text x="{margin_l}" y="{head_h - 24}" font-family="Microsoft YaHei, Segoe UI, sans-serif" font-size="16" fill="#374151">{html.escape(meta)}</text>')
    for li, toks in enumerate(parsed_lines):
        base = head_h + li * line_h + 46
        weights = []
        for t in toks:
            if t["kind"] == "bar":
                weights.append(22)
            elif t["kind"] == "dash":
                weights.append(34)
            else:
                weights.append(40)
        total = sum(weights) or 1
        usable = W - margin_l - margin_r
        scale = usable / total
        x = margin_l
        for t, w0 in zip(toks, weights):
            w = w0 * scale
            cx = x + w / 2
            if t["kind"] == "bar":
                parts.append(f'<line x1="{cx:.1f}" y1="{base-32}" x2="{cx:.1f}" y2="{base+26}" stroke="#111827" stroke-width="1.5"/>')
            elif t["kind"] == "dash":
                parts.append(f'<line x1="{cx-w*0.28:.1f}" y1="{base-8}" x2="{cx+w*0.28:.1f}" y2="{base-8}" stroke="#111827" stroke-width="2.2" stroke-linecap="round"/>')
            else:
                cls = "note"
                txt = t["digit"]
                col = "#111827" if t["kind"] == "note" else "#9ca3af"
                parts.append(f'<text x="{cx:.1f}" y="{base}" text-anchor="middle" font-family="Georgia, Times New Roman, SimSun, serif" font-size="30" font-weight="600" fill="{col}">{txt}</text>')
                if t.get("acc"):
                    parts.append(f'<text x="{cx-15:.1f}" y="{base-13}" text-anchor="middle" font-family="Georgia, serif" font-size="17" fill="#b23a2e">{html.escape(t["acc"])}</text>')
                octv = t.get("oct", 0)
                # 高八度：上面加圆点；低八度：下面加圆点
                for k in range(abs(octv)):
                    yy = base - 39 - 7 * k if octv > 0 else base + 17 + 7 * k
                    parts.append(f'<circle cx="{cx:.1f}" cy="{yy:.1f}" r="2.4" fill="{col}"/>')
                # 减时线在数字下方
                for k in range(t.get("under", 0)):
                    yy = base + 9 + 6 * k
                    parts.append(f'<line x1="{cx-12:.1f}" y1="{yy:.1f}" x2="{cx+12:.1f}" y2="{yy:.1f}" stroke="{col}" stroke-width="1.5"/>')
            x += w
    parts.append('</svg>')
    return "\n".join(parts)


def render_jianpu(spec: dict, out_png: str | Path) -> Path:
    svg = _build_svg(spec)
    out = Path(out_png); out.parent.mkdir(parents=True, exist_ok=True)
    out.with_suffix(".svg").write_text(svg, encoding="utf-8")
    m = re.search(r'width="(\d+)" height="(\d+)"', svg)
    w, h = (int(m.group(1)), int(m.group(2))) if m else (1100, 500)
    doc = '<!doctype html><html><head><meta charset="utf-8"><style>html,body{margin:0;padding:0;background:#fff;}svg{display:block;margin:18px;}</style></head><body>' + svg + '</body></html>'
    return render_html_to_png(doc, out, width=w + 60, height=h + 60, scale=2.0, crop=True, pad=14)
