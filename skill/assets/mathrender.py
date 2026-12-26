# -*- coding: utf-8 -*-
"""数学公式排版：Markdown 里的行内 `$...$` / 独立行 `$$...$$`（LaTeX）→ MathML（PDF）与 OMML（DOCX 原生公式）。

- 依赖全部离线内置在 assets/_vendor（latex2mathml 3.81.1 + mathml2omml 0.0.2，MIT）。
- `\\lim_{...}` 等运算符下标转成 MathML `<munder>`，OMML 成为 Word 的 `m:limLow`（下标在 lim 正下方）。
- 公式解析失败不抛给整篇：调用方应回退显示原文，并提示模型检查 LaTeX。
"""
from __future__ import annotations

import re
import sys
import os
import json
import shutil
import subprocess
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_VENDOR = _HERE / '_vendor'
if str(_VENDOR) not in sys.path:
    sys.path.insert(0, str(_VENDOR))

from latex2mathml.converter import convert as _tex2mathml  # noqa: E402
import mathml2omml as _m2o  # noqa: E402
from lxml import etree  # noqa: E402

MATH_NS = 'http://www.w3.org/1998/Math/MathML'
OMML_NS = 'http://schemas.openxmlformats.org/officeDocument/2006/math'
_M = '{%s}' % MATH_NS
_MATH_TOKEN = re.compile('\x00MATH(\\d+)\x00')
_MATH_SPLIT = re.compile('(\x00MATH\\d+\x00)')
_CHEM_RE = re.compile(r'\\ce\s*\{|\\pu\s*\{|\\mhchem')
_NODE_PATH = {'value': None, 'searched': False}
LIMIT_UNDER = {'lim', 'max', 'min', 'sup', 'inf', 'limsup', 'liminf', 'lim max', 'lim min'}
LIMIT_DISPLAY = {'sum', 'prod', 'int', 'iint', 'iiint', 'oint', 'bigcup', 'bigcap'}


def extract_math(text):
    """把非代码段中的 `$...$` 换成占位符 `\\x00MATHn\\x00`，返回 (新文本, tex 列表)。

    跳过反引号行内代码与换行；`$$...$$` 留给块级处理（不算行内）。
    """
    if not text or '$' not in text:
        return text, []
    out, texs = [], []
    i, n = 0, len(text)
    while i < n:
        c = text[i]
        if c == '`':
            j = text.find('`', i + 1)
            if j >= 0:
                out.append(text[i:j + 1]); i = j + 1; continue
            out.append(c); i += 1; continue
        if c == '\\' and i + 1 < n and text[i + 1] == '$':
            out.append(text[i:i + 2]); i += 2; continue
        if c == '$':
            if i + 1 < n and text[i + 1] == '$':
                out.append('$$'); i += 2; continue
            j = i + 1
            buf = []
            while j < n:
                if text[j] == '\\' and j + 1 < n:
                    buf.append(text[j:j + 2]); j += 2; continue
                if text[j] in ('$', '`', '\n'):
                    break
                buf.append(text[j]); j += 1
            tex = ''.join(buf).strip()
            if j < n and text[j] == '$' and tex:
                texs.append(tex)
                out.append('\x00MATH%d\x00' % (len(texs) - 1))
                i = j + 1
                continue
            out.append('$'); i += 1; continue
        out.append(c); i += 1
    return ''.join(out), texs


def _prepare_tex(tex):
    """KaTeX/LaTeX 方言小修正：LaTeX 的 aligned/gathered 环境在 latex2mathml 里会被转坏，映射到无编号的 align*/gather*。"""
    s = (tex or '').strip()
    s = s.replace('\\begin{aligned}', '\\begin{align*}').replace('\\end{aligned}', '\\end{align*}')
    s = s.replace('\\begin{gathered}', '\\begin{gather*}').replace('\\end{gathered}', '\\end{gather*}')
    return s


def _find_node():
    """找可执行的 node（化学式/KaTeX 用）：LECTURE_NODE > 包内 tools/node > 当前 Python 同级的 tools/node > PATH。"""
    if _NODE_PATH['searched']:
        return _NODE_PATH['value']
    _NODE_PATH['searched'] = True
    cands = []
    if os.environ.get('LECTURE_NODE'):
        cands.append(os.environ['LECTURE_NODE'])
    here = Path(__file__).resolve()
    # installed: <root>/skill/assets/mathrender.py → <root>/tools/node/node.exe
    try:
        cands.append(str(here.parents[2] / 'tools' / 'node' / 'node.exe'))
    except Exception:
        pass
    try:
        py_root = Path(sys.executable).resolve().parents[1]
        cands.append(str(py_root / 'tools' / 'node' / 'node.exe'))
    except Exception:
        pass
    w = shutil.which('node') or shutil.which('node.exe')
    if w:
        cands.append(w)
    for c in cands:
        if c and Path(c).is_file():
            _NODE_PATH['value'] = c
            return c
    return None


