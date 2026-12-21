"""End-to-end tests for the Phase 1 application workflow:
fill-form -> review queue -> open-browser -> approve -> mark_submitted -> tracker.csv.
Uses isolated temporary directories and a fake browser worker matching browser_worker.py;
never touches LIVE/DEV data.
"""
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


FAKE_WORKER = '''
import json, os, sys
for line in sys.stdin:
    req = json.loads(line)
    req_id = req.get("id")
    cmd = req.get("cmd")
    args = req.get("args") or {}
    mode = os.environ.get("HF_FAKE_MODE", "normal")
    if cmd == "start":
        res = {"url": args.get("url") or "about:blank", "tab_index": 0}
    elif cmd == "new_tab":
        url = args.get("url") or ""
        if mode == "nav_fail":
            print(json.dumps({"id": req_id, "ok": False, "error": "net::ERR_NAME_NOT_RESOLVED"}), flush=True)
            continue
        res = {"tab_index": 1, "url": url, "title": "Apply - Acme"}
    elif cmd == "switch_tab":
        res = {"tab_index": int(args.get("tab_index") or 0), "url": "https://jobs.example.com/apply", "title": "Apply - Acme"}
    elif cmd == "inspect":
        if mode == "captcha":
            res = {
                "url": "https://jobs.example.com/apply",
                "title": "Verify you are human",
                "forms": [],
                "links": [],
                "signals": {"captcha_detected": True, "login_detected": False},
            }
        else:
            res = {
                "url": "https://jobs.example.com/apply",
                "title": "Apply - Acme",
                "forms": [{"action": "/submit", "method": "post", "fields": [
                    {"selector": "#name", "name": "name", "type": "text", "label": "Full Name", "required": True, "is_submit": False},
                    {"selector": "#email", "name": "email", "type": "email", "label": "Email", "required": True, "is_submit": False},
                    {"selector": "#cv", "name": "cv", "type": "file", "label": "Resume / CV", "required": True, "is_submit": False},
                    {"selector": "#why", "name": "why", "type": "textarea", "label": "Why do you want to join Acme?", "required": True, "is_submit": False},
                ]}],
                "links": [],
                "signals": {"captcha_detected": False, "login_detected": False},
            }
    elif cmd in ("fill", "upload_file", "navigate"):
        res = {"ok": True}
    elif cmd == "close":
        print(json.dumps({"id": req_id, "ok": True, "result": {"closed": True}}), flush=True)
        break
    else:
        res = {}
    print(json.dumps({"id": req_id, "ok": True, "result": res}), flush=True)
'''


