# -*- coding: utf-8 -*-
"""read_materials.py — K.x / P.x 通用补充材料读取助手。

读 materials/（或给定目录/文件）里的 PDF/PPTX/DOCX/TXT/MD/图片，抽文本到
`materials_txt/S#.txt`，并写内部清单 `materials.md`（S#｜文件名｜类型｜可读页/题范围｜读取状态｜用来干什么）。
无课件 K.x 把它叫「佐证材料」；有课件 P.x 把它叫「补充材料」，课件仍是主锚点。
- PDF 用 PyMuPDF；无文字页用 Tesseract 中文 OCR 兜底（需本机 tesseract + chi_sim）。
- 图片用 Tesseract OCR（默认 chi_sim+eng；tessdata 在 Tesseract 标准安装目录，或用环境变量 FIGKIT_TESSDATA 指定）。
- 整份没读出文字 → `unreadable`（脚本返回 2）；部分页没读出 → `partial`（只可引用读到页）。

用法：
  python read_materials.py [--dir materials] [--workdir .] [--ocr / --no-ocr]
退出码：0 全部 ok/partial；2 有 unreadable；1 参数/运行错误。
"""
from __future__ import annotations
import argparse
import io
import os
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path

try:
    sys.stdout.reconfigure(encoding='utf-8')
    sys.stderr.reconfigure(encoding='utf-8')
except Exception:
    pass

IMG_EXT = {'.png', '.jpg', '.jpeg', '.bmp', '.webp', '.gif', '.tif', '.tiff'}
TEXT_EXT = {'.txt', '.md', '.markdown'}
DEFAULT_TESS = r'C:\Program Files\Tesseract-OCR\tesseract.exe'
DEFAULT_TESSDATA = r'C:\Program Files\Tesseract-OCR\tessdata'


def ocr_image(img_path, lang='chi_sim+eng'):
    tess = os.environ.get('FIGKIT_TESSERACT') or DEFAULT_TESS
    tessdata = os.environ.get('FIGKIT_TESSDATA') or DEFAULT_TESSDATA
    if not Path(tess).is_file():
        raise RuntimeError('找不到 Tesseract：' + tess)
    cmd = [tess, str(img_path), 'stdout', '-l', lang, '--tessdata-dir', tessdata, '--psm', '6']
    r = subprocess.run(cmd, capture_output=True, timeout=90)
    if r.returncode != 0:
        raise RuntimeError((r.stderr or b'').decode('utf-8', 'replace')[:300] or 'tesseract failed')
    return (r.stdout or b'').decode('utf-8', 'replace').strip()


def guess_type(name):
    low = name.lower()
    if any(k in low for k in ['课标', '考纲', '大纲']):
        return '课标/考纲'
    if any(k in low for k in ['真题', '试卷', '试题', '习题', '题']):
        return '真题/习题'
    if any(k in low for k in ['论文', 'paper', '文献']):
        return '论文'
    if any(k in low for k in ['笔记', 'note']):
        return '课堂笔记'
    if any(k in low for k in ['教材', '课本', 'textbook']):
        return '教材/讲义'
    return '未分类'


def read_pdf(path, enable_ocr=True):
    import fitz
    doc = fitz.open(str(path))
    chunks, pages_ok, pages_bad = [], [], []
    for i, page in enumerate(doc, 1):
        txt = (page.get_text('text') or '').strip()
        if len(txt) >= 8:
            pages_ok.append(i)
        elif enable_ocr:
            tmp = None
            try:
                pix = page.get_pixmap(dpi=200, colorspace=fitz.csGRAY)
                fd, tmp = tempfile.mkstemp(suffix='.png')
                os.close(fd)
                pix.save(tmp)
                ocr = ocr_image(tmp)
                if len(ocr) >= 8:
                    txt = ocr
                    pages_ok.append(i)
                else:
                    pages_bad.append(i)
            except Exception:
                pages_bad.append(i)
            finally:
                if tmp and os.path.exists(tmp):
                    try:
                        os.remove(tmp)
                    except Exception:
                        pass
        else:
            pages_bad.append(i)
        if txt:
            chunks.append(f'===== PAGE {i} =====\n{txt}')
    total_pages = doc.page_count
    doc.close()
    text = '\n\n'.join(chunks).strip()
    if not text:
        return text, 'unreadable', '无可读文字', 0, total_pages
    status = 'ok' if not pages_bad else 'partial'
    return text, status, ('P.1–P.%d' % total_pages if not pages_bad else range_str(pages_ok)), len(pages_ok), total_pages


def range_str(nums):
    if not nums:
        return '无'
    nums = sorted(nums)
    parts, start, prev = [], nums[0], nums[0]
    for n in nums[1:] + [None]:
        if n is not None and n == prev + 1:
            prev = n
            continue
        parts.append(f'P.{start}' if start == prev else f'P.{start}–P.{prev}')
        if n is not None:
            start = prev = n
    return '、'.join(parts)


def read_docx(path):
    import docx
    d = docx.Document(str(path))
    lines = []
    for p in d.paragraphs:
        if p.text.strip():
            lines.append(p.text.strip())
    for t in d.tables:
        for row in t.rows:
            cells = [c.text.strip() for c in row.cells]
            if any(cells):
                lines.append(' | '.join(cells))
    text = '\n'.join(lines).strip()
    return text, ('ok' if len(text) >= 10 else 'unreadable'), ('全文' if len(text) >= 10 else '无可读文字')


