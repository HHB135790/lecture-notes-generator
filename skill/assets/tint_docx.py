# -*- coding: utf-8 -*-
"""tint_docx.py — 给 docx 铺整页底色（v3.8 引入，**v7.0 起默认不用**）。

⚠️ 现行版式是 v9.0 白底，docx 通道**不跑本脚本**；默认色已改为白 `FFFFFF`，
   要色块必须显式传 `--color`。

Word 的页面背景是文档级设置，python-docx 不直接支持；这里直接写 OOXML：
  word/document.xml 的 <w:document> 下加 <w:background w:color="<color>"/>
  word/settings.xml 的 <w:settings> 下加 <w:displayBackgroundShape/>
之后用 Word 导 PDF 时，必须打开「打印背景色」：
  $word.Options.PrintBackgrounds = $true

用法：
  python tint_docx.py 讲义.docx --color F0F6FC
"""
import argparse
import re
import shutil
import zipfile
from pathlib import Path


def tint(path: Path, color: str):
    color = color.lstrip('#').upper()
    tmp = path.with_name(path.stem + "_tint_tmp")
    if tmp.exists():
        shutil.rmtree(tmp)
    tmp.mkdir()
    with zipfile.ZipFile(path) as z:
        z.extractall(tmp)
    doc = tmp / "word" / "document.xml"
    x = doc.read_text(encoding="utf-8")
    x = re.sub(r'<w:background[^/]*/>', '', x)
    x = re.sub(r'(<w:document[^>]*>)', r'\1<w:background w:color="%s"/>' % color, x, count=1)
    doc.write_text(x, encoding="utf-8")
    setp = tmp / "word" / "settings.xml"
    s = setp.read_text(encoding="utf-8")
    if "displayBackgroundShape" not in s:
        s = re.sub(r'(<w:settings[^>]*>)', r'\1<w:displayBackgroundShape/>', s, count=1)
    setp.write_text(s, encoding="utf-8")
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        for f in tmp.rglob("*"):
            if f.is_file():
                z.write(f, f.relative_to(tmp).as_posix())
    shutil.rmtree(tmp)
    print("tinted", path, "color=#" + color)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("docx")
    ap.add_argument("--color", default="FFFFFF")
    a = ap.parse_args()
    tint(Path(a.docx), a.color)


if __name__ == "__main__":
    main()
