# -*- coding: utf-8 -*-
"""abcjs 离线乐谱渲染：ABC 记谱 → 五线谱 SVG → 高清 PNG。"""
from __future__ import annotations

import json
from pathlib import Path

from fk_browser import HERE, render_html_to_png, file_uri


def render_music(abc: str, out_png: str | Path, staff_width: int = 760, scale: float = 1.25) -> Path:
    abc = abc.strip()
    if not abc:
        raise ValueError("ABC 乐谱为空")
    js = file_uri(HERE / "vendor" / "abcjs" / "abcjs-basic-min.js")
    html = f"""<!doctype html><html><head><meta charset="utf-8"><style>
html,body{{margin:0;padding:0;background:#ffffff;}}
#wrap{{display:inline-block;padding:22px 26px;background:#ffffff;}}
#paper svg{{display:block;}}
</style></head><body><div id="wrap"><div id="paper"></div></div>
<script src="{js}"></script>
<script>
var abc = {json.dumps(abc, ensure_ascii=False)};
try {{
  ABCJS.renderAbc("paper", abc, {{staffwidth: {int(staff_width)}, scale: {float(scale)}, paddingleft: 8, paddingright: 8, paddingtop: 8, paddingbottom: 8}});
}} catch (e) {{
  var d = document.createElement('div'); d.style.cssText = 'color:#b00020;font:16px Consolas,monospace;white-space:pre-wrap;';
  d.textContent = 'ABC ERROR: ' + (e && e.message ? e.message : String(e)); document.getElementById('wrap').appendChild(d);
}}
</script></body></html>"""
    return render_html_to_png(html, out_png, width=1280, height=900, scale=2.0, crop=True, pad=14)
