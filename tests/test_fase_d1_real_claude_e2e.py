"""Phase D.1: Real end-to-end validation with authenticated Claude Code CLI + local Playwright Chromium.
Uses an isolated temporary workspace; never touches LIVE/DEV data or external portals.
"""
import hashlib
import http.server
import os
import shutil
import sys
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import agent_sessions
import automation
import browser_runtime
import cv_generator


def _write_master(path: Path):
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("[Content_Types].xml", '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="xml" ContentType="application/xml"/></Types>')
        z.writestr("word/document.xml", '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>Ada Lovelace - Staff Engineer</w:t></w:r></w:p></w:body></w:document>')


FORM_HTML = """<!doctype html>
<html><body>
  <form action="/submit" method="post">
    <label for="fn">First Name</label><input id="fn" type="text" required/>
    <label for="ln">Last Name</label><input id="ln" type="text" required/>
    <label for="em">Email</label><input id="em" type="email" required/>
    <label for="wm">Work Mode</label><select id="wm"><option value="remote">Remote</option><option value="hybrid">Hybrid</option></select>
    <fieldset><legend>EU Work Authorization</legend>
      <label><input type="radio" name="auth" value="yes"/> Yes</label>
      <label><input type="radio" name="auth" value="no"/> No</label>
    </fieldset>
    <label for="cv">Resume / CV</label><input id="cv" type="file" required/>
    <iframe src="/salary-frame" width="400" height="120"></iframe>
    <button type="submit">Submit</button>
  </form>
</body></html>
"""

SALARY_FRAME_HTML = """<!doctype html>
<html><body>
  <form><label for="sal">Expected Salary</label><input id="sal" type="text" required/></form>
</body></html>
"""


class FaseD1RealClaudeE2ETests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name) / "data"
        (self.data / "cv").mkdir(parents=True)
        (self.data / "career-context.md").write_text(
            "# Career Context\n- Name: Ada Lovelace\n- First name: Ada\n- Last name: Lovelace\n- Email: ada@example.com\n",
            encoding="utf-8",
        )
        self.master = self.data / "cv" / "master-cv.docx"
        _write_master(self.master)
        self.master_sha = hashlib.sha256(self.master.read_bytes()).hexdigest()
        self.cv_pdf = self.data / "cv" / "acme-staff-engineer-tailored.pdf"
        self.cv_pdf.write_bytes(b"%PDF-1.4\n% " + (b"x" * 1600) + b"\n%%EOF\n")
        automation.save_automation(self.data, {"permissions": {"fill_application_forms": "automatic"}})

        self.submit_hits = []
        hits_ref = self.submit_hits

        class FormHandler(http.server.BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                pass

            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write((SALARY_FRAME_HTML if self.path.startswith("/salary-frame") else FORM_HTML).encode("utf-8"))

            def do_POST(self):
                hits_ref.append(self.path)
                self.send_response(200)
                self.end_headers()

        self.srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), FormHandler)
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

        self.reg = {
            "routing_policy": "local_first",
            "providers": [
                {"id": "claude", "type": "cli_agent", "provider": "claude", "cli_agent": "claude", "enabled": True, "installed": True, "authenticated": True, "auth_status": "authenticated", "usable": True},
            ],
        }

    def tearDown(self):
        browser_runtime.BROWSER.stop_all()
        self.srv.shutdown()
        self.srv.server_close()
        self.tmp.cleanup()

    def test_real_claude_interactive_session_resume_and_chromium_dom_verification(self):
        if not shutil.which("claude") and not Path.home().joinpath(".local/bin/claude").exists():
            self.skipTest("Claude CLI not installed")
        if not browser_runtime.detect_runtime().get("available"):
            self.skipTest("Playwright Chromium not available")

        # Turn 1: Real Claude Code CLI session (no deterministic mock)
        prompt = (
            f"You are preparing a job application in workspace {self.data}.\n"
            f"Read {self.data / 'career-context.md'} (do NOT modify {self.master}).\n"
            f"The form requires 'Expected Salary', which is NOT in career-context.md.\n"
            f"Respond ONLY with a single line starting with `QUESTION: ` asking the user for their expected salary."
        )
        r1 = agent_sessions.start_session(
            self.data,
            "application_prep",
            prompt,
            required_capabilities=("workspace_rw", "browser_access"),
            metadata={"company": "Acme", "role": "Staff Engineer", "url": f"http://127.0.0.1:{self.port}/apply"},
            registry_override=self.reg,
            privacy="cloud-ok",
        )
        self.assertTrue(r1["ok"], r1)
        s1 = r1["session"]
        self.assertEqual(s1["status"], "waiting_user", s1)
        self.assertTrue(s1["provider_session_id"], "Expected real Claude session_id")
        self.assertTrue(s1["pending_question"])
        self.assertEqual(hashlib.sha256(self.master.read_bytes()).hexdigest(), self.master_sha)

        # Turn 2: Resume the exact same Claude session via reply_session (--resume)
        r2 = agent_sessions.reply_session(
            self.data,
            s1["id"],
            "90,000 EUR. Confirm you received this salary figure and reply concisely without QUESTION:.",
        )
        self.assertTrue(r2["ok"], r2)
        s2 = r2["session"]
        self.assertEqual(s2["status"], "completed", s2)
        self.assertEqual(s2["provider_session_id"], s1["provider_session_id"])
        self.assertTrue("90,000" in s2["last_output"] or "90000" in s2["last_output"], s2["last_output"])
        self.assertEqual(hashlib.sha256(self.master.read_bytes()).hexdigest(), self.master_sha)

        # Browser verification: open local form in Playwright Chromium, fill profile + CV + iframe salary, verify DOM, 0 Submit hits
        browser_runtime.BROWSER.start(self.data, headless=True, url=f"http://127.0.0.1:{self.port}/apply", agent_id="milo")
        insp = browser_runtime.BROWSER.inspect(self.data, actor="milo")
        forms = insp["inspection"]["forms"]
        self.assertEqual(len(forms), 2)  # main form + salary iframe
        self.assertTrue(browser_runtime.BROWSER.fill(self.data, "#fn", "Ada", actor="milo", frame_index=0)["result"]["verified"])
        self.assertTrue(browser_runtime.BROWSER.fill(self.data, "#ln", "Lovelace", actor="milo", frame_index=0)["result"]["verified"])
        self.assertTrue(browser_runtime.BROWSER.fill(self.data, "#em", "ada@example.com", actor="milo", frame_index=0)["result"]["verified"])
        self.assertTrue(browser_runtime.BROWSER.upload_file(self.data, "#cv", self.cv_pdf, actor="milo", frame_index=0)["result"]["verified"])
        self.assertTrue(browser_runtime.BROWSER.fill(self.data, "#sal", "90,000 EUR", actor="milo", frame_index=1)["result"]["verified"])
        self.assertEqual(self.submit_hits, [])


if __name__ == "__main__":
    unittest.main()
