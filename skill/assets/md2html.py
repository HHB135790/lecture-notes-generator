# -*- coding: utf-8 -*-
"""md2html.py — 讲义 content.md → HTML（供 workbuddy-docx convert_doc.py 转 docx）。

v3.4 起作为本 skill 的标准 HTML 通道脚本，替代「从上一讲复制 md2html_full.py 再手改」。
版式基线见 SKILL.md §6；推导栏「数学式＋括号解释」在这里落成 .dl（顶格、括号灰字）。

用法：
  python md2html.py --content content.md --out lecture.html \
      --cover-title "线性代数 · 第 5.5 讲" --cover-sub "标准正交集" \
      --cover-en "Orthonormal Sets" --cover-meta "MATH1003 · Chapter 5.5 · 中文详细讲义" \
      --cover-note "逐页三块版 v3.4 · 对应课件 13 页"
图片按 content.md 所在目录解析相对路径，base64 内嵌。
"""
import argparse
import base64
import html
import mimetypes
import re
from pathlib import Path
from mathrender import extract_math, mathml_for, replace_placeholders_html

CSS = '''
:root {
  /* 字体：正文宋体 / 标题黑体 / 等宽用于代码与页号 —— 全篇三族 */
  --ff-body: "SimSun", "宋体", serif; --ff-heading: "Microsoft YaHei", "微软雅黑", "SimHei", "黑体", sans-serif;
  --ff-mono: "Consolas", "Courier New", monospace;
  /* 字号阶梯：大节 > 页单元 > 三块 > 正文 > 小字（比例约 1.5:1.3:1） */
  --fs-h1: 19pt; --fs-h2: 14.5pt; --fs-h3: 12.5pt; --fs-body: 11pt; --fs-code: 10pt;
  --fs-table: 9.5pt; --fs-caption: 9pt;
  /* 语义配色（v9.0 A 深蓝+砖红）：主色深蓝管标题/徽章/三线，强调砖红只管★与引线，两色相拉开 */
  --color-text: #1A1F2A; --color-muted: #5A6270; --color-heading: #1F3864;
  --color-accent: #9C3A2E; --color-border: #D8DEE6;
  --color-code-bg: #F2F4F7;
  --lh-body: 1.6; --lh-code: 1.35; --spacing-paragraph: 6pt;
  --margin-page: 2.2cm; --page-content-width: 16.6cm;
}
@page { size: A4; margin: var(--margin-page); background: #FFFFFF; @bottom-center { content: counter(page); } }
@page cover { @bottom-center { content: none; } }
section[role="cover"] { page: cover; }
section[role="body"] { break-before: page; }
html { background: #FFFFFF; }
body { background: #FFFFFF; font-family: var(--ff-body); font-size: var(--fs-body); color: var(--color-text);
       line-height: var(--lh-body); max-width: var(--page-content-width); margin-left: auto; margin-right: auto; }
/* ---------- 封面：装饰线 + 拉开字距的阶梯 ---------- */
section[role="cover"] { text-align: center; }
.cover-wrap { margin-top: 5.4cm; }
.cover-line { width: 3.4cm; height: 2.5pt; background: var(--color-heading); margin: 0 auto 18pt; }
.cover-kicker { font-family: var(--ff-heading); font-size: 11pt; color: var(--color-muted);
                letter-spacing: 3pt; margin: 0 0 15pt; }
.cover-title { font-family: var(--ff-heading); font-size: 28pt; color: var(--color-heading);
               font-weight: bold; letter-spacing: 4pt; line-height: 1.2; margin: 0 0 8pt;
               border: none; padding: 0; page-break-before: avoid; page-break-after: avoid; }
.cover-en { font-family: var(--ff-heading); font-size: 13pt; color: var(--color-muted);
            font-style: italic; letter-spacing: 1pt; margin: 0 0 20pt; }
.cover-line.short { width: 1.6cm; height: 1pt; background: var(--color-border); margin: 0 auto 16pt; }
.cover-meta { font-size: 9.5pt; color: var(--color-muted); margin: 0 0 5pt; letter-spacing: 0.5pt; }
.cover-note { font-size: 9pt; color: var(--color-muted); margin: 0; }
/* ---------- 正文 ---------- */
p.bp { font-family: var(--ff-body); font-size: var(--fs-body); text-indent: 2em;
       margin-bottom: var(--spacing-paragraph); text-align: left; line-height: var(--lh-body); }
p.ni { text-indent: 0; }
/* 推导行：顶格、括号解释灰字（不要给 p.dl 加 padding-left，转换器会变成左竖线） */
p.dl { text-indent: 0; margin: 0 0 3pt 0; line-height: 1.55; }
p.dl span.pn { color: var(--color-muted); }
/* 本页要点（> 引用）：主色左竖线（v9.0 起白底、无色块），成品 PDF 的线型见 CSS_TINT */
p.takeaway { text-indent: 0; font-size: 10.5pt; line-height: 1.6; margin: 5pt 0 10pt 0; }
/* ★重点句：砖红唯一强调色 */
p.star { text-indent: 0; color: var(--color-accent); font-weight: bold; line-height: 1.5;
         margin: 6pt 0 10pt 0; }
/* 例题四段 */
p.exhead { text-indent: 0; font-weight: bold; color: var(--color-heading); margin: 10pt 0 6pt 0; }
p.exq { text-indent: 0; border: 0.8pt solid var(--color-border); border-radius: 5px;
        padding: 7pt 10pt; margin: 5pt 0 6pt 0; line-height: 1.6; }
p.exen { text-indent: 0; color: var(--color-muted); font-size: 9.5pt; margin: 2pt 0; line-height: 1.5; }
p.exidea { text-indent: 0; margin: 5pt 0; }
p.exsol { text-indent: 0; margin: 5pt 0; line-height: 1.6; }
p.exans { text-indent: 0; margin: 5pt 0 10pt 0; font-weight: bold; line-height: 1.6; }
p.fig { text-align: center; margin: 6pt 0 2pt 0; }
p.fig img { width: 10.5cm; max-width: 100%; }
p.fig-cap { font-size: var(--fs-caption); color: var(--color-muted); text-align: center;
            margin: 2pt 0 8pt 0; line-height: var(--lh-code); }
/* ---------- 标题：徽章 + 线 ---------- */
h1 { font-family: var(--ff-heading); font-size: var(--fs-h1); color: var(--color-heading);
     font-weight: bold; margin: 22pt 0 12pt 0; line-height: 1.3;
     border-bottom: 2.5pt solid var(--color-heading); padding-bottom: 6pt;
     page-break-after: avoid; }
h1 .h1num { display: inline-block; background: var(--color-heading); color: #FFFFFF;
            font-size: 0.82em; padding: 1pt 11pt 2pt; border-radius: 4px;
            margin-right: 12pt; letter-spacing: 1pt; }
h2 { font-family: var(--ff-heading); font-size: var(--fs-h2); color: var(--color-heading);
     font-weight: bold; margin: 16pt 0 8pt 0; line-height: 1.35; page-break-after: avoid; }
h2 .pnum { display: inline-block; background: #E7EAF0; color: var(--color-heading);
           font-family: var(--ff-mono); font-size: 0.7em; font-weight: bold;
           padding: 2pt 8pt; border-radius: 3px; margin-right: 9pt;
           letter-spacing: 0.4pt; vertical-align: 1.5pt; }
h3 { font-family: var(--ff-heading); font-size: var(--fs-h3); color: var(--color-heading);
     font-weight: bold; margin: 13pt 0 5pt 0; line-height: 1.3; letter-spacing: 0.5pt;
     page-break-after: avoid; }
h3::before { content: ""; display: inline-block; width: 15pt; height: 2.5pt;
             background: var(--color-accent); margin-right: 8pt; vertical-align: middle; }
h4 { font-family: var(--ff-heading); font-size: var(--fs-body); color: var(--color-text);
     font-weight: bold; margin: 8pt 0 4pt 0; line-height: 1.3; page-break-after: avoid; }
pre.cb { font-family: var(--ff-mono); font-size: var(--fs-code); background: var(--color-code-bg);
         border-left: 2pt solid var(--color-border); padding: 6pt 8pt; white-space: pre-wrap;
         line-height: var(--lh-code); margin: 6pt 0 8pt 0;
         page-break-inside: avoid; break-inside: avoid; }
code.ic { font-family: var(--ff-mono); font-size: var(--fs-code); color: var(--color-heading); }
/* ---------- 表格：booktabs 三线表 ---------- */
table.tb { border-collapse: collapse; width: 100%; margin: 8pt 0; }
table.tb th, table.tb td { border: none; border-bottom: 0.5pt solid var(--color-border);
         padding: 5pt 6pt; font-size: var(--fs-table); vertical-align: top; line-height: var(--lh-code); }
table.tb thead th { border-top: 1.2pt solid var(--color-heading); border-bottom: 0.8pt solid var(--color-heading);
         background: none; color: var(--color-heading); font-family: var(--ff-heading);
         font-weight: bold; text-align: left; }
table.tb tbody tr:last-child td { border-bottom: 1.2pt solid var(--color-heading); }
table.tb tr { page-break-inside: avoid; }
.strong { font-weight: bold; color: var(--color-heading); }
.italic-note { font-style: italic; font-size: var(--fs-caption); color: var(--color-muted); }
/* 数学公式：MathML 由 Edge/Chromium 原生排版；分数横线、根号、lim 下标在正下方 */
.math-inline { display: inline; margin: 0 1px; font-size: 1em; }
.math-inline math { font-family: 'Cambria Math', 'STIX Two Math', 'Times New Roman', serif; }
.math-display { display: block; text-align: center; margin: 9pt 0 9pt 0; overflow: visible; }
.math-display math { font-family: 'Cambria Math', 'STIX Two Math', 'Times New Roman', serif; font-size: 1.08em; }
.math-raw { font-family: var(--ff-mono); font-size: 0.94em; color: var(--color-accent); }
'''

