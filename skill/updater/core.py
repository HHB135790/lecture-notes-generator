# -*- coding: utf-8 -*-
"""插入式更新器核心：不依赖讲义内容，只负责「读版本清单 → 比较 → 下载 → 校验」。

契约：
  - 更新源是一个静态 JSON（默认 skill/updater/config.json 的 feed_url，可用 LECTURE_UPDATE_FEED 覆盖）；
  - 清单：{"version": "...", "published_at": "...", "notes": ["..."], "assets": {"patch": {"url", "sha256", "size", "name"}, "full": {...}}}
  - 只下载清单里声明的 assets[*].url；https，或本机回环 http（测试用）；
  - 下载写到临时 .part，大小与 SHA256 全部对上才改成正式文件；
  - 所有对外函数不因网络/清单错误崩溃：check 返回 {ok:false,...}；download 抛 UpdateError 由调用方转成状态。
"""
from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import threading
import time
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
VERSION_FILE = HERE / 'version.json'
CONFIG_FILE = HERE / 'config.json'
DEFAULT_TIMEOUT = 6.0
DEFAULT_DOWNLOAD_TIMEOUT = 30.0
LOCAL_HOSTS = {'127.0.0.1', 'localhost', '::1'}


class UpdateError(Exception):
    pass


def load_version(path=None):
    p = Path(path) if path else VERSION_FILE
    try:
        d = json.loads(p.read_text(encoding='utf-8'))
        v = str(d.get('version') or '').strip() if isinstance(d, dict) else ''
        return v
    except Exception:
        return ''


def version_key(v):
    """把 2026.12.26.1 / 1.0.1 这类版本变成可比较的整数元组；非数字只保留数字段。"""
    nums = [int(x) for x in re.findall(r'\d+', str(v or ''))]
    while len(nums) > 1 and nums[-1] == 0:
        nums.pop()
    return tuple(nums)


def _compare(a, b):
    ka, kb = version_key(a), version_key(b)
    n = max(len(ka), len(kb))
    ka = ka + (0,) * (n - len(ka))
    kb = kb + (0,) * (n - len(kb))
    return (ka > kb) - (ka < kb)


def get_config(config_path=None):
    cfg = {'feed_url': '', 'fallback_feed_urls': [], 'timeout': DEFAULT_TIMEOUT, 'download_timeout': DEFAULT_DOWNLOAD_TIMEOUT,
           'allow_http': False}
    p = Path(config_path) if config_path else CONFIG_FILE
    try:
        if p.is_file():
            raw = json.loads(p.read_text(encoding='utf-8'))
            if isinstance(raw, dict):
                cfg.update(raw)
    except Exception:
        pass
    env_url = (os.environ.get('LECTURE_UPDATE_FEED') or '').strip()
    if env_url:
        cfg['feed_url'] = env_url
    return cfg


def _validate_url(url, cfg):
    u = urllib.parse.urlparse(str(url or '').strip())
    if not u.scheme or not u.netloc:
        raise UpdateError('下载地址不完整')
    if u.scheme == 'https':
        return u
    if u.scheme == 'http' and (cfg.get('allow_http') or (u.hostname or '').lower() in LOCAL_HOSTS):
        return u
    raise UpdateError('只允许 https 下载（本机测试可用 127.0.0.1）')


def _fetch_bytes(url, timeout):
    req = urllib.request.Request(url, headers={'User-Agent': 'LectureNotes-Updater/1.0', 'Accept': 'application/json, */*'})
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read(), dict(r.headers.items())


def _with_cache_bust(url):
    """给清单请求加毫秒时间戳，绕开 GitHub 加速镜像对 latest.json 的旧缓存。"""
    sep = '&' if '?' in url else '?'
    return url + sep + 'ts=' + str(int(time.time() * 1000))


