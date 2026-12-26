# -*- coding: utf-8 -*-
"""kp_common.py — 无课件 K.x 检查共用的小工具（parser / config / 结论）。"""
from __future__ import annotations

import json
import re
from pathlib import Path

STAGES = ['小学', '初中', '高中', '本科', '硕士', '博士']
DIFFICULTIES = ['入门', '标准', '提高']
FORMS = ['formula', 'reasoning', 'code']

K_HEAD = re.compile(r'^##\s+K\.(\d+)\s+(?P<star>★\s+)?(?P<title>.+?)\s*$', re.M)
TAKE_RE = re.compile(r'^>\s*\*\*这一节只要带走\*\*\s*[：:]\s*(.+?)\s*$', re.M)
PAREN_CN = re.compile(r'[（(](?:[^（()）]|[（(][^（()）]{1,40}[）)]){2,120}[）)]')
MATH_OP = re.compile(r'[=＝<>≤≥≠≈⟹⇒→⇔≡±∈⊂∪∩＋+−\-×÷/]')


def read_text(path) -> str:
    return Path(path).read_text(encoding='utf-8', errors='replace')


def load_config(path=None, content_path=None):
    """读 kp-config.json；找不到返回空 dict（调用方给明确错误）。"""
    cands = []
    if path:
        cands.append(Path(path))
    if content_path:
        cands.append(Path(content_path).resolve().parent / 'kp-config.json')
    cands += [Path('kp-config.json'), Path('..') / 'kp-config.json']
    for p in cands:
        if p and p.exists():
            try:
                return json.loads(p.read_text(encoding='utf-8'))
            except Exception:
                return None
    return {}


def config_errors(cfg):
    errs = []
    if not isinstance(cfg, dict) or not cfg:
        return ['找不到 kp-config.json 或无法解析']
    for k in ['mode', 'stage', 'difficulty', 'english_stem', 'content_form', 'self_test_count']:
        if k not in cfg:
            errs.append(f'kp-config 缺字段 {k}')
    if cfg.get('mode') not in (None, 'topic'):
        errs.append('kp-config.mode 应为 topic')
    if 'stage' in cfg and cfg.get('stage') not in STAGES:
        errs.append(f'学段不合法：{cfg.get("stage")}')
    if 'difficulty' in cfg and cfg.get('difficulty') not in DIFFICULTIES:
        errs.append(f'难度不合法：{cfg.get("difficulty")}')
    if 'content_form' in cfg and cfg.get('content_form') not in FORMS:
        errs.append(f'content_form 不合法：{cfg.get("content_form")}')
    if cfg.get('tone') is not None and cfg.get('tone') not in ('standard', 'kids'):
        errs.append(f'tone 不合法：{cfg.get("tone")}（只支持 standard / kids）')
    st = cfg.get('stage')
    n = cfg.get('self_test_count')
    if st in STAGES and n != 8:
        errs.append('所有学段 self_test_count 应为 8')
    # 2026-12-26：英文题干全面取消（所有学段/所有课程都不再生成）。
    if cfg.get('english_stem') is True:
        errs.append('已取消英文题干：kp-config 的 english_stem 必须为 false')
    return errs


def split_k_units(content):
    """按 `## K.n` 切单元；返回 [{'num','star','title','heading','body'}]。

    body 截止到下一个 K 标题或下一个一级标题（# ...）。
    """
    ms = list(K_HEAD.finditer(content))
    out = []
    for i, m in enumerate(ms):
        end = ms[i + 1].start() if i + 1 < len(ms) else len(content)
        nxt_h1 = re.search(r'^#\s+', content[m.end():end], re.M)
        if nxt_h1:
            end = m.end() + nxt_h1.start()
        out.append({
            'num': int(m.group(1)),
            'star': bool(m.group('star')),
            'title': m.group('title').strip(),
            'heading': m.group(0).strip(),
            'body': content[m.end():end].strip('\n'),
        })
    return out


def section(content, start_pat, end_pat=r'^#\s+'):
    """取一级标题起的段落（不含标题行，到下一个 # 标题为止）。"""
    m = re.search(start_pat, content, re.M)
    if not m:
        return ''
    nl = content.find('\n', m.end())
    start = len(content) if nl < 0 else nl + 1
    mm = re.search(end_pat, content[start:], re.M)
    return content[start:start + mm.start()] if mm else content[start:]


def blocks_of(unit_body):
    """取 `### xxx` 三块 → dict(name -> text)。重复同名只保留第一次并记录重复。"""
    heads = list(re.finditer(r'^###\s+(.+?)\s*$', unit_body, re.M))
    res, dup = {}, []
    for i, m in enumerate(heads):
        name = m.group(1).strip()
        end = heads[i + 1].start() if i + 1 < len(heads) else len(unit_body)
        text = unit_body[m.end():end].strip('\n')
        if name in res:
            dup.append(name)
        else:
            res[name] = text
    return res, dup


def k_refs_valid(text, n):
    """文本里的 K.x 引用是否都在 1..n。返回 (refs, bad)。"""
    refs = [int(x) for x in re.findall(r'K\.(\d+)', text)]
    return refs, sorted(set(x for x in refs if x < 1 or x > n))


def numbered_items(text):
    """取 markdown 编号列表项（行首 1. / 1、），返回 [(num, body)]。"""
    items = []
    for m in re.finditer(r'^\s*(\d+)[\.、]\s*(.+)$', text, re.M):
        items.append((int(m.group(1)), m.group(2).strip()))
    return items


def has_cjk(s):
    return bool(re.search(r'[\u4e00-\u9fff]', s or ''))
