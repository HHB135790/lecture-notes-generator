# -*- coding: utf-8 -*-
"""six-items.py — 讲义逐页结构与推导形式门禁（v3.4，唯一模式）。

标准（SKILL.md §4.1–§4.3 / §7）：
  主干严格按课件页逐页展开：一页一单元 `## P.x`，过渡页跳过。
  每单元三块，按页功能选：
    解释课件内容  只描述这页 PPT 的表面，必写；不讲来路、不下结论
    推导          全篇唯一精读栏：数学式 + 行尾括号人话解释，必写
                  开头允许 1–2 句无编号人话（讲"为什么需要它"）
                  符号首现处括注；使用条件写进括号；结尾「★ 记住这一句」
    做一遍        有原题的页才写，核心四段齐全（【英文题干】/@@IT 由 verify 查）+ 【解】有中间量数字；纯知识点页整块省略

  v3.4 已删除的旧独立栏（出现即判旧结构残留）：
    来路与直观 / 条件与推导 / 记号与符号（四栏符号表）

  推导密度 = 推导栏里「含数学算符 + 中文括号解释」的行数：
    每页 ≥3 行；重点页（标题带 ★）≥5 行由 L2 抽检，本脚本只查 3 行底线。

用法：
  python six-items.py <content.md> [--min-examples 1] [--min-formula-lines 3] [--json out.json]
退出码：0 通过；1 有缺项。
"""
import argparse
import json
import re
import sys

# 三块（v3.4）：解释 / 推导 / 做一遍
BLOCK_NAMES = {
    '解释': ('解释课件内容',),
    '推导': ('推导',),
    '做一遍': ('做一遍',),
}
# v3.4 删除的旧栏：出现即判旧结构残留（内容应并入推导，不再各占一栏）
OLD_BLOCKS = ('来路与直观', '条件与推导', '记号与符号', '逐符号表', '记号与符号表')

# 数学算符：一行里至少有它之一，才可能是"推导式"
# v4.3.4：补 < >（单侧假设、区间比较大量在用）。HTML 片段由 HTML_TAG 先剥掉，
#   所以这里可以放心用裸 < >，不必为 <!-- / <br> / -> 写绕人的 lookaround。
MATH_OP = re.compile(r'[=＝<]|(?<!-)>|⟹|⇒|→|≥|≤|≠|≈|⇔|≡|±|∈|⊂|∪|∩')
# 判定前剥掉的 HTML 片段：注释、标签。它们含 < >，会在 MATH_OP 上冒充数学算符。
HTML_TAG = re.compile(r'<!--.*?-->|<[A-Za-z/!][^<>]{0,200}>')
# 行尾括号解释：中文/英文括号，里面至少 2 个字符且含中文，才算"人话解释"
# v4.3.4：允许一层嵌套——「（总体均值（population mean）：…）」是合规写法，
#   旧正则 [^（()）]{2,60} 不允许内层括号，导致整对失配、合格推导行被判缺项。
PAREN_CN = re.compile(r'[（(](?:[^（()）]|[（(][^（()）]{1,40}[）)]){2,60}[）)]')
CJK = re.compile(r'[\u4e00-\u9fff]')
# 旧四项锚点：`1. **为什么需要它**：...`——v3.4 起禁止
NUM_HEAD = re.compile(r'^\s*\d+[\.、]\s*\*\*[^*]+\*\*', re.M)

# 页单元标题：## P.4 命令行参数（...） / ## P.4 ★ 标题
UNIT = re.compile(r'^##\s+P\.(\d+)\s+(.+?)\s*$', re.M)
BLOCK_HEAD = re.compile(r'^###\s+(.+?)\s*$', re.M)
MIN_LEN = 120
MIN_EXPLAIN_CHARS = 600  # 仅作统计展示，不再作为硬门槛


def parse_units(text):
    """返回页单元 [(page, title, body)]，body 为该单元正文（不含下一个页标题）。"""
    lines = text.split('\n')
    heads = []
    for i, ln in enumerate(lines):
        m = UNIT.match(ln)
        if m:
            heads.append((i, int(m.group(1)), m.group(2)))
    out = []
    for j, (i, page, title) in enumerate(heads):
        end = heads[j + 1][0] if j + 1 < len(heads) else len(lines)
        for k in range(i + 1, end):
            if lines[k].startswith('# ') or lines[k].startswith('## '):
                end = k
                break
        out.append({'page': page, 'title': title, 'body': '\n'.join(lines[i + 1:end])})
    return out


def match_block(title):
    """把 ### 标题归到三块之一；返回 None 表示不是页内步骤块。"""
    for key, names in BLOCK_NAMES.items():
        if any(title.startswith(n) for n in names):
            return key
    for old in OLD_BLOCKS:
        if title.startswith(old):
            return '旧栏:%s' % old
    return None


