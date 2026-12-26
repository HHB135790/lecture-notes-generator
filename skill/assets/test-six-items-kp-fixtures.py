# -*- coding: utf-8 -*-
"""K.x 检查行为断言（只读内存文本，不碰真实文件）。
覆盖：合规样例、缺讲解例题/同题/缺讲解过程、代码课讲解例题缺完整代码块、缺块、缺例题、少「停下来问一句」、低学段塞英文、自测题量不符、假 P.x。
用法：python test-six-items-kp-fixtures.py [--verbose]
"""
from __future__ import annotations
import argparse
import copy
import runpy
from pathlib import Path

HERE = Path(__file__).resolve().parent
SIX = runpy.run_path(str(HERE / 'six-items-kp.py'))['check_content']
ORDER = runpy.run_path(str(HERE / 'check-order-kp.py'))['check_order']

BASE = '''# 一、这一讲在管什么

这一讲讲乘法口诀里的一个小例子，学完能自己算出几个相同的数相加。

**学完这一讲，你能：**

1. 说清乘法表示什么（K.1，自测 1）。
2. 会用乘法算简单的总价（K.1，自测 2）。
3. 能检查乘法算得对不对（K.1，自测 3）。

先修桥：会做连加。

## 学习地图

| 要学什么 | 对应 | 练什么 | 重要度 |
|---|---|---|---|
| 乘法是什么 | K.1 | 例题 K.1-1 | 基础 |

# 二、逐点精讲

## K.1 ★ 乘法就是几个相同的数相加

> **这一节只要带走**：3 个 2 相加，可以写成 2×3。

### 先弄明白

盘子里有 3 盘苹果，每盘 2 个。数一数：一共 6 个。像这样几个相同的数相加，就可以用乘法。

### 讲解例题

讲解例题 K.1-1（自编例题）

- **【题目】** 每盘 3 个苹果，2 盘一共几个？先写连加，再换成乘法。
- **【讲解】** 每盘 3 个、有 2 盘，就是把 2 个 3 相加：3＋3＝6（按每盘 3 个、共 2 盘列出连加）；写成乘法是 3×2＝6（3 是每份数，2 是份数，× 表示几个几相加）。所以一共 6 个。
- **【答案】** 6 个苹果。

### 推导

先看一个最小例子：3 盘苹果，每盘 2 个。把 3 个 2 相加就能算出来。
2＋2＋2＝6（每次加 2，加 3 次）
2×3＝6（乘法表示 3 个 2 相加的结果）
同样地，2×4＝2＋2＋2＋2＝8（多一个 2，多 2）
★ 记住这一句：乘法就是几个相同的数相加的简便写法。
停下来问一句：如果是 0 个 2 相加，得多少？

### 做一遍

例题 K.1-1（自编例题）

- **【题目】** 每盘 2 个苹果，3 盘一共几个？
- **【思路】** 3 个 2 相加，用乘法。
- **【解】** 2＋2＋2＝6（个），2×3＝6（个）。
- **【答案】** 6 个苹果。

# 三、方法判定（拿到题先问什么）

1. 先问：是几个相同的数相加吗？（见 K.1）
2. 再问：每份是多少？（见 K.1）
3. 接着问：有几份？（见 K.1）
4. 用乘法还是连加？（见 K.1）
5. 算完检查：得数合理吗？（见 K.1）

# 四、本讲自测（8 题）

1. 【基础】2×3 表示什么？
2. 【基础】算 2×4。
3. 【基础】算 3×3。
4. 【基础】算 2×5。
5. 【基础】每盘 2 个，4 盘几个？
6. 【进阶】3 个 2 加 1 个 2，一共几个 2？
7. 【进阶】2×3 和 3×2 一样吗？
8. 【进阶】每盘 0 个，3 盘一共几个？

# 参考答案

1. 3 个 2 相加。
**诊断**：考 K.1 的乘法意义；错的话多半是把份数和每份数弄反。
**回看**：K.1（先弄明白）。

2. 8。
**诊断**：考 K.1 的乘法计算。
**回看**：K.1（推导）。

3. 9。
**诊断**：考 K.1 的乘法计算。
**回看**：K.1（推导）。

4. 10。
**诊断**：考 K.1 的乘法计算。
**回看**：K.1（推导）。

5. 8 个。
**诊断**：考 K.1 的应用。
**回看**：K.1（做一遍）。

6. 4 个 2。
**诊断**：考 K.1 的乘法意义。
**回看**：K.1（先弄明白）。

7. 一样，都等于 6。
**诊断**：考 K.1 的乘法交换。
**回看**：K.1（推导）。

8. 0 个。
**诊断**：考 K.1 的 0 的特殊情况。
**回看**：K.1（推导）。
'''

