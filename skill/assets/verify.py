# -*- coding: utf-8 -*-
"""verify.py — L1 机器门禁（数据驱动 + 结构检查）。

spec.json 格式：
{
  "checks": [
    {"id": "8-1", "type": "det",   "matrix": [[..]], "expect": "zero", "text": "不是基"},
    {"id": "8-2", "type": "det",   "matrix": [[..]], "expect": 2},
    {"id": "q1",  "type": "rank",  "matrix": [[..]], "expect": 2},
    {"id": "e1",  "type": "expr",  "expr": "2*3-1", "expect": 5},
    {"id": "e2",  "type": "expr",  "expr": "sqrt(4.7/100+1.9/100)", "expect": 0.2569, "tol": 1e-4},
    {"id": "c1",  "type": "gcc",   "code": "#include<stdio.h>\\nint main(){...}", "expect": "0 10"}
  ]
}

结构检查（传 --content 时对 content.md 直接检查，不写进 spec）：
  source        例题标题含课件页码 / 真题年份题号 / 教材页码 / 自编变式
  segments      完整例题五段齐全（【题目】【英文题干】【思路】【解】【答案】）+ @@IT 整句直译
  intermediate  每道完整例题的【解】里要有中间量数字，只有结论判 FAIL
  notation      正文公式区不出现 x-bar / p-hat 等口语转写

页内三块结构与推导栏形式（解释课件内容 / 推导 / 做一遍，推导 ≥3 行式子）由 six-items.py 单独判定；
v2.6 起本脚本不再重复实现，也没有 v1/v2.0 回放开关。

用法：
  python verify.py --spec spec.json [--dir 讲义目录] [--content content.md]
                   [--courseware 课件文本.txt]
退出码：0 全过；1 有 FAIL。报告写 <dir>/verify-report.md。
"""
import argparse
import ast
import json
import math
import os
import re
import subprocess
import sys
import tempfile

import numpy as np


# v2.7: expr 用 AST 白名单求值，支持统计/线代常见公式（sqrt、幂、log、三角）。
# 只允许数字、白名单常量/函数与算术运算符；禁止属性、下标、推导式、任意名字与调用。
_SAFE_FUNCS = {
    'sqrt': math.sqrt, 'abs': abs, 'pow': math.pow,
    'log': math.log, 'log10': math.log10, 'ln': math.log, 'exp': math.exp,
    'sin': math.sin, 'cos': math.cos, 'tan': math.tan,
    'floor': math.floor, 'ceil': math.ceil, 'round': round,
    'min': min, 'max': max,
}
_SAFE_CONSTS = {'pi': math.pi, 'e': math.e}
_BINOPS = {
    ast.Add: lambda a, b: a + b, ast.Sub: lambda a, b: a - b,
    ast.Mult: lambda a, b: a * b, ast.Div: lambda a, b: a / b,
    ast.FloorDiv: lambda a, b: a // b, ast.Mod: lambda a, b: a % b,
    ast.Pow: lambda a, b: a ** b,
}


def eval_expr(expr):
    """安全求值：数字 + 算术运算 + 白名单函数/常量；失败抛 ValueError。"""
    def walk(node):
        if isinstance(node, ast.Expression):
            return walk(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)) \
                and not isinstance(node.value, bool):
            return node.value
        if isinstance(node, ast.Name):
            if node.id in _SAFE_CONSTS:
                return _SAFE_CONSTS[node.id]
            raise ValueError(f'不允许的标识符 {node.id}')
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, (ast.UAdd, ast.USub)):
            v = walk(node.operand)
            return +v if isinstance(node.op, ast.UAdd) else -v
        if isinstance(node, ast.BinOp) and type(node.op) in _BINOPS:
            a, b = walk(node.left), walk(node.right)
            if isinstance(node.op, ast.Pow) and abs(b) > 64:
                raise ValueError('指数绝对值超过 64，拒绝（防超大数）')
            v = _BINOPS[type(node.op)](a, b)
            if isinstance(v, (int, float)) and abs(float(v)) > 1e300:
                raise ValueError('结果超过 1e300，拒绝')
            return v
        if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) \
                and node.func.id in _SAFE_FUNCS:
            if node.keywords:
                raise ValueError('不允许关键字参数')
            args = [walk(x) for x in node.args]
            return _SAFE_FUNCS[node.func.id](*args)
        raise ValueError(f'不允许的语法 {type(node).__name__}')

    try:
        return walk(ast.parse(expr, mode='eval'))
    except (SyntaxError, ValueError, ZeroDivisionError, OverflowError, TypeError) as e:
        raise ValueError(str(e)) from e


