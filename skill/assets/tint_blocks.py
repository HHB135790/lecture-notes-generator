# -*- coding: utf-8 -*-
"""tint_blocks.py — 给正文段落铺底色（v4.0 引入，**v7.0 起默认不用**）。

⚠️ 现行版式是 v9.0「白底 + 左侧细线分层、不用大面积色块」，docx 通道**不跑本脚本**。
   保留它只为特殊需要；默认色已改为白 `FFFFFF`（等于不铺），要色块必须显式传 `--color`。

历史口径（v4.0）：用户要"长段都要"——凡是没经过修饰的主要正文段落都铺，
标题（H1/H2/H3）、表格、图注、空段留白。

实现方式：HTML→docx 转换器不认段落 background，所以直接改 OOXML，给目标
<w:p> 的 pPr 加 <w:shd w:val="clear" w:color="auto" w:fill="<color>"/>。

用法：
  python tint_blocks.py 讲义.docx --color F0F6FC          # 显式给色才铺
  python tint_blocks.py 讲义.docx --color F0F6FC --blocks 推导
  --flush  段后距清零，让相邻正文段连成整片（默认保留原段距，形成细白缝）
"""
import argparse
import re
import shutil
import zipfile
from pathlib import Path

HEADING_NAMES = ('heading', 'title', 'toc')


def p_text(p):
    return ''.join(re.findall(r'<w:t[^>]*>(.*?)</w:t>', p, re.S)).strip()


def p_style(p):
    m = re.search(r'<w:pStyle w:val="([^"]+)"', p)
    return m.group(1) if m else None


def load_heading_ids(styles_xml):
    """styleId -> 是否标题（按样式名判断，不写死编号）。"""
    ids = {}
    for m in re.finditer(r'<w:style\b[^>]*w:styleId="([^"]+)"[^>]*>(.*?)</w:style>',
                         styles_xml, re.S):
        sid, body = m.group(1), m.group(2)
        nm = re.search(r'<w:name w:val="([^"]+)"', body)
        name = (nm.group(1) if nm else '').lower()
        ids[sid] = any(name.startswith(k) or k in name for k in HEADING_NAMES)
    return ids


def shade_par(p, color):
    p = re.sub(r'<w:shd[^/]*/>', '', p)
    shd = '<w:shd w:val="clear" w:color="auto" w:fill="%s"/>' % color
    if '<w:pPr>' not in p:
        return p.replace('<w:p>', '<w:p><w:pPr>' + shd + '</w:pPr>', 1)
    for anchor in ('<w:spacing', '<w:ind', '<w:jc', '</w:pPr>'):
        if anchor in p:
            return p.replace(anchor, shd + anchor, 1)
    return p


def pad_par(p, left=113, right=113):
    if '<w:ind' in p:
        p = re.sub(r'(<w:ind\b[^>]*?)\s+w:left="\d+"', r'\1', p)
        p = re.sub(r'(<w:ind\b[^>]*?)\s+w:right="\d+"', r'\1', p)
        return p.replace('<w:ind', '<w:ind w:left="%d" w:right="%d"' % (left, right), 1)
    return p.replace('</w:pPr>', '<w:ind w:left="%d" w:right="%d"/></w:pPr>' % (left, right), 1)


def zero_after(p):
    if 'w:after="' in p:
        return re.sub(r'w:after="\d+"', 'w:after="0"', p, count=1)
    return p


def table_spans(x):
    """返回所有 <w:tbl>...</w:tbl> 的字符区间，用来跳过表格内段落。"""
    spans = []
    for m in re.finditer(r'<w:tbl>.*?</w:tbl>', x, re.S):
        spans.append((m.start(), m.end()))
    return spans


def in_spans(pos, spans):
    return any(a <= pos < b for a, b in spans)


def tint(path: Path, color: str, blocks=None, flush=False):
    color = color.lstrip('#').upper()
    tmp = path.with_name(path.stem + "_blk_tmp")
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir()
    with zipfile.ZipFile(path) as z:
        z.extractall(tmp)
    doc = tmp / "word" / "document.xml"
    styles = tmp / "word" / "styles.xml"
    heading = load_heading_ids(styles.read_text(encoding="utf-8")) if styles.exists() else {}

    x = doc.read_text(encoding="utf-8")
    x = re.sub(r'<w:background[^/]*/>', '', x)      # 清掉可能的整页底，避免叠加
    spans = table_spans(x)

    parts = re.split(r'(<w:p\b.*?</w:p>)', x, flags=re.S)
    pos = 0
    active = False   # 仅 --blocks 模式使用
    n = 0
    for i, seg in enumerate(parts):
        seg_start = pos
        pos += len(seg)
        if not seg.startswith('<w:p'):
            continue
        txt = p_text(seg)
        st = p_style(seg)
        is_heading = bool(st and heading.get(st))
        if is_heading:
            # --blocks 模式：遇到同名标题开始铺，遇到任何标题结束
            active = bool(blocks) and blocks_set_match(txt, blocks)
            continue
        if in_spans(seg_start, spans):
            continue          # 表格单元格不铺，保持白底
        if not txt:
            continue          # 空段不铺
        if blocks and not active:
            continue          # --blocks 模式：不在目标段内
        seg2 = shade_par(seg, color)
        if flush:
            seg2 = zero_after(seg2)
        parts[i] = seg2
        n += 1
    doc.write_text(''.join(parts), encoding="utf-8")
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for f in sorted(tmp.rglob("*")):
            if f.is_file():
                z.write(f, f.relative_to(tmp).as_posix())
    shutil.rmtree(tmp)
    mode = "blocks:" + ",".join(blocks) if blocks else "all-body"
    print("tinted mode=%s color=#%s paragraphs=%d -> %s" % (mode, color, n, path))


def blocks_set_match(txt, blocks):
    return any(b in txt for b in blocks)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("docx")
    ap.add_argument("--color", default="FFFFFF")
    ap.add_argument("--blocks", default="", help="只铺指定 H3 段，逗号分隔；不填=全部正文段")
    ap.add_argument("--flush", action="store_true", help="段后距清零，让相邻段连成整片")
    a = ap.parse_args()
    blocks = [b.strip() for b in a.blocks.split(',') if b.strip()]
    tint(Path(a.docx), a.color, blocks or None, a.flush)


if __name__ == "__main__":
    main()
