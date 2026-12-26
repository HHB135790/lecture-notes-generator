# -*- coding: utf-8 -*-
"""打「更新补丁」zip：给已装上一版的朋友用，不动 runtime。
用法：python packaging/build_update_patch.py
产物：dist/LectureNotes-update-20261225.zip（及同内容解压目录 dist/LectureNotes-update-20261225/）
"""
import hashlib
import json
import os
import shutil
import sys
import zipfile

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REL = os.path.join(ROOT, 'runtime', '_release_build', 'LectureNotes-friend')
SRC_SKILL = os.path.join(ROOT, 'skill')
TPL = os.path.join(ROOT, 'packaging', 'update_patch')
NAME = 'LectureNotes-update-20261225'
STAGE = os.path.join(ROOT, 'dist', NAME)
ZIP = os.path.join(ROOT, 'dist', NAME + '.zip')


def sha256(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest().upper()


def copy_tree(src, dst, skip_cache=True):
    for r, ds, fs in os.walk(src):
        if skip_cache:
            ds[:] = [d for d in ds if d != '__pycache__']
        rel = os.path.relpath(r, src)
        outdir = dst if rel == '.' else os.path.join(dst, rel)
        os.makedirs(outdir, exist_ok=True)
        for f in fs:
            if skip_cache and f.endswith(('.pyc', '.pyo')):
                continue
            shutil.copy2(os.path.join(r, f), os.path.join(outdir, f))


def main():
    if os.path.isdir(STAGE):
        shutil.rmtree(STAGE)
    os.makedirs(os.path.join(STAGE, 'payload'), exist_ok=True)
    # 说明与脚本；.ps1 必须带 BOM，否则 Windows PowerShell 5.1 会把中文读成乱码
    shutil.copy2(os.path.join(TPL, 'apply-update.bat'), os.path.join(STAGE, 'apply-update.bat'))
    with open(os.path.join(TPL, 'apply-update.ps1'), 'r', encoding='utf-8-sig') as f:
        ps1_text = f.read()
    with open(os.path.join(STAGE, 'apply-update.ps1'), 'w', encoding='utf-8-sig', newline='\r\n') as f:
        f.write(ps1_text)
    shutil.copy2(os.path.join(TPL, 'README-更新说明.txt'), os.path.join(STAGE, 'README-更新说明.txt'))
    payload = os.path.join(STAGE, 'payload')
    copy_tree(SRC_SKILL, os.path.join(payload, 'skill'))
    for name in ('README.txt', '使用说明.txt', 'launch.vbs'):
        shutil.copy2(os.path.join(REL, name), os.path.join(payload, name))
    shutil.copy2(os.path.join(ROOT, 'packaging', 'uninstall.exe'), os.path.join(payload, 'uninstall.exe'))
    # manifest：payload 内每个文件相对安装目录的路径（payload/skill/x -> skill/x，payload/README.txt -> README.txt）
    manifest = {}
    for r, ds, fs in os.walk(payload):
        ds.sort()
        for f in sorted(fs):
            p = os.path.join(r, f)
            rel = os.path.relpath(p, payload).replace('\\', '/')
            manifest[rel] = sha256(p)
    with open(os.path.join(STAGE, 'manifest.json'), 'w', encoding='utf-8', newline='\n') as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    if os.path.exists(ZIP):
        os.remove(ZIP)
    with zipfile.ZipFile(ZIP, 'w', compression=zipfile.ZIP_DEFLATED, compresslevel=9) as z:
        for r, ds, fs in os.walk(STAGE):
            ds.sort()
            for f in sorted(fs):
                p = os.path.join(r, f)
                arc = NAME + '/' + os.path.relpath(p, STAGE).replace('\\', '/')
                z.write(p, arc)
    with zipfile.ZipFile(ZIP) as z:
        bad = z.testzip()
        names = z.namelist()
    total = sum(len(fs) for _, _, fs in os.walk(STAGE))
    print('STAGE', STAGE, 'files', total)
    print('ZIP', ZIP, 'bytes', os.path.getsize(ZIP), 'entries', len(names), 'testzip', bad)
    print('SHA256', sha256(ZIP))
    print('payload skill files', sum(len(fs) for _, _, fs in os.walk(os.path.join(payload, 'skill'))))
    print('manifest entries', len(manifest))


if __name__ == '__main__':
    main()
