"""Tests for the unified native Application Preparation workflow (post-Linear pilot)."""
import hashlib
import json
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import agent_workflows
import cli_agent_runner


def _write_master(path: Path):
    with zipfile.ZipFile(path, "w") as z:
        z.writestr("[Content_Types].xml", '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"><Default Extension="xml" ContentType="application/xml"/></Types>')
        z.writestr("word/document.xml", '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>Master CV</w:t></w:r></w:p></w:body></w:document>')


class NativeApplicationPrepTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name) / "data"
        (self.data / "cv").mkdir(parents=True)
        (self.data / "career-context.md").write_text("# Career Context\n- Name: Ada Lovelace\n- Email: ada@example.com\n", encoding="utf-8")
        self.master = self.data / "cv" / "master-cv.docx"
        _write_master(self.master)
        self.master_sha = hashlib.sha256(self.master.read_bytes()).hexdigest()
        self.reg_claude = {
            "routing_policy": "local_first",
            "providers": [
                {"id": "claude", "type": "cli_agent", "provider": "claude", "cli_agent": "claude", "enabled": True, "installed": True, "authenticated": True, "auth_status": "authenticated", "usable": True},
            ],
        }

    def tearDown(self):
        self.tmp.cleanup()

    def test_build_argv_adds_chrome_and_allowed_tools_for_claude_only(self):
        argv = cli_agent_runner._build_argv(
            "claude", "/usr/local/bin/claude", "agent_execution",
            enable_chrome=True, allowed_tools=["Read", "mcp__claude-in-chrome__*"],
        )
        self.assertIn("--chrome", argv)
        self.assertIn("--allowedTools", argv)
        self.assertIn("Read,mcp__claude-in-chrome__*", argv)

    def test_full_application_prep_succeeds_with_valid_docx_pdf_answers_and_cost(self):
        def fake_runner(agent_id, prompt, workdir, repo_dir, resume_id="", model=None):
            base = "acme-staff-engineer-2026-12-22"
            _write_master(Path(workdir) / "cv" / f"{base}-tailored.docx")
            (Path(workdir) / "cv" / f"{base}-tailored.pdf").write_bytes(b"%PDF-1.4\n% " + (b"x" * 1600) + b"\n%%EOF\n")
            (Path(workdir) / "cv" / f"answers-{base}.md").write_text("# Answers\nQ1: Grounded answer.\n", encoding="utf-8")
            return {"ok": True, "output": "All fields & answers filled and verified.", "provider_session_id": "s-full-1", "cost_usd": 0.42}

        res = agent_workflows.run_full_application_prep(
            self.data,
            {"company": "Acme", "role": "Staff Engineer", "url": "https://jobs.example.com/apply", "text": "Python"},
            runner=fake_runner, registry_override=self.reg_claude, privacy="cloud-ok",
        )
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["phase"], "ready_for_review")
        self.assertTrue(res["pdf_path"].endswith(".pdf"))
        self.assertTrue(res["answers_file"].endswith(".md"))
        self.assertEqual(res["session"]["cost_usd"], 0.42)
        self.assertEqual(hashlib.sha256(self.master.read_bytes()).hexdigest(), self.master_sha)

    def test_full_application_prep_rejects_zero_byte_pdf(self):
        def fake_runner_bad_pdf(agent_id, prompt, workdir, repo_dir, resume_id="", model=None):
            base = "acme-staff-engineer-2026-12-22"
            _write_master(Path(workdir) / "cv" / f"{base}-tailored.docx")
            (Path(workdir) / "cv" / f"{base}-tailored.pdf").write_bytes(b"")  # 0-byte PDF!
            return {"ok": True, "output": "Done", "provider_session_id": "s-bad-pdf"}

        res = agent_workflows.run_full_application_prep(
            self.data,
            {"company": "Acme", "role": "Staff Engineer", "url": "https://jobs.example.com/apply"},
            runner=fake_runner_bad_pdf, registry_override=self.reg_claude, privacy="cloud-ok",
        )
        self.assertFalse(res["ok"])
        self.assertEqual(res["phase"], "blocked")
        self.assertIn("PDF", res["error"])

    def test_router_blocks_provider_without_browser_access_and_never_falls_back_to_paid_api(self):
        reg_no_browser = {
            "routing_policy": "local_first",
            "providers": [
                {"id": "codex", "type": "cli_agent", "provider": "codex", "cli_agent": "codex", "enabled": True, "installed": True, "authenticated": True, "auth_status": "authenticated", "usable": True},
                {"id": "openai_api", "type": "api", "enabled": True, "access_kind": "paid_api", "api_key_set": True},
            ],
        }
        res = agent_workflows.run_full_application_prep(
            self.data,
            {"company": "Acme", "role": "Staff Engineer", "url": "https://jobs.example.com/apply"},
            registry_override=reg_no_browser, privacy="cloud-ok",
        )
        self.assertFalse(res["ok"])
        self.assertEqual(res["phase"], "blocked")
        self.assertIn("browser_access", res["error"])


if __name__ == "__main__":
    unittest.main()