class ApplicationWorkflowE2ETests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name) / "data"
        self.data.mkdir(parents=True)
        self.home = Path(self.tmp.name) / "home"
        self.home.mkdir(parents=True)
        self.worker = Path(self.tmp.name) / "fake_worker.py"
        self.worker.write_text(FAKE_WORKER, encoding="utf-8")

        (self.data / "profile.yml").write_text(
            "name: Ada Lovelace\nfull_name: Ada Lovelace\nemail: ada@example.com\n", encoding="utf-8"
        )
        (self.data / "career-context.md").write_text(
            "# Career Context\n- Name: Ada Lovelace\n- Full name: Ada Lovelace\n- Email: ada@example.com\n", encoding="utf-8"
        )
        automation.save_automation(self.data, {"permissions": {"fill_application_forms": "automatic"}})
        (self.data / "tracker.csv").write_text(
            "date_found,company,role,source,url,score,gate_result,status,date_applied,outcome,date_outcome,notes\n"
            "2026-12-21,Acme,Staff Engineer,company-site,https://jobs.example.com/apply,8.5,pass,found,,,,\n",
            encoding="utf-8",
        )
        cv_dir = self.data / "cv"
        cv_dir.mkdir()
        (cv_dir / "ada.pdf").write_bytes(b"%PDF-1.4\n")

        self.old_env = {k: os.environ.get(k) for k in ("HOME", "XDG_CONFIG_HOME", "HIREFRAME_BROWSER_WORKER", "HF_FAKE_MODE")}
        os.environ["HOME"] = str(self.home)
        os.environ["XDG_CONFIG_HOME"] = str(self.home / ".config")
        os.environ["HIREFRAME_BROWSER_WORKER"] = str(self.worker)
        os.environ.pop("HF_FAKE_MODE", None)

        self.token = "test-token-e2e"
        serve.Handler.data_dir = str(self.data)
        serve.Handler.token = self.token
        self.srv = serve._HireframeHTTPServer(("127.0.0.1", 0), serve.Handler)
        self.port = self.srv.server_address[1]
        serve.Handler.port = self.port
        self.thread = threading.Thread(target=self.srv.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        browser_runtime.BROWSER.stop_all()
        self.srv.shutdown()
        self.srv.server_close()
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
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.status, json.loads(r.read().decode("utf-8"))

    def test_end_to_end_fill_review_open_and_mark_submitted(self):
        code, fill_res = self.call(
            "opportunities/fill-form",
            method="POST",
            body={
                "company": "Acme",
                "role": "Staff Engineer",
                "url": "https://jobs.example.com/apply",
                "cv_path": "cv/ada.pdf",
                "headless": True,
            },
        )
        self.assertEqual(code, 200)
        self.assertTrue(fill_res["ok"], fill_res)
        item = fill_res["item"]
        self.assertGreaterEqual(len(item["filled"]), 2, item)
        self.assertTrue(any(f["field"] == "Why do you want to join Acme?" for f in item["needs_you"]))
        self.assertIn("submit_application", item["blocked_actions"])

        code, rev = self.call("review")
        self.assertEqual(code, 200)
        self.assertEqual(len(rev["items"]), 1)
        qitem = rev["items"][0]
        rid = qitem["id"]
        self.assertEqual(qitem["stage"], "partially_filled")
        self.assertEqual(qitem["form_fields_seen"], 4)
        self.assertEqual(qitem["tab_index"], 1)

        # Tracker must NOT be marked applied before explicit human confirmation.
        self.assertNotIn(",applied,", (self.data / "tracker.csv").read_text(encoding="utf-8"))

        code, opened = self.call(f"review/{rid}/open-browser", method="POST", body={})
        self.assertEqual(code, 200)
        self.assertTrue(opened["ok"])
        self.assertIn(opened["session"]["status"], ("ready", "running"))

        code, app_res = self.call(f"review/{rid}/approve", method="POST", body={"actor": "user", "confirm": True})
        self.assertEqual(code, 200)
        self.assertEqual(app_res["item"]["status"], "approved")

        code, sub_res = self.call(f"review/{rid}/mark_submitted", method="POST", body={"actor": "user", "confirm": True})
        self.assertEqual(code, 200)
        self.assertEqual(sub_res["item"]["status"], "submitted")

        tracker = (self.data / "tracker.csv").read_text(encoding="utf-8")
        self.assertIn("applied", tracker)

    def test_missing_profile_info_never_fabricated(self):
        (self.data / "profile.yml").write_text("", encoding="utf-8")
        (self.data / "career-context.md").write_text("# Career Context\n", encoding="utf-8")
        code, fill_res = self.call(
            "opportunities/fill-form",
            method="POST",
            body={
                "company": "Acme",
                "role": "Staff Engineer",
                "url": "https://jobs.example.com/apply",
                "headless": True,
            },
        )
        self.assertEqual(code, 200)
        self.assertTrue(fill_res["ok"])
        item = fill_res["item"]
        self.assertEqual(len(item["filled"]), 0)
        self.assertGreaterEqual(len(item["needs_you"]) + len(item["left_blank"]), 3)

    def test_captcha_and_login_become_manual_handoff(self):
        os.environ["HF_FAKE_MODE"] = "captcha"
        code, fill_res = self.call(
            "opportunities/fill-form",
            method="POST",
            body={
                "company": "Acme",
                "role": "Staff Engineer",
                "url": "https://jobs.example.com/apply",
                "headless": True,
            },
        )
        self.assertEqual(code, 200)
        self.assertTrue(fill_res["ok"])
        item = fill_res["item"]
        self.assertEqual(item["status"], "manual_handoff")
        self.assertEqual(len(item["filled"]), 0)
        self.assertTrue(item["handoff"])

    def test_navigation_failure_and_interrupted_session_recovery(self):
        os.environ["HF_FAKE_MODE"] = "nav_fail"
        code, fill_res = self.call(
            "opportunities/fill-form",
            method="POST",
            body={
                "company": "Acme",
                "role": "Staff Engineer",
                "url": "https://jobs.example.com/apply",
                "headless": True,
            },
        )
        self.assertEqual(code, 200)
        self.assertTrue(fill_res["ok"])
        item = fill_res["item"]
        self.assertEqual(item["status"], "manual_handoff")
        self.assertEqual(item["stage"], "not_opened")

        # Simulate interrupted browser session: stop browser, then open-browser should recover cleanly.
        browser_runtime.BROWSER.stop_all()
        os.environ.pop("HF_FAKE_MODE", None)
        rid = fill_res["review_item"]["id"]
        code, opened = self.call(f"review/{rid}/open-browser", method="POST", body={})
        self.assertEqual(code, 200)
        self.assertTrue(opened["ok"])
        self.assertIn(opened["session"]["status"], ("ready", "running"))


if __name__ == "__main__":
    unittest.main()
