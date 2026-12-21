"""Real Playwright browser integration test for Phase 1.
Serves a realistic HTML application form on localhost, runs POST /api/opportunities/fill-form
with real Playwright Chromium (headless), and verifies:
- DOM fields are inspected and verified profile fields + CV are filled
- Judgement question is left for the user in needs_you
- Submit button is NEVER clicked (0 POSTs to /submit)
- review_queue persists stage='partially_filled' and form_fields_seen >= 4
Uses isolated temporary directories; never touches LIVE/DEV data.
"""
import http.server
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import automation
import browser_runtime
import serve


FORM_HTML = """<!doctype html>
<html>
<head><title>Apply - Acme</title></head>
<body>
  <h1>Staff Engineer at Acme</h1>
  <form action="/submit" method="post" enctype="multipart/form-data">
    <label for="name">Full Name</label>
    <input id="name" name="name" type="text" required />

    <label for="email">Email</label>
    <input id="email" name="email" type="email" required />

    <label for="cv">Resume / CV</label>
    <input id="cv" name="cv" type="file" required />

    <label for="why">Why do you want to join Acme?</label>
    <textarea id="why" name="why" required></textarea>

    <button id="submit" type="submit">Submit application</button>
  </form>
</body>
</html>
"""


class RealBrowserWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name) / "data"
        self.data.mkdir(parents=True)
        self.home = Path(self.tmp.name) / "home"
        self.home.mkdir(parents=True)

        (self.data / "profile.yml").write_text(
            "name: Ada Lovelace\nfull_name: Ada Lovelace\nemail: ada@example.com\n", encoding="utf-8"
        )
        (self.data / "career-context.md").write_text(
            "# Career Context\n- Name: Ada Lovelace\n- Full name: Ada Lovelace\n- Email: ada@example.com\n",
            encoding="utf-8",
        )
        (self.data / "tracker.csv").write_text(
            "date_found,company,role,source,url,score,gate_result,status,date_applied,outcome,date_outcome,notes\n"
            "2026-12-21,Acme,Staff Engineer,company-site,http://127.0.0.1/apply,8.5,pass,found,,,,\n",
            encoding="utf-8",
        )
        cv_dir = self.data / "cv"
        cv_dir.mkdir()
        (cv_dir / "ada.pdf").write_bytes(b"%PDF-1.4\n")
        automation.save_automation(self.data, {"permissions": {"fill_application_forms": "automatic"}})

        self.old_env = {k: os.environ.get(k) for k in ("HOME", "XDG_CONFIG_HOME", "HIREFRAME_BROWSER_WORKER", "PLAYWRIGHT_BROWSERS_PATH")}
        if "PLAYWRIGHT_BROWSERS_PATH" not in os.environ:
            os.environ["PLAYWRIGHT_BROWSERS_PATH"] = os.path.expanduser("~/Library/Caches/ms-playwright")
        os.environ["HOME"] = str(self.home)
        os.environ["XDG_CONFIG_HOME"] = str(self.home / ".config")
        os.environ.pop("HIREFRAME_BROWSER_WORKER", None)

        self.submit_hits = []
        hits_ref = self.submit_hits

        class FormHandler(http.server.BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                pass

            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(FORM_HTML.encode("utf-8"))

            def do_POST(self):
                hits_ref.append(self.path)
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"submitted")

        self.form_srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), FormHandler)
        self.form_port = self.form_srv.server_address[1]
        threading.Thread(target=self.form_srv.serve_forever, daemon=True).start()

        self.token = "test-token-real"
        serve.Handler.data_dir = str(self.data)
        serve.Handler.token = self.token
        self.srv = serve._HireframeHTTPServer(("127.0.0.1", 0), serve.Handler)
        self.port = self.srv.server_address[1]
        serve.Handler.port = self.port
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def tearDown(self):
        browser_runtime.BROWSER.stop_all()
        self.srv.shutdown()
        self.srv.server_close()
        self.form_srv.shutdown()
        self.form_srv.server_close()
        for k, v in self.old_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self.tmp.cleanup()

    def test_real_playwright_inspects_and_fills_without_submitting(self):
        rt = browser_runtime.detect_runtime()
        if not rt.get("available"):
            self.skipTest(f"Playwright unavailable: {rt.get('reason')}")

        apply_url = f"http://127.0.0.1:{self.form_port}/apply"
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/api/opportunities/fill-form",
            method="POST",
            headers={
                "Origin": f"http://127.0.0.1:{self.port}",
                "X-Hireframe-Token": self.token,
                "Content-Type": "application/json",
            },
            data=json.dumps({
                "company": "Acme",
                "role": "Staff Engineer",
                "url": apply_url,
                "cv_path": "cv/ada.pdf",
                "headless": True,
            }).encode("utf-8"),
        )
        with urllib.request.urlopen(req, timeout=45) as r:
            res = json.loads(r.read().decode("utf-8"))

        self.assertTrue(res["ok"], res)
        item = res["item"]
        self.assertGreaterEqual(len(item["filled"]), 2, item)
        self.assertTrue(any(f["field"] == "Why do you want to join Acme?" for f in item["needs_you"]), item)
        self.assertEqual(self.submit_hits, [], "Submit button must never be clicked")

        qitem = res["review_item"]
        self.assertEqual(qitem["stage"], "partially_filled")
        self.assertGreaterEqual(qitem["form_fields_seen"], 4)


if __name__ == "__main__":
    unittest.main()
