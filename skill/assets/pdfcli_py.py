#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""pdfcli_py.py — 课件 PDF 抽取（纯 Python 引擎，PyMuPDF/fitz）。

## 什么时候用

`assets/pdfcli.py` 是「转发 workbuddy-pdf + 中文路径 ASCII 中转」那一层，需要本机装有
workbuddy-pdf.exe。本脚本是**不依赖任何外部 exe 的纯 Python 版本**：朋友机没装
workbuddy-pdf、也不想带二进制时，直接调它。

两者 CLI 形状一致（`<pdf> <out> [-f 格式] [--dpi N] [-q]`），产物命名也一致
（PNG / 单页 PDF 都是 page-0001 起、4 位补零），可以互相替换。

## 支持的格式

  - `md`      UTF-8；每页先写一行 `<!-- Page N -->`（N 从 1 起，空白页也保留），
             再写该页文字（纯文本抽取，保留原换行，不做 Markdown 化）。
  - `md-plain` 同 md，但不写页标记。
  - `txt`     每页前写一行 `=== Page N ===`，再写该页文字。
  - `png`     逐页渲染 `page-0001.png`（4 位补零）；`--dpi N`（默认 110）。
  - `split`   逐页拆成 `page-0001.pdf`（4 位补零）。

其它格式（jpg / table / docx / pptx / xlsx / structure …）**不支持**，会明确报错，
不产出空文件。**扫描件 / 图片型 PDF 仍需 OCR**（tesseract），本脚本不做 OCR。

## 用法

  # 抽文本
  python assets/pdfcli_py.py "课件.pdf" courseware.md -f md -q

  # 渲染整份为 PNG
  python assets/pdfcli_py.py "课件.pdf" ./pages -f png --dpi 110 -q

  # 拆单页
  python assets/pdfcli_py.py "课件.pdf" ./single -f split -q

退出码：0 成功；1 运行失败（文件不存在 / 损坏 / 加密 / 渲染失败）；2 用法错误。
"""
import os
import sys

SUPPORTED = {"md", "md-plain", "txt", "png", "split"}
DEFAULT_DPI = 110


def err(msg, code=1):
    sys.stderr.write("pdfcli_py: %s\n" % msg)
    return code


def import_pymupdf():
    """拿 PyMuPDF：新版用 pymupdf（fitz 这个名字已弃用并会移除），老版回退 fitz。"""
    try:
        import pymupdf
        return pymupdf
    except Exception:
        pass
    try:
        import fitz
        return fitz
    except Exception:
        return None


def get_format(args, out):
    """从 -f/--format 取格式；没给就按输出扩展名推断（与 pdfcli.py 规则一致）。"""
    fmt = ""
    for i, a in enumerate(args):
        if a in ("-f", "--format") and i + 1 < len(args):
            fmt = args[i + 1].lower()
        elif a.startswith("--format="):
            fmt = a.split("=", 1)[1].lower()
    if fmt:
        return {"markdown": "md", "plain-md": "md-plain", "text": "txt",
                "jpeg": "jpg", "cad": "dxf"}.get(fmt, fmt)
    ext = os.path.splitext(out)[1].lower().lstrip(".")
    return {"md": "md", "markdown": "md", "txt": "txt", "json": "structure"}.get(ext, "")


def get_dpi(args):
    """从 --dpi N / --dpi=N 取 DPI；没给用默认值。"""
    for i, a in enumerate(args):
        if a == "--dpi" and i + 1 < len(args):
            try:
                return max(24, min(600, int(float(args[i + 1]))))
            except ValueError:
                pass
        elif a.startswith("--dpi="):
            try:
                return max(24, min(600, int(float(a.split("=", 1)[1]))))
            except ValueError:
                pass
    return DEFAULT_DPI


def write_text(out, text):
    d = os.path.dirname(os.path.abspath(out))
    if d:
        os.makedirs(d, exist_ok=True)
    with open(out, "w", encoding="utf-8", newline="\n") as f:
        f.write(text)


def do_text(doc, out, fmt):
    parts = []
    for i, page in enumerate(doc, 1):
        if fmt == "md":
            parts.append("<!-- Page %d -->" % i)
            parts.append("")
        elif fmt == "txt":
            parts.append("=== Page %d ===" % i)
            parts.append("")
        txt = page.get_text("text").strip()
        if txt:
            parts.append(txt)
        parts.append("")
    body = "\n".join(parts)
    if not body.endswith("\n"):
        body += "\n"
    write_text(out, body)
    print("pdfcli_py: 抽出 %d 页 → %s（格式 %s）" % (doc.page_count, out, fmt))
    return 0


def do_png(doc, out, dpi):
    os.makedirs(out, exist_ok=True)
    n = 0
    for i, page in enumerate(doc, 1):
        path = os.path.join(out, "page-%04d.png" % i)
        try:
            pix = page.get_pixmap(dpi=dpi)
            pix.save(path)
        except Exception as e:
            return err("渲染第 %d 页失败：%s" % (i, e))
        n += 1
    print("pdfcli_py: 渲染 %d 张 PNG（dpi=%d）→ %s" % (n, dpi, out))
    return 0


def do_split(doc, out, pymupdf):
    os.makedirs(out, exist_ok=True)
    n = 0
    for i in range(doc.page_count):
        path = os.path.join(out, "page-%04d.pdf" % (i + 1))
        one = pymupdf.open()
        try:
            one.insert_pdf(doc, from_page=i, to_page=i)
            one.save(path)
        except Exception as e:
            try:
                one.close()
            except Exception:
                pass
            return err("拆第 %d 页失败：%s" % (i + 1, e))
        finally:
            try:
                one.close()
            except Exception:
                pass
        n += 1
    print("pdfcli_py: 拆出 %d 个单页 PDF → %s" % (n, out))
    return 0


def main(argv):
    if len(argv) < 2 or argv[0] in ("-h", "--help"):
        print(__doc__)
        return 0 if argv[:1] in (["-h"], ["--help"]) else 2

    inp, out, rest = argv[0], argv[1], argv[2:]
    fmt = get_format(rest, out)
    if not fmt:
        return err("看不出要什么格式：请用 -f md|txt|png|split 指定", 2)
    if fmt not in SUPPORTED:
        return err("本脚本只支持格式 md / md-plain / txt / png / split，收到「%s」。" % fmt, 2)
    if not os.path.isfile(inp):
        return err("输入文件不存在：%s" % inp)

    pymupdf = import_pymupdf()
    if pymupdf is None:
        return err("需要 PyMuPDF（本机没装）：pip install PyMuPDF")

    try:
        doc = pymupdf.open(inp)
    except Exception as e:
        return err("打不开 PDF（可能已加密或已损坏）：%s：%s" % (inp, e))
    if getattr(doc, "needs_pass", False):
        try:
            doc.close()
        except Exception:
            pass
        return err("PDF 已加密，纯 Python 引擎读不出：%s" % inp)

    try:
        if fmt in ("md", "md-plain", "txt"):
            return do_text(doc, out, fmt)
        if fmt == "png":
            return do_png(doc, out, get_dpi(rest))
        if fmt == "split":
            return do_split(doc, out, pymupdf)
        return err("不支持的格式「%s」" % fmt, 2)
    finally:
        try:
            doc.close()
        except Exception:
            pass


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