def split_blocks(body):
    """把一个页单元切成 解释 / 推导 / 做一遍 三段；旧栏单独记在 old 里。"""
    marks = []
    for i, ln in enumerate(body.split('\n')):
        m = BLOCK_HEAD.match(ln)
        if not m:
            continue
        key = match_block(m.group(1))
        if key:
            marks.append((key, i))
    lines = body.split('\n')
    out = {k: '' for k in BLOCK_NAMES}
    out['old'] = []
    for j, (name, i) in enumerate(marks):
        end = marks[j + 1][1] if j + 1 < len(marks) else len(lines)
        chunk = '\n'.join(lines[i + 1:end])
        if name.startswith('旧栏:'):
            out['old'].append(name.split(':', 1)[1])
        else:
            out[name] = chunk
    return out


def count_formula_lines(text):
    """数「数学式 + 行尾括号解释」的行数。

    判定：该行含数学算符，且含一个内容≥2字、内有中文的括号。
    v4.3.4：判定前先剥掉 HTML 片段（<!-- --> / <br> 等），否则标签里的 <>，
    会被当成数学算符，把不含式子的行算成推导行。
    返回 (行数, 样例行列表)。
    """
    n = 0
    samples = []
    for ln in text.split('\n'):
        s = ln.strip()
        if not s or s.startswith('#'):
            continue
        p = HTML_TAG.sub(' ', s)
        if not MATH_OP.search(p):
            continue
        ok = False
        for m in PAREN_CN.finditer(p):
            if CJK.search(m.group(0)):
                ok = True
                break
        if ok:
            n += 1
            if len(samples) < 3:
                samples.append(s[:60])
    return n, samples


def has_table(text):
    lines = [l.strip() for l in text.split('\n')]
    for i in range(len(lines) - 2):
        if lines[i].startswith('|') and re.match(r'^\|[\s:\-|]+\|$', lines[i + 1]) \
                and lines[i + 2].startswith('|'):
            return True
    return False


def check_lecture(units, min_examples=1, min_formula=3):
    rows = []
    for u in units:
        blk = split_blocks(u['body'])
        intro, tuidao, do = blk['解释'], blk['推导'], blk['做一遍']
        missing = []

        if not re.search(r'这页只要带走', u['body']):
            missing.append('缺「这页只要带走」一句（页首引用块）')
        if not intro.strip():
            missing.append('缺「### 解释课件内容」块')
        if not tuidao.strip():
            missing.append('缺「### 推导」块')
        if blk['old']:
            missing.append('旧结构残留：' + '/'.join(blk['old']) + '（v3.4 已删，内容并入推导）')

        # 推导栏形式
        n_formula, samples = count_formula_lines(tuidao)
        if tuidao.strip() and n_formula < min_formula:
            missing.append('推导式子<%d行（要数学式+括号解释）' % min_formula)
        if tuidao.strip() and not re.search(r'记住这一句', tuidao):
            missing.append('推导缺「★ 记住这一句」')
        if tuidao.strip() and NUM_HEAD.search(tuidao):
            missing.append('推导栏出现编号小标题（旧四项锚点，改为无编号人话+式子）')

        # v4.4.0：体例检查入闸（SKILL §4.2 早写明、旧 six-items 没查，Ch9 首版
        #   63 个推导块 0 处「停下来问一句」、63 个解释块写成散文，门禁却全绿）。
        #   只约束今后新生成的讲义；已交付的 Ch9 不追溯（issue-log Q17）。
        if tuidao.strip():
            if '停下来问一句' not in tuidao:
                missing.append('推导缺「停下来问一句」（至少一处反问/反例）')
            _first = next((l.strip() for l in tuidao.split('\n') if l.strip()), '')
            if '。' not in _first:
                missing.append('推导首行缺人话引入（先算数/生活场景，首行须含「。」）')
        if intro.strip():
            _npara = len([p for p in re.split(r'\n\s*\n', intro.strip()) if p.strip()])
            if _npara > 1:
                missing.append('解释块写成 %d 段散文（要单段 + 分号列要点）' % _npara)

        has_do = bool(do.strip())
        if not has_do and re.search(r'【题目】', u['body']):
            missing.append('有【题目】但缺「### 做一遍」块（例题裸放进推导）')
        if re.search(r'【题目】', intro + tuidao):
            missing.append('【题目】出现在解释/推导栏（四段只许放「做一遍」）')
        if has_do:
            for seg in ('【题目】', '【思路】', '【解】', '【答案】'):
                if seg not in do:
                    missing.append('做一遍缺' + seg)
            # v4.3.6：负号除 ASCII '-' 外也认 Unicode 减号 '−'（U+2212）。
            # 讲义正文用数学减号更规范，但旧正则只认 '-'，导致「= −0.8」这类
            # 合格的中间量被判成"无数字"（Ch9 例 9.4/9.5 整页误报）。
            if not re.search(r'【解】[\s\S]{0,3000}?[=＝]\s*[-+−]?\d', do):
                missing.append('做一遍-【解】无中间量数字')
            n_ex = len(re.findall(r'例题\s*P?\d|【题目】', do))
            if n_ex < min_examples:
                missing.append('完整例题<%d' % min_examples)

        if len(intro.strip()) + len(tuidao.strip()) + len(do.strip()) < MIN_LEN:
            missing.append('内容过短')

        rows.append({'page': u['page'], 'title': u['title'],
                     'star': '★' in u['title'],
                     'intro_chars': len(intro.strip()),
                     'formula_lines': n_formula,
                     'tuidao_chars': len(tuidao.strip()),
                     'do_chars': len(do.strip()),
                     'has_do': has_do,
                     'examples': len(re.findall(r'例题\s*P?\d|【题目】', do)),
                     'samples': samples, 'missing': missing})
    return rows


