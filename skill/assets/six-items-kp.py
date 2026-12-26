# -*- coding: utf-8 -*-
"""six-items-kp.py — 无课件 K.x 四块结构/例题/自测档位检查。

查每个 `## K.x`：
  - 四块齐全、顺序固定且不重复：`先弄明白`（单段 ≤5 行）/ `讲解例题`（另一道完整例题，
    先用它把知识讲透：标题 `讲解例题 K.n-m（来源）`，含【题目】【讲解】【答案】；code 形态
    【题目】里要有完整代码块、不能只给省略片段）/ `推导`（≥3 行带中文括号依据、开头人话、
    「停下来问一句」、结尾「★ 记住这一句：」）/ `做一遍`（每节至少一道完整例题）；
  - `讲解例题` 与 `做一遍` 必须是两道不同的题（【题目】不能一样）；
  - 例题：标题 `例题 K.n-m（来源）`，来源只可自编/用户提供/材料 S#；四段
    【题目】【思路】【解】【答案】；本科及以上 `english_stem:true` 还要【英文题干】+`@@IT`；
    `english_stem:false` 不得出现英文题干段；formula 的【解】要有带数字的等式；
  - 全篇：`# 四、本讲自测` 题数等于 kp-config 的 self_test_count，有基础/进阶分层；
  - 不出现旧的 `解释课件内容` 三块。
用法：python six-items-kp.py <content.md> [--config kp-config.json] [--json out.json]
退出码：0 过；1 有缺项。
"""
from __future__ import annotations
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import kp_common as kc

REQ_BLOCKS = ['先弄明白', '讲解例题', '推导', '做一遍']
EX_HEAD = re.compile(r'^例题\s*K\.(\d+)[\-－](\d+)\s*[（(](.+?)[)）]\s*$', re.M)
TEACH_HEAD = re.compile(r'^讲解例题\s*K\.(\d+)[\-－](\d+)\s*[（(](.+?)[)）]\s*$', re.M)
FENCE_RE = re.compile(r'```[^\n]*\n([\s\S]*?)```')
SRC_OK = re.compile(r'(自编例题|自编变式|用户提供|材料\s*S\d+)')
SRC_FAKE = re.compile(r'(课件|真题(?!.*材料)|教材|课本|老师笔记|手写|P\.\d+)')


def parse_examples(block_text):
    ms = list(EX_HEAD.finditer(block_text or ''))
    out = []
    for i, m in enumerate(ms):
        end = ms[i + 1].start() if i + 1 < len(ms) else len(block_text)
        out.append({'k': int(m.group(1)), 'idx': int(m.group(2)), 'source': m.group(3).strip(),
                    'title': m.group(0).strip(), 'body': block_text[m.end():end]})
    return out


def parse_teaching(block_text):
    """解析 `讲解例题 K.n-m（来源）`，返回与 parse_examples 同形的列表。"""
    ms = list(TEACH_HEAD.finditer(block_text or ''))
    out = []
    for i, m in enumerate(ms):
        end = ms[i + 1].start() if i + 1 < len(ms) else len(block_text)
        out.append({'k': int(m.group(1)), 'idx': int(m.group(2)), 'source': m.group(3).strip(),
                    'title': m.group(0).strip(), 'body': block_text[m.end():end]})
    return out


def question_text(body, name='题目'):
    """取某一道题里 `【name】` 段的文字（压缩空白），用于判断两道题是不是同一题。"""
    m = re.search(r'【' + re.escape(name) + r'】\**\s*([\s\S]*?)(?=\n\s*(?:[-*]\s*)?\*\*?【|\n\s*(?:[-*]\s*)?【|\Z)', body or '')
    return re.sub(r'\s+', '', m.group(1)).strip() if m else ''


def explaining_paren(line):
    """行内是否有真正的人话解释括号；纯材料/图出处引用（材料 S1 P.1）不算。"""
    for m in kc.PAREN_CN.finditer(line or ''):
        inner = m.group(0)[1:-1].strip()
        cleaned = re.sub(r'材料\s*S\d+(?:\s*(?:P\.\d+(?:\s*[–—~—-]\s*P\.\d+)?|第\s*\d+\s*题))?', '', inner)
        cleaned = re.sub(r'(?:图|依据|见|如)?\s*[A-Za-z0-9.\-–—]+', '', cleaned)
        if len(re.sub(r'[\W_]+', '', cleaned)) >= 2:
            return True
    return False


