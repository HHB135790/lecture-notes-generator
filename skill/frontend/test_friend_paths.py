# -*- coding: utf-8 -*-
"""任务书 06/08/10 离线单测：路径解耦 + 接入可用性 + node 解析 + 自动探测 DSH / WorkBuddy。

不调模型、不联网、不启动应用：只导入 server 模块，检查路径解析顺序与可用性判断。
跑法：
    "C:/Users/<user>/LectureNotes/python/python.exe" skill/frontend/test_friend_paths.py
"""
import importlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

ENV_KEYS = ('LECTURE_RUNTIME_DIR', 'LECTURE_PYTHON', 'DSH_CLI', 'WORKBUDDY_ROOT',
            'LECTURE_NODE', 'LECTURE_ELECTRON', 'LECTURE_WORKBUDDY_NODE', 'LECTURE_WORKBUDDY_CLI',
            'LECTURE_AUTO_DETECT')


def load_server(env=None, runtime=None):
    """按给定环境重新导入 server（模块级会读 env 与 runtime/local_tools.json）。"""
    for k in ENV_KEYS:
        os.environ.pop(k, None)
    # 默认关掉自动探测：单测里模拟「朋友机什么都没装」；
    # 要验证自动探测的用例自己传 LECTURE_AUTO_DETECT=1。
    os.environ["LECTURE_AUTO_DETECT"] = "0"
    if runtime:
        os.environ['LECTURE_RUNTIME_DIR'] = str(runtime)
    for k, v in (env or {}).items():
        os.environ[k] = str(v)
    sys.modules.pop('server', None)
    return importlib.import_module('server')


def write_local_tools(runtime, obj=None, raw=None):
    p = os.path.join(str(runtime), 'local_tools.json')
    text = raw if raw is not None else json.dumps(obj or {}, ensure_ascii=False, indent=2)
    with io.open(p, 'w', encoding='utf-8') as f:
        f.write(text)
    return p


def touch(path, text='# fake'):
    with io.open(path, 'w', encoding='utf-8') as f:
        f.write(text)
    return path


def meta(**kw):
    m = {'filename': 'a.pdf', 'course': 'auto', 'formats': ['docx']}
    m.update(kw)
    return m


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='friendpaths_')
        self.runtime = os.path.join(self.tmp, 'runtime')
        os.makedirs(self.runtime)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)
        for k in ENV_KEYS:
            os.environ.pop(k, None)


class TestPathResolution(Base):
    def test_py_env_wins(self):
        fake = touch(os.path.join(self.tmp, 'py.exe'))
        s = load_server({'LECTURE_PYTHON': fake}, runtime=self.runtime)
        self.assertEqual(s.PY, fake)

    def test_py_bundled_used_when_exists(self):
        fake = touch(os.path.join(self.tmp, 'bundled.exe'))
        s = load_server(runtime=self.runtime)
        s._BUNDLED_PY = type(s._BUNDLED_PY)(fake)
        self.assertEqual(s._resolve_py(), fake)

    def test_py_falls_back_to_sys_executable(self):
        s = load_server(runtime=self.runtime)
        s._BUNDLED_PY = type(s._BUNDLED_PY)(os.path.join(self.tmp, 'nope.exe'))
        self.assertEqual(s._resolve_py(), sys.executable)

    def test_no_hardcoded_machine_paths_in_source(self):
        for name in ('server.py', 'index.html'):
            p = os.path.join(HERE, name)
            with io.open(p, encoding='utf-8') as f:
                src = f.read()
            for bad in ('C:\\Users\\<user>', 'E:\\deepseek', 'E:\\workbody'):
                self.assertNotIn(bad, src, '%s 里还有硬编码路径 %s' % (name, bad))

    def test_env_overrides_local_tools(self):
        dsh_file = touch(os.path.join(self.tmp, 'dsh.cmd'))
        write_local_tools(self.runtime, {'dsh_cli': os.path.join(self.tmp, 'from_json.cmd')})
        s = load_server({'DSH_CLI': dsh_file}, runtime=self.runtime)
        self.assertEqual(str(s.DSH_CMD), dsh_file)
        self.assertTrue(s.dsh_available())

    def test_bad_local_tools_json_does_not_crash(self):
        write_local_tools(self.runtime, raw='{ this is not json ')
        s = load_server(runtime=self.runtime)
        self.assertIsNone(s.DSH_CMD)
        self.assertFalse(s.dsh_available())
        self.assertEqual(s.available_providers(), ['custom'])

    def test_local_tools_missing_fields_is_fine(self):
        write_local_tools(self.runtime, {'nothing': 'here'})
        s = load_server(runtime=self.runtime)
        self.assertIsNone(s.DSH_CMD)
        self.assertIsNone(s.WB_ROOT)