# v4.3.6：补独立的 < >（单侧假设、拒绝域大量在用）。此前只有 six-items 补过，
# md2html 漏了——含 `Z < −Z_α` 的行不被认作推导行，整段掉出推导框（Ch9 P.11 实测）。
# `->` 箭头仍排除；content.md 不含 HTML 标签（注释由抽取阶段消化），无需剥标签。
MATH_OP = re.compile(r'[=＝<]|(?<!-)>|⟹|⇒|→|≥|≤|≠|≈|⇔|≡|±|∈|⊂|∪|∩')
# v4.3.6：允许一层嵌套——术语首现的双语括注会写成「（中文（english）：解释）」，
# 旧式 [^（()）]{2,60} 只匹配到内层纯英文括号，整行被判成"无中文解释"而掉出推导框。
PAREN = re.compile(r'([（(](?:[^（()）]|[（(][^（()）]{1,40}[）)]){2,60}[）)])')
# v4.3.6：与 six-items 对齐——判定前先剥 HTML 片段。否则正文里一个 `<br>`
# 会让 md2html 因 `<` 判成推导行、而 six-items 剥掉后判成普通行，两边结论相反。
# 只用于判定（probe），渲染仍走原文，别把标签删了。
HTML_TAG = re.compile(r'<!--.*?-->|<[A-Za-z/!][^<>]{0,200}>')


