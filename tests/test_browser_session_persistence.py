import json
import sys
import tempfile
import unittest
import zipfile
from datetime import date
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

import agent_sessions  # noqa: E402
import agent_workflows  # noqa: E402
import cli_agent_runner  # noqa: E402
import review_queue  # noqa: E402


class _FixedDate(date):
    @classmethod
    def today(cls):
        return cls(2026, 12, 22)


def _make_docx(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("[Content_Types].xml", '<?xml version="1.0" encoding="UTF-8"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/><Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/></Types>')
        z.writestr("_rels/.rels", '<?xml version="1.0" encoding="UTF-8"?><Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships"><Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/></Relationships>')
        z.writestr("word/document.xml", '<?xml version="1.0" encoding="UTF-8" standalone="yes"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>Test Candidate</w:t></w:r></w:p></w:body></w:document>')


def _make_pdf(path):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(b"%PDF-1.4\n" + (b"0" * 2000) + b"\n%%EOF\n")


class BrowserSessionPersistenceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="hf-bsp-"))
        self.ws = self.tmp / "ws"
        (self.ws / "cv").mkdir(parents=True)
        (self.ws / "career-context.md").write_text("# Facts\n- Name: Test Candidate\n", encoding="utf-8")
        self.master = self.tmp / "CV-Master-Test-EN.docx"
        _make_docx(self.master)
        self.reg = {"providers": [{"id": "claude-1", "type": "cli_agent", "provider": "claude", "enabled": True, "verified": True}]}

    def test_granular_browser_capabilities_are_honest(self):
        c_caps = cli_agent_runner.get_agent_capabilities("claude")
        self.assertTrue(c_caps["existing_browser_session"])
        self.assertTrue(c_caps["tab_enumeration"])
        self.assertTrue(c_caps["tab_selection"])
        for other in ("codex", "gemini", "opencode", "mistral_vibe"):
            o_caps = cli_agent_runner.get_agent_capabilities(other)
            self.assertFalse(o_caps["existing_browser_session"], other)
            self.assertFalse(o_caps["tab_enumeration"], other)
            self.assertFalse(o_caps["tab_selection"], other)

    def test_human_verification_pauses_and_resumes_same_session_and_tab(self):
        calls = []

        def fake_runner(agent_id, prompt, workdir, repo_dir, resume_id="", model=None):
            calls.append({"resume_id": resume_id, "prompt": prompt})
            if not resume_id:
                return {
                    "ok": True,
                    "provider_session_id": "ps-cf-1",
                    "cost_usd": 0.05,
                    "output": 'HUMAN_VERIFICATION_REQUIRED: {"tab_id": 42, "url": "https://ats.example/apply", "reason": "Cloudflare check on Tab #42"}',
                }
            _make_docx(self.ws / "cv" / "acme-designer-2026-12-22-tailored.docx")
            _make_pdf(self.ws / "cv" / "acme-designer-2026-12-22-tailored.pdf")
            (self.ws / "cv" / "answers-acme-designer-2026-12-22.md").write_text("Answer", encoding="utf-8")
            return {
                "ok": True,
                "provider_session_id": "ps-cf-1",
                "cost_usd": 0.04,
                "output": 'VERIFIED_FORM_FILL: {"browser_connected": true, "listing_tab_id": 41, "form_tab_id": 42, "form_url": "https://ats.example/apply", "fields_filled": ["first_name"], "answers_filled": ["why_join"], "cv_uploaded": "acme-designer-2026-12-22-tailored.pdf", "submit_clicked": false}',
            }

        job = {"company": "Acme", "role": "Designer", "url": "https://jobs.example/listing", "notes": "Design role"}
        with mock.patch.object(agent_workflows, "date", _FixedDate):
            r1 = agent_workflows.run_full_application_prep(self.ws, job, master_cv_path=self.master, runner=fake_runner, registry_override=self.reg, privacy="cloud-ok")
            self.assertTrue(r1["ok"])
            self.assertEqual(r1["phase"], "human_verification_required")
            self.assertEqual(r1["browser_context"]["attention_tab_id"], 42)

            # Second call for same opportunity must resume the same session, not create a new one
            r2 = agent_workflows.run_full_application_prep(self.ws, job, master_cv_path=self.master, runner=fake_runner, registry_override=self.reg, privacy="cloud-ok")
        self.assertTrue(r2["ok"])
        self.assertTrue(r2["resumed"])
        self.assertEqual(r2["phase"], "ready_for_review")
        self.assertEqual(r1["session"]["id"], r2["session"]["id"])
        self.assertEqual(r2["browser_context"]["listing_tab_id"], 41)
        self.assertEqual(r2["browser_context"]["form_tab_id"], 42)
        self.assertEqual(r2["browser_context"]["resumed_count"], 1)
        self.assertEqual(calls[1]["resume_id"], "ps-cf-1")
        self.assertEqual(len(agent_sessions.list_sessions(self.ws)), 1)
        rev = review_queue.list_items(self.ws)
        self.assertEqual(len(rev), 1)
        self.assertEqual(rev[0]["url"], "https://ats.example/apply")


if __name__ == "__main__":
    unittest.main()