class TestFriendMachine(Base):
    """朋友机：没有 DSH、没有 WorkBuddy、没有 node、没有 local_tools.json。"""

    def setUp(self):
        Base.setUp(self)
        self.s = load_server(runtime=self.runtime)

    def test_available_providers_is_custom_only(self):
        self.assertEqual(self.s.available_providers(), ['custom'])

    def test_default_provider_is_custom(self):
        self.assertEqual(self.s.default_provider(), 'custom')
        self.assertEqual(self.s.load_settings()['provider'], 'custom')

    def test_settings_view_exposes_available_providers(self):
        view = self.s.settings_view(self.s.load_settings())
        self.assertEqual(view['available_providers'], ['custom'])
        self.assertFalse(view['dsh_available'])
        self.assertFalse(view['workbuddy_available'])
        self.assertEqual(view['provider'], 'custom')

    def test_provider_available_error_message(self):
        msg = self.s.provider_available_error('account')
        self.assertIn('account', msg)
        self.assertIn('custom', msg)
        self.assertEqual(self.s.provider_available_error('custom'), '')

    def test_workbuddy_cli_error_is_clear(self):
        with self.assertRaises(RuntimeError) as cm:
            self.s.find_workbuddy_cli()
        self.assertIn('WorkBuddy', str(cm.exception))

    def test_node_hint_absent_on_friend_machine(self):
        self.assertIsNone(self.s.node_hint_line())
        joined = self.s.build_prompt(meta(formats=['docx', 'pdf']))
        self.assertNotIn('ELECTRON_RUN_AS_NODE', joined)
        self.assertNotIn('DeepSeek Harness.exe', joined)
        self.assertNotIn('html2pdf.js', joined)

    def test_dsh_provider_not_available(self):
        self.assertFalse(self.s.dsh_available())
        self.assertNotIn('account', self.s.available_providers())
        self.assertNotIn('api_key', self.s.available_providers())


