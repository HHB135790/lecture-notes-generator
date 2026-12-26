# -*- coding: utf-8 -*-
r"""agent_runner（provider=custom）离线单测：只读 skill 目录 + 独立 L2 复审 subagent。

全程不调真实模型：chat() 被 stub 替掉，不发任何真实请求。
跑法：
    "C:\Users\<user>\LectureNotes\python\python.exe" skill/frontend/test_agent_runner_custom.py
"""
import copy
import json
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import agent_runner  # noqa: E402


def tool_call_resp(name, args, cid):
    return {'choices': [{'message': {'content': '', 'tool_calls': [
        {'id': cid, 'function': {'name': name, 'arguments': json.dumps(args)}}]}}]}


def text_resp(text):
    return {'choices': [{'message': {'content': text}}]}


class StubChat(object):
    """替掉 agent_runner.chat：记录每次调用，并按脚本返回结果。"""

    def __init__(self, main_script, sub_script):
        self.main_script = list(main_script)
        self.sub_script = list(sub_script)
        self.calls = []

    def __call__(self, base, key, model, messages, tools=None, timeout=None):
        is_main = (messages[0].get('content') or '').startswith('你是一个')
        self.calls.append({'kind': 'main' if is_main else 'sub', 'base': base, 'key': key,
                            'model': model, 'messages': copy.deepcopy(messages), 'tools': tools})
        script = self.main_script if is_main else self.sub_script
        if not script:
            raise AssertionError('unexpected extra chat call (%s)' % ('main' if is_main else 'sub'))
        item = script.pop(0)
        if isinstance(item, Exception):
            raise item
        return item

    def kinds(self):
        return [c['kind'] for c in self.calls]

    def tool_texts(self):
        out = []
        for c in self.calls:
            for m in c['messages']:
                if m.get('role') == 'tool':
                    out.append(m.get('content') or '')
        return out


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix='agtest_')
        self.tdir = os.path.join(self.tmp, 'task')
        os.makedirs(self.tdir)
        self.settings = {'custom_base_url': 'http://example.invalid/v1',
                          'custom_api_key': 'fake-key', 'model': 'test-model'}
        self._orig_chat = agent_runner.chat

    def tearDown(self):
        agent_runner.chat = self._orig_chat
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_tool(self, name, args):
        return agent_runner._run_tool(self.tdir, name, args, {})


class TestReadScope(Base):
    def test_read_skill_md_by_absolute_path(self):
        skill_md = str(agent_runner.SKILL_ROOT / 'SKILL.md')
        out = self.run_tool('read_file', {'path': skill_md})
        self.assertNotIn('ERROR', out[:200], out[:200])
        self.assertGreater(len(out), 200)
        self.assertIn('讲义', out)

    def test_list_dir_skill_root(self):
        out = self.run_tool('list_dir', {'path': str(agent_runner.SKILL_ROOT)})
        self.assertNotIn('ERROR', out[:200], out[:200])
        self.assertIn('SKILL.md', out)

    def test_list_dir_skill_root_relative_via_updir(self):
        out = self.run_tool('list_dir', {'path': str(agent_runner.SKILL_ROOT / 'references')})
        self.assertIn('no-courseware.md', out)

    def test_read_task_file_relative(self):
        with open(os.path.join(self.tdir, 'content.md'), 'w', encoding='utf-8') as f:
            f.write('hello body')
        out = self.run_tool('read_file', {'path': 'content.md'})
        self.assertEqual(out.strip(), 'hello body')

    def test_write_task_file_ok(self):
        out = self.run_tool('write_file', {'path': 'out.md', 'content': 'abc'})
        self.assertNotIn('ERROR', out)
        self.assertTrue(os.path.isfile(os.path.join(self.tdir, 'out.md')))

    def test_write_into_skill_dir_rejected(self):
        out = self.run_tool('write_file', {'path': str(agent_runner.SKILL_ROOT / 'SKILL.md'), 'content': 'x'})
        self.assertTrue(out.startswith('ERROR'), out)

    def test_read_escape_with_dotdot_rejected(self):
        out = self.run_tool('read_file', {'path': '../escape.md'})
        self.assertTrue(out.startswith('ERROR'), out)
        self.assertIn('outside allowed roots', out)

    def test_read_absolute_outside_rejected(self):
        out = self.run_tool('read_file', {'path': r'C:\Windows\System32\drivers\etc\hosts'})
        self.assertTrue(out.startswith('ERROR'), out)

    def test_read_absolute_outside_skill_rejected(self):
        out = self.run_tool('read_file', {'path': os.path.join(self.tmp, 'other.txt')})
        self.assertTrue(out.startswith('ERROR'), out)

    def test_list_dir_outside_rejected(self):
        out = self.run_tool('list_dir', {'path': r'C:\Windows'})
        self.assertTrue(out.startswith('ERROR'), out)

    def test_run_command_unchanged(self):
        out = self.run_tool('run_command', {'command': 'echo hello_agent_runner'})
        self.assertIn('hello_agent_runner', out)
        self.assertIn('exit=0', out)

    def test_run_command_cwd_is_task_dir(self):
        # 不依赖具体 shell：bash 的 cd 不打印目录，cmd 的 cd 会打印。统一用 Python 打出 cwd。
        command = '"%s" -c "import os;print(os.getcwd())"' % sys.executable
        out = self.run_tool('run_command', {'command': command})
        self.assertIn(self.tdir.lower(), out.lower())


