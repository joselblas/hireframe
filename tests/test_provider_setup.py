"""Provider catalogue, guided install, sign-in and verification. Fake executables and a temp config only."""
import json
import os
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
    def by(self):
        return {p["id"]: p for p in provider_setup.catalog_status()["providers"]}

    def test_catalogue_lists_every_supported_tool_with_one_state_ladder(self):
        self.fake_cli("npm")
        by = self.by()
        for pid in ("codex", "claude", "gemini_cli", "opencode", "mistral_vibe", "antigravity", "goose", "aider"):
            self.assertIn(pid, by)
        c = by["codex"]
        self.assertEqual(list(c["states"]), ["available", "found", "installed", "authenticated", "usable", "tested", "ready"])
        self.assertTrue(c["states"]["available"], "in the catalogue")
        for k in ("found", "installed", "authenticated", "tested", "ready"):
            self.assertFalse(c["states"][k], k)
        self.assertEqual(c["next_action"], "install")
        self.assertEqual(c["status_line"], "Not installed.")
        self.assertTrue(c["cost_note"] and c["does"] and c["docs"])
        self.assertEqual(by["gemini_cli"]["cost_model"], "free_tier")

    def test_found_installed_authenticated_usable_and_tested_are_separate(self):
        self.fake_cli("codex")                      # a program that runs and prints a version, but is not signed in
        c = self.by()["codex"]
        self.assertTrue(c["states"]["found"] and c["states"]["installed"] and c["states"]["usable"])
        self.assertFalse(c["states"]["authenticated"])
        self.assertFalse(c["states"]["tested"])
        self.assertFalse(c["states"]["ready"])
        self.assertEqual(c["next_action"], "sign_in")
        self.assertEqual(c["status_line"], "Not signed in.")

    def test_a_file_that_does_not_run_is_found_but_not_installed_and_says_so_once(self):
        p = self.tools / "bin" / "opencode"
        p.write_text("#!/bin/sh\nexit 3\n")
        p.chmod(0o755)
        c = self.by()["opencode"]
        self.assertTrue(c["states"]["found"])
        self.assertFalse(c["states"]["installed"])
        self.assertIn("did not run", c["status_line"])
        self.assertNotIn("Not installed", c["status_line"], "one message, no contradiction")

    def test_agents_without_a_verified_mode_are_installed_but_not_usable(self):
        self.fake_cli("aider")
        a = self.by()["aider"]
        self.assertTrue(a["states"]["installed"])
        self.assertFalse(a["states"]["usable"])
        self.assertEqual(a["can_use"], [])
        self.assertTrue(a["unsupported_reason"])
        self.assertIn("no verified text-only mode", a["status_line"].lower())
        self.assertFalse(a["ready"])

    def test_opencode_and_vibe_are_usable_once_installed_but_not_ready_until_signed_in_and_tested(self):
        self.fake_cli("opencode", out="opencode v2.6.1")
        self.fake_cli("vibe", out="vibe 3.2.7")
        by = self.by()
        for pid in ("opencode", "mistral_vibe"):
            self.assertTrue(by[pid]["states"]["usable"], pid)
            self.assertFalse(by[pid]["states"]["ready"], pid)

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
        self.fake_cli("npm")
        provider_setup._update_state("codex", install={"status": "running"}, log=["$ npm install"])
        again = {p["id"]: p for p in provider_setup.catalog_status()["providers"]}["codex"]
        self.assertEqual(again["install_state"], "interrupted", "nothing is running after a restart")
        self.assertEqual(again["install_log"], ["$ npm install"])
        self.assertIn("Interrupted install", again["status_line"])
        self.assertEqual(again["next_action"], "install", "offered again, not stuck")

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
        c = {p["id"]: p for p in provider_setup.catalog_status()["providers"]}["codex"]
        self.assertTrue(c["states"]["ready"] and c["states"]["tested"] and c["states"]["authenticated"])
        self.assertEqual(c["status_line"], "Ready.")
        self.assertEqual(len(self.reg()["providers"]), 1, "verifying never adds a second record")

    def test_an_answer_that_ignores_the_instruction_does_not_pass_the_test(self):
        self.fake_cli("codex")
        with mock.patch.object(cli_agent_runner, "run_agent_prompt", return_value={"ok": True, "output": "I have created the implementation plan.", "usage": {}}):
            res = provider_setup.verify("codex")
        self.assertFalse(res["ok"])
        self.assertIn("not with the word it was asked for", res["error"])
        self.assertFalse({p["id"]: p for p in provider_setup.catalog_status()["providers"]}["codex"]["states"]["tested"])

    def test_a_google_account_that_needs_a_cloud_project_is_explained(self):
        self.fake_cli("gemini")
        with mock.patch.object(cli_agent_runner, "run_agent_prompt", return_value={"ok": False, "error": "ensure the GOOGLE_CLOUD_PROJECT or GOOGLE_CLOUD_PROJECT_ID is set", "error_code": "nonzero_exit"}):
            provider_setup.verify("gemini_cli")
        d = {p["id"]: p for p in provider_setup.catalog_status()["providers"]}["gemini_cli"]["diagnostics"]
        self.assertIn("Cloud project", d[-1]["explanation"])

    def test_an_agent_without_a_verified_mode_is_never_reported_ready(self):
        self.fake_cli("aider")
        res = provider_setup.verify("aider")
        self.assertFalse(res["ok"])
        self.assertEqual(res["stage"], "configure")
        self.assertFalse({p["id"]: p for p in provider_setup.catalog_status()["providers"]}["aider"]["ready"])