def inline(s):
    s, _math_tex = extract_math(s)
    s = html.escape(s)
    s = re.sub(r'<<(.+?)>>', r'<span class="strong">\1</span>', s)
    s = re.sub(r'\*\*(.+?)\*\*', r'<span class="strong">\1</span>', s)
    s = re.sub(r'`([^`]+)`', r'<code class="ic">\1</code>', s)
    return replace_placeholders_html(s, _math_tex)


INLINE_CODE = re.compile(r'`[^`\n]+`')


def protect_inline_code(s):
    """把行内代码整段换成占位符，避免括号切分把 `...` 的一对反引号拆散。"""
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


def derivation_line(s):
    """v3.4 推导行：含数学算符且带括号解释 → 顶格 + 括号灰字。

    v4.3.6：解释括号同时认「含中文」与「含英文术语（≥2 字母）」——
    术语首现的双语括注 `（standard error）` 本身是英文，按旧口径整行会
    掉出推导框（Ch9 P.12 实测），而 glossary 又强制要求它存在，两者必须共存。
    判定走剥掉 HTML 的 probe，与 six-items 同口径；渲染仍用原文。
    """
    probe = HTML_TAG.sub(' ', s)
    if not MATH_OP.search(probe):
        return None
    if not any(re.search(r'[\u4e00-\u9fff]', m) or re.search(r'[A-Za-z]{2,}', m)
               for m in PAREN.findall(probe)):
        return None
    # 行内代码里的英文括号（println(...)、String[] args、if (...) 等）不能参与括号切分；
    # 先把整段 `...` 保护起来，切完再还原，否则一对反引号会被拆成单边留在正文里。
    protected, spans = protect_inline_code(s)
    parts = PAREN.split(protected)
    out = []
    for p in parts:
        if not p:
            continue
        if PAREN.fullmatch(p):
            out.append(f'<span class="pn">{inline(restore_inline_code(p, spans))}</span>')
        else:
            out.append(inline(restore_inline_code(p, spans)))
    return '<p class="dl">' + ''.join(out) + '</p>'


