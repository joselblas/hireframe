"""Provider catalogue, guided install, sign-in and verification. Fake executables and a temp config only."""
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

import cli_agent_runner  # noqa: E402
import providers  # noqa: E402
import usage  # noqa: E402

import provider_setup  # noqa: E402
from provider_test_base import Base, rec  # noqa: E402


class CatalogueTests(Base):
    def test_catalogue_separates_installed_signed_in_usable_and_tested(self):
        st = provider_setup.catalog_status()
        by = {p["id"]: p for p in st["providers"]}
        for pid in ("codex", "claude", "gemini_cli", "opencode", "mistral_vibe", "antigravity"):
            self.assertIn(pid, by)
        self.assertEqual({p["name"] for p in st["providers"]} >= {"Codex CLI", "Claude Code", "Gemini CLI", "OpenCode", "Mistral Vibe", "Antigravity CLI"}, True)
        c = by["codex"]
        self.assertFalse(c["installed"])
        self.assertFalse(c["ready"])
        self.assertEqual(c["next_step"], "install")
        self.assertIn(c["cost_model"], ("subscription",))
        self.assertTrue(c["cost_note"] and c["does"])
        self.assertTrue(by["gemini_cli"]["cost_model"] == "free_tier")

    def test_installed_is_not_authenticated_or_tested(self):
        self.fake_cli("codex")
        c = {p["id"]: p for p in provider_setup.catalog_status()["providers"]}["codex"]
        self.assertTrue(c["installed"])
        self.assertTrue(c["supported"])
        self.assertFalse(c["steps"]["authenticate"])
        self.assertFalse(c["steps"]["test"])
        self.assertEqual(c["next_step"], "authenticate")

    def test_unsupported_agents_say_so_and_never_claim_a_capability(self):
        self.fake_cli("vibe")
        v = {p["id"]: p for p in provider_setup.catalog_status()["providers"]}["mistral_vibe"]
        self.assertTrue(v["installed"])
        self.assertFalse(v["supported"])
        self.assertEqual(v["can_use"], [])
        self.assertTrue(v["unsupported_reason"])
        self.assertFalse(v["ready"])

    def test_install_plan_uses_official_package_private_prefix_and_no_sudo(self):
        plan = provider_setup.install_plan("gemini_cli", env={"system": "Darwin", "npm": True, "uv": False, "python3": True})
        self.assertTrue(plan["available"])
        argv = plan["steps"][0]
        self.assertEqual(argv[:3], ["npm", "install", "-g"])
        self.assertIn("@google/gemini-cli", argv)
        self.assertEqual(argv[argv.index("--prefix") + 1], str(self.tools))
        self.assertNotIn("sudo", " ".join(argv))
        self.assertFalse(plan["elevated"])

    def test_missing_prerequisite_and_missing_installer_are_explained(self):
        no_npm = provider_setup.install_plan("codex", env={"system": "Linux", "npm": False, "uv": False, "python3": True})
        self.assertFalse(no_npm["available"])
        self.assertIn("Node.js", no_npm["reason"])
        agy = provider_setup.install_plan("antigravity", env={"system": "Darwin", "npm": True, "uv": True, "python3": True})
        self.assertFalse(agy["available"])
        self.assertIn("official", agy["reason"])

    def test_install_needs_explicit_consent(self):
        res = provider_setup.install("codex", consent=None)
        self.assertFalse(res["ok"])
        self.assertIn("consent", res["error"])
        self.assertFalse(provider_setup._read_state().get("codex"))