def _katex_mathml(tex, display=False):
    """走离线 KaTeX + mhchem 扩展（化学 \\ce / \\pu 等）；返回干净的 MathML 字符串。"""
    node = _find_node()
    if not node:
        raise RuntimeError('找不到 Node，无法渲染化学式（需要 tools/node/node.exe 或 LECTURE_NODE）')
    script = _VENDOR / 'katex' / 'render_math.cjs'
    try:
        p = subprocess.run([node, str(script)], input=json.dumps({'tex': tex, 'display': bool(display)}),
                           capture_output=True, text=True, encoding='utf-8', errors='replace', timeout=25,
                           cwd=str(script.parent))
    except Exception as e:
        raise RuntimeError('KaTeX 化学式渲染失败：%s' % e)
    try:
        d = json.loads((p.stdout or '').strip() or '{}')
    except Exception:
        raise RuntimeError('KaTeX 没有返回 JSON：%s' % ((p.stderr or p.stdout or '')[:200]))
    if not d.get('ok'):
        raise ValueError('KaTeX/mhchem：%s' % (d.get('error') or '公式写法有误'))
    root = etree.fromstring((d.get('mathml') or '').encode('utf-8'))
    # 去掉 <annotation> 与 <semantics> 包装（只留可视结构），MathML/Word 都更省事
    for ann in list(root.xpath('.//*[local-name()="annotation"]')):
        par = ann.getparent()
        if par is not None:
            par.remove(ann)
    for sem in list(root.xpath('.//*[local-name()="semantics"]')):
        par = sem.getparent()
        if par is not None and len(sem):
            sem.getparent().replace(sem, sem[0])
    return etree.tostring(root, encoding='unicode')


def mathml_for(tex, display=False):
    """LaTeX → MathML 字符串（Chromium/Edge 原生渲染）；lim 等下标改 munder。"""
    tex = _prepare_tex(tex)
    if not tex:
        raise ValueError('空公式')
    if _CHEM_RE.search(tex):
        return _katex_mathml(tex, display=display)
    raw = _tex2mathml(tex, display='block' if display else 'inline')
    root = etree.fromstring(raw.encode('utf-8'))

    def walk(el):
        for ch in list(el):
            walk(ch)
            if ch.tag == _M + 'msub' and len(ch) >= 2 and ch[0].tag == _M + 'mo' and (ch[0].text or '').strip() in LIMIT_UNDER:
                ch.tag = _M + 'munder'
            elif ch.tag == _M + 'msubsup' and len(ch) >= 3 and ch[0].tag == _M + 'mo' and (ch[0].text or '').strip() in LIMIT_UNDER:
                ch.tag = _M + 'munderover'
            elif display and ch.tag in (_M + 'msub', _M + 'msubsup') and len(ch) >= 2 and ch[0].tag == _M + 'mo' and (ch[0].text or '').strip() in LIMIT_DISPLAY:
                ch.tag = _M + ('munder' if ch.tag == _M + 'msub' else 'munderover')

    walk(root)
    return etree.tostring(root, encoding='unicode')


def omml_for(tex, display=False):
    """LaTeX → OMML 字符串（Word 原生公式）。

    inline 返回 `<m:oMath xmlns:m=...>…</m:oMath>`；display 返回
    `<m:oMathPara xmlns:m=...>…</m:oMathPara>`（居中独立公式段落里用）。
    """
    ml = mathml_for(tex, display=display)
    o = _m2o.convert(ml).strip()
    if not o.startswith('<m:oMath'):
        raise ValueError('OMML 转换结果不是 m:oMath')
    if display:
        return ('<m:oMathPara xmlns:m="%s"><m:oMathParaPr><m:jc m:val="center"/></m:oMathParaPr>%s</m:oMathPara>'
                % (OMML_NS, o))
    return o.replace('<m:oMath>', '<m:oMath xmlns:m="%s">' % OMML_NS, 1)


def replace_placeholders_html(s, texs):
    """把 `inline()` 里的占位符换成 MathML HTML；转换失败的公式回退成可读原文。"""
    import html as _html
    for i, tex in enumerate(texs):
        key = '\x00MATH%d\x00' % i
        if key not in s:
            continue
        try:
            mm = mathml_for(tex, display=False)
            rep = '<span class="math-inline">%s</span>' % mm
        except Exception:
            rep = '<span class="math-raw">%s</span>' % _html.escape('$' + tex + '$')
        s = s.replace(key, rep)
    return s