def close(a, b, tol=1e-6):
    try:
        return abs(float(a) - float(b)) <= tol
    except Exception:
        return False


def run_gcc(code):
    """编译并运行一段 C 代码，返回 stdout。gcc 必须在 PATH。"""
    with tempfile.TemporaryDirectory() as td:
        src = os.path.join(td, 't.c')
        exe = os.path.join(td, 't.exe')
        open(src, 'w', encoding='utf-8').write(code)
        r = subprocess.run(['gcc', src, '-o', exe], capture_output=True, text=True)
        if r.returncode != 0:
            return None, r.stderr.strip()[:300]
        out = subprocess.run([exe], capture_output=True, text=True, timeout=10)
        return out.stdout.strip(), ''


def check_one(c):
    t = c.get('type')
    if t == 'det':
        m = np.array(c['matrix'], float)
        v = float(np.linalg.det(m))
        exp = c['expect']
        ok = (abs(v) < 1e-9) if exp == 'zero' else close(v, exp)
        return ok, f'det={v:.6f}, 期望 {exp}'
    if t == 'rank':
        v = int(np.linalg.matrix_rank(np.array(c['matrix'], float)))
        return v == int(c['expect']), f'rank={v}, 期望 {c["expect"]}'
    if t == 'nullspace':
        m = np.array(c['matrix'], float)
        rk = int(np.linalg.matrix_rank(m))
        dim = m.shape[1] - rk
        return dim == int(c['expect']), f'dim N(A)={dim}, 期望 {c["expect"]}'
    if t == 'expr':
        expr = c['expr']
        try:
            v = eval_expr(expr)
        except ValueError as e:
            return False, f'expr 求值失败：{e}（仅允许数字/算术/白名单函数 sqrt,abs,pow,log,ln,log10,exp,sin,cos,tan,min,max,round,floor,ceil 与 pi,e）'
        tol = float(c.get('tol', 1e-6))
        return close(v, c['expect'], tol), f'{expr} = {v}, 期望 {c["expect"]} (tol={tol:g})'
    if t == 'gcc':
        out, err = run_gcc(c['code'])
        if out is None:
            return False, f'编译失败: {err}'
        exp = str(c['expect']).strip()
        return out == exp, f'输出 {out!r}, 期望 {exp!r}'
    return False, f'未知 type: {t}'


SOURCE_PAT = re.compile(r'课件\s*P?\.?\s*\d|材料\s*S\d+|真题|Quiz|Exercise|期中|期末|教材|课本|\d{4}\s*Q\d|自编变式|例题源|来源|笔记\s*P?\.?\s*\d|老师笔记|手写')
SPOKEN_NOTATION = re.compile(r'x-bar|p-hat|mu-0|sigma-hat|x bar|p hat', re.I)


def split_examples(content):
    """按例题标题切块，只认「例题 N（来源）」形式；【题目】行不算新块。"""
    # 只认行首的「例题 N（来源）」，排除表格行（以 | 开头）和正文引用
    pat = re.compile(r'^(?!\s*\||\s*>|\s*[-*]).*?例题\s*(?:P\.)?\d[\d.\-]*\s*[（(][^\n]*?[)）][^\n]*$', re.M)
    marks = list(pat.finditer(content))
    blocks = []
    for i, m in enumerate(marks):
        end = marks[i + 1].start() if i + 1 < len(marks) else len(content)
        blocks.append((m.group(0).strip(), content[m.end():end]))
    return blocks


