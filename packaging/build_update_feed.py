# -*- coding: utf-8 -*-
"""生成可直接上传的更新发布目录：dist/update-feed/{latest.json, setup.exe, patch.zip}。

只负责打包清单，不替用户上传（没有账号/凭据）。
用法：
  python packaging/build_update_feed.py --version 2026.12.26.2 \
      --base-url https://example.com/lecture-updates \
      --note "公式排版更新" --note "取消英文题干"
生成后把整个 dist/update-feed 上传到静态空间，把 https://.../latest.json 填进 skill/updater/config.json 的 feed_url。
"""
import argparse
import datetime
import hashlib
import json
import os
import shutil
import sys

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DIST = os.path.join(ROOT, 'dist')
SETUP = os.path.join(DIST, 'LectureNotes-1.0.0-setup.exe')
PATCH = os.path.join(DIST, 'LectureNotes-update-20261225.zip')
FEED = os.path.join(DIST, 'update-feed')


def sha256(p):
    h = hashlib.sha256()
    with open(p, 'rb') as f:
        for c in iter(lambda: f.read(1024 * 1024), b''):
            h.update(c)
    return h.hexdigest().upper()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--version', required=True, help='新版本号，如 2026.12.26.2；要与该发布版内 skill/updater/version.json 一致')
    ap.add_argument('--base-url', required=True, help='feed 目录上传后的公开 URL 前缀（结尾不要带 /）')
    ap.add_argument('--note', action='append', default=[], help='更新说明，可多次给')
    ap.add_argument('--feed-dir', default=FEED)
    ap.add_argument('--setup', default=SETUP)
    ap.add_argument('--patch', default=PATCH)
    ap.add_argument('--out', default='', help='输出路径（默认 <feed-dir>/latest.json）')
    a = ap.parse_args()
    base = a.base_url.rstrip('/')
    feed_dir = os.path.abspath(a.feed_dir)
    os.makedirs(feed_dir, exist_ok=True)
    assets = {}
    for key, src, required in (('patch', a.patch, False), ('full', a.setup, True)):
        if not os.path.isfile(src):
            if required:
                raise SystemExit('缺少完整安装包：%s' % src)
            continue
        name = os.path.basename(src)
        shutil.copy2(src, os.path.join(feed_dir, name))
        assets[key] = {'url': base + '/' + name, 'sha256': sha256(src), 'size': os.path.getsize(src), 'name': name}
    # 用当前本地版本号做一致性提醒（发布版安装包里的版本必须已更新，否则新装用户仍会提示更新）
    try:
        cur = json.load(open(os.path.join(ROOT, 'skill', 'updater', 'version.json'), encoding='utf-8')).get('version')
    except Exception:
        cur = ''
    if cur and str(cur) != a.version:
        print('注意：仓库 skill/updater/version.json 当前是 %s，和将要发布的 version=%s 不一致。发布前请先把 version.json 改成新版本并重打安装包/补丁，否则新装用户会一直看到更新提示。' % (cur, a.version), file=sys.stderr)
    manifest = {
        'version': a.version,
        'published_at': datetime.datetime.now().astimezone().replace(microsecond=0).isoformat(),
        'notes': a.note or [],
        'assets': assets,
    }
    out = a.out or os.path.join(feed_dir, 'latest.json')
    with open(out, 'w', encoding='utf-8', newline='\n') as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    print('feed dir:', feed_dir)
    print('manifest:', out)
    print(json.dumps(manifest, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()
