# -*- coding: utf-8 -*-
"""build_docx.py — python-docx 直出通道（v9.0 对齐版）。

⚠️ 标准交付通道仍是 `md2html.py` → `convert_doc.py`（成品 PDF 走 `html2pdf.js`）。
   本脚本用于本机装了 python-docx、想直接出可编辑 docx 的场合；观感按
   `references/format.md` 的 v9.0 定稿实现：白底 + 左侧细线分层、双色
   （主色深蓝 #1F3864 / 强调砖红 #9C3A2E，色相必须不同）、booktabs 三线表、
   封面阶梯式且不排页码、正文左对齐、字号 19 / 14.5 / 12.5 / 11。

用法（位置参数，别写 --content）：
  python build_docx.py <content.md> <out.docx> <lin|calc|stat|c> <讲次> <标题> <英文标题> [副题]
"""
import re
from docx import Document
from docx.shared import Pt, Cm, RGBColor
from docx.enum.text import WD_ALIGN_PARAGRAPH
from docx.enum.section import WD_SECTION
from docx.enum.table import WD_TABLE_ALIGNMENT
from docx.oxml.ns import qn
from docx.oxml import OxmlElement, parse_xml
from mathrender import extract_math, omml_for

import datetime
import os
import sys
_argv = sys.argv[1:]
if len(_argv) < 6:
    print('用法: build_docx.py <content.md> <out.docx> <lin|calc|stat|c> <讲次> <标题> <英文标题> [副题]')
    sys.exit(2)
SRC = _argv[0]
OUT = _argv[1]
SUBJECT = _argv[2]
LEC_NO = _argv[3]
LEC_TITLE = _argv[4]
LEC_EN = _argv[5]
LEC_NOTE = _argv[6] if len(_argv) > 6 else ''
_P_SUBJECTS = {
    'lin': ('MATH1003 Linear Algebra', '线性代数'),
    'calc': ('MATH1123 Calculus', '微积分'),
    'stat': ('GFQR1023 Statistics', '统计学'),
    'c': ('C 语言一日一讲', 'C 语言一日一讲'),
}
KIDS = os.environ.get('BUILD_TONE') == 'kids'
if SUBJECT in _P_SUBJECTS:
    LABEL, HEADER = _P_SUBJECTS[SUBJECT]
elif KIDS:
    LABEL = '写给小朋友的数学小册子'
    HEADER = SUBJECT
else:
    # 无课件 K.x 或其它自定义主题：SUBJECT 传一个短标签即可，不逼塞进四科
    LABEL = '无课件自学讲义'
    HEADER = SUBJECT

# ---- v9.0 双色定稿：主色深蓝 + 强调砖红（必须不同色相，不能同色相加深）----
NAVY = RGBColor(0x1F, 0x38, 0x64)    # 主色：标题/徽章/三线/要点线/答案线/页号
BRICK = RGBColor(0x9C, 0x3A, 0x2E)   # 强调色：只给 ★ 与三块短引线
BODY = RGBColor(0x1A, 0x1F, 0x2A)    # 正文
GREY = RGBColor(0x5A, 0x62, 0x70)    # 辅助灰
KEY = NAVY                          # 重点 <<文字>> 用主色加粗
NAVY_HEX = '1F3864'
BRICK_HEX = '9C3A2E'
BORDER_HEX = 'D8DEE6'
CODE_BG = 'F2F4F7'
HEAD_FONT = '微软雅黑'
BODY_FONT = '宋体'

doc = Document()
sec = doc.sections[0]
sec.page_width = Cm(21.0); sec.page_height = Cm(29.7)
sec.left_margin = Cm(2.2); sec.right_margin = Cm(2.2)
sec.top_margin = Cm(2.2); sec.bottom_margin = Cm(2.2)
USABLE = 16.6


def set_font(run, name, size=None, bold=None, color=None, italic=None):
    run.font.name = name
    run._element.rPr.rFonts.set(qn('w:eastAsia'), name)
    if size is not None: run.font.size = Pt(size)
    if bold is not None: run.font.bold = bold
    if italic is not None: run.font.italic = italic
    if color is not None: run.font.color.rgb = color


