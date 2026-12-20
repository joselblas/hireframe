"""One record per provider installation: migration, idempotent upsert, history kept apart from state."""
import json
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

import cli_agent_runner  # noqa: E402
import usage  # noqa: E402

import providers  # noqa: E402
from provider_test_base import Base, rec  # noqa: E402


class DuplicationTests(Base):
    def test_existing_duplicates_collapse_without_losing_anything(self):
        dups = [rec("claude-%d" % i, last_status=s, last_tested="2026-12-0%d 10:00" % i, last_error=("boom" if s == "error" else "")) for i, s in
                enumerate(["ok", "unknown", "error", "ok", "error", "unknown"], start=1)]
        api_a = rec("openai-a", "openai", "api", model="gpt-a", secret_name="OPENAI_API_KEY", url="https://api.openai.com/v1")
        api_b = rec("openai-b", "openai", "api", model="gpt-b", secret_name="OPENAI_API_KEY", url="https://api.openai.com/v1")
        self.write_reg(dups + [api_a, api_b], default_agent_id="claude-3", workflow_routing={"cv_tailoring": "claude-5", "job_scoring": "default"})
        reg = self.reg()
        claude = [p for p in reg["providers"] if p["provider"] == "claude"]
        self.assertEqual(len(claude), 1)
        self.assertEqual(len([p for p in reg["providers"] if p["provider"] == "openai"]), 2, "two models are two valid configurations")
        self.assertEqual(reg["default_agent_id"], claude[0]["id"])
        self.assertEqual(reg["workflow_routing"]["cv_tailoring"], claude[0]["id"])
        self.assertTrue(Path(str(self.regpath) + ".pre-dedupe.bak").is_file(), "the original is kept")
        self.assertEqual(len(claude[0]["history"]), 6, "every old result survives as diagnostic history")
        self.assertIn("boom", json.dumps(claude[0]["history"]))
        self.assertEqual(claude[0]["last_tested"], "2026-12-06 10:00", "the latest test is the current state")
        self.assertEqual([p["secret_name"] for p in reg["providers"] if p["provider"] == "openai"], ["OPENAI_API_KEY"] * 2)

    def test_repeated_discovery_and_quick_add_update_the_same_record(self):
        self.fake_cli("claude")
        for _ in range(8):
            providers.upsert_provider({"template": "claude", "type": "cli_agent", "enabled": True})
        self.assertEqual(len(self.reg()["providers"]), 1)

    def test_a_test_updates_state_and_history_not_the_list(self):
        self.fake_cli("claude")
        pid = providers.upsert_provider({"template": "claude", "type": "cli_agent"})["id"]
        with mock.patch.object(cli_agent_runner, "run_agent_prompt", return_value={"ok": False, "error": "401 unauthorized", "error_code": "nonzero_exit"}):
            for _ in range(3):
                providers.test_provider(pid)
        r = self.reg()
        self.assertEqual(len(r["providers"]), 1)
        p = r["providers"][0]
        self.assertEqual(p["last_status"], "error")
        self.assertIs(p["auth_verified"], False)
        self.assertEqual(len(p["history"]), 1)
        self.assertEqual(p["history"][0]["count"], 3, "repeats are counted, not listed again")
        with mock.patch.object(cli_agent_runner, "run_agent_prompt", return_value={"ok": True, "output": "ok", "usage": {}}):
            providers.test_provider(pid)
        p = self.reg()["providers"][0]
        self.assertEqual((p["last_status"], len(p["history"])), ("ok", 2))

    def test_toggling_keeps_history_and_auth_state(self):
        self.fake_cli("claude")
        pid = providers.upsert_provider({"template": "claude", "type": "cli_agent"})["id"]
        with mock.patch.object(cli_agent_runner, "run_agent_prompt", return_value={"ok": True, "output": "ok", "usage": {}}):
            providers.test_provider(pid)
        providers.upsert_provider({"id": pid, "template": "claude", "type": "cli_agent", "enabled": False})
        p = self.reg()["providers"][0]
        self.assertFalse(p["enabled"])
        self.assertIs(p["auth_verified"], True)
        self.assertEqual(len(p["history"]), 1)

    def test_genuinely_separate_installations_stay_separate(self):
        a = self.fake_cli("claude")
        other = self.root / "other"
        other.mkdir()
        b = other / "claude"
        b.write_text("#!/bin/sh\necho x\n", encoding="utf-8")
        b.chmod(0o755)
        self.write_reg([rec("claude-a", install_path=a, executable=a), rec("claude-b", install_path=str(b), executable=str(b))])
        self.assertEqual(len(self.reg()["providers"]), 2)

    def test_a_vanished_installation_is_adopted_when_the_agent_is_found_again(self):
        self.write_reg([rec("claude-old", install_path="/gone/claude", last_status="ok", last_tested="2026-12-01 09:00")])
        self.fake_cli("claude")
        p = providers.upsert_provider({"template": "claude", "type": "cli_agent"})
        self.assertEqual(p["id"], "claude-old")
        self.assertEqual(len(self.reg()["providers"]), 1)
        self.assertTrue(self.reg()["providers"][0]["install_path"].endswith("tools/bin/claude"))


if __name__ == "__main__":
    unittest.main()
