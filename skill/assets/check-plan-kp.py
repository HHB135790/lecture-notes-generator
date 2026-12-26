#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""check-plan-kp.py — K.x 起点判定与概念依赖检查。

检查任务目录的 ``knowledge-plan.json``（写作前必须落下的内部计划）：
  1. 终点目标 goal、从未说过的 prior_from_user、不假定项 not_assumed 是否写清；
  2. 概念/语法/术语/工具是否都有 teach_at（先修桥 / K.n / prior），prior 只能用于
     用户本次明确说过的已有基础；
  3. 每个例题的 uses 只能引用已经学过的概念（同 K 内先讲后做允许；不能拿后面的 K）；
  4. content.md 里每个 ``例题 K.n-m`` 都必须在计划里登记。

这个脚本只管“计划的结构与顺序”，不判语义；概念有没有真讲透由 L2 独立评审检查。

用法：
  python check-plan-kp.py --dir <任务目录> [--plan knowledge-plan.json]
                          [--content content.md] [--config kp-config.json]
退出码：0 全过；1 有错；2 参数/文件缺失。
"""
import argparse
import json
import re
import sys
from pathlib import Path


def main():
    try:
        sys.stdout.reconfigure(encoding='utf-8')
    except Exception:
        pass
    ap = argparse.ArgumentParser()
    ap.add_argument('--dir', default='.')
    ap.add_argument('--plan', default='')
    ap.add_argument('--content', default='')
    ap.add_argument('--config', default='')
    args = ap.parse_args()
    d = Path(args.dir).resolve()
    plan_path = Path(args.plan) if args.plan else d / 'knowledge-plan.json'
    content_path = Path(args.content) if args.content else d / 'content.md'
    rows = []

    def add(ok, label, detail=''):
        rows.append((bool(ok), label, detail))

    if not plan_path.is_file():
        add(False, 'knowledge-plan.json 存在', '缺文件：%s' % plan_path)
        print('[FAIL] knowledge-plan.json 存在 — 缺文件：%s' % plan_path)
        print('\n0/1 PASS')
        return 2
    try:
        plan = json.loads(plan_path.read_text(encoding='utf-8'))
    except Exception as e:
        print('[FAIL] knowledge-plan.json 可解析 — %s' % str(e)[:100])
        print('\n0/1 PASS')
        return 1

    add(isinstance(plan, dict), 'knowledge-plan.json 是 JSON 对象')
    if not isinstance(plan, dict):
        plan = {}

    goal = str(plan.get('goal') or '').strip()
    add(bool(goal), '写了终点目标 goal', goal[:90])

    prior_in = plan.get('prior_from_user')
    prior_ok = isinstance(prior_in, list)
    add(prior_ok, 'prior_from_user 是数组（用户本次明确说过的已有基础；没说就空数组）',
        '实际：%s' % type(prior_in).__name__ if not prior_ok else '')
    prior = [str(x).strip() for x in (prior_in if isinstance(prior_in, list) else []) if str(x).strip()]
    not_assumed = plan.get('not_assumed')
    add(isinstance(not_assumed, list) and len(not_assumed) > 0,
        'not_assumed 列出不替学习者假定的先修/背景', '、'.join(str(x) for x in not_assumed[:6]) if isinstance(not_assumed, list) else '')

    concepts = plan.get('concepts')
    ok_concepts = isinstance(concepts, list) and len(concepts) > 0
    add(ok_concepts, 'concepts 数组非空（术语/语法/工具/概念及其首次教授位置）')
    cmap = {}
    if isinstance(concepts, list):
        for i, c in enumerate(concepts, 1):
            if not isinstance(c, dict):
                add(False, 'concepts[%d] 是对象' % i)
                continue
            cid = str(c.get('id') or '').strip()
            name = str(c.get('name') or '').strip()
            teach = str(c.get('teach_at') or '').strip()
            if not cid or not name or not teach:
                add(False, 'concepts[%d] 的 id/name/teach_at 都必填' % i, '实际：id=%r name=%r teach_at=%r' % (cid[:20], name[:30], teach[:30]))
                continue
            if cid in cmap:
                add(False, '概念 id 唯一：%s' % cid)
                continue
            if teach not in ('先修桥', 'bridge', 'prior') and not re.fullmatch(r'K\.\d+', teach):
                add(False, '概念 %s 的 teach_at 不合法：%s（只可 先修桥/bridge/prior/K.n）' % (cid, teach))
                continue
            if teach == 'prior' and not prior:
                add(False, '概念 %s 标成 prior，但用户本次没说有任何已有基础' % cid, 'prior_from_user 是空的，不能把未教的东西当先修')
                continue
            cmap[cid] = {'name': name, 'teach': teach}
        add(bool(cmap), '已登记概念清单', '共 %d 个概念' % len(cmap))

    exercises = plan.get('exercises')
    ex_map = {}
    if isinstance(exercises, list):
        ok_ex = True
        for i, ex in enumerate(exercises, 1):
            if not isinstance(ex, dict):
                add(False, 'exercises[%d] 是对象' % i); ok_ex = False; continue
            eid = str(ex.get('id') or '').strip()
            uses = ex.get('uses')
            if not eid or not isinstance(uses, list) or not uses:
                add(False, '例题 %s 的 id 与 uses（至少一个已学概念）必填' % (eid or i)); ok_ex = False; continue
            if eid in ex_map:
                add(False, '例题 id 唯一：%s' % eid); ok_ex = False; continue
            ex_map[eid] = [str(u).strip() for u in uses if str(u).strip()]
        add(isinstance(exercises, list) and ok_ex, 'exercises 数组可解析（可空：无编号例题的 kids 版式）')
        if not isinstance(exercises, list):
            ex_map = {}
    else:
        add(False, 'exercises 是数组')

    # 先修顺序：同一 K 内的概念可以在该 K 的「做一遍」之前教；后续 K 的概念不能用在前面的例题里
    for eid, uses in ex_map.items():
        m = re.match(r'^K\.(\d+)-', eid)
        owner = int(m.group(1)) if m else None
        for u in uses:
            if u not in cmap:
                add(False, '例题 %s 用了未登记的概念 %s' % (eid, u), '先在 concepts 里登记并安排 teach_at')
                continue
            teach = cmap[u]['teach']
            if teach == 'prior':
                if not prior:
                    add(False, '例题 %s 用了 prior 概念 %s，但没说明先修' % (eid, u))
                continue
            if teach in ('先修桥', 'bridge'):
                continue
            tm = re.fullmatch(r'K\.(\d+)', teach)
            if owner is not None and tm and int(tm.group(1)) > owner:
                add(False, '未教先用：例题 %s 用了 %s，但它到 %s 才教' % (eid, u, teach),
                    '应把它移到 %s 之前教（或删掉这处使用 / 把例题后移）' % eid)

    # 每个编号练习题（做一遍里顶格的「例题 K.n-m」）都要登记；
    # 「讲解例题 K.n-m」是先在正文讲知识的讲解题，不是做一遍的练习题，不混进 exercises。
    # 无编号例题的小孩版式（没有“例题 K.n-m”字样）跳过
    if content_path.is_file():
        content = content_path.read_text(encoding='utf-8', errors='replace')
        found = re.findall(r'^例题\s*(K\.\d+-\d+)', content, re.M)
        missing = [e for e in sorted(set(found)) if e not in ex_map]
        add(not missing, 'content.md 里的每个编号例题都已登记在 exercises',
            '缺：%s' % '、'.join(missing[:8]) if missing else ('共 %d 个' % len(set(found)) if found else '无编号例题（可能为 kids 版式）'))
    else:
        add(False, 'content.md 存在（检查例题登记用）', str(content_path))

    passed = sum(1 for ok, _, _ in rows if ok)
    failed = len(rows) - passed
    # 只有失败行才逐条打印；通过行也打出来，方便看清计划做了什么
    for ok, label, detail in rows:
        print(('[PASS] ' if ok else '[FAIL] ') + label + ((' — ' + detail) if detail else ''))
    print('\n%d/%d PASS' % (passed, len(rows)))
    return 0 if failed == 0 else 1


if __name__ == '__main__':
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except Exception as e:
        print('[FAIL] check-plan-kp 运行出错：%s' % e)
        sys.exit(1)