def set_char_spacing(run, pt):
    """字间距（封面 kicker / 主标题拉开字距用）。"""
    rPr = run._element.get_or_add_rPr()
    el = OxmlElement('w:spacing'); el.set(qn('w:val'), str(int(pt * 20)))
    rPr.append(el)


def append_math(p, tex, display=False):
    """LaTeX → Word 原生 OMML 公式（m:oMath / m:oMathPara）；失败才退回可读文本。"""
    try:
        p._p.append(parse_xml(omml_for(tex, display=display)))
    except Exception:
        r = p.add_run('$' + tex + '$')
        set_font(r, 'Consolas', 9.5, False, BRICK)


def add_inline(p, text, size, bold, color, font, _texs=None):
    """行内标记：`<<重点>>` 主色加粗、`**加粗**`、`` `代码` ``。
    用 << >> 而非 [[ ]]，因为矩阵写法 [[1,2],[3,4]] 会被误判。
    `==高亮==` 已被用户否决，本通道不再支持。"""
    if _texs is None:
        text, _texs = extract_math(text)
    parts = re.split(r'(<<[^<>]+>>|\*\*[^*]+\*\*|`[^`]+`|\x00MATH\d+\x00)', text)
    for part in parts:
        if not part: continue
        if part.startswith('\x00MATH') and part.endswith('\x00'):
            try:
                append_math(p, _texs[int(part[5:-1])])
            except Exception:
                r = p.add_run('$' + _texs[int(part[5:-1])] + '$'); set_font(r, font, size, bold, color)
            continue
        if part.startswith('<<') and part.endswith('>>') and len(part) > 4:
            add_inline(p, part[2:-2], size, True, KEY, font, _texs=_texs)
        elif part.startswith('**') and part.endswith('**'):
            add_inline(p, part[2:-2], size, True, color, font, _texs=_texs)   # 递归：加粗里可嵌行内代码/重点
        elif part.startswith('`') and part.endswith('`'):
            r = p.add_run(part[1:-1]); set_font(r, 'Consolas', size - 0.5, bold, NAVY)
        else:
            r = p.add_run(part); set_font(r, font, size, bold, color)


INLINE_CODE = re.compile(r'`[^`\n]+`')


def protect_inline_code(s):
    """把行内代码整段换成占位符，避免推导行的括号切分把一对反引号拆散。"""
    spans = []

    def repl(m):
        spans.append(m.group(0))
        return '\x00CODE%d\x00' % (len(spans) - 1)

    return INLINE_CODE.sub(repl, s), spans


def restore_inline_code(s, spans):
    for i, span in enumerate(spans):
        s = s.replace('\x00CODE%d\x00' % i, span)
    return s


IT_NOTE_LINE = re.compile(r'^\s*(?:[-*]\s+)?@@IT:')


def add_par(text='', size=11, bold=False, color=BODY, font=BODY_FONT, align=None,
            before=0, after=6, line=1.6, indent=None):
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.space_before = Pt(before); pf.space_after = Pt(after); pf.line_spacing = line
    if indent is not None: pf.first_line_indent = Cm(indent)
    if align == 'center': p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    add_inline(p, text, size, bold, color, font)
    return p


def add_code_block(rows):
    """``` 围栏代码块：等宽 + 代码底 + 中性灰左线（v9.0：pre.cb）。"""
    rows = [r for r in rows]
    while rows and not rows[-1].strip():
        rows.pop()
    for k, ln in enumerate(rows):
        p = doc.add_paragraph()
        pf = p.paragraph_format
        pf.space_before = Pt(4 if k == 0 else 0)
        pf.space_after = Pt(7 if k == len(rows) - 1 else 0)
        pf.line_spacing = 1.35
        pf.left_indent = Cm(0.25)
        pf.keep_with_next = (k < len(rows) - 1)
        r = p.add_run(ln if ln.strip() else ' ')
        set_font(r, 'Consolas', 10, False, NAVY)
        shade_par(p, CODE_BG)
        border_par(p, BORDER_HEX, '16', ('left',))


def shade_par(par, fill):
    pPr = par._p.get_or_add_pPr()
    shd = OxmlElement('w:shd'); shd.set(qn('w:val'), 'clear'); shd.set(qn('w:color'), 'auto'); shd.set(qn('w:fill'), fill)
    pPr.append(shd)


