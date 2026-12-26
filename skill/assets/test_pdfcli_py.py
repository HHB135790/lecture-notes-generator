# -*- coding: utf-8 -*-
"""pdfcli_py.py（纯 Python 抽取引擎）的离线单测。

全程不调模型、不联网、不装包：只用已装的 PyMuPDF 现造临时 PDF，再用子进程跑脚本。
跑法：
    "C:/Users/<user>/LectureNotes/python/python.exe" skill/assets/test_pdfcli_py.py
"""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
PDFCLI_PY = os.path.join(HERE, "pdfcli_py.py")
PDFCLI_EXE = os.path.join(HERE, "pdfcli.py")


def make_pdf(path, pages=3, word="LectureToken"):
    import fitz
    doc = fitz.open()
    for i in range(1, pages + 1):
        page = doc.new_page()
        page.insert_text((72, 120), "%s page %d alpha beta 12345" % (word, i))
        page.insert_text((72, 160), "second line %d" % i)
    doc.save(path)
    doc.close()


def run_cli(args, env=None, cwd=None, script=None):
    """跑脚本并返回 (退出码, stdout, stderr)；默认不设 PDFCLI，模拟「机器上没有 workbuddy-pdf」。"""
    e = dict(os.environ)
    e.pop("PDFCLI", None)
    e["PYTHONIOENCODING"] = "utf-8"
    if env:
        e.update(env)
    p = subprocess.run([sys.executable, script or PDFCLI_PY] + args, capture_output=True,
                       text=True, encoding="utf-8", errors="replace", env=e, cwd=cwd)
    return p.returncode, p.stdout or "", p.stderr or ""


class TestPdfcliPyEngine(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="pdfcli_py_")
        # 中文目录名，顺便证明中文输入/输出路径都能跑
        self.d = os.path.join(self.tmp, "中文 目录")
        os.makedirs(self.d)
        self.pdf = os.path.join(self.d, "测试课件.pdf")
        make_pdf(self.pdf, 3, "LectureToken")
        self.base_env = dict(os.environ)
        self.base_env.pop("PDFCLI", None)
        self.base_env["PYTHONIOENCODING"] = "utf-8"

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def run_cli(self, args, env=None, cwd=None, script=None):
        e = dict(self.base_env)
        if env:
            e.update(env)
        p = subprocess.run([sys.executable, script or PDFCLI_PY] + args, capture_output=True,
                           text=True, encoding="utf-8", errors="replace", env=e,
                           cwd=cwd or self.tmp)
        return p.returncode, p.stdout or "", p.stderr or ""

    # ---------- md ----------
    def test_md_has_page_markers_and_text(self):
        out = os.path.join(self.d, "courseware.md")
        rc, so, se = self.run_cli([self.pdf, out, "-f", "md", "-q"])
        self.assertEqual(rc, 0, se)
        with open(out, encoding="utf-8") as f:
            text = f.read()
        self.assertEqual(text.count("<!-- Page "), 3, text[:200])
        for i in (1, 2, 3):
            self.assertIn("<!-- Page %d -->" % i, text)
        self.assertIn("LectureToken", text)
        self.assertIn("12345", text)

    def test_md_output_is_utf8(self):
        out = os.path.join(self.d, "courseware.md")
        rc, so, se = self.run_cli([self.pdf, out, "-f", "md", "-q"])
        self.assertEqual(rc, 0, se)
        with open(out, "rb") as fh:
            raw = fh.read()
        self.assertTrue(raw.decode("utf-8"))
        self.assertNotIn(bytes([0xef, 0xbf, 0xbd]), raw)

    # ---------- txt ----------
    def test_txt_non_empty(self):
        out = os.path.join(self.d, "courseware.txt")
        rc, so, se = self.run_cli([self.pdf, out, "-f", "txt", "-q"])
        self.assertEqual(rc, 0, se)
        with open(out, encoding="utf-8") as fh:
            text = fh.read()
        self.assertTrue(text.strip())
        self.assertIn("LectureToken", text)
        self.assertIn("=== Page 1 ===", text)

    # ---------- png ----------
    def test_png_dpi72_three_files(self):
        outdir = os.path.join(self.d, "pages")
        rc, so, se = self.run_cli([self.pdf, outdir, "-f", "png", "--dpi", "72", "-q"])
        self.assertEqual(rc, 0, se)
        for i in (1, 2, 3):
            p = os.path.join(outdir, "page-%04d.png" % i)
            self.assertTrue(os.path.isfile(p), p)
            self.assertGreater(os.path.getsize(p), 0, p)

    def test_png_default_dpi_creates_dir(self):
        outdir = os.path.join(self.d, "新建目录")
        rc, so, se = self.run_cli([self.pdf, outdir, "-f", "png", "-q"])
        self.assertEqual(rc, 0, se)
        self.assertTrue(os.path.isdir(outdir))
        self.assertEqual(len([n for n in os.listdir(outdir) if n.endswith(".png")]), 3)

    def test_split_single_page_pdfs(self):
        outdir = os.path.join(self.d, "split")
        rc, so, se = self.run_cli([self.pdf, outdir, "-f", "split", "-q"])
        self.assertEqual(rc, 0, se)
        for i in (1, 2, 3):
            p = os.path.join(outdir, "page-%04d.pdf" % i)
            self.assertTrue(os.path.isfile(p), p)
            self.assertGreater(os.path.getsize(p), 0, p)

    # ---------- 错误处理 ----------
    def test_missing_input_nonzero(self):
        out = os.path.join(self.d, "x.md")
        rc, so, se = self.run_cli([os.path.join(self.d, "没有这个.pdf"), out, "-f", "md"])
        self.assertNotEqual(rc, 0)
        self.assertIn("不存在", so + se)

    def test_broken_input_nonzero(self):
        bad = os.path.join(self.d, "坏的.pdf")
        with open(bad, "w", encoding="utf-8") as f:
            f.write("this is not a pdf at all")
        out = os.path.join(self.d, "y.md")
        rc, so, se = self.run_cli([bad, out, "-f", "md"])
        self.assertNotEqual(rc, 0)
        self.assertIn("pdfcli_py", (so + se).lower())

    def test_unsupported_format_explicit_error(self):
        out = os.path.join(self.d, "z.jpg")
        rc, so, se = self.run_cli([self.pdf, out, "-f", "jpg"])
        self.assertNotEqual(rc, 0)
        self.assertIn("只支持", so + se)

    # ---------- 不依赖任何 exe ----------
    def test_works_without_any_exe(self):
        empty_home = os.path.join(self.tmp, "empty_home")
        os.makedirs(empty_home, exist_ok=True)
        out = os.path.join(self.d, "noexe.md")
        rc, so, se = self.run_cli([self.pdf, out, "-f", "md", "-q"],
                                  env={"HOME": empty_home, "USERPROFILE": empty_home,
                                       "HOMEDRIVE": "", "HOMEPATH": ""})
        self.assertEqual(rc, 0, se)
        with open(out, encoding="utf-8") as fh:
            text = fh.read()
        self.assertEqual(text.count("<!-- Page "), 3)
        self.assertIn("LectureToken", text)

    def test_help_works(self):
        rc, so, se = self.run_cli(["--help"])
        self.assertEqual(rc, 0, se)
        self.assertIn("pdfcli_py", so)
        self.assertIn("PyMuPDF", so)