def selfcheck_problems(text):
    """返回「本讲自测」节的 (题数, 诊断条数, 硬问题列表)。

    行为保持不变，仅从 main() 抽出以便 fixtures 直接断言：
    - 无自测节 → 不查，返回 (0, 0, [])。分块写作靠这条：块内不写自测节退出码才可信。
    - 有自测节但 <8 题 → 硬问题（hard=True，退出码 1），与单元质量无关。
    - ≥6 题但诊断条数 < 题数 → 硬问题。
    """
    sel = re.search(r'(?ms)^#{1,2}\s*[^\n]*本讲自测[^\n]*\n(.*?)(?=^#{1,2}\s|\Z)', text)
    if not sel:
        return 0, 0, []
    n_q = len(re.findall(r'(?m)^\d+[\.、]\s', sel.group(1)))
    n_diag = len(re.findall(r'\*\*诊断\*\*', text))
    problems = []
    if n_q < 8:
        problems.append(f'自测 {n_q} 题：按 SKILL.md §4.3 要 8 题（【基础】5 + 【进阶】3），不足 8 题判缺项')
    elif n_q >= 6:
        if n_diag < n_q:
            problems.append(f'自测诊断 {n_diag} 条（自测 {n_q} 题）：每题答案后须写「**诊断**：考哪条判据 / 常见错法 / 回看哪页」')
    return n_q, n_diag, problems


def print_rows(title, rows):
    fail = [r for r in rows if r['missing']]
    print(f'== {title} ==')
    print(f'页单元 {len(rows)} 个，缺项 {len(fail)} 个\n')
    for r in rows:
        mark = 'OK  ' if not r['missing'] else 'MISS'
        star = '★' if r['star'] else ' '
        do_s = f'{r["do_chars"]:5}' if r['has_do'] else '   - '
        stats = (f'{star} 解释={r["intro_chars"]:5} 式子={r["formula_lines"]:3}行 '
                 f'推导={r["tuidao_chars"]:5} 做一遍={do_s} ex={r["examples"]}')
        print(f'[{mark}] P.{r["page"]:<3} {r["title"][:30]:32} ' + stats +
              (('/ 缺: ' + '；'.join(r['missing'])) if r['missing'] else ''))
    return fail


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('content')
    ap.add_argument('--min-examples', type=int, default=1)
    ap.add_argument('--min-formula-lines', type=int, default=3)
    ap.add_argument('--json', default='')
    args = ap.parse_args()
    text = open(args.content, encoding='utf-8').read()
    units = parse_units(text)
    if not units:
        if re.search(r'^##\s+P\.', text, re.M):
            print('!! 有「## P.」标题但解析不到页号：必须写成 `## P.6 标题` 或 `## P.6 ★ 标题`（P.x 后留一个空格）')
        else:
            print('!! 未找到任何 `## P.x` 页单元：无法按 v3.4 逐页三块校验，判 FAIL。')
            print('   若这是旧格式讲义（含 v3.3 五步），须先改写成逐页三块结构再跑门禁；0 单元不等于通过。')
        sys.exit(1)
    rows = check_lecture(units, args.min_examples, args.min_formula_lines)
    fail = print_rows(f'six-items（逐页三块 v3.4）: {args.content}', rows)
    # 自测诊断：没写自测节就不查；写了按 selfcheck_problems 的口径判（见该函数 docstring）。
    _, _, problems = selfcheck_problems(text)
    hard = bool(problems)
    for msg in problems:
        print('\n!! ' + msg)
    if args.json:
        open(args.json, 'w', encoding='utf-8').write(json.dumps(rows, ensure_ascii=False, indent=2))
    sys.exit(1 if (fail or hard) else 0)


if __name__ == '__main__':
    main()