def border_par(par, color=NAVY_HEX, sz='8', sides=('bottom',)):
    pPr = par._p.get_or_add_pPr()
    pbdr = OxmlElement('w:pBdr')
    for s in sides:
        el = OxmlElement(f'w:{s}')
        el.set(qn('w:val'), 'single'); el.set(qn('w:sz'), sz); el.set(qn('w:space'), '4'); el.set(qn('w:color'), color)
        pbdr.append(el)
    pPr.append(pbdr)


def cell_border(cell, top=None, bottom=None):
    """booktabs：只画横线，竖线一律 nil。top/bottom 传 (color, sz) 或 None。"""
    tcPr = cell._tc.get_or_add_tcPr()
    borders = OxmlElement('w:tcBorders')
    for edge, spec in (('top', top), ('left', None), ('bottom', bottom), ('right', None)):
        el = OxmlElement(f'w:{edge}')
        if spec is None:
            el.set(qn('w:val'), 'nil')
        else:
            color, sz = spec
            el.set(qn('w:val'), 'single'); el.set(qn('w:sz'), str(sz))
            el.set(qn('w:space'), '0'); el.set(qn('w:color'), color)
        borders.append(el)
    tcPr.append(borders)


H1_EN = {
    '一、这一讲在管什么': 'What this lecture is about',
    '二、逐页精讲': 'Page-by-page walkthrough',
    '二、逐点精讲': 'Point-by-point walkthrough',
    '三、本讲自测': 'Self-check',
    '三、方法判定': 'How to start a problem',
    '参考答案': 'Answers',
}


def add_h1(text):
    p = add_par(text, size=19, bold=True, color=NAVY, font=HEAD_FONT, before=22, after=12, line=1.3)
    border_par(p, NAVY_HEX, '12', ('bottom',))
    p.paragraph_format.left_indent = Cm(0.2)
    p.paragraph_format.keep_with_next = True
    en = None
    for k, v in H1_EN.items():
        if text.startswith(k):
            en = v
            break
    if en:
        e = add_par(en, size=9.5, color=GREY, after=6, line=1.1)
        e.paragraph_format.left_indent = Cm(0.2)
    return p


def add_h2(text):
    p = add_par('▎' + text, size=14.5, bold=True, color=NAVY, font=HEAD_FONT, before=16, after=8, line=1.35)
    p.paragraph_format.keep_with_next = True
    p.paragraph_format.left_indent = Cm(0.2)
    return p


def add_h3(text):
    """三块小标题：12.5pt 主色 + 砖红短引线（docx 用 ▍ 近似 md2html 的 h3::before）。"""
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.space_before = Pt(13); pf.space_after = Pt(5); pf.line_spacing = 1.3
    pf.keep_with_next = True
    r0 = p.add_run('▍'); set_font(r0, HEAD_FONT, 12.5, True, BRICK)
    add_inline(p, text, 12.5, True, NAVY, HEAD_FONT)
    return p


