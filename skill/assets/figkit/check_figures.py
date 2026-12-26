# -*- coding: utf-8 -*-
"""检查 figkit/讲义里的图片产物：PNG 可读、分辨率够、不是空白/全黑、正文引用的图都存在。
用法：python check_figures.py FIG_DIR [--content content.md] [--manifest figs/manifest.json]
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

from PIL import Image


def check_dir(fig_dir: Path, content: Path | None = None):
    errors, warnings, checked = [], [], []
    if not fig_dir.is_dir():
        return {"ok": False, "errors": ["目录不存在: %s" % fig_dir], "warnings": [], "images": []}
    for p in sorted(fig_dir.rglob("*.png")):
        if p.name.startswith("_"):
            continue
        try:
            im = Image.open(p).convert("RGB")
        except Exception as e:
            errors.append("无法打开 %s: %s" % (p, e)); continue
        w, h = im.size
        small = im.copy(); small.thumbnail((160, 160))
        px = list(small.get_flattened_data()) if hasattr(small, "get_flattened_data") else list(small.getdata())
        nonwhite = sum(1 for r, g, b in px if r < 245 or g < 245 or b < 245) / max(1, len(px))
        mean_lum = sum((r + g + b) for r, g, b in px) / max(1, len(px)) / 3
        info = {"file": str(p), "size": [w, h], "nonwhite_ratio": round(nonwhite, 4), "mean_lum": round(mean_lum, 1)}
        checked.append(info)
        if w < 300 or h < 100:
            errors.append("图片太小 %s: %dx%d（至少 300x100）" % (p.name, w, h))
        if nonwhite < 0.001:
            errors.append("图片疑似空白 %s（nonwhite=%.4f）" % (p.name, nonwhite))
        elif mean_lum < 15:
            errors.append("图片疑似全黑 %s（mean_lum=%.1f）" % (p.name, mean_lum))
    if content and content.is_file():
        txt = content.read_text(encoding="utf-8")
        refs = re.findall(r"!\[[^\]]*\]\(([^)\s]+)(?:\s+['\"][^)]*['\"])?\)", txt)
        for ref in refs:
            if "://" in ref or ref.startswith("data:"):
                continue
            if ref not in txt:
                continue
            target = (content.parent / ref).resolve()
            if not target.is_file():
                errors.append("正文引用的图片不存在: %s -> %s" % (ref, target))
    return {"ok": not errors, "errors": errors, "warnings": warnings, "images": checked}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("fig_dir")
    ap.add_argument("--content", default=None)
    ap.add_argument("--manifest", default=None)
    a = ap.parse_args(argv)
    rep = check_dir(Path(a.fig_dir), Path(a.content) if a.content else None)
    if a.manifest and Path(a.manifest).is_file():
        man = json.loads(Path(a.manifest).read_text(encoding="utf-8"))
        base = Path(a.manifest).parent
        for item in (man.get("figures") or []):
            f = item.get("file")
            if f and not (base / f).is_file() and not (Path(a.fig_dir) / f).is_file():
                rep["errors"].append("manifest 里的图不存在: %s" % f)
        rep["ok"] = not rep["errors"]
    print(json.dumps(rep, ensure_ascii=False, indent=2))
    return 0 if rep["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