def check_content_kids(content, cfg):
    """tone=kids：按小朋友版版式查（分招、轮到你、口诀、闯关题数、做完再看），不查 K.x 四块。"""
    rows = []

    def add(ok, label, detail=''):
        rows.append((bool(ok), label, detail))

    heads = re.findall(r'^#\s+(.+)$', content, re.M)
    add(any(re.search(r'第[一二三四五六七八九十0-9]+[招关]', h) for h in heads), '用「第几招/第几关」分步')
    add(bool(re.search(r'轮到你|你来试试|你来算', content)), '有「轮到你」留白练习')
    add(bool(re.search(r'小口诀|记住这一句', content)), '有小口诀/记住这一句')
    qsec = kc.section(content, r'^#\s*.*(?:小闯关|练一练|做一做)')
    qitems = kc.numbered_items(qsec) if qsec else []
    want = cfg.get('self_test_count')
    add(len(qitems) == want, '闯关题量符合档位', f'实际 {len(qitems)}，要求 {want}')
    asec = kc.section(content, r'^#\s*.*(?:做完再看|参考答案)')
    aitems = kc.numbered_items(asec) if asec else []
    add(len(aitems) == len(qitems) and bool(qitems), '答案覆盖全部闯关题', f'题 {len(qitems)}，答案 {len(aitems)}')
    add(('小提醒' in content) or ('小口诀' in content), '有给小朋友的小提醒')
    add(not re.search(r'【英文题干】|@@IT', content), '没有混入英文题干/@@IT')
    return rows