class TestDevMachine(Base):
    """开发机模拟：local_tools.json / 环境变量指到存在的占位文件。"""

    def test_local_tools_enables_dsh_providers(self):
        dsh = touch(os.path.join(self.tmp, 'dsh.cmd'))
        write_local_tools(self.runtime, {'dsh_cli': dsh})
        s = load_server(runtime=self.runtime)
        s.set_dsh_consent(True)
        s.dsh_logged_in = lambda: True
        self.assertEqual(s.available_providers(), ['account', 'api_key', 'custom'])
        self.assertEqual(s.default_provider(), 'account')

    def test_dsh_account_requires_explicit_consent(self):
        dsh = touch(os.path.join(self.tmp, 'dsh.cmd'))
        write_local_tools(self.runtime, {'dsh_cli': dsh})
        s = load_server(runtime=self.runtime)
        calls = []
        def fake_logged():
            calls.append(1)
            return True
        s.dsh_logged_in = fake_logged
        # 未点允许：绝不调用读登录状态的函数，account 不出现在可用列表
        self.assertEqual(s.available_providers(), ['api_key', 'custom'])
        v = s.settings_view(s.load_settings())
        self.assertEqual(len(calls), 0)
        self.assertTrue(v['dsh_available'])
        self.assertFalse(v['dsh_consent'])
        self.assertFalse(v['dsh_logged_in'])
        self.assertNotIn('account', v['available_providers'])
        # 点允许：才读取登录状态并自动接入
        s.set_dsh_consent(True)
        self.assertEqual(s.available_providers(), ['account', 'api_key', 'custom'])
        self.assertGreaterEqual(len(calls), 1)
        v2 = s.settings_view(s.load_settings())
        self.assertTrue(v2['dsh_consent']); self.assertTrue(v2['dsh_logged_in'])
        # 撤回授权：不再读登录状态，account 立即不可用
        before = len(calls)
        s.set_dsh_consent(False)
        self.assertEqual(s.available_providers(), ['api_key', 'custom'])
        v3 = s.settings_view(s.load_settings())
        self.assertEqual(len(calls), before)
        self.assertFalse(v3['dsh_consent']); self.assertFalse(v3['dsh_logged_in']); self.assertNotIn('account', v3['available_providers'])

    def test_dsh_installed_but_not_logged_in_hides_account(self):
        dsh = touch(os.path.join(self.tmp, 'dsh.cmd'))
        write_local_tools(self.runtime, {'dsh_cli': dsh})
        s = load_server(runtime=self.runtime)
        s.set_dsh_consent(True)
        s.dsh_logged_in = lambda: False
        self.assertTrue(s.dsh_available())
        self.assertEqual(s.available_providers(), ['api_key', 'custom'])
        self.assertEqual(s.default_provider(), 'api_key')
        v = s.settings_view(s.load_settings())
        self.assertTrue(v['dsh_available'])
        self.assertTrue(v['dsh_consent'])
        self.assertFalse(v['dsh_logged_in'])
        self.assertNotIn('account', v['available_providers'])

    def test_workbuddy_enabled_when_cli_found(self):
        node = touch(os.path.join(self.tmp, 'node.exe'))
        cli = touch(os.path.join(self.tmp, 'codebuddy'))
        s = load_server({'LECTURE_WORKBUDDY_NODE': node, 'LECTURE_WORKBUDDY_CLI': cli},
                        runtime=self.runtime)
        self.assertTrue(s.workbuddy_available())
        self.assertIn('workbuddy', s.available_providers())

    def test_workbuddy_unavailable_without_root(self):
        s = load_server(runtime=self.runtime)
        self.assertFalse(s.workbuddy_available())
        self.assertNotIn('workbuddy', s.available_providers())

    def test_env_node_overrides_local_tools(self):
        node_env = touch(os.path.join(self.tmp, 'node_env.exe'))
        node_json = touch(os.path.join(self.tmp, 'node_json.exe'))
        write_local_tools(self.runtime, {'node_exe': node_json})
        s = load_server({'LECTURE_NODE': node_env}, runtime=self.runtime)
        self.assertEqual(str(s.NODE_EXE), node_env)
        self.assertEqual(str(s.resolve_node()), node_env)


