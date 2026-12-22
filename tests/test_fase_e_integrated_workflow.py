"""Phase E: Integrated workflow test (daily_engine -> CV tailoring -> Playwright form fill ->
interactive agent_sessions question/reply -> review_queue -> approve & mark_submitted -> tracker.csv).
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
import daily_engine
import serve


def _write_master(path: Path):
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("[Content_Types].xml", '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="xml" ContentType="application/xml"/></Types>')
        z.writestr("word/document.xml", '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>Ada Lovelace</w:t></w:r></w:p></w:body></w:document>')


FORM_HTML = """<!doctype html>
<html><body>
  <form action="/submit" method="post">
    <label for="fn">First Name</label><input id="fn" type="text" required/>
    <label for="ln">Last Name</label><input id="ln" type="text" required/>
    <label for="em">Email</label><input id="em" type="email" required/>
    <label for="cv">Resume / CV</label><input id="cv" type="file" required/>
    <label for="why">Why do you want to join Acme?</label><textarea id="why" required></textarea>
    <button type="submit">Submit</button>
  </form>
</body></html>
"""


class FaseEIntegratedWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name) / "data"
        (self.data / "cv").mkdir(parents=True)
        (self.data / "career-context.md").write_text(
            "# Career Context\n- Name: Ada Lovelace\n- First name: Ada\n- Last name: Lovelace\n- Email: ada@example.com\n",
            encoding="utf-8",
        )
        (self.data / "profile.yml").write_text("apply_threshold: 4.0\n", encoding="utf-8")
        (self.data / "tracker.csv").write_text(
            "date_found,company,role,source,url,score,gate_result,status,date_applied,outcome,date_outcome,notes\n",
            encoding="utf-8",
        )
        self.master = self.data / "cv" / "master-cv.docx"
        _write_master(self.master)
        self.master_sha = hashlib.sha256(self.master.read_bytes()).hexdigest()
        automation.save_automation(self.data, {"level": 3, "permissions": {"generate_cv_drafts": "automatic", "fill_application_forms": "automatic"}})

        self.old_env = {k: os.environ.get(k) for k in ("HOME", "XDG_CONFIG_HOME", "HIREFRAME_BROWSER_WORKER", "PLAYWRIGHT_BROWSERS_PATH")}
        if "PLAYWRIGHT_BROWSERS_PATH" not in os.environ:
            os.environ["PLAYWRIGHT_BROWSERS_PATH"] = os.path.expanduser("~/Library/Caches/ms-playwright")
        os.environ["HOME"] = self.tmp.name
        os.environ["XDG_CONFIG_HOME"] = str(Path(self.tmp.name) / ".config")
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

        self.form_srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), FormHandler)
        self.form_port = self.form_srv.server_address[1]
        threading.Thread(target=self.form_srv.serve_forever, daemon=True).start()

        self.token = "tok-fase-e"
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
            headers={"Origin": f"http://127.0.0.1:{self.port}", "X-Hireframe-Token": self.token, "Content-Type": "application/json"},
            data=json.dumps(body).encode("utf-8") if body is not None else None,
        )
        with urllib.request.urlopen(req, timeout=45) as r:
            return json.loads(r.read().decode("utf-8"))

    def test_integrated_scheduler_cv_browser_question_reply_and_tracker(self):
        if not browser_runtime.detect_runtime().get("available"):
            self.skipTest("Playwright Chromium not available")

        reg = {
            "routing_policy": "local_first",
            "providers": [
                {"id": "claude", "type": "cli_agent", "provider": "claude", "cli_agent": "claude", "enabled": True, "installed": True, "authenticated": True, "auth_status": "authenticated", "usable": True},
            ],
        }

        def fake_agent_runner(agent_id, prompt, workdir, repo_dir, resume_id="", model=None):
            if "cv-tailor.md" in prompt:
                out_docx = Path(workdir) / "cv" / "acme-staff-engineer-2026-12-22-tailored.docx"
                out_pdf = Path(workdir) / "cv" / "acme-staff-engineer-2026-12-22-tailored.pdf"
                _write_master(out_docx)
                out_pdf.write_bytes(b"%PDF-1.4\n% " + (b"x" * 1600) + b"\n%%EOF\n")
                return {"ok": True, "output": "CV tailored.", "provider_session_id": "sess-cv-e"}
            return {"ok": True, "output": "Form filled.\nQUESTION: Why do you want to join Acme?", "provider_session_id": "sess-app-e"}

        cand = [{
            "company": "Acme", "role": "Staff Engineer", "url": f"http://127.0.0.1:{self.form_port}/apply",
            "source": "company-site", "score": 8.5, "gate_result": "pass", "text": "Python distributed systems",
        }]
        run = daily_engine.run_daily(
            self.data, trigger="scheduler", mock_candidates=cand,
            options={"prepare_forms": True, "headless": True, "use_agent": True, "agent_runner": fake_agent_runner, "registry_override": reg, "privacy": "cloud-ok"},
        )
        self.assertEqual(run["status"], "completed", run.get("error"))
        self.assertEqual(hashlib.sha256(self.master.read_bytes()).hexdigest(), self.master_sha)

        # Review queue has prepared form with CV attached and 0 Submit hits
        rev = self.call("review")
        self.assertEqual(len(rev["items"]), 1)
        rid = rev["items"][0]["id"]
        self.assertEqual(self.submit_hits, [])

        # Agent session is waiting for user answer in Recruitment Office
        sess_res = self.call("agent-sessions")
        waiting = [s for s in sess_res["sessions"] if s["status"] == "waiting_user"]
        self.assertEqual(len(waiting), 1)
        self.assertIn("Why do you want to join Acme?", waiting[0]["pending_question"])

        # User approves -> tracker must NOT be marked applied yet; only after explicit mark_submitted
        self.call(f"review/{rid}/approve", method="POST", body={"actor": "user", "confirm": True})
        self.assertNotIn(",applied,", (self.data / "tracker.csv").read_text(encoding="utf-8"))
        self.call(f"review/{rid}/mark_submitted", method="POST", body={"actor": "user", "confirm": True})
        self.assertIn(",applied,", (self.data / "tracker.csv").read_text(encoding="utf-8"))

    def test_use_agent_without_compatible_provider_fails_explicitly_without_silent_fallback(self):
        cand = [{
            "company": "Acme", "role": "Staff Engineer", "url": f"http://127.0.0.1:{self.form_port}/apply",
            "source": "company-site", "score": 8.5, "gate_result": "pass", "text": "Python distributed systems",
        }]
        run = daily_engine.run_daily(
            self.data, trigger="scheduler", mock_candidates=cand,
            options={"prepare_forms": False, "use_agent": True, "registry_override": {"providers": []}, "privacy": "cloud-ok"},
        )
        cvs = run["artifacts"]["generated_cvs"]
        self.assertEqual(len(cvs), 1)
        self.assertFalse(cvs[0]["ok"])
        self.assertIn("No authenticated CLI agent", cvs[0]["error"])
        self.assertFalse((self.data / "cv" / "acme-staff-engineer-2026-12-22-tailored.md").exists())


if __name__ == "__main__":
    unittest.main()
