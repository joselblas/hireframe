"""Tests for Phase B: persistent interactive agent sessions."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import agent_sessions


class AgentSessionsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name) / "data"
        self.data.mkdir(parents=True)
        self.reg = {
            "routing_policy": "local_first",
            "providers": [
                {"id": "claude", "type": "cli_agent", "provider": "claude", "cli_agent": "claude", "enabled": True, "installed": True, "authenticated": True, "auth_status": "authenticated", "usable": True},
            ],
        }

    def tearDown(self):
        self.tmp.cleanup()

    def test_interactive_session_question_reply_resume_and_cancel(self):
        calls = []

        def fake_runner(agent_id, prompt, workdir, repo_dir, resume_id="", model=None):
            calls.append({"agent_id": agent_id, "prompt": prompt, "resume_id": resume_id})
            if len(calls) == 1:
                return {"ok": True, "output": "Checked form.\nQUESTION: What is your expected salary?", "provider_session_id": "prov-sess-42"}
            return {"ok": True, "output": "Filled salary and attached CV. Ready for your review.", "provider_session_id": "prov-sess-42"}

        res1 = agent_sessions.start_session(
            self.data, "application_prep", "Prepare Acme application",
            required_capabilities=("workspace_rw", "browser_access"),
            runner=fake_runner, registry_override=self.reg, privacy="cloud-ok",
        )
        self.assertTrue(res1["ok"])
        s1 = res1["session"]
        self.assertEqual(s1["status"], "waiting_user")
        self.assertEqual(s1["pending_question"], "What is your expected salary?")
        self.assertEqual(s1["provider_session_id"], "prov-sess-42")

        res2 = agent_sessions.reply_session(self.data, s1["id"], "85,000 EUR", runner=fake_runner)
        self.assertTrue(res2["ok"])
        s2 = res2["session"]
        self.assertEqual(s2["status"], "completed")
        self.assertEqual(calls[1]["resume_id"], "prov-sess-42")

        # Persistence check
        loaded = agent_sessions.get_session(self.data, s1["id"])
        self.assertEqual(loaded["status"], "completed")
        self.assertEqual(len(loaded["messages"]), 4)

        # Cancel check
        cancelled = agent_sessions.cancel_session(self.data, s1["id"])
        self.assertEqual(cancelled["status"], "cancelled")


if __name__ == "__main__":
    unittest.main()