class TestNodeResolution(Base):
    """node 解析：普通 node（直接跑）与 Electron（set ELECTRON_RUN_AS_NODE）分开。"""

    def test_bundled_node_wins_over_everything(self):
        bundled = touch(os.path.join(self.tmp, 'node.exe'))
        env_node = touch(os.path.join(self.tmp, 'node_env.exe'))
        write_local_tools(self.runtime, {'node_exe': env_node})
        s = load_server({'LECTURE_NODE': env_node}, runtime=self.runtime)
        s.BUNDLED_NODE = type(s.BUNDLED_NODE)(bundled)
        self.assertEqual(str(s.resolve_node()), bundled)

    def test_bundled_node_hint_is_plain_node(self):
        bundled = touch(os.path.join(self.tmp, 'node.exe'))
        s = load_server(runtime=self.runtime)
        s.BUNDLED_NODE = type(s.BUNDLED_NODE)(bundled)
        line = s.node_hint_line()
        self.assertIsNotNone(line)
        self.assertIn(bundled, line)
        self.assertIn('html2pdf.js', line)
        self.assertNotIn('ELECTRON_RUN_AS_NODE', line)
        self.assertNotIn('--expose-internals', line)

    def test_local_tools_node_exe_is_plain_node(self):
        node = touch(os.path.join(self.tmp, 'node.exe'))
        write_local_tools(self.runtime, {'node_exe': node})
        s = load_server(runtime=self.runtime)
        self.assertEqual(str(s.resolve_node()), node)
        self.assertNotIn('ELECTRON_RUN_AS_NODE', s.node_hint_line())

    def test_electron_hint_when_no_plain_node(self):
        ele = touch(os.path.join(self.tmp, 'DeepSeek Harness.exe'))
        write_local_tools(self.runtime, {'electron_exe': ele})
        s = load_server(runtime=self.runtime)
        self.assertIsNone(s.resolve_node())
        self.assertEqual(str(s.resolve_electron()), ele)
        line = s.node_hint_line()
        self.assertIn('set ELECTRON_RUN_AS_NODE=1', line)
        self.assertIn('--expose-internals', line)
        self.assertIn('html2pdf.js', line)

    def test_electron_env_var(self):
        ele = touch(os.path.join(self.tmp, 'DeepSeek Harness.exe'))
        s = load_server({'LECTURE_ELECTRON': ele}, runtime=self.runtime)
        self.assertEqual(str(s.resolve_electron()), ele)
        self.assertIn('ELECTRON_RUN_AS_NODE=1', s.node_hint_line())

    def test_electron_not_treated_as_plain_node(self):
        # node_exe 里写着 Electron（开发机旧配置）：不能被当成普通 node
        ele = touch(os.path.join(self.tmp, 'DeepSeek Harness.exe'))
        write_local_tools(self.runtime, {'node_exe': ele})
        s = load_server(runtime=self.runtime)
        self.assertIsNone(s.resolve_node())
        self.assertIsNone(s.node_hint_line())

    def test_prompt_has_node_hint_only_when_pdf_needed(self):
        bundled = touch(os.path.join(self.tmp, 'node.exe'))
        s = load_server(runtime=self.runtime)
        s.BUNDLED_NODE = type(s.BUNDLED_NODE)(bundled)
        p_pdf = s.build_prompt(meta(formats=['docx', 'pdf']))
        p_docx = s.build_prompt(meta(formats=['docx']))
        self.assertIn('html2pdf.js', p_pdf)
        self.assertIn(bundled, p_pdf)
        self.assertNotIn('html2pdf.js', p_docx)

    def test_topic_prompt_has_node_hint_only_when_pdf_needed(self):
        bundled = touch(os.path.join(self.tmp, 'node.exe'))
        s = load_server(runtime=self.runtime)
        s.BUNDLED_NODE = type(s.BUNDLED_NODE)(bundled)
        t_pdf = s.build_topic_prompt(meta(topic='线性代数', formats=['docx', 'pdf']))
        t_docx = s.build_topic_prompt(meta(topic='线性代数', formats=['docx']))
        self.assertIn('html2pdf.js', t_pdf)
        self.assertIn(bundled, t_pdf)
        self.assertNotIn('ELECTRON_RUN_AS_NODE', t_pdf)
        self.assertNotIn('html2pdf.js', t_docx)