def structure_checks(content, english=True):
    """v2 结构检查：返回 [(id, type, ok, detail)]。"""
    english = False  # 2026-12-26 起全面取消英文题干：一律不要求，出现即判不合格
    if not content:
        return []
    rows = []
    blocks = split_examples(content)
    if not blocks:
        return [('struct-example-count', 'example', False,
                 '找不到任何带来源标题的完整例题（需「例题 N（来源）」+【题目】【思路】【解】【答案】）')]

    bad_source = []
    bad_solution = []
    bad_segments = []
    for i, (title, body) in enumerate(blocks, 1):
        if not SOURCE_PAT.search(title):
            bad_source.append(f'#{i}「{title[:36]}」')
        segs = ['【题目】', '【思路】', '【解】', '【答案】'] + (['【英文题干】'] if english else [])
        for seg in segs:
            if seg not in body:
                bad_segments.append(f'#{i} 缺{seg}')
        # v4.4.1：SKILL §4.2 写明固定五段，旧 segments 只查了四段，
        # 【英文题干】与 @@IT 一直没查——Ch9 首版 23 道例题全缺，verify 仍 26/26。
        if english:
            if '@@IT' not in body:
                bad_segments.append(f'#{i} 缺@@IT')
        elif ('【英文题干】' in body) or ('@@IT' in body):
            bad_segments.append(f'#{i} 已关英文却出现【英文题干】/@@IT')
        sol = re.search(r'【解】([\s\S]{0,1800}?)(?=【答案】|$)', body)
        # v4.3.6：负号同时认 ASCII '-' 与 Unicode '−'（U+2212）
        if sol and not re.search(r'[=＝]\s*[-+−]?\d', sol.group(1)):
            bad_solution.append(f'#{i}')

    rows.append((f'source({len(blocks)})', 'source', not bad_source,
                 '例题标题均有来源' if not bad_source else '缺来源：' + '；'.join(bad_source[:6])))
    rows.append((f'segments({len(blocks)})', 'example', not bad_segments,
                 ('五段齐全（含【英文题干】与 @@IT）' if english else '四段齐全（本次已关英文）') if not bad_segments else '；'.join(bad_segments[:8])))
    rows.append((f'intermediate({len(blocks)})', 'example', not bad_solution,
                 '【解】均有中间量数字' if not bad_solution else '只给结论：' + '、'.join(bad_solution[:8])))

    spoken = []
    for ln in content.split('\n'):
        if not SPOKEN_NOTATION.search(ln):
            continue
        # 符号表的「读法/解释」列允许口语转写：表格中口语记号不在第一列即视为读法栏
        if ln.lstrip().startswith('|'):
            cols = [c.strip() for c in ln.strip().strip('|').split('|')]
            if len(cols) >= 3 and any(SPOKEN_NOTATION.search(c) for c in cols[1:]):
                continue
        if any(k in ln for k in ['读法', '人话', '解释', '读成', '念作']):
            continue
        spoken.append(ln.strip()[:60])
    rows.append(('notation', 'notation', not spoken,
                 '公式区无口语转写' if not spoken else '出现口语记号：' + '；'.join(spoken[:5])))
    return rows