CFG = {"mode": "topic", "stage": "小学", "difficulty": "标准", "english_stem": False,
       "content_form": "formula", "self_test_count": 8}


def fails(rows):
    return [r for r in rows if not r[0]]


def run_case(name, content, cfg, expect_ok, checker):
    rows = checker(content, cfg)
    ok = not fails(rows)
    passed = (ok == expect_ok)
    print(f'[{"PASS" if passed else "FAIL"}] {name}' + ('' if ok else ' | 首条：' + fails(rows)[0][1] + ' ' + fails(rows)[0][2]))
    if not passed:
        for r in rows:
            if not r[0]:
                print('   ', r[1], r[2])
    return passed


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--verbose', action='store_true')
    a = ap.parse_args()
    results = []
    results.append(run_case('valid six-items', BASE, CFG, True, SIX))
    results.append(run_case('valid order', BASE, CFG, True, ORDER))
    # 缺 做一遍
    results.append(run_case('missing 做一遍', BASE.replace('### 做一遍\n\n例题 K.1-1（自编例题）', '### 做一遍\n\n（无例题）'), CFG, False, SIX))
    # 缺例题标题：块在但做一遍例题被删（讲解例题保留）
    t = BASE[:BASE.index('\n例题 K.1-1（自编例题）')] + BASE[BASE.index('# 三、方法判定'):]
    results.append(run_case('missing example', t, CFG, False, SIX))
    # 缺讲解例题整块
    t = BASE[:BASE.index('### 讲解例题')] + BASE[BASE.index('### 推导'):]
    results.append(run_case('missing 讲解例题 block', t, CFG, False, SIX))
    # 讲解例题与做一遍是同一道题（【题目】一样）
    t = BASE.replace('每盘 3 个苹果，2 盘一共几个？先写连加，再换成乘法。', '每盘 2 个苹果，3 盘一共几个？', 1)
    results.append(run_case('teaching question same as practice', t, CFG, False, SIX))
    # 讲解例题缺讲解过程
    t = BASE.replace('每盘 3 个、有 2 盘，就是把 2 个 3 相加：3＋3＝6（按每盘 3 个、共 2 盘列出连加）；写成乘法是 3×2＝6（3 是每份数，2 是份数，× 表示几个几相加）。所以一共 6 个。', '6 个。', 1)
    results.append(run_case('teaching explanation too short', t, CFG, False, SIX))
    # code 形态：讲解例题必须有完整代码块
    cfg_code = copy.deepcopy(CFG); cfg_code['content_form'] = 'code'
    results.append(run_case('code teaching without code block', BASE, cfg_code, False, SIX))
    code_block = '```java\npublic class T {\n  public static void main(String[] args) {\n    System.out.println(3 * 2);\n  }\n}\n```\n'
    t = BASE.replace('- **【讲解】**', code_block + '- **【讲解】**', 1)
    results.append(run_case('code teaching with complete code block', t, cfg_code, True, SIX))
    # 少停下来问一句
    results.append(run_case('missing stop-question', BASE.replace('停下来问一句：如果是 0 个 2 相加，得多少？\n', ''), CFG, False, SIX))
    # 低学段/初中塞英文题干
    t = BASE.replace('- **【解】** 2＋2＋2＝6（个），2×3＝6（个）。', '- **【英文题干】** 3 plates, 2 apples each.\n@@IT:直译\n- **【解】** 2＋2＋2＝6（个），2×3＝6（个）。')
    results.append(run_case('english stem when forbidden', t, CFG, False, SIX))
    # 自测题量不符
    cfg3 = copy.deepcopy(CFG)
    cfg3['self_test_count'] = 7
    results.append(run_case('self-test count mismatch', BASE, cfg3, False, SIX))
    # 假 P.x 锚点
    results.append(run_case('fake P.x anchor', BASE.replace('（见 K.1）', '（见课件 P.3）', 1), CFG, False, ORDER))
    # 缺先修桥不影响结构，但少方法行应拦住
    results.append(run_case('method only 3 lines', BASE.replace('3. 接着问：有几份？（见 K.1）\n', '').replace('4. 用乘法还是连加？（见 K.1）\n', ''), CFG, False, ORDER))
    # 本科英文档：原稿没有英文题干应被拦
    cfg_ug = copy.deepcopy(CFG); cfg_ug['stage'] = '本科'; cfg_ug['english_stem'] = True
    results.append(run_case('undergrad requires English', BASE, cfg_ug, False, SIX))
    passed = sum(1 for r in results if r)
    print(f'\n{passed}/{len(results)} PASS')
    return 0 if passed == len(results) else 1


if __name__ == '__main__':
    raise SystemExit(main())