class TestAutoDetect(Base):
    """任务书 10：自动探测 DSH / WorkBuddy（不靠手工 local_tools.json）。"""

    def _load(self):
        s = load_server({'LECTURE_AUTO_DETECT': '1'}, runtime=self.runtime)
        return s

    def _touch_in(self, path, text='# fake'):
        d = os.path.dirname(path)
        if d and not os.path.isdir(d):
            os.makedirs(d)
        return touch(path, text)

    def _fake_dsh(self):
        return self._touch_in(os.path.join(self.tmp, 'dsh_root', 'resources', 'runtime',
                                           'cli', 'bin', 'dsh.cmd'))

    def _fake_wb(self):
        root = os.path.join(self.tmp, 'wb_root')
        cli = self._touch_in(os.path.join(root, 'versions', 'x', 'resources',
                                         'app.asar.unpacked', 'cli', 'bin', 'codebuddy'))
        return root, cli

    def test_nothing_installed_only_custom(self):
        s = self._load()
        s.discover_dsh_cli = lambda: None
        s.discover_workbuddy_root = lambda: None
        s.refresh_detected_paths()
        self.assertIsNone(s.DSH_CMD)
        self.assertIsNone(s.WB_ROOT)
        self.assertEqual(s.available_providers(), ['custom'])
        self.assertEqual(s.default_provider(), 'custom')
        with self.assertRaises(RuntimeError) as cm:
            s.find_workbuddy_cli()
        self.assertIn('WorkBuddy', str(cm.exception))

    def test_only_dsh_detected(self):
        cli = self._fake_dsh()
        s = self._load()
        s.discover_dsh_cli = lambda: cli
        s.discover_workbuddy_root = lambda: None
        s.refresh_detected_paths()
        s.set_dsh_consent(True)
        s.dsh_logged_in = lambda: True
        self.assertEqual(str(s.DSH_CMD), cli)
        self.assertTrue(s.dsh_available())
        self.assertEqual(s.available_providers(), ['account', 'api_key', 'custom'])
        self.assertEqual(s.default_provider(), 'account')

    def test_dsh_detected_but_not_logged_in_hides_account(self):
        cli = self._fake_dsh()
        s = self._load()
        s.discover_dsh_cli = lambda: cli
        s.discover_workbuddy_root = lambda: None
        s.refresh_detected_paths()
        s.set_dsh_consent(True)
        s.dsh_logged_in = lambda: False
        self.assertEqual(str(s.DSH_CMD), cli)
        self.assertEqual(s.available_providers(), ['api_key', 'custom'])
        self.assertEqual(s.default_provider(), 'api_key')

    def test_only_workbuddy_detected(self):
        root, cli = self._fake_wb()
        s = self._load()
        s.discover_dsh_cli = lambda: None
        s.discover_workbuddy_root = lambda: root
        s.refresh_detected_paths()
        self.assertEqual(str(s.WB_ROOT), root)
        self.assertIn('workbuddy', s.available_providers())
        self.assertNotIn('account', s.available_providers())
        # node：WorkBuddy 自带的没有 → 回退到包内普通 node（不是 Electron）
        s._WB_USER_ROOT = type(s._WB_USER_ROOT)(os.path.join(self.tmp, 'no_wb_home'))
        fake_node = self._touch_in(os.path.join(self.tmp, 'bundled_node.exe'))
        s.BUNDLED_NODE = type(s.BUNDLED_NODE)(fake_node)
        node, got_cli = s.find_workbuddy_cli()
        self.assertEqual(str(got_cli), cli)
        self.assertEqual(str(node), fake_node)

    def test_both_detected(self):
        dsh = self._fake_dsh()
        root, cli = self._fake_wb()
        s = self._load()
        s.discover_dsh_cli = lambda: dsh
        s.discover_workbuddy_root = lambda: root
        s.refresh_detected_paths()
        s.set_dsh_consent(True)
        s.dsh_logged_in = lambda: True
        self.assertEqual(s.available_providers(), ['account', 'api_key', 'workbuddy', 'custom'])

    def test_env_wins_over_detection(self):
        dsh = self._fake_dsh()
        env_dsh = touch(os.path.join(self.tmp, 'env_dsh.cmd'))
        root, cli = self._fake_wb()
        s = self._load()
        s.discover_dsh_cli = lambda: dsh
        s.discover_workbuddy_root = lambda: root
        os.environ['DSH_CLI'] = env_dsh
        os.environ['WORKBUDDY_ROOT'] = root
        try:
            s.refresh_detected_paths()
            self.assertEqual(str(s.DSH_CMD), env_dsh)
            self.assertEqual(str(s.WB_ROOT), root)
        finally:
            os.environ.pop('DSH_CLI', None)
            os.environ.pop('WORKBUDDY_ROOT', None)

    def test_local_tools_wins_over_detection(self):
        dsh = self._fake_dsh()
        local_dsh = touch(os.path.join(self.tmp, 'local_dsh.cmd'))
        write_local_tools(self.runtime, {'dsh_cli': local_dsh})
        s = self._load()
        s.discover_dsh_cli = lambda: dsh
        s.refresh_detected_paths()
        self.assertEqual(str(s.DSH_CMD), local_dsh)

    def test_bad_env_path_falls_back_to_detection(self):
        dsh = self._fake_dsh()
        s = self._load()
        s.discover_dsh_cli = lambda: dsh
        s.discover_workbuddy_root = lambda: None
        os.environ['DSH_CLI'] = os.path.join(self.tmp, 'nope.cmd')
        try:
            s.refresh_detected_paths()
            self.assertEqual(str(s.DSH_CMD), dsh)
        finally:
            os.environ.pop('DSH_CLI', None)

    def test_detection_is_cached_and_resettable(self):
        dsh = self._fake_dsh()
        s = self._load()
        calls = []

        def probe():
            calls.append(1)
            return dsh

        s.discover_dsh_cli = probe
        s.refresh_detected_paths()
        s.available_providers()
        s.available_providers()
        self.assertEqual(len(calls), 1)
        s.refresh_detected_paths()
        self.assertEqual(len(calls), 2)

    def test_auto_detect_switch_off_keeps_custom_only(self):
        dsh = self._fake_dsh()
        s = load_server({'LECTURE_AUTO_DETECT': '0'}, runtime=self.runtime)
        s.discover_dsh_cli = lambda: dsh
        s.refresh_detected_paths()
        self.assertIsNone(s.DSH_CMD)
        self.assertEqual(s.available_providers(), ['custom'])