def check_for_update(current_version=None, config=None, config_path=None, timeout=None, feed_url=None):
    cfg = dict(get_config(config_path) if config is None else config)
    cur = str(current_version if current_version is not None else load_version()).strip()
    if feed_url:
        urls = [str(feed_url).strip()]
    else:
        primary = str(cfg.get('feed_url') or '').strip()
        fallback = cfg.get('fallback_feed_urls') or []
        if isinstance(fallback, str):
            fallback = [fallback]
        urls = [primary] + [str(x).strip() for x in fallback if str(x).strip()]
        urls = [x for i, x in enumerate(urls) if x and x not in urls[:i]]
    feed = urls[0] if urls else ''
    out = {'ok': True, 'enabled': bool(urls), 'current': cur, 'latest': '', 'update_available': False,
           'notes': [], 'published_at': '', 'assets': {}, 'feed_url': feed, 'error': ''}
    if not urls:
        out['reason'] = '未配置更新源'
        return out
    last_err = ''
    used_feed = feed
    manifest = None
    for url in urls:
        try:
            _validate_url(url, cfg)
            raw, _headers = _fetch_bytes(_with_cache_bust(url), float(timeout or cfg.get('timeout') or DEFAULT_TIMEOUT))
            manifest = json.loads(raw.decode('utf-8-sig'))
            used_feed = url
            break
        except Exception as e:
            last_err = str(e)[:300]
            manifest = None
    try:
        if manifest is None:
            raise UpdateError(last_err or '无法获取版本清单')
        out['feed_url'] = used_feed
        if not isinstance(manifest, dict):
            raise UpdateError('版本清单不是 JSON 对象')
        latest = str(manifest.get('version') or '').strip()
        if not latest or not version_key(latest):
            raise UpdateError('版本清单缺少合法的 version')
        assets = manifest.get('assets') if isinstance(manifest.get('assets'), dict) else {}
        clean_assets = {}
        for key, a in assets.items():
            if not isinstance(a, dict) or not a.get('url'):
                continue
            clean_assets[str(key)] = {
                'url': str(a.get('url')),
                'sha256': str(a.get('sha256') or '').strip().lower(),
                'size': int(a.get('size') or 0),
                'name': str(a.get('name') or ''),
            }
        notes = manifest.get('notes') if isinstance(manifest.get('notes'), list) else []
        out.update({'latest': latest, 'notes': [str(x) for x in notes], 'published_at': str(manifest.get('published_at') or ''),
                    'assets': clean_assets, 'update_available': bool(cur and _compare(latest, cur) > 0)})
        if not cur:
            out['update_available'] = True
        out['ok'] = True
        return out
    except Exception as e:
        out['ok'] = False
        out['update_available'] = False
        out['error'] = str(e)[:300]
        return out


def choose_asset(check_result):
    """选一个可下载的包：有 patch 用 patch，否则 full，再否则任意 asset。"""
    assets = (check_result or {}).get('assets') or {}
    for key in ('patch', 'full'):
        if isinstance(assets.get(key), dict) and assets[key].get('url'):
            return key, assets[key]
    for key, a in assets.items():
        if isinstance(a, dict) and a.get('url'):
            return key, a
    return None, None


def _safe_name(name, url, key):
    base = name or os.path.basename(urllib.parse.urlparse(url).path) or (str(key) + '.zip')
    base = re.sub(r'[^A-Za-z0-9._-]+', '_', base).strip('._') or (str(key) + '.download')
    return base


