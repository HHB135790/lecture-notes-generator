# -*- coding: utf-8 -*-
"""check-glossary.py — 中英对照分层检查（术语标注 + 术语表登记）。

词库有两种格式，自动识别：
- 旧两列：`| 中文 | English |` → legacy 规则：术语首现带一次括注即可。
- 新四列：`| 中文 | English | 缩写/简称 | 层级 |` → tiered 规则：
    A 高频：每个知识点（## x.x 节）首现带全称，关键结论行（★ / 【答案】/ 速查 / 模板 / 最后十句 / 易混对照）带一次；
    B 中频：每个知识点首现带一次全称（同 A 但不要求关键结论行）；
    C 低频：正文不要求带，只做登记（附录 A 收录即可）。
  A/B 都不要求「字面每次出现都标」——那会把正文淹没在括注里；首现 + 关键处重复已足够认词与强化记忆。
  「—」表示没有缩写；层级缺省按 B 处理。

检查范围排除附录 A 之后的内容（术语表自身不算正文），避免自我命中。

用法：
  python check-glossary.py --content content.md --lexicon assets/lexicons/linear-algebra.md
  python check-glossary.py --content content.md --lexicon <lex> --strict   # 有未标注时退出码 1
  python check-glossary.py --content content.md --lexicon <lex> --json out.json

退出码：默认 0（只报告，C 档记录即可）；--strict 时若有未标注则 1。
"""
import argparse
import json
import re
import sys


GENERIC = {'变量', '数据类型', '表达式', '运算符', '数组', '分支 / 循环', '函数原型',
           '形参 / 实参', '值传递', '字符串', '字符数组', '终止符', '递归', '缓冲区', '溢出'}


def parse_lexicon(path):
    """返回 [(zh, en, abbr, tier)]；tier 为 '' 表示旧两列词库（legacy）。"""
    rows = []
    for ln in open(path, encoding='utf-8'):
        if not ln.strip().startswith('|'):
            continue
        cells = [c.strip() for c in ln.strip().strip('|').split('|')]
        if len(cells) < 2:
            continue
        zh, en = cells[0], cells[1]
        if zh in ('中文', '---') or set(zh) <= set('-: '):
            continue
        if not zh or not en:
            continue
        abbr = cells[2] if len(cells) >= 3 else ''
        if abbr == '—':
            abbr = ''
        tier = (cells[3].strip().upper() if len(cells) >= 4 and cells[3].strip() else '')
        if tier not in ('A', 'B', 'C'):
            tier = ''
        rows.append((zh, en, abbr, tier))
    return rows


# 知识点/页单元锚点：旧数字节 `## 6.3`、逐页 `## P.2`、无课件 `## K.1`。
# 2026-12-14 修：原正则只认 `## 数字.数字`，逐页结构下所有 P.x 单元不分节，
# A/B 的「每个知识点首现」实际退化成「整份首现一次」。
SECTION_HEAD = re.compile(r'^##\s+(?:(?!0\.)(\d+)(?:\.\d+)+|P\.\d+|K\.\d+)(?=\s|$)', re.M)


def section_of(text, pos):
    """返回 pos 所在知识点/页单元的 ## 标题行号，没有则 0。

    认三种锚点：`## 6.3.1`（旧知识点节）、`## P.2`（逐页单元）、`## K.1`（无课件知识点）。
    `## 0.0 过渡页声明` / `## 0.x 骨架` 也算一节，术语在那里首现同样要标。
    """
    before = text[:pos]
    ms = list(SECTION_HEAD.finditer(before))
    if not ms:
        return 0
    m = ms[-1]
    return before[:m.start()].count('\n') + 1


