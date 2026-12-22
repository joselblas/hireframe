"""Final Real E2E test for POST /api/opportunities/prepare-full-application
using real Claude Code CLI + real Claude in Chrome against a local test HTTP form.
Uses an isolated temporary workspace; never touches LIVE/DEV data or external portals.
"""
import hashlib
import http.server
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
import urllib.request
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import cv_generator
import serve


def _write_realistic_master(path: Path):
    doc_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        '<w:body>'
        '<w:p><w:r><w:t>Ada Lovelace</w:t></w:r></w:p>'
        '<w:p><w:r><w:t>Professional Summary</w:t></w:r></w:p>'
        '<w:p><w:r><w:t>Software engineer experienced in distributed Python systems.</w:t></w:r></w:p>'
        '<w:tbl><w:tr><w:tc><w:p><w:r><w:t>Python</w:t></w:r></w:p></w:tc></w:tr></w:tbl>'
        '</w:body></w:document>'
    )
    ct_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
        '<Default Extension="xml" ContentType="application/xml"/>'
        '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
        '</Types>'
    )
    rels_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
        '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
        '</Relationships>'
    )
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("[Content_Types].xml", ct_xml)
        z.writestr("_rels/.rels", rels_xml)
        z.writestr("word/document.xml", doc_xml)


FORM_HTML = """<!doctype html>
<html>
<head><title>Apply - Acme Local Test</title></head>
<body>
  <h1>Staff Engineer at Acme</h1>
  <form id="app-form" action="/submit" method="post" enctype="multipart/form-data">
    <label for="name">Full Name</label>
    <input id="name" name="name" type="text" required />

    <label for="email">Email</label>
    <input id="email" name="email" type="email" required />

    <label for="work_mode">Work Mode</label>
    <select id="work_mode" name="work_mode" required>
      <option value="">Select...</option>
      <option value="remote">Remote</option>
      <option value="hybrid">Hybrid</option>
    </select>

    <fieldset>
      <legend>EU Work Authorization</legend>
      <label><input type="radio" name="eu_auth" value="yes" required /> Yes</label>
      <label><input type="radio" name="eu_auth" value="no" /> No</label>
    </fieldset>

    <label for="why">Why do you want to join Acme?</label>
    <textarea id="why" name="why" required></textarea>

    <label for="cv">Resume / CV (PDF)</label>
    <input id="cv" name="cv" type="file" accept=".pdf,.docx" required />

    <button id="submit" type="submit">Submit application</button>
  </form>
</body>
</html>
"""


class FinalRealE2ETests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name) / "data"
        (self.data / "cv").mkdir(parents=True)
        (self.data / "career-context.md").write_text(
            "# Career Context\n"
            "- Name: Ada Lovelace\n"
            "- First name: Ada\n"
            "- Last name: Lovelace\n"
            "- Email: ada@example.com\n"
            "- Work authorization: EU citizen (Spain)\n"
            "- Work mode: Remote\n"
            "- Experience: 8 years building distributed Python systems and analytical engines.\n",
            encoding="utf-8",
        )
        (self.data / "tracker.csv").write_text(
            "date_found,company,role,source,url,score,gate_result,status,date_applied,outcome,date_outcome,notes\n",
            encoding="utf-8",
        )
        self.master = self.data / "cv" / "master-cv.docx"
        _write_realistic_master(self.master)
        self.master_sha = hashlib.sha256(self.master.read_bytes()).hexdigest()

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

        self.token = "tok-final-e2e"
        serve.Handler.data_dir = str(self.data)
        serve.Handler.token = self.token
        self.srv = serve._HireframeHTTPServer(("127.0.0.1", 0), serve.Handler)
        self.port = self.srv.server_address[1]
        serve.Handler.port = self.port
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        self.form_srv.shutdown()
        self.form_srv.server_close()
        self.tmp.cleanup()

    def test_prepare_full_application_real_claude_and_chrome(self):
        if not shutil.which("claude") and not Path.home().joinpath(".local/bin/claude").exists():
            self.skipTest("Claude CLI not installed")

        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/api/opportunities/prepare-full-application",
            method="POST",
            headers={"Origin": f"http://127.0.0.1:{self.port}", "X-Hireframe-Token": self.token, "Content-Type": "application/json"},
            data=json.dumps({
                "company": "Acme",
                "role": "Staff Engineer",
                "url": f"http://127.0.0.1:{self.form_port}/apply",
                "text": "Looking for a Staff Engineer experienced in distributed Python systems and remote collaboration.",
            }).encode("utf-8"),
        )
        try:
            with urllib.request.urlopen(req, timeout=180) as r:
                res = json.loads(r.read().decode("utf-8"))
        except urllib.error.HTTPError as e:
            res = json.loads(e.read().decode("utf-8"))

        # Master CV must NEVER be modified regardless of outcome
        self.assertEqual(hashlib.sha256(self.master.read_bytes()).hexdigest(), self.master_sha)
        self.assertEqual(self.submit_hits, [], "Submit must NEVER be clicked")

        self.assertTrue(res.get("ok"), res)
        self.assertEqual(res.get("phase"), "ready_for_review", res)
        self.assertEqual(cv_generator.validate_docx(self.data / res["docx_path"]), [])
        self.assertEqual(cv_generator.validate_pdf(self.data / res["pdf_path"]), [])
        self.assertTrue((self.data / res["answers_file"]).is_file())


if __name__ == "__main__":
    unittest.main()