def check_content(content, cfg):
    rows = []

    def add(ok, label, detail=''):
        rows.append((bool(ok), label, detail))

    errs = kc.config_errors(cfg)
    if errs:
        add(False, 'kp-config.json', '；'.join(errs))
        return rows
    if cfg.get('tone') == 'kids':
        return check_content_kids(content, cfg)
    english = False  # 2026-12-26 起全面取消英文题干：不要求，出现即拦
    form = cfg.get('content_form')
    units = kc.split_k_units(content)
    add(len(units) >= 1, '有 K.x 单元', f'{len(units)} 个')

    old_blocks = []
    all_sources = []
    for u in units:
        kn = u['num']
        body = u['body']
        blocks, dup = kc.blocks_of(body)
        add(not dup, f'K.{kn} 块不重复', '重复：' + '、'.join(dup) if dup else '')
        if '解释课件内容' in body or '解释课件内容' in blocks:
            old_blocks.append(kn)
        missing = [b for b in REQ_BLOCKS if b not in blocks]
        add(not missing, f'K.{kn} 四块齐全', '缺：' + '、'.join(missing) if missing else '')
        order = [b for b in blocks if b in REQ_BLOCKS]
        add(order == REQ_BLOCKS, f'K.{kn} 四块顺序正确', ' → '.join(order))
        add(bool(kc.TAKE_RE.search(body)), f'K.{kn} 有「这一节只要带走」')

        # 先弄明白：单段 ≤5 行
        pre = blocks.get('先弄明白', '')
        nonempty = [l for l in pre.splitlines() if l.strip()]
        paras = [p for p in re.split(r'\n\s*\n', pre.strip()) if p.strip()] if pre.strip() else []
        ok_pre = bool(pre.strip()) and len(nonempty) <= 5 and len(paras) <= 1
        add(ok_pre, f'K.{kn} 先弄明白单段≤5行', f'{len(nonempty)} 行 / {len(paras)} 段')

        # 讲解例题：先拿另一道完整例题把知识讲透，再做「做一遍」
        teach = blocks.get('讲解例题', '')
        txs = parse_teaching(teach)
        tsame = [t for t in txs if t['k'] == kn]
        add(len(tsame) >= 1, f'K.{kn} 讲解例题至少一道本点讲解题',
            f'找到 {len(tsame)} 道' if tsame else '缺「讲解例题 K.%d-m（来源）」' % kn)
        bad_t_src, bad_t_seg, bad_t_len, bad_t_code = [], [], [], []
        for t in txs:
            tt = t['title'][:44]
            if not SRC_OK.search(t['source']):
                bad_t_src.append(tt)
            tb = t['body']
            for seg in ['【题目】', '【讲解】', '【答案】']:
                if seg not in tb:
                    bad_t_seg.append((t['idx'], seg))
            m_talk = re.search(r'【讲解】\**\s*([\s\S]*?)(?=\n\s*(?:[-*]\s*)?\*\*?【|\Z)', tb)
            talk = re.sub(r'\s+', '', m_talk.group(1)) if m_talk else ''
            if len(talk) < 60:
                bad_t_len.append(t['idx'])
            if form == 'code':
                # 代码课的讲解题必须有完整代码块（≥3 行非空），不能只给省略号片段
                code_blocks = FENCE_RE.findall(tb)
                if not any(len([ln for ln in cb.splitlines() if ln.strip()]) >= 3 for cb in code_blocks):
                    bad_t_code.append(t['idx'])
        if txs:
            add(not bad_t_src, f'K.{kn} 讲解例题来源合法', '；'.join(bad_t_src[:4]) if bad_t_src else '')
            add(not bad_t_seg, f'K.{kn} 讲解例题分段齐全', '；'.join(f'#{i}缺{s}' for i, s in bad_t_seg[:6]) if bad_t_seg else '')
            add(not bad_t_len, f'K.{kn} 讲解例题有讲解过程', ('题：' + '、'.join(map(str, bad_t_len))) if bad_t_len else '')
            if form == 'code':
                add(not bad_t_code, f'K.{kn} 讲解例题有完整代码块', ('题：' + '、'.join(map(str, bad_t_code))) if bad_t_code else '')

        # 推导
        der = blocks.get('推导', '')
        dlines = [l.strip() for l in der.splitlines() if l.strip()]
        qual = []
        first_qual = None
        for i, l in enumerate(dlines):
            if l.startswith('★') or l.startswith('停下来问一句') or l.startswith('>') or l.startswith('#'):
                continue
            if not explaining_paren(l):
                continue
            pm = kc.PAREN_CN.search(l)
            before = l[:pm.start()].strip() if pm else l
            if len(before) >= 4:
                qual.append(l)
                if first_qual is None:
                    first_qual = i
        add(len(qual) >= 3, f'K.{kn} 推导≥3行带中文括号依据', f'{len(qual)} 行')
        add('停下来问一句' in der, f'K.{kn} 推导有「停下来问一句」')
        add('★ 记住这一句' in der, f'K.{kn} 推导有「★ 记住这一句」')
        intro = ''
        if first_qual is not None:
            intro = '\n'.join(dlines[:first_qual]).strip()
        add(bool(first_qual) and len(intro) >= 8 and kc.has_cjk(intro), f'K.{kn} 推导开头有人话引入',
            '开头缺 2–4 句人话' if not (first_qual and len(intro) >= 8 and kc.has_cjk(intro)) else '')

        # 做一遍 / 例题
        work = blocks.get('做一遍', '')
        exs = parse_examples(work)
        same = [e for e in exs if e['k'] == kn]
        add(len(same) >= 1, f'K.{kn} 做一遍至少一道本点例题', f'找到 {len(same)} 道' if same else '没有 例题 K.%d-m（来源）' % kn)
        bad_src, bad_seg, bad_sol, bad_en, bad_extra = [], [], [], [], []
        for e in exs:
            all_sources.append(e)
            src = e['source']
            if not SRC_OK.search(src):
                bad_src.append(e['title'][:40])
            eb = e['body']
            need = ['【题目】', '【思路】', '【解】', '【答案】']
            for seg in need:
                if seg not in eb:
                    bad_seg.append((e['idx'], seg))
            if english:
                if '【英文题干】' not in eb:
                    bad_seg.append((e['idx'], '【英文题干】'))
                if '@@IT' not in eb:
                    bad_seg.append((e['idx'], '@@IT'))
            else:
                if '【英文题干】' in eb or '@@IT' in eb:
                    bad_en.append(e['idx'])
            sol = re.search(r'【解】([\s\S]{0,2500}?)(?=【答案】|$)', eb)
            soltxt = sol.group(1).strip() if sol else ''
            if form == 'formula':
                if not re.search(r'[=＝]\s*[-+−]?\d', soltxt):
                    bad_sol.append(e['idx'])
            else:
                if len(soltxt) < 12:
                    bad_sol.append(e['idx'])
            if re.search(r'【英文题干】', eb) and e['k'] != kn:
                pass
        if exs:
            add(not bad_src, f'K.{kn} 例题来源合法', '；'.join(bad_src[:4]) if bad_src else '')
            add(not bad_seg, f'K.{kn} 例题分段齐全', '；'.join(f'#{i}缺{s}' for i, s in bad_seg[:6]) if bad_seg else '')
            add(not bad_en, f'K.{kn} 档位不加英文', ('题：' + '、'.join(map(str, bad_en))) if bad_en else '')
            add(not bad_sol, f'K.{kn} 例题解答有过程', ('题：' + '、'.join(map(str, bad_sol))) if bad_sol else '')
        if txs and exs:
            talk_qs = [question_text(t['body']) for t in txs if t['k'] == kn]
            work_qs = [question_text(e['body']) for e in exs if e['k'] == kn]
            dup_q = [q for q in talk_qs if q and q in work_qs]
            add(not dup_q, f'K.{kn} 讲解例题与做一遍是两道不同的题',
                '两处【题目】文字相同，做一遍要用另一道题' if dup_q else '')
    add(not old_blocks, '未混入 P.x 旧三块', 'K：' + '、'.join(map(str, old_blocks)) if old_blocks else '')

    # 自测题数与分层
    selftest = kc.section(content, r'^#\s*四、本讲自测')
    qitems = kc.numbered_items(selftest) if selftest else []
    want = cfg.get('self_test_count')
    add(len(qitems) == want, '自测题量符合档位', f'实际 {len(qitems)}，要求 {want}')
    add(bool(qitems) and all(re.search(r'【(?:基础|进阶)】', b) for _, b in qitems), '自测题都有【基础】/【进阶】')
    # standard 模板：至少要有基础+进阶两档（按常见 5+3）
    if qitems:
        has_b = any('【基础】' in b for _, b in qitems)
        has_a = any('【进阶】' in b for _, b in qitems)
        add(has_b and has_a, '自测含基础+进阶', '基础' if has_b and not has_a else ('进阶' if has_a and not has_b else ''))
    return rows


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument('content')
    ap.add_argument('--config', default='')
    ap.add_argument('--json', default='')
    a = ap.parse_args(argv)
    content = kc.read_text(a.content)
    cfg = kc.load_config(a.config, a.content)
    rows = check_content(content, cfg or {})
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
