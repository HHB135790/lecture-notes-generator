#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""讲义生成器前端（A 线实验分支）。

浏览器上传课件 → 本服务在任务目录里起 `dsh headless` agent（按本分支 skill 干活）
→ 页面轮询 progress.json 点亮 7 段进度 → 完成后下载 Word / PDF。

只依赖标准库。
"""
import http.server
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import time
import traceback
import urllib.error
import urllib.parse
import urllib.request
import uuid
import zipfile
from datetime import datetime
from pathlib import Path

from error_rules import classify as classify_error, not_configured

# Windows: 别为测试/任务弹出的子进程开控制台窗口（CREATE_NO_WINDOW）
_NO_WINDOW = getattr(subprocess, 'CREATE_NO_WINDOW', 0)

HERE = Path(__file__).resolve().parent
SKILL_ROOT = HERE.parent
if str(SKILL_ROOT) not in sys.path:
    sys.path.insert(0, str(SKILL_ROOT))
try:
    from updater import core as update_core
except Exception:
    update_core = None
PROJECT_ROOT = SKILL_ROOT.parent
ASSETS = SKILL_ROOT / 'assets'
RUNTIME = Path(os.environ.get('LECTURE_RUNTIME_DIR') or str(PROJECT_ROOT / 'runtime'))
TASKS = RUNTIME / 'tasks'

# 插入式更新器：后台检测/下载状态（跨请求共享；进程内只允许一个下载）
_update_lock = threading.Lock()
_update_state = {'status': 'idle'}


def _update_dir():
    return RUNTIME / 'updates'


def _set_update_state(**kw):
    with _update_lock:
        _update_state.update(kw)

# —— 本机工具路径：环境变量 > runtime/local_tools.json > 没有（朋友机）——
# local_tools.json 是「本机配置」，不进 release 包、不进代码库。
LOCAL_TOOLS_FILE = RUNTIME / 'local_tools.json'
_BUNDLED_PY = PROJECT_ROOT / 'python' / 'python.exe'


def _load_local_tools():
    """读 runtime/local_tools.json：缺文件 / 坏 JSON / 不是 dict，都当没配。"""
    try:
        raw = LOCAL_TOOLS_FILE.read_text(encoding='utf-8')
        data = json.loads(raw)
    except Exception:
        return {}
    return data if isinstance(data, dict) else {}


def _tool_path(env_name, key):
    """工具路径解析：环境变量 > local_tools.json > None（当没配）。"""
    v = os.environ.get(env_name)
    if isinstance(v, str) and v.strip():
        return Path(v.strip())
    try:
        v2 = _load_local_tools().get(key)
    except Exception:
        v2 = None
    if isinstance(v2, str) and v2.strip():
        return Path(v2.strip())
    return None


def _resolve_py():
    """Python 解释器：LECTURE_PYTHON > 包内 python/python.exe > sys.executable。"""
    v = os.environ.get('LECTURE_PYTHON')
    if isinstance(v, str) and v.strip():
        return v.strip()
    if _BUNDLED_PY.exists():
        return str(_BUNDLED_PY)
    return sys.executable


PY = _resolve_py()
# 普通 node（可直接执行）：包内 tools\node\node.exe > LECTURE_NODE > local_tools.json 的 node_exe
BUNDLED_NODE = PROJECT_ROOT / 'tools' / 'node' / 'node.exe'
NODE_EXE = _tool_path('LECTURE_NODE', 'node_exe')      # 普通 node（语义：可直接执行的 node）


def _local_tool(key):
    """只从 local_tools.json 取一个路径字段；缺文件/坏 JSON/字段缺失都当没配。"""
    try:
        v = _load_local_tools().get(key)
    except Exception:
        return None
    if isinstance(v, str) and v.strip():
        return Path(v.strip())
    return None


# —— 自动探测：DSH / WorkBuddy（任务书 10）——
# 路径优先级：环境变量 > runtime/local_tools.json > 自动探测（注册表卸载项 / 开始菜单与桌面快捷方式）。
# 环境变量或 local_tools 指向的文件/目录无效时，继续往下走自动探测，不被坏配置挡死。
AUTO_DETECT = os.environ.get('LECTURE_AUTO_DETECT', '1').strip().lower() not in ('0', 'false', 'no', 'off')
_DETECT_CACHE = {}


def reset_detection_cache():
    """清掉自动探测缓存（换机器 / 单测模拟另一台电脑时用）。"""
    _DETECT_CACHE.clear()


def _detect(key, fn):
    """跑一次探测并缓存结果；任何异常都当「没探测到」，绝不拖垮启动。"""
    if not AUTO_DETECT:
        return None
    if key in _DETECT_CACHE:
        return _DETECT_CACHE[key]
    try:
        val = fn()
    except Exception:
        val = None
    _DETECT_CACHE[key] = val
    return val


def _uninstall_entries():
    """读注册表卸载项（HKCU / HKLM / WOW6432Node）：DisplayName / InstallLocation / UninstallString / DisplayIcon。"""
    out = []
    try:
        import winreg
    except Exception:
        return out
    sub = 'Microsoft\\Windows\\CurrentVersion\\Uninstall'
    targets = [(winreg.HKEY_CURRENT_USER, sub, 0),
               (winreg.HKEY_LOCAL_MACHINE, sub, 0),
               (winreg.HKEY_LOCAL_MACHINE, 'Software\\WOW6432Node\\' + sub, 0)]
    for root, path, flags in targets:
        try:
            k = winreg.OpenKey(root, path, 0, winreg.KEY_READ | flags)
        except Exception:
            continue
        try:
            i = 0
            while True:
                try:
                    name = winreg.EnumKey(k, i)
                except OSError:
                    break
                i += 1
                item = {}
                for field in ('DisplayName', 'InstallLocation', 'UninstallString', 'DisplayIcon'):
                    try:
                        item[field] = winreg.QueryValueEx(k, name, field)[0]
                    except Exception:
                        item[field] = ''
                out.append(item)
        except Exception:
            pass
        finally:
            try:
                k.Close()
            except Exception:
                pass
    return out


_LNK_PATH_RE = re.compile(r'[A-Za-z]:\\[^\x00-\x1f"<>|]{2,240}?\.(?:exe|cmd|bat)', re.IGNORECASE)


def _lnk_targets(path):
    """从 .lnk 里读出它指向的可执行文件（纯 Python 解析二进制，不起进程）。"""
    try:
        data = Path(path).read_bytes()
    except Exception:
        return []
    found = []
    for chunk in (data[0::2], data[1::2], data):
        try:
            text = chunk.decode('latin-1')
        except Exception:
            continue
        for m in _LNK_PATH_RE.finditer(text):
            cand = m.group(0)
            if cand not in found:
                found.append(cand)
    return [c for c in found if os.path.isfile(c)]


def _shortcut_dirs():
    """开始菜单 / 桌面的快捷方式目录。"""
    dirs = []
    for env, rel in (('APPDATA', 'Microsoft\\Windows\\Start Menu\\Programs'),
                     ('ProgramData', 'Microsoft\\Windows\\Start Menu\\Programs'),
                     ('USERPROFILE', 'Desktop'),
                     ('PUBLIC', 'Desktop')):
        base = os.environ.get(env)
        if not base:
            continue
        dirs.append(Path(base) / rel)
    return [d for d in dirs if d.is_dir()]


def _shortcut_targets():
    """扫开始菜单 / 桌面快捷方式，返回它们指向的可执行文件（只做一次，结果进缓存）。"""
    out = []
    for d in _shortcut_dirs():
        try:
            files = list(d.glob('*.lnk')) + list(d.glob('*/*.lnk'))
        except Exception:
            continue
        for f in files:
            for t in _lnk_targets(f):
                if t not in out:
                    out.append(t)
    return out


def _dir_candidates(entry):
    """从一条卸载项推出可能的安装根目录。"""
    roots = []

    def add(p):
        if not p:
            return
        try:
            p = Path(str(p).strip().strip('"'))
        except Exception:
            return
        try:
            if p.is_dir() and p not in roots:
                roots.append(p)
        except Exception:
            pass

    loc = entry.get('InstallLocation') or ''
    if loc:
        add(loc)
    for field in ('UninstallString', 'DisplayIcon'):
        raw = entry.get(field) or ''
        if not raw:
            continue
        raw = raw.split(',')[0].strip().strip('"')
        exe = raw.split(' /')[0].strip('"')
        if exe:
            add(Path(exe).parent)
            add(Path(exe).parent.parent)
    return roots


def _find_dsh_cmd(root):
    """在安装根下找 DeepSeek Harness 的命令行入口 dsh.cmd。"""
    rels = [('resources', 'runtime', 'cli', 'bin', 'dsh.cmd'),
            ('resources', 'app', 'resources', 'runtime', 'cli', 'bin', 'dsh.cmd'),
            ('cli', 'bin', 'dsh.cmd')]
    for rel in rels:
        p = root.joinpath(*rel)
        try:
            if p.is_file():
                return p
        except Exception:
            pass
    try:
        for cur, dirs, files in os.walk(str(root)):
            try:
                depth = len(Path(cur).relative_to(root).parts)
            except Exception:
                depth = 9
            if depth >= 4:
                dirs[:] = []
                continue
            if 'dsh.cmd' in files:
                return Path(cur) / 'dsh.cmd'
    except Exception:
        pass
    return None


def discover_dsh_cli():
    """自动找 DeepSeek Harness 的 dsh.cmd：注册表卸载项 + 开始菜单/桌面快捷方式。"""
    roots = []
    for e in _uninstall_entries():
        blob = ' '.join(str(e.get(f, '') or '') for f in
                        ('DisplayName', 'InstallLocation', 'UninstallString', 'DisplayIcon')).lower()
        if 'deepseek' in blob or 'harness' in blob or 'dsh' in blob:
            roots.extend(_dir_candidates(e))
    for t in _shortcut_targets():
        low = t.lower()
        if 'deepseek' in low or 'harness' in low or low.endswith('dsh.cmd'):
            p = Path(t)
            for cand in (p.parent, p.parent.parent):
                try:
                    if cand.is_dir() and cand not in roots:
                        roots.append(cand)
                except Exception:
                    pass
    for root in roots:
        cli = _find_dsh_cmd(root)
        if cli:
            return cli
    return None


def _wb_cli_under(root):
    """安装根下有没有 WorkBuddy 的 codebuddy CLI（有就返回它）。"""
    pats = ['versions/*/resources/app.asar.unpacked/cli/bin/codebuddy',
            '*/resources/app.asar.unpacked/cli/bin/codebuddy']
    for pat in pats:
        try:
            hits = sorted(root.glob(pat))
        except Exception:
            hits = []
        if hits:
            return hits[-1]
    return None


def _fixed_drives():
    """本机固定磁盘盘符。"""
    out = []
    for letter in 'CDEFGHIJKLMNOPQRSTUVWXYZ':
        d = letter + ':\\'
        try:
            if os.path.isdir(d):
                out.append(Path(d))
        except Exception:
            pass
    return out


def _shallow_dirs(root, depth=2):
    """磁盘根下两层目录（跳过 Windows 等系统目录），用来做兜底扫描。"""
    skip = {'windows', 'system volume information', '$recycle.bin', 'recovery'}
    try:
        level1 = [e for e in os.scandir(str(root)) if e.is_dir()]
    except Exception:
        return []
    for e in level1:
        if e.name.lower() in skip:
            continue
        yield Path(e.path)
        if depth >= 2:
            try:
                for e2 in os.scandir(e.path):
                    if e2.is_dir() and e2.name.lower() not in skip:
                        yield Path(e2.path)
            except Exception:
                pass


def discover_workbuddy_root():
    """自动找 WorkBuddy 安装根：注册表卸载项 + 快捷方式 + 常见安装位置 + 磁盘浅层兜底。"""
    roots = []
    for e in _uninstall_entries():
        blob = ' '.join(str(e.get(f, '') or '') for f in
                        ('DisplayName', 'InstallLocation', 'UninstallString', 'DisplayIcon')).lower()
        if 'workbuddy' in blob or 'codebuddy' in blob:
            roots.extend(_dir_candidates(e))
    for t in _shortcut_targets():
        low = t.lower()
        if 'workbuddy' in low or 'codebuddy' in low:
            p = Path(t)
            for cand in (p.parent, p.parent.parent):
                try:
                    if cand.is_dir() and cand not in roots:
                        roots.append(cand)
                except Exception:
                    pass
    for env, rel in (('LOCALAPPDATA', 'Programs\\WorkBuddy'),
                     ('LOCALAPPDATA', 'WorkBuddy'),
                     ('APPDATA', 'WorkBuddy'),
                     ('ProgramFiles', 'WorkBuddy'),
                     ('ProgramFiles(x86)', 'WorkBuddy')):
        base = os.environ.get(env)
        if not base:
            continue
        cand = Path(base) / rel
        try:
            if cand.is_dir() and cand not in roots:
                roots.append(cand)
        except Exception:
            pass
    for root in roots:
        if _wb_cli_under(root):
            return root
    for drive in _fixed_drives():
        for cand in _shallow_dirs(drive):
            if _wb_cli_under(cand):
                return cand
    return None


def resolve_dsh_cli():
    """DSH 命令行：环境变量 > local_tools.json > 自动探测（坏配置不挡路，继续往下找）。"""
    v = os.environ.get('DSH_CLI')
    if v and v.strip():
        p = Path(v.strip())
        try:
            if p.is_file():
                return p
        except Exception:
            pass
    p = _local_tool('dsh_cli')
    if p:
        try:
            if p.is_file():
                return p
        except Exception:
            pass
    det = _detect('dsh_cli', discover_dsh_cli)
    return Path(det) if det else None


def resolve_workbuddy_root():
    """WorkBuddy 安装根：环境变量 > local_tools.json > 自动探测（坏配置不挡路）。"""
    v = os.environ.get('WORKBUDDY_ROOT')
    if v and v.strip():
        p = Path(v.strip())
        try:
            if p.is_dir():
                return p
        except Exception:
            pass
    p = _local_tool('workbuddy_root')
    if p:
        try:
            if p.is_dir():
                return p
        except Exception:
            pass
    det = _detect('wb_root', discover_workbuddy_root)
    return Path(det) if det else None


DSH_CMD = resolve_dsh_cli()                       # DSH 命令行（没有就是没有 DSH）
WB_ROOT = resolve_workbuddy_root()                # WorkBuddy 安装根（没有就是没有 WorkBuddy）


def refresh_detected_paths():
    """重新探测并刷新 DSH_CMD / WB_ROOT（换机器 / 单测模拟另一台电脑时用）。"""
    global DSH_CMD, WB_ROOT
    reset_detection_cache()
    DSH_CMD = resolve_dsh_cli()
    WB_ROOT = resolve_workbuddy_root()
    return DSH_CMD, WB_ROOT


def _looks_like_node(p):
    """普通 node 的可执行文件通常叫 node.exe；Electron 应用名一般不含 node（避免把 Electron 当普通 node 用）。"""
    try:
        return 'node' in Path(p).name.lower()
    except Exception:
        return False


def resolve_node():
    """普通 node：包内 tools\node\node.exe > LECTURE_NODE > local_tools.json 的 node_exe。找不到返回 None。"""
    if BUNDLED_NODE.exists():
        return BUNDLED_NODE
    v = os.environ.get('LECTURE_NODE')
    if isinstance(v, str) and v.strip() and Path(v).is_file() and _looks_like_node(v):
        return Path(v.strip())
    p = _local_tool('node_exe')
    if p and p.is_file() and _looks_like_node(p):
        return p
    return None


def resolve_electron():
    """Electron 当 node 用（仅开发机）：LECTURE_ELECTRON > local_tools.json 的 electron_exe。"""
    v = os.environ.get('LECTURE_ELECTRON')
    if isinstance(v, str) and v.strip() and Path(v).is_file():
        return Path(v.strip())
    p = _local_tool('electron_exe')
    if p and p.is_file():
        return p
    return None


def node_hint_line():
    """node 提示行：优先给普通 node 的直接命令；只有 Electron 时才给 ELECTRON_RUN_AS_NODE 写法；都没有就不出现。"""
    js = SKILL_ROOT / 'assets' / 'html2pdf.js'
    node = resolve_node()
    if node:
        return ('- 出 PDF 用这个普通 node 跑 skill 的 html2pdf.js（node >=21，本机 Edge 负责打印）：'
                '`"%s" "%s" <print.html> <out.pdf>`（这是普通 node，直接执行；不要加 Electron 专用的环境变量）。'
                % (node, js))
    ele = resolve_electron()
    if ele:
        return ('- 出 PDF：本机没有普通 node，只有 Electron。先单独执行 `set ELECTRON_RUN_AS_NODE=1`，'
                '再执行 `"%s" --expose-internals "%s" <print.html> <out.pdf>` 代替 `node <js脚本> <参数>`'
                '（cmd 写法：set 与命令分两步，不要写成 `ELECTRON_RUN_AS_NODE=1 某程序`）。'
                % (ele, js))
    return None
PATCH = HERE / 'headless.patch.yml'
# workspace-write 下 tempfile.mkdtemp(mode 0700)、PowerShell 管道在本机会被沙盒 ACL/命名管道挡住，
# skill 脚本（pdfcli / verify 的 gcc 编译）跑不顺；所以任务用 danger-full-access，
# 但仍由任务书约束「只读写当前任务目录、不改 skill 文件」。
PERMISSION_MODE = os.environ.get('LECTURE_PERMISSION_MODE', 'danger-full-access')

# —— 页面设置：API 接入 + 模型（存本机 runtime/settings.json，已 gitignore）——
SETTINGS_FILE = RUNTIME / 'settings.json'
DEFAULT_SETTINGS = {'provider': '', 'model': 'deepseek-flash', 'api_key': '', 'active': False,
                    'custom_name': '', 'custom_base_url': '', 'custom_api_key': '', 'custom_models': ''}


def load_settings():
    data = read_json(SETTINGS_FILE)
    out = dict(DEFAULT_SETTINGS)
    if isinstance(data, dict):
        for k in ('provider', 'model', 'api_key', 'custom_name', 'custom_base_url', 'custom_api_key', 'custom_models'):
            if k in data and isinstance(data[k], str):
                out[k] = data[k].strip()
        if 'active' in data:
            out['active'] = bool(data['active'])
        elif data.get('provider'):
            # 老设置文件里没有 active 字段：按已启用算（升级前已保存过的工作组合）
            out['active'] = True
    if out.get('provider') not in PROVIDER_ORDER:
        out['provider'] = default_provider()
    if not out.get('model'):
        out['model'] = 'deepseek-flash'
    return out


PROVIDER_ORDER = ['account', 'api_key', 'workbuddy', 'custom']


def dsh_available():
    """DSH 命令行在不在：account / api_key 两种接入都要它。"""
    return bool(DSH_CMD and Path(DSH_CMD).is_file())


def dsh_logged_in():
    """本机 DSH 账号是否真的登录过（有 deepseek-account 的 token）；只看本机凭据文件，不联网。"""
    try:
        raw = (Path.home() / '.dsh' / '.credentials.yaml').read_text(encoding='utf-8')
        i = raw.find('deepseek-account-platform/default')
        if i < 0:
            return False
        seg = raw[i:i + 800]
        m = re.search(r'token:\s*([^\s]+)', seg)
        return bool(m and m.group(1).strip().strip('"\''))
    except Exception:
        return False


def workbuddy_available():
    """WorkBuddy CLI 找不找得到（不要求已登录；登录状态另有接口）。"""
    try:
        find_workbuddy_cli()
        return True
    except Exception:
        return False


def available_providers():
    """这台机器能用哪些接入：custom 永远可用；account/api_key 要有 DSH；workbuddy 要有 WorkBuddy CLI。"""
    out = []
    for p in PROVIDER_ORDER:
        if p == 'custom':
            out.append(p)
        elif p == 'account':
            if dsh_available() and dsh_consent() and dsh_logged_in():
                out.append(p)
        elif p == 'api_key':
            if dsh_available():
                out.append(p)
        elif p == 'workbuddy':
            if workbuddy_available():
                out.append(p)
    return out


def default_provider():
    """新机器上的默认接入 = 第一个可用的（朋友机 = custom）。"""
    av = available_providers()
    return av[0] if av else 'custom'


def provider_available_error(provider):
    """接入在这台机器上不可用时给一句清楚的话；可用返回空串。"""
    av = available_providers()
    if provider in av:
        return ''
    if provider == 'account' and dsh_available():
        if not dsh_consent():
            return '还没授权读取本机 DSH 的登录状态：到「模型设置 → 接入」点「读取本机 DSH 登录状态」并允许。'
        if not dsh_logged_in():
            return '本机 DSH 尚未登录：先在 DeepSeek Harness 里登录，再点「重新检查登录状态」。'
    return '这台机器上没有「%s」这个接入（可用：%s）' % (provider, '、'.join(av) or '无')


CONNECTION_TESTS_FILE = RUNTIME / 'connection_tests.json'



def load_tests():
    d = read_json(CONNECTION_TESTS_FILE)
    return d if isinstance(d, dict) else {}


def test_key(provider, model):
    return '%s::%s' % (provider, model or '')


def record_test(provider, res, model=''):
    # 结果按「接入 + 模型」这一对记：额度/限流是某个模型的，不是整个接入的
    tests = load_tests()
    tests[test_key(provider, model)] = {
        'status': 'ok' if res.get('available') else 'fail',
        'available': bool(res.get('available')),
        'message': res.get('message') or '',
        'code': res.get('code') or '',
        'title': res.get('title') or '',
        'hint': res.get('hint') or '',
        'detail': (res.get('detail') or '')[:1500],
        'model': model or '',
        'at': now_iso(),
    }
    write_json(CONNECTION_TESTS_FILE, tests)


def clear_test(provider):
    # 换 Key / 重新登录 / 改自定义 API：这个接入下所有模型的测试记录都作废
    tests = load_tests()
    keys = [k for k in tests if k == provider or k.startswith(provider + '::')]
    if keys:
        for k in keys:
            tests.pop(k, None)
        write_json(CONNECTION_TESTS_FILE, tests)


def settings_view(s):
    key = s.get('api_key') or ''
    if len(key) > 8:
        masked = key[:3] + '…' + key[-4:]
    elif key:
        masked = '已保存'
    else:
        masked = ''
    consent = dsh_consent()
    dsh_ok = dsh_available()
    # 未授权读取时绝不碰 DSH 的凭据文件（dsh_logged_in 只在明确同意后才调用）。
    dsh_logged = bool(dsh_ok and consent and dsh_logged_in())
    return {
        'ok': True,
        'provider': s.get('provider') or default_provider(),
        'available_providers': available_providers(),
        'dsh_available': dsh_ok,
        'dsh_consent': bool(consent),
        'dsh_logged_in': dsh_logged,
        'workbuddy_available': workbuddy_available(),
        'model': ('auto' if s.get('provider') == 'workbuddy' and (s.get('model') or '') not in WB_MODELS else (s.get('model') or 'deepseek-flash')),
        'has_api_key': bool(key),
        'api_key_masked': masked,
        'workbuddy_logged_in': bool((read_json(WORKBUDDY_AUTH_FILE) or {}).get('accessToken')),
        'tests': load_tests(),
        'active': bool(s.get('active')),
        'custom': {
            'name': s.get('custom_name') or '',
            'base_url': s.get('custom_base_url') or '',
            'has_key': bool(s.get('custom_api_key')),
            'key_masked': ((s.get('custom_api_key') or '')[:3] + '…' + (s.get('custom_api_key') or '')[-4:]) if len(s.get('custom_api_key') or '') > 8 else ('已保存' if s.get('custom_api_key') else ''),
            'models': [x.strip() for x in (s.get('custom_models') or '').split(',') if x.strip()],
        },
    }


def write_run_patch(tdir, settings):
    """按当前设置给这个任务生成 dsh --patch 文件。

    account: 启用 credentials / authorization / deepseek-account（走桌面登录，无需 key）。
    api_key: provider 用 deepseek-official；不启用 credentials 服务，让它直接读启动环境 DEEPSEEK_API_KEY。
    """
    model = str(settings.get('model') or 'deepseek-flash')
    model = model.replace('"', '').replace('\n', ' ').strip() or 'deepseek-flash'
    if settings.get('provider') == 'api_key':
        lines = [
            '- id: agent-default-model',
            '  name: "@deepseek-ai/dsh-agent-default-model"',
            '  config:',
            '    provider: deepseek-official',
            '    model: "%s"' % model,
            '    reasoningEffort: low',
        ]
    else:
        lines = [
            '- id: credentials',
            '  disabled: false',
            '- id: authorization',
            '  disabled: false',
            '- id: deepseek-account',
            '  disabled: false',
            '- id: agent-default-model',
            '  name: "@deepseek-ai/dsh-agent-default-model"',
            '  config:',
            '    provider: deepseek-account',
            '    model: "%s"' % model,
            '    reasoningEffort: low',
        ]
    p = tdir / 'run.patch.yml'
    p.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    return p

# —— WorkBuddy 账号登录（外链登录 + 轮询 token）——
WB_ENDPOINT = 'https://www.workbuddy.cn'
WB_HEADERS = {
    'Content-Type': 'application/json',
    'X-No-Authorization': 'true',
    'X-No-User-Id': 'true',
    'X-No-Enterprise-Id': 'true',
    'X-No-Department-Info': 'true',
    'X-No-Tenant-Id': 'true',
}
WORKBUDDY_AUTH_FILE = RUNTIME / 'workbuddy_auth.json'


def _wb_json(url, data=None, timeout=15):
    req = urllib.request.Request(url, data=data, headers=WB_HEADERS, method='POST' if data is not None else 'GET')
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return json.loads(r.read().decode('utf-8'))


def workbuddy_status():
    a = read_json(WORKBUDDY_AUTH_FILE)
    logged = bool(isinstance(a, dict) and a.get('accessToken'))
    return {'ok': True, 'logged_in': logged, 'available': workbuddy_available(),
            'expires_at': (a or {}).get('expiresAt', '') if logged else ''}


def workbuddy_login_start():
    j = _wb_json(WB_ENDPOINT + '/v2/plugin/auth/state?platform=workbuddy', b'{}')
    data = j.get('data') or {}
    if not data.get('state') or not data.get('authUrl'):
        raise RuntimeError('WorkBuddy 登录接口没给 state / authUrl：%s' % str(j)[:200])
    return {'ok': True, 'state': data['state'], 'auth_url': data['authUrl']}


def workbuddy_login_poll(state):
    j = _wb_json(WB_ENDPOINT + '/v2/plugin/auth/token?state=' + urllib.parse.quote(state))
    if j.get('code') == 0 and isinstance(j.get('data'), dict) and (j['data'].get('accessToken') or j['data'].get('access_token')):
        data = j['data']
        if not data.get('accessToken') and data.get('access_token'):
            data['accessToken'] = data.get('access_token')
        data['_issued_at'] = time.time()
        write_json(WORKBUDDY_AUTH_FILE, data)
        clear_test('workbuddy')
        try:
            _st = load_settings()
            if _st.get('active') and _st.get('provider') == 'workbuddy':
                _st['active'] = False
                write_json(SETTINGS_FILE, _st)
        except Exception:
            pass
        return {'ok': True, 'status': 'ok'}
    return {'ok': True, 'status': 'pending', 'code': j.get('code'), 'msg': j.get('msg') or ''}


def workbuddy_ensure_token(force=True):
    """读 WorkBuddy 登录态；有 refreshToken 时用官方刷新接口换新 accessToken 并落盘。

    这样切换模型/再次测试时沿用同一个 WorkBuddy 登录，不需要每次重新扫码登录。
    刷新接口不可用或失败时退回现有 accessToken（不破坏原来能用的登录）。
    """
    a = read_json(WORKBUDDY_AUTH_FILE)
    if not isinstance(a, dict) or not a.get('accessToken'):
        return a if isinstance(a, dict) else {}
    refresh = a.get('refreshToken') or ''
    if not refresh:
        return a
    try:
        issued = float(a.get('_issued_at') or os.path.getmtime(WORKBUDDY_AUTH_FILE))
    except Exception:
        issued = time.time()
    try:
        exp = float(a.get('expiresIn') or 0)
    except Exception:
        exp = 0.0
    near_expiry = bool(exp > 0 and time.time() > issued + exp - 3600)
    if not (force or near_expiry):
        return a
    try:
        headers = dict(WB_HEADERS)
        headers['X-Refresh-Token'] = refresh
        headers['X-Auth-Refresh-Source'] = 'plugin'
        req = urllib.request.Request(WB_ENDPOINT + '/v2/plugin/auth/token/refresh', data=b'{}',
                                     headers=headers, method='POST')
        with urllib.request.urlopen(req, timeout=15) as r:
            j = json.loads(r.read().decode('utf-8', 'replace') or '{}')
        data = j.get('data') if isinstance(j, dict) else None
        if isinstance(data, dict) and (data.get('accessToken') or data.get('access_token')):
            if not data.get('accessToken'):
                data['accessToken'] = data.get('access_token')
            merged = dict(a)
            merged.update(data)
            merged['_issued_at'] = time.time()
            write_json(WORKBUDDY_AUTH_FILE, merged)
            return merged
    except Exception:
        pass
    return a


def _custom_cfg():
    s = load_settings()
    return s, (s.get('custom_base_url') or '').strip().rstrip('/'), (s.get('custom_api_key') or '').strip()


def _custom_fetch_models(base, key):
    req = urllib.request.Request(base + '/models', headers={'Authorization': 'Bearer ' + key})
    with urllib.request.urlopen(req, timeout=20) as r:
        data = json.loads(r.read().decode('utf-8', 'replace') or '{}')
    items = data.get('data') if isinstance(data, dict) else None
    out = []
    for x in (items or []):
        if isinstance(x, dict) and x.get('id'):
            out.append({'id': str(x['id']), 'name': str(x.get('name') or x['id'])})
    return out


def _custom_models(s=None):
    s = s or load_settings()
    ms = [x.strip() for x in (s.get('custom_models') or '').split(',') if x.strip()]
    if ms:
        return [{'id': m, 'name': m} for m in ms]
    base = (s.get('custom_base_url') or '').strip().rstrip('/')
    key = (s.get('custom_api_key') or '').strip()
    if not base or not key:
        return []
    try:
        return _custom_fetch_models(base, key)
    except Exception:
        return []


def _save_custom_models(ids):
    s = load_settings()
    s['custom_models'] = ','.join(ids)
    write_json(SETTINGS_FILE, s)


def test_provider(provider, model=None):
    """真发一次最小请求测这个接入。给了 model 就带上它（测的就是这套组合）。"""
    t0 = time.time()
    if provider in ('account', 'api_key') and not dsh_available():
        raw = '这台电脑没找到 DeepSeek Harness（DSH）：装了就自动识别；也可以设环境变量 DSH_CLI，或在 %s 里填 dsh_cli' % LOCAL_TOOLS_FILE
        cls = classify_error(raw, provider)
        return {'ok': True, 'available': False, 'message': cls['title'], 'code': cls['code'],
                'title': cls['title'], 'hint': cls['hint'], 'detail': raw[:1200]}
    if provider == 'account' and not (dsh_consent() and dsh_logged_in()):
        raw = '还没有授权读取本机 DSH 的登录状态，或本机 DSH 尚未登录。到「模型设置 → 接入」点「读取本机 DSH 登录状态」并允许后再试。'
        cls = classify_error(raw, provider)
        return {'ok': True, 'available': False, 'message': cls['title'], 'code': cls['code'],
                'title': cls['title'], 'hint': cls['hint'], 'detail': raw[:1200]}
    raw = ''
    available = False
    if provider == 'workbuddy':
        wb = workbuddy_ensure_token(force=True) or {}
        token = wb.get('accessToken') or ''
        if not token:
            raw = 'WorkBuddy 还没登录'
        else:
            try:
                node, cli = find_workbuddy_cli()
            except Exception as e:
                raw = str(e)
            else:
                env = os.environ.copy()
                env['CODEBUDDY_FORCE_LITE_WB_BUNDLE'] = '1'
                env['CODEBUDDY_AUTH_TOKEN'] = token
                cmd = [str(node), str(cli), '-p', '--output-format', 'json']
                m = (model or '').strip()
                if m and m != 'auto':
                    cmd += ['--model', m]
                try:
                    p = subprocess.run(cmd, input='只回复两个字：可用'.encode('utf-8'), cwd=str(RUNTIME), env=env,
                                       capture_output=True, timeout=80, creationflags=_NO_WINDOW)
                    out = p.stdout.decode('utf-8', 'replace')
                    try:
                        arr = json.loads(out)
                        res = next((x for x in arr if isinstance(x, dict) and x.get('type') == 'result'), None)
                        if res and not res.get('is_error'):
                            available = True
                        else:
                            raw = str((res or {}).get('result') or out[-200:] or '没有返回结果')
                    except Exception:
                        raw = out[-300:] or p.stderr.decode('utf-8', 'replace')[-1200:] or '无法解析返回'
                except subprocess.TimeoutExpired:
                    raw = '测试超时（80 秒）'
    elif provider == 'api_key':
        key = (load_settings().get('api_key') or '').strip()
        if not key:
            raw = '还没填 Key'
        else:
            req = urllib.request.Request('https://api.deepseek.com/models', headers={'Authorization': 'Bearer ' + key})
            try:
                with urllib.request.urlopen(req, timeout=20) as r:
                    data = json.loads(r.read().decode('utf-8', 'replace') or '{}')
                ids = [str(x.get('id')) for x in (data.get('data') or []) if isinstance(x, dict) and x.get('id')]
                m = (model or '').strip()
                if m and ids and m not in ids:
                    raw = '这个 Key 下没有模型 %s（有：%s）' % (m, '、'.join(ids))
                else:
                    available = True
            except urllib.error.HTTPError as e:
                raw = 'Key 被拒（HTTP %s）' % e.code
            except Exception as e:
                raw = '连不上 DeepSeek：%s' % e
    elif provider == 'account':
        m = (model or '').strip() or 'deepseek-flash'
        probe_dir = RUNTIME / 'account-probe'
        probe_dir.mkdir(parents=True, exist_ok=True)
        patch = write_run_patch(probe_dir, {'provider': 'account', 'model': m})
        cmd = [str(DSH_CMD), '--profile', 'headless', '--patch', str(patch),
               '--permission-mode', PERMISSION_MODE, '--approval-policy', 'never', '--json', '-']
        try:
            p = subprocess.run(cmd, input='只回复两个字：可用'.encode('utf-8'), cwd=str(probe_dir),
                               capture_output=True, timeout=80, creationflags=_NO_WINDOW)
            err = ''
            for line in p.stdout.decode('utf-8', 'replace').splitlines():
                line = line.strip()
                if not line.startswith('{'):
                    continue
                try:
                    e = json.loads(line)
                except Exception:
                    continue
                if e.get('type') == 'final':
                    reason = e.get('reason') or {}
                    if reason.get('kind') == 'error':
                        err = ((reason.get('error') or {}).get('message') or '报错').strip()
            if p.returncode == 0 and not err:
                available = True
            else:
                raw = err or ('进程退出码 %s' % p.returncode)
        except subprocess.TimeoutExpired:
            raw = '测试超时（80 秒）'
    elif provider == 'custom':
        s = load_settings()
        base = (s.get('custom_base_url') or '').strip().rstrip('/')
        key = (s.get('custom_api_key') or '').strip()
        if not base:
            raw = '还没填 Base URL'
        elif not key:
            raw = '还没填 Key'
        else:
            try:
                items = _custom_fetch_models(base, key)
                available = True
                if not (s.get('custom_models') or '').strip() and items:
                    _save_custom_models([x['id'] for x in items])
            except urllib.error.HTTPError as e:
                raw = 'HTTP %s' % e.code
                ms = [x.strip() for x in (s.get('custom_models') or '').split(',') if x.strip()]
                if e.code in (404, 405) and ms:
                    try:
                        from agent_runner import chat as _chat
                        r = _chat(base, key, ms[0], [{'role': 'user', 'content': '只回复两个字：可用'}], timeout=60)
                        if r.get('choices'):
                            available = True
                            raw = ''
                    except Exception as e2:
                        raw = str(e2)
            except Exception as e:
                raw = str(e)
    else:
        return {'ok': False, 'detail': '不认识的接入方式'}

    if available:
        return {'ok': True, 'available': True, 'message': '可用 · %.1f 秒' % (time.time() - t0),
                'code': '', 'title': '', 'hint': '', 'detail': ''}
    cls = classify_error(raw, provider)
    return {'ok': True, 'available': False, 'message': cls['title'], 'code': cls['code'],
            'title': cls['title'], 'hint': cls['hint'], 'detail': raw[:1200]}


def _deepseek_models_from(data):
    out = []
    for x in (data.get('data') or []):
        if not isinstance(x, dict) or not x.get('id'):
            continue
        mid = str(x['id'])
        name = str(x.get('name') or mid)
        try:
            badge = x['client_metadata']['deepseek-harness']['badge']['text']
            if badge:
                name = name + ' ' + str(badge)
        except Exception:
            pass
        out.append({'id': mid, 'name': name})
    return out


def _dsh_account_models():
    """用本机 DSH 账号的登录 token 拉 DeepSeek 的模型列表（含显示名/角标）。token 不出服务器。"""
    try:
        raw = (Path.home() / '.dsh' / '.credentials.yaml').read_text(encoding='utf-8')
        i = raw.find('deepseek-account-platform/default')
        if i < 0:
            return []
        seg = raw[i:i + 800]
        m = re.search(r'token:\s*([^\s]+)', seg)
        if not m:
            return []
        tok = m.group(1).strip().strip('"\'')
        req = urllib.request.Request('https://api.deepseek.com/models',
                                     headers={'x-dsh-auth-token': tok, 'User-Agent': 'DeepSeekHarness'})
        with urllib.request.urlopen(req, timeout=15) as r:
            data = json.loads(r.read().decode('utf-8', 'replace') or '{}')
        return _deepseek_models_from(data)
    except Exception:
        return []


def list_models(provider):
    """这个接入能选哪些模型，返回 [{id, name}]。"""
    if provider == 'workbuddy':
        # WorkBuddy 账号的模型池取决于套餐：有些账号只放行混元（hy4flash-free）。
        # 把最通用的混元免费模型放最前，auto 放最后（路由到被限流的模型时会连 auto 一起失败）。
        rest = [m for m in WB_MODELS_ORDER if m != 'hy4flash-free']
        return ([{'id': 'hy4flash-free', 'name': 'hy4flash-free（混元免费）'}]
                + [{'id': m, 'name': m} for m in rest]
                + [{'id': 'auto', 'name': 'auto（让它自己挑；被限流就换具体模型）'}])
    if provider == 'account':
        if not (dsh_available() and dsh_consent() and dsh_logged_in()):
            return []
        ms = _dsh_account_models()
        if ms:
            return ms
        return [{'id': 'deepseek-flash', 'name': 'DeepSeek V4.1 Flash'},
                {'id': 'deepseek-v4-pro', 'name': 'DeepSeek V4-Pro'}]
    if provider == 'custom':
        return _custom_models(load_settings())
    if provider == 'api_key':
        key = (load_settings().get('api_key') or '').strip()
        if not key:
            return []
        try:
            req = urllib.request.Request('https://api.deepseek.com/models', headers={'Authorization': 'Bearer ' + key})
            with urllib.request.urlopen(req, timeout=20) as r:
                data = json.loads(r.read().decode('utf-8', 'replace') or '{}')
            return _deepseek_models_from(data)
        except Exception:
            return []
    return []

STAGES = [
    ('read', '读课件'),
    ('outline', '搭骨架'),
    ('write', '逐页写'),
    ('finish', '收尾'),
    ('gate', '门禁'),
    ('review', '评审'),
    ('export', '出讲义'),
]
KX_STAGES = [
    ('scope', '定范围'),
    ('outline', '搭骨架'),
    ('write', '逐点写'),
    ('finish', '收尾'),
    ('gate', '门禁'),
    ('review', '评审'),
    ('export', '出讲义'),
]
COURSES = {
    'lin': '线性代数',
    'calc': '微积分',
    'stat': '统计学',
    'c': 'C 语言',
}
ALLOWED_SUFFIXES = {'.pdf', '.pptx', '.ppt'}
MATERIAL_SUFFIXES = {'.pdf', '.pptx', '.docx', '.txt', '.md', '.markdown',
                     '.png', '.jpg', '.jpeg', '.bmp', '.webp', '.gif', '.tif', '.tiff'}
MAX_MATERIALS = 10
MAX_UPLOAD = 200 * 1024 * 1024

# 桌面启动器会挂上 Windows 原生通知（DesktopNotifier.notify）；浏览器直接跑 server.py 时保持 None。
DESKTOP_NOTIFY = None
NATIVE_NOTIFY_ACTIVE = False


def _notify_task_end(meta):
    """任务完成/失败时，给桌面壳一个原生通知钩子（不依赖浏览器权限与端口）。"""
    fn = DESKTOP_NOTIFY
    if not callable(fn):
        return
    try:
        if meta.get('status') == 'done':
            name = meta.get('filename') or ''
            title = '讲义做好了'
            body = (name + ' 的讲义已经好了。' if name else '讲义已经做好了。') + '回窗口查看或下载。'
        elif meta.get('status') == 'error':
            title = meta.get('error_title') or '生成没成功'
            body = meta.get('error_hint') or meta.get('error') or '回窗口看看是怎么回事。'
        else:
            return
        fn(title, body)
    except Exception:
        pass


def _finalize_task_status(tdir, meta, fallback_error=''):
    """以 progress.json 的终态校准 meta.status。

    有些 agent 会在阶段 1 主动写 progress.status="error"（材料读不出/做不了），
    但进程本身正常退出（rc=0）。若只看 rc，会被误判成 done：原生通知会说「做好了」，
    task.json 也和界面里的红框矛盾。这里让显式 error 胜出，并优先采用它给用户看的标题/提示。
    """
    prog = read_json(Path(tdir) / 'progress.json')
    if not isinstance(prog, dict):
        return
    pstat = str(prog.get('status') or '').strip().lower()
    if pstat != 'error':
        return
    meta['status'] = 'error'
    perr = str(prog.get('error') or '').strip()
    if not meta.get('error'):
        meta['error'] = perr or fallback_error or '生成失败'
    pt = str(prog.get('error_title') or '').strip()
    ph = str(prog.get('error_hint') or '').strip()
    if pt:
        meta['error_title'] = pt
    if ph:
        meta['error_hint'] = ph
    if not meta.get('error_title'):
        try:
            cls = classify_error(meta.get('error') or '', meta.get('provider') or '')
            meta['error_code'] = cls['code']
            meta['error_title'] = cls['title']
            meta['error_hint'] = meta.get('error_hint') or cls['hint']
        except Exception:
                pass


def task_terminal_status(rc, final_error=''):
    """WorkBuddy/DSH 进程即使退出码 0，只要事件流给出终态错误（如积分/额度用完），也必须判 error。"""
    return 'done' if (rc == 0 and not final_error) else 'error'


def now_iso():
    return datetime.now().astimezone().isoformat(timespec='seconds')


def read_json(path):
    try:
        return json.loads(Path(path).read_text(encoding='utf-8'))
    except Exception:
        return None


def write_json(path, data):
    Path(path).write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')


def ui_state_file():
    """随 runtime 走的轻量 UI 状态（目前只放首次使用说明是否已读）。"""
    return RUNTIME / 'ui_state.json'


def guide_seen():
    d = read_json(ui_state_file())
    return bool(isinstance(d, dict) and d.get('guide_seen'))


def dsh_consent():
    """用户是否明确允许本应用读取本机 DSH 的登录状态（只有 True 才有授权）。"""
    d = read_json(ui_state_file())
    return bool(isinstance(d, dict) and d.get('dsh_consent') is True)


def set_dsh_consent(granted):
    p = ui_state_file()
    d = read_json(p)
    d = dict(d) if isinstance(d, dict) else {}
    d['dsh_consent'] = bool(granted)
    p.parent.mkdir(parents=True, exist_ok=True)
    write_json(p, d)


def out_stem(meta):
    """输出文件名主干。

    新任务（2026-12-16 起）：提交时按「上传文件名 + 讲义」定好，存 meta['stem']。
    老任务：沿用旧命名（{course}_lecture / lecture）。
    """
    if meta.get('stem'):
        return meta['stem']
    c = meta.get('course') or ''
    if c in COURSES:
        return c + '_lecture'
    return 'lecture'


def build_prompt(meta):
    """给 headless agent 的任务书。"""
    if (meta.get('mode') or '') == 'topic':
        return build_topic_prompt(meta)
    course = meta.get('course') or ''
    src = meta['filename']
    # 交付格式按用户勾选来；没给格式信息（老任务）时按旧默认两样都要
    fmts = [f for f in ('docx', 'pdf') if f in (meta.get('formats') or [])]
    if not fmts:
        fmts = ['docx', 'pdf']
    want_pdf = 'pdf' in fmts
    want_docx = 'docx' in fmts
    stem = out_stem(meta)

    deliver = []
    if want_docx:
        deliver.append(stem + '.docx')
    if want_pdf:
        deliver.append(stem + '.pdf')
    deliver_text = '、'.join(deliver)

    if course in COURSES:
        subject_line = '科目：%s（代号 %s）。' % (COURSES[course], course)
    else:
        subject_line = ('科目：用户没有预先指定 —— 请自己从课件内容判断，可以是任何学段、任何学科（不限于线代 / 微积分 / 统计 / C）。'
                        'skill 里有对应的词库 / 台账 / 学科差异就用；没有就按 SKILL.md 的通用规则做，不要因为科目不在这四科里就停下。'
                        'skill 脚本若必须给科目代号（lin / calc / stat / c），按你判断的就近传。')

    lines = [
        '你是「讲义生成器」的执行者。当前工作目录就是本次任务目录，里面已经有课件文件：%s。%s' % (src, subject_line),
        '请严格按讲义 skill 完成这一讲，并产出用户要的讲义文件。',
        '',
        '一、先读 skill（以这份分支副本为准，不要用已安装的同名 skill）',
        '- 入口：%s' % (SKILL_ROOT / 'SKILL.md'),
        '- 按 SKILL.md 的流程与规则做；需要时读同目录下的 references/、assets/、templates/。',
        '- 调 skill 脚本用这个解释器：%s' % PY,
        '- 脚本用绝对路径调，例如：%s %s <参数>' % (
            PY, SKILL_ROOT / 'assets' / 'build_docx.py'),
        '- 按需要读该 skill references/known-issues.md、subjects.md、order.md、gates.md、large-file.md。',
        '- 抽课件：本机有 workbuddy-pdf.exe 时用 `python assets/pdfcli.py <pdf> <out> -f md`；**没有这个 exe 就用 `python assets/pdfcli_py.py <pdf> <out> -f md`**（纯 Python，无需 exe）。',
        '- skill 根目录：%s（只读：可以用 list_dir / read_file 读 SKILL.md 与 references/、assets/，但不能写它）。' % SKILL_ROOT,
        '',
        '二、本次交付物',
        '- 最终文件放当前目录根下，文件名固定为：%s。' % deliver_text,
    ]
    if 'pdf' in fmts:
        _hint = node_hint_line()
        if _hint:
            for _i, _l in enumerate(lines):
                if _l.startswith('- skill 根目录：'):
                    lines.insert(_i, _hint)
                    break
            else:
                lines.append(_hint)
    # 有课件 P.x 的可选设置（都是可选）：只在用户这次真的给了才追加，没给＝旧 prompt 原样。
    opt = []
    if meta.get('stage'):
        opt.append('- 学段（用户指定）：%s。' % meta['stage'])
    if meta.get('difficulty'):
        opt.append('- 难度：%s。' % meta['difficulty'])
    if meta.get('preferences'):
        opt.append('- 补充要求（用户原话）：%s' % meta['preferences'])
    if meta.get('materials'):
        opt.append('- 补充材料（可选，在任务目录 `materials/` 下，共 %d 份）：%s' % (len(meta['materials']), '、'.join(meta['materials'])))
    if opt:
        lines += ['', '一·五、本次可选设置（只列用户这次给了的）']
        lines += [
            '- 先读 `references/px-options.md`，并按它写 `px-config.json`。',
            '- 学段只从六项选：小学（4–6年级）/ 初中 / 高中 / 本科 / 硕士 / 博士；小学写 `"tone":"kids"`；所有学段的 `english_stem` 一律写 `false`。',
            '- 其它按 `px-options.md`；与下方硬规则冲突时以硬规则为准。',
        ] + opt
        if meta.get('materials'):
            lines += ['- 先运行 `python assets/read_materials.py --dir materials --workdir .` 生成 `materials_txt/` 和内部 `materials.md`；读不出的材料不要编造，按 px-options 提前失败。']
        lines += ['- 没给的可选项不要自己加；P.x 的逐页三块骨架、页锚点、课件原题原样永远不变。']
    lines += [
        '',
        '一·六、硬规则（覆盖 references 的默认值，必须执行）',
        '- 英文题干全面取消：`english_stem` 一律为 false；全篇不写【英文题干】、@@IT、整句直译，也不要给自拟题另加英文题面。课件原题本身是英文就保留原题原样，不改写、不加英文译文。',
        '- 数学公式必须用 LaTeX 包裹：行内 `$...$`，独立公式单独成行 `$$...$$`。分数写 `\\frac{分子}{分母}`，极限写 `\\lim_{x\\to x_0^-} f(x)`，根号 `\\sqrt{...}`，上下标用 `^{}` / `_{}`；不要写成 `36/100`、`lim(x→0)` 这种纯文本或半角斜杠，也不要用 Unicode 上标凑合。',
        '- 数学符号（包括 `o(x^3)` 小 o 记号、ξ、∼ 等）第一次出现必须用括号里的中文人话解释清楚；没解释过的记号不许直接用。',
        '- 自拟题（自编例题、自编变式、自测题）在来源处明确标「自编例题 / 自编变式 / 自测题」；课件原题保持原样并标「课件 P.x」；不得把自拟题冒充课件原题。',
    ]
    if not want_docx and want_pdf:
        lines.append('- 用户只要 PDF：可以先生成 docx 作中间物，但最终必须给出上面的 PDF 文件。')
    if want_docx and want_pdf:
        lines.append('- 用户勾了 Word 和 PDF 两种格式：两份都要交，缺一不可。')
    if want_docx and not want_pdf:
        lines.append('- 用户只要 Word：只交 %s.docx，不用生成 pdf；没勾的格式不用出。' % stem)
    lines.append('- 交付按用户勾选的格式来；前端下载区也只显示勾选的格式。')
    lines += [
        '- 讲义内容要真的按课件逐页写出来，不能用占位模板，也不要只写提纲。',
        '- 不要问我问题；需要判断的地方按 skill 自己定。实在做不下去，把原因写进 progress.json 并结束。',
        '',
        '三、进度约定（重要：前端靠当前目录的 progress.json 点亮进度条）',
        '用 UTF-8 整份重写 progress.json，字段如下：',
        '{',
        '  "status": "running",          // running | done | error',
        '  "stage": 3,                    // 正在做的阶段编号 1-7（status=done 时写 7）',
        '  "done": 2,                     // 已完成的阶段数 0-7',
        '  "stage_name": "逐页写",',
        '  "pages_done": 7,               // 逐页写阶段：已写完的页数；其他阶段可沿用或写 0',
        '  "pages_total": 28,             // 这一讲要写的页单元总数（可用课件总页数）',
        '  "message": "第 7 / 28 页",',
        '  "error": "",',
        '  "files": ["%s"],' % '", "'.join(deliver),
        '  "updated": "2026-12-16T02:00:00+08:00"',
        '}',
        '7 个阶段（编号 → 名字）：1 读课件 · 2 搭骨架 · 3 逐页写 · 4 收尾 · 5 门禁 · 6 评审 · 7 出讲义',
        '要求：',
        '- 一开工就写 progress.json：status=running, stage=1, done=0。',
        '- 每完成一个阶段，就把 done 加一，并把 stage 指到下一个阶段。',
        '- 进入「逐页写」后，每写完 1 页（或每一小批）就更新 pages_done 与 message。不要等结束才写。',
        '- 阶段 4 收尾 = 方法判定 + 自测 8 题 + 术语统一；阶段 5 门禁 = 跑 skill 的 applicable 检查（check-order / six-items / verify / check-glossary）；阶段 6 评审 = 按 skill 做独立评审（L2）；有 A 必须改正文并记 fix-log，改完再另开一轮全新上下文的复审（另存 l2-review-2.md…），最新一轮台账为 0 才算过；fix-log 不能代替复审；阶段 7 = 排版出最终文件。',
        '- 阶段 6 若运行环境提供 subagent 工具（自带 runner / 自定义 API 接入），L2 首轮与复审都用它做：把要评审的材料整段贴进它的 prompt（它看不到主对话，保证是全新上下文）；没有这个工具时，按 skill 原有方式开全新上下文的子 agent。',
        '- 全部做完：status=done, done=7, stage=7, files 写最终实际存在的文件名。',
        '- 出错：status=error, error 写原因。',
        '',
        '四、硬约束',
        '- 只读写当前任务目录；不要修改 skill 目录里的任何文件。',
        '- 课件文件名按上面给的名字找；所有产出都放当前目录（含中间产物）。',
    ]
    if meta.get('resume_note'):
        lines += ['', '五、续做说明', str(meta.get('resume_note'))]
    return '\n'.join(lines)


def build_topic_prompt(meta):
    """无课件 K.x（mode=topic）的任务书。"""
    topic = (meta.get('topic') or '').strip()
    # 交付格式按用户勾选来；没给格式信息（老任务）时按旧默认两样都要
    fmts = [f for f in ('docx', 'pdf') if f in (meta.get('formats') or [])]
    if not fmts:
        fmts = ['docx', 'pdf']
    stem = out_stem(meta)
    deliver = [stem + ('.docx' if f == 'docx' else '.pdf') for f in fmts]
    needed = list(deliver)
    stage = (meta.get('stage') or '').strip()
    difficulty = (meta.get('difficulty') or '').strip()
    prefs = (meta.get('preferences') or '').strip()
    mats = meta.get('materials') or []

    lines = [
        '你是「讲义生成器」的执行者。本次是【无课件 K.x】任务（mode=topic）：用户没有课件，只描述想学的知识点。',
        '当前工作目录就是本次任务目录。用户想学：%s' % topic,
        '请严格按讲义 skill 完成这一讲，产出一份能自学的无课件讲义和可交付文件。',
        '',
        '一、先读 skill（以这份分支副本为准，不要用已安装的同名 skill）',
        '- 入口：%s' % (SKILL_ROOT / 'SKILL.md'),
        '- 按 SKILL.md 的判定走无课件 K.x：必读 references/no-courseware.md；有补充材料再读 references/evidence.md；动手写骨架/不确定格式时读 templates/lecture-kp.md。',
        '- 不要套用有课件的逐页模板、页锚点（课件 P.x）、台账或旧门禁；K.x 是学习台阶 K.1…K.n，不是课件页。',
        '- **K.x（非 kids）每个 K 点固定四块**：先弄明白 → 讲解例题 → 推导 → 做一遍。有「做一遍」的 K，前面必须先有另一道「讲解例题 K.n-m（来源）」（【题目】【讲解】【答案】），先用完整例题把知识讲透：code 形态【题目】给完整、可直接运行的程序（不要省略号或片段），【讲解】逐行/逐段说明每句做什么、变量怎么变、输出从哪来；formula 形态给完整步骤与依据；reasoning 形态给完整案例/材料逐层分析。讲解例题与做一遍不能是同一题；讲解例题不强制英文题干，做一遍仍按学段用四/五段。详见 references/no-courseware.md §4。',
        '- 调 skill 脚本用这个解释器：%s' % PY,
        '- skill 根目录：%s（只读：可以用 list_dir / read_file 读 SKILL.md 与 references/、assets/，但不能写它）。' % SKILL_ROOT,
        '- 脚本用绝对路径调。无课件门禁：%s --mode kp --dir .；单跑检查用 check-order-kp.py / six-items-kp.py / check-plan-kp.py / verify.py --mode kp / check-citations-kp.py（按 no-courseware.md 和 gates.md）。' % (SKILL_ROOT / 'assets' / 'gate.py'),
        '',
        '一·五、先做知识点判定（动笔前必做；所有科目通用，不绑 Java）',
        '- 起点只认本次用户描述/选项里明确说过的已有基础：没说就按零基础，`prior_from_user` 写 []。学段（本科/硕士等）只定语言深度与口吻，不代表会编程、懂商科或有该课先修。绝不从账号记忆、别的任务、前一份讲义或作者个人背景假设读者会 C/Python/微积分/会计等。',
        '- 从终点能力倒推「本讲会用到的全部概念、语法、格式、库方法、术语、工具」，按先修关系排先后：放在 `knowledge-plan.json`（必写，放任务目录根下），字段：`goal`、`prior_from_user`（只填本次明确给过的）、`not_assumed`（列出不替读者假定的先修/背景）、`concepts`（每项 id/name/teach_at；teach_at 只可 先修桥/bridge/K.n/prior）、`exercises`（每个 `例题 K.n-m` 的 id 与 uses）。',
        '- 先教后用：任何概念/语法/术语/格式必须先由正文教过，才能出现在例题或自测里。`uses` 只能引用 `先修桥`、`prior`（仅当 prior_from_user 非空）、或 `K.m` 且 m ≤ 例题所属 K（同一个 K 先讲后做允许）。不能写「先照抄」「这个先不管」；没教过的整段程序不能当第一题。发现用到未教的内容：前移讲解或后移题目。',
        '- 每道例题、自测、推导用到的每个语法/类型/运算符/库方法/术语都要能被追溯到前面已教过的位置；`check-plan-kp.py` 查结构顺序，L2 会按「未说明的先修被当默认 / 未教先用」判 A。',
        '- 通用例子：Python 入门要先把运行/print、缩进、变量、数值/字符串、input/转换、f-string、条件、循环、列表/字典、函数等按依赖排好，不能因「Python 简单」就先用 input/f-string/循环写题；商业课要按终点（读懂利润表/算盈亏平衡/定价等）列收入、成本、利润、毛利、固定/变动成本、现金流等概念，用到哪个先讲哪个，不假定会计/经济学基础。',
        '',
        '二、本次交付物',
        '- 最终文件放当前目录根下，固定文件名：%s。' % '、'.join(needed),
        '- 本次用户勾选的交付格式：%s。' % ('、'.join(fmts)),
        ('- 用户勾了两种格式：docx 与 pdf 都必须存在，缺一不可。' if len(fmts) == 2 else
         '- 用户只要 Word：只需要 %s.docx。不用生成 pdf，也不要因为缺 pdf 判自己不合格。' % stem if fmts == ['docx'] else
         '- 用户只要 PDF：只需要 %s.pdf。' % stem),
        '- 没勾的格式不用出（前端下载区也只显示用户勾选的格式）；门禁也只查勾选的那几种。',
        '- 不要问我问题；需要判断的地方按 skill 自己定。实在做不下去，把原因写进 progress.json 并结束。',
        '',
        '三、这次用户给的设置（没给的可选项不要自己加）',
    ]
    if 'pdf' in fmts:
        _hint = node_hint_line()
        if _hint:
            for _i, _l in enumerate(lines):
                if _l.startswith('- skill 根目录：'):
                    lines.insert(_i, _hint)
                    break
            else:
                lines.append(_hint)
    if stage:
        lines.append('- 学段（用户指定）：%s。（只定讲解深度/口吻，不代表已有编程或专业先修）' % stage)
    else:
        lines.append('- 学段：用户没有指定 —— 按 no-courseware.md 从描述推断，写进 brief.md 与 kp-config.json，并在正文开场自然交代一句。')
    if difficulty:
        lines.append('- 难度：%s。' % difficulty)
    else:
        lines.append('- 难度：未指定，默认「标准」。')
    if prefs:
        lines.append('- 补充要求（用户原话，写进 brief 并在正文兑现）：%s' % prefs)
    if mats:
        lines += [
            '- 补充材料（可选，当前目录 `materials/` 下共 %d 份）：%s' % (len(mats), '、'.join(mats)),
            '- 先运行 `python %s --dir materials --workdir .` 生成 materials_txt/ 与内部 materials.md；只引用清单里 ok/partial 的材料，正文标 `材料 S#`，不要冒充课件页。读不出的材料不要编造。' % (SKILL_ROOT / 'assets' / 'read_materials.py'),
        ]
    else:
        lines.append('- 补充材料：无（空手模式，完全正常，不催材料、不报错）。')
    lines += [
        '- 写 `brief.md`、`kp-config.json`、`knowledge-plan.json`：brief 里写清「已知起点（只来自本次描述）/不假定/先修桥/终点目标」，不能编「先修假定」；kp-config 里 `mode` 为 `"topic"`；`stage` 用上面指定值或推断值（只可为 小学/初中/高中/本科/硕士/博士，小学只做4–6年级，tone 写 "kids"；1–3年级不做）；`difficulty` 用指定值或默认标准；`english_stem` 所有学段一律 `false`；`self_test_count` 为 8；`content_form` 按本主题选 formula / reasoning / code。',
        '- 小学 tone:"kids" 走已审定的小朋友版式（故事/分招/轮到你/小口诀/小闯关/做完再看）；初中及以上按各自口吻。正文不写依据等级、免责声明、过程日志、材料状态表等元说明。',
        '- 如果主题必须靠声音/视频/互动才能学会、必须靠解剖/病理/CAD 等精细专业图才能讲清，或材料读不出：在阶段 1 提前失败——progress.json 写 status:"error"，并写给人看的 error_title 与 error_hint（不要只写堆栈），不要产半成品。',
        '- 英文题干全面取消（所有学段）：不写【英文题干】、@@IT、整句直译；自编题也不要加英文题面。',
        '- 数学公式必须用 LaTeX 包裹：行内 `$...$`，独立公式单独成行 `$$...$$`。分数写 `\\frac{分子}{分母}`，极限写 `\\lim_{x\\to x_0^-} f(x)`，根号 `\\sqrt{...}`，上下标用 `^{}` / `_{}`；不要写成 `36/100`、`lim(x→0)` 这样的纯文本。',
        '- 数学符号（包括 `o(x^3)` 小 o 记号、ξ、∼ 等）第一次出现必须用括号里的中文人话解释清楚；没解释过的记号不许直接用。',
        '- 自拟题在来源处明确标「自编例题 / 自编变式 / 自测题」；不得写成「课件 P.x」「材料 S#」冒充课件原题或材料原题。',
        '',
        '四、进度约定（重要：前端靠当前目录的 progress.json 点亮七步）',
        '用 UTF-8 整份重写 progress.json，字段如下：',
        '{',
        '  "status": "running",',
        '  "stage": 3,',
        '  "done": 2,',
        '  "stage_name": "逐点写",',
        '  "pages_done": 2,              // 逐点写阶段：已写完的节数（一个 K 点算一节）',
        '  "pages_total": 5,             // 本讲 K 点总数',
        '  "message": "第 2 / 5 节",',
        '  "error": "",',
        '  "error_title": "",            // 只有提前失败/出错时需要',
        '  "error_hint": "",',
        '  "files": ["%s"],' % '", "'.join(deliver),
        '  "updated": "2026-12-20T21:00:00+08:00"',
        '}',
        '7 个阶段（编号 → 名字）：1 定范围 · 2 搭骨架 · 3 逐点写 · 4 收尾 · 5 门禁 · 6 评审 · 7 出讲义',
        '要求：',
        '- 一开工就写 progress.json：status=running, stage=1, done=0, stage_name="定范围"；阶段 1「定范围」要完成知识点判定：起点、终点、概念依赖图（knowledge-plan.json）与 K 大纲；定好范围与 K 数后填 pages_total。',
        '- 每完成一个阶段，done 加一，stage 指到下一阶段；进入「逐点写」后每写完一节就更新 pages_done 与 message（第 x / y 节）。',
        '- 阶段 4 收尾 = 按 no-courseware.md 的学段/口吻要求收尾（方法判定、自测8题、答案/小提醒统一）；阶段 5 门禁 = gate.py --mode kp（先过 L1 与结构检查）；阶段 6 评审 = 用 assets/review_prompt_kp.md 做独立 L2 评审；有 A 改正文并记 fix-log 后，必须另开一轮全新上下文的 L2 复审（只审改动单元，另存 l2-review-2.md…），最新一轮台账为 0 才算通过；fix-log 不能代替复审；最后再出最终 docx 与 pdf。',
        '- 阶段 6 若运行环境提供 subagent 工具（自带 runner / 自定义 API 接入），L2 首轮与复审都用它做：把要评审的材料整段贴进它的 prompt（它看不到主对话，保证是全新上下文）；没有这个工具时，按 skill 原有方式开全新上下文的子 agent。',
        '- 全部做完：status=done, done=7, stage=7, files 写最终实际存在的文件名。',
        '- 出错：status=error 并写 error_title / error_hint；不要只说「生成失败」。',
        '',
        '五、硬约束',
        '- 只读写当前任务目录；不要修改 skill 目录里的任何文件。',
        '- 无课件、空手也能做：没有课件不是错误，不要向用户要课件或催材料。',
        '- 题目只可为自编、用户提供、真实佐证；编造页码/题号/真题/论文/文献，或把材料读不出的内容编出来，都是严重错误。',
    ]
    if meta.get('resume_note'):
        lines += ['', '六、续做说明', str(meta.get('resume_note'))]
    return '\n'.join(lines)


def _collect_outputs(tdir, meta, prog):
    """完成时找要交付的文件：优先 progress.files，其次按命名规则扫。"""
    stem = out_stem(meta)
    want = []
    if 'docx' in meta.get('formats', []):
        want.append(stem + '.docx')
    if 'pdf' in meta.get('formats', []):
        want.append(stem + '.pdf')

    names = []
    listed = prog.get('files') if isinstance(prog, dict) else None
    if isinstance(listed, list):
        for n in listed:
            # 只交付用户勾选过的格式；agent 可能顺手多做了另一种，不把它亮在下载区
            if isinstance(n, str) and n in want and n not in names:
                names.append(n)
    for n in want:
        if n not in names and (tdir / n).exists():
            names.append(n)

    out = []
    seen = set()
    for n in names:
        p = (tdir / n).resolve()
        if p.is_file() and str(p).startswith(str(tdir.resolve()) + os.sep) and p.name not in seen:
            seen.add(p.name)
            out.append({'name': p.name, 'rel': p.relative_to(tdir).as_posix(), 'size': p.stat().st_size})
    return out


# WorkBuddy 账号当前支持的模型（来自 CLI 的 "Currently supported models for your account" 提示，2026-12-16 实测）
WB_MODELS_ORDER = ['fast-model', 'balanced-model', 'deep-model', 'hy4std', 'hy4flash-free', 'hy4flash',
                   'minimax-m4', 'deepseek-v4.1-flash', 'glm-5.4', 'glm-5.3', 'glm-5.3-flash', 'glm-5.2',
                   'space-bunny', 'minimax-m3.1-flash', 'kimi-k3.1-pro', 'kimi-k3-1', 'kimi-k2.8-preview',
                   'deepseek-v4-pro', 'step-5', 'mimo-v2.6-pro']
WB_MODELS = set(['auto'] + WB_MODELS_ORDER)
_WB_ROOT = WB_ROOT          # 环境变量 WORKBUDDY_ROOT > local_tools.json > 自动探测（没有就是没装 WorkBuddy）
_WB_USER_ROOT = Path(os.environ.get('WORKBUDDY_HOME') or str(Path.home() / '.workbuddy'))


def _workbuddy_node():
    """能跑 WorkBuddy CLI 的普通 node：WorkBuddy 自带的 > 包内 tools\node\node.exe > PATH 上的 node。
    不用 Electron 顶替（Electron 不是普通 node）。"""
    try:
        nodes = sorted((_WB_USER_ROOT / 'binaries' / 'node' / 'versions').glob('*/node.exe'))
    except Exception:
        nodes = []
    if nodes:
        return nodes[-1]
    try:
        if BUNDLED_NODE.exists():
            return BUNDLED_NODE
    except Exception:
        pass
    which = shutil.which('node')
    if which:
        p = Path(which)
        try:
            if p.is_file():
                return p
        except Exception:
            pass
    return None


def find_workbuddy_cli():
    """找到 WorkBuddy 的 codebuddy CLI 和能跑它的普通 node（版本目录取最新的）。"""
    node_env = os.environ.get('LECTURE_WORKBUDDY_NODE')
    cli_env = os.environ.get('LECTURE_WORKBUDDY_CLI')
    if node_env and cli_env:
        return Path(node_env), Path(cli_env)
    root = resolve_workbuddy_root()
    if not root:
        raise RuntimeError('这台电脑没找到 WorkBuddy：装了 WorkBuddy 桌面客户端就会自动识别；'
                           '也可以设环境变量 WORKBUDDY_ROOT，或在 %s 里填 workbuddy_root。' % LOCAL_TOOLS_FILE)
    cli = _wb_cli_under(root)
    if not cli:
        raise RuntimeError('在 %s 下没找到 WorkBuddy 的 codebuddy CLI（查 %s 下的 versions）。'
                           '设环境变量 WORKBUDDY_ROOT，或在 %s 里填 workbuddy_root。'
                           % (root, root, LOCAL_TOOLS_FILE))
    node = _workbuddy_node()
    if not node:
        raise RuntimeError('找不到能跑 WorkBuddy CLI 的 node：WorkBuddy 自带的 node、包内 %s、'
                           'PATH 上的 node 都没有。' % BUNDLED_NODE)
    return node, cli


def run_task(task_id):
    """后台线程：起 dsh headless，跑完更新 task.json。"""
    tdir = TASKS / task_id
    meta = read_json(tdir / 'task.json') or {}
    meta['runner_pid'] = os.getpid()
    st0 = load_settings()
    if (st0.get('provider') or '') == 'custom':
        return run_custom_job(task_id, tdir, meta, st0)
    provider = ''
    try:
        prompt = build_prompt(meta)
        (tdir / 'prompt.txt').write_text(prompt, encoding='utf-8')
        settings = load_settings()
        provider = settings.get('provider') or 'account'
        meta['provider'] = provider
        env = os.environ.copy()
        env['PYTHONIOENCODING'] = 'utf-8'
        if provider == 'workbuddy':
            wb = workbuddy_ensure_token(force=True) or {}
            token = wb.get('accessToken') or ''
            if not token:
                raise RuntimeError('WorkBuddy 还没登录')
            node, cli = find_workbuddy_cli()
            model = (settings.get('model') or 'auto').strip()
            if model not in WB_MODELS:
                model = 'auto'
            cmd = [str(node), str(cli), '-p', '--output-format', 'stream-json', '--verbose',
                   '--dangerously-skip-permissions']
            if model and model != 'auto':
                cmd += ['--model', model]
            env['CODEBUDDY_FORCE_LITE_WB_BUNDLE'] = '1'
            env['CODEBUDDY_AUTH_TOKEN'] = token
            meta['model'] = model or 'auto'
        else:
            if not dsh_available():
                raise RuntimeError('这台电脑没找到 DeepSeek Harness（DSH）：装了就自动识别；'
                                   '也可以设环境变量 DSH_CLI，或在 %s 里填 dsh_cli' % LOCAL_TOOLS_FILE)
            run_patch = write_run_patch(tdir, settings)
            meta['model'] = settings.get('model') or 'deepseek-flash'
            cmd = [
                str(DSH_CMD), '--profile', 'headless',
                '--patch', str(run_patch),
                '--permission-mode', PERMISSION_MODE,
                '--approval-policy', 'never',
                '--json', '-',
            ]
            if provider == 'api_key' and settings.get('api_key'):
                env['DEEPSEEK_API_KEY'] = settings['api_key']
        with open(tdir / 'events.ndjson', 'w', encoding='utf-8') as ev, \
                open(tdir / 'agent.log', 'w', encoding='utf-8') as lg:
            p = subprocess.Popen(cmd, cwd=str(tdir), stdin=subprocess.PIPE,
                                 stdout=ev, stderr=lg, env=env, creationflags=_NO_WINDOW)
            meta['pid'] = p.pid
            meta['status'] = 'running'
            write_json(tdir / 'task.json', meta)
            try:
                p.stdin.write(prompt.encode('utf-8'))
                p.stdin.close()
            except Exception:
                pass
            rc = p.wait()

        final_error = ''
        try:
            for line in (tdir / 'events.ndjson').read_text(encoding='utf-8', errors='replace').splitlines():
                line = line.strip()
                if not line:
                    continue
                try:
                    e = json.loads(line)
                except Exception:
                    continue
                if e.get('type') == 'result':
                    if e.get('is_error'):
                        final_error = str(e.get('result') or 'WorkBuddy 返回错误')[:500]
                elif e.get('type') == 'final':
                    reason = e.get('reason') or {}
                    if reason.get('kind') == 'error':
                        final_error = ((reason.get('error') or {}).get('message') or '').strip()
        except Exception:
            pass

        if rc != 0 and not final_error:
            try:
                tail = (tdir / 'agent.log').read_text(encoding='utf-8', errors='replace')[-1200:].strip()
            except Exception:
                tail = ''
            final_error = tail or ('生成进程异常退出（退出码 %s）' % rc)
        meta['exit_code'] = rc
        meta['finished'] = now_iso()
        meta['error'] = final_error
        meta['status'] = task_terminal_status(rc, final_error)
        if final_error:
            cls = classify_error(final_error, provider)
            meta['error_code'] = cls['code']
            meta['error_title'] = cls['title']
            meta['error_hint'] = cls['hint']
        else:
            meta.pop('error_code', None)
            meta.pop('error_title', None)
            meta.pop('error_hint', None)
        _finalize_task_status(tdir, meta, final_error)
        write_json(tdir / 'task.json', meta)
        _notify_task_end(meta)
    except Exception as e:
        traceback.print_exc()
        meta['exit_code'] = -1
        meta['finished'] = now_iso()
        meta['error'] = '%s: %s' % (type(e).__name__, e)
        meta['status'] = 'error'
        try:
            cls = classify_error(meta['error'], provider)
            meta['error_code'] = cls['code']
            meta['error_title'] = cls['title']
            meta['error_hint'] = cls['hint']
        except Exception:
            pass
        try:
            _finalize_task_status(tdir, meta, meta.get('error'))
            write_json(tdir / 'task.json', meta)
        except Exception:
            pass
        _notify_task_end(meta)


def run_custom_job(task_id, tdir, meta, settings):
    """带自带 runner 的任务：直接在进程内跑（不依赖 DSH / WorkBuddy）。"""
    try:
        prompt = build_prompt(meta)
        (tdir / 'prompt.txt').write_text(prompt, encoding='utf-8')
        model = settings.get('model') or ''
        meta['runner_pid'] = os.getpid()
        meta['provider'] = 'custom'
        meta['model'] = model
        meta['status'] = 'running'
        meta['pid'] = os.getpid()
        write_json(tdir / 'task.json', meta)
        from agent_runner import run_custom_task
        events_path = tdir / 'events.ndjson'
        events_path.write_text('', encoding='utf-8')
        (tdir / 'agent.log').write_text('custom runner (OpenAI-compatible chat/completions)\n', encoding='utf-8')

        def emit(ev):
            with open(events_path, 'a', encoding='utf-8') as f:
                f.write(json.dumps(ev, ensure_ascii=False) + '\n')

        emit({'type': 'session', 'sessionId': 'custom-' + task_id})
        run_custom_task(tdir, prompt, settings, emit)
        meta['exit_code'] = 0
        meta['finished'] = now_iso()
        meta['error'] = ''
        meta['status'] = 'done'
        for k in ('error_code', 'error_title', 'error_hint'):
            meta.pop(k, None)
        _finalize_task_status(tdir, meta)
        write_json(tdir / 'task.json', meta)
        _notify_task_end(meta)
    except Exception as e:
        traceback.print_exc()
        try:
            with open(tdir / 'agent.log', 'a', encoding='utf-8') as lg:
                lg.write('\nERROR: %s: %s\n' % (type(e).__name__, e))
        except Exception:
            pass
        meta['exit_code'] = -1
        meta['finished'] = now_iso()
        meta['error'] = str(e)[:800]
        meta['status'] = 'error'
        cls = classify_error(meta['error'], 'custom')
        meta['error_code'] = cls['code']
        meta['error_title'] = cls['title']
        meta['error_hint'] = cls['hint']
        try:
            _finalize_task_status(tdir, meta, meta.get('error'))
            write_json(tdir / 'task.json', meta)
        except Exception:
            pass
        _notify_task_end(meta)


def read_session_id(tdir):
    """events.ndjson 第一行的 sessionId —— 这一轮 headless 会话在 DSH 里的 ID。"""
    try:
        with open(tdir / 'events.ndjson', 'r', encoding='utf-8', errors='replace') as f:
            for _ in range(6):
                line = f.readline()
                if not line:
                    break
                try:
                    e = json.loads(line)
                except Exception:
                    continue
                if e.get('type') == 'session':
                    return e.get('sessionId') or ''
                if e.get('session_id'):
                    return str(e.get('session_id'))
    except Exception:
        pass
    return ''


def recent_actions(tdir, limit=8):
    """从 events.ndjson 末尾摘几条 agent 最近动作，给开发者看“它真的在干”。"""
    path = tdir / 'events.ndjson'
    if not path.exists():
        return []
    try:
        with open(path, 'rb') as f:
            f.seek(0, 2)
            size = f.tell()
            f.seek(max(0, size - 150000))
            data = f.read().decode('utf-8', 'replace')
    except Exception:
        return []
    out = []
    for line in reversed(data.splitlines()):
        line = line.strip()
        if not line.startswith('{'):
            continue
        try:
            e = json.loads(line)
        except Exception:
            continue
        t = e.get('type')
        if t == 'tool_call':
            tool = e.get('tool') or ''
            inp = e.get('input')
            s = ''
            if isinstance(inp, dict):
                for key in ('description', 'skill', 'file_path', 'path', 'query', 'url', 'command'):
                    v = inp.get(key)
                    if isinstance(v, str) and v.strip():
                        s = v.replace('\n', ' ').replace('\r', ' ').strip()
                        break
            s = s[:90]
            out.append(('工具 %s：%s' % (tool, s)) if s else ('工具 %s' % tool))
        elif t == 'assistant':
            msg = e.get('message') or {}
            content = msg.get('content') if isinstance(msg, dict) else None
            if isinstance(content, list):
                for b in content:
                    if isinstance(b, dict) and b.get('type') == 'tool_use':
                        name = b.get('name') or ''
                        inp = b.get('input') or {}
                        s = ''
                        if isinstance(inp, dict):
                            for key in ('description', 'file_path', 'path', 'command', 'pattern', 'query', 'url'):
                                v = inp.get(key)
                                if isinstance(v, str) and v.strip():
                                    s = v.replace('\n', ' ').replace('\r', ' ').strip()
                                    break
                        s = s[:90]
                        out.append(('工具 %s：%s' % (name, s)) if s else ('工具 %s' % name))
            if len(out) >= limit:
                break
            continue
        elif t == 'final':
            reason = e.get('reason') or {}
            out.append('结束：%s' % (reason.get('kind') or ''))
        elif t == 'result':
            out.append('结束：%s' % (e.get('subtype') or ('error' if e.get('is_error') else '')))
        else:
            continue
        if len(out) >= limit:
            break
    out.reverse()
    return out


def task_state(task_id):
    tdir = TASKS / task_id
    if not tdir.is_dir():
        return None
    meta = read_json(tdir / 'task.json') or {}
    prog = read_json(tdir / 'progress.json')
    if not isinstance(prog, dict):
        prog = {}
    mode = 'topic' if (meta.get('mode') or '') == 'topic' else 'courseware'
    stages_for = KX_STAGES if mode == 'topic' else STAGES

    status = prog.get('status') or ('running' if 'finished' not in meta else meta.get('status') or 'running')
    error = prog.get('error') or ''
    done = prog.get('done')
    stage = prog.get('stage')
    pages_done = prog.get('pages_done')
    pages_total = prog.get('pages_total')
    message = prog.get('message') or ''

    interrupted = False
    if 'finished' in meta and (meta.get('status') == 'error' or meta.get('error')):
        # 终态错误优先于 progress.json 里可能还停着的 running（或 agent 没来得及写 error 的情况）。
        status = 'error'
        error = error or meta.get('error') or '生成没成功'
    if 'finished' in meta and status not in ('done', 'error'):
        status = 'error'
        error = error or meta.get('error') or ('agent 已退出（code %s），但没写完成' % meta.get('exit_code'))
    if status in ('running', 'starting') and meta.get('runner_pid') and not _pid_alive(meta.get('runner_pid')):
        # 程序/窗口被关掉时任务线程一起没了，task.json 还停在 running → 下次打开判成「被中断」
        status = 'error'
        interrupted = True
        error = '上次生成被中断了（程序或窗口被关掉了）'
    if status == 'error' and not error:
        error = meta.get('error') or '生成失败'
    if status == 'done':
        done = 7
        stage = 7

    def as_int(v, default=0):
        try:
            return int(v)
        except Exception:
            return default

    done = max(0, min(7, as_int(done, 0)))
    stage = max(0, min(7, as_int(stage, done + 1 if done < 7 else 7)))

    files = _collect_outputs(tdir, meta, prog) if status == 'done' else []
    err_code = meta.get('error_code') or ''
    err_title = meta.get('error_title') or ''
    err_hint = meta.get('error_hint') or ''
    if interrupted:
        err_code = 'INTERRUPTED'
        err_title = '上次生成被中断了'
        err_hint = '程序或窗口被关掉了，做到一半的部分还在。点下面的「从断点继续」，已经做完的不用重做；或者重新提交一次。'
    elif status == 'error':
        # K.x 等技能在阶段 1 主动早退时，会把给人看的标题/下一步写进 progress.json；
        # rc==0 时 task.json 里没有这两个字段，这里兜底取出来，现有前端红框直接显示。
        if not err_title:
            err_title = str(prog.get('error_title') or '')
        if not err_hint:
            err_hint = str(prog.get('error_hint') or '')
        if not err_title:
            cls = classify_error(error, meta.get('provider') or '')
            err_code, err_title, err_hint = cls['code'], cls['title'], cls['hint']
    created = meta.get('created') or ''
    elapsed = None
    try:
        if created:
            elapsed = round((datetime.fromisoformat(meta.get('finished') or now_iso()) -
                             datetime.fromisoformat(created)).total_seconds())
    except Exception:
        pass

    return {
        'ok': True,
        'task_id': task_id,
        'mode': mode,
        'status': status,
        'stages': [{'key': k, 'name': n} for k, n in stages_for],
        'stage': stage,
        'done': done,
        'stage_name': stages_for[stage - 1][1] if 1 <= stage <= 7 else '',
        'pages_done': as_int(pages_done, 0),
        'pages_total': as_int(pages_total, 0),
        'message': message,
        'error': error,
        'error_code': err_code,
        'error_title': err_title,
        'error_hint': err_hint,
        'provider': meta.get('provider') or '',
        'files': files,
        'created': created,
        'finished': meta.get('finished') or '',
        'elapsed': elapsed,
        'filename': meta.get('filename') or '',
        'topic': meta.get('topic') or '',
        'course': meta.get('course') or '',
        'formats': meta.get('formats') or [],
        # —— 开发者信息 ——
        'task_dir': str(tdir),
        'session_id': read_session_id(tdir),
        'pid': meta.get('pid'),
        'progress_updated': prog.get('updated') or '',
        'recent_actions': recent_actions(tdir),
    }



def _pid_alive(pid):
    """Windows: 这个 pid 还活着吗（用来判断 running 任务是不是随程序关闭被中断了）。"""
    try:
        import ctypes
        k = ctypes.windll.kernel32
        h = k.OpenProcess(0x1000, False, int(pid))  # PROCESS_QUERY_LIMITED_INFORMATION
        if not h:
            return False
        code = ctypes.c_ulong()
        ok = k.GetExitCodeProcess(h, ctypes.byref(code))
        k.CloseHandle(h)
        return bool(ok) and code.value == 259  # STILL_ACTIVE
    except Exception:
        return True


def _dir_size(p):
    total = 0
    try:
        for r, d, fs in os.walk(str(p)):
            for f in fs:
                try:
                    total += os.path.getsize(os.path.join(r, f))
                except Exception:
                    pass
    except Exception:
        pass
    return total


def tasks_summary():
    items = []
    if TASKS.is_dir():
        for p in TASKS.iterdir():
            if p.is_dir() and re.fullmatch(r'[a-f0-9]{8,32}', p.name):
                try:
                    items.append((p.stat().st_mtime, p.name, _dir_size(p)))
                except Exception:
                    pass
    items.sort(reverse=True)
    total = sum(x[2] for x in items)
    return {'ok': True, 'count': len(items), 'bytes': total, 'size_mb': round(total / 1048576.0, 1), 'keep': 3}


def cleanup_tasks(keep=3):
    """清理旧任务：保留最近 keep 个 + 正在跑的任务，其余整个目录删掉（含里面已生成的讲义）。"""
    try:
        keep = max(1, min(50, int(keep)))
    except Exception:
        keep = 3
    items = []
    if TASKS.is_dir():
        for p in TASKS.iterdir():
            if p.is_dir() and re.fullmatch(r'[a-f0-9]{8,32}', p.name):
                try:
                    items.append((p.stat().st_mtime, p.name, _dir_size(p), p))
                except Exception:
                    pass
    items.sort(reverse=True)
    removed = 0
    freed = 0
    for idx, (mt, name, size, p) in enumerate(items):
        if idx < keep:
            continue
        try:
            m = read_json(p / 'task.json') or {}
            rp = m.get('runner_pid')
            if rp and _pid_alive(rp):
                continue      # 这个任务真的还在跑
        except Exception:
            pass
        try:
            shutil.rmtree(str(p))
            removed += 1
            freed += size
        except Exception:
            pass
    return {'ok': True, 'removed': removed, 'freed_mb': round(freed / 1048576.0, 1), 'kept': min(keep, len(items))}


def tasks_history():
    """历史记录：列出每个任务（课件名 / 状态 / 时间 / 进度 / 讲义 / 大小），供前端勾选删除。"""
    out = []
    total = 0
    if TASKS.is_dir():
        for p in TASKS.iterdir():
            if not (p.is_dir() and re.fullmatch(r'[a-f0-9]{8,32}', p.name)):
                continue
            try:
                st = task_state(p.name) or {}
            except Exception:
                st = {}
            try:
                size = _dir_size(p)
            except Exception:
                size = 0
            total += size
            status = st.get('status') or 'unknown'
            created = st.get('created') or ''
            try:
                mtime = datetime.fromtimestamp(p.stat().st_mtime).isoformat(timespec='seconds')
            except Exception:
                mtime = ''
            files = [f.get('name') for f in (st.get('files') or []) if isinstance(f, dict) and f.get('name')]
            out.append({
                'id': p.name,
                'filename': st.get('filename') or '',
                'mode': st.get('mode') or 'courseware',
                'status': status,
                'error_title': st.get('error_title') or '',
                'created': created,
                'finished': st.get('finished') or '',
                'elapsed': st.get('elapsed'),
                'pages_done': st.get('pages_done') or 0,
                'pages_total': st.get('pages_total') or 0,
                'formats': st.get('formats') or [],
                'files': files,
                'size_bytes': size,
                'can_delete': status not in ('running', 'starting'),
                '_order': st.get('finished') or created or mtime,
            })
    out.sort(key=lambda x: (x.get('_order') or '', x['id']), reverse=True)
    for x in out:
        x.pop('_order', None)
    return {'ok': True, 'tasks': out, 'count': len(out), 'total_bytes': total, 'total_mb': round(total / 1048576.0, 2)}


def delete_tasks_by_ids(ids):
    """只删用户勾选的任务目录（含其中讲义）；正在生成的任务一律跳过。"""
    if not isinstance(ids, list) or not ids:
        return {'ok': False, 'detail': '没有选中要删除的任务'}
    if len(ids) > 500:
        return {'ok': False, 'detail': '一次最多删 500 条'}
    root = TASKS.resolve()
    removed_ids = []
    skipped = []
    freed = 0
    seen = set()
    for raw in ids:
        tid = raw.strip() if isinstance(raw, str) else ''
        if tid in seen:
            continue
        seen.add(tid)
        if not re.fullmatch(r'[a-f0-9]{8,32}', tid):
            skipped.append({'id': str(raw)[:40], 'reason': '任务号不对'})
            continue
        tdir = (TASKS / tid).resolve()
        if not (str(tdir).startswith(str(root) + os.sep) and tdir.is_dir()):
            skipped.append({'id': tid, 'reason': '任务不存在（可能已经删了）'})
            continue
        try:
            st = task_state(tid) or {}
            if st.get('status') in ('running', 'starting'):
                skipped.append({'id': tid, 'reason': '正在生成，不能删'})
                continue
            meta = read_json(tdir / 'task.json') or {}
            rp = meta.get('runner_pid')
            if rp and _pid_alive(rp) and 'finished' not in meta:
                skipped.append({'id': tid, 'reason': '正在生成，不能删'})
                continue
            size = _dir_size(tdir)
            shutil.rmtree(str(tdir))
            removed_ids.append(tid)
            freed += size
        except Exception as e:
            skipped.append({'id': tid, 'reason': '删不掉：' + str(e)[:80]})
    return {'ok': True, 'removed': len(removed_ids), 'removed_ids': removed_ids, 'skipped': skipped,
            'skipped_count': len(skipped), 'freed_bytes': freed, 'freed_mb': round(freed / 1048576.0, 2)}



class Handler(http.server.BaseHTTPRequestHandler):
    server_version = 'LectureFrontend/2.0'

    # ---------- GET ----------
    def do_GET(self):
        try:
            path = self.path.split('?', 1)[0]
            if path in ('/', '/index.html'):
                self.serve_file(HERE / 'index.html', 'text/html; charset=utf-8')
            elif path.startswith('/icon/') or path in ('/favicon.ico', '/favicon.svg'):
                # 图标：/favicon.ico、/favicon.svg 与 /icon/<name>，都从 HERE/icon 读
                name = path[len('/icon/'):] if path.startswith('/icon/') else path.lstrip('/')
                if '..' in name or not re.fullmatch(r'[A-Za-z0-9._-]+', name):
                    self.send_error(404)
                else:
                    icon_type = {
                        '.ico': 'image/x-icon',
                        '.svg': 'image/svg+xml',
                        '.png': 'image/png',
                    }.get(Path(name).suffix.lower())
                    icon_file = HERE / 'icon' / name
                    if icon_type and icon_file.is_file():
                        self.serve_file(icon_file, icon_type)
                    else:
                        self.send_error(404)
            elif path == '/api/health':
                self.send_json({
                    'ok': True, 'py': PY, 'skill_root': str(SKILL_ROOT),
                    'dsh': str(DSH_CMD or ''), 'tasks': str(TASKS),
                    'native_notify': bool(NATIVE_NOTIFY_ACTIVE),
                })
            elif path == '/api/settings':
                self.send_json(settings_view(load_settings()))
            elif path == '/api/models':
                self.handle_models()
            elif path == '/api/guide':
                self.send_json({'ok': True, 'seen': guide_seen()})
            elif path == '/api/update/check':
                self.handle_update_check()
            elif path == '/api/update/status':
                self.handle_update_status()
            elif path == '/api/workbuddy/status':
                self.send_json(workbuddy_status())
            elif path == '/api/workbuddy/login/poll':
                qs = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
                state = (qs.get('state') or [''])[0].strip()
                if not re.fullmatch(r'[A-Za-z0-9-]{8,64}', state or ''):
                    self.send_json({'ok': False, 'detail': 'state 不对'}, 400)
                else:
                    self.send_json(workbuddy_login_poll(state))
            elif path == '/api/tasks_summary':
                self.send_json(tasks_summary())
            elif path == '/api/tasks_history':
                self.send_json(tasks_history())
            elif path.startswith('/api/task/'):
                tid = path[len('/api/task/'):].strip('/')
                state = task_state(tid) if re.fullmatch(r'[a-f0-9]{8,32}', tid) else None
                if state is None:
                    self.send_json({'ok': False, 'detail': '任务不存在'}, code=404)
                else:
                    self.send_json(state)
            elif path.startswith('/files/'):
                self.serve_task_file(path)
            else:
                self.send_error(404)
        except Exception:
            traceback.print_exc()
            try:
                self.send_json({'ok': False, 'detail': '服务器内部错误'}, code=500)
            except Exception:
                pass

    # ---------- POST ----------
    def do_POST(self):
        if self.path.split('?', 1)[0] == '/api/generate':
            self.handle_generate()
        elif self.path.split('?', 1)[0] == '/api/settings':
            self.handle_settings()
        elif self.path.split('?', 1)[0] == '/api/workbuddy/login/start':
            self.handle_wb_login_start()
        elif self.path.split('?', 1)[0] == '/api/test':
            self.handle_test()
        elif self.path.split('?', 1)[0] == '/api/activate':
            self.handle_activate()
        elif self.path.split('?', 1)[0] == '/api/custom':
            self.handle_custom()
        elif self.path.split('?', 1)[0] == '/api/guide':
            self.handle_guide()
        elif self.path.split('?', 1)[0] == '/api/dsh-consent':
            self.handle_dsh_consent()
        elif self.path.split('?', 1)[0] == '/api/update/download':
            self.handle_update_download()
        elif self.path.split('?', 1)[0] == '/api/update/apply':
            self.handle_update_apply()
        elif self.path.split('?', 1)[0] == '/api/open_folder':
            self.handle_open_folder()
        elif self.path.split('?', 1)[0] == '/api/tasks_cleanup':
            self.handle_tasks_cleanup()
        elif self.path.split('?', 1)[0] == '/api/tasks_delete':
            self.handle_tasks_delete()
        elif re.fullmatch(r'/api/task/[a-f0-9]{8,32}/resume', self.path.split('?', 1)[0]):
            self.handle_resume(self.path.split('?', 1)[0].split('/')[3])
        else:
            self.send_error(404)

    # ---------- helpers ----------
    def serve_task_file(self, path):
        rest = path[len('/files/'):]
        parts = rest.split('/', 1)
        if len(parts) != 2:
            self.send_error(404)
            return
        tid, name = urllib.parse.unquote(parts[0]), urllib.parse.unquote(parts[1])
        if not re.fullmatch(r'[a-f0-9]{8,32}', tid):
            self.send_error(404)
            return
        base = (TASKS / tid).resolve()
        target = (base / name).resolve()
        if not (str(target).startswith(str(base) + os.sep) and target.is_file()):
            self.send_error(404)
            return
        suffix = target.suffix.lower()
        ctype = {
            '.docx': 'application/vnd.openxmlformats-officedocument.wordprocessingml.document',
            '.pdf': 'application/pdf',
            '.md': 'text/markdown; charset=utf-8',
        }.get(suffix, 'application/octet-stream')
        self.serve_file(target, ctype)

    def serve_file(self, path, ctype):
        try:
            data = Path(path).read_bytes()
        except Exception:
            self.send_error(404)
            return
        self.send_response(200)
        self.send_header('Content-Type', ctype)
        self.send_header('Content-Length', str(len(data)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(data)

    def send_json(self, data, code=200):
        body = json.dumps(data, ensure_ascii=False).encode('utf-8')
        self.send_response(code)
        self.send_header('Content-Type', 'application/json; charset=utf-8')
        self.send_header('Content-Length', str(len(body)))
        self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        self.wfile.write(body)

    def parse_multipart(self, raw, boundary):
        """返回 dict: mode, topic, file_data, filename, course, formats[], stage, difficulty, prefs, materials[]"""
        out = {'file_data': None, 'filename': '', 'course': '', 'formats': [],
               'mode': '', 'topic': '', 'stage': '', 'difficulty': '', 'prefs': '', 'materials': []}
        for part in raw.split(b'--' + boundary):
            if b'\r\n\r\n' not in part:
                continue
            head, body = part.split(b'\r\n\r\n', 1)
            if body.endswith(b'\r\n'):
                body = body[:-2]
            m = re.search(rb'name="([^"]*)"', head)
            if not m:
                continue
            name = m.group(1).decode('utf-8', 'replace')
            fm = re.search(rb'filename="([^"]*)"', head)
            if fm:
                fn = fm.group(1).decode('utf-8', 'replace')
                fn = fn.replace('\\', '/').split('/')[-1].strip()
                if name == 'file':
                    out['filename'] = fn
                    out['file_data'] = body
                elif name == 'materials' and fn:
                    out['materials'].append({'filename': fn, 'data': body})
            elif name == 'course':
                out['course'] = body.decode('utf-8', 'replace').strip()
            elif name == 'formats':
                v = body.decode('utf-8', 'replace').strip().lower()
                if v in ('docx', 'pdf') and v not in out['formats']:
                    out['formats'].append(v)
            elif name == 'format':
                v = body.decode('utf-8', 'replace').strip().lower()
                if v in ('docx', 'pdf') and v not in out['formats']:
                    out['formats'].append(v)
            elif name in ('mode', 'topic', 'stage', 'difficulty', 'prefs'):
                out[name] = body.decode('utf-8', 'replace').strip()
        return out

    # ---------- generate ----------
    def handle_guide(self):
        """POST /api/guide {"seen": true}：记下首次使用说明已读；不碰模型设置。"""
        try:
            n = int(self.headers.get('Content-Length', '0') or 0)
            raw = self.rfile.read(n) if n > 0 else b'{}'
            data = json.loads(raw.decode('utf-8') or '{}')
        except Exception:
            self.send_json({'ok': False, 'detail': '请求格式不对（要 JSON）'}, 400)
            return
        if not isinstance(data, dict) or data.get('seen') is not True:
            self.send_json({'ok': False, 'detail': '只支持 {"seen": true}'}, 400)
            return
        try:
            p = ui_state_file()
            d = read_json(p)
            d = dict(d) if isinstance(d, dict) else {}
            d['guide_seen'] = True
            p.parent.mkdir(parents=True, exist_ok=True)
            write_json(p, d)
        except Exception as e:
            self.send_json({'ok': False, 'detail': '保存失败：%s' % e}, 500)
            return
        self.send_json({'ok': True, 'seen': True})

    def handle_dsh_consent(self):
        """POST /api/dsh-consent {"granted": true|false}：用户明确授权/撤回读取本机 DSH 登录状态。"""
        try:
            n = int(self.headers.get('Content-Length', '0') or 0)
            raw = self.rfile.read(n) if n > 0 else b'{}'
            data = json.loads(raw.decode('utf-8') or '{}')
        except Exception:
            self.send_json({'ok': False, 'detail': '请求格式不对（要 JSON）'}, 400)
            return
        if not isinstance(data, dict) or not isinstance(data.get('granted'), bool):
            self.send_json({'ok': False, 'detail': '只支持 {"granted": true|false}'}, 400)
            return
        granted = bool(data['granted'])
        try:
            set_dsh_consent(granted)
            if not granted:
                # 撤回后不再允许用已保存的 DSH 账号配置继续处于启用态；其它设置保留。
                s = load_settings()
                if s.get('provider') == 'account' and s.get('active'):
                    s['active'] = False
                    write_json(SETTINGS_FILE, s)
        except Exception as e:
            self.send_json({'ok': False, 'detail': '保存同意状态失败：%s' % e}, 500)
            return
        self.send_json(settings_view(load_settings()))

    def handle_settings(self):
        try:
            n = int(self.headers.get('Content-Length', '0') or 0)
            raw = self.rfile.read(n) if n > 0 else b'{}'
            try:
                data = json.loads(raw.decode('utf-8') or '{}')
            except Exception:
                self.send_json({'ok': False, 'detail': '设置格式不对（要 JSON）'}, 400)
                return
            cur = load_settings()
            provider = str(data.get('provider') or cur.get('provider') or default_provider())
            if provider not in PROVIDER_ORDER:
                self.send_json({'ok': False, 'detail': '不认识的接入方式'}, 400)
                return
            if provider not in available_providers():
                self.send_json({'ok': False, 'code': 'PROVIDER_UNAVAILABLE',
                                'detail': provider_available_error(provider),
                                'hint': '到「⚙ 模型设置」里换一个可用接入。'}, 400)
                return
            model = str(data.get('model') or cur.get('model') or '').strip()
            if not model:
                self.send_json({'ok': False, 'detail': '模型名不能为空'}, 400)
                return
            key_in = data.get('api_key')
            key_changed = False
            if isinstance(key_in, str) and key_in.strip():
                if key_in.strip() != (cur.get('api_key') or ''):
                    key_changed = True
                cur['api_key'] = key_in.strip()
                clear_test('api_key')
            if data.get('clear_key'):
                cur['api_key'] = ''
                key_changed = True
                clear_test('api_key')
            cur['provider'] = provider
            cur['model'] = model[:120]
            if provider == 'api_key' and not cur.get('api_key'):
                self.send_json({'ok': False, 'detail': '选了 DeepSeek API Key 接入，得先填 Key'}, 400)
                return
            if provider == 'workbuddy' and not workbuddy_status().get('logged_in'):
                self.send_json({'ok': False, 'detail': '还没登录 WorkBuddy，先点「登录 WorkBuddy」'}, 400)
                return
            # 换了 Key：如果当前启用的就是这把 Key 的接入，旧「已启用」作废，要重新「测试并使用」
            if key_changed and cur.get('active') and cur.get('provider') == 'api_key':
                cur['active'] = False
            write_json(SETTINGS_FILE, cur)
            self.send_json(settings_view(cur))
        except Exception:
            traceback.print_exc()
            try:
                self.send_json({'ok': False, 'detail': '保存设置失败'}, 500)
            except Exception:
                pass

    def handle_wb_login_start(self):
        try:
            if not workbuddy_available():
                self.send_json({'ok': False, 'detail': '本机没配置 / 没找到 WorkBuddy，不能登录',
                                'hint': '装了 WorkBuddy 桌面客户端就会自动识别；也可以设环境变量 WORKBUDDY_ROOT，或在 %s 里填 workbuddy_root。' % LOCAL_TOOLS_FILE}, 400)
                return
            self.send_json(workbuddy_login_start())
        except Exception as e:
            traceback.print_exc()
            try:
                self.send_json({'ok': False, 'detail': '拿 WorkBuddy 登录地址失败：%s' % e}, 502)
            except Exception:
                pass

    def handle_resume(self, old_id):
        """从断点续跑：把旧任务目录里的半成品复制到新任务，带着进度和文件继续做。"""
        try:
            old_dir = TASKS / old_id
            old_meta = read_json(old_dir / 'task.json') or {}
            if not old_dir.is_dir() or not old_meta:
                self.send_json({'ok': False, 'detail': '找不到要续跑的任务'}, 404)
                return
            st = load_settings()
            if not st.get('active'):
                self.send_json({'ok': False, 'code': 'NOT_ACTIVE', 'detail': '还没启用模型',
                                'hint': '先到「⚙ 模型设置」里选好接入和模型，点「使用」。'}, 400)
                return
            new_id = uuid.uuid4().hex[:12]
            new_dir = TASKS / new_id
            new_dir.mkdir(parents=True, exist_ok=False)
            skip = {'events.ndjson', 'agent.log', 'task.json', 'prompt.txt', 'run.patch.yml'}
            for p in old_dir.iterdir():
                if p.name in skip:
                    continue
                dst = new_dir / p.name
                if p.is_dir():
                    shutil.copytree(p, dst, dirs_exist_ok=True)
                elif p.is_file():
                    shutil.copy2(p, dst)
            old_prog = read_json(old_dir / 'progress.json')
            if not isinstance(old_prog, dict):
                old_prog = {}
            prog = dict(old_prog)
            prog.update({'status': 'running', 'error': '', 'files': [],
                         'message': '续跑：从上次中断的地方接着做…', 'updated': now_iso()})
            write_json(new_dir / 'progress.json', prog)
            why = (old_meta.get('error') or old_meta.get('error_title') or '中断')[:200]
            meta = {
                'id': new_id,
                'created': now_iso(),
                'status': 'starting',
                'mode': old_meta.get('mode') or 'courseware',
                'course': old_meta.get('course') or 'auto',
                'formats': old_meta.get('formats') or ['docx'],
                'filename': old_meta.get('filename') or (old_meta.get('topic') if old_meta.get('mode') == 'topic' else 'courseware.pdf'),
                'stem': old_meta.get('stem') or out_stem(old_meta),
                'resumed_from': old_id,
                'resume_note': '上一个任务（%s）中途失败了：%s。当前目录里保留了它已经写出来的东西（progress.json、content.md、pages/ 等）。请先看一下已有进度与文件，从中断的地方继续做完，已经完成的部分不要重做；最后仍按原要求交付。' % (old_id, why),
            }
            if old_meta.get('mode') == 'topic':
                meta['topic'] = old_meta.get('topic') or ''
            for _k in ('stage', 'difficulty', 'preferences', 'materials'):
                if old_meta.get(_k):
                    meta[_k] = old_meta[_k]
            write_json(new_dir / 'task.json', meta)
            threading.Thread(target=run_task, args=(new_id,), daemon=True).start()
            self.send_json({'ok': True, 'task_id': new_id})
        except Exception as e:
            traceback.print_exc()
            try:
                self.send_json({'ok': False, 'detail': '续跑失败：%s' % e, 'hint': '稍后再试一次。'}, 500)
            except Exception:
                pass

    def handle_custom(self):
        try:
            n = int(self.headers.get('Content-Length', '0') or 0)
            raw = self.rfile.read(n) if n > 0 else b'{}'
            data = json.loads(raw.decode('utf-8') or '{}')
            cur = load_settings()
            cur['custom_name'] = str(data.get('name') or '').strip()[:60]
            base_in = str(data.get('base_url') or '').strip().rstrip('/')
            if base_in and not re.match(r'^https?://', base_in, re.I):
                base_in = 'https://' + base_in
            cur['custom_base_url'] = base_in[:300]
            ms = str(data.get('models') or '').strip().replace('，', ',')
            cur['custom_models'] = ','.join(x.strip() for x in ms.split(',') if x.strip())[:500]
            key_in = data.get('api_key')
            if isinstance(key_in, str) and key_in.strip():
                cur['custom_api_key'] = key_in.strip()
            if not cur['custom_base_url'] or not cur['custom_api_key']:
                self.send_json({'ok': False, 'detail': '自定义 API 还缺 Base URL 或 Key', 'hint': '把 Base URL 和 API Key 填上再保存。'}, 400)
                return
            write_json(SETTINGS_FILE, cur)
            clear_test('custom')
            if cur.get('active') and cur.get('provider') == 'custom':
                cur['active'] = False      # 自定义 API 配置改过了：旧的「已启用」作废
                write_json(SETTINGS_FILE, cur)
            self.send_json(settings_view(cur))
        except Exception as e:
            traceback.print_exc()
            try:
                self.send_json({'ok': False, 'detail': '保存自定义 API 失败：%s' % e}, 500)
            except Exception:
                pass

    def handle_test(self):
        try:
            n = int(self.headers.get('Content-Length', '0') or 0)
            raw = self.rfile.read(n) if n > 0 else b'{}'
            data = json.loads(raw.decode('utf-8') or '{}')
            provider = str(data.get('provider') or '')
            model = str(data.get('model') or '').strip()
            res = test_provider(provider, model)
            if res.get('ok', True) and provider in ('account', 'api_key', 'workbuddy', 'custom'):
                record_test(provider, res, model)
            self.send_json(res)
        except Exception as e:
            traceback.print_exc()
            try:
                self.send_json({'ok': False, 'detail': '测试失败：%s' % e}, 500)
            except Exception:
                pass

    def handle_models(self):
        try:
            qs = urllib.parse.parse_qs(urllib.parse.urlparse(self.path).query)
            provider = (qs.get('provider') or [''])[0]
            self.send_json({'ok': True, 'provider': provider, 'models': list_models(provider)})
        except Exception:
            traceback.print_exc()
            self.send_json({'ok': False, 'models': []}, 500)

    def handle_activate(self):
        try:
            n = int(self.headers.get('Content-Length', '0') or 0)
            raw = self.rfile.read(n) if n > 0 else b'{}'
            data = json.loads(raw.decode('utf-8') or '{}')
            provider = str(data.get('provider') or '')
            model = str(data.get('model') or '').strip()
            if provider not in PROVIDER_ORDER:
                self.send_json({'ok': False, 'code': 'BAD_PROVIDER', 'detail': '不认识的接入方式', 'hint': '刷新页面再试。'}, 400)
                return
            if provider not in available_providers():
                self.send_json({'ok': False, 'code': 'PROVIDER_UNAVAILABLE',
                                'detail': provider_available_error(provider),
                                'hint': '到「1 · 接入」里换一个可用接入。'}, 400)
                return
            st = load_settings()
            if provider == 'api_key' and not st.get('api_key'):
                self.send_json({'ok': False, 'code': 'NO_KEY', 'detail': '还没填 Key', 'hint': '到「1 · 接入」里把 Key 填上。'}, 400)
                return
            if provider == 'workbuddy' and not workbuddy_status().get('logged_in'):
                self.send_json({'ok': False, 'code': 'WB_NOT_LOGGED_IN', 'detail': 'WorkBuddy 还没登录', 'hint': '到「1 · 接入」里登录 WorkBuddy。'}, 400)
                return
            if provider == 'custom':
                if not (st.get('custom_base_url') or '').strip():
                    self.send_json({'ok': False, 'code': 'NO_BASE_URL', 'detail': '还没填 Base URL', 'hint': '到「1 · 接入」里把 Base URL 填上。'}, 400)
                    return
                if not (st.get('custom_api_key') or '').strip():
                    self.send_json({'ok': False, 'code': 'NO_KEY', 'detail': '还没填 Key', 'hint': '到「1 · 接入」里把 API Key 填上。'}, 400)
                    return
            if not model:
                model = {'workbuddy': 'auto', 'account': 'deepseek-flash'}.get(provider, '')
            if not model:
                self.send_json({'ok': False, 'code': 'NO_MODEL', 'detail': '还没选模型', 'hint': '先在「3 · 启用」里选一个模型。'}, 400)
                return
            skip_test = bool(data.get('skip_test'))
            if provider == 'custom':
                from agent_runner import verify_tools
                ok, raw = verify_tools((st.get('custom_base_url') or '').strip().rstrip('/'),
                                       (st.get('custom_api_key') or '').strip(), model)
                cls = classify_error(raw, 'custom')
                res = {'available': bool(ok), 'message': '可用' if ok else cls['title'],
                       'code': '' if ok else cls['code'], 'title': '' if ok else cls['title'],
                       'hint': '' if ok else cls['hint'], 'detail': '' if ok else raw[:600]}
                record_test(provider, res, model)
            else:
                if skip_test:
                    rec = load_tests().get(test_key(provider, model)) or {}
                    if not (rec.get('available') and rec.get('status') == 'ok'):
                        self.send_json({'ok': False, 'available': False, 'code': 'NOT_TESTED',
                                        'detail': '这个模型还没测试通过',
                                        'hint': '先点模型右边的「测试」，通过后再点「确定并保存」。'}, 400)
                        return
                    res = {'available': True}
                else:
                    res = test_provider(provider, model)
                    record_test(provider, res, model)
            if not res.get('available'):
                self.send_json({'ok': False, 'available': False, 'code': res.get('code') or 'UNKNOWN',
                                'detail': res.get('title') or '这套用不了', 'hint': res.get('hint') or '',
                                'raw': res.get('detail') or ''}, 400)
                return
            st['provider'] = provider
            st['model'] = model
            st['active'] = True
            write_json(SETTINGS_FILE, st)
            out = settings_view(st)
            out['activated'] = True
            self.send_json(out)
        except Exception as e:
            traceback.print_exc()
            try:
                self.send_json({'ok': False, 'detail': '启用失败：%s' % e, 'hint': '稍后再试一次。'}, 500)
            except Exception:
                pass

    def handle_update_check(self):
        """GET /api/update/check：后台自检（读静态清单、比较版本）。任何错误都返回结构化结果，不影响主程序。"""
        if update_core is None:
            self.send_json({'ok': False, 'enabled': False, 'update_available': False, 'error': '更新器未安装'})
            return
        try:
            res = update_core.check_for_update()
        except Exception as e:
            res = {'ok': False, 'enabled': True, 'update_available': False, 'error': str(e)[:240]}
        with _update_lock:
            res['download'] = dict(_update_state)
        self.send_json(res)

    def handle_update_status(self):
        """GET /api/update/status：下载状态/进度/结果文件路径。"""
        with _update_lock:
            self.send_json({'ok': True, 'state': dict(_update_state)})

    def handle_update_download(self):
        """POST /api/update/download {"asset":"patch"|"full"}：后台下载并校验清单里的更新包（不自动执行）。"""
        if update_core is None:
            self.send_json({'ok': False, 'detail': '更新器未安装'}, 400)
            return
        with _update_lock:
            if _update_state.get('status') == 'downloading':
                self.send_json({'ok': True, 'state': dict(_update_state)})
                return
        try:
            n = int(self.headers.get('Content-Length', '0') or 0)
            raw = self.rfile.read(n) if n > 0 else b'{}'
            data = json.loads(raw.decode('utf-8') or '{}')
        except Exception:
            data = {}
        if not isinstance(data, dict):
            data = {}
        try:
            res = update_core.check_for_update()
        except Exception as e:
            res = {'ok': False, 'update_available': False, 'error': str(e)[:240]}
        if not res.get('ok'):
            self.send_json({'ok': False, 'detail': '检查更新失败：' + (res.get('error') or '未知错误')}, 502)
            return
        if not res.get('update_available'):
            self.send_json({'ok': False, 'detail': '当前已经是最新版本，没有可下载的更新'}, 400)
            return
        assets = res.get('assets') or {}
        want = str(data.get('asset') or '').strip()
        key, asset = update_core.choose_asset(res)
        if want and isinstance(assets.get(want), dict) and assets[want].get('url'):
            key, asset = want, assets[want]
        if not asset:
            self.send_json({'ok': False, 'detail': '版本清单里没有可下载的更新包'}, 400)
            return
        cfg = update_core.get_config()
        out_dir = _update_dir()
        _set_update_state(status='downloading', version=res.get('latest') or '', asset=key, name=asset.get('name') or '',
                          downloaded=0, total=int(asset.get('size') or 0), path='', error='', sha256='')

        def progress(got, total):
            with _update_lock:
                _update_state['downloaded'] = int(got)
                if total:
                    _update_state['total'] = int(total)

        def worker():
            try:
                r = update_core.download_asset(asset, out_dir, progress=progress,
                                               timeout=float(cfg.get('download_timeout') or 30), config=cfg,
                                               name_fallback=key or 'update')
                _set_update_state(status='done', path=r.get('path') or '', name=r.get('name') or '',
                                  downloaded=int(r.get('size') or 0), sha256=r.get('sha256') or '', error='')
            except Exception as e:
                _set_update_state(status='error', error=str(e)[:300])

        threading.Thread(target=worker, daemon=True, name='lecture-update-download').start()
        with _update_lock:
            self.send_json({'ok': True, 'state': dict(_update_state)})

    def handle_update_apply(self):
        """POST /api/update/apply：应用已下载校验的补丁并自动重启。

        流程：解压到 runtime/updates/apply_* → 启动外部 update_restart.ps1（等本进程退出）→
        写 update_restart.flag → desktop.py 关闭窗口并退出 → helper 运行 apply-update.ps1 → 重新打开生成器。
        """
        if update_core is None:
            self.send_json({'ok': False, 'detail': '更新器未安装'}, 400)
            return
        with _update_lock:
            st = dict(_update_state)
        if st.get('status') == 'applying':
            self.send_json({'ok': True, 'applying': True, 'detail': '正在应用更新并重启…'})
            return
        if st.get('status') != 'done' or not st.get('path'):
            self.send_json({'ok': False, 'detail': '还没有下载好的更新包，请先下载补丁'}, 400)
            return
        if st.get('asset') != 'patch':
            self.send_json({'ok': False, 'detail': '完整安装包需要手动运行安装程序；请下载补丁来自动更新'}, 400)
            return
        test_mode = bool(os.environ.get('LECTURE_UPDATE_TEST_APPLY'))
        if not os.environ.get('LECTURE_DESKTOP') and not test_mode:
            self.send_json({'ok': False, 'detail': '当前不是桌面窗口启动，无法自动重启；请手动解压补丁运行 apply-update.bat'}, 400)
            return
        upd_dir = _update_dir()
        try:
            zpath = Path(st['path']).resolve()
            upd_resolved = upd_dir.resolve()
            if zpath.parent != upd_resolved or not zpath.is_file():
                raise ValueError('更新包路径不在 runtime/updates 或文件不存在')
            staging = upd_dir / ('apply_' + time.strftime('%Y%m%d-%H%M%S') + '_' + uuid.uuid4().hex[:6])
            staging.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(zpath) as z:
                for info in z.infolist():
                    if info.is_dir():
                        continue
                    target = (staging / info.filename).resolve()
                    try:
                        target.relative_to(staging.resolve())
                    except Exception:
                        raise ValueError('更新包里有不安全路径')
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with z.open(info) as src, open(target, 'wb') as dst:
                        shutil.copyfileobj(src, dst)
            root = None
            for cand in [staging] + [p for p in staging.rglob('*') if p.is_dir()]:
                if (cand / 'apply-update.ps1').is_file() and (cand / 'manifest.json').is_file() and (cand / 'payload').is_dir():
                    root = cand
                    break
            if root is None:
                raise ValueError('更新包里缺少 apply-update.ps1 / manifest.json / payload')
            if test_mode:
                _set_update_state(status='done', staging=str(root), test_applied=True)
                self.send_json({'ok': True, 'test_mode': True, 'staging': str(root), 'detail': '测试模式：已解压并校验补丁结构，未执行重启'})
                return
            helper = HERE / 'update_restart.ps1'
            if not helper.is_file():
                raise ValueError('缺少自动重启脚本 update_restart.ps1')
            log_path = upd_dir / 'apply.log'
            try:
                if log_path.exists():
                    log_path.unlink()
            except Exception:
                pass
            ps_exe = os.path.join(os.environ.get('SystemRoot', r'C:\Windows'), 'System32', 'WindowsPowerShell', 'v1.0', 'powershell.exe')
            if not os.path.isfile(ps_exe):
                ps_exe = shutil.which('powershell.exe') or 'powershell.exe'
            args = [ps_exe, '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', str(helper),
                    '-ParentPid', str(os.getpid()), '-ApplyDir', str(root), '-InstallDir', str(PROJECT_ROOT),
                    '-LogPath', str(log_path), '-FlagPath', str(_update_dir() / 'update_restart.flag')]
            # 注意：不要同时加 DETACHED_PROCESS + CREATE_NO_WINDOW —— 实测 PowerShell 会以 0 立即退出、根本不执行脚本。
            flags = getattr(subprocess, 'CREATE_NO_WINDOW', 0)
            subprocess.Popen(args, cwd=str(root), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, creationflags=flags, close_fds=True)
            _set_update_state(status='applying')
            self.send_json({'ok': True, 'applying': True, 'detail': '正在应用更新并重启…'})
            flag_path = upd_dir / 'update_restart.flag'
            flag_data = {'pid': os.getpid(), 'staging': str(root), 'time': time.time()}
            def _write_flag():
                try:
                    flag_path.write_text(json.dumps(flag_data), encoding='utf-8')
                except Exception:
                    pass
            threading.Timer(0.45, _write_flag).start()
        except Exception as e:
            self.send_json({'ok': False, 'detail': '准备更新失败：' + str(e)[:200]}, 500)

    def handle_open_folder(self):
        try:
            n = int(self.headers.get('Content-Length', '0') or 0)
            data = json.loads((self.rfile.read(n) if n > 0 else b'{}').decode('utf-8') or '{}')
            tid = str(data.get('task_id') or '').strip()
            rel = str(data.get('file') or '').strip()
            if not re.fullmatch(r'[a-f0-9]{8,32}', tid):
                self.send_json({'ok': False, 'detail': '任务号不对'}, 400)
                return
            tdir = (TASKS / tid).resolve()
            if not tdir.is_dir():
                self.send_json({'ok': False, 'detail': '任务目录不存在（可能已被清理）'}, 404)
                return
            target = tdir
            if rel:
                cand = (tdir / rel).resolve()
                if str(cand).startswith(str(tdir) + os.sep) and cand.exists():
                    target = cand
            if target.is_dir():
                subprocess.Popen(['explorer.exe', str(target)])
            else:
                subprocess.Popen('explorer.exe /select,"%s"' % str(target))
            self.send_json({'ok': True})
        except Exception as e:
            traceback.print_exc()
            try:
                self.send_json({'ok': False, 'detail': '打不开文件夹：%s' % e}, 500)
            except Exception:
                pass

    def handle_tasks_cleanup(self):
        try:
            n = int(self.headers.get('Content-Length', '0') or 0)
            data = json.loads((self.rfile.read(n) if n > 0 else b'{}').decode('utf-8') or '{}')
            res = cleanup_tasks(data.get('keep') or 3)
            self.send_json(res)
        except Exception as e:
            traceback.print_exc()
            try:
                self.send_json({'ok': False, 'detail': '清理失败：%s' % e}, 500)
            except Exception:
                pass

    def handle_tasks_delete(self):
        try:
            n = int(self.headers.get('Content-Length', '0') or 0)
            data = json.loads((self.rfile.read(n) if n > 0 else b'{}').decode('utf-8') or '{}')
            ids = data.get('ids')
            res = delete_tasks_by_ids(ids)
            self.send_json(res, 200 if res.get('ok') else 400)
        except Exception as e:
            traceback.print_exc()
            try:
                self.send_json({'ok': False, 'detail': '删除失败：%s' % e}, 500)
            except Exception:
                pass

    def handle_generate(self):
        try:
            ctype = self.headers.get('Content-Type', '')
            if not ctype.startswith('multipart/form-data') or 'boundary=' not in ctype:
                self.send_json({'ok': False, 'detail': 'Content-Type 必须是 multipart/form-data'}, 400)
                return
            boundary = ctype.split('boundary=', 1)[1].strip().strip('"').encode()
            length = int(self.headers.get('Content-Length', '0') or 0)
            if length <= 0 or length > MAX_UPLOAD:
                self.send_json({'ok': False, 'detail': '文件为空或太大（上限 200MB）'}, 400)
                return
            raw = self.rfile.read(length)
            form = self.parse_multipart(raw, boundary)

            mode = (form.get('mode') or '').strip().lower()
            if mode not in ('', 'courseware', 'topic'):
                self.send_json({'ok': False, 'detail': '不认识的模式：%s' % mode}, 400)
                return
            mode = 'topic' if mode == 'topic' else 'courseware'
            file_data = form['file_data']
            topic = (form.get('topic') or '').strip()[:2000]
            filename = form['filename'] or 'courseware.pdf'
            # 页面不再让用户选科目：没传 / 不认识的值一律当 auto，由 agent 自己判断
            course = form['course'] if form['course'] in COURSES else 'auto'
            formats = form['formats'] or ['docx']
            formats = [f for f in formats if f in ('docx', 'pdf')] or ['docx']
            stage = form.get('stage', '').strip()
            if stage not in ('', '小学', '初中', '高中', '本科', '硕士', '博士'):
                self.send_json({'ok': False, 'detail': '学段选项不合法'}, 400)
                return
            difficulty = form.get('difficulty', '').strip()
            if difficulty not in ('', '入门', '标准', '提高'):
                self.send_json({'ok': False, 'detail': '难度选项不合法'}, 400)
                return
            prefs = form.get('prefs', '').strip()[:2000]
            extra_materials = form.get('materials') or []
            if len(extra_materials) > MAX_MATERIALS:
                self.send_json({'ok': False, 'detail': '补充材料最多 %d 份' % MAX_MATERIALS}, 400)
                return
            for m in extra_materials:
                msuf = Path(m.get('filename') or '').suffix.lower()
                if not m.get('data') or msuf not in MATERIAL_SUFFIXES:
                    self.send_json({'ok': False, 'detail': '补充材料格式不支持或为空：%s（支持 PDF/PPTX/DOCX/TXT/MD/图片）' % (m.get('filename') or '')}, 400)
                    return
            if mode == 'topic':
                if not topic:
                    self.send_json({'ok': False, 'detail': '还没写想学什么', 'hint': '写一句想学的知识点就行，比如「小学鸡兔同笼」。'}, 400)
                    return
            else:
                if not file_data:
                    self.send_json({'ok': False, 'detail': '未收到文件'}, 400)
                    return
                suffix = Path(filename).suffix.lower()
                if suffix not in ALLOWED_SUFFIXES:
                    self.send_json({'ok': False, 'detail': '只支持 .pdf / .pptx 课件（收到 %s）' % (suffix or '无后缀')}, 400)
                    return

            st = load_settings()
            if st.get('provider') not in available_providers():
                self.send_json({'ok': False, 'code': 'PROVIDER_UNAVAILABLE',
                                'detail': provider_available_error(st.get('provider') or ''),
                                'hint': '到右上角「⚙ 模型设置」里换一个可用接入。'}, 400)
                return
            if not st.get('active'):
                self.send_json({'ok': False, 'code': 'NOT_ACTIVE', 'detail': '还没启用模型',
                                'hint': '点右上角「⚙ 模型设置」→ 第 1 步选好接入，点「下一步」→ 选一个模型点「测试并使用」。'}, 400)
                return
            if st.get('provider') == 'custom' and not ((st.get('custom_base_url') or '').strip() and (st.get('custom_api_key') or '').strip()):
                self.send_json({'ok': False, 'code': 'NO_CUSTOM', 'detail': '自定义 API 还没配好（缺 Base URL 或 Key）。',
                                'hint': '点右上角「⚙ 模型设置」→ 第 1 步把接入填好再试。'}, 400)
                return
            if st.get('provider') == 'api_key' and not st.get('api_key'):
                self.send_json({'ok': False, 'code': 'NO_KEY', 'detail': '当前设置是 DeepSeek API Key 接入，但还没填 Key。',
                                'hint': '点右上角「⚙ 模型设置」→ 第 1 步填 Key。'}, 400)
                return
            if st.get('provider') == 'workbuddy':
                if not workbuddy_status().get('logged_in'):
                    self.send_json({'ok': False, 'code': 'WB_NOT_LOGGED_IN', 'detail': '当前设置是 WorkBuddy 接入，但还没登录。',
                                    'hint': '点右上角「⚙ 模型设置」→ 第 1 步登录 WorkBuddy。'}, 400)
                    return

            if mode == 'topic':
                # 无课件没有上传文件名：用描述前 20 个字起一个能认出来的文件名
                raw_stem = re.sub(r'[\\/:*?"<>|\r\n\t]+', ' ', topic)
                raw_stem = re.sub(r'\s+', ' ', raw_stem).strip(' .，。；;、:：')
                if not raw_stem:
                    raw_stem = '无课件讲义'
                raw_stem = raw_stem[:20].rstrip(' .，。；;、:：')
                out_name_stem = raw_stem if raw_stem.endswith('讲义') else raw_stem + '讲义'
            else:
                # 输出命名规则（彬 2026-12-16 定）：上传文件名（去掉格式后缀）+ 讲义 + 输出格式后缀。
                # 例：Lecture3-FormattedIO.pdf → Lecture3-FormattedIO讲义.docx / .pdf
                # 名字本身已经以「讲义」结尾的不重复加。
                stem_src = Path(filename).stem.strip() or '讲义'
                out_name_stem = stem_src if stem_src.endswith('讲义') else stem_src + '讲义'

            task_id = uuid.uuid4().hex[:12]
            tdir = TASKS / task_id
            (tdir / 'input').mkdir(parents=True, exist_ok=True)
            if mode == 'courseware':
                (tdir / 'input' / filename).write_bytes(file_data)
            mat_names = []
            if extra_materials:
                matdir = tdir / 'materials'
                matdir.mkdir(parents=True, exist_ok=True)
                used = set()
                for m in extra_materials:
                    base = Path(m['filename']).name.strip() or 'material'
                    stem0, suf0 = Path(base).stem, Path(base).suffix
                    cand = base
                    k = 2
                    while cand in used:
                        cand = '%s-%d%s' % (stem0, k, suf0)
                        k += 1
                    used.add(cand)
                    (matdir / cand).write_bytes(m['data'])
                    mat_names.append(cand)
            meta = {
                'id': task_id,
                'created': now_iso(),
                'mode': mode,
                'course': course if mode == 'courseware' else 'auto',
                'formats': formats,
                'filename': filename if mode == 'courseware' else topic[:120],
                'stem': out_name_stem,
                'status': 'starting',
            }
            if mode == 'topic':
                meta['topic'] = topic
            else:
                meta['size'] = len(file_data)
            if stage:
                meta['stage'] = stage
            if difficulty:
                meta['difficulty'] = difficulty
            if prefs:
                meta['preferences'] = prefs
            if mat_names:
                meta['materials'] = mat_names
            write_json(tdir / 'task.json', meta)
            write_json(tdir / 'progress.json', {
                'status': 'running', 'stage': 1, 'done': 0,
                'stage_name': KX_STAGES[0][1] if mode == 'topic' else STAGES[0][1],
                'pages_done': 0, 'pages_total': 0, 'message': '任务已提交，正在启动…',
                'error': '', 'files': [], 'updated': now_iso(),
            })

            threading.Thread(target=run_task, args=(task_id,), daemon=True).start()
            self.send_json({'ok': True, 'task_id': task_id})
        except Exception:
            traceback.print_exc()
            try:
                self.send_json({'ok': False, 'detail': '提交失败：' + traceback.format_exc(limit=3)}, 500)
            except Exception:
                pass

    def log_message(self, fmt, *args):
        sys.stderr.write('[http] %s\n' % (fmt % args))


if __name__ == '__main__':
    os.chdir(HERE)
    TASKS.mkdir(parents=True, exist_ok=True)
    host, port = '127.0.0.1', int(os.environ.get('LECTURE_PORT', '8765'))
    server = http.server.ThreadingHTTPServer((host, port), Handler)
    print('Server running at http://%s:%d (python=%s)' % (host, port, PY), flush=True)
    print('  skill_root=%s' % SKILL_ROOT, flush=True)
    print('  tasks=%s' % TASKS, flush=True)
    server.serve_forever()