class InstallAndAuthTests(Base):
    def test_install_success_is_verified_by_finding_the_executable(self):
        plan = {"method": "npm", "steps": [["npm", "install", "-g", "--prefix", str(self.tools), "@openai/codex"]]}

        def runner(argv, env):
            self.fake_cli("codex")
            return 0, "added 1 package"
        provider_setup._do_install("codex", plan, runner)
        st = provider_setup._read_state()["codex"]
        self.assertEqual(st["install"]["status"], "done")
        self.assertTrue(st["install"]["path"].endswith("codex"))

    def test_install_that_finishes_without_the_program_is_a_failure(self):
        provider_setup._do_install("codex", {"method": "npm", "steps": [["npm", "x"]]}, lambda a, e: (0, "ok"))
        st = provider_setup._read_state()["codex"]["install"]
        self.assertEqual(st["status"], "failed")
        self.assertIn("not found afterwards", st["error"])

    def test_permission_errors_are_explained_and_never_escalated(self):
        provider_setup._do_install("codex", {"method": "npm", "steps": [["npm", "x"]]}, lambda a, e: (243, "npm ERR! code EACCES"))
        err = provider_setup._read_state()["codex"]["install"]["error"]
        self.assertIn("never uses sudo", err)

    def test_install_state_survives_a_restart_and_is_readable_again(self):
        provider_setup._update_state("codex", install={"status": "running"}, log=["$ npm install"])
        again = {p["id"]: p for p in provider_setup.catalog_status()["providers"]}["codex"]
        self.assertEqual(again["install_state"], "running")
        self.assertEqual(again["install_log"], ["$ npm install"])

    def test_sign_in_opens_the_official_flow_and_never_handles_credentials(self):
        self.fake_cli("codex")
        calls = []
        with mock.patch.object(provider_setup.platform, "system", return_value="Darwin"):
            res = provider_setup.open_auth("codex", opener=lambda argv, **kw: calls.append(argv))
        self.assertTrue(res["opened"])
        self.assertTrue(res["command"].endswith("codex login"))
        self.assertEqual(calls[0][0], "open")
        script = (self.tools / "sign-in-codex.command").read_text()
        self.assertIn("codex login", script)
        self.assertNotIn("password", script.lower())
        self.assertNotIn("token", script.lower())

    def test_when_no_terminal_can_be_opened_the_command_is_given(self):
        self.fake_cli("codex")
        real_which = provider_setup.shutil.which
        terms = ("x-terminal-emulator", "gnome-terminal", "konsole", "xterm")
        with mock.patch.object(provider_setup.platform, "system", return_value="Linux"), \
                mock.patch.object(provider_setup.shutil, "which", side_effect=lambda n, *a, **k: None if n in terms else real_which(n, *a, **k)):
            res = provider_setup.open_auth("codex")
        self.assertFalse(res["opened"])
        self.assertIn("codex login", res["message"])

    def test_verify_walks_the_steps_and_only_a_real_answer_makes_it_ready(self):
        self.assertEqual(provider_setup.verify("codex")["stage"], "install")
        self.fake_cli("codex")
        with mock.patch.object(cli_agent_runner, "run_agent_prompt", return_value={"ok": False, "error": "Not logged in", "error_code": "nonzero_exit"}):
            res = provider_setup.verify("codex")
        self.assertEqual((res["ok"], res["stage"]), (False, "authenticate"))
        self.assertIn("Sign in", res["hint"])
        with mock.patch.object(cli_agent_runner, "run_agent_prompt", return_value={"ok": True, "output": "ok", "usage": {}}):
            res = provider_setup.verify("codex")
        self.assertEqual((res["ok"], res["stage"]), (True, "ready"))
        st = {p["id"]: p for p in provider_setup.catalog_status()["providers"]}["codex"]
        self.assertTrue(st["ready"] and st["tested"] and st["authenticated"])
        self.assertEqual(len(self.reg()["providers"]), 1, "verifying never adds a second record")

    def test_an_unsupported_agent_is_installed_but_never_reported_ready(self):
        self.fake_cli("vibe")
        res = provider_setup.verify("mistral_vibe")
        self.assertFalse(res["ok"])
        self.assertEqual(res["stage"], "configure")
        self.assertFalse({p["id"]: p for p in provider_setup.catalog_status()["providers"]}["mistral_vibe"]["ready"])


if __name__ == "__main__":
    unittest.main()
