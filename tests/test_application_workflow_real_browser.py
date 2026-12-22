"""Real Playwright browser integration tests for Hireframe:
1. Master-CV tailoring + Direct Form (multi-word name, email, phone, CV upload) + Post-fill DOM verification + Restart Rehydration.
2. Iframe-embedded Form (Greenhouse pattern).
3. Browser preference (hireframe_browser vs my_browser honest block).
4. Missing master CV / job description honest reporting.
Uses isolated temporary directories; never touches LIVE/DEV data.
"""
import hashlib
import http.server
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.request
import zipfile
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
    <label for="first_name">First Name</label>
    <input id="first_name" name="first_name" type="text" required />

    <label for="last_name">Last Name</label>
    <input id="last_name" name="last_name" type="text" required />

    <label for="email">Email</label>
    <input id="email" name="email" type="email" required />

    <label for="phone">Phone</label>
    <input id="phone" name="phone" type="tel" required />

    <label for="cv">Resume / CV</label>
    <input id="cv" name="cv" type="file" required />

    <label for="why">Why do you want to join Acme?</label>
    <textarea id="why" name="why" required></textarea>

    <button id="submit" type="submit">Submit application</button>
  </form>
</body>
</html>
"""

IFRAME_PARENT_HTML = """<!doctype html>
<html>
<head><title>Careers - Embedded ATS</title></head>
<body>
  <h1>Apply via Embedded Form</h1>
  <iframe id="ats-frame" src="/embed-form" width="800" height="600"></iframe>
