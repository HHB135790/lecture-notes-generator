# -*- coding: utf-8 -*-
"""RDKit 化学结构式 / 反应式渲染（白底高清 PNG）。"""
from __future__ import annotations

from pathlib import Path


def _cairo(width: int, height: int):
    from rdkit.Chem.Draw import rdMolDraw2D
    d = rdMolDraw2D.MolDraw2DCairo(int(width), int(height))
    o = d.drawOptions()
    o.bondLineWidth = 2.4
    o.fixedFontSize = -1
    o.minFontSize = 16
    o.maxFontSize = 30
    o.addStereoAnnotation = True
    o.padding = 0.06
    try:
        o.clearBackground = True
    except Exception:
        pass
    return d


def render_smiles(smiles: str, out_png: str | Path, width: int = 1000, height: int = 650) -> Path:
    from rdkit import Chem
    from rdkit.Chem import rdDepictor
    rdDepictor.SetPreferCoordGen(True)
    mol = Chem.MolFromSmiles(smiles.strip())
    if mol is None:
        raise ValueError("SMILES 解析失败：%r" % smiles)
    rdDepictor.Compute2DCoords(mol)
    d = _cairo(width, height)
    d.DrawMolecule(mol)
    d.FinishDrawing()
    out = Path(out_png)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(d.GetDrawingText())
    return out


def render_reaction(rxn_smiles: str, out_png: str | Path, width: int = 1400, height: int = 650) -> Path:
    from rdkit.Chem import rdChemReactions
    from rdkit.Chem import rdDepictor
    rdDepictor.SetPreferCoordGen(True)
    rxn = rdChemReactions.ReactionFromSmarts(rxn_smiles.strip(), useSmiles=True)
    if rxn is None or rxn.GetNumReactantTemplates() == 0:
        raise ValueError("反应式解析失败（用反应 SMILES，例如 C=C.BrBr>>BrCCBr）：%r" % rxn_smiles)
    d = _cairo(width, height)
    if hasattr(d, "DrawReaction"):
        d.DrawReaction(rxn)
    else:
        raise RuntimeError("当前 RDKit 不支持 DrawReaction")
    d.FinishDrawing()
    out = Path(out_png)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(d.GetDrawingText())
    return out
