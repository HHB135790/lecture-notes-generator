# -*- coding: utf-8 -*-
"""表格竖线回归：单元格里 `||`（代码跨度内）和转义 `\\|` 不能被当成分隔符。
md2html 与 build_docx 两条通道都查。"""
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = '''# 一、测试

| 要学什么 | 对应 |
|---|---|
| `&&`、`||`、`!`、短路求值与德摩根律 | K.4 |
| A \\| B | K.5 |
'''


def main():
    fails = []
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, 'table.md')
        html = os.path.join(tmp, 'table.html')
        docx = os.path.join(tmp, 'table.docx')
        open(src, 'w', encoding='utf-8').write(SAMPLE)
        p = subprocess.run([sys.executable, os.path.join(HERE, 'md2html.py'), '--content', src, '--out', html],
                           capture_output=True, text=True, encoding='utf-8', errors='replace')
        if p.returncode != 0 or not os.path.exists(html):
            fails.append('md2html failed: ' + (p.stderr or p.stdout or '')[-300:])
        else:
            h = open(html, encoding='utf-8').read()
            rows = re.findall(r'<tr>(.*?)</tr>', h[h.find('<tbody>'):h.find('</tbody>')])
            print('md2html body rows:', len(rows))
            for r in rows:
                tds = re.findall(r'<td>(.*?)</td>', r)
                print('  tds=%d %s' % (len(tds), [re.sub('<[^>]+>', '', x) for x in tds]))
            if len(rows) != 2 or any(len(re.findall(r'<td>', r)) != 2 for r in rows):
                fails.append('md2html: table columns split wrongly')
            if '`' in rows[0] or '短路求值与德摩根律' not in rows[0] or 'K.4' not in rows[0]:
                fails.append('md2html: operators/question cell not intact')
            if 'A | B' not in rows[1] or 'K.5' not in rows[1]:
                fails.append('md2html: escaped pipe cell not intact')
        p = subprocess.run([sys.executable, os.path.join(HERE, 'build_docx.py'), src, docx, 'c', '3', '测试', 'Test'],
                           capture_output=True, text=True, encoding='utf-8', errors='replace')
        if p.returncode != 0 or not os.path.exists(docx):
            fails.append('build_docx failed: ' + (p.stderr or p.stdout or '')[-300:])
        else:
            from docx import Document
            doc = Document(docx)
            if len(doc.tables) != 1:
                fails.append('build_docx: expected 1 table, got %d' % len(doc.tables))
            else:
                t = doc.tables[0]
                print('build_docx table rows=%d cols=%d' % (len(t.rows), len(t.columns)))
                for row in t.rows:
                    print('  ', [c.text for c in row.cells])
                if len(t.columns) != 2 or len(t.rows) != 3:
                    fails.append('build_docx: table shape wrong')
                r1 = [c.text for c in t.rows[1].cells]
                r2 = [c.text for c in t.rows[2].cells]
                if r1[0] != '&&、||、!、短路求值与德摩根律' or r1[1] != 'K.4':
                    fails.append('build_docx: K.4 row wrong: %r' % r1)
                if r2[0] != 'A | B' or r2[1] != 'K.5':
                    fails.append('build_docx: escaped pipe row wrong: %r' % r2)
    if fails:
        for f in fails:
            print('[FAIL]', f)
        return 1
    print('ALL PASS')
    return 0


if __name__ == '__main__':
    sys.exit(main())
