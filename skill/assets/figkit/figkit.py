#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""figkit —— 讲义/笔记用的离线科学出图命令行工具。

用法（建议直接用便携 Python 运行；Windows 下提供 figkit.cmd 包装）：
  python figkit.py doctor
  python figkit.py plot SPEC.json OUT.png [--dpi 220]
  python figkit.py chem "CCO" OUT.png [--width 1000 --height 650]
  python figkit.py reaction "C=C.BrBr>>BrCCBr" OUT.png [--width 1400 --height 650]
  python figkit.py tex formula.tex OUT.png [--font-size 34 --width 1600 --height 1200]
  python figkit.py commdiag SPEC.json OUT.png
  python figkit.py music score.abc OUT.png [--staff-width 760 --scale 1.25]
  python figkit.py map SPEC.json OUT.png [--dpi 220]

所有命令输出中文 UTF-8 路径；SPEC/示例见同目录 examples/ 与 README.md。
"""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
if str(HERE) not in sys.path:
    sys.path.insert(0, str(HERE))


def _load_json(path: str):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def cmd_doctor(_args) -> int:
    print("figkit at", HERE)
    try:
        import matplotlib, numpy, PIL
        print("matplotlib", matplotlib.__version__, "| numpy", numpy.__version__, "| Pillow", PIL.__version__)
    except Exception as e:
        print("matplotlib/numpy/Pillow 缺失:", e)
    for mod in ("rdkit", "schemdraw"):
        try:
            m = __import__(mod)
            print(mod, getattr(m, "__version__", "installed"))
        except Exception as e:
            print(mod, "缺失:", e)
    from fk_browser import find_edge
    try:
        print("Edge:", find_edge())
    except Exception as e:
        print("Edge 缺失:", e)
    for rel in ("vendor/katex/katex.min.js", "vendor/katex/katex.min.css", "vendor/abcjs/abcjs-basic-min.js", "vendor/map/countries-110m.json"):
        print(rel, "OK" if (HERE / rel).is_file() else "MISSING")
    return 0


def cmd_plot(a):
    from fk_plot import render_plot
    p = render_plot(_load_json(a.spec), a.out, dpi=a.dpi); print(p)


def cmd_chem(a):
    from fk_chem import render_smiles
    p = render_smiles(a.smiles, a.out, width=a.width, height=a.height); print(p)


def cmd_reaction(a):
    from fk_chem import render_reaction
    p = render_reaction(a.rxn, a.out, width=a.width, height=a.height); print(p)


def cmd_tex(a):
    from fk_tex import render_tex
    tex = Path(a.input).read_text(encoding="utf-8") if Path(a.input).is_file() else a.input
    p = render_tex(tex, a.out, font_size=a.font_size, width=a.width, height=a.height); print(p)


def cmd_commdiag(a):
    from fk_commdiag import render_commdiag
    p = render_commdiag(_load_json(a.spec), a.out); print(p)


def cmd_music(a):
    from fk_music import render_music
    abc = Path(a.abc).read_text(encoding="utf-8") if Path(a.abc).is_file() else a.abc
    p = render_music(abc, a.out, staff_width=a.staff_width, scale=a.scale); print(p)


def cmd_map(a):
    from fk_map import render_map
    p = render_map(_load_json(a.spec), a.out, dpi=a.dpi); print(p)


def cmd_mech(a):
    from fk_mech import render_mech
    p = render_mech(_load_json(a.spec), a.out, dpi=a.dpi); print(p)


def cmd_jianpu(a):
    from fk_jianpu import render_jianpu
    p = render_jianpu(_load_json(a.spec), a.out); print(p)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(prog="figkit", description="离线科学出图：Matplotlib / Schemdraw / RDKit / KaTeX / abcjs / 交换图 / 示意地图")
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("doctor", help="检查依赖与离线资源").set_defaults(func=cmd_doctor)

    p = sub.add_parser("plot", help="函数图/统计图/几何示意图（JSON spec）"); p.add_argument("spec"); p.add_argument("out"); p.add_argument("--dpi", type=int, default=220); p.set_defaults(func=cmd_plot)

    p = sub.add_parser("chem", help="SMILES → 分子结构式 PNG"); p.add_argument("smiles"); p.add_argument("out"); p.add_argument("--width", type=int, default=1000); p.add_argument("--height", type=int, default=650); p.set_defaults(func=cmd_chem)

    p = sub.add_parser("reaction", help="反应 SMILES → 反应式 PNG"); p.add_argument("rxn"); p.add_argument("out"); p.add_argument("--width", type=int, default=1400); p.add_argument("--height", type=int, default=650); p.set_defaults(func=cmd_reaction)

    p = sub.add_parser("tex", help="LaTeX 公式（支持 aligned/cases/matrix 多行）→ PNG"); p.add_argument("input", help=".tex 文件路径或公式字符串"); p.add_argument("out"); p.add_argument("--font-size", type=int, default=34); p.add_argument("--width", type=int, default=1600); p.add_argument("--height", type=int, default=1200); p.set_defaults(func=cmd_tex)

    p = sub.add_parser("commdiag", help="交换图/因果框图/流程图（JSON spec → SVG+PNG）"); p.add_argument("spec"); p.add_argument("out"); p.set_defaults(func=cmd_commdiag)

    p = sub.add_parser("music", help="ABC 记谱 → 五线谱 PNG"); p.add_argument("abc"); p.add_argument("out"); p.add_argument("--staff-width", type=int, default=760); p.add_argument("--scale", type=float, default=1.25); p.set_defaults(func=cmd_music)

    p = sub.add_parser("map", help="离线 Natural Earth 示意地图（JSON spec）"); p.add_argument("spec"); p.add_argument("out"); p.add_argument("--dpi", type=int, default=220); p.set_defaults(func=cmd_map)

    p = sub.add_parser("mech", help="工程/物理起步模板：受力图（incline）/ 杠杆（lever）/ 简单三视图（threeview）"); p.add_argument("spec"); p.add_argument("out"); p.add_argument("--dpi", type=int, default=220); p.set_defaults(func=cmd_mech)

    p = sub.add_parser("jianpu", help="基础简谱（数字谱，JSON spec → SVG+PNG）"); p.add_argument("spec"); p.add_argument("out"); p.set_defaults(func=cmd_jianpu)

    a = ap.parse_args(argv)
    try:
        return a.func(a) or 0
    except Exception as e:
        print("FIGKIT ERROR:", e, file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
