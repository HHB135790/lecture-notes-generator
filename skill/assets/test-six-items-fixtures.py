#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""test-six-items-fixtures.py — six-items 行为级断言（纯标准库，只读）。

落实 check-docs.py 的 C15：静态检查查不出「写了但不足 8 题会硬失败」这类行为，
这里用内存里的文本样例直接调 six-items.selfcheck_problems() 逐条断言。

设计的价值：把「误伤」显式钉死成契约——块内不写自测节 → 退出码可信；
一旦写了但不足 8 题 → 退出码 1，与单元质量无关。将来若有人改判定逻辑，
本脚本会立刻报出哪一项行为变了，而不是等到某次做讲义时才发现。

用法：
  python assets/test-six-items-fixtures.py              # 跑全部用例，通过退 0
  python assets/test-six-items-fixtures.py --verbose    # 附每个用例的实际返回
退出码：全过 0；任一断言失败 1。
"""
import argparse
import importlib.util
import os
import sys

# six-items.py 文件名带连字符，不能用普通 import，按路径加载。
HERE = os.path.dirname(os.path.abspath(__file__))
_spec = importlib.util.spec_from_file_location('six_items', os.path.join(HERE, 'six-items.py'))
_six = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(_six)
selfcheck_problems = _six.selfcheck_problems
count_formula_lines = _six.count_formula_lines
parse_units = _six.parse_units
check_lecture = _six.check_lecture


# 三个真实文本形态。题号严格用「1. 」起始，与 selfcheck_problems 的正则一致。
NO_SECTION = """## P.1 某单元
### 推导
x = 1 （赋值）
> 这页只要带走：结论。
"""

FIVE_Q = """# 本讲自测
1. 第一题（基础）
2. 第二题（基础）
3. 第三题（基础）
4. 第四题（基础）
5. 第五题（进阶）
"""

EIGHT_Q_FULL = """# 本讲自测
1. 第一题
   **诊断**：考定义 / 常见错法是混同 / 回看 P.1
2. 第二题
   **诊断**：考判据 / 常见错法是漏条件 / 回看 P.2
3. 第三题
   **诊断**：考公式 / 常见错法是符号 / 回看 P.3
4. 第四题
   **诊断**：考步骤 / 常见错法是跳步 / 回看 P.4
5. 第五题
   **诊断**：考边界 / 常见错法是取等 / 回看 P.5
6. 第六题
   **诊断**：考辨析 / 常见错法是张冠李戴 / 回看 P.6
7. 第七题
   **诊断**：考应用 / 常见错法是套错场景 / 回看 P.7
8. 第八题
   **诊断**：考综合 / 常见错法是只看一步 / 回看 P.8
"""

EIGHT_Q_NO_DIAG = """# 本讲自测
1. 第一题
2. 第二题
3. 第三题
4. 第四题
5. 第五题
6. 第六题
7. 第七题
8. 第八题
"""

HEADING_ONLY = """# 本讲自测
这段下面暂时还没出题。
"""

# v4.4.0：体例检查入闸（SKILL §4.2 早写明、旧 six-items 没查）。
# 锁三条：推导要有「停下来问一句」、首行要有人话引入（含「。」）、解释块必须单段。
# 前三条是「合规要过」，后三条是「缺了要拦」——两个方向都钉。
STYLE_GOOD = """## P.1 测试单元

> **这页只要带走**：一句话说明。

### 解释课件内容

课件 P.1 标题「测试标题」；定义是某物对某事的断言；例子是刚才那个数。

### 推导

先算一个数你们就明白。假设有两组、每组都是 3 个数据，平均下来分别差 2 个点。这个差在采样波动下够不够大，就是我们接下来要算的东西。

a = b + c（第一条式子）
d = e − f（第二条式子）
g = h + i（第三条式子）

停下来问一句：如果反过来会怎样？

