# -*- coding: utf-8 -*-
"""KaTeX 离线公式渲染：把 LaTeX 公式（可多行 aligned/cases/矩阵）渲成高清 PNG。"""
from __future__ import annotations

import json
from pathlib import Path

from fk_browser import HERE, render_html_to_png, file_uri


def render_tex(tex: str, out_png: str | Path, font_size: int = 34, width: int = 1600, height: int = 1200) -> Path:
    tex = tex.strip()
    if not tex:
        raise ValueError("公式为空")
    vendor = HERE / "vendor" / "katex"
    css = file_uri(vendor / "katex.min.css")
    js = file_uri(vendor / "katex.min.js")
    html = f"""<!doctype html><html><head><meta charset="utf-8">
<link rel="stylesheet" href="{css}">
<style>
html,body{{margin:0;padding:0;background:#ffffff;}}
#box{{display:inline-block;padding:26px 32px;background:#ffffff;color:#111827;font-size:{int(font_size)}px;}}
#box .katex-display{{margin:0;}}
#err{{color:#b00020;font:14px Consolas,monospace;white-space:pre-wrap;}}
</style></head><body><div id="box"></div>
<script src="{js}"></script>
<script>
(function(){{
  var el = document.getElementById('box');
  var tex = {json.dumps(tex, ensure_ascii=False)};
  try {{
    katex.render(tex, el, {{displayMode:true, throwOnError:true, strict:"ignore", output:"html", trust:false}});
  }} catch (e) {{
    el.innerHTML = '';
    var p = document.createElement('div'); p.id = 'err';
    p.textContent = 'KaTeX ERROR: ' + (e && e.message ? e.message : String(e));
    el.appendChild(p);
  }}
}})();
</script></body></html>"""
    return render_html_to_png(html, out_png, width=width, height=height, scale=2.0, crop=True, pad=16)