class TestSubagent(Base):
    def _run(self, stub, prompt=None):
        agent_runner.chat = stub
        events = []
        agent_runner.run_custom_task(self.tdir, 'TASK PROMPT', self.settings, events.append)
        return events

    def test_subagent_context_is_fresh_and_independent(self):
        stub = StubChat(
            main_script=[tool_call_resp('subagent', {'prompt': 'EVALUATE-1', 'system': 'SYS-1'}, 'c1'),
                         tool_call_resp('subagent', {'prompt': 'EVALUATE-2'}, 'c2'),
                         text_resp('FINAL')],
            sub_script=[text_resp('REVIEW-1'), text_resp('REVIEW-2')])
        self._run(stub)

        self.assertEqual(stub.kinds(), ['main', 'sub', 'main', 'sub', 'main'])
        sub1, sub2 = stub.calls[1], stub.calls[3]
        # 只有 system + prompt，没有主对话历史、没有工具输出
        self.assertEqual(sub1['messages'], [{'role': 'system', 'content': 'SYS-1'},
                                            {'role': 'user', 'content': 'EVALUATE-1'}])
        self.assertEqual(sub2['messages'], [{'role': 'user', 'content': 'EVALUATE-2'}])
        for m in sub1['messages'] + sub2['messages']:
            self.assertNotEqual(m.get('role'), 'tool')
        # 两次调用互不可见
        self.assertNotIn('EVALUATE-1', json.dumps(sub2['messages'], ensure_ascii=False))
        self.assertNotIn('REVIEW-1', json.dumps(sub2['messages'], ensure_ascii=False))
        # 子 agent 不给工具
        self.assertIsNone(sub1['tools'])
        self.assertIsNone(sub2['tools'])
        # 走同一套自定义 API 配置
        for c in (sub1, sub2):
            self.assertEqual(c['base'], 'http://example.invalid/v1')
            self.assertEqual(c['key'], 'fake-key')
            self.assertEqual(c['model'], 'test-model')
        # 返回文本进工具结果
        texts = stub.tool_texts()
        self.assertTrue(any('REVIEW-1' in t for t in texts), texts)
        self.assertTrue(any('REVIEW-2' in t for t in texts), texts)

    def test_subagent_logs_to_task_dir(self):
        stub = StubChat(main_script=[tool_call_resp('subagent', {'prompt': 'P1', 'system': 'S1'}, 'c1'),
                                      text_resp('FINAL')],
                        sub_script=[text_resp('R1')])
        self._run(stub)
        log_dir = os.path.join(self.tdir, 'subagent-calls')
        self.assertTrue(os.path.isdir(log_dir), log_dir)
        files = sorted(os.listdir(log_dir))
        self.assertEqual(files, ['subagent-001.json'])
        with open(os.path.join(log_dir, 'subagent-001.json'), encoding='utf-8') as fh:
            rec = json.load(fh)
        self.assertEqual(rec['prompt'], 'P1')
        self.assertEqual(rec['system'], 'S1')
        self.assertEqual(rec['model'], 'test-model')
        self.assertTrue(rec['time'])
        self.assertIn('R1', json.dumps(rec['response'], ensure_ascii=False))

    def test_subagent_call_limit(self):
        n = agent_runner.MAX_SUBAGENT_CALLS
        stub = StubChat(main_script=[tool_call_resp('subagent', {'prompt': 'P%d' % i}, 'c%d' % i) for i in range(n + 2)]
                                       + [text_resp('FINAL')],
                        sub_script=[text_resp('S') for _ in range(n)])
        self._run(stub)
        texts = stub.tool_texts()
        self.assertTrue(any('上限' in t for t in texts), texts[-3:])
        log_dir = os.path.join(self.tdir, 'subagent-calls')
        self.assertEqual(len(os.listdir(log_dir)), n)

    def test_subagent_error_does_not_break_main_loop(self):
        stub = StubChat(main_script=[tool_call_resp('subagent', {'prompt': 'BOOM'}, 'c1'),
                                      text_resp('FINAL')],
                        sub_script=[RuntimeError('boom')])
        events = self._run(stub)
        texts = stub.tool_texts()
        self.assertTrue(any('ERROR: subagent 调用失败' in t for t in texts), texts)
        self.assertTrue(any(e.get('type') == 'result' for e in events))

    def test_subagent_empty_prompt_rejected(self):
        out = self.run_tool('subagent', {'prompt': '   '})
        self.assertTrue(out.startswith('ERROR'), out)


if __name__ == '__main__':
    unittest.main(verbosity=2)
