#!/usr/bin/env python3
"""Synthetic tests that Chrome/CDP browser capabilities fail safely when the
runtime or an authenticated session is unavailable. No browser is launched."""
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import browser_runtime  # noqa: E402


class BrowserCdpSafetyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name) / "data"
        self.data.mkdir()
        self._orig_env = {k: os.environ.get(k) for k in ("HIREFRAME_BROWSER_WORKER", "HIREFRAME_BROWSER_WORKER_PYTHON")}
        for k in self._orig_env:
            os.environ.pop(k, None)

    def tearDown(self):
        for k, v in self._orig_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        browser_runtime.BROWSER.stop_all()
        self.tmp.cleanup()

    def test_detect_cdp_unavailable_when_no_endpoint(self):
        with mock.patch("urllib.request.urlopen", side_effect=OSError("connection refused")):
            res = browser_runtime.detect_cdp("http://127.0.0.1:9222")
        self.assertFalse(res["available"])
        self.assertTrue(res["reason"])
        self.assertIn("remote-debugging-port", res["instructions"])

    def test_detect_cdp_rejects_non_loopback_url(self):
        res = browser_runtime.detect_cdp("https://example.com:9222")
        self.assertFalse(res["available"])
        self.assertIn("loopback", res["reason"])

    def test_start_requires_authenticated_raises_without_cdp(self):
        with self.assertRaises(browser_runtime.BrowserRuntimeError) as ctx:
            browser_runtime.BROWSER.start(self.data, require_authenticated=True)
        self.assertEqual(ctx.exception.error_code, "authenticated_browser_unavailable")

    def test_start_requires_authenticated_raises_when_cdp_down(self):
        with mock.patch("urllib.request.urlopen", side_effect=OSError("connection refused")):
            with self.assertRaises(browser_runtime.BrowserRuntimeError) as ctx:
                browser_runtime.BROWSER.start(self.data, require_authenticated=True, cdp_url="http://127.0.0.1:9222")
        self.assertEqual(ctx.exception.error_code, "authenticated_browser_unavailable")

    def test_export_pdf_fails_safely_when_not_running(self):
        with self.assertRaises(browser_runtime.BrowserRuntimeError) as ctx:
            browser_runtime.BROWSER.export_pdf(self.data, self.data / "out.pdf")
        self.assertEqual(ctx.exception.error_code, "not_running")

    def test_upload_file_fails_safely_when_not_running(self):
        with self.assertRaises(browser_runtime.BrowserRuntimeError) as ctx:
            browser_runtime.BROWSER.upload_file(self.data, "#cv", self.data / "cv" / "x.pdf")
        self.assertEqual(ctx.exception.error_code, "not_running")

    def test_new_tab_fails_safely_when_not_running(self):
        with self.assertRaises(browser_runtime.BrowserRuntimeError) as ctx:
            browser_runtime.BROWSER.new_tab(self.data, "https://example.com")
        self.assertEqual(ctx.exception.error_code, "not_running")


if __name__ == "__main__":
    unittest.main()