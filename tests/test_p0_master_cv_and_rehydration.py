"""Verification tests for P0-1 (realistic DOCX without placeholders + explicit PDF conversion)
and P0-2 (safe browser rehydration with shifting frame_index, dynamic IDs, and failed upload reporting).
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
import cv_generator
import serve


def _write_realistic_docx_no_placeholders(path: Path):
    doc_xml = (
        '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>'
        '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
        '<w:body>'
        '<w:p><w:pPr><w:pStyle w:val="Title"/></w:pPr><w:r><w:rPr><w:b/><w:sz w:val="32"/></w:rPr><w:t>María García López</w:t></w:r></w:p>'
        '<w:p><w:pPr><w:pStyle w:val="Heading1"/></w:pPr><w:r><w:t>Professional Summary</w:t></w:r></w:p>'
        '<w:p><w:pPr><w:spacing w:after="120"/></w:pPr><w:r><w:rPr><w:rFonts w:ascii="Calibri"/><w:sz w:val="22"/></w:rPr><w:t>Original generic summary text.</w:t></w:r></w:p>'
        '<w:tbl><w:tr><w:tc><w:p><w:r><w:t>Python</w:t></w:r></w:p></w:tc><w:tc><w:p><w:r><w:t>8 years</w:t></w:r></w:p></w:tc></w:tr></w:tbl>'
        '<w:sectPr><w:pgMar w:top="1440" w:right="1440" w:bottom="1440" w:left="1440"/></w:sectPr>'
        '</w:body></w:document>'
    )
    hdr_xml = '<?xml version="1.0" encoding="UTF-8"?><w:hdr xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:p><w:r><w:t>María García López - Header</w:t></w:r></w:p></w:hdr>'
    ftr_xml = '<?xml version="1.0" encoding="UTF-8"?><w:ftr xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:p><w:r><w:t>Page 1 - Footer</w:t></w:r></w:p></w:ftr>'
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
        z.writestr("word/header1.xml", hdr_xml)
        z.writestr("word/footer1.xml", ftr_xml)


class P0MasterCVTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name) / "data"
        (self.data / "cv").mkdir(parents=True)
        (self.data / "career-context.md").write_text(
            "# Career Context\n- Name: María García López\n- Email: maria@example.com\n- Experience: 8 years Python\n",
            encoding="utf-8",
        )
        self.master = self.data / "cv" / "master-cv.docx"
        _write_realistic_docx_no_placeholders(self.master)
        self.master_sha = hashlib.sha256(self.master.read_bytes()).hexdigest()
        self.old_env = {k: os.environ.get(k) for k in ("HOME", "XDG_CONFIG_HOME", "HIREFRAME_SOFFICE_BIN", "HIREFRAME_DISABLE_OSASCRIPT_PDF")}
        os.environ["HOME"] = self.tmp.name
        os.environ["XDG_CONFIG_HOME"] = str(Path(self.tmp.name) / ".config")
        os.environ["HIREFRAME_DISABLE_OSASCRIPT_PDF"] = "1"
        os.environ.pop("HIREFRAME_SOFFICE_BIN", None)

    def tearDown(self):
        for k, v in self.old_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self.tmp.cleanup()

    def test_realistic_docx_without_placeholders_preserves_structure_and_fails_explicitly_without_pdf_converter(self):
        res = cv_generator.generate_tailored_cv(
            self.data,
            {"company": "Acme", "role": "Staff Engineer", "text": "Python distributed systems"},
            master_cv_path=str(self.master),
            export_pdf=True,
        )
        self.assertEqual(hashlib.sha256(self.master.read_bytes()).hexdigest(), self.master_sha)
        # No PDF converter available -> must fail explicitly, NOT silently generate Markdown PDF
        self.assertFalse(res["ok"])
        self.assertTrue(res["docx_tailored"])
        self.assertIn("DOCX-to-PDF", res["error"])
        self.assertFalse((self.data / "cv" / "acme-staff-engineer-2026-12-22-tailored.pdf").exists())

        out_docx = self.data / res["docx_path"]
        self.assertTrue(out_docx.is_file())
        with zipfile.ZipFile(out_docx, "r") as z:
            names = set(z.namelist())
            self.assertIn("word/header1.xml", names)
            self.assertIn("word/footer1.xml", names)
            xml = z.read("word/document.xml").decode("utf-8")
            self.assertIn("<w:tbl>", xml)
            self.assertIn("pgMar", xml)
            self.assertIn("Calibri", xml)
            self.assertNotIn("Original generic summary text.", xml)

    def test_realistic_docx_with_soffice_converter_records_provenance(self):
        fake_soffice = Path(self.tmp.name) / "soffice"
        fake_soffice.write_text(
            "#!/bin/sh\n"
            "outdir=\"\"\n"
            "infile=\"\"\n"
            "while [ $# -gt 0 ]; do\n"
            "  case \"$1\" in\n"
            "    --outdir) outdir=\"$2\"; shift 2;;\n"
            "    --headless|--convert-to|pdf) shift;;\n"
            "    *) infile=\"$1\"; shift;;\n"
            "  esac\n"
            "done\n"
            "base=$(basename \"$infile\" .docx)\n"
            "printf '%%PDF-1.4\\n%% " + ("x" * 1600) + "\\n1 0 obj<</Type /Page>>endobj\\ntrailer<<>>\\n%%%%EOF\\n' > \"$outdir/$base.pdf\"\n",
            encoding="utf-8",
        )
        fake_soffice.chmod(0o755)
        os.environ["HIREFRAME_SOFFICE_BIN"] = str(fake_soffice)

        res = cv_generator.generate_tailored_cv(
            self.data,
            {"company": "Acme", "role": "Staff Engineer", "text": "Python distributed systems"},
            master_cv_path=str(self.master),
            export_pdf=True,
        )
        self.assertTrue(res["ok"], res)
        self.assertTrue(res["pdf_generated"])
        prov = json.loads((self.data / res["provenance_path"]).read_text(encoding="utf-8"))
        self.assertEqual(prov["tailoring_method"], "docx_summary_section")
        self.assertEqual(prov["pdf_converter"], "soffice")
        self.assertEqual(prov["master"]["sha256"], self.master_sha)

    def test_invalid_pdf_from_converter_is_rejected(self):
        fake_soffice = Path(self.tmp.name) / "soffice_bad"
        fake_soffice.write_text(
            "#!/bin/sh\n"
            "outdir=\"\"\n"
            "infile=\"\"\n"
            "while [ $# -gt 0 ]; do\n"
            "  case \"$1\" in\n"
            "    --outdir) outdir=\"$2\"; shift 2;;\n"
            "    --headless|--convert-to|pdf) shift;;\n"
            "    *) infile=\"$1\"; shift;;\n"
            "  esac\n"
            "done\n"
            "base=$(basename \"$infile\" .docx)\n"
            "printf '%%PDF-1.4\\nshort' > \"$outdir/$base.pdf\"\n",
            encoding="utf-8",
        )
        fake_soffice.chmod(0o755)
        os.environ["HIREFRAME_SOFFICE_BIN"] = str(fake_soffice)

        res = cv_generator.generate_tailored_cv(
            self.data,
            {"company": "Acme", "role": "Staff Engineer", "text": "Python distributed systems"},
            master_cv_path=str(self.master),
            export_pdf=True,
        )
        self.assertFalse(res["ok"])
        self.assertFalse(res["pdf_generated"])
        self.assertTrue(res["docx_tailored"])


class P0DynamicRehydrationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name) / "data"
        (self.data / "cv").mkdir(parents=True)
        (self.data / "career-context.md").write_text(
            "# Career Context\n- Name: María García López\n- First name: María\n- Last name: García López\n- Email: maria@example.com\n- Phone: +34 600 123 456\n",
            encoding="utf-8",
        )
        (self.data / "tracker.csv").write_text(
            "date_found,company,role,source,url,score,gate_result,status,date_applied,outcome,date_outcome,notes\n",
            encoding="utf-8",
        )
        self.cv_file = self.data / "cv" / "tailored.pdf"
        self.cv_file.write_bytes(b"%PDF-1.4\n1 0 obj<<>>endobj\ntrailer<<>>\n%%EOF\n")
        automation.save_automation(self.data, {"permissions": {"fill_application_forms": "automatic"}})

        self.old_env = {k: os.environ.get(k) for k in ("HOME", "XDG_CONFIG_HOME", "HIREFRAME_BROWSER_WORKER", "PLAYWRIGHT_BROWSERS_PATH")}
        if "PLAYWRIGHT_BROWSERS_PATH" not in os.environ:
            os.environ["PLAYWRIGHT_BROWSERS_PATH"] = os.path.expanduser("~/Library/Caches/ms-playwright")
        os.environ["HOME"] = self.tmp.name
        os.environ["XDG_CONFIG_HOME"] = str(Path(self.tmp.name) / ".config")
        os.environ.pop("HIREFRAME_BROWSER_WORKER", None)

        self.phase = 1
        self.submit_hits = []
        test_ref = self

        class DynHandler(http.server.BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                pass

            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                if self.path.startswith("/parent"):
                    if test_ref.phase == 1:
                        self.wfile.write(b'<html><body><iframe src="/embed"></iframe></body></html>')
                    else:
                        self.wfile.write(b'<html><body><iframe src="/decoy"></iframe><iframe src="/embed"></iframe></body></html>')
                elif self.path.startswith("/decoy"):
                    self.wfile.write(b'<html><body><p>Tracking</p></body></html>')
                else:
                    sfx = "v1" if test_ref.phase == 1 else "v2"
                    html = (
                        f'<html><body><form action="/submit" method="post">'
                        f'<label for="fn_{sfx}">First Name</label><input id="fn_{sfx}" type="text" required/>'
                        f'<label for="ln_{sfx}">Last Name</label><input id="ln_{sfx}" type="text" required/>'
                        f'<label for="em_{sfx}">Email</label><input id="em_{sfx}" type="email" required/>'
                        f'<label for="ph_{sfx}">Phone</label><input id="ph_{sfx}" type="tel" required/>'
                        f'<label for="cv_{sfx}">Resume / CV</label><input id="cv_{sfx}" type="file" required/>'
                        f'<button type="submit">Submit</button></form></body></html>'
                    )
                    self.wfile.write(html.encode("utf-8"))

            def do_POST(self):
                test_ref.submit_hits.append(self.path)
                self.send_response(200)
                self.end_headers()

        self.form_srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), DynHandler)
        self.form_port = self.form_srv.server_address[1]
        threading.Thread(target=self.form_srv.serve_forever, daemon=True).start()

        self.token = "tok-p0-rehydrate"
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

    def test_rehydration_survives_shifting_iframe_dynamic_ids_and_reports_missing_cv(self):
        rt = browser_runtime.detect_runtime()
        if not rt.get("available"):
            self.skipTest(f"Playwright unavailable: {rt.get('reason')}")

        url = f"http://127.0.0.1:{self.form_port}/parent"
        res = self.call("opportunities/fill-form", method="POST", body={"company": "Acme", "role": "Staff", "url": url, "cv_path": "cv/tailored.pdf", "headless": True})
        self.assertTrue(res["ok"], res)
        rid = res["review_item"]["id"]

        # Shift iframe index (1 -> 2) and change all field IDs (v1 -> v2), then close browser
        browser_runtime.BROWSER.stop_all()
        self.phase = 2

        reopened = self.call(f"review/{rid}/open-browser", method="POST", body={"headless": True})
        self.assertTrue(reopened["ok"])
        self.assertTrue(reopened["rehydrated"])
        self.assertEqual(reopened["rehydrated_fields"], 5)
        self.assertEqual(reopened["failed_fields"], [])
        self.assertTrue(all(f["frame_index"] == 2 and "_v2" in f["selector"] for f in reopened["restored_fields"]))
        self.assertEqual(self.submit_hits, [])

        # Delete CV file and rehydrate again -> must report failed_fields honestly
        browser_runtime.BROWSER.stop_all()
        self.cv_file.unlink()
        reopened2 = self.call(f"review/{rid}/open-browser", method="POST", body={"headless": True})
        self.assertTrue(reopened2["manual_required"])
        self.assertTrue(any(f["field"] == "Resume / CV" for f in reopened2["failed_fields"]))
        self.assertEqual(self.submit_hits, [])


if __name__ == "__main__":
    unittest.main()
