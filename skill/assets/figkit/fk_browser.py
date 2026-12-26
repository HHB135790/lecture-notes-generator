# -*- coding: utf-8 -*-
"""figkit 公共浏览器渲染：用本机 Edge headless 把本地 HTML（KaTeX / abcjs / SVG）渲成高清 PNG，并裁掉白边。"""
from __future__ import annotations

import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

from PIL import Image, ImageChops

HERE = Path(__file__).resolve().parent
VENDOR = HERE / "vendor"


def find_edge() -> str:
    cands = []
    if os.environ.get("FIGKIT_EDGE"):
        cands.append(os.environ["FIGKIT_EDGE"])
    for base in (os.environ.get("PROGRAMFILES(X86)", r"C:\Program Files (x86)"), os.environ.get("PROGRAMFILES", r"C:\Program Files")):
        cands.append(os.path.join(base, "Microsoft", "Edge", "Application", "msedge.exe"))
    for c in cands:
        if c and Path(c).is_file():
            return c
    raise RuntimeError("找不到 Microsoft Edge（可设环境变量 FIGKIT_EDGE 指向 msedge.exe）")


def render_html_to_png(html: str, out_png: str | Path, width: int = 1400, height: int = 1000,
                       scale: float = 2.0, crop: bool = True, pad: int = 18,
                       timeout: int = 90) -> Path:
    """把 html 写入临时文件，Edge headless 截全窗口为 PNG；crop=True 时按非白像素裁边并留白边。"""
    out_png = Path(out_png)
    out_png.parent.mkdir(parents=True, exist_ok=True)
    edge = find_edge()
    # 注意：Edge 的 Crashpad 子进程在 profile 被立即删除时会报 WinError 145；
    # 因此 profile 固定在系统临时目录下复用，不做 during-call 删除。
    base = Path(tempfile.gettempdir()) / "figkit_edge_profile"
    page_dir = Path(tempfile.gettempdir()) / "figkit_edge_pages"
    page_dir.mkdir(parents=True, exist_ok=True)
    base.mkdir(parents=True, exist_ok=True)
    import time, uuid
    tag = uuid.uuid4().hex[:10]
    page = page_dir / ("page_%s.html" % tag)
    page.write_text(html, encoding="utf-8")
    raw = page_dir / ("raw_%s.png" % tag)
    # profile 复用（Edge 自己会处理锁；若上次还残留进程，稍等重试）
    cmd = [
        edge, "--headless=new", "--disable-gpu", "--hide-scrollbars",
        "--no-first-run", "--no-default-browser-check", "--allow-file-access-from-files",
        "--force-device-scale-factor=%s" % scale,
        "--window-size=%d,%d" % (width, height),
        "--default-background-color=ffffffff",
        "--virtual-time-budget=5000",
        "--user-data-dir=" + str(base),
        "--screenshot=" + str(raw),
        page.as_uri(),
    ]
    last_err = ""
    for attempt in range(2):
        try:
            r = subprocess.run(cmd, capture_output=True, timeout=timeout)
            last_err = (r.stderr or b"").decode("utf-8", "replace")[-600:]
            rc = r.returncode
        except subprocess.TimeoutExpired as e:
            raise RuntimeError("Edge headless 渲染超时: %s" % e)
        # Edge 父进程有时先返回，截图稍后才落盘；轮询等待
        t0 = time.time()
        while time.time() - t0 < 12 and not raw.exists():
            time.sleep(0.2)
        if raw.exists() and raw.stat().st_size > 0:
            break
        last_err = "rc=%s raw_missing; %s" % (rc, last_err)
        time.sleep(1.0)
    else:
        raise RuntimeError("Edge headless 渲染失败: %s" % last_err)
    im = Image.open(raw).convert("RGB")
    try:
        raw.unlink(); page.unlink()
    except Exception:
        pass
    if crop:
        bg = Image.new("RGB", im.size, (255, 255, 255))
        diff = ImageChops.difference(im, bg).convert("L").point(lambda p: 255 if p > 14 else 0)
        bbox = diff.getbbox()
        if bbox:
            l, t, rr, bb = bbox
            l = max(0, l - pad); t = max(0, t - pad)
            rr = min(im.width, rr + pad); bb = min(im.height, bb + pad)
            im = im.crop((l, t, rr, bb))
        canvas = Image.new("RGB", (im.width + 8, im.height + 8), (255, 255, 255))
        canvas.paste(im, (4, 4))
        im = canvas
    im.save(out_png, "PNG")
    return out_png


def file_uri(p: Path) -> str:
    return Path(p).resolve().as_uri()
