# -*- coding: utf-8 -*-
r"""gate.py 交付格式（formats）判定的离线单测。

全程不调模型、不发网络请求、不依赖本机真实路径：用临时目录 + stub 掉内联复算脚本。
跑法：
    "C:\Users\<user>\LectureNotes\python\python.exe" skill/assets/test_gate_formats.py
"""
import contextlib
import io
import json
import os
import shutil
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gate  # noqa: E402


def line_of(out, prefix):
    for ln in out.splitlines():
        if ln.startswith(prefix):
            return ln
    return None


class GateFormatTest(unittest.TestCase):
    def setUp(self):
        self.dirs = []
        self._orig_run_script = gate.run_script
        self._orig_numpy = gate.numpy_python
        gate.run_script = lambda name, *argv, **kw: (0, '[PASS] stub')
        gate.numpy_python = lambda: None

    def tearDown(self):
        gate.run_script = self._orig_run_script
        gate.numpy_python = self._orig_numpy
        for d in self.dirs:
            shutil.rmtree(d, ignore_errors=True)

    def make_dir(self, formats=None, docx=True, pdf=True, task_json=True):
        d = tempfile.mkdtemp(prefix='gatetest_')
        self.dirs.append(d)
        with open(os.path.join(d, 'content.md'), 'w', encoding='utf-8') as f:
            f.write('# content\n正文\n')
        with open(os.path.join(d, 'brief.md'), 'w', encoding='utf-8') as f:
            f.write('# brief\n')
        with open(os.path.join(d, 'kp-config.json'), 'w', encoding='utf-8') as f:
            f.write(json.dumps({'mode': 'topic', 'self_test_count': 8}))
        with open(os.path.join(d, 'verify-report.md'), 'w', encoding='utf-8') as f:
            f.write('总计 1 项，FAIL 0 项\n')
        with open(os.path.join(d, 'l2-review.md'), 'w', encoding='utf-8') as f:
            f.write('必须改：0 条；标注：0 条；记录：0 条\n' + 'x' * 2100)
        if task_json:
            meta = {'id': 't', 'status': 'done'}
            if formats is not None:
                meta['formats'] = formats
            with open(os.path.join(d, 'task.json'), 'w', encoding='utf-8') as f:
                f.write(json.dumps(meta, ensure_ascii=False))
        if docx:
            with open(os.path.join(d, '讲义.docx'), 'wb') as fh:
                fh.write(b'x')
        if pdf:
            with open(os.path.join(d, '讲义.pdf'), 'wb') as fh:
                fh.write(b'x')
        return d

    def run_gate(self, argv):
        old = sys.argv
        sys.argv = ['gate.py'] + argv
        buf = io.StringIO()
        code = None
        try:
            with contextlib.redirect_stdout(buf):
                try:
                    gate.main()
                except SystemExit as e:
                    code = e.code
        finally:
            sys.argv = old
        return code, buf.getvalue()

    # ---------- 格式来源优先级 ----------
    def test_source_priority(self):
        class A(object):
            formats = ''
        d = self.make_dir(formats=['docx', 'pdf'])
        A.formats = 'docx'
        fmts, src, ignored = gate.resolve_formats(A, d)
        self.assertEqual(fmts, ['docx'])
        self.assertIn('命令行', src)

        d2 = self.make_dir(formats=['pdf'])
        A.formats = ''
        fmts, src, ignored = gate.resolve_formats(A, d2)
        self.assertEqual(fmts, ['pdf'])
        self.assertIn('task.json', src)

        d3 = self.make_dir(formats=None, task_json=False)
        fmts, src, ignored = gate.resolve_formats(A, d3)
        self.assertEqual(fmts, ['docx', 'pdf'])
        self.assertIn('默认', src)

    def test_invalid_format_values_ignored(self):
        class A(object):
            formats = 'pdf,xyz'
        d = self.make_dir(formats=['docx'])
        fmts, src, ignored = gate.resolve_formats(A, d)
        self.assertEqual(fmts, ['pdf'])
        self.assertIn('xyz', ignored)

        class B(object):
            formats = 'xyz'
        fmts, src, ignored = gate.resolve_formats(B, d)
        self.assertEqual(fmts, ['docx'])          # 非法值不生效，继续找下一个来源
        self.assertIn('xyz', ignored)

        class C(object):
            formats = ''
        d2 = self.make_dir(formats=None, task_json=False)
        fmts, src, ignored = gate.resolve_formats(C, d2)
        self.assertEqual(fmts, ['docx', 'pdf'])    # 全非法 → 走默认

    # ---------- P.x ----------
    def test_px_docx_only_passes_without_pdf(self):
        d = self.make_dir(formats=['docx'], pdf=False)
        code, out = self.run_gate(['--dir', d, '--formats', 'docx'])
        self.assertIsNotNone(line_of(out, '[PASS] 讲义 docx 存在'), out)
        self.assertIsNone(line_of(out, '[FAIL] 讲义 docx 存在'), out)
        self.assertIsNone(line_of(out, '[FAIL] 讲义 pdf 存在'), out)
        self.assertIsNone(line_of(out, '[PASS] 讲义 pdf 存在'), out)

    def test_px_docx_only_missing_docx_fails(self):
        d = self.make_dir(formats=['docx'], docx=False)
        code, out = self.run_gate(['--dir', d, '--formats', 'docx'])
        self.assertIsNotNone(line_of(out, '[FAIL] 讲义 docx 存在'), out)

    def test_px_pdf_only_passes_without_docx(self):
        d = self.make_dir(formats=['pdf'], docx=False)
        code, out = self.run_gate(['--dir', d, '--formats', 'pdf'])
        self.assertIsNotNone(line_of(out, '[PASS] 讲义 pdf 存在'), out)
        self.assertIsNone(line_of(out, '[FAIL] 讲义 pdf 存在'), out)
        self.assertIsNone(line_of(out, '[FAIL] 讲义 docx 存在'), out)

    def test_px_pdf_only_missing_pdf_fails(self):
        d = self.make_dir(formats=['pdf'], pdf=False)
        code, out = self.run_gate(['--dir', d, '--formats', 'pdf'])
        self.assertIsNotNone(line_of(out, '[FAIL] 讲义 pdf 存在'), out)

    def test_px_both_formats_required(self):
        d = self.make_dir(formats=['docx', 'pdf'], pdf=False)
        code, out = self.run_gate(['--dir', d, '--formats', 'docx,pdf'])
        self.assertIsNotNone(line_of(out, '[PASS] 讲义 docx 存在'), out)
        self.assertIsNotNone(line_of(out, '[FAIL] 讲义 pdf 存在'), out)

        d2 = self.make_dir(formats=['docx', 'pdf'])
        code2, out2 = self.run_gate(['--dir', d2, '--formats', 'docx,pdf'])
        self.assertIsNotNone(line_of(out2, '[PASS] 讲义 docx 存在'), out2)
        self.assertIsNotNone(line_of(out2, '[PASS] 讲义 pdf 存在'), out2)

    def test_px_old_default_requires_both(self):
        # 没有 --formats，也没有 task.json 的 formats → 旧行为：两样都要
        d = self.make_dir(formats=None, task_json=False, pdf=False)
        code, out = self.run_gate(['--dir', d])
        self.assertIsNotNone(line_of(out, '[PASS] 讲义 docx 存在'), out)
        self.assertIsNotNone(line_of(out, '[FAIL] 讲义 pdf 存在'), out)

    def test_px_task_json_formats_drives_gate(self):
        d = self.make_dir(formats=['docx'], pdf=False)
        code, out = self.run_gate(['--dir', d])
        self.assertIsNotNone(line_of(out, '[PASS] 讲义 docx 存在'), out)
        self.assertIsNone(line_of(out, '[FAIL] 讲义 pdf 存在'), out)
        self.assertIn('task.json', out)

    # ---------- K.x ----------
    def test_kp_docx_only_passes_without_pdf(self):
        d = self.make_dir(formats=['docx'], pdf=False)
        code, out = self.run_gate(['--mode', 'kp', '--dir', d, '--formats', 'docx'])
        self.assertIsNotNone(line_of(out, '[PASS] 讲义 docx 存在'), out)
        self.assertIsNone(line_of(out, '[FAIL] 讲义 pdf 存在'), out)
        self.assertIsNone(line_of(out, '[PASS] 讲义 pdf 存在'), out)

    def test_kp_docx_only_missing_docx_fails(self):
        d = self.make_dir(formats=['docx'], docx=False)
        code, out = self.run_gate(['--mode', 'kp', '--dir', d, '--formats', 'docx'])
        self.assertIsNotNone(line_of(out, '[FAIL] 讲义 docx 存在'), out)

    def test_kp_pdf_only_passes_without_docx(self):
        d = self.make_dir(formats=['pdf'], docx=False)
        code, out = self.run_gate(['--mode', 'kp', '--dir', d, '--formats', 'pdf'])
        self.assertIsNotNone(line_of(out, '[PASS] 讲义 pdf 存在'), out)
        self.assertIsNone(line_of(out, '[FAIL] 讲义 docx 存在'), out)

    def test_kp_both_formats_required(self):
        d = self.make_dir(formats=['docx', 'pdf'], pdf=False)
        code, out = self.run_gate(['--mode', 'kp', '--dir', d, '--formats', 'docx,pdf'])
        self.assertIsNotNone(line_of(out, '[FAIL] 讲义 pdf 存在'), out)

        d2 = self.make_dir(formats=['docx', 'pdf'])
        code2, out2 = self.run_gate(['--mode', 'kp', '--dir', d2, '--formats', 'docx,pdf'])
        self.assertIsNotNone(line_of(out2, '[PASS] 讲义 docx 存在'), out2)
        self.assertIsNotNone(line_of(out2, '[PASS] 讲义 pdf 存在'), out2)

    def test_kp_old_default_requires_both(self):
        d = self.make_dir(formats=None, task_json=False, pdf=False)
        code, out = self.run_gate(['--mode', 'kp', '--dir', d])
        self.assertIsNotNone(line_of(out, '[FAIL] 讲义 pdf 存在'), out)


if __name__ == '__main__':
    unittest.main(verbosity=2)