★ 记住这一句：先看式子再看结论。
"""


def style_missing(text):
    rows = check_lecture(parse_units(text))
    return rows[0]['missing'] if rows else ['解析不到单元']


STYLE_CASES = [
    ('体例合规单元 → 无缺项', STYLE_GOOD, None),
    ('缺「停下来问一句」→ 报缺',
     STYLE_GOOD.replace('停下来问一句：如果反过来会怎样？\n\n', ''), '停下来问一句'),
    ('推导首行无人话引入 → 报缺',
     STYLE_GOOD.replace(
         '先算一个数你们就明白。假设有两组、每组都是 3 个数据，平均下来分别差 2 个点。这个差在采样波动下够不够大，就是我们接下来要算的东西。\n\n', ''),
     '人话引入'),
    ('解释块写成分成两段 → 报缺',
     STYLE_GOOD.replace('例子是刚才那个数。', '例子是刚才那个数。\n\n第二段补充说明。'), '段散文'),
]


# (用例名, 文本, 期望题数, 期望诊断数, 期望是否有硬问题, 断言要点)
CASES = [
    ('无自测节 → 不查', NO_SECTION, 0, 0, False, '块内不写自测节时退出码才可信'),
    ('自测 5 题 → 硬失败', FIVE_Q, 5, 0, True, '写出不足 8 题即误伤，与单元质量无关'),
    ('自测 8 题 + 8 诊断 → 通过', EIGHT_Q_FULL, 8, 8, False, '基础 5 + 进阶 3 且逐题诊断'),
    ('自测 8 题但 0 诊断 → 硬失败', EIGHT_Q_NO_DIAG, 8, 0, True, '题数够但缺诊断同样拦'),
    ('自测节空标题 → 硬失败', HEADING_ONLY, 0, 0, True, '写了节却没题，按 0 题处理'),
]

# v4.3.4 新增：锁定「推导行判定」的表达力（Q6 嵌套括号 / Q7 缺 < > / HTML 冒充算符）。
# 前四例是「写对了却被判错」，后五例是「不该算的别算进去」——两个方向都要钉，
# 否则以后为了过门禁，放宽正则的人只会补前一半。
# (用例名, 单行文本, 期望被算作公式行的数量 0 或 1)
FORMULA_CASES = [
    ('术语双语嵌套括号 → 算公式行',
     'μ = 42（总体均值（population mean）：样本均值的中心）', 1),
    ('单侧假设 < → 算公式行',
     'Hₐ: μ < 19.5（左侧检验：想证明更少）', 1),
    ('无空格 n>30 → 算公式行',
     'n>30 时才用 Z（大样本近似）', 1),
    ('>= 写法 → 算公式行',
     '若 Z>=1.96（双侧拒绝）', 1),
    ('箭头 -> → 不算公式行',
     'A -> B（流程箭头，不是等式）', 0),
    ('HTML 注释 → 不算公式行',
     '<!-- Image omitted -->', 0),
    ('<br> 标签 → 不算公式行',
     '第一行<br>第二行（换行标签）', 0),
    ('无中文括号 → 不算公式行',
     'x < 3 (less than)', 0),
    ('纯文字 → 不算公式行',
     '这不含任何算符（只是一句说明）', 0),
]


def main():
    ap = argparse.ArgumentParser(description='six-items 行为级 fixtures（只读）')
    ap.add_argument('--verbose', action='store_true', help='打印每个用例的实际返回')
    args = ap.parse_args()

    print('== six-items fixtures（行为断言）==')
    print(f'   A 自测误伤契约 {len(CASES)} 项｜B 推导行判定 {len(FORMULA_CASES)} 项'
          f'｜C 体例检查 {len(STYLE_CASES)} 项\n')
    bad = 0
    for name, text, want_q, want_diag, want_hard, note in CASES:
        n_q, n_diag, problems = selfcheck_problems(text)
        got_hard = bool(problems)
        ok = (n_q == want_q and n_diag == want_diag and got_hard == want_hard)
        print(f'[{"PASS" if ok else "FAIL"}] {name}')
        if args.verbose:
            print(f'       题={n_q}（期望 {want_q}） 诊断={n_diag}（期望 {want_diag}） '
                  f'硬问题={got_hard}（期望 {want_hard}）')
        if not ok:
            print(f'       !! 行为变了：{note}')
            if problems:
                print('       实际问题：' + '；'.join(problems))
            bad += 1

    for name, line, want_n in FORMULA_CASES:
        got_n, _ = count_formula_lines(line)
        ok = (got_n == want_n)
        print(f'[{"PASS" if ok else "FAIL"}] {name}')
        if args.verbose or not ok:
            print(f'       算作公式行 {got_n}（期望 {want_n}）｜{line[:50]}')
        if not ok:
            bad += 1

    for name, text, want_kw in STYLE_CASES:
        miss = style_missing(text)
        if want_kw is None:
            ok = not miss
        else:
            ok = any(want_kw in x for x in miss)
        print(f'[{"PASS" if ok else "FAIL"}] {name}')
        if args.verbose or not ok:
            print(f'       missing={miss}')
        if not ok:
            bad += 1

    total = len(CASES) + len(FORMULA_CASES) + len(STYLE_CASES)
    print(f'\n{total - bad}/{total} PASS')
    if bad:
        print('结论：six-items 行为与锁定契约不一致，先确认是有意改规则还是回归。')
    else:
        print('结论：行为契约未漂移。')
    sys.exit(1 if bad else 0)


if __name__ == '__main__':
    main()
