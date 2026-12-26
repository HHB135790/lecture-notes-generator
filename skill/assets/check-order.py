# -*- coding: utf-8 -*-
"""check-order.py — 讲义页单元 ↔ 课件页序对齐检查（v3.3，v3.1 简化数据源）。

背景：讲义是「离开课件也能自学」的讲稿，但主干组织单位就是课件页——PPT 翻到
第几页，讲义就有对应的第几块。v2.5 的「按概念收拢、一节跨多页」已废除，改为
一页一单元。这条约束要可复算。

检查什么（对应 SKILL.md §3.3）：
  1. 页单元标题 `## P.x` 的页号严格单调递增（不允许回退；--tol 默认 0）——主判据；
  2. 正文开头「过渡页声明」里列出的跳过页，页号不得出现在单元序列里；
  3. 正文每个页单元至少有一个 `课件 P.x` / `老师笔记 P.x` 锚点（标题自带 P.x 也算）；
  4. 附录 B 可选：若保留则核对每单元登记、台账标「过渡页」的行不出现在单元里；
     没有附录 B 不拦——页序已由单元标题本身保证（v3.1 起附录 B 降级为可选）。

不计入主干页序：老师手写笔记页码、自编题、开头套件、收尾套件（v3.1 起只剩
自测+答案）；它们打乱行序不代表讲义乱序。

用法：
  python check-order.py <content.md> [--strict] [--json out.json] [--reverse] [--tol 0]
  --strict   有问题时返回 1（默认只报告，返回 0，与 check-glossary.py 一致）
  --reverse  额外打印「课件页码 → 页单元」反向速查（从 ## P.x 标题直接出，无需附录 B）
退出码：0 报告完毕（或全部通过）；--strict 且有硬问题时 1。
"""
import argparse
import json
import re
import sys

LEDGER_HEAD = re.compile(r'^#\s*附录\s*B')
SKIP_HEAD = re.compile(r'^##\s*0\.0\s*过渡页声明')
TABLE_ROW = re.compile(r'^\s*\|(.+)\|\s*$')
SEP_ROW = re.compile(r'^\|\s*[-: |]+\|\s*$')
# 页单元标题：## P.4 命令行参数（Command Line Parameters）
UNIT = re.compile(r'^##\s+P\.(\d+)\s+(.+?)\s*$')
# 正文页码锚点（课件 / 手写都算）
ANCHOR = re.compile(r'(?:课件|老师笔记|老师手写)[^\n]{0,12}?P\.(\d+)')
# 台账页码列：P.7 / P.7–P.8 / 裸 7
PAGE_FIRST = re.compile(r'P?\.?\s*(\d+)')
# 页单元号（台账「用在哪」列）：P.7 / 例题 P.7-1
UNIT_REF = re.compile(r'(?:例题\s*)?P\.(\d+)')


def parse_units(text):
    """返回页单元 [(page, title, body)]。"""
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
            if lines[k].startswith('# ') or LEDGER_HEAD.match(lines[k]):
                end = k
                break
        out.append({'page': page, 'title': title, 'body': '\n'.join(lines[i + 1:end])})
    return out


def parse_skip_decl(text):
    """解析 0.0 过渡页声明里的 P.x → set。"""
    lines = text.split('\n')
    start = None
    for i, ln in enumerate(lines):
        if SKIP_HEAD.match(ln):
            start = i
            break
    if start is None:
        return None
    pages = set()
    for ln in lines[start + 1:]:
        if ln.startswith('#') or ln.startswith('##'):
            break
        if ln.startswith('```'):
            continue
        m = re.search(r'P\.(\d+)', ln)
        if m:
            pages.add(int(m.group(1)))
    return pages


