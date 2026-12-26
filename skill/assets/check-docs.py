#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""check-docs.py — Skill 文档自检（只读，不改任何文件）

用途：改完本 skill 后**手动**跑一次，纯静态核对「文档里写的事」是否与文件和代码一致。
不挂 gate、不挂 hook、不联网——只有用户说「审查/检查 skill 文档」时才跑。

用法：
  python assets/check-docs.py               # 只报告，退出码 0
  python assets/check-docs.py --strict      # 有 ERROR 时退出码 1
  python assets/check-docs.py --root <dir>  # 指定别的 skill 根目录
  python assets/check-docs.py --quiet       # 只打 ERROR

查什么（A 静态事实 / B 实现↔文档）：
  C01 引用可达：反引号里的相对路径存在、跨文件 §x.y 目标存在
  C02 文件地图双向：§9 列的都存在；assets/*.py、references/*.md 是否漏登记
  C03 版本：changelog 版本号唯一；SKILL 标题 ↔ HANDOFF「当前生效」一致
  C04 表格：列数一致、表格后不被非表格行截断
  C05 重复标题（同一文件内）
  C06 废止口径词回流
  C07 编码：UTF-8 可解、无 BOM、行尾不混杂
  C08 关键数字一致（如「N 份 PDF」多处是否同数）
  C09 色值/字号：代码里有的，format.md 现行节是否写到
  C10 CLI 参数：脚本有 add_argument 但文档没提（INFO，不算错）
  C11 格式：词库表头四列、examples/*.json 可解析
  C12 模板漂移：templates/lecture.md 的三块模块名与 SKILL §4 一致
  C13 语法（真跑）：全部 .py 过 py_compile、.js 过 node --check
  C14 入口可用（真跑）：带 argparse 的脚本 `--help` 必须退 0（缺依赖只报 INFO）
  C15 行为断言（真跑）：assets/test-six-items-fixtures.py 全通过
      A 自测题数/诊断口径 5 项｜B 推导行判定 9 项（嵌套括号 / <> / HTML 冒充算符）
      ｜C 体例检查 4 项（停下来问一句 / 首行引入 / 解释块单段）
  C16 同语义正则一致性：MATH_OP / PAREN 在 six-items 与 md2html 必须一致；
      负号正则须含 Unicode −（改一处漏一处会掉框，Ch9 一周内踩了三次）

查不了：语义矛盾（两处都没写具体值）、外部事实（G 盘课件页数）、规则是否合理。
        C15 只覆盖 fixtures 里已锁定的行为；新规则要补断言就往 fixtures 里加用例。
"""
import argparse
import glob
import json
import os
import re
import sys

# 只扫这些（HANDOFF 是维护文档，一起查；changelog 有大量历史值，单独白名单）
SCAN_DOCS = ['SKILL.md', 'HANDOFF.md', 'references/*.md', 'templates/*.md',
             'assets/review_prompt.md']
# 历史/数据文件：里面出现旧色值、旧口径、旧小节号是正常的，不按现行口径判错
WHITELIST = ['references/changelog.md', 'data/sources', 'README']
# 历史文档：记录「当时为什么这么定」，允许引用旧编号，问题只报 INFO
HISTORY_DOCS = {'HANDOFF.md', 'references/changelog.md'}

# C06 废止口径词（会回流的老说法；出现即提示，文档里如果要引用旧做法请加「旧/已废止」）
DEAD_WORDS = [
    ('尚未对齐', 'build_docx 已于 v9.1 对齐，别再写"尚未对齐"'),
    ('未对齐 v9.0', 'build_docx 已于 v9.1 对齐'),
    ('圆角淡蓝底', 'v7.0 起白底 + 左侧细线，不铺蓝底'),
    ('整页淡蓝底', 'v7.0 起白底，tint_docx 默认已改白'),
    ('统计全量 2.2–2.7', '统计进度已由 data/sources/statistics.md 接管'),
]

issues = []


def add(level, code, msg):
    issues.append((level, code, msg))


def read(p):
    with open(p, 'rb') as f:
        raw = f.read()
    return raw


def rel(root, p):
    return os.path.relpath(p, root).replace('\\', '/')


def scan_paths(root):
    out = []
    for pat in SCAN_DOCS:
        out.extend(sorted(glob.glob(os.path.join(root, pat))))
    return [p for p in out if os.path.isfile(p)]


def is_white(path_rel):
    return any(w in path_rel for w in WHITELIST)


# ---------- C01 引用可达 ----------
PATH_RE = re.compile(r'`((?:assets|references|templates|data|examples)/[^`\s]+?\.(?:py|js|md|json|html))`')
SEC_RE = re.compile(r'§\s*(\d+(?:\.\d+)?)')


def check_refs(root, docs, section_keys):
    for p in docs:
        rp = rel(root, p)
        text = read(p).decode('utf-8', 'replace')
        for m in PATH_RE.finditer(text):
            tgt = m.group(1)
            if any(c in tgt for c in '<>*'):    # 占位符/通配符不查
                continue
            if not os.path.exists(os.path.join(root, tgt)):
                line = text[:m.start()].count('\n') + 1
                add('ERROR', 'C01', f'{rp}:{line} 引用的文件不存在 → {tgt}')
        lvl = 'INFO' if rp in HISTORY_DOCS else 'ERROR'
        for m in SEC_RE.finditer(text):
            key = m.group(1)
            if key not in section_keys:
                line = text[:m.start()].count('\n') + 1
                add(lvl, 'C01', f'{rp}:{line} 引用 SKILL §{key}，但 SKILL.md 里没有这个编号的小节'
                                + ('（历史文档，旧编号可接受）' if lvl == 'INFO' else ''))


# ---------- C02 文件地图双向 ----------
def check_filemap(root, docs):
    skill = os.path.join(root, 'SKILL.md')
    if not os.path.exists(skill):
        add('ERROR', 'C02', 'SKILL.md 不存在，无法查文件地图')
        return
    text = read(skill).decode('utf-8', 'replace')
    if '## 9 文件地图' not in text:
        add('WARN', 'C02', 'SKILL.md 里找不到「## 9 文件地图」')
        return
    sec = text.split('## 9 文件地图', 1)[1]
    listed = re.findall(r'^\|\s*`([^`]+)`', sec, re.M)
    listed_clean = {x for x in listed if '*' not in x}
    for x in listed_clean:
        if not os.path.exists(os.path.join(root, x)):
            add('ERROR', 'C02', f'文件地图登记了不存在的文件 → {x}')
    # 反向：真实存在但没登记
    for pat in ['assets/*.py', 'assets/*.js', 'references/*.md', 'templates/*.md']:
        for p in sorted(glob.glob(os.path.join(root, pat))):
            tgt = rel(root, p)
            if tgt not in listed_clean and tgt not in listed:
                add('WARN', 'C02', f'文件存在但文件地图没登记 → {tgt}')


# ---------- C03 版本 ----------
def check_versions(root):
    cl = os.path.join(root, 'references', 'changelog.md')
    skill = os.path.join(root, 'SKILL.md')
    handoff = os.path.join(root, 'HANDOFF.md')
    seen = {}
    if os.path.exists(cl):
        t = read(cl).decode('utf-8', 'replace')
        rows = re.findall(r'^\|\s*(v[\d.]+)(（运行层）)?\s*\|', t, re.M)
        for ver, tag in rows:
            key = ver + (tag or '')
            if key in seen:
                add('ERROR', 'C03', f'changelog 版本号重复 → {key}（至少两行）')
            seen[key] = True
    rt = r'v([\d.]+)'
    if os.path.exists(skill) and os.path.exists(handoff):
        sm = re.search(r'运行层\s*' + rt + r'\s*·\s*版式\s*' + rt, read(skill).decode('utf-8', 'replace'))
        hm = re.search(r'当前生效：运行层\s*' + rt + r'\s*\+\s*版式\s*' + rt,
                       read(handoff).decode('utf-8', 'replace'))
        if sm and hm:
            if (sm.group(1), sm.group(2)) != (hm.group(1), hm.group(2)):
                add('ERROR', 'C03', f'版本不一致：SKILL 标题 运行层 v{sm.group(1)}/版式 v{sm.group(2)}'
                                    f' ≠ HANDOFF 运行层 v{hm.group(1)}/版式 v{hm.group(2)}')
        elif sm and not hm:
            add('WARN', 'C03', 'HANDOFF 顶部找不到「当前生效：运行层 vX + 版式 vY」')


# ---------- C04 表格 ----------
SEP = re.compile(r'^\|[\s:\-|]+\|\s*$')


def check_tables(root, docs):
    for p in docs:
        rp = rel(root, p)
        lines = read(p).decode('utf-8', 'replace').split('\n')
        i = 0
        while i < len(lines):
            if lines[i].startswith('|') and i + 1 < len(lines) and SEP.match(lines[i + 1].strip()):
                ncol = lines[i].count('|')
                j = i
                while j < len(lines) and lines[j].startswith('|'):
                    if lines[j].count('|') != ncol:
                        add('ERROR', 'C04', f'{rp}:{j + 1} 表格列数 {lines[j].count("|")} ≠ 表头 {ncol}')
                    j += 1
                if j < len(lines) and lines[j].strip() != '':
                    add('ERROR', 'C04', f'{rp}:{j + 1} 表格被非表格行截断（`{lines[j][:30]}`）——空行后再写')
                i = j
            else:
                i += 1


# ---------- C05 重复标题 ----------
def check_dup_headings(root, docs):
    for p in docs:
        rp = rel(root, p)
        heads = {}
        for n, ln in enumerate(read(p).decode('utf-8', 'replace').split('\n'), 1):
            m = re.match(r'^(#{2,4})\s+(.+?)\s*$', ln)
            if m:
                key = m.group(2)
                if key in heads:
                    add('WARN', 'C05', f'{rp}:{n} 标题重复「{key}」（首次在 {heads[key]} 行）')
                else:
                    heads[key] = n


# ---------- C06 废止词 ----------
def check_dead_words(root, docs):
    for p in docs:
        rp = rel(root, p)
        if is_white(rp) or rp in HISTORY_DOCS:
            continue
        text = read(p).decode('utf-8', 'replace')
        for word, why in DEAD_WORDS:
            for m in re.finditer(re.escape(word), text):
                line = text[:m.start()].count('\n') + 1
                ctx = text[max(0, m.start() - 15):m.start()]
                if re.search(r'(旧|已废止|不再|不是|别|禁止|不要|撤销|改掉)', ctx):
                    continue
                add('WARN', 'C06', f'{rp}:{line} 出现废止口径「{word}」— {why}')


# ---------- C07 编码 ----------
def check_encoding(root, docs):
    for p in docs:
        rp = rel(root, p)
        raw = read(p)
        if raw.startswith(b'\xef\xbb\xbf'):
            add('ERROR', 'C07', f'{rp} 带 UTF-8 BOM')
        try:
            raw.decode('utf-8')
        except UnicodeDecodeError as e:
            add('ERROR', 'C07', f'{rp} 不是合法 UTF-8（{e.reason} @ 字节 {e.start}）')
            continue
        if b'\r\n' in raw and re.search(b'(?<!\r)\n', raw):
            add('WARN', 'C07', f'{rp} 行尾 CRLF/LF 混杂')


# ---------- C08 关键数字 ----------
def check_numbers(root, docs):
    nums = {}
    for p in docs:
        text = read(p).decode('utf-8', 'replace')
        for m in re.finditer(r'共\s*(\d+)\s*份\s*PDF', text):
            nums.setdefault(m.group(1), []).append(rel(root, p))
    if len(nums) > 1:
        detail = '；'.join(f'{k} 份 ← {", ".join(sorted(set(v))[:3])}' for k, v in nums.items())
        add('WARN', 'C08', f'「课件库共 N 份 PDF」多处数字不一致：{detail}')


# ---------- C09 色值 ----------
CODE_COLOR_FILES = ['assets/md2html.py', 'assets/build_docx.py']


def check_colors(root):
    fmt = os.path.join(root, 'references', 'format.md')
    if not os.path.exists(fmt):
        return
    doc = read(fmt).decode('utf-8', 'replace')
    doc_colors = {c.upper() for c in re.findall(r'#[0-9A-Fa-f]{6}\b', doc)}
    code_colors = set()
    for f in CODE_COLOR_FILES:
        p = os.path.join(root, f)
        if os.path.exists(p):
            code_colors |= {c.upper() for c in re.findall(r'#[0-9A-Fa-f]{6}\b',
                                                          read(p).decode('utf-8', 'replace'))}
    for c in sorted(code_colors - doc_colors):
        add('WARN', 'C09', f'代码里有 {c}，但 format.md 没写到')
    for c in sorted(doc_colors - code_colors):
        add('WARN', 'C09', f'format.md 写了 {c}，但代码里没有（历史值？）')


# ---------- C10 CLI 参数 ----------
def check_flags(root, docs):
    doc_text = '\n'.join(read(p).decode('utf-8', 'replace') for p in docs)
    for p in sorted(glob.glob(os.path.join(root, 'assets', '*.py'))):
        src = read(p).decode('utf-8', 'replace')
        flags = set(re.findall(r"add_argument\(\s*'(--[a-z][a-z0-9-]*)'", src))
        for f in sorted(flags):
            if f not in doc_text:
                add('INFO', 'C10', f'{os.path.basename(p)} 有参数 {f}，文档没提（不算错，看要不要补）')


# ---------- C11 格式 ----------
def check_formats(root):
    for p in sorted(glob.glob(os.path.join(root, 'assets', 'lexicons', '*.md'))):
        rp = rel(root, p)
        head = [ln for ln in read(p).decode('utf-8', 'replace').split('\n') if ln.startswith('|')][:1]
        if head and '中文' in head[0] and '层级' not in head[0]:
            add('WARN', 'C11', f'{rp} 词库表头不是四列（缺「层级」），会退化成 legacy 模式')
    for p in sorted(glob.glob(os.path.join(root, 'examples', '*.json'))):
        try:
            json.loads(read(p).decode('utf-8'))
        except Exception as e:
            add('ERROR', 'C11', f'{rel(root, p)} 不是合法 JSON（{e}）')


# ---------- C12 模板漂移 ----------
def check_template(root):
    tpl = os.path.join(root, 'templates', 'lecture.md')
    if not os.path.exists(tpl):
        return
    t = read(tpl).decode('utf-8', 'replace')
    for block in ['解释课件内容', '推导', '做一遍']:
        if block not in t:
            add('WARN', 'C12', f'templates/lecture.md 缺三块模块名「{block}」（可能比 SKILL §4 旧一版）')


# ---------- C13 语法（真跑） ----------
def check_syntax(root):
    for p in sorted(glob.glob(os.path.join(root, 'assets', '*.py'))):
        src = read(p).decode('utf-8', 'replace')
        try:
            compile(src, p, 'exec')       # 内存里编译，不写 __pycache__
        except SyntaxError as e:
            add('ERROR', 'C13', f'{rel(root, p)}:{e.lineno} 语法错误：{e.msg}')
    js = sorted(glob.glob(os.path.join(root, 'assets', '*.js')))
    if js:
        import shutil
        import subprocess
        node = shutil.which('node')
        if not node:
            add('INFO', 'C13', 'node 不在 PATH，跳过 .js 语法检查')
        else:
            for p in js:
                r = subprocess.run([node, '--check', p], capture_output=True, text=True)
                if r.returncode != 0:
                    add('ERROR', 'C13', f'{rel(root, p)} 语法错误：{(r.stderr.strip().split(chr(10)) or [""])[0][:120]}')


# ---------- C14 入口可用（真跑 --help） ----------
def check_help(root):
    import subprocess
    skip = {'build_docx.py'}     # 位置参数为主，不保证有 --help
    for p in sorted(glob.glob(os.path.join(root, 'assets', '*.py'))):
        name = os.path.basename(p)
        src = read(p).decode('utf-8', 'replace')
        if name in skip or 'import argparse' not in src or name == 'check-docs.py':
            continue
        try:
            r = subprocess.run([sys.executable, p, '--help'], capture_output=True,
                               text=True, timeout=30)
        except Exception as e:
            add('ERROR', 'C14', f'{name} --help 跑不起来：{e}')
            continue
        if r.returncode != 0:
            err = r.stderr or ''
            mg = re.search(r"ModuleNotFoundError: No module named '([^']+)'", err)
            if mg:
                add('INFO', 'C14', f'{name} 缺依赖 {mg.group(1)}（环境问题，不是文档错；按 §7 换解释器或先装）')
                continue
            tail = (err.strip().split('\n') or [''])[-1][:120]
            add('ERROR', 'C14', f'{name} --help 退出码 {r.returncode}：{tail}')


# ---------- C16 同语义正则一致性（MATH_OP / PAREN / 负号散在多脚本） ----------
def check_regex_sync(root):
    """同一语义的正则散在多个脚本里，改一处漏一处会掉框（Ch9 一周内踩了三次）。
    这里对比源码常量，强制一致。
    """
    a = os.path.join(root, 'assets', 'six-items.py')
    b = os.path.join(root, 'assets', 'md2html.py')
    v = os.path.join(root, 'assets', 'verify.py')
    if not (os.path.isfile(a) and os.path.isfile(b)):
        return

    def grab(path, name):
        t = open(path, encoding='utf-8').read()
        m = re.search(r'^' + name + r"\s*=\s*re\.compile\(\s*r?'([^']*)'", t, re.M)
        return m.group(1) if m else None

    pa, pb = grab(a, 'MATH_OP'), grab(b, 'MATH_OP')
    if pa is not None and pb is not None and pa != pb:
        add('ERROR', 'C16', 'MATH_OP 在 six-items 与 md2html 不一致（改一处漏一处会掉框）：'
            f'{pa!r} vs {pb!r}')

    pc, pd = grab(a, 'PAREN_CN'), grab(b, 'PAREN')
    if pc and pd:
        norm = pd[1:-1] if pd.startswith('(') and pd.endswith(')') else pd
        if norm != pc:
            add('ERROR', 'C16', 'PAREN 不一致：six-items.PAREN_CN 与 md2html.PAREN 归一后不同：'
                f'{pc!r} vs {norm!r}')

    for path in (a, v):
        if not os.path.isfile(path):
            continue
        t = open(path, encoding='utf-8').read()
        if '[-+]?' in t:
            add('ERROR', 'C16', f'{os.path.basename(path)} 的负号正则仍是 [-+]?'
                '（不认 Unicode 减号 −，会把「= −0.8」误判成无数字）')


# ---------- C15 行为断言（真跑 fixtures） ----------
def check_fixtures(root):
    import subprocess
    p = os.path.join(root, 'assets', 'test-six-items-fixtures.py')
    if not os.path.exists(p):
        add('WARN', 'C15', 'assets/test-six-items-fixtures.py 不存在，跳过行为断言')
        return
    try:
        r = subprocess.run([sys.executable, p], capture_output=True, text=True, timeout=60)
    except Exception as e:
        add('ERROR', 'C15', f'fixtures 跑不起来：{e}')
        return
    if r.returncode != 0:
        tail = [(ln) for ln in (r.stdout or '').split('\n') if 'FAIL' in ln or '结论' in ln]
        add('ERROR', 'C15', 'six-items 行为断言失败：' + ('；'.join(tail[-3:])[:160] or f'退出码 {r.returncode}'))


def main():
    ap = argparse.ArgumentParser(description='Skill 文档自检（只读）')
    ap.add_argument('--root', default=os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
                    help='skill 根目录（默认本脚本上一级）')
    ap.add_argument('--strict', action='store_true', help='有 ERROR 时退出码 1')
    ap.add_argument('--quiet', action='store_true', help='只打 ERROR')
    args = ap.parse_args()
    root = os.path.abspath(args.root)

    docs = scan_paths(root)
    skill = os.path.join(root, 'SKILL.md')
    section_keys = set()
    if os.path.exists(skill):
        for m in re.finditer(r'^#{2,3}\s+(\d+(?:\.\d+)?)', read(skill).decode('utf-8', 'replace'), re.M):
            section_keys.add(m.group(1))

    check_refs(root, docs, section_keys)
    check_filemap(root, docs)
    check_versions(root)
    check_tables(root, docs)
    check_dup_headings(root, docs)
    check_dead_words(root, docs)
    check_encoding(root, docs)
    check_numbers(root, docs)
    check_colors(root)
    check_flags(root, docs)
    check_formats(root)
    check_template(root)
    check_syntax(root)
    check_help(root)
    check_fixtures(root)
    check_regex_sync(root)

    cnt = {'ERROR': 0, 'WARN': 0, 'INFO': 0}
    print(f'== check-docs（只读）: {root}')
    print(f'   扫描 {len(docs)} 份文档')
    for level, code, msg in issues:
        cnt[level] += 1
        if level == 'INFO' and args.quiet:
            continue
        print(f'[{level}] {code} {msg}')
    print(f'\nERROR {cnt["ERROR"]} 项 | WARN {cnt["WARN"]} 项 | INFO {cnt["INFO"]} 项')
    if cnt['ERROR'] == 0:
        print('结论：没有硬错（语义与行为仍需人看/实跑）。')
    else:
        print('结论：有硬错，按上面逐条改。')
    sys.exit(1 if (args.strict and cnt['ERROR']) else 0)


if __name__ == '__main__':
    main()