def structure_checks_kp(content, cfg):
    """无课件 K.x 的数值/结构检查（按 kp-config 的档位；只查结构，不假装能证内容真）。"""
    import kp_common as kc
    rows = []
    if (cfg or {}).get('tone') == 'kids':
        return [('kids-style', 'style', True, '小朋友版（tone=kids）：结构由 check-order-kp / six-items-kp 的 kids 分支检查；算式仍进 spec 复算')]
    english = False  # 2026-12-26 起全面取消英文题干
    form = (cfg or {}).get('content_form', 'formula')
    units = kc.split_k_units(content or '')
    blocks = []
    ex_re = re.compile(r'^例题\s*K\.(\d+)[\-－](\d+)\s*[（(](.+?)[)）]\s*$', re.M)
    for u in units:
        blks, _ = kc.blocks_of(u['body'])
        work = blks.get('做一遍', '')
        ms = list(ex_re.finditer(work))
        for i, m in enumerate(ms):
            end = ms[i + 1].start() if i + 1 < len(ms) else len(work)
            blocks.append((m.group(0).strip(), work[m.end():end], m.group(1), m.group(3)))
    if not blocks:
        return [('struct-example-count', 'example', False,
                 '找不到 K.x 例题（需「例题 K.n-m（来源）」）')]
    allowed_src = re.compile(r'(自编例题|自编变式|用户提供|材料\s*S\d+)')
    bad_source, bad_segments, bad_solution = [], [], []
    need = ['【题目】', '【思路】', '【解】', '【答案】']
    for i, (title, body, kn, src) in enumerate(blocks, 1):
        if not allowed_src.search(src):
            bad_source.append(f'#{i}「{title[:36]}」')
        for seg in need:
            if seg not in body:
                bad_segments.append(f'#{i} 缺{seg}')
        if english:
            if '【英文题干】' not in body:
                bad_segments.append(f'#{i} 缺【英文题干】')
            if '@@IT' not in body:
                bad_segments.append(f'#{i} 缺@@IT')
        else:
            if '【英文题干】' in body or '@@IT' in body:
                bad_segments.append(f'#{i} 档位 english_stem=false 却出现英文题干/@@IT')
        sol = re.search(r'【解】([\s\S]{0,2500}?)(?=【答案】|$)', body)
        st = sol.group(1).strip() if sol else ''
        if form == 'formula':
            if not re.search(r'[=＝]\s*[-+−]?\d', st):
                bad_solution.append(f'#{i}')
        elif len(st) < 12:
            bad_solution.append(f'#{i}')
    rows.append(('source(%d)' % len(blocks), 'source', not bad_source,
                 '例题来源均为自编/用户/材料' if not bad_source else '来源不合规：' + '；'.join(bad_source[:6])))
    rows.append(('segments(%d)' % len(blocks), 'example', not bad_segments,
                 '例题分段齐全' if not bad_segments else '；'.join(bad_segments[:8])))
    rows.append(('intermediate(%d)' % len(blocks), 'example', not bad_solution,
                 '【解】均有过程' if not bad_solution else '过程不足：' + '、'.join(bad_solution[:8])))
    # 材料引用不是这里的语义职责；只做必须不出现旧 P.x 自称的结构提示
    return rows


def run_kp(args):
    import kp_common as kc
    d = os.path.abspath(args.dir)
    os.makedirs(d, exist_ok=True)
    content = open(args.content, encoding='utf-8').read() if args.content and os.path.exists(args.content) else ''
    cfgp = os.path.join(d, 'kp-config.json')
    cfg = json.load(open(cfgp, encoding='utf-8')) if os.path.exists(cfgp) else {}
    spec = None
    if args.spec and os.path.exists(args.spec):
        spec = json.load(open(args.spec, encoding='utf-8'))
    rows = []
    if args.spec and not os.path.exists(args.spec):
        rows.append(('spec-exists', 'spec', False, f'spec.json 不存在：{args.spec}'))
    if spec:
        for c in spec.get('checks', []):
            ok, detail = check_one(c)
            if c.get('text') and content and c['text'] not in content:
                ok = False
                snip = c['text'] if len(c['text']) <= 40 else c['text'][:40] + '…'
                detail += f' / 正文找不到该文本「{snip}」'
            rows.append((c.get('id', '?'), c.get('type', '?'), ok, detail))
    rows.extend(structure_checks_kp(content, cfg))
    lines = ['# L1 门禁报告（K.x）', '', f'spec: {args.spec or "（无 spec，仅结构）"}', f'目录: {d}', '']
    fails = 0
    for cid, ctype, ok, detail in rows:
        if not ok:
            fails += 1
        lines.append(f'- [{"PASS" if ok else "FAIL"}] {cid} ({ctype}) — {detail}')
        print(f'[{"PASS" if ok else "FAIL"}] {cid} ({ctype}) — {detail}')
    lines.insert(4, f'总计 {len(rows)} 项，FAIL {fails} 项')
    report = os.path.join(d, 'verify-report.md')
    open(report, 'w', encoding='utf-8').write('\n'.join(lines) + '\n')
    print(f'\n结果：{len(rows) - fails}/{len(rows)} PASS；报告：{report}')
    sys.exit(1 if fails else 0)


