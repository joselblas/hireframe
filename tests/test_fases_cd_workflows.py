"""Tests for Phase C (CV tailoring via agent_execution) and Phase D (interactive application prep)."""
import hashlib
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import agent_sessions
import agent_workflows


def _write_master(path: Path):
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("[Content_Types].xml", '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="xml" ContentType="application/xml"/></Types>')
        z.writestr("word/document.xml", '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>Master CV</w:t></w:r></w:p></w:body></w:document>')


class FasesCDWorkflowTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name) / "data"
        (self.data / "cv").mkdir(parents=True)
        (self.data / "career-context.md").write_text("# Career Context\n- Name: Ada Lovelace\n- Email: ada@example.com\n", encoding="utf-8")
        self.master = self.data / "cv" / "master-cv.docx"
        _write_master(self.master)
        self.master_sha = hashlib.sha256(self.master.read_bytes()).hexdigest()
        self.reg = {
            "routing_policy": "local_first",
            "providers": [
                {"id": "claude", "type": "cli_agent", "provider": "claude", "cli_agent": "claude", "enabled": True, "installed": True, "authenticated": True, "auth_status": "authenticated", "usable": True},
            ],
        }

    def tearDown(self):
        self.tmp.cleanup()

    def test_phase_c_cv_tailoring_agent_preserves_master_and_records_provenance(self):
        def fake_runner(agent_id, prompt, workdir, repo_dir, resume_id="", model=None):
            out_docx = Path(workdir) / "cv" / "acme-staff-engineer-2026-12-22-tailored.docx"
            out_pdf = Path(workdir) / "cv" / "acme-staff-engineer-2026-12-22-tailored.pdf"
            _write_master(out_docx)
            out_pdf.write_bytes(b"%PDF-1.4\n% " + (b"x" * 1600) + b"\n%%EOF\n")
            return {"ok": True, "output": "Generated tailored DOCX and PDF.", "provider_session_id": "claude-cv-1"}

        res = agent_workflows.run_cv_tailoring_session(
            self.data,
            {"company": "Acme", "role": "Staff Engineer", "text": "Python distributed systems"},
            runner=fake_runner,
            registry_override=self.reg,
            privacy="cloud-ok",
        )
        self.assertTrue(res["ok"], res)
        self.assertEqual(hashlib.sha256(self.master.read_bytes()).hexdigest(), self.master_sha)
        prov = json.loads((self.data / res["provenance_path"]).read_text(encoding="utf-8"))
        self.assertEqual(prov["tailoring_method"], "agent_execution")
        self.assertEqual(prov["provider_id"], "claude")
        self.assertEqual(prov["provider_session_id"], "claude-cv-1")

    def test_phase_d_application_prep_interactive_session(self):
        turns = []

        def fake_runner(agent_id, prompt, workdir, repo_dir, resume_id="", model=None):
            turns.append(resume_id)
            if len(turns) == 1:
                return {"ok": True, "output": "Filled name, email, CV.\nQUESTION: What is your notice period?", "provider_session_id": "claude-app-99"}
            return {"ok": True, "output": "Entered 30 days notice. Ready for your review; Submit not clicked.", "provider_session_id": "claude-app-99"}

        r1 = agent_workflows.run_application_prep_session(
            self.data,
            {"company": "Acme", "role": "Staff Engineer", "url": "https://jobs.example.com/apply"},
            cv_path="cv/acme-staff-engineer-2026-12-22-tailored.pdf",
            runner=fake_runner,
            registry_override=self.reg,
            privacy="cloud-ok",
        )
        self.assertTrue(r1["ok"])
        self.assertEqual(r1["session"]["status"], "waiting_user")
        self.assertEqual(r1["session"]["pending_question"], "What is your notice period?")

        r2 = agent_sessions.reply_session(self.data, r1["session"]["id"], "30 days", runner=fake_runner)
        self.assertTrue(r2["ok"])
        self.assertEqual(r2["session"]["status"], "completed")
        self.assertEqual(turns[1], "claude-app-99")


if __name__ == "__main__":
    unittest.main()