class TestTaskTerminalStatus(Base):
    """中途退出（例如积分/免费额度用完了）时必须判 error，并把原因带给界面/通知。"""

    def test_terminal_status_error_wins_even_when_rc_zero(self):
        s = load_server(runtime=self.runtime)
        self.assertEqual(s.task_terminal_status(0, ''), 'done')
        self.assertEqual(s.task_terminal_status(0, '今天免费额度已用完'), 'error')
        self.assertEqual(s.task_terminal_status(1, ''), 'error')

    def test_quota_and_rate_messages_classified(self):
        s = load_server(runtime=self.runtime)
        for msg in ['积分不足', '今天免费额度已用完', '积分没了', 'insufficient quota', 'You have exceeded your quota']:
            c = s.classify_error(msg, 'workbuddy')
            self.assertEqual(c['code'], 'QUOTA', msg)
        c = s.classify_error('Too Many Requests', 'workbuddy')
        self.assertEqual(c['code'], 'RATE_LIMIT')
        self.assertIn('hy4flash-free', c['hint'])
        # 裸数字里包含 429（比如请求号 14290）不能再误判成限流
        self.assertEqual(s.classify_error('request id 14290 failed', 'workbuddy')['code'], 'UNKNOWN')

    def test_task_state_error_beats_progress_running_or_done(self):
        s = load_server(runtime=self.runtime)
        for pstat in ('running', 'done'):
            tid = 't' + pstat + '12345'
            tdir = os.path.join(self.runtime, 'tasks', tid)
            os.makedirs(tdir, exist_ok=True)
            task = {'mode': 'topic', 'status': 'error', 'error': '今天免费额度已用完',
                    'error_title': '额度 / Token 用完了', 'error_hint': '当前 WorkBuddy 账号的积分 / 免费额度用完了。',
                    'provider': 'workbuddy', 'created': '2026-12-25T19:00:00+08:00', 'finished': '2026-12-25T19:10:00+08:00'}
            prog = {'status': pstat, 'stage': 3, 'done': 2 if pstat == 'running' else 7}
            with open(os.path.join(tdir, 'task.json'), 'w', encoding='utf-8') as f:
                json.dump(task, f, ensure_ascii=False)
            with open(os.path.join(tdir, 'progress.json'), 'w', encoding='utf-8') as f:
                json.dump(prog, f, ensure_ascii=False)
            st = s.task_state(tid)
            self.assertEqual(st['status'], 'error', pstat)
            self.assertEqual(st['error_title'], '额度 / Token 用完了')
            self.assertTrue(st['error'])

