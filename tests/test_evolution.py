import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

import automation  # noqa: E402
import hfcore  # noqa: E402
import llm  # noqa: E402
import profile_store  # noqa: E402
import providers  # noqa: E402
import secrets_store  # noqa: E402
import usage  # noqa: E402


class EvolutionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.orig_cfg_dir = hfcore.CONFIG_DIR
        self.orig_cfg = hfcore.CONFIG
        self.orig_backend = os.environ.get("HIREFRAME_SECRETS_BACKEND")
        hfcore.CONFIG_DIR = self.root / "config"
        hfcore.CONFIG = hfcore.CONFIG_DIR / "config"
        os.environ["HIREFRAME_SECRETS_BACKEND"] = "file"
        self.data = self.root / "private"
        self.data.mkdir(parents=True, exist_ok=True)

    def tearDown(self):
        hfcore.CONFIG_DIR = self.orig_cfg_dir
        hfcore.CONFIG = self.orig_cfg
        if self.orig_backend is None:
            os.environ.pop("HIREFRAME_SECRETS_BACKEND", None)
        else:
            os.environ["HIREFRAME_SECRETS_BACKEND"] = self.orig_backend
        self.tmp.cleanup()

    def test_secrets_store_masks_and_never_leaks(self):
        res = secrets_store.set_secret("OPENAI_API_KEY", "sk-test-abcdefghijklmnop")
        self.assertTrue(res["saved"])
        self.assertEqual(res["backend"], "file-0600")
        st = secrets_store.secret_status("OPENAI_API_KEY")
        self.assertTrue(st["configured"])
        self.assertNotIn("abcdefghij", st["hint"])
        self.assertEqual(secrets_store.get_secret("OPENAI_API_KEY"), "sk-test-abcdefghijklmnop")
        secrets_store.delete_secret("OPENAI_API_KEY")
        self.assertFalse(secrets_store.secret_status("OPENAI_API_KEY")["configured"])

    def test_profile_store_preserves_existing_sections(self):
        cc = self.data / "career-context.md"
        cc.write_text("# Career context\n\n## Employment history\n### Lead Designer, Acme (2020 to 2024)\n- Led 5 designers\n", encoding="utf-8")
        self.assertFalse(profile_store.is_profile_configured(self.data))
        profile_store.save_profile(self.data, {
            "name": "Alex",
            "target_roles": ["Senior Product Designer", "Staff Designer"],
            "work_mode": "remote_only",
            "based_in": "Madrid, Spain",
            "eligible_regions": ["Spain", "EU"],
            "languages": [{"lang": "English", "level": "professional"}],
        })
        self.assertTrue(profile_store.is_profile_configured(self.data))
        loaded = profile_store.load_profile(self.data)
        self.assertEqual(loaded["name"], "Alex")
        self.assertEqual(loaded["target_roles"], ["Senior Product Designer", "Staff Designer"])
        self.assertIn("Lead Designer, Acme", cc.read_text(encoding="utf-8"))

    def test_providers_no_silent_paid_fallback(self):
        # Configure only a paid external API, with local-only privacy
        providers.upsert_provider({
            "id": "openai-1",
            "template": "openai",
            "provider": "openai",
            "type": "api",
            "model": "gpt-4o-mini",
            "is_local": False,
            "is_paid": True,
            "make_default": True,
            "enabled": True,
        })
        sel, _ = providers.select_provider("job_scoring", privacy="local-only")
        self.assertIsNone(sel)

        # Even under cloud-ok, if default local provider is disabled, never silently fall back to paid API
        providers.upsert_provider({
            "id": "ollama-1",
            "template": "ollama",
            "provider": "ollama",
            "type": "local",
            "model": "qwen3:14b",
            "is_local": True,
            "is_paid": False,
            "make_default": True,
            "enabled": False,
        })
        sel2, _ = providers.select_provider("job_scoring", privacy="cloud-ok")
        self.assertIsNone(sel2)

    def test_automation_locked_approval_rules(self):
        saved = automation.save_automation(self.data, {
            "level": 4,
            "apply_level_defaults": True,
            "permissions": {
                "submit_application": "automatic",
                "send_message": "automatic",
                "make_payment": "disabled",
                "search_jobs": "automatic",
            },
        })
        self.assertEqual(saved["level"], 4)
        self.assertEqual(saved["permissions"]["search_jobs"], "automatic")
        for locked in automation.LOCKED_APPROVAL_ACTIONS:
            self.assertEqual(saved["permissions"][locked], "explicit_approval")

    def test_usage_honest_cost_and_local_hardware(self):
        usage.record_execution(self.data, {
            "task": "Score job",
            "workflow": "job_scoring",
            "provider_name": "Ollama",
            "integration_type": "local",
            "model": "qwen3:14b",
            "duration_ms": 420,
        })
        usage.record_execution(self.data, {
            "task": "Analyze job",
            "workflow": "job_analysis",
            "provider_name": "OpenAI",
            "integration_type": "api",
            "model": "gpt-4o-mini",
            "input_tokens": 1000,
            "output_tokens": 500,
            "duration_ms": 800,
        })
        s = usage.summarize_usage(self.data)
        self.assertEqual(s["local"]["executions"], 1)
        self.assertEqual(s["external"]["requests"], 1)
        self.assertTrue(s["external"]["has_estimated_cost"])
        self.assertGreater(s["external"]["estimated_cost_month_usd"], 0)


if __name__ == "__main__":
    unittest.main()
