# -*- coding: utf-8 -*-
"""gate.py — 交付门禁：报告齐 + 真复算，缺一不许交付。

v4.3 起不再只看报告自述，默认**内联复跑**三套检查（可用 --no-inline 关闭）：

  1. content.md 存在；
  2. check-order.py --strict（页序 + 逐页覆盖）硬问题 0；
  3. six-items.py 缺项 0；
  4. spec.json 存在且 verify.py 复算 FAIL 0（无计算题的讲可 --no-inline 跳过）；
  5. 本次**要求**的讲义格式都在（按用户勾选的 formats：只勾 Word 就只查 docx，勾了两样才两样都要）；
  6. verify-report.md 存在且 FAIL 计数 0；
  7. l2-review*.md 存在、≥2000 字符、含台账/判定；「必须改：N 条」N>0 时有 fix-log 处理记录；
  8. fix-log.md 存在（L2 提到相悖/无据时必需）；
  9. --strict 时报告不早于讲义（先验后交）。

用法：
  python gate.py --dir <讲义目录> [--content content.md] [--spec spec.json]
                 [--pages <课件总页数>] [--no-inline] [--strict]
                 [--formats docx,pdf]
格式来源优先级：命令行 --formats > 任务目录 task.json 的 formats > 默认 docx+pdf（保持旧行为）。
退出码：0 可交付；1 拦下。
"""
import argparse
import glob
import json
import os
import re
import subprocess
import sys
import time


def find_docx(d):
    # v4.3 修：glob 返回绝对路径，原来用 f.startswith('~$') 永远不成立，
    # Word 的锁文件会被当成讲义。改判 basename。
    cands = [f for f in glob.glob(os.path.join(d, '*.docx'))
             if not os.path.basename(f).startswith('~$')]
    if not cands:
        return None
    return max(cands, key=os.path.getmtime)


def find_pdf(d):
    cands = [f for f in glob.glob(os.path.join(d, '*.pdf'))
             if not os.path.basename(f).startswith('~$')]
    return max(cands, key=os.path.getmtime) if cands else None


VALID_FORMATS = ('docx', 'pdf')
DEFAULT_FORMATS = ['docx', 'pdf']


def parse_formats(value):
    """把 --formats / task.json 的 formats 解析成格式列表；非法值忽略。"""
    if value is None:
        return []
    if isinstance(value, str):
        parts = re.split(r'[,;\s]+', value)
    elif isinstance(value, (list, tuple)):
        parts = [str(x) for x in value]
    else:
        return []
    out = []
    for part in parts:
        p = str(part).strip().lower()
        if p in VALID_FORMATS and p not in out:
            out.append(p)
    return [f for f in VALID_FORMATS if f in out]


def resolve_formats(args, d):
    """本次任务要求哪些格式：命令行 --formats > task.json 的 formats > 默认 docx+pdf。

    返回 (formats, 来源说明, 被忽略的非法值列表)。
    """
    ignored = []
    raw = getattr(args, 'formats', '') or ''
    if raw:
        parts = re.split(r'[,;\s]+', str(raw))
        for part in parts:
            p = str(part).strip().lower()
            if p and p not in VALID_FORMATS:
                ignored.append(p)
        fmts = parse_formats(raw)
        if fmts:
            return fmts, '命令行 --formats', ignored
        # 全是非法值：按没给格式处理，继续往下找来源
    tj = os.path.join(d, 'task.json')
    if os.path.exists(tj):
        try:
            with open(tj, encoding='utf-8') as fh:
                data = json.load(fh)
        except Exception:
            data = None
        if isinstance(data, dict):
            lst = data.get('formats')
            if isinstance(lst, str):
                lst = [lst]
            if isinstance(lst, (list, tuple)):
                for x in lst:
                    p = str(x).strip().lower()
                    if p and p not in VALID_FORMATS:
                        ignored.append(p)
                fmts = parse_formats(lst)
                if fmts:
                    return fmts, 'task.json 的 formats', ignored
    return list(DEFAULT_FORMATS), '默认（docx+pdf，与旧行为一致）', ignored