def parse_ledger(text):
    """解析附录 B → [(page|None, [unit_pages...], where)]。"""
    start = None
    lines = text.split('\n')
    for i, ln in enumerate(lines):
        if LEDGER_HEAD.match(ln):
            start = i
            break
    if start is None:
        return None
    rows = []
    for ln in lines[start + 1:]:
        if ln.startswith('# ') and not LEDGER_HEAD.match(ln):
            break
        m = TABLE_ROW.match(ln)
        if not m or SEP_ROW.match(ln.strip()):
            continue
        cells = [c.strip() for c in m.group(1).split('|')]
        if len(cells) < 3 or cells[1] == '页码' or cells[2] == '用在哪':
            continue
        pm = PAGE_FIRST.search(cells[1])
        page = int(pm.group(1)) if pm else None
        refs = [int(x) for x in UNIT_REF.findall(cells[2])]
        skip = bool(re.search(r'过渡页|未生成单元|跳过', cells[2]))
        rows.append({'page': page, 'refs': refs, 'where': cells[2], 'skip': skip})
    return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('content')
    ap.add_argument('--strict', action='store_true', help='有问题时返回 1')
    ap.add_argument('--json', default='')
    ap.add_argument('--reverse', action='store_true', help='打印「课件页码 → 页单元」反向速查')
    ap.add_argument('--tol', type=int, default=0, help='允许的页序回退页数，默认 0（严格单调）')
    ap.add_argument('--pages', type=int, default=0,
                    help='课件总页数；给了才能查出「末尾几页漏写」，建议总是给')
    args = ap.parse_args()

    text = open(args.content, encoding='utf-8').read()
    units = parse_units(text)
    skip_decl = parse_skip_decl(text)
    ledger = parse_ledger(text)

    print('== check-order（讲义页单元 ↔ 课件页序 v3.3）: %s ==' % args.content)
    if not units:
        # v3.3：0 页单元一律判 FAIL（不看 --strict）。旧格式讲义没有 `## P.x`，
        # 以前打印「没有找到 ## P.x 页单元，跳过」并 exit 0，连 --strict 都拦不住，
        # 等于页序完全没复算却显示通过——静默失败，必须拦下。
        if re.search(r'^##\s+P\.', text, re.M):
            print('!! 有「## P.」标题但解析不到页号：必须写成 `## P.6 标题` 或 `## P.6 ★ 标题`（P.x 后留一个空格）')
        else:
            print('!! 未找到任何 `## P.x` 页单元：页序无法复算，判 FAIL。')
            print('   若这是 v1/v2.x/v3.0 旧格式讲义，须先改写成逐页单元结构再跑门禁；0 单元不等于通过。')
        sys.exit(1)
    if skip_decl is None:
        print('!! 缺「## 0.0 过渡页声明」——过渡页无法复算（没有就写「无」）')
        if args.strict:
            sys.exit(1)
    if ledger is None:
        # v3.1：附录 B 降级为可选。页序由 ## P.x 标题保证，无台账不拦。
        print('注：无「# 附录 B 题源台账」——v3.1 起可选，页序仍由 ## P.x 标题复算。')
    else:
        print('附录 B 台账 %d 行（将额外核对登记一致性）。' % len(ledger))

    # 台账按页单元聚合：登记行数 + 首次课件页码（无台账时 reg 留空，下面用单元页号回退）
    reg = {}
    for r in (ledger or []):
        for pg in r['refs']:
            d = reg.setdefault(pg, {'rows': 0, 'pages': []})
            d['rows'] += 1
            if r['page'] is not None:
                d['pages'].append(r['page'])
        if r['skip'] and r['page'] is not None:
            reg.setdefault(r['page'], {'rows': 0, 'pages': []})['skip_declared'] = True

    print('页单元 %d 个｜过渡页声明 %s\n' % (
        len(units), ('%d 页' % len(skip_decl)) if skip_decl is not None else '缺'))
    header = '%-6s %-34s %-10s %-8s %s' % ('页单元', '标题', '台账首现页', '正文锚点', '状态')
    print(header)
    print('-' * 96)

    hard, seq = [], []
    page_set = set()
    for u in units:
        pg = u['page']
        page_set.add(pg)
        d = reg.get(pg, {'rows': 0, 'pages': []})
        first = min(d['pages']) if d['pages'] else (pg if ledger is None else None)
        anchors = sorted(set(int(x) for x in ANCHOR.findall(u['body'])))
        notes = []
        status = 'OK'

        if ledger is not None:
            if d['rows'] == 0:
                notes.append('附录 B 未登记')
                status = 'HARD'
            elif first is None:
                notes.append('台账仅自编题/无课件页码')
                status = 'SOFT'

        # 锚点只认正文里的「课件 P.x / 老师笔记 P.x」。
        # v4.3.4：删掉旧 fallback `not re.search(r'P\.%d' % pg, u['title'])`——title 在
        #   parse_units 里已剥离页号，拿它匹配 P.x 永远不成立，是段死代码，看着像
        #   有豁免其实没有。要豁免请在正文写锚点，不要把页号光写在标题里。
        if not anchors:
            notes.append('正文无「课件 P.x / 老师笔记 P.x」锚点（标题里的页号不算）')
            status = 'HARD'
        if skip_decl is not None and pg in skip_decl:
            notes.append('此页已声明为过渡页，却又生成了单元')
            status = 'HARD'

        if status == 'HARD':
            hard.append(('P.%d' % pg, notes))

        if first is not None:
            seq.append((pg, first))

        pg_s = ('P.%d' % first) if first is not None else '-'
        anc = ('%d 处' % len(anchors)) if anchors else '标题自带'
        print('%-6s %-34s %-10s %-8s %s%s' % (
            'P.%d' % pg, u['title'][:32], pg_s, anc, status,
            ('  / ' + '；'.join(notes)) if notes else ''))

    # 主干页序单调判定
    print('\n主干页序：' + ' → '.join('P.%d' % a for a, _ in seq))
    unit_pages = [u['page'] for u in units]
    back = [(unit_pages[i - 1], unit_pages[i])
            for i in range(1, len(unit_pages))
            if unit_pages[i] < unit_pages[i - 1] - args.tol]
    if back:
        for p, q in back:
            print('!! 页号回退超 %d 页：P.%d → P.%d' % (args.tol, p, q))
        hard.append(('页序', ['主干页单元号未单调递增']))
    else:
        print('主干页单元号单调递增 ✅（允许跳过声明的过渡页造成的间隔）')

    # 逐页覆盖校验（v4.3）：单元页 ∪ 声明跳过页 必须补齐 1..N
    covered_pages = set(unit_pages) | (skip_decl or set())
    top = args.pages or (max(covered_pages) if covered_pages else 0)
    miss = [p for p in range(1, top + 1) if p not in covered_pages]
    print('\n课件页覆盖：P.1–P.%d（%d 页）｜单元 %d 页 + 声明跳过 %d 页 → 覆盖 %d 页'
          % (top, top, len(unit_pages), len(skip_decl or ()), top - len(miss)))
    if miss:
        print('!! 漏页（既没生成单元，也没在「0.0 过渡页声明」里列出）：P.%s'
              % ', P.'.join(map(str, miss)))
        if not args.pages:
            print('   注：末尾页无法自动推断，核对时加 --pages <课件总页数>')
        hard.append(('覆盖', ['有课件页既无单元也无跳过声明']))
    else:
        print('逐页覆盖完整 ✅（每页要么有单元，要么已声明跳过）')

    # 过渡页一致性：声明的跳过页不应出现在单元；台账标过度的页也不应出现
    if skip_decl is not None:
        clash = sorted(skip_decl & page_set)
        if clash:
            print('!! 过渡页声明与单元冲突：P.%s' % ', P.'.join(map(str, clash)))
            hard.append(('过渡页', ['声明跳过的页仍生成了单元']))
        else:
            print('过渡页声明一致（%d 页均未生成单元）✅' % len(skip_decl))
    ledger_skip = sorted(pg for pg, d in reg.items() if d.get('skip_declared') and pg in page_set)
    if ledger_skip:
        print('!! 台账标注「未生成单元」的页仍出现：P.%s' % ', P.'.join(map(str, ledger_skip)))
        hard.append(('台账', ['台账标过度但正文有单元']))

    # 覆盖率（有台账才算登记覆盖；无台账时页序仍全由单元标题覆盖）
    if ledger is not None:
        covered = sum(1 for u in units if reg.get(u['page'], {'rows': 0})['rows'] > 0)
        print('\n台账登记 %d/%d 单元｜硬问题 %d 项' % (covered, len(units), len(hard)))
    else:
        covered = len(units)
        print('\n无台账，页序全由 %d 个单元标题覆盖｜硬问题 %d 项' % (len(units), len(hard)))

    if args.reverse:
        print('\n== 反向速查：课件页码 → 页单元 ==')
        if ledger is not None:
            rev = {}
            for r in ledger:
                if r['page'] is None:
                    continue
                for pg in r['refs']:
                    rev.setdefault(r['page'], set()).add(pg)
        else:
            # v3.1：直接从 ## P.x 标题出，单元页号即课件页号
            rev = {u['page']: {u['page']} for u in units}
        for pg in sorted(rev):
            print('  P.%-3d → %s' % (pg, '、'.join('P.%d' % x for x in sorted(rev[pg]))))

    if args.json:
        out = {'units': len(units), 'ledger_rows': len(ledger) if ledger is not None else 0,
               'skip_declared': sorted(skip_decl) if skip_decl is not None else None,
               'sequence': [{'page': a, 'first_page': b} for a, b in seq],
               'covered': covered, 'hard': hard}
        open(args.json, 'w', encoding='utf-8').write(json.dumps(out, ensure_ascii=False, indent=2))

    if hard:
        print('\n结论：有 %d 项硬问题，按 SKILL §3.3 修正后再交付。' % len(hard))
    else:
        print('\n结论：顺序对齐通过 ✅（讲义按课件页逐页展开，可用 PPT 顺页对照）')
    sys.exit(1 if (args.strict and hard) else 0)


if __name__ == '__main__':
    main()