def split_cells(line):
    """拆分 Markdown 表格行：代码跨度 `…` 里的竖线（如 Java/Shell 的 `||`）和 `\\|` 不当分隔符。"""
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


def convert(lines, base_dir):
    out, i, n = [], 0, len(lines)
    while i < n:
        ln = lines[i]
        s = ln.strip()
        if not s:
            i += 1
            continue
        if s.startswith('$$'):
            first = s[2:].strip()
            if first.endswith('$$') and len(first) >= 2:
                tex = first[:-2].strip(); i += 1
            else:
                buf = [first] if first else []
                i += 1
                while i < n:
                    cur = lines[i].strip()
                    if cur.endswith('$$'):
                        tail = cur[:-2].strip()
                        if tail:
                            buf.append(tail)
                        i += 1
                        break
                    buf.append(cur); i += 1
                tex = '\n'.join(buf).strip()
            try:
                out.append('<div class="math-display">' + mathml_for(tex, display=True) + '</div>')
            except Exception:
                out.append('<p class="bp ni"><span class="math-raw">' + html.escape('$$' + tex + '$$') + '</span></p>')
            continue
        m = re.match(r'^(#{1,4})\s+(.*)$', ln)
        if m:
            lvl = len(m.group(1))
            txt = m.group(2)
            if lvl == 1:
                # v6.0：拆出「一、二、…」中文序号做成方块徽章
                mm = re.match(r'^([一二三四五六七八九十]+)、\s*(.*)$', txt)
                if mm:
                    out.append(f'<h1><span class="h1num">{mm.group(1)}</span>{inline(mm.group(2))}</h1>')
                else:
                    out.append(f'<h1>{inline(txt)}</h1>')
            elif lvl == 2:
                # v6.0：拆出 P.x / 0.x 页号做成等宽徽章
                mm = re.match(r'^(P\.\d+|\d+\.\d+)\s+(.*)$', txt)
                if mm:
                    out.append(f'<h2><span class="pnum">{mm.group(1)}</span>{inline(mm.group(2))}</h2>')
                else:
                    out.append(f'<h2>{inline(txt)}</h2>')
            else:
                out.append(f'<h{lvl}>{inline(txt)}</h{lvl}>')
            i += 1
            continue
        mi = re.match(r'^!\[[^\]]*\]\((.+?)\)\s*$', s)
        mim = re.match(r'^@@IMG:(.+?)(?:\|(.*))?$', s)   # v4.3：兼容 build_docx 的老写法
        if mi or mim:
            rel = (mi.group(1) if mi else mim.group(1)).strip()
            cap = (mim.group(2) or '').strip() if mim else ''
            fp = (base_dir / rel).resolve()
            if fp.exists():
                b64 = base64.b64encode(fp.read_bytes()).decode()
                mime = mimetypes.guess_type(str(fp))[0] or 'image/png'
                out.append(f'<p class="fig"><img src="data:{mime};base64,{b64}"/></p>')
            else:
                out.append(f'<p class="bp ni">（图片缺失：{rel}）</p>')
            if cap:
                out.append(f'<p class="bp ni fig-cap">{inline(cap)}</p>')
            i += 1
            continue
        if s.startswith('|') and i + 1 < n and re.match(r'^\|[\s\-:|]+\|$', lines[i + 1].strip()):
            hdr = split_cells(s)
            i += 2
            rows = []
            while i < n and lines[i].strip().startswith('|'):
                rows.append(split_cells(lines[i]))
                i += 1
            th = ''.join(f'<th>{inline(c).replace("权重", "权&nbsp;重")}</th>' for c in hdr)
            tb = ''.join('<tr>' + ''.join(f'<td>{inline(c)}</td>' for c in r) + '</tr>' for r in rows)
            out.append(f'<table class="tb"><thead><tr>{th}</tr></thead><tbody>{tb}</tbody></table>')
            continue
        if s.startswith('```'):
            i += 1
            buf = []
            while i < n and not lines[i].strip().startswith('```'):
                buf.append(lines[i]); i += 1
            i += 1
            out.append('<pre class="cb">' + html.escape('\n'.join(buf)) + '</pre>')
            continue
        m_it = IT_NOTE_LINE.match(s)
        if m_it:
            # 容忍模型把直译行写成列表项（`- @@IT:…` / `* @@IT:…`），只渲染「整句直译：…」，
            # 不把列表圆点和 @@IT 标记漏到成品里。
            out.append('<p class="bp italic-note ni">' + inline(s[m_it.end():]) + '</p>')
            i += 1
            continue
        if re.match(r'^例题\s*(P?\.?\d|\d)', s):
            out.append('<p class="bp ni strong">' + inline(s) + '</p>')
            i += 1
            continue
        # v3.4：旧四项编号小标题已废弃，遇到按普通段落处理并保留文字（提示作者清理）
        mi = re.match(r'^(\d+\.)\s*\*\*([^*]+)\*\*\s*[：:]\s*(.*)$', s)
        if mi:
            out.append('<p class="bp ni strong">' + inline(mi.group(0)) + '</p>')
            i += 1
            continue
        if s.startswith('图 '):
            out.append('<p class="bp ni fig-cap">' + inline(s) + '</p>')
            i += 1
            continue
        if s.startswith('★ 记住这一句'):
            out.append('<p class="star">' + inline(s) + '</p>')
            i += 1
            continue
        # v9.0 修：要点（>）与例题四段（【…】）必须先于推导行判定。
        # 旧顺序把它们放在 derivation_line 之后，凡是行内同时含算符与中文括号的
        # 【解】/【答案】/`>` 行会被当成推导行吞掉（6.3 实测丢了 1 条【解】1 条【答案】）。
        if s.startswith('> '):
            out.append('<p class="takeaway">' + inline(s.lstrip('> ').strip()) + '</p>')
            i += 1
            continue
        if s.startswith('【'):
            if s.startswith('【题目】'):
                out.append('<p class="exq">' + inline(s) + '</p>')
            elif s.startswith('【英文题干】'):
                out.append('<p class="exen">' + inline(s) + '</p>')
            elif s.startswith('【思路】'):
                out.append('<p class="exidea">' + inline(s) + '</p>')
            elif s.startswith('【答案】'):
                out.append('<p class="exans">' + inline(s) + '</p>')
            elif s.startswith('【解】'):
                out.append('<p class="exsol">' + inline(s) + '</p>')
            else:
                out.append('<p class="bp ni">' + inline(s) + '</p>')
            i += 1
            continue
        dl = derivation_line(s)
        if dl:
            # v4.5：连续推导行合并进一个 <div class="dlg">，共用一个蓝框，
            # 不再每行一个带白缝的独立蓝条；组内的 dl 由 CSS 取消各自背景。
            group = [dl]
            i += 1
            while i < n:
                nxt_raw = lines[i].strip()
                # 组内只收真正的推导行：结构性行（标题/要点/标签/表/代码/图注）一律断开
                if nxt_raw.startswith(('>', '【', '★', '#', '|', '```', '图 ', '@@IT:', '@@IMG:', '$$')) or IT_NOTE_LINE.match(nxt_raw):
                    break
                nxt = derivation_line(nxt_raw)
                if not nxt:
                    break
                group.append(nxt)
                i += 1
            out.append('<div class="dlg">' + ''.join(group) + '</div>')
            continue
        out.append('<p class="bp">' + inline(s) + '</p>')
        i += 1
    return out