class SessionReuseTests(Base):
    """An existing sign-in is detected through the tool's own status command and reused. No token is read."""

    def cli(self, name, script):
        p = self.tools / "bin" / name
        p.write_text("#!/bin/sh\ncase \"$1\" in --version) echo '%s 1.2.3';; esac\n%s\n" % (name, script))
        p.chmod(0o755)

    def st(self, pid):
        return {p["id"]: p for p in provider_setup.catalog_status()["providers"]}[pid]

    def test_claude_already_signed_in_is_reused_without_asking_to_sign_in_again(self):
        self.cli("claude", 'if [ "$1 $2" = "auth status" ]; then echo \'{"loggedIn": true, "authMethod": "claude.ai", "loginExpiresAt": "2099-01-01T00:00:00.000Z"}\'; fi')
        c = self.st("claude")
        self.assertEqual(c["session"]["state"], "valid")
        self.assertTrue(c["states"]["authenticated"], "a valid session counts without a re-login")
        self.assertEqual(c["billing"], "subscription")
        self.assertEqual(c["next_action"], "test")
        self.assertNotIn("sign_in", [a["id"] for a in c["actions"]])
        res = provider_setup.open_auth("claude", opener=lambda *a, **k: self.fail("a terminal must not open"))
        self.assertTrue(res["already"])
        self.assertFalse(res["opened"])

    def test_expired_and_signed_out_sessions_ask_for_a_login(self):
        self.cli("claude", 'if [ "$1 $2" = "auth status" ]; then echo \'{"loggedIn": true, "authMethod": "claude.ai", "loginExpiresAt": "2001-01-01T00:00:00.000Z"}\'; fi')
        c = self.st("claude")
        self.assertEqual((c["session"]["state"], c["next_action"]), ("expired", "sign_in"))
        self.cli("claude", 'if [ "$1 $2" = "auth status" ]; then echo \'{"loggedIn": false}\'; fi')
        self.assertEqual(self.st("claude")["session"]["state"], "none")

    def test_codex_reports_whether_the_login_is_a_subscription_or_an_api_key(self):
        self.cli("codex", 'echo "Logged in using ChatGPT"')
        self.assertEqual((self.st("codex")["session"]["state"], self.st("codex")["billing"]), ("valid", "subscription"))
        self.cli("codex", 'echo "Logged in using an API key"')
        self.assertEqual(self.st("codex")["billing"], "api")
        self.cli("codex", 'echo "Not logged in"')
        self.assertEqual(self.st("codex")["session"]["state"], "none")

    def test_credentials_that_cannot_be_checked_say_which_check_is_missing(self):
        self.cli("gemini", "true")
        self.assertEqual(self.st("gemini_cli")["session"]["state"], "none")
        creds = Path(os.environ["HOME"]) / ".gemini"
        creds.mkdir()
        (creds / "oauth_creds.json").write_text('{"refresh_token": "not-read"}')
        g = self.st("gemini_cli")
        self.assertEqual(g["session"]["state"], "present_unverified")
        self.assertFalse(g["states"]["authenticated"], "a file is not proof of a session")
        self.assertIn("Press Test", g["session"]["missing_check"])
        self.assertEqual(g["next_action"], "test")
        self.assertNotIn("not-read", json.dumps(g), "the credential file is never read into the state")

    def test_a_valid_test_proves_a_session_that_has_no_status_command(self):
        self.cli("gemini", "true")
        (Path(os.environ["HOME"]) / ".gemini").mkdir()
        (Path(os.environ["HOME"]) / ".gemini" / "oauth_creds.json").write_text("{}")
        with mock.patch.object(cli_agent_runner, "run_agent_prompt", return_value={"ok": True, "output": "ok", "usage": {}}):
            provider_setup.verify("gemini_cli")
        g = self.st("gemini_cli")
        self.assertTrue(g["states"]["authenticated"] and g["states"]["tested"] and g["states"]["ready"])

    def test_antigravity_quota_is_measured_from_its_own_report(self):
        self.cli("agy", 'if [ "$1" = "usage" ]; then printf "Gemini Models\\tWeekly Limit Remaining\\t80%%\\t2026-12-27T00:00:00Z\\nClaude and GPT models\\tWeekly Limit Remaining\\t0%%\\t2026-12-22T00:00:00Z\\n"; fi')
        a = self.st("antigravity")
        self.assertEqual(a["session"]["state"], "valid")
        q = {r["group"]: r for r in a["session"]["quota"]}
        self.assertEqual((q["Gemini Models"]["remaining"], q["Gemini Models"]["basis"]), ("80%", "measured"))
        self.assertEqual(q["Claude and GPT models"]["remaining"], "0%")

    def test_opencode_providers_already_configured_are_found_but_still_need_a_real_test(self):
        self.cli("opencode", 'if [ "$1 $2" = "auth list" ]; then echo "Lemonade Qwen  API key  stored"; fi')
        o = self.st("opencode")
        self.assertEqual(o["session"]["state"], "present_unverified")
        self.assertIn("Lemonade Qwen", o["session"]["detail"])
        self.assertFalse(o["states"]["ready"])


