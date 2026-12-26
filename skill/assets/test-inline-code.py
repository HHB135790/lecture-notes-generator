# -*- coding: utf-8 -*-
"""行内代码回归：推导行里的 `...` 含英文括号时，不能被括号切分拆断。

同时测两条排版通道：md2html.derivation_line() 与 build_docx.py（子进程真出 docx）。
"""
import importlib.util
import os
import subprocess
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))

CASES = [
    '写文件 `Hello.java` → 内容为 `public class Hello { public static void main(String[] args) { ... } }`（外壳和入口都放在同一个文件里）。',
    '程序从 `main` 的第一条语句开始 → 遇到 `System.out.println("你好，Java");` 就打印并换行（语句按从上到下的顺序逐条执行）。',
    '`System.out.println(age);` → 输出当前值 19（println 里直接写变量名，不加双引号，输出的是盒子里的内容）。',
    '`if (score >= 60) { ... } else { ... }` → 条件为 true 执行 if 的花括号，否则执行 else 的花括号（两条路只会走一条）。',
    '算值：`foo(a) = a + 1` → 得到结果（括号和中文同处一行）。',
]


def main():
    fails = []
    spec = importlib.util.spec_from_file_location('md2html', os.path.join(HERE, 'md2html.py'))
    md2 = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(md2)
    for i, s in enumerate(CASES, 1):
        out = md2.derivation_line(s)
        if not out or '`' in out or '<code class="ic">' not in out:
            fails.append('md2html case %d: %r' % (i, (out or '')[:140]))
    print('md2html: %d/%d cases clean' % (len(CASES) - sum(1 for f in fails if f.startswith('md2html')), len(CASES)))

    with tempfile.TemporaryDirectory() as tmp:
        src = os.path.join(tmp, 'inline.md')
        out = os.path.join(tmp, 'inline.docx')
        with open(src, 'w', encoding='utf-8') as f:
            f.write('### 推导\n\n' + '\n'.join(CASES) + '\n')
        p = subprocess.run([sys.executable, os.path.join(HERE, 'build_docx.py'), src, out, 'Java 零基础入门', '', '行内代码回归', 'Inline code regression'],
                           capture_output=True, text=True, encoding='utf-8', errors='replace')
        if p.returncode != 0 or not os.path.exists(out):
            fails.append('build_docx failed: ' + (p.stderr or p.stdout or '')[-300:])
        else:
            from docx import Document
            doc = Document(out)
            text = '\n'.join(par.text for par in doc.paragraphs)
            consolas = sum(1 for par in doc.paragraphs for r in par.runs if r.font.name == 'Consolas')
            if '`' in text:
                fails.append('build_docx docx still has %d literal backticks' % text.count('`'))
            if consolas == 0:
                fails.append('build_docx docx has no Consolas inline-code runs')
            for needle in ['public class Hello { public static void main(String[] args)', 'System.out.println("你好，Java");', 'foo(a) = a + 1']:
                if needle not in text:
                    fails.append('build_docx docx missing text: ' + needle)
            print('build_docx: backticks=%d consolas_runs=%d' % (text.count('`'), consolas))
    if fails:
        for f in fails:
            print('[FAIL]', f)
        return 1
    print('ALL PASS')
    return 0


if __name__ == '__main__':
    sys.exit(main())