def download_asset(asset, dest_dir, progress=None, cancel_event=None, timeout=30.0, config=None,
                   name_fallback='patch'):
    """把 asset 下载到 dest_dir：先写 .part → 校验大小/SHA256 → 原子改名；失败不留半成品。"""
    cfg = get_config() if config is None else config
    if not isinstance(asset, dict) or not asset.get('url'):
        raise UpdateError('没有可下载的更新包')
    url = str(asset['url'])
    _validate_url(url, cfg)
    sha = str(asset.get('sha256') or '').strip().lower()
    if not re.fullmatch(r'[0-9a-f]{64}', sha or ''):
        raise UpdateError('更新包缺少合法的 SHA256，拒绝下载')
    want_size = int(asset.get('size') or 0)
    dest = Path(dest_dir)
    dest.mkdir(parents=True, exist_ok=True)
    fname = _safe_name(asset.get('name'), url, name_fallback)
    final = dest / fname
    part = dest / (fname + '.part')
    got = 0
    h = hashlib.sha256()
    try:
        req = urllib.request.Request(url, headers={'User-Agent': 'LectureNotes-Updater/1.0'})
        with urllib.request.urlopen(req, timeout=float(timeout)) as r, open(part, 'wb') as f:
            total = int(r.headers.get('Content-Length') or want_size or 0)
            while True:
                if cancel_event is not None and cancel_event.is_set():
                    raise UpdateError('下载已取消')
                chunk = r.read(64 * 1024)
                if not chunk:
                    break
                f.write(chunk)
                h.update(chunk)
                got += len(chunk)
                if progress:
                    try:
                        progress(got, total)
                    except Exception:
                        pass
        if want_size and got != want_size:
            raise UpdateError('文件大小不对：收到 %d 字节，清单写 %d 字节' % (got, want_size))
        digest = h.hexdigest().lower()
        if digest != sha:
            raise UpdateError('SHA256 校验失败，拒绝保存')
        os.replace(part, final)
        return {'ok': True, 'path': str(final), 'name': final.name, 'size': got, 'sha256': digest,
                'asset': name_fallback}
    except Exception:
        try:
            if part.exists():
                part.unlink()
        except Exception:
            pass
        raise


def cleanup_old_artifacts(runtime_dir, current_version=None, keep_backups=1):
    """版本升级后清理上一版遗留的更新资源（在 desktop.py 启动时调用）。

    - 仅当程序版本变化（runtime/updates/.cleaned_version 与当前 version.json 不同）才执行；
      同一版本内保留已下载的待安装更新包，不误删。
    - 删除 runtime/updates 下的旧补丁/安装包 zip、.part 和 apply_* 解压临时目录；保留 apply.log。
    - runtime/_patch_backup_* 只保留最新 keep_backups 个（用于回滚），更老的删除。
    - 绝不触碰 runtime/tasks、settings.json、登录态、历史讲义等用户数据。
    """
    rt = Path(runtime_dir)
    cur = str(current_version if current_version is not None else load_version()).strip()
    result = {'removed': [], 'kept_backup': '', 'skipped': True}
    if not cur:
        return result
    updates = rt / 'updates'
    marker = updates / '.cleaned_version'
    try:
        last = marker.read_text(encoding='utf-8').strip() if marker.is_file() else ''
    except Exception:
        last = ''
    if last == cur:
        return result
    result['skipped'] = False
    if updates.is_dir():
        for p in list(updates.iterdir()):
            try:
                if p.is_dir() and p.name.startswith('apply_'):
                    shutil.rmtree(p)
                    result['removed'].append('updates/' + p.name)
                elif p.is_file() and p.name.lower().endswith(('.zip', '.part')):
                    p.unlink()
                    result['removed'].append('updates/' + p.name)
            except Exception:
                pass
    try:
        backups = [d for d in rt.iterdir() if d.is_dir() and d.name.startswith('_patch_backup_')]
    except Exception:
        backups = []
    backups.sort(key=lambda d: d.stat().st_mtime, reverse=True)
    keep = max(0, int(keep_backups))
    if backups:
        result['kept_backup'] = backups[0].name if keep > 0 else ''
    for d in backups[keep:]:
        try:
            shutil.rmtree(d)
            result['removed'].append(d.name)
        except Exception:
            pass
    try:
        updates.mkdir(parents=True, exist_ok=True)
        marker.write_text(cur + '\n', encoding='utf-8')
    except Exception:
        pass
    return result
