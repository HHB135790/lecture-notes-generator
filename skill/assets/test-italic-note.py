# -*- coding: utf-8 -*-
"""@@IT 直译行回归：顶格与列表写法（- / *）在两条排版通道里都只输出「整句直译：…」，
不把列表符、圆点或 @@IT 标记漏进成品。"""
import os
import re
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = '''# 一、测试

## P.1 测试页

### 做一遍

例题 P.1-1（自编例题）

- **【英文题干】** What is the output?
@@IT:整句直译：第一处顶格写法。

- **【英文题干】** What is the output?
- @@IT:整句直译：第二处减号列表写法。

* @@IT:整句直译：第三处星号列表写法。
'''


def main():
    fails = []
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, 'it.md')
        html = os.path.join(tmp, 'it.html')
        docx = os.path.join(tmp, 'it.docx')
        with open(src, 'w', encoding='utf-8') as f:
            f.write(SAMPLE)
        p = subprocess.run([sys.executable, os.path.join(HERE, 'md2html.py'), '--content', src, '--out', html],
                           capture_output=True, text=True, encoding='utf-8', errors='replace')
        if p.returncode != 0 or not os.path.exists(html):
            fails.append('md2html failed: ' + (p.stderr or p.stdout or '')[-300:])
        else:
            h = open(html, encoding='utf-8').read()
            body = h[h.find('<body'):]
            notes = re.findall(r'<p class="bp italic-note ni">(.*?)</p>', body)
            if '@@IT' in body:
                fails.append('md2html: literal @@IT leaked into body')
            if len(notes) != 3 or any('整句直译' not in n for n in notes):
                fails.append('md2html: expected 3 italic notes, got %d (%r)' % (len(notes), notes[:3]))
            print('md2html: italic notes=%d, literal @@IT=%d' % (len(notes), body.count('@@IT')))
        p = subprocess.run([sys.executable, os.path.join(HERE, 'build_docx.py'), src, docx, 'c', '3', '测试', 'Test'],
                           capture_output=True, text=True, encoding='utf-8', errors='replace')
        if p.returncode != 0 or not os.path.exists(docx):
            fails.append('build_docx failed: ' + (p.stderr or p.stdout or '')[-300:])
        else:
            from docx import Document
            doc = Document(docx)
            notes = [par.text for par in doc.paragraphs if '整句直译' in par.text]
            alltxt = '\n'.join(par.text for par in doc.paragraphs)
            if '@@IT' in alltxt:
                fails.append('build_docx: literal @@IT leaked into docx')
            if len(notes) != 3 or any(n.startswith('·') for n in notes):
                fails.append('build_docx: expected 3 clean notes, got %r' % notes[:3])
            print('build_docx: notes=%d, literal @@IT=%d' % (len(notes), alltxt.count('@@IT')))
    if fails:
        for f in fails:
            print('[FAIL]', f)
        return 1
    print('ALL PASS')
    return 0


if __name__ == '__main__':
    sys.exit(main())