</body>
</html>
"""


def _write_master_docx(path: Path):
    doc_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        '<w:body><w:p><w:r><w:t>María García López — {{TARGET_ROLE}} at {{COMPANY}}</w:t></w:r></w:p>'
        '<w:p><w:r><w:t>{{SUMMARY}}</w:t></w:r></w:p></w:body></w:document>'
    )
    ct_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        '</Types>'
    )
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("[Content_Types].xml", ct_xml)
        z.writestr("word/document.xml", doc_xml)


class RealBrowserWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name) / "data"
        self.data.mkdir(parents=True)
        self.home = Path(self.tmp.name) / "home"
        self.home.mkdir(parents=True)

        (self.data / "profile.yml").write_text(
            "name: María García López\nfirst_name: María\nlast_name: García López\nemail: maria@example.com\nphone: '+34 600 123 456'\n",
            encoding="utf-8",
        )
        (self.data / "career-context.md").write_text(
            "# Career Context\n"
            "- Name: María García López\n"
            "- First name: María\n"
            "- Last name: García López\n"
            "- Email: maria@example.com\n"
            "- Phone: +34 600 123 456\n"
            "- Experience: 8 years building distributed Python and web systems.\n",
            encoding="utf-8",
        )
        (self.data / "tracker.csv").write_text(
            "date_found,company,role,source,url,score,gate_result,status,date_applied,outcome,date_outcome,notes\n"
            "2026-12-21,Acme,Staff Engineer,company-site,http://127.0.0.1/apply,8.5,pass,found,,,,\n",
            encoding="utf-8",
        )
        cv_dir = self.data / "cv"
        cv_dir.mkdir()
        self.master_cv = cv_dir / "master-cv.docx"
        _write_master_docx(self.master_cv)
        self.master_sha = hashlib.sha256(self.master_cv.read_bytes()).hexdigest()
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
                if self.path.startswith("/iframe-parent"):
                    self.wfile.write(IFRAME_PARENT_HTML.encode("utf-8"))
                else:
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

    def call(self, path, method="GET", body=None):
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/api/{path}",
            method=method,
            headers={
                "Origin": f"http://127.0.0.1:{self.port}",
                "X-Hireframe-Token": self.token,
                "Content-Type": "application/json",
            },
            data=json.dumps(body).encode("utf-8") if body is not None else None,
        )
        with urllib.request.urlopen(req, timeout=60) as r:
            return json.loads(r.read().decode("utf-8"))

    def test_real_playwright_master_cv_fill_verify_and_rehydrate(self):
        rt = browser_runtime.detect_runtime()
        if not rt.get("available"):
            self.skipTest(f"Playwright unavailable: {rt.get('reason')}")

        apply_url = f"http://127.0.0.1:{self.form_port}/apply"
        res = self.call(
            "opportunities/fill-form",
            method="POST",
            body={
                "company": "Acme",
                "role": "Staff Engineer",
                "url": apply_url,
                "text": "Looking for a Staff Engineer experienced in Python and distributed systems.",
                "headless": True,
            },
        )
        self.assertTrue(res["ok"], res)
        self.assertTrue(res["cv"]["ok"], res.get("cv"))
        self.assertEqual(hashlib.sha256(self.master_cv.read_bytes()).hexdigest(), self.master_sha)

        item = res["item"]
        filled_names = {f["field"] for f in item["filled"]}
        self.assertIn("First Name", filled_names)
        self.assertIn("Last Name", filled_names)
        self.assertIn("Email", filled_names)
        self.assertIn("Phone", filled_names)
        self.assertIn("Resume / CV", filled_names)
        self.assertTrue(any(f["field"] == "Why do you want to join Acme?" for f in item["needs_you"]), item)
        self.assertEqual(self.submit_hits, [], "Submit button must never be clicked")

        qitem = res["review_item"]
        self.assertEqual(qitem["stage"], "partially_filled")
        self.assertEqual(qitem["readiness"], "partially_completed")
        self.assertGreaterEqual(len(qitem.get("replay_fields") or []), 5)

        # Simulate closing browser / restarting Hireframe, then reopening: must rehydrate!
        browser_runtime.BROWSER.stop_all()
        reopened = self.call(f"review/{qitem['id']}/open-browser", method="POST", body={"headless": True})
        self.assertTrue(reopened["ok"], reopened)
        self.assertTrue(reopened["rehydrated"])
        self.assertGreaterEqual(reopened["rehydrated_fields"], 5)
        self.assertEqual(self.submit_hits, [], "Submit button must never be clicked on rehydrate")

    def test_real_playwright_iframe_embedded_form(self):
        rt = browser_runtime.detect_runtime()
        if not rt.get("available"):
            self.skipTest(f"Playwright unavailable: {rt.get('reason')}")

        iframe_url = f"http://127.0.0.1:{self.form_port}/iframe-parent"
        res = self.call(
            "opportunities/fill-form",
            method="POST",
            body={
                "company": "Acme",
                "role": "Staff Engineer",
                "url": iframe_url,
                "text": "Staff Engineer role in Python.",
                "headless": True,
            },
        )
        self.assertTrue(res["ok"], res)
        item = res["item"]
        self.assertGreaterEqual(len(item["filled"]), 5, item)
        self.assertEqual(self.submit_hits, [])

    def test_browser_preference_and_my_browser_honest_block(self):
        pref = self.call("browser/preference")
        self.assertEqual(pref["browser_mode"], "hireframe_browser")

        upd = self.call("browser/preference", method="PUT", body={"browser_mode": "my_browser", "cdp_url": "http://127.0.0.1:59999"})
        self.assertEqual(upd["browser_mode"], "my_browser")

        apply_url = f"http://127.0.0.1:{self.form_port}/apply"
        res = self.call("opportunities/fill-form", method="POST", body={"company": "Acme", "role": "Staff Engineer", "url": apply_url, "headless": True})
        self.assertFalse(res["ok"])
        self.assertIn("Blocked", res.get("skipped", ""))

    def test_prepare_cv_requires_master_and_job_text(self):
        res = self.call("opportunities/prepare-cv", method="POST", body={"company": "Acme", "role": "Staff Engineer"})
        self.assertFalse(res["ok"])
        self.assertIn("job description text", res["error"])


if __name__ == "__main__":
    unittest.main()
