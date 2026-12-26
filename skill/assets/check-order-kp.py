# -*- coding: utf-8 -*-
"""check-order-kp.py — 无课件 K.x 讲义的结构顺序与引用检查。

查：
  1. K.1…K.n 连续递增、标题非空、每个单元不是空的、有「这一节只要带走」；
  2. 开场 3 条动词开头的可检验目标（各回指真实 K.x）；
  3. `# 三、方法判定` 5–8 行，每条回指真实 K.x；
  4. `# 四、本讲自测` 题号连续、有【基础】/【进阶】；参考答案每题有 诊断 + 回看 K.x；
  5. 不出现假 P.x 锚点（材料引用的 `材料 S1 P.12` 不算）；
用法：python check-order-kp.py <content.md> [--config kp-config.json]
退出码：0 全过；1 有硬问题。
"""
from __future__ import annotations
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kp_common as kc


def check_order_kids(content, cfg):
    """tone=kids（小学小朋友版）：不要求 K.x 编号/学习目标/方法判定这些成人结构。"""
    rows = []

    def add(ok, label, detail=''):
        rows.append((bool(ok), label, detail))

    heads = re.findall(r'^#\s+(.+)$', content, re.M)
    add(len(heads) >= 3, '有开场和分块小标题', f'找到 {len(heads)} 个')
    add(any(re.search(r'第[一二三四五六七八九十0-9]+[招关]', h) for h in heads), '用「第几招/第几关」分步', '例如：第一招：一只一只试')
    add(bool(re.search(r'轮到你|你来试试|你来算', content)), '有「轮到你/你来试试」留白练习')
    add(('小口诀' in content) or ('记住这一句' in content), '有小口诀/记住这一句')
    add(bool(re.search(r'小闯关|练一练|做一做', content)), '有闯关练习')
    add(bool(re.search(r'做完再看|参考答案', content)), '有做完再看的答案区')
    banned = sorted(set(m.group(0) for m in re.finditer(r'学习目标|学习地图|方法判定|自测|诊断|回看|依据等级|学段|K\.\d+|第\s*\d+\s*讲', content)))
    add(not banned, '正文没有成人化/工程词', '出现：' + '、'.join(banned[:6]) if banned else '')
    bad_p = []
    for m in re.finditer(r'P\.(\d+)', content):
        pre = content[max(0, m.start() - 20):m.start()]
        if re.search(r'(?:材料\s*)?S\d+\s*$', pre) or re.search(r'材料\s*$', pre):
            continue
        bad_p.append(m.group(0))
    add(not bad_p, '无假 P.x 锚点', '；'.join(bad_p[:4]) if bad_p else '')
    return rows