class UninstallAndDiagnosticsTests(Base):
    def test_only_what_hireframe_installed_is_removed(self):
        self.fake_cli("codex")
        with mock.patch.object(provider_setup, "tools_dir", return_value=self.root / "elsewhere"):   # this copy is not in Hireframe's folder
            res = provider_setup.uninstall("codex", consent=True)
        self.assertFalse(res["ok"])
        self.assertIn("not installed by Hireframe", res["error"])
        self.assertTrue((self.tools / "bin" / "codex").exists(), "left alone")
        self.assertFalse(provider_setup.uninstall("codex", consent=None)["ok"], "needs consent")

    def test_a_hireframe_install_is_uninstalled_with_the_same_private_prefix(self):
        self.fake_cli("codex")
        provider_setup._update_state("codex", install={"status": "done", "method": "npm", "path": str(self.tools / "bin" / "codex")})
        seen = []
        with mock.patch.object(provider_setup, "_run_step", side_effect=lambda argv, env: (seen.append(argv) or (0, ""))):
            res = provider_setup.uninstall("codex", consent=True)
        self.assertTrue(res["ok"], res)
        self.assertEqual(seen[0][:4], ["npm", "uninstall", "-g", "--prefix"])
        self.assertIn(str(self.tools), seen[0])
        self.assertIn("sign-in and settings", res["message"])

    def test_old_failures_become_a_plain_explanation_with_an_action(self):
        r = rec("claude-1", last_status="ok", history=[
            {"at": "2026-12-01 10:00", "kind": "migrated", "status": "error", "error": "boom", "count": 8},
            {"at": "2026-12-02 10:00", "kind": "test", "status": "error", "error": "claude: not authenticated", "count": 3},
            {"at": "2026-12-03 10:00", "kind": "test", "status": "ok", "error": "", "count": 1}])
        self.write_reg([r])
        self.fake_cli("claude")
        d = {p["id"]: p for p in provider_setup.catalog_status()["providers"]}["claude"]["diagnostics"]
        self.assertTrue(any("merged" in g["summary"] and g["count"] == 8 for g in d), d)
        auth = [g for g in d if "not authenticated" in g["raw"]][0]
        self.assertEqual((auth["count"], auth["action"]), (3, "sign_in"))
        self.assertIn("sign-in", auth["explanation"])


if __name__ == "__main__":
    unittest.main()