class TestPdfcliExeFileUntouched(unittest.TestCase):
    """pdfcli.py 必须保持「只转发 workbuddy-pdf」的原样，不做引擎分流。"""

    def test_pdfcli_py_has_no_engine_switch(self):
        src = open(PDFCLI_EXE, encoding="utf-8").read()
        self.assertNotIn("LECTURE_PDF_ENGINE", src)
        self.assertNotIn("pymupdf", src)
        self.assertNotIn("import fitz", src)
        self.assertIn("workbuddy-pdf", src)

    def test_pdfcli_py_still_calls_find_cli(self):
        src = open(PDFCLI_EXE, encoding="utf-8").read()
        self.assertIn("cli = find_cli()", src)
        self.assertIn("subprocess.run([cli, inp, out] + rest)", src)

    def test_pdfcli_exe_path_still_works(self):
        home = os.path.expanduser("~")
        exe = os.path.join(home, ".workbuddy", "external-packages", "pdf-cli", "workbuddy-pdf.exe")
        if not os.path.isfile(exe):
            self.skipTest("本机没有 workbuddy-pdf.exe，跳过 exe 路回归")
        tmp = tempfile.mkdtemp(prefix="pdfcli_exe_")
        try:
            pdf = os.path.join(tmp, "a.pdf")
            make_pdf(pdf, 2, "ExeToken")
            out = os.path.join(tmp, "a.md")
            rc, so, se = run_cli([pdf, out, "-f", "md", "-q"], script=PDFCLI_EXE, cwd=tmp)
            self.assertEqual(rc, 0, se)
            with open(out, encoding="utf-8") as fh:
                text = fh.read()
            self.assertEqual(text.count("<!-- Page "), 2, text[:200])
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    unittest.main(verbosity=2)