def annotated(text, start, end, en, abbr):
    """术语出现位置附近是否已有英文标注（全称或缩写，前后各 60 字）。"""
    window = text[max(0, start - 60): min(len(text), end + 60)]
    for cand in (en, abbr):
        if not cand:
            continue
        if re.search(re.escape(cand), window, re.I):
            return True
        head = cand.split('/')[0].strip()
        if head and re.search(re.escape(head), window, re.I):
            return True
    return False


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--content', required=True)
    ap.add_argument('--lexicon', required=True)
    ap.add_argument('--json', default='')
    ap.add_argument('--legacy', action='store_true', help='强制旧规则（只看首现一次），回放老讲义用')
    ap.add_argument('--strict', action='store_true', help='有未标注时退出码 1（默认只报告，C 档不拦）')
    args = ap.parse_args()
    text = open(args.content, encoding='utf-8').read()
    rows = parse_lexicon(args.lexicon)
    tiered = any(r[3] for r in rows) and not args.legacy

    # 排除附录 A 术语表自身（附录里的中文—英文并列会被误判为已标注）
    cut = re.search(r'^#\s*附录\s*A\b.*$', text, re.M)
    body = text[:cut.start()] if cut else text

    missing_a, missing_b, absent = [], [], []
    ok_a = ok_b = ok_c = 0
    occupied = []  # 长词优先占位：短词落在长词内部时不单独计数，避免「相容/相容性定理」误报
    ordered = sorted(rows, key=lambda r: -len(r[0]))
    for zh, en, abbr, tier in ordered:
        if zh in GENERIC:
            continue
        positions = []
        for m in re.finditer(re.escape(zh), body):
            p, q = m.start(), m.end()
            if any(p < e and s < q for s, e in occupied):
                continue
            occupied.append((p, q))
            positions.append(p)
        if not positions:
            absent.append((zh, en, tier))
            continue
        if not tiered:
            if annotated(body, positions[0], positions[0] + len(zh), en, abbr):
                ok_b += 1
            else:
                missing_b.append((zh, en, 1, [(positions[0], 0)]))
            continue
        if tier == 'C':
            ok_c += 1
            continue
        if tier in ('A', 'B'):
            # A/B 共同底线：每个知识点首现带一次英文。
            seen, bad = set(), []
            for p in positions:
                sec = section_of(body, p)
                if sec in seen:
                    continue
                seen.add(sec)
                if not annotated(body, p, p + len(zh), en, abbr):
                    bad.append((p, sec))
            target = missing_a if tier == 'A' else missing_b
            if bad:
                target.append((zh, en, len(bad), bad[:6]))
            else:
                if tier == 'A':
                    ok_a += 1
                else:
                    ok_b += 1

    mode = 'tiered' if tiered else 'legacy'
    print(f'== glossary [{mode}]: {args.content} vs {args.lexicon} ==')
    print(f'术语表 {len(rows)} 条；A 首现通过 {ok_a} / 未通过 {len(missing_a)}；'
          f'B 首现通过 {ok_b} / 未通过 {len(missing_b)}；C 登记 {ok_c}；'
          f'本讲未出现 {len(absent)} 条\n')
    for zh, en, n, spots in missing_a:
        lines = '、'.join(f'L{sec}' for _, sec in spots)
        print(f'[A 首现未标] {zh}（{en}）：{n} 节未标，例 {lines}')
    for zh, en, n, spots in missing_b:
        lines = '、'.join(f'L{sec}' for _, sec in spots)
        print(f'[B 首现未标] {zh}（{en}）：{n} 节未标，例 {lines}')
    if absent:
        print('\n[术语表有但本讲正文没出现，只进附录] ' + '、'.join(zh for zh, _, _ in absent))

    if args.json:
        open(args.json, 'w', encoding='utf-8').write(json.dumps({
            'mode': mode, 'total': len(rows),
            'ok_a': ok_a, 'ok_b': ok_b, 'ok_c': ok_c,
            'missing_a': [{'zh': z, 'en': e, 'n': n, 'spots': s} for z, e, n, s in missing_a],
            'missing_b': [{'zh': z, 'en': e, 'n': n, 'spots': s} for z, e, n, s in missing_b],
            'absent': [{'zh': z, 'en': e, 'tier': t} for z, e, t in absent],
        }, ensure_ascii=False, indent=2))
    sys.exit(1 if (args.strict and (missing_a or missing_b)) else 0)


if __name__ == '__main__':
    main()
