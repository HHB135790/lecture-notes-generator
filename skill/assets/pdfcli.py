#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""pdfcli.py — workbuddy-pdf 的中文路径适配层（只转发，不解析 PDF）。

## 为什么有这一层

`workbuddy-pdf` 是编译好的 .exe，内部有两条 IO 后端（2026-12-15 实测定位）：

  - 读文本 / 转换（md / md-plain / txt / structure / docx / pptx / xlsx）
    → 正确处理 UTF-8 中文路径，直接用没问题。
  - 目录型输出与页操作（split / png / jpg / table）
    → 把路径按 GBK 解码，中文目录变 `G:/Í³¼Æ¿Î¼þ/...`，
      报 `cannot read file`。输入、输出两端都受影响。

它是二进制，源码改不了，所以在**调用侧**解决：只对受影响格式做
「复制成 ASCII 临时路径 → 跑 → 产物搬回目标目录 → 清理」。
路径本来就是纯 ASCII 时不做中转，零额外开销。

## 用法（其余参数原样透传给 workbuddy-pdf）

  # 拆单页（中文路径会自动中转）
  python assets/pdfcli.py "G:/统计课件/statistics-5.pdf" ./single -f split -q

  # 渲染整份为 PNG
  python assets/pdfcli.py "G:/统计课件/statistics-5.pdf" ./pages -f png --dpi 100 -q

  # 抽文本：不经中转，直接转发
  python assets/pdfcli.py "G:/统计课件/statistics-5.pdf" courseware.md -f md -q

## CLI 定位

环境变量 `PDFCLI` 优先，否则试 `~/.workbuddy/external-packages/pdf-cli/workbuddy-pdf[.exe]`。

退出码：等于 workbuddy-pdf 的退出码（0 成功）；用法错误退 2。
"""
import os
import shutil
import subprocess
import sys
import tempfile

# 输出是「目录」的格式：这些走 GBK 后端，中文路径必须中转。
DIR_FORMATS = {'split', 'png', 'jpg', 'jpeg', 'table'}


def find_cli():
    env = os.environ.get('PDFCLI')
    if env and os.path.isfile(env):
        return env
    home = os.path.expanduser('~')
    for name in ('workbuddy-pdf.exe', 'workbuddy-pdf'):
        p = os.path.join(home, '.workbuddy', 'external-packages', 'pdf-cli', name)
        if os.path.isfile(p):
            return p
    sys.exit('pdfcli: 找不到 workbuddy-pdf，请用环境变量 PDFCLI=<可执行文件路径> 指定')


def get_format(args, out):
    """从 -f/--format 取格式；没给就按输出扩展名推断（与 CLI 规则一致）。"""
    fmt = ''
    for i, a in enumerate(args):
        if a in ('-f', '--format') and i + 1 < len(args):
            fmt = args[i + 1].lower()
        elif a.startswith('--format='):
            fmt = a.split('=', 1)[1].lower()
    if fmt:
        return {'markdown': 'md', 'plain-md': 'md-plain', 'text': 'txt',
                'jpeg': 'jpg', 'cad': 'dxf'}.get(fmt, fmt)
    ext = os.path.splitext(out)[1].lower().lstrip('.')
    return {'md': 'md', 'markdown': 'md', 'txt': 'txt', 'json': 'structure'}.get(ext, '')


def main():
    argv = sys.argv[1:]
    if len(argv) < 2 or argv[0] in ('-h', '--help'):
        print(__doc__)
        sys.exit(0 if argv[:1] in (['-h'], ['--help']) else 2)

    inp, out, rest = argv[0], argv[1], argv[2:]
    fmt = get_format(rest, out)
    cli = find_cli()

    # 只有「目录型格式 + 路径含非 ASCII」才需要中转
    need = fmt in DIR_FORMATS and not (inp.isascii() and out.isascii())
    if not need:
        sys.exit(subprocess.run([cli, inp, out] + rest).returncode)

    tmp = tempfile.mkdtemp(prefix='pdfcli_')
    try:
        if not os.path.isfile(inp):
            sys.exit(f'pdfcli: 输入文件不存在：{inp}')
        src = os.path.join(tmp, 'src.pdf')
        dst = os.path.join(tmp, 'out')
        shutil.copy2(inp, src)
        r = subprocess.run([cli, src, dst] + rest)
        if r.returncode != 0:
            sys.exit(r.returncode)
        if not os.path.isdir(dst):
            sys.exit(f'pdfcli: CLI 未产出目录 {dst}')
        os.makedirs(out, exist_ok=True)
        n = 0
        for name in sorted(os.listdir(dst)):
            shutil.move(os.path.join(dst, name), os.path.join(out, name))
            n += 1
        print(f'pdfcli: {n} 个产物 → {out}（中文路径走 ASCII 中转，格式 {fmt}）')
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == '__main__':
    main()
