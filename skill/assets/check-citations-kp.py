# -*- coding: utf-8 -*-
"""check-citations-kp.py — K.x 佐证 / P.x 补充材料的引用硬校验。

查正文里的 `材料 S#` 是否：
  - 在内部 `materials.md` 清单里存在且在清单里可读（不能引用 unreadable 材料）；
  - 若同时写了 `P.x` 页码 / `第 x 题`，不超过登记的可读范围。
用法：python check-citations-kp.py <content.md> [--materials materials.md]
退出码：0 通过；1 有硬问题。
"""
from __future__ import annotations
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kp_common as kc


def parse_manifest(text):
    """解析 markdown 表格清单。返回 {S号: {'raw':行, 'status':..., 'pages':范围文本, 'maxp':int|None, 'maxq':int|None}}。"""
    rows = {}
    for ln in (text or '').splitlines():
        if not ln.strip().startswith('|'):
            continue
        cols = [c.strip() for c in ln.strip().strip('|').split('|')]
        if not cols:
            continue
        m = re.fullmatch(r'(S\d+)', cols[0].replace('**', '').strip())
        if not m:
            continue
        sid = m.group(1)
        raw = ln
        # 列约定：编号 | 文件名/来源 | 类型 | 可读页/题范围 | 读取状态 | 用来干什么
        cols = [c.replace('**', '').strip() for c in cols]
        cols += [''] * (6 - len(cols))
        rng = cols[3] if len(cols) > 3 else ''
        status = cols[4].lower() if len(cols) > 4 else ''
        # 容错：如果状态列没写清，就在整行找 ok/partial/unreadable
        if not re.search(r'unreadable|partial|\bok\b|正常|可读', status):
            if re.search(r'unreadable|读不出|不可读', raw):
                status = 'unreadable'
            elif 'partial' in raw:
                status = 'partial'
            elif re.search(r'\bok\b|正常|可读', raw):
                status = 'ok'
        nums_p = [int(x) for x in re.findall(r'P\.(\d+)', rng)]
        maxp = max(nums_p) if nums_p else None
        # 第 3–8 题 / 第3题 / 题 3-8
        qnums = []
        for a, b in re.findall(r'第\s*(\d+)\s*(?:[–—\-~～至到]\s*(\d+))?\s*题', rng):
            qnums.append(int(a))
            if b:
                qnums.append(int(b))
        for a, b in re.findall(r'题\s*(\d+)\s*(?:[–—\-~～至到]\s*(\d+))?', rng):
            qnums.append(int(a))
            if b:
                qnums.append(int(b))
        maxq = max(qnums) if qnums else None
        rows[sid] = {'raw': raw, 'status': status or 'ok', 'range': rng, 'maxp': maxp, 'maxq': maxq}
    return rows


def check_citations(content, materials_text=None, materials_path=None):
    errors, checked = [], []
    manifest = parse_manifest(materials_text or '')
    has_table = bool(manifest)
    # 若有清单，检查是否混入 unreadable（本轮要求只要有一份读不出就早退，不应交付）
    if has_table:
        bad_rows = [sid for sid, v in manifest.items() if v['status'] == 'unreadable']
        if bad_rows:
            errors.append('materials.md 里有读不出的材料（不应进入写作）：' + '、'.join(bad_rows))
    for m in re.finditer(r'材料\s*(S\d+)', content or ''):
        sid = m.group(1)
        tail = content[m.end():m.end() + 40]
        pm = re.search(r'P\.(\d+)', tail)
        qm = re.search(r'第\s*(\d+)\s*题', tail)
        item = manifest.get(sid)
        if not item:
            errors.append(f'引用 {sid} 但 materials.md 里没有这份材料')
            continue
        if item['status'] == 'unreadable':
            errors.append(f'引用了读不出的材料 {sid}')
            continue
        if pm and item['maxp'] is not None and int(pm.group(1)) > item['maxp']:
            errors.append(f'{sid} 引用 P.{pm.group(1)} 超过登记可读页 P.{item["maxp"]}')
        if qm and item['maxq'] is not None and int(qm.group(1)) > item['maxq']:
            errors.append(f'{sid} 引用第 {qm.group(1)} 题超过登记范围（最大第 {item["maxq"]} 题）')
        checked.append(sid + (' ' + pm.group(0) if pm else '') + (' ' + qm.group(0) if qm else ''))
    if re.search(r'材料\s*S\d+', content or '') and not has_table:
        errors.append('正文引用了材料 S#，但没有可读的 materials.md 清单')
    return {'ok': not errors, 'errors': errors, 'checked': checked, 'manifest': manifest}


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('content')
    ap.add_argument('--materials', default='')
    ap.add_argument('--json', default='')
    a = ap.parse_args(argv)
    content = kc.read_text(a.content)
    mp = Path(a.materials) if a.materials else Path(a.content).resolve().parent / 'materials.md'
    mt = mp.read_text(encoding='utf-8', errors='replace') if mp.exists() else ''
    rep = check_citations(content, mt, str(mp) if mp.exists() else None)
    for e in rep['errors']:
        print('[FAIL]', e)
    if rep['ok']:
        print('[PASS] 引用校验通过' + (f'：{len(rep["checked"])} 处' if rep['checked'] else '（正文无材料引用）'))
    if a.json:
        Path(a.json).write_text(json.dumps(rep, ensure_ascii=False, indent=2, default=str), encoding='utf-8')
    return 0 if rep['ok'] else 1


if __name__ == '__main__':
    raise SystemExit(main())