CSS_TINT = '''
/* 成品 PDF 专用（不进 docx 源，避免 padding 改变行宽）。
   白底 + 左侧细线分层：不用大面积色块（印出发闷、像网页），细线在任何打印条件下都清楚。
   线色语义：要点/答案=主色(dark blue)、★=强调色(brick red)、推导=中性边框灰。 */
html, body { -webkit-print-color-adjust: exact; print-color-adjust: exact; }
p.bp { background: none; padding: 0; }
/* 本页要点：主色(深蓝)左竖线 */
p.takeaway { background: none; border-left: 2.5pt solid var(--color-heading);
             padding: 2pt 0 2pt 10pt; margin: 6pt 0 10pt 0; }
/* ★重点：强调色(砖红)左竖线 —— 与主色不同色相，层次才分得开 */
p.star { background: none; border-left: 2.5pt solid var(--color-accent);
         padding: 2pt 0 2pt 10pt; }
/* 答案：主色(深蓝)细左线 */
p.exans { background: none; border-left: 2pt solid var(--color-heading);
          padding: 2pt 0 2pt 10pt; }
/* 推导组：中性边框灰细左线 */
div.dlg { background: none; border-left: 2pt solid var(--color-border);
          padding: 2pt 0 2pt 10pt; margin: 5pt 0 9pt 0; }
div.dlg p.dl { background: none; padding: 0; margin: 0; }
p.fig-cap { background: none; padding: 0; }
p.fig { background: none; }
p.exq { background: none; }
'''


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--content', required=True)
    ap.add_argument('--out', required=True)
    ap.add_argument('--cover-title', default='')
    ap.add_argument('--cover-sub', default='')
    ap.add_argument('--cover-en', default='')
    ap.add_argument('--cover-meta', default='')
    ap.add_argument('--cover-note', default='')
    ap.add_argument('--no-print-html', action='store_true', help='不生成 *.print.html')
    a = ap.parse_args()
    src = Path(a.content).resolve()
    body = convert(src.read_text(encoding='utf-8').split('\n'), src.parent)
    # v6.0 封面：装饰线 + 拉开字距 kicker + 大字主标题 + 斜体英文 + 细分隔 + 元信息
    cv = []
    cv.append('<div class="cover-wrap">')
    cv.append('<div class="cover-line"></div>')
    if a.cover_title:
        cv.append(f'<p class="cover-kicker">{html.escape(a.cover_title)}</p>')
    if a.cover_sub:
        cv.append(f'<h1 class="cover-title">{html.escape(a.cover_sub)}</h1>')
    if a.cover_en:
        cv.append(f'<p class="cover-en">{html.escape(a.cover_en)}</p>')
    cv.append('<div class="cover-line short"></div>')
    if a.cover_meta:
        cv.append(f'<p class="cover-meta">{html.escape(a.cover_meta)}</p>')
    if a.cover_note:
        cv.append(f'<p class="cover-note">{html.escape(a.cover_note)}</p>')
    cv.append('</div>')
    cover = '<section role="cover">' + ''.join(cv) + '</section>'

    def render(css):
        return ('<!DOCTYPE html><html lang="zh-CN"><head><meta charset="utf-8">'
                '<meta name="docx-page-size" content="A4">'
                f'<title>{html.escape(a.cover_title or "讲义")}</title>'
                f'<style>{css}</style></head><body>{cover}'
                '<section role="body" data-page-restart="1">'
                + chr(10).join(body) +
                '</section></body></html>')

    doc = render(CSS)
    Path(a.out).write_text(doc, encoding='utf-8')
    print('WROTE', a.out, len(doc))
    if not a.no_print_html:
        outp = Path(a.out).with_suffix('.print.html')
        outp.write_text(render(CSS + CSS_TINT), encoding='utf-8')
        print('WROTE', outp, '(print: 白底 + 左侧细线，供 html2pdf.js 出片)')


if __name__ == '__main__':
    main()
