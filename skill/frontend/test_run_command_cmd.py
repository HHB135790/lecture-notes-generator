# -*- coding: utf-8 -*-
"""run_command 去 bash 依赖的离线单测：Windows 下固定走 cmd.exe。

不调模型、不联网：只跑本地子进程（echo / python -c / exit /b）。
跑法：
    "C:/Users/<user>/LectureNotes/python/python.exe" skill/frontend/test_run_command_cmd.py
"""
import os
import shutil
import sys
import tempfile
import unittest
from unittest import mock

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import agent_runner  # noqa: E402

PY_EXE = sys.executable


class TestRunCommandUsesCmd(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="runcmd_")
        self.tdir = os.path.join(self.tmp, "task dir")
        os.makedirs(self.tdir)

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_tool(self, command, timeout=None):
        args = {"command": command}
        if timeout is not None:
            args["timeout"] = timeout
        return agent_runner._run_tool(self.tdir, "run_command", args, {})

    # ---------- 结构性：不再有 bash ----------
    def test_bash_symbols_removed(self):
        self.assertFalse(hasattr(agent_runner, "_find_bash"), "不该再有 _find_bash")
        self.assertFalse(hasattr(agent_runner, "_BASH"), "不该再有 _BASH")

    def test_source_has_no_bash_lookup(self):
        with open(os.path.join(HERE, "agent_runner.py"), encoding="utf-8") as f:
            src = f.read()
        for bad in ("_find_bash", "Git\\bin\\bash.exe", "niubash.exe", "/bin/bash", "-lc"):
            self.assertNotIn(bad, src, bad)

    def test_source_mentions_bash_only_as_prohibition(self):
        # bash 只允许出现在注释或字符串（docstring / 给模型看的提示）里，
        # 可执行代码里不得再出现 bash 相关路径。
        import tokenize
        import io
        path = os.path.join(HERE, "agent_runner.py")
        with open(path, "rb") as f:
            raw = f.read()
        text = raw.decode("utf-8")
        allowed = set()
        for tok in tokenize.tokenize(io.BytesIO(raw).readline):
            if tok.type in (tokenize.COMMENT, tokenize.STRING):
                for ln in range(tok.start[0], tok.end[0] + 1):
                    allowed.add(ln)
        for i, line in enumerate(text.splitlines(), 1):
            if "bash" in line.lower():
                self.assertIn(i, allowed, "bash 出现在可执行代码里: %s" % line)

    def test_cmd_exe_resolves_to_cmd(self):
        if os.name != "nt":
            self.skipTest("非 Windows")
        exe = agent_runner._cmd_exe()
        self.assertTrue(exe)
        self.assertIn("cmd", os.path.basename(exe).lower())

    # ---------- 固定走 cmd：mock 住 subprocess 看调用形状 ----------
    def test_invokes_shell_with_cmd_comspec(self):
        seen = {}

        def fake_run(cmd, **kw):
            seen["cmd"] = cmd
            seen["kw"] = kw
            class P:
                stdout = b""
                stderr = b""
                returncode = 0
            return P()

        with mock.patch.object(agent_runner.subprocess, "run", fake_run):
            out = self.run_tool("echo hello")
        self.assertIn("exit=0", out)
        self.assertIs(seen["kw"]["shell"], True)
        self.assertEqual(seen["cmd"], "echo hello")
        self.assertEqual(seen["kw"]["cwd"], self.tdir)
        self.assertEqual(seen["kw"]["env"]["PYTHONIOENCODING"], "utf-8")
        self.assertTrue(str(seen["kw"]["env"]["COMSPEC"]).lower().endswith("cmd.exe"))
        # 只看调用形状：不指定任何替代 shell 可执行文件，由 shell=True + COMSPEC=cmd.exe 执行。
        # 不扫整个 env（开发机的 PATH/SHELL 里可能本来就有 bash 字样，比如 DSH 的 niubash）。
        self.assertNotIn("executable", seen["kw"])

    # ---------- 真实执行（不联网） ----------
    def test_echo_runs_and_exit_zero(self):
        out = self.run_tool("echo hello_agent_runner")
        self.assertIn("hello_agent_runner", out)
        self.assertIn("exit=0", out)

    def test_cwd_is_task_dir(self):
        out = self.run_tool('"%s" -c "import os;print(os.getcwd())"' % PY_EXE)
        self.assertIn("exit=0", out)
        self.assertIn(self.tdir.lower(), out.lower().replace("/", "\\"))

    def test_nonzero_exit_is_normal_result(self):
        out = self.run_tool("exit /b 3")
        self.assertIn("exit=3", out)
        self.assertNotIn("ERROR", out)

    def test_quoted_absolute_paths_work(self):
        script = os.path.join(self.tdir, "hello.py")
        with open(script, "w", encoding="utf-8") as f:
            f.write("print('quoted_abs_path_ok')")
        out = self.run_tool('"%s" "%s"' % (PY_EXE, script))
        self.assertIn("exit=0", out)
        self.assertIn("quoted_abs_path_ok", out)

    def test_python_ioencoding_utf8_injected(self):
        out = self.run_tool('"%s" -c "import os,sys;print(os.environ.get(\'PYTHONIOENCODING\'));print(sys.stdout.encoding)"' % PY_EXE)
        self.assertIn("exit=0", out)
        self.assertIn("utf-8", out.lower())

    def test_and_chain_works_in_cmd(self):
        out = self.run_tool("echo first && echo second")
        self.assertIn("exit=0", out)
        self.assertIn("first", out)
        self.assertIn("second", out)

    def test_bash_on_path_is_never_used(self):
        # 造一个假的 bash.cmd（PATH 里排最前）；run_command 根本不该去找 bash
        fake = os.path.join(self.tmp, "fakebin")
        os.makedirs(fake, exist_ok=True)
        with open(os.path.join(fake, "bash.cmd"), "w", encoding="utf-8") as f:
            f.write("@echo off\r\necho BASH_WAS_USED\r\n")
        old_path = os.environ.get("PATH", "")
        os.environ["PATH"] = fake + os.pathsep + old_path
        try:
            out = self.run_tool("echo hello_agent_runner")
        finally:
            os.environ["PATH"] = old_path
        self.assertIn("hello_agent_runner", out)
        self.assertNotIn("BASH_WAS_USED", out)


if __name__ == "__main__":
    unittest.main(verbosity=2)