def check_formats(d, fmts, ck, docx=None, pdf=None):
    """只查本次要求的格式；没勾的格式缺了不算错。P.x 与 K.x 共用这一份实现。"""
    if docx is None:
        docx = find_docx(d)
    if pdf is None:
        pdf = find_pdf(d)
    if 'docx' in fmts:
        ck('讲义 docx 存在', bool(docx) and os.path.exists(docx),
           docx or '未找到（本次要求 docx）')
    if 'pdf' in fmts:
        ck('讲义 pdf 存在', bool(pdf), pdf or '未找到（本次要求 pdf）')
    return docx, pdf


def read(p):
    try:
        return open(p, encoding='utf-8', errors='ignore').read()
    except Exception:
        return ''


def run_script(name, *argv, py=None):
    """跑同目录下的检查脚本，返回 (returncode, 合并输出)。脚本缺失返回 (None, 说明)。"""
    here = os.path.dirname(os.path.abspath(__file__))
    path = os.path.join(here, name)
    if not os.path.exists(path):
        return None, f'脚本缺失：{name}'
    env = dict(os.environ, PYTHONIOENCODING='utf-8')
    cmd = list(py or [sys.executable]) + [path, *argv]
    p = subprocess.run(cmd, capture_output=True,
                       text=True, encoding='utf-8', errors='ignore', env=env)
    return p.returncode, (p.stdout or '') + (p.stderr or '')


def numpy_python():
    """verify.py 依赖 numpy；当前解释器没有时退回 py -3.12。返回命令行前缀或 None。"""
    for cand in ([sys.executable], ['py', '-3.12'], ['py', '-3.11'], ['python3']):
        try:
            p = subprocess.run(list(cand) + ['-c', 'import numpy'], capture_output=True)
            if p.returncode == 0:
                return cand
        except Exception:
            continue
    return None


def headline(out):
    """从检查输出里挑一行最能说明问题的。"""
    for ln in (out or '').split('\n'):
        if ln.strip().startswith('!!'):
            return ln.strip()[2:].strip()[:70]
    for ln in (out or '').split('\n'):
        if '结论' in ln:
            return ln.strip()[:70]
    return ''


def tail_line(out, n=80):
    """取输出末尾的说明行（倒数第二行；不足两行时退到最后一行）——别让空索引把 gate 自己搞崩。"""
    lines = (out or '').strip().split('\n')
    if not lines:
        return ''
    pick = lines[-2] if len(lines) >= 2 else lines[-1]
    return pick[:n]


def run_l2_checks(d, ck):
    """L2 报告与复审闭环检查（P.x / K.x 共用）。

    最新一份 l2-review*.md（按修改时间）就是最新一轮评审：它的「必须改：N 条」
    必须为 0 才放行。首轮/任一轮 A>0 时，fix-log 只用于记录怎么改，不能代替
    复审；改完正文要另开一轮全新上下文的 L2 复审（报告另存 l2-review-2.md…），
    直到最新一轮台账为 0。返回最新的 L2 报告路径。
    """
    _l2s = glob.glob(os.path.join(d, 'l2-review*.md'))
    lp = max(_l2s, key=os.path.getmtime) if _l2s else os.path.join(d, 'l2-review.md')
    fp = os.path.join(d, 'fix-log.md')
    ltxt = read(lp)
    ck('L2 报告存在', os.path.exists(lp))
    ck('L2 报告有内容', len(ltxt) >= 2000, f'{len(ltxt)} 字符（要求 ≥2000）')
    ck('L2 含台账/判定', ('必须改' in ltxt) or ('论断台账' in ltxt) or ('相悖' in ltxt) or ('无据' in ltxt))
    m = re.search(r'必须改[：:]\s*(\d+)\s*条', ltxt)
    latest_name = os.path.basename(lp)
    if m:
        must = int(m.group(1))
        if must == 0:
            ck('最新一轮 L2「必须改」为 0', True, latest_name)
        else:
            ck('最新一轮 L2「必须改」为 0（改完须独立复审）', False,
               f'{latest_name} 仍有 {must} 条必须改；fix-log 不能代替复审——改完正文后另开一轮全新上下文复审，'
               f'报告另存 l2-review-2.md（台账须 0 条）')
    else:
        ck('最新一轮 L2 有「必须改：N 条」台账', False, latest_name)
    all_l2 = [read(p) for p in _l2s] if _l2s else ([ltxt] if ltxt else [])
    any_a = False
    for t in all_l2:
        mm = re.search(r'必须改[：:]\s*(\d+)\s*条', t)
        if mm and int(mm.group(1)) > 0:
            any_a = True
    need_fix = any_a or any(('相悖' in t) or ('无据' in t) for t in all_l2)
    ck('fix-log 存在（任一 L2 有必须改/相悖/无据时必需）', (not need_fix) or os.path.exists(fp))
    return lp