class TestWorkBuddyRefresh(Base):
    """切换模型/再次测试时复用 WorkBuddy 登录：有 refreshToken 就自动刷新 accessToken。"""

    class _Resp:
        def __init__(self, payload):
            self.payload = payload
        def read(self):
            return self.payload
        def __enter__(self):
            return self
        def __exit__(self, *a):
            return False

    def _auth(self, s, obj):
        with open(s.WORKBUDDY_AUTH_FILE, 'w', encoding='utf-8') as f:
            json.dump(obj, f)
        return obj

    def test_refresh_rotates_and_saves_token(self):
        s = load_server(runtime=self.runtime)
        self._auth(s, {'accessToken': 'old-access', 'refreshToken': 'old-refresh', 'expiresIn': 0})
        seen = {}
        def fake_urlopen(req, timeout=15):
            seen['url'] = req.full_url
            seen['refresh'] = req.headers.get('X-refresh-token') or req.headers.get('X-Refresh-Token')
            seen['src'] = req.headers.get('X-auth-refresh-source') or req.headers.get('X-Auth-Refresh-Source')
            return self._Resp(json.dumps({'code': 0, 'data': {'accessToken': 'new-access', 'accessTokenType': 'Bearer', 'refreshToken': 'new-refresh', 'expiresIn': 3600}}).encode('utf-8'))
        s.urllib.request.urlopen = fake_urlopen
        tok = s.workbuddy_ensure_token(force=True)
        self.assertEqual(tok.get('accessToken'), 'new-access')
        self.assertEqual(tok.get('refreshToken'), 'new-refresh')
        saved = json.load(open(s.WORKBUDDY_AUTH_FILE, encoding='utf-8'))
        self.assertEqual(saved.get('accessToken'), 'new-access')
        self.assertEqual(saved.get('refreshToken'), 'new-refresh')
        self.assertIn('_issued_at', saved)
        self.assertIn('/v2/plugin/auth/token/refresh', seen['url'])
        self.assertEqual(seen['refresh'], 'old-refresh')
        self.assertEqual(seen['src'], 'plugin')
        self.assertEqual(s.workbuddy_status().get('logged_in'), True)

    def test_refresh_failure_keeps_existing_token(self):
        s = load_server(runtime=self.runtime)
        self._auth(s, {'accessToken': 'old-access', 'refreshToken': 'old-refresh', 'expiresIn': 0})
        def boom(req, timeout=15):
            raise OSError('offline')
        s.urllib.request.urlopen = boom
        tok = s.workbuddy_ensure_token(force=True)
        self.assertEqual(tok.get('accessToken'), 'old-access')
        saved = json.load(open(s.WORKBUDDY_AUTH_FILE, encoding='utf-8'))
        self.assertEqual(saved.get('accessToken'), 'old-access')
        self.assertTrue(saved.get('refreshToken'))

if __name__ == '__main__':
    unittest.main(verbosity=2)