def read_pptx(path):
    from pptx import Presentation
    prs = Presentation(str(path))
    chunks, ok, bad = [], [], []
    for i, slide in enumerate(prs.slides, 1):
        lines = []
        for shape in slide.shapes:
            if getattr(shape, 'has_text_frame', False):
                t = (shape.text_frame.text or '').strip()
                if t:
                    lines.append(t)
            if getattr(shape, 'has_table', False):
                for row in shape.table.rows:
                    vals = [c.text.strip() for c in row.cells]
                    if any(vals):
                        lines.append(' | '.join(vals))
        if getattr(slide, 'has_notes_slide', False):
            try:
                nt = slide.notes_slide.notes_text_frame.text.strip()
                if nt:
                    lines.append('[备注] ' + nt)
            except Exception:
                pass
        txt = '\n'.join(lines).strip()
        if len(txt) >= 5:
            ok.append(i)
            chunks.append(f'===== SLIDE {i} =====\n{txt}')
        else:
            bad.append(i)
    text = '\n\n'.join(chunks).strip()
    if not text:
        return text, 'unreadable', '无可读文字'
    status = 'ok' if not bad else 'partial'
    return text, status, ('幻灯片 1–%d' % len(prs.slides) if not bad else '、'.join('第 %d 页' % i for i in ok))


def read_text(path):
    raw = path.read_bytes()
    for enc in ('utf-8-sig', 'utf-8', 'gb18030'):
        try:
            t = raw.decode(enc).strip()
            break
        except UnicodeDecodeError:
            t = ''
    return t, ('ok' if len(t) >= 3 else 'unreadable'), '全文'


def read_image(path, enable_ocr=True):
    if not enable_ocr:
        return '', 'unreadable', '未开启 OCR'
    try:
        t = ocr_image(path).strip()
    except Exception as e:
        return '', 'unreadable', 'OCR 失败：' + str(e)[:80]
    return t, ('ok' if len(t) >= 4 else 'unreadable'), ('OCR 全文' if len(t) >= 4 else 'OCR 没读出文字')


def read_one(path, enable_ocr=True):
    ext = path.suffix.lower()
    if ext == '.pdf':
        return read_pdf(path, enable_ocr)
    if ext == '.docx':
        text, status, rng = read_docx(path)
        return text, status, rng, (1 if status != 'unreadable' else 0), 1
    if ext == '.pptx':
        text, status, rng = read_pptx(path)
        return text, status, rng, (0 if status == 'unreadable' else 1), 1
    if ext in TEXT_EXT:
        text, status, rng = read_text(path)
        return text, status, rng, (1 if status != 'unreadable' else 0), 1
    if ext in IMG_EXT:
        text, status, rng = read_image(path, enable_ocr)
        return text, status, rng, (1 if status != 'unreadable' else 0), 1
    if ext == '.doc':
        return '', 'unreadable', '老 .doc 不支持，请另存为 .docx 或 PDF', 0, 1
    return '', 'unreadable', '不支持的格式 ' + ext, 0, 1


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('--dir', default='materials', help='材料目录（默认当前目录下 materials/）')
    ap.add_argument('--workdir', default='.', help='输出 materials.md 与 materials_txt/ 的目录（默认当前目录）')
    ap.add_argument('--files', nargs='*', default=None, help='直接给若干文件（不给则扫描 --dir）')
    ap.add_argument('--no-ocr', action='store_true', help='关掉图片/扫描 PDF 的 OCR')
    ap.add_argument('--ocr-lang', default='chi_sim+eng')
    a = ap.parse_args(argv)
    work = Path(a.workdir).resolve()
    files = [Path(f).resolve() for f in a.files] if a.files else sorted([p for p in (work / a.dir).glob('*') if p.is_file() and not p.name.startswith('~$') and not p.name.startswith('.')])
    if not files:
        print('没有找到佐证材料文件。')
        return 1
    outdir = work / 'materials_txt'
    outdir.mkdir(parents=True, exist_ok=True)
    rows = []
    unreadable = []
    for i, p in enumerate(files, 1):
        sid = 'S%d' % i
        try:
            text, status, rng, _, _ = read_one(p, enable_ocr=not a.no_ocr)
        except Exception as e:
            text, status, rng = '', 'unreadable', '读取异常：' + str(e)[:80]
        (outdir / (sid + '.txt')).write_text(text or '', encoding='utf-8')
        typ = guess_type(p.name)
        rows.append((sid, p.name, typ, rng if status != 'unreadable' else '无', status, '待判定'))
        if status == 'unreadable':
            unreadable.append((sid, p.name, rng))
        print(f'{sid} {p.name} -> {status} ({len(text)} chars, {rng})')
    lines = ['# 材料内部清单（只给流程用，不进讲义）', '',
             '| 编号 | 文件名/来源 | 类型 | 可读页/题范围 | 读取状态 | 用来干什么 |',
             '|---|---|---|---|---|---|']
    for r in rows:
        lines.append('| ' + ' | '.join(r) + ' |')
    (work / 'materials.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')
    print(f'\n已写 {work / "materials.md"}；文本在 materials_txt/')
    if unreadable:
        print('有材料读不出来：' + '、'.join('%s %s' % (s, n) for s, n, _ in unreadable))
        return 2
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
