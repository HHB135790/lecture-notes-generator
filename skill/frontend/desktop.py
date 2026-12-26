#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""讲义生成器 · 桌面版入口（pywebview 外壳）。

双击运行：起本地 server（默认挑一个空闲端口）→ 弹出一个独立窗口显示页面
→ 关窗口时本地服务跟着停。开发与打包（PyInstaller）都走这一个入口。

用法：
    python desktop.py                 # 开窗口
    python desktop.py --port 8765     # 指定端口
    python desktop.py --check         # 只起服务自检，不弹窗
    python desktop.py --autoclose 3   # 测试用：3 秒后自动关窗
"""

import argparse
import json
import os
import socket
import sys
import threading
import time
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent          # skill/frontend
PROJECT_ROOT = HERE.parent.parent                # lecture-frontend

# 打包成 --windowed 后，从桌面双击时 sys.stdout / sys.stderr 是 None：
# 任何 print 都会抛 AttributeError 把程序打崩（且没有控制台可看）。
# 所以所有输出都走 _log()：写 runtime/desktop.log，并只在有 stdout 时才 print。
_LOG = None


def _log(msg):
    try:
        if _LOG is not None:
            _LOG.write(time.strftime('%Y-%m-%d %H:%M:%S ') + str(msg) + '\n')
            _LOG.flush()
    except Exception:
        pass
    try:
        if sys.stdout is not None:
            print(msg, flush=True)
    except Exception:
        pass


def _add_paths():
    pydeps = PROJECT_ROOT / 'runtime' / 'pydeps'
    if pydeps.exists() and str(pydeps) not in sys.path:
        sys.path.append(str(pydeps))
    if str(HERE) not in sys.path:
        sys.path.insert(0, str(HERE))


def _free_port():
    s = socket.socket()
    s.bind(('127.0.0.1', 0))
    p = s.getsockname()[1]
    s.close()
    return p


def _port_available(p, host='127.0.0.1'):
    """端口是否空闲。通知权限和 localStorage 都按 http://host:port 隔离，
    默认端口固定才能让「首次启动问一次通知权限」和上次任务记录跨启动保留。"""
    s = socket.socket()
    try:
        s.bind((host, int(p)))
        return True
    except OSError:
        return False
    finally:
        try:
            s.close()
        except Exception:
            pass


def _find_edge():
    cands = [
        r'C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe',
        r'C:\Program Files\Microsoft\Edge\Application\msedge.exe',
    ]
    for c in cands:
        if Path(c).exists():
            return c
    return ''


class DesktopNotifier:
    """Windows 原生托盘气泡通知（Shell_NotifyIconW）。

    不依赖浏览器 Notification 权限，也不依赖页面的 host/port，换电脑、换端口都照用。
    应用窗口在前台时不弹（用户正看着结果区，不重复打扰）；系统关了通知则自然不显示。
    """

    def __init__(self):
        self.ok = False
        self._nid = None
        self._hwnd = None
        self._wndproc = None
        self._shell = None
        if sys.platform != 'win32':
            return
        try:
            import ctypes
            from ctypes import wintypes
            user32 = ctypes.windll.user32
            kernel32 = ctypes.windll.kernel32
            shell32 = ctypes.windll.shell32
            LR = ctypes.c_longlong if ctypes.sizeof(ctypes.c_void_p) == 8 else ctypes.c_long
            WNDPROC = ctypes.WINFUNCTYPE(LR, wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM)
            user32.DefWindowProcW.restype = LR
            user32.DefWindowProcW.argtypes = [wintypes.HWND, wintypes.UINT, wintypes.WPARAM, wintypes.LPARAM]

            class WNDCLASSW(ctypes.Structure):
                _fields_ = [('style', wintypes.UINT), ('lpfnWndProc', WNDPROC),
                            ('cbClsExtra', ctypes.c_int), ('cbWndExtra', ctypes.c_int),
                            ('hInstance', wintypes.HINSTANCE), ('hIcon', wintypes.HICON),
                            ('hCursor', wintypes.HANDLE), ('hbrBackground', wintypes.HBRUSH),
                            ('lpszMenuName', wintypes.LPCWSTR), ('lpszClassName', wintypes.LPCWSTR)]

            class GUID(ctypes.Structure):
                _fields_ = [('Data1', wintypes.DWORD), ('Data2', wintypes.WORD),
                            ('Data3', wintypes.WORD), ('Data4', ctypes.c_ubyte * 8)]

            class NOTIFYICONDATAW(ctypes.Structure):
                _fields_ = [('cbSize', wintypes.DWORD), ('hWnd', wintypes.HWND),
                            ('uID', wintypes.UINT), ('uFlags', wintypes.UINT),
                            ('uCallbackMessage', wintypes.UINT), ('hIcon', wintypes.HICON),
                            ('szTip', wintypes.WCHAR * 128), ('dwState', wintypes.DWORD),
                            ('dwStateMask', wintypes.DWORD), ('szInfo', wintypes.WCHAR * 256),
                            ('uVersion', wintypes.UINT), ('szInfoTitle', wintypes.WCHAR * 64),
                            ('dwInfoFlags', wintypes.DWORD), ('guidItem', GUID),
                            ('hBalloonIcon', wintypes.HICON)]

            self._WNDPROC = WNDPROC
            self._NOTIFYICONDATAW = NOTIFYICONDATAW
            self._shell = shell32
            self._user32 = user32
            self._wndproc = WNDPROC(lambda h, w, l, p: user32.DefWindowProcW(h, w, l, p))
            hinst = kernel32.GetModuleHandleW(None)
            wc = WNDCLASSW()
            wc.lpfnWndProc = self._wndproc
            wc.hInstance = hinst
            wc.lpszClassName = 'LectureNotesNotifyClass'
            try:
                user32.RegisterClassW(ctypes.byref(wc))
            except Exception:
                pass
            user32.CreateWindowExW.restype = wintypes.HWND
            user32.CreateWindowExW.argtypes = [wintypes.DWORD, wintypes.LPCWSTR, wintypes.LPCWSTR,
                                               wintypes.DWORD, ctypes.c_int, ctypes.c_int, ctypes.c_int, ctypes.c_int,
                                               wintypes.HWND, wintypes.HMENU, wintypes.HINSTANCE, wintypes.LPVOID]
            # HWND_MESSAGE = -3；不显示任何窗口，只为了挂图标
            self._hwnd = user32.CreateWindowExW(0, 'LectureNotesNotifyClass', 'LectureNotesNotify',
                                                0, 0, 0, 0, 0, wintypes.HWND(-3), None, hinst, None)
            if not self._hwnd:
                return
            user32.LoadIconW.restype = wintypes.HANDLE
            icon = user32.LoadIconW(None, ctypes.c_void_p(32512))
            nid = NOTIFYICONDATAW()
            nid.cbSize = ctypes.sizeof(NOTIFYICONDATAW)
            nid.hWnd = self._hwnd
            nid.uID = 1
            nid.uFlags = 0x1 | 0x2 | 0x4  # NIF_MESSAGE | NIF_ICON | NIF_TIP
            nid.uCallbackMessage = 0x0400 + 1
            nid.hIcon = icon
            nid.szTip = '讲义生成器'
            shell32.Shell_NotifyIconW.argtypes = [wintypes.DWORD, ctypes.POINTER(NOTIFYICONDATAW)]
            shell32.Shell_NotifyIconW.restype = wintypes.BOOL
            self._nid = nid
            if not shell32.Shell_NotifyIconW(0, ctypes.byref(nid)):
                return
            self.ok = True
        except Exception:
            self.ok = False

    def _app_in_front(self):
        try:
            import ctypes
            h = self._user32.GetForegroundWindow()
            buf = ctypes.create_unicode_buffer(512)
            self._user32.GetWindowTextW(h, buf, 512)
            return '讲义生成器' in buf.value
        except Exception:
            return False

    def notify(self, title, body):
        if not self.ok:
            return False
        try:
            if self._app_in_front():
                return False
            nid = self._nid
            nid.uFlags = 0x10  # NIF_INFO
            nid.uVersion = 0
            nid.szInfoTitle = str(title or '讲义生成器')[:63]
            nid.szInfo = str(body or '')[:255]
            nid.dwInfoFlags = 0x1  # NIIF_INFO
            rc = self._shell.Shell_NotifyIconW(1, __import__('ctypes').byref(nid))
            return bool(rc)
        except Exception:
            return False

    def close(self):
        try:
            if self.ok and self._nid is not None:
                self._shell.Shell_NotifyIconW(2, __import__('ctypes').byref(self._nid))
        except Exception:
            pass
        self.ok = False


def _runtime_dir():
    env = os.environ.get('LECTURE_RUNTIME_DIR')
    if env:
        return env
    if getattr(sys, 'frozen', False):
        cands = [
            Path(os.environ.get('LOCALAPPDATA') or str(Path.home())) / 'LectureNotes' / 'runtime',
            Path.home() / 'LectureNotes' / 'runtime',
            Path(sys.executable).resolve().parent / 'runtime',
        ]
        for c in cands:
            try:
                c.mkdir(parents=True, exist_ok=True)
                t = c / '.write-test'
                t.write_text('ok', encoding='utf-8')
                t.unlink()
                return str(c)
            except Exception:
                continue
        return str(cands[-1])
    return str(PROJECT_ROOT / 'runtime')



def _existing_instance(rt):
    """如果已经有一个实例在跑（runtime/instance.json 记录的端口健康检查通过），返回它的端口。"""
    try:
        lf = Path(rt) / 'instance.json'
        if not lf.exists():
            return None
        d = json.loads(lf.read_text(encoding='utf-8') or '{}')
        port = int(d.get('port') or 0)
        if not port:
            return None
        with urllib.request.urlopen('http://127.0.0.1:%d/api/health' % port, timeout=1.5) as r:
            if r.status == 200:
                return port
    except Exception:
        return None
    return None


def _release_lock(rt, port):
    try:
        lf = Path(rt) / 'instance.json'
        if lf.exists():
            d = json.loads(lf.read_text(encoding='utf-8') or '{}')
            if int(d.get('port') or 0) == int(port):
                lf.unlink()
    except Exception:
        pass


def _focus_existing_window():
    """把已有的「讲义生成器」窗口提到前面（再次双击快捷方式时用）。"""
    try:
        import ctypes
        u = ctypes.windll.user32
        u.FindWindowW.restype = ctypes.c_void_p
        h = u.FindWindowW(None, '讲义生成器')
        if h:
            u.ShowWindow(ctypes.c_void_p(h), 9)   # SW_RESTORE
            u.SetForegroundWindow(ctypes.c_void_p(h))
            return True
    except Exception:
        pass
    return False



def _msgbox(text, title='讲义生成器', icon=0x10):
    """启动失败时弹一个 Windows 消息框——不然用户看到的就是「点了没反应」。"""
    try:
        import ctypes
        ctypes.windll.user32.MessageBoxW(None, str(text), title, icon)
    except Exception:
        pass

def main():
    global _LOG
    no_console = sys.stdout is None
    if sys.stdout is None:
        sys.stdout = open(os.devnull, 'w', encoding='utf-8')
    if sys.stderr is None:
        sys.stderr = open(os.devnull, 'w', encoding='utf-8')
    ap = argparse.ArgumentParser()
    ap.add_argument('--check', action='store_true', help='只起服务自检后退出（不弹窗）')
    ap.add_argument('--port', type=int, default=0)
    ap.add_argument('--autoclose', type=float, default=0, help='测试用：N 秒后自动关窗')
    args = ap.parse_args()

    _add_paths()
    if not getattr(sys, 'frozen', False):
        # 便携版：skill 脚本的解释器就用当前跑 desktop.py 的这个 python
        os.environ['LECTURE_PYTHON'] = sys.executable
    port = args.port or (8765 if _port_available(8765) else _free_port())
    os.environ['LECTURE_PORT'] = str(port)
    os.environ['LECTURE_DESKTOP'] = '1'
    os.environ.setdefault('LECTURE_RUNTIME_DIR', _runtime_dir())
    rt = Path(os.environ['LECTURE_RUNTIME_DIR'])
    rt.mkdir(parents=True, exist_ok=True)
    try:
        _LOG = open(rt / 'desktop.log', 'a', encoding='utf-8')
    except Exception:
        _LOG = None
    if no_console:
        # 无控制台时把 server.py 的访问日志也写进文件，方便排查页面加载问题
        try:
            sf = open(rt / 'server.log', 'a', encoding='utf-8', buffering=1)
            sys.stdout = sf
            sys.stderr = sf
        except Exception:
            pass
    _log('--- desktop start (frozen=%s) pid=%s' % (getattr(sys, 'frozen', False), os.getpid()))
    # 版本升级后的旧资源清理：只清 runtime/updates 旧下载/解压临时目录与多余旧备份，不碰用户数据
    try:
        _skill_dir = str(HERE.parent)
        if _skill_dir not in sys.path:
            sys.path.insert(0, _skill_dir)
        from updater import core as _updater_core
        _clean = _updater_core.cleanup_old_artifacts(rt)
        if _clean.get('removed'):
            _log('已清理上一版遗留的更新资源：%s' % '、'.join(_clean['removed'][:10]))
    except Exception:
        pass
    try:
        keys = ('PATH', 'PATHEXT', 'TEMP', 'TMP', 'USERPROFILE', 'LOCALAPPDATA', 'APPDATA', 'SystemRoot', 'ComSpec',
                'PROGRAMFILES', 'PROGRAMFILES(X86)', 'PROCESSOR_ARCHITECTURE', 'PYTHONIOENCODING', 'PYTHONPATH', 'PYTHONHOME')
        lines = ['%s=%s' % (k, os.environ.get(k, '')) for k in keys]
        lines += ['%s=%s' % (k, v) for k, v in sorted(os.environ.items()) if k.startswith('_PYI') or k.startswith('PYINSTALLER')]
        (rt / 'desktop.env.txt').write_text('\n'.join(lines), encoding='utf-8')
    except Exception:
        pass

    # 单实例：已经有一个在跑时，不再起第二个（否则新 Edge 进程会立刻把命令转交给旧实例并退出，
    # 这边的 proc.wait() 会误以为窗口关了 → 把服务停掉 → 新窗口变成「127.0.0.1 拒绝连接」）。
    if not args.check:
        alive = _existing_instance(rt)
        if alive:
            _log('已有实例在运行（端口 %s），只把已有窗口提到前面。' % alive)
            _focus_existing_window()
            return 0

    import http.server
    import server as srv
    if getattr(sys, 'frozen', False):
        # PyInstaller 打包后：skill 资料在 _MEIPASS/app 下，运行时目录放用户本机
        app_dir = Path(getattr(sys, '_MEIPASS', '')) / 'app'
        if app_dir.is_dir():
            srv.HERE = app_dir / 'frontend'
            srv.SKILL_ROOT = app_dir
            srv.ASSETS = app_dir / 'assets'
            srv.PATCH = srv.HERE / 'headless.patch.yml'
    srv.RUNTIME = Path(os.environ['LECTURE_RUNTIME_DIR'])
    srv.TASKS = srv.RUNTIME / 'tasks'
    srv.SETTINGS_FILE = srv.RUNTIME / 'settings.json'
    srv.CONNECTION_TESTS_FILE = srv.RUNTIME / 'connection_tests.json'
    srv.WORKBUDDY_AUTH_FILE = srv.RUNTIME / 'workbuddy_auth.json'
    srv.TASKS.mkdir(parents=True, exist_ok=True)
    notifier = None
    if not args.check and not args.autoclose:
        try:
            notifier = DesktopNotifier()
            if notifier.ok:
                srv.DESKTOP_NOTIFY = notifier.notify
                srv.NATIVE_NOTIFY_ACTIVE = True
                _log('Windows 原生通知已就绪（不需要浏览器授权，不依赖端口）')
        except Exception:
            notifier = None
    httpd = http.server.ThreadingHTTPServer(('127.0.0.1', port), srv.Handler)
    th = threading.Thread(target=httpd.serve_forever, daemon=True)
    th.start()
    lock_file = rt / 'instance.json'
    try:
        lock_file.write_text(json.dumps({'pid': os.getpid(), 'port': port}), encoding='utf-8')
    except Exception:
        pass

    url = 'http://127.0.0.1:%d/' % port
    ok = False
    for _ in range(60):
        try:
            with urllib.request.urlopen(url + 'api/health', timeout=2) as r:
                if r.status == 200:
                    ok = True
                    break
        except Exception:
            time.sleep(0.25)
    if not ok:
        _log('ERROR: 本地服务没起来（%s）' % url)
        if not args.check and not args.autoclose:
            _msgbox('讲义生成器启动失败：本地服务没起来。\n\n请把下面这个日志文件发给开发者：\n%s\n\n（通常是因为安装目录被安全软件拦了，或端口被占用）' % (rt / 'desktop.log'))
        httpd.shutdown()
        return 1
    _log('讲义生成器服务已就绪：%s  (runtime=%s)' % (url, os.environ['LECTURE_RUNTIME_DIR']))

    if args.check:
        _log('self-check OK')
        httpd.shutdown()
        return 0

    import subprocess
    edge = _find_edge()
    if not edge:
        _log('ERROR: 找不到 Microsoft Edge —— 请先装 Edge，或直接用浏览器打开 %s' % url)
        if not args.check and not args.autoclose:
            _msgbox('讲义生成器需要 Microsoft Edge 才能显示窗口，但这台电脑上没找到它。\n\n请先安装 Edge（Windows 一般自带），然后再打开讲义生成器。\n\n也可以手动用浏览器打开：%s' % url)
        _release_lock(rt, port)
        httpd.shutdown()
        return 2
    profile = Path(os.environ['LECTURE_RUNTIME_DIR']) / 'edge-app-profile'
    profile.mkdir(parents=True, exist_ok=True)
    cmd = [edge, '--app=' + url, '--window-size=1020,880', '--user-data-dir=' + str(profile),
           '--no-first-run', '--no-default-browser-check']
    _log('正在打开窗口（Edge app 模式）… %s' % edge)
    # CREATE_NO_WINDOW：确保不会附带任何控制台窗口（之前调试加的 --enable-logging 会让 Edge 开一个黑窗口）
    proc = subprocess.Popen(cmd, creationflags=0x08000000)
    # 应用内「立即更新并重启」：后端写入 update_restart.flag 后，关闭本窗口（正常退出流程 → 停服务 → 交给外部 helper 应用补丁并重新启动）
    restart_flag = rt / 'update_restart.flag'
    _watcher_started_at = time.time()

    def _watch_update_restart():
        while proc.poll() is None:
            try:
                if restart_flag.exists():
                    # 新启动的窗口若看到上一轮遗留的 flag（mtime 早于本进程启动），只清理、不关自己
                    try:
                        if restart_flag.stat().st_mtime < _watcher_started_at - 1.0:
                            restart_flag.unlink()
                            continue
                    except Exception:
                        pass
                    try:
                        restart_flag.unlink()
                    except Exception:
                        pass
                    _log('收到应用内更新重启请求，关闭窗口以应用补丁…')
                    try:
                        proc.terminate()
                    except Exception:
                        pass
                    return
            except Exception:
                pass
            time.sleep(0.3)

    if not args.autoclose:
        threading.Thread(target=_watch_update_restart, daemon=True).start()
    if args.autoclose and args.autoclose > 0:
        def _close():
            try:
                proc.terminate()
            except Exception:
                pass
        threading.Timer(args.autoclose, _close).start()
    try:
        rc = proc.wait()
    finally:
        try:
            if notifier:
                notifier.close()
        except Exception:
            pass
        _release_lock(rt, port)
        httpd.shutdown()
        _log('窗口已关闭（rc=%s），本地服务停止。' % rc)
    return rc


if __name__ == '__main__':
    try:
        sys.exit(main())
    except SystemExit:
        raise
    except Exception:
        import traceback as _tb
        try:
            if _LOG is not None:
                _LOG.write('\nFATAL\n' + _tb.format_exc() + '\n')
                _LOG.flush()
            else:
                p = Path(_runtime_dir()) / 'desktop.log'
                with open(p, 'a', encoding='utf-8') as f:
                    f.write('\nFATAL\n' + _tb.format_exc() + '\n')
        except Exception:
            pass
        if '--check' not in sys.argv and '--autoclose' not in sys.argv:
            _msgbox('讲义生成器启动出错了。\n\n错误已经记在日志里：\n%s\n\n把这段发给开发者就能查。' % (_tb.exc_info if False else 'runtime\\desktop.log（FATAL 那一段）'))
        sys.exit(1)