def check_order(content, cfg):
    rows = []  # (ok, label, detail)

    def add(ok, label, detail=''):
        rows.append((bool(ok), label, detail))

    errs = kc.config_errors(cfg)
    if errs:
        add(False, 'kp-config.json', '；'.join(errs))
        return rows
    if cfg.get('tone') == 'kids':
        return check_order_kids(content, cfg)

    units = kc.split_k_units(content)
    nums = [u['num'] for u in units]
    add(len(units) >= 1, '有 K.x 单元', f'找到 {len(units)} 个')
    add(nums == list(range(1, len(units) + 1)), 'K 编号连续递增', f'实际：{nums}')

    n = len(units)
    bad_take = [u['num'] for u in units if not kc.TAKE_RE.search(u['body'])]
    add(not bad_take, '每节有「这一节只要带走」', '缺：' + '、'.join('K.%d' % x for x in bad_take) if bad_take else '')
    empty = [u['num'] for u in units if len(re.sub(r'[\s#>*：:★\-]+', '', u['body'])) < 30]
    add(not empty, '单元非空', '空/过短：' + '、'.join('K.%d' % x for x in empty) if empty else '')
    bad_title = [u['num'] for u in units if not u['title'] or len(u['title']) < 2]
    add(not bad_title, '每节有标题', '缺：' + '、'.join('K.%d' % x for x in bad_title) if bad_title else '')

    # 开场 3 条目标
    opening = kc.section(content, r'^#\s*一、这一讲在管什么')
    add(bool(opening.strip()), '开场「这一讲在管什么」存在')
    goal_zone = ''
    mg = re.search(r'学完这一讲[，,]?\s*(?:你能|你能够)[：:]?\s*(.*?)(?=^\s*先修桥|^##\s*学习地图|\Z)', opening, re.M | re.S)
    if not mg:
        mg = re.search(r'(?:^|\n)\s*1[\.、].*?(?=^\s*先修桥|^##\s*学习地图|\Z)', opening, re.M | re.S)
    if mg:
        goal_zone = mg.group(1) if mg.lastindex else mg.group(0)
    goals = kc.numbered_items(goal_zone) if goal_zone else []
    add(len(goals) == 3, '开场目标恰 3 条', f'找到 {len(goals)} 条')
    bad_goals = []
    for num, body in goals:
        refs, bad = kc.k_refs_valid(body, n)
        if not refs or bad:
            bad_goals.append(num)
    add(not bad_goals, '开场目标回指真实 K.x', '问题目标：' + '、'.join(map(str, bad_goals)) if bad_goals else '')

    # 方法判定 5–8 行，各回指 K.x
    method = kc.section(content, r'^#\s*三、方法判定')
    add(bool(method.strip()), '「方法判定」存在')
    mitems = kc.numbered_items(method) if method else []
    add(5 <= len(mitems) <= 8, '方法判定 5–8 行', f'找到 {len(mitems)} 行')
    bad_m = []
    for num, body in mitems:
        refs, bad = kc.k_refs_valid(body, n)
        if not refs or bad:
            bad_m.append(num)
    add(not bad_m, '方法判定各行回指真实 K.x', '问题行：' + '、'.join(map(str, bad_m)) if bad_m else '')

    # 自测 + 答案
    selftest = kc.section(content, r'^#\s*四、本讲自测')
    add(bool(selftest.strip()), '「本讲自测」存在')
    qitems = kc.numbered_items(selftest) if selftest else []
    add([x[0] for x in qitems] == list(range(1, len(qitems) + 1)), '自测题号连续', f'{len(qitems)} 题')
    no_level = [str(x[0]) for x in qitems if not re.search(r'【(?:基础|进阶)】', x[1])]
    add(not no_level, '自测每题标【基础】/【进阶】', '缺标：' + '、'.join(no_level) if no_level else '')

    answers = kc.section(content, r'^#\s*参考答案')
    add(bool(answers.strip()), '「参考答案」存在')
    ams = list(re.finditer(r'^\s*(\d+)[\.、]\s*', answers or '', re.M)) if answers else []
    add(len(ams) == len(qitems), '答案覆盖全部自测题', f'自测 {len(qitems)}，答案 {len(ams)}')
    bad_ans = []
    for i, m in enumerate(ams):
        end = ams[i + 1].start() if i + 1 < len(ams) else len(answers)
        body = answers[m.end():end]
        if ('**诊断**' not in body or not re.search(r'\*\*回看\*\*\s*[：:]', body)):
            bad_ans.append(m.group(1))
            continue
        refs = [int(x) for x in re.findall(r'K\.(\d+)', re.search(r'\*\*回看\*\*.*', body).group(0))]
        if not refs or any(x < 1 or x > n for x in refs):
            bad_ans.append(m.group(1))
    add(not bad_ans, '答案有诊断+回看且指到真实 K.x', '问题题号：' + '、'.join(bad_ans) if bad_ans else '')

    # 假 P.x 锚点（材料 S# P.x 引用不算）
    bad_p = []
    for m in re.finditer(r'P\.(\d+)', content):
        pre = content[max(0, m.start() - 20):m.start()]
        if re.search(r'(?:材料\s*)?S\d+\s*$', pre) or re.search(r'材料\s*$', pre):
            continue
        line = content[content.rfind('\n', 0, m.start()) + 1:content.find('\n', m.end())]
        bad_p.append(line.strip()[:50])
    add(not bad_p, '无假 P.x 锚点', '；'.join(bad_p[:4]) if bad_p else '')
    add('课件 P.' not in content and '老师笔记' not in content, '未混入 P.x 课件锚点')

    return rows


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('content')
    ap.add_argument('--config', default='')
    ap.add_argument('--json', default='')
    a = ap.parse_args(argv)
    content = kc.read_text(a.content)
    cfg = kc.load_config(a.config, a.content)
    rows = check_order(content, cfg or {})
    fails = 0
    for ok, label, detail in rows:
        print(f'[{"PASS" if ok else "FAIL"}] {label}' + (f' — {detail}' if detail else ''))
        fails += 0 if ok else 1
    print(f'\n{len(rows) - fails}/{len(rows)} PASS')
    if a.json:
        Path(a.json).write_text(json.dumps({'ok': not fails, 'rows': [{'ok': o, 'label': l, 'detail': d} for o, l, d in rows]}, ensure_ascii=False, indent=2), encoding='utf-8')
    return 0 if not fails else 1


if __name__ == '__main__':
    raise SystemExit(main())