def add_table(rows):
    """booktabs 三线表：顶线 / 表头线 / 底线，无竖线、无斑马、表头无底色（v9.0）。"""
    rows = [r for r in rows if not re.match(r'^\s*\|?[\s|:\-]+\|?\s*$', r)]
    def split_cells(line):
        """代码跨度 `…` 里的竖线（如 `||`）与转义 `\\|` 不作分隔符；与 md2html.split_cells 一致。"""
        s = line.strip()
        cells, cur, in_code, i = [], [], False, 0
        while i < len(s):
            ch = s[i]
            if ch == '\\' and i + 1 < len(s) and s[i + 1] == '|':
                cur.append('|'); i += 2; continue
            if ch == '`':
                in_code = not in_code; cur.append(ch); i += 1; continue
            if ch == '|' and not in_code:
                cells.append(''.join(cur).strip()); cur = []; i += 1; continue
            cur.append(ch); i += 1
        cells.append(''.join(cur).strip())
        if cells and cells[0] == '' and s.startswith('|'):
            cells = cells[1:]
        if cells and cells[-1] == '' and s.endswith('|'):
            cells = cells[:-1]
        return cells
    header = split_cells(rows[0])
    body = [split_cells(r) for r in rows[1:]]
    ncols = len(header)
    t = doc.add_table(rows=1, cols=ncols)
    try:
        t.style = 'Normal Table'      # 不带样式边框，竖线由 cell_border 显式关掉
    except KeyError:
        pass
    t.alignment = WD_TABLE_ALIGNMENT.LEFT
    t.autofit = False
    ratios = [1.0 / ncols] * ncols
    if ncols == 3: ratios = [0.28, 0.34, 0.38]
    if ncols == 2: ratios = [0.30, 0.70]
    for ci in range(ncols):
        t.rows[0].cells[ci].width = Cm(USABLE * ratios[ci])
    # 表头：主色加粗、无底色、上下主色线
    for i, h in enumerate(header):
        cell = t.rows[0].cells[i]
        cell.text = ''
        p = cell.paragraphs[0]
        p.paragraph_format.space_after = Pt(1); p.paragraph_format.line_spacing = 1.35
        r = p.add_run(h); set_font(r, HEAD_FONT, 9.5, True, NAVY)
        cell_border(cell, top=(NAVY_HEX, 12), bottom=(NAVY_HEX, 8))
    trPr = t.rows[0]._tr.get_or_add_trPr()
    th = OxmlElement('w:tblHeader'); th.set(qn('w:val'), 'true'); trPr.append(th)
    last = len(body) - 1
    for ri, row in enumerate(body):
        cells = t.add_row().cells
        for i in range(ncols):
            val = row[i] if i < len(row) else ''
            cell = cells[i]
            cell.width = Cm(USABLE * ratios[i])
            cell.text = ''
            p = cell.paragraphs[0]
            p.paragraph_format.space_after = Pt(1); p.paragraph_format.line_spacing = 1.35
            parts = re.split(r'(\*\*[^*]+\*\*|`[^`]+`)', val)
            for part in parts:
                if not part: continue
                if part.startswith('**') and part.endswith('**'):
                    r = p.add_run(part[2:-2]); set_font(r, BODY_FONT, 9.5, True, BODY)
                elif part.startswith('`') and part.endswith('`'):
                    r = p.add_run(part[1:-1]); set_font(r, 'Consolas', 9, False, NAVY)
                else:
                    r = p.add_run(part); set_font(r, BODY_FONT, 9.5, False, BODY)
            bottom = (NAVY_HEX, 12) if ri == last else (BORDER_HEX, 4)
            cell_border(cell, top=None, bottom=bottom)
        trPr = t.rows[-1]._tr.get_or_add_trPr()
        cs = OxmlElement('w:cantSplit'); cs.set(qn('w:val'), 'true'); trPr.append(cs)


def add_takeaway(text):
    """`>` 本页要点：白底 + 主色左竖线（v9.0 takeaway，无色块）。"""
    p = add_par(text, size=10.5, color=BODY, before=6, after=10, line=1.6, indent=None)
    p.paragraph_format.left_indent = Cm(0.35)
    border_par(p, NAVY_HEX, '20', ('left',))
    return p


def add_italic_note(text):
    """英文题干旁的整句中文直译：斜体、小字、辅助灰、缩进。"""
    p = doc.add_paragraph()
    pf = p.paragraph_format
    pf.space_before = Pt(1); pf.space_after = Pt(6); pf.line_spacing = 1.35
    pf.left_indent = Cm(0.5)
    parts = re.split(r'(\*\*[^*]+\*\*|`[^`]+`)', text)
    for part in parts:
        if not part: continue
        if part.startswith('**') and part.endswith('**'):
            r = p.add_run(part[2:-2]); set_font(r, BODY_FONT, 9, True, GREY, italic=True)
        elif part.startswith('`') and part.endswith('`'):
            r = p.add_run(part[1:-1]); set_font(r, 'Consolas', 8.5, False, GREY, italic=True)
        else:
            r = p.add_run(part); set_font(r, BODY_FONT, 9, False, GREY, italic=True)
    return p


def add_case_title(text):
    """例题标题：主色加粗雅黑 + 与前文拉开距离，让每道题的起点一眼可见。"""
    p = add_par(text, size=10.5, bold=True, color=NAVY, font=HEAD_FONT, before=8, after=3, line=1.2)
    p.paragraph_format.keep_with_next = True
    return p