# v2.6：讲解密度检查已移除（原本的 depth_checks 与 six-items.py::check_lecture 重复）。
# 密度结论统一由 six-items.py 产出，本脚本只管数值、结构与页码。


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--mode', choices=['courseware', 'kp'], default='courseware')
    ap.add_argument('--spec', default='')
    ap.add_argument('--dir', default='.')
    ap.add_argument('--content', default='')
    ap.add_argument('--no-english', action='store_true',
                    help='courseware 模式：本次不要英文题干（px-config 的 english_stem:false 或 tone=kids）')
    ap.add_argument('--courseware', default='',
                    help='课件文本（页标记 `<!-- Page N -->` 或 `===== PAGE N =====` 均可），用于考页码')
    # v2.6 移除 --no-structure / --structure-mode / --min-explain-chars / --min-ratio：
    # 结构检查恒开，讲解密度由 six-items.py 单独出结论。
    args = ap.parse_args()
    if args.mode == 'kp':
        return run_kp(args)
    if not args.spec:
        ap.error('--spec is required in courseware mode')
    spec = json.load(open(args.spec, encoding='utf-8'))
    d = os.path.abspath(args.dir)
    os.makedirs(d, exist_ok=True)
    content = ''
    if args.content and os.path.exists(args.content):
        content = open(args.content, encoding='utf-8').read()
    cw = ''
    if args.courseware and os.path.exists(args.courseware):
        cw = open(args.courseware, encoding='utf-8').read()

    # 页码存在性：spec 里 pages 列出的页码必须在课件文本里出现
    # 两种页标记都认：workbuddy-pdf 抽 md 产出的 `<!-- Page N -->`，
    # 以及旧脚本产出的 `===== PAGE N =====`（只认一种会整页误判 FAIL）。
    if cw and spec.get('pages'):
        def has_page(n):
            return (re.search(rf'<!--\s*Page\s+{n}\s*-->', cw)
                    or re.search(rf'=====\s*PAGE\s+{n}\s*=====', cw))
        miss = [n for n in spec['pages'] if not has_page(n)]
        if miss:
            rows_pre = [(f'page{n}', 'page', False, f'课件里没有 PAGE {n}') for n in miss]
        else:
            rows_pre = [(f'pages({len(spec["pages"])})', 'page', True, '页码全部存在')]
    else:
        rows_pre = []

    rows = list(rows_pre)
    for c in spec.get('checks', []):
        ok, detail = check_one(c)
        # 答案与题号交叉：spec 里给的 text 必须出现在讲义正文
        if c.get('text') and content:
            if c['text'] not in content:
                ok = False
                snip = c['text'] if len(c['text']) <= 40 else c['text'][:40] + '…'
                detail += (f' / 正文找不到该文本「{snip}」——text 必须是正文的逐字子串'
                           f'（空格、标点、全半角都要一致），不能是自己概括的句子')
        rows.append((c.get('id', '?'), c.get('type', '?'), ok, detail))

    rows.extend(structure_checks(content, english=not args.no_english))

    lines = ['# L1 门禁报告', '', f'spec: {args.spec}', f'目录: {d}', '']
    fails = 0
    for cid, ctype, ok, detail in rows:
        mark = 'PASS' if ok else 'FAIL'
        if not ok:
            fails += 1
        lines.append(f'- [{mark}] {cid} ({ctype}) — {detail}')
    lines.insert(4, f'总计 {len(rows)} 项，FAIL {fails} 项')
    report = os.path.join(d, 'verify-report.md')
    open(report, 'w', encoding='utf-8').write('\n'.join(lines) + '\n')
    for cid, ctype, ok, detail in rows:
        print(f'[{"PASS" if ok else "FAIL"}] {cid} ({ctype}) — {detail}')
    print(f'\n结果：{len(rows) - fails}/{len(rows)} PASS；报告：{report}')
    sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()
