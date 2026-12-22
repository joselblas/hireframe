"""Tests for Phase A: declarative provider capabilities and capability-based routing."""
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import cli_agent_runner
import router


class AgentCapabilitiesRouterTests(unittest.TestCase):
    def test_provider_capabilities_are_honest_and_distinct(self):
        claude = cli_agent_runner.get_agent_capabilities("claude")
        codex = cli_agent_runner.get_agent_capabilities("codex")
        vibe = cli_agent_runner.get_agent_capabilities("mistral_vibe")
        agy = cli_agent_runner.get_agent_capabilities("antigravity")

        self.assertTrue(claude["workspace_rw"] and claude["browser_access"] and claude["session_resume"])
        self.assertTrue(codex["workspace_rw"] and not codex["browser_access"])
        self.assertTrue(vibe["text_only"] and not vibe["workspace_rw"])
        self.assertFalse(agy["text_only"] or agy["workspace_rw"])

    def test_build_argv_supports_text_only_and_agent_execution(self):
        t_argv = cli_agent_runner._build_argv("claude", "/usr/local/bin/claude", "text_only")
        self.assertIn("--tools", t_argv)

        a_argv = cli_agent_runner._build_argv(
            "claude", "/usr/local/bin/claude", "agent_execution",
            repo_dir="/tmp/repo", resume_id="sess-123",
        )
        self.assertNotIn("--tools", a_argv)
        self.assertIn("--add-dir", a_argv)
        self.assertIn("--resume", a_argv)
        self.assertIn("sess-123", a_argv)

    def test_router_filters_by_required_capabilities_and_never_falls_back_to_paid_api(self):
        reg = {
            "routing_policy": "local_first",
            "providers": [
                {"id": "vibe", "type": "cli_agent", "provider": "mistral_vibe", "cli_agent": "mistral_vibe", "enabled": True, "installed": True, "authenticated": True, "auth_status": "authenticated", "usable": True},
                {"id": "codex", "type": "cli_agent", "provider": "codex", "cli_agent": "codex", "enabled": True, "installed": True, "authenticated": True, "auth_status": "authenticated", "usable": True},
                {"id": "claude", "type": "cli_agent", "provider": "claude", "cli_agent": "claude", "enabled": True, "installed": True, "authenticated": True, "auth_status": "authenticated", "usable": True},
                {"id": "openai_api", "type": "api", "enabled": True, "access_kind": "paid_api", "api_key_set": True},
            ],
        }
        # Requiring browser_access must skip vibe and codex and pick claude
        r1 = router.route_task(
            "application_prep",
            privacy="cloud-ok",
            allow_cli_agents=True,
            trigger_source="user",
            registry_override=reg,
            required_capabilities=("workspace_rw", "browser_access"),
        )
        self.assertEqual(r1["mode"], "cli_agent")
        self.assertEqual(r1["provider"]["id"], "claude")

        # Without CLI permission, must block — NEVER fall back to paid_api
        r2 = router.route_task(
            "application_prep",
            privacy="cloud-ok",
            allow_cli_agents=False,
            trigger_source="user",
            registry_override=reg,
            required_capabilities=("workspace_rw",),
        )
        self.assertEqual(r2["mode"], "blocked")
        self.assertIsNone(r2["provider"])


if __name__ == "__main__":
    unittest.main()