def add_bullet(text, level=0):
    mark = '· ' if level == 0 else '– '
    p = add_par(mark + text, size=11, color=BODY, after=4, line=1.45)
    p.paragraph_format.left_indent = Cm(0.4 + 0.55 * min(level, 2))
    return p


def add_footer(section):
    """正文页脚：居中页码（v9.0：封面不排页码，正文页码居中）。"""
    section.footer.is_linked_to_previous = False
    p = section.footer.paragraphs[0]
    p.alignment = WD_ALIGN_PARAGRAPH.CENTER
    r = p.add_run(); set_font(r, BODY_FONT, 9, False, GREY)
    f1 = OxmlElement('w:fldChar'); f1.set(qn('w:fldCharType'), 'begin')
    it = OxmlElement('w:instrText'); it.set(qn('xml:space'), 'preserve'); it.text = 'PAGE'
    f2 = OxmlElement('w:fldChar'); f2.set(qn('w:fldCharType'), 'end')
    r._r.append(f1); r._r.append(it); r._r.append(f2)


def cover_rule(width_cm, color, sz, after):
    """封面装饰线：居中、给定宽度的下边框段落。"""
    p = doc.add_paragraph()
    pf = p.paragraph_format
    side = (USABLE - width_cm) / 2
    pf.left_indent = Cm(side); pf.right_indent = Cm(side)
    pf.space_before = Pt(0); pf.space_after = Pt(after); pf.line_spacing = 1.0
    border_par(p, color, sz, ('bottom',))
    return p


# v2.7：正文提前读入，用于封面按实际内容生成使用提示；日期取当天，可用环境变量 BUILD_DATE 覆盖。
text = open(SRC, encoding='utf-8').read()
BUILD_DATE = os.environ.get('BUILD_DATE') or datetime.date.today().isoformat()


def cover():
    """v9.0 封面阶梯式：装饰线 + kicker + 28pt 主标题 + 斜体英文 + 细分隔 + 元信息。"""
    for _ in range(3):
        add_par('', after=0)
    cover_rule(3.4, NAVY_HEX, '20', 18)
    k = add_par(LABEL, align='center', size=11, color=GREY, after=8)
    for r in k.runs:
        set_char_spacing(r, 1.5)
    title_text = f'第 {LEC_NO} 讲　{LEC_TITLE}' if SUBJECT in _P_SUBJECTS else LEC_TITLE
    t = add_par(title_text, align='center', size=28, bold=True,
                color=NAVY, font=HEAD_FONT, after=8, line=1.2)
    for r in t.runs:
        set_char_spacing(r, 2)
    add_par(LEC_EN, align='center', size=13, color=GREY, font=HEAD_FONT, after=10, line=1.2).runs[0].font.italic = True
    if LEC_NOTE:
        add_par(LEC_NOTE, align='center', size=11, color=BODY, after=10, line=1.2)
    cover_rule(1.6, BORDER_HEX, '8', 16)
    add_par(BUILD_DATE, align='center', size=9.5, color=GREY, after=2)
    add_par('怎么读这本小册子' if KIDS else '怎么用这本讲义', size=11, bold=True, color=NAVY, font=HEAD_FONT, before=14, after=4)
    if SUBJECT in _P_SUBJECTS:
        tips = [
            '先读第一节的主线，知道这一讲在解决什么。',
            '每页按三块读：解释课件内容 → 推导 → 做一遍；推导是精读主体，式子后面的括号就是这一步的解释。',
            '推导先遮住式子自己推一遍；例题先遮住【解】自己做一遍，再对照答案找差在哪。',
            '符号第一次出现时括号里已有读法与人话解释，不必回头查表；正文标了「课件 P.x」可翻原课件对照。',
        ]
    elif KIDS:
        tips = [
            '这是一本给你自己看的小册子，不用先学方程。',
            '每一关都按「先看个小例子 → 自己算一算 → 换你来试」来读。',
            '遇到问题，先拿草稿纸算一算，再看后面的答案。',
            '书里的小口诀，读懂了就能用。',
        ]
    else:
        tips = [
            '先读「这一讲在管什么」，知道这一讲要解决什么、讲到哪为止。',
            '每节按三块读：先弄明白 → 推导 → 做一遍；推导是精读主体，括号就是这一步的解释。',
            '推导先遮住自己推一遍；例题先遮住【解】自己做一遍，再对照。',
            '符号和术语第一次出现时括号里已有人话解释，不必回头查表；做题前先看「方法判定」。',
        ]
    for t in tips:
        b = add_par('• ' + t, size=9.5, color=BODY, after=2.5, line=1.3)
        b.paragraph_format.left_indent = Cm(0.4)


