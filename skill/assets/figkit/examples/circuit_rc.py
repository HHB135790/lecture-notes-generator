# -*- coding: utf-8 -*-
"""示例：Schemdraw 画 RC 串联电路（用便携 Python 运行：python examples/circuit_rc.py）"""
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent))
import schemdraw
import schemdraw.elements as elm

schemdraw.config(font="Microsoft YaHei", fontsize=16, lw=2.0, bgcolor="white")

out = HERE / "out" / "circuit_rc.png"
out.parent.mkdir(exist_ok=True)

with schemdraw.Drawing(show=False) as d:
    d += elm.SourceSin().up().label("$u_s(t)$")
    d += elm.Resistor().right().label("$R$")
    d += elm.Capacitor().down().label("$C$")
    d += elm.Line().left().length(3.0)
d.save(str(out), dpi=240)
print(out)
