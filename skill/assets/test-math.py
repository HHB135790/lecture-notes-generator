# -*- coding: utf-8 -*-
"""公式排版回归：$...$ / $$...$$（LaTeX）→ HTML 用 MathML（分数 mfrac、lim 用 munder），
DOCX 用 Word 原生 OMML（m:f、m:limLow、m:oMathPara）；代码里的 $ 不转。"""
import os
import subprocess
import sys
import tempfile
import zipfile
import shutil

HERE = os.path.dirname(os.path.abspath(__file__))
SAMPLE = r'''# 一、公式测试

## P.1 极限

### 推导

函数极限存在 $\iff \lim_{x\to x_0^-} f(x)=\lim_{x\to x_0^+} f(x)$（左右极限相等）。

$$\lim_{x\to 0}\frac{\tan x-\sin x}{x^3}=\frac{1}{2}$$

这里 $o(x^3)$ 表示比 $x^3$ 高阶的无穷小（$x\to 0$ 时 $\frac{o(x^3)}{x^3}\to 0$）。

行内根式 $\sqrt{1+x}-\sqrt{1-x}$，行内代码 `$not_math$` 不转。

$$\begin{aligned} f(x)&=\frac{x^2-1}{x-1}\\ &=x+1\quad(x\ne 1)\end{aligned}$$

$$\ce{2H2 + O2 -> 2H2O}$$

$$\ce{Fe^3+ + 3OH^- -> Fe(OH)3 v}$$

$$\ce{CuSO4.5H2O ->[{\Delta}] CuSO4 + 5H2O}$$

行内化学式 $\ce{H2SO4}$ 与可逆反应 $\ce{N2 + 3H2 <=> 2NH3}$。
'''


def main():
    fails = []
    env = os.environ.copy()
    node = env.get('LECTURE_NODE') or shutil.which('node')
    if not node:
        cands = [
            os.path.join(os.path.dirname(os.path.dirname(HERE)), 'tools', 'node', 'node.exe'),
            os.path.join(os.path.dirname(os.path.dirname(os.path.dirname(HERE))), 'python', '..', 'tools', 'node', 'node.exe'),
        ]
        for c in cands:
            if os.path.isfile(c):
                node = os.path.abspath(c); env['LECTURE_NODE'] = node; break
    print('node:', node or '(not found)')
    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, 'm.md'); html = os.path.join(tmp, 'm.html'); docx = os.path.join(tmp, 'm.docx')
        open(src, 'w', encoding='utf-8').write(SAMPLE)
        p = subprocess.run([sys.executable, os.path.join(HERE, 'md2html.py'), '--content', src, '--out', html],
                           capture_output=True, text=True, encoding='utf-8', errors='replace', env=env)
        if p.returncode != 0:
            fails.append('md2html failed: ' + (p.stderr or p.stdout)[-300:])
        else:
            h = open(html, encoding='utf-8').read()
            print('html: inline=%d display=%d mfrac=%d munder=%d dollar=%d' % (
                h.count('math-inline'), h.count('math-display'), h.count('<mfrac>'), h.count('<munder>'), h.count('$')))
            if h.count('math-inline') < 3 or h.count('math-display') < 1 or '<mfrac>' not in h or '<munder>' not in h:
                fails.append('md2html: expected MathML formulas missing')
            if '$not_math$' not in h or '<code class="ic">$not_math$</code>' not in h:
                fails.append('md2html: inline code $...$ was wrongly turned into math')
            if '<span class="math-raw">' in h:
                fails.append('md2html: formula conversion fell back to raw text')
            if node:
                if '<mtable' not in h:
                    fails.append('md2html: aligned/matrix table missing')
                if '\\ce' in h or '<span class="math-raw">' in h:
                    fails.append('md2html: chemistry \\ce left as raw text')
        p = subprocess.run([sys.executable, os.path.join(HERE, 'build_docx.py'), src, docx, 'calc', '1', '公式测试', 'Formula Test'],
                           capture_output=True, text=True, encoding='utf-8', errors='replace', env=env)
        if p.returncode != 0:
            fails.append('build_docx failed: ' + (p.stderr or p.stdout)[-300:])
        else:
            with zipfile.ZipFile(docx) as z:
                xml = z.read('word/document.xml').decode('utf-8')
            print('docx: oMath=%d oMathPara=%d m:f=%d limLow=%d dollar=%d' % (
                xml.count('<m:oMath>') + xml.count('<m:oMath '), xml.count('m:oMathPara'), xml.count('<m:f>'),
                xml.count('m:limLow'), xml.count('$')))
            if '<m:f>' not in xml or 'm:limLow' not in xml or 'm:oMathPara' not in xml:
                fails.append('build_docx: expected OMML fraction/limLow/display missing')
            if '$not_math$' not in xml:
                fails.append('build_docx: inline code $not_math$ lost')
            if 'Consolas' not in xml:
                fails.append('build_docx: inline code run missing')
            if node:
                if '\\ce' in xml or '<span class="math-raw">' in xml or 'm:oMathPara' not in xml or xml.count('m:oMathPara') < 6:
                    fails.append('build_docx: aligned/chemistry OMML missing or \\ce leaked')
    if fails:
        for f in fails:
            print('[FAIL]', f)
        return 1
    print('ALL PASS')
    return 0


if __name__ == '__main__':
    sys.exit(main())