def run_kp_gate(args):
    """无课件 K.x 交付门禁：结构与 K.x 档位为准，不要求课件页数/过渡页/课件库。"""
    import json
    d = os.path.abspath(args.dir)
    content = args.content or os.path.join(d, 'content.md')
    cfgp = os.path.join(d, 'kp-config.json')
    specp = args.spec or os.path.join(d, 'spec.json')
    fmts, fmt_src, fmt_ignored = resolve_formats(args, d)
    docx = args.docx or find_docx(d)
    pdf = find_pdf(d)
    checks = []

    def ck(name, ok, detail=''):
        checks.append((name, bool(ok), detail))

    cfg = {}
    if os.path.exists(cfgp):
        try:
            cfg = json.load(open(cfgp, encoding='utf-8'))
        except Exception as e:
            cfg = {}
            ck('kp-config.json 可解析', False, str(e)[:60])
    ck('brief.md 存在', os.path.exists(os.path.join(d, 'brief.md')))
    ck('kp-config.json 存在', os.path.exists(cfgp))
    ck('content.md 存在', os.path.exists(content), content)
    check_formats(d, fmts, ck, docx=docx, pdf=pdf)

    if os.path.exists(content):
        rc, out = run_script('check-order-kp.py', content, '--config', cfgp)
        ck('check-order-kp 通过', rc == 0, '未运行' if rc is None else (headline(out) or tail_line(out)))
        rc2, out2 = run_script('six-items-kp.py', content, '--config', cfgp)
        ck('six-items-kp 通过', rc2 == 0, '未运行' if rc2 is None else (headline(out2) or '；'.join([ln[7:] for ln in out2.split('\n') if ln.startswith('[FAIL]')][:3]))[:120])
        rcp, outp = run_script('check-plan-kp.py', '--dir', d, '--plan', os.path.join(d, 'knowledge-plan.json'),
                               '--content', content, '--config', cfgp)
        ck('起点判定与概念依赖计划通过（knowledge-plan.json）', rcp == 0,
           '未运行' if rcp is None else ('；'.join([ln[7:] for ln in outp.split('\n') if ln.startswith('[FAIL]')][:3]))[:160] or '通过')

        # 数值/结构复算：formula 必须有 spec；reasoning/code 可只跑结构
        if os.path.exists(specp):
            rc3, out3 = run_script('verify.py', '--mode', 'kp', '--spec', specp, '--dir', d, '--content', content)
            nf = len(re.findall(r'^\[FAIL\]', out3, re.M))
            ck('L1 复算 FAIL 0', rc3 == 0 and nf == 0, f'FAIL {nf} 条' if nf else headline(out3))
        elif cfg.get('content_form') == 'formula':
            ck('spec.json 存在（formula 可验算）', False, 'formula 应把可验算的中间量放进 spec.json')
        else:
            rc3, out3 = run_script('verify.py', '--mode', 'kp', '--dir', d, '--content', content)
            nf = len(re.findall(r'^\[FAIL\]', out3, re.M))
            ck('L1 结构检查 FAIL 0', rc3 == 0 and nf == 0, f'FAIL {nf} 条' if nf else headline(out3))

        # 佐证引用硬校验
        rcc, outc = run_script('check-citations-kp.py', content, '--materials', os.path.join(d, 'materials.md'))
        ck('佐证引用校验通过', rcc == 0, '未运行' if rcc is None else '；'.join(ln[7:] for ln in outc.split('\n') if ln.startswith('[FAIL]'))[:120] or '通过')

        # 图片：有图/有 figs 才跑 figkit 检查
        figs = os.path.join(d, 'figs')
        if re.search(r'!\[[^\]]*\]\([^)]+\)', content) or os.path.isdir(figs):
            rcfig, outfig = run_script(os.path.join('figkit', 'check_figures.py'), figs, '--content', content)
            ck('图片检查通过（figkit）', rcfig == 0, '未运行' if rcfig is None else headline(outfig) or ('见 figs 报告' if rcfig == 0 else outfig[-120:]))

    # 报告与 L2（与旧 gate 共用口径：最新一轮台账必须为 0；fix-log 不能代替复审）
    vp = os.path.join(d, 'verify-report.md')
    vtxt = read(vp)
    ck('L1 报告存在', os.path.exists(vp))
    fail_n = len(re.findall(r'^\[FAIL\]', vtxt, re.M))
    ck('L1 报告无 FAIL', os.path.exists(vp) and fail_n == 0, f'FAIL {fail_n} 条' if fail_n else '')
    run_l2_checks(d, ck)

    print(f'== gate (K.x): {d} ==')
    print('[INFO] 本次要求的交付格式：%s（来源：%s）' % ('、'.join(fmts), fmt_src))
    if fmt_ignored:
        print('[INFO] 已忽略非法格式值：%s' % '、'.join(sorted(set(fmt_ignored))))
    fails = 0
    for name, ok, detail in checks:
        print(f'[{"PASS" if ok else "FAIL"}] {name}' + (f' — {detail}' if detail else ''))
        if not ok:
            fails += 1
    print(f'\n{len(checks) - fails}/{len(checks)} PASS')
    if fails:
        print('结论：拦住，先补齐 K.x 内容/复算/报告/产物。')
    else:
        print('结论：可以交付（K.x）。')
    return 1 if fails else 0


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--mode', choices=['courseware', 'kp'], default='courseware')
    ap.add_argument('--dir', required=True)
    ap.add_argument('--docx', default='')
    ap.add_argument('--content', default='')
    ap.add_argument('--spec', default='')
    ap.add_argument('--pages', type=int, default=0, help='课件总页数，透传给 check-order')
    ap.add_argument('--no-inline', action='store_true', help='跳过内联复算（仅校验报告）')
    ap.add_argument('--strict', action='store_true', help='额外校验报告时间不早于讲义（先验后交）')
    ap.add_argument('--formats', default='', help='本次要求的交付格式，逗号分隔（docx/pdf）；'
                                                   '不给则读 task.json 的 formats，都没有则按 docx+pdf')
    args = ap.parse_args()
    if args.mode == 'kp':
        sys.exit(run_kp_gate(args))
    d = os.path.abspath(args.dir)
    fmts, fmt_src, fmt_ignored = resolve_formats(args, d)
    docx = args.docx or find_docx(d)
    pdf = find_pdf(d)
    content = args.content or os.path.join(d, 'content.md')
    spec = args.spec or os.path.join(d, 'spec.json')
    pxcfg = {}
    pxcfg_path = os.path.join(d, 'px-config.json')
    if os.path.exists(pxcfg_path):
        try:
            pxcfg = json.load(open(pxcfg_path, encoding='utf-8')) or {}
            if not isinstance(pxcfg, dict):
                pxcfg = {}
        except Exception:
            pxcfg = {}
    checks = []

    def ck(name, ok, detail=''):
        checks.append((name, bool(ok), detail))

    # ---- 产物齐全（只查本次要求的格式）----
    check_formats(d, fmts, ck, docx=docx, pdf=pdf)

    # ---- 内联复算（v4.3）----
    if args.no_inline:
        print('[INFO] 已跳过内联复算（--no-inline）：本次只校验报告自述')
    else:
        ck('content.md 存在', os.path.exists(content), content)
        if os.path.exists(content):
            extra = ['--pages', str(args.pages)] if args.pages else []
            rc, out = run_script('check-order.py', content, '--strict', *extra)
            ck('check-order 硬问题 0', rc == 0,
               '未运行' if rc is None else headline(out))
            rc2, out2 = run_script('six-items.py', content)
            ck('six-items 缺项 0', rc2 == 0,
               '未运行' if rc2 is None else headline(out2))
            if os.path.exists(spec):
                npy = numpy_python()
                verify_extra = []
                if pxcfg.get('english_stem') is False or pxcfg.get('tone') == 'kids' or pxcfg.get('no_english') is True:
                    verify_extra = ['--no-english']
                rc3, out3 = run_script('verify.py', '--spec', spec, '--dir', d,
                                       '--content', content, *verify_extra, py=npy)
                nf = len(re.findall(r'^\[FAIL\]', out3, re.M))
                ck('L1 复算 FAIL 0', rc3 == 0 and nf == 0,
                   f'FAIL {nf} 条' if nf else
                   ('未运行：找不到带 numpy 的解释器（pip install numpy 或用 py -3.12）'
                    if rc3 is None else headline(out3)))
            else:
                ck('spec.json 存在（L1 可复算）', False, '缺 spec，数值无法复算')
            # 有课件 P.x 的可选补充材料：只在目录/正文确实涉及材料时才查，旧任务不加项
            mat_md = os.path.join(d, 'materials.md')
            mat_dir = os.path.join(d, 'materials')
            try:
                has_mat_files = os.path.isdir(mat_dir) and bool(os.listdir(mat_dir))
            except Exception:
                has_mat_files = False
            mat_refs = bool(re.search(r'材料\s*S\d+', read(content)))
            if has_mat_files:
                ck('补充材料清单 materials.md 存在', os.path.exists(mat_md),
                   'materials/ 有文件但没跑 read_materials.py' if not os.path.exists(mat_md) else '')
            if os.path.exists(mat_md) or mat_refs:
                rcc, outc = run_script('check-citations-kp.py', content, '--materials', mat_md)
                ck('补充材料引用校验通过', rcc == 0,
                   '未运行' if rcc is None else '；'.join(ln[7:] for ln in outc.split('\n') if ln.startswith('[FAIL]'))[:160] or '通过')

    # ---- 报告 ----
    vp = os.path.join(d, 'verify-report.md')
    # 报告与 L2：最新一份 l2-review*.md（l2-review.md、l2-review-2.md…）是最新一轮评审
    vtxt = read(vp)
    ck('L1 报告存在', os.path.exists(vp))
    fail_n = len(re.findall(r'^\[FAIL\]', vtxt, re.M))
    ck('L1 报告无 FAIL', os.path.exists(vp) and fail_n == 0, f'FAIL {fail_n} 条' if fail_n else '')
    lp = run_l2_checks(d, ck)

    artifact = docx if (docx and os.path.exists(docx)) else (pdf if (pdf and os.path.exists(pdf)) else None)
    if args.strict and artifact:
        for name, p in [('L1', vp), ('L2', lp)]:
            if os.path.exists(p):
                ck(f'{name} 报告不早于讲义', os.path.getmtime(p) >= os.path.getmtime(artifact) - 5,
                   time.strftime('%H:%M:%S', time.localtime(os.path.getmtime(p))) + ' vs ' +
                   time.strftime('%H:%M:%S', time.localtime(os.path.getmtime(artifact))))
    elif not args.strict:
        print('[INFO] 未做时间戳校验（加 --strict 开启；修复后小改由 fix-log 记录）')

    print(f'== gate: {d} ==')
    print('[INFO] 本次要求的交付格式：%s（来源：%s）' % ('、'.join(fmts), fmt_src))
    if fmt_ignored:
        print('[INFO] 已忽略非法格式值：%s' % '、'.join(sorted(set(fmt_ignored))))
    fails = 0
    for name, ok, detail in checks:
        print(f'[{"PASS" if ok else "FAIL"}] {name}' + (f' — {detail}' if detail else ''))
        if not ok:
            fails += 1
    print(f'\n{len(checks) - fails}/{len(checks)} PASS')
    if fails:
        print('结论：拦住，不许复制到交付目录。先补齐复算/报告/产物。')
    else:
        print('结论：可以交付。')
    sys.exit(1 if fails else 0)


if __name__ == '__main__':
    main()