cover()
body_sec = doc.add_section(WD_SECTION.NEW_PAGE)
body_sec.page_width = Cm(21.0); body_sec.page_height = Cm(29.7)
body_sec.left_margin = Cm(2.2); body_sec.right_margin = Cm(2.2)
body_sec.top_margin = Cm(2.2); body_sec.bottom_margin = Cm(2.2)
add_footer(body_sec)

lines = text.split('\n')
i = 0
in_table = []
in_tuidao = False    # v3.4：是否处于「推导」栏内部：式子顶格＋括号灰字＋中性灰左线
while i < len(lines):
    s = lines[i].rstrip()
    st_math = s.strip()
    if st_math.startswith('$$'):
        first = st_math[2:].strip()
        if first.endswith('$$') and len(first) >= 2:
            tex = first[:-2].strip(); i += 1
        else:
            buf = [first] if first else []
            i += 1
            while i < len(lines):
                cur = lines[i].strip()
                if cur.endswith('$$'):
                    tail = cur[:-2].strip()
                    if tail:
                        buf.append(tail)
                    i += 1
                    break
                buf.append(cur); i += 1
            tex = '\n'.join(buf).strip()
        p_math = add_par('', align='center', before=5, after=7, line=1.2)
        append_math(p_math, tex, display=True)
        continue
    if s.strip().startswith('```'):
        i += 1
        code_rows = []
        while i < len(lines) and not lines[i].strip().startswith('```'):
            code_rows.append(lines[i].rstrip())
            i += 1
        i += 1  # 跳过收尾围栏
        if code_rows:
            add_code_block(code_rows)
        continue
    if s.startswith('    ') and not re.match(r'^\s*(?:[-*+]\s|\d+[.)]\s|\||>)', s):
        cp = add_par(s.rstrip(), size=9, font='Consolas', color=NAVY, after=1, line=1.35)
        cp.paragraph_format.left_indent = Cm(0.25)
        shade_par(cp, CODE_BG)
        i += 1; continue
    if s.startswith('@@IMG:'):
        body = s[6:].rstrip('@')
        path, caption = body.split('|', 1)
        pic = doc.add_paragraph(); pic.alignment = WD_ALIGN_PARAGRAPH.CENTER
        pic.paragraph_format.space_before = Pt(6); pic.paragraph_format.space_after = Pt(2)
        pic.add_run().add_picture(path.strip(), width=Cm(10.5))
        add_par(caption.strip(), align='center', size=9, color=GREY, before=6, after=10)
        i += 1; continue
    # v4.3：与 md2html.py 统一——标准 markdown 图片语法，图注用下一行「图 ……」
    mi_img = re.match(r'^!\[[^\]]*\]\((.+?)\)\s*$', s)
    if mi_img:
        p = doc.add_paragraph(); p.alignment = WD_ALIGN_PARAGRAPH.CENTER
        p.paragraph_format.space_before = Pt(6); p.paragraph_format.space_after = Pt(2)
        p.add_run().add_picture(mi_img.group(1).strip(), width=Cm(10.5))
        i += 1; continue
    if s.startswith('图 '):
        add_par(s, align='center', size=9, color=GREY, before=0, after=8)
        i += 1; continue
    if s.startswith('|'):
        in_table.append(s); i += 1
        if i < len(lines) and lines[i].startswith('|'):
            continue
        add_table(in_table); in_table = []
        continue
    if not s.strip():
        i += 1; continue
    if s.startswith('# '):
        add_h1(s[2:].strip()); i += 1; continue
    if s.startswith('## '):
        in_tuidao = False
        add_h2(s[3:].strip()); i += 1; continue
    if s.startswith('### '):
        in_tuidao = s[4:].strip().startswith('推导')
        add_h3(s[4:].strip()); i += 1; continue
    if s.startswith('> '):
        add_takeaway(s[2:].strip()); i += 1; continue
    m_it = IT_NOTE_LINE.match(s)
    if m_it:
        # 容忍 `- @@IT:…` / `* @@IT:…` 列表写法，按斜体直译行渲染，不把列表符和标记漏进成品。
        add_italic_note(s[m_it.end():].strip()); i += 1; continue
    st = s.strip()
    if st.startswith('- ') or st.startswith('* '):
        ind = len(s) - len(s.lstrip())
        lv = 0 if ind == 0 else (1 if ind <= 3 else 2)
        add_bullet(st[2:].strip(), lv); i += 1; continue
    if re.match(r'^例题\s*(P?\.?\d|\d)', st):
        add_case_title(st); i += 1; continue
    # v9.0 判定顺序与 md2html 一致：★ 与例题四段标签必须先于推导行判定，
    # 否则行内同时含算符与中文括号的【解】/【答案】会被当成推导行吞掉。
    if st.startswith('★ 记住这一句'):
        p = add_par(st, bold=True, color=BRICK, before=4, after=6, indent=None)
        p.paragraph_format.left_indent = Cm(0.35)
        border_par(p, BRICK_HEX, '20', ('left',))
        i += 1; continue
    # 例题四段分类（v9.0）：【题目】描边框 / 【英文题干】灰小字 / 【答案】主色左线加粗
    if st.startswith('【题目】'):
        p = add_par(st, indent=None, before=4, after=4)
        border_par(p, BORDER_HEX, '6', ('top', 'left', 'bottom', 'right'))
        i += 1; continue
    if st.startswith('【英文题干】'):
        add_par(st, size=9.5, color=GREY, indent=None, before=2, after=2, line=1.5)
        i += 1; continue
    if st.startswith('【答案】'):
        p = add_par(st, bold=True, color=BODY, indent=None, before=5, after=10)
        p.paragraph_format.left_indent = Cm(0.35)
        border_par(p, NAVY_HEX, '16', ('left',))
        i += 1; continue
    # v3.4：推导栏「数学式＋括号解释」——式子顶格（不做首行缩进）、括号解释灰字、
    # 整组共用一条中性灰左线（相邻段同设置边框在 Word 里会连成一条）。
    # 判定与 six-items.py 的 count_formula_lines 同口径。
    if in_tuidao and re.search(r'[=＝]|⟹|⇒|→|≥|≤|≠|≈|⇔|≡|±|∈|⊂|∪|∩', st) \
            and re.search(r'[（(][^（()）]{2,60}[）)]', st):
        p = add_par('', indent=None, after=3, line=1.45)
        p.paragraph_format.left_indent = Cm(0.35)
        border_par(p, BORDER_HEX, '16', ('left',))
        # 行内代码含英文括号时不能参与切分：先保护整段 `...`，切完再还原交给 add_inline。
        protected, spans = protect_inline_code(st)
        parts = re.split(r'([（(][^（()）]{2,60}[）)])', protected)
        for part in parts:
            if not part:
                continue
            is_paren = bool(re.match(r'^[（(].*[）)]$', part))
            part = restore_inline_code(part, spans)
            if is_paren:
                add_inline(p, part, 11, False, GREY, BODY_FONT)
            else:
                add_inline(p, part, 11, False, BODY, BODY_FONT)
        i += 1; continue
    # 正文首行缩进 2 字符，与 HTML→docx 通道的 text-indent:2em 一致；
    # 【题目】【解】【思路】【答案】【诊断】等标签行顶格，不缩进。
    label_line = bool(re.match(r'^【(题目|英文题干|思路|解|答案|诊断)】', st))
    add_par(st, indent=None if label_line else 0.74)
    i += 1

doc.core_properties.title = f'{HEADER} 第 {LEC_NO} 讲 {LEC_TITLE}' + (f'（{LEC_NOTE}）' if LEC_NOTE else '')
doc.core_properties.author = '大肥鱼'
doc.save(OUT)
print('saved', OUT)
