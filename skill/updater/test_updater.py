# -*- coding: utf-8 -*-
"""独立更新器测试（不依赖讲义主程序）：版本比较、清单读取、下载校验、防坏包、失败不崩。"""
import hashlib
import http.server
import json
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import core  # noqa: E402

PAYLOAD = b'PK fake update payload 0123456789' * 100
GOOD_SHA = hashlib.sha256(PAYLOAD).hexdigest()


class _H(http.server.BaseHTTPRequestHandler):
    manifest = {}
    payload = PAYLOAD
    hits = {'manifest': 0, 'asset': 0}

    def log_message(self, *a):
        pass

    def do_GET(self):
        if self.path.startswith('/latest.json'):
            self.hits['manifest'] += 1
            kb = json.dumps(self.manifest).encode('utf-8')
            self.send_response(200); self.send_header('Content-Type', 'application/json'); self.send_header('Content-Length', str(len(kb))); self.end_headers(); self.wfile.write(kb)
        elif self.path.startswith('/update.zip'):
            self.hits['asset'] += 1
            self.send_response(200); self.send_header('Content-Type', 'application/zip'); self.send_header('Content-Length', str(len(self.payload))); self.end_headers(); self.wfile.write(self.payload)
        else:
            self.send_response(404); self.end_headers()


class UpdaterTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.srv = http.server.ThreadingHTTPServer(('127.0.0.1', 0), _H)
        cls.port = cls.srv.server_address[1]
        cls.feed = 'http://127.0.0.1:%d/latest.json' % cls.port
        threading.Thread(target=cls.srv.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.srv.shutdown()

    def setUp(self):
        _H.payload = PAYLOAD; _H.hits = {'manifest': 0, 'asset': 0}
        _H.manifest = {
            'version': '2026.12.26.2', 'published_at': '2026-12-26T21:00:00+08:00',
            'notes': ['公式排版更新', '取消英文题干'],
            'assets': {'patch': {'url': 'http://127.0.0.1:%d/update.zip' % self.port, 'sha256': GOOD_SHA, 'size': len(PAYLOAD), 'name': 'update.zip'}},
        }

    def test_version_compare(self):
        self.assertGreater(core.version_key('2026.12.26.2'), core.version_key('2026.12.26.1'))
        self.assertEqual(core.version_key('1.0.0'), core.version_key('1.0'))
        self.assertEqual(core._compare('2026.12.26.1', '2026.12.26.1'), 0)
        self.assertLess(core.version_key('1.0.9'), core.version_key('1.0.10'))

    def test_disabled_without_feed(self):
        r = core.check_for_update('2026.12.26.1', config={'feed_url': ''})
        self.assertTrue(r['ok']); self.assertFalse(r['enabled']); self.assertFalse(r['update_available'])

    def test_check_newer_equal_older(self):
        r = core.check_for_update('2026.12.26.1', feed_url=self.feed)
        self.assertTrue(r['ok']); self.assertTrue(r['update_available']); self.assertEqual(r['latest'], '2026.12.26.2')
        self.assertIn('公式排版更新', r['notes']); self.assertIn('patch', r['assets'])
        r2 = core.check_for_update('2026.12.26.2', feed_url=self.feed)
        self.assertTrue(r2['ok']); self.assertFalse(r2['update_available'])
        r3 = core.check_for_update('2027.1.1', feed_url=self.feed)
        self.assertFalse(r3['update_available'])

    def test_check_failure_soft(self):
        r = core.check_for_update('2026.12.26.1', feed_url='http://127.0.0.1:1/latest.json', timeout=1)
        self.assertFalse(r['ok']); self.assertFalse(r['update_available'])
        r2 = core.check_for_update('2026.12.26.1', feed_url='http://example.com/latest.json')
        self.assertFalse(r2['ok']); self.assertIn('https', r2['error'])

    def test_download_ok_and_verify(self):
        with tempfile.TemporaryDirectory() as td:
            res = core.download_asset(_H.manifest['assets']['patch'], td, progress=lambda got, total: None)
            self.assertTrue(res['ok']); self.assertEqual(res['sha256'], GOOD_SHA); self.assertEqual(res['size'], len(PAYLOAD))
            self.assertTrue(Path(res['path']).is_file()); self.assertFalse(Path(res['path'] + '.part').exists())
            self.assertEqual(Path(res['path']).read_bytes(), PAYLOAD)

    def test_download_bad_hash_rejected(self):
        bad = dict(_H.manifest['assets']['patch']); bad['sha256'] = '0' * 64
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(core.UpdateError):
                core.download_asset(bad, td)
            self.assertEqual(os.listdir(td), [])

    def test_download_size_mismatch_rejected(self):
        bad = dict(_H.manifest['assets']['patch']); bad['size'] = len(PAYLOAD) + 1
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(core.UpdateError):
                core.download_asset(bad, td)
            self.assertEqual(os.listdir(td), [])

    def test_download_requires_sha_and_valid_scheme(self):
        with tempfile.TemporaryDirectory() as td:
            with self.assertRaises(core.UpdateError):
                core.download_asset({'url': 'https://example.com/a.zip'}, td)
            with self.assertRaises(core.UpdateError):
                core.download_asset({'url': 'http://example.com/a.zip', 'sha256': GOOD_SHA}, td)
            with self.assertRaises(core.UpdateError):
                core.download_asset({'url': 'file:///C:/a.zip', 'sha256': GOOD_SHA}, td)

    def test_choose_asset_prefers_patch(self):
        r = core.check_for_update('2026.12.26.1', feed_url=self.feed)
        key, a = core.choose_asset(r)
        self.assertEqual(key, 'patch')

    def test_cleanup_old_artifacts_on_version_change(self):
        with tempfile.TemporaryDirectory() as td:
            rt = Path(td)
            upd = rt / 'updates'; upd.mkdir()
            (upd / 'old.zip').write_bytes(b'old')
            (upd / 'old.part').write_bytes(b'old')
            (upd / 'apply_old').mkdir(); (upd / 'apply_old' / 'x.txt').write_text('x')
            (upd / 'apply.log').write_text('log')
            (rt / 'tasks').mkdir(); (rt / 'tasks' / 'keep.txt').write_text('keep')
            (rt / 'settings.json').write_text('{}')
            b1 = rt / '_patch_backup_20260101-000000'; b2 = rt / '_patch_backup_20260102-000000'
            b1.mkdir(); b2.mkdir(); os.utime(b1, (1000, 1000)); os.utime(b2, (2000, 2000))
            r = core.cleanup_old_artifacts(rt, '2026.12.26.10')
            self.assertFalse(r['skipped'])
            self.assertFalse((upd / 'old.zip').exists()); self.assertFalse((upd / 'old.part').exists())
            self.assertFalse((upd / 'apply_old').exists()); self.assertTrue((upd / 'apply.log').exists())
            self.assertTrue((rt / 'tasks' / 'keep.txt').exists()); self.assertTrue((rt / 'settings.json').exists())
            self.assertTrue(b2.exists()); self.assertFalse(b1.exists())
            self.assertEqual((upd / '.cleaned_version').read_text().strip(), '2026.12.26.10')
            # 同一版本内不删待安装的已下载包
            (upd / 'pending.zip').write_bytes(b'new')
            r2 = core.cleanup_old_artifacts(rt, '2026.12.26.10')
            self.assertTrue(r2['skipped']); self.assertTrue((upd / 'pending.zip').exists())
            # 升到下一版时清掉上一版下载包
            r3 = core.cleanup_old_artifacts(rt, '2026.12.26.11')
            self.assertFalse(r3['skipped']); self.assertFalse((upd / 'pending.zip').exists()); self.assertTrue(b2.exists())


if __name__ == '__main__':
    unittest.main(verbosity=2)
