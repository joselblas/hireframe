"""Free Starter routing and the usage estimator. Temp config only; no real provider is called."""
import json
import os
import sys
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

import llm  # noqa: E402

import automation  # noqa: E402
import free_starter  # noqa: E402
import hfcore  # noqa: E402
import providers  # noqa: E402
import router  # noqa: E402
import usage  # noqa: E402
from provider_test_base import Base, rec  # noqa: E402


class FreeStarterTests(Base):
    def setUp(self):
        super().setUp()
        for exe in ("gemini", "codex", "claude"):
            self.fake_cli(exe)
        self.rt = mock.patch.object(llm, "local_runtime_status", return_value={"ollama": {"installed": True, "reachable": False, "models": []}, "lmstudio": {}, "llamacpp": {}})
        self.rt.start()
        self.addCleanup(self.rt.stop)
        ok = {"ok": True, "status": "ok", "error": "", "models": [], "provider": {}}
        self.tp = mock.patch.object(providers, "test_provider", return_value=ok)
        self.tp.start()
        self.addCleanup(self.tp.stop)
        self.write_reg([
            rec("gemini-1", "gemini", auth_verified=True, last_status="ok", tested_text_generation=True, name="Gemini CLI"),
            rec("codex-1", "codex", auth_verified=True, last_status="ok", tested_text_generation=True, name="Codex CLI"),
            rec("claude-1", "claude", auth_verified=True, last_status="ok", tested_text_generation=True, name="Claude Code"),
            rec("openai-1", "openai", "api", model="gpt", secret_name="OPENAI_API_KEY", name="OpenAI"),
        ])

    def test_paid_api_is_never_selected_and_subscriptions_need_confirmation(self):
        pl = free_starter.plan(allow_cloud=True)
        self.assertEqual([c["id"] for c in pl["eligible"]], ["gemini-1"])
        ex = {e["id"]: e for e in pl["excluded"]}
        self.assertIn("Paid API", ex["openai-1"]["reason"])
        self.assertEqual(ex["codex-1"].get("needs_confirmation"), "billing")
        self.assertTrue(all(r["provider_id"] in ("", "gemini-1") for r in pl["routing"].values()))

    def test_without_cloud_consent_nothing_cloud_backed_is_used(self):
        pl = free_starter.plan(allow_cloud=False)
        self.assertEqual(pl["eligible"], [])
        self.assertTrue(all(r["kind"] == "deterministic" for r in pl["routing"].values()))
        self.assertIn("Cloud-backed", [e for e in pl["excluded"] if e["id"] == "gemini-1"][0]["reason"])

    def test_confirmed_subscription_gets_the_strong_work_and_free_tier_the_light_work(self):
        d = self.data
        out = free_starter.apply(d, allow_cloud=True, confirm_billing={"codex-1": "subscription"})
        r = out["routing"]
        self.assertEqual(r["cv_tailoring"]["provider_id"], "codex-1")
        self.assertEqual(r["job_analysis"]["provider_id"], "gemini-1")
        self.assertEqual(r["job_classification"]["provider_id"], "gemini-1")
        reg = self.reg()
        self.assertEqual(reg["workflow_routing"]["cv_tailoring"], "codex-1")
        self.assertEqual(reg["routing_policy"], "local_first")
        self.assertEqual(reg["routing_profile"]["id"], "free_starter")
        self.assertEqual(hfcore.read_config()["PRIVACY"], "cloud-ok")
        self.assertTrue(automation.load_automation(d)["cli_agent_execution_enabled"])
        self.assertFalse(automation.load_automation(d)["scheduled_cli_agent_execution_enabled"], "unattended CLI use stays off")
        self.assertIn("Scheduled runs", out["scheduled_note"])

    def test_the_existing_router_follows_the_profile_and_does_not_fall_back_to_paid(self):
        free_starter.apply(self.data, allow_cloud=True, confirm_billing={"codex-1": "subscription"})
        on_demand = router.route_task("cv_tailoring", privacy="cloud-ok", allow_cli_agents=True, trigger_source="user", data_dir=self.data)
        self.assertEqual((on_demand["mode"], on_demand["provider"]["id"]), ("cli_agent", "codex-1"))
        scheduled = router.route_task("cv_tailoring", privacy="cloud-ok", allow_cli_agents=True, trigger_source="scheduled", cli_scheduled_allowed=False, data_dir=self.data)
        self.assertNotEqual(scheduled["mode"], "cli_agent")
        self.assertNotEqual((scheduled.get("provider") or {}).get("type"), "api")

    def test_availability_is_rechecked_when_applying(self):
        bad = {"ok": False, "status": "error", "error": "401 unauthorized", "models": [], "provider": {}}
        self.tp.stop()
        with mock.patch.object(providers, "test_provider", side_effect=lambda pid: bad if pid == "gemini-1" else {"ok": True, "status": "ok", "error": "", "models": [], "provider": {}}):
            out = free_starter.apply(self.data, allow_cloud=True, confirm_billing={"codex-1": "subscription"})
        self.assertNotIn("gemini-1", [c["id"] for c in out["eligible"]])
        self.assertIn("Failed its check just now", [e for e in out["excluded"] if e["id"] == "gemini-1"][0]["reason"])
        self.assertEqual(out["routing"]["job_analysis"]["provider_id"], "codex-1")
        self.tp.start()

    def test_a_paid_api_default_is_not_used_automatically_after_free_starter(self):
        reg = self.reg()
        reg["default_provider_id"] = "openai-1"
        providers.save_registry(reg, sync_config=False)
        free_starter.apply(self.data, allow_cloud=True, confirm_billing={"codex-1": "subscription"})
        reg = self.reg()
        self.assertEqual(reg["default_provider_id"], "", "kept configured, but not a silent fallback")
        self.assertEqual(reg["routing_profile"]["previous_default_provider_id"], "openai-1")
        self.assertIn("openai-1", [p["id"] for p in reg["providers"]], "the provider itself is untouched")
        for task in ("job_scoring", "cv_tailoring", "company_research"):
            for trig in ("user", "scheduled"):
                r = router.route_task(task, privacy="cloud-ok", allow_cli_agents=False, trigger_source=trig, data_dir=self.data)
                self.assertNotEqual((r.get("provider") or {}).get("type"), "api", "%s/%s" % (task, trig))

    def test_signed_in_with_an_api_key_is_billed_so_it_is_excluded(self):
        free_starter.apply(self.data, allow_cloud=True, confirm_billing={"codex-1": "api"})
        reg = self.reg()
        self.assertNotIn("codex-1", reg["routing_profile"]["providers"])
        self.assertNotIn("codex-1", reg["workflow_routing"].values())

    def test_lean_profile_keeps_subscription_for_last_resort(self):
        out = free_starter.apply(self.data, profile="free_starter_lean", allow_cloud=True, confirm_billing={"codex-1": "subscription"})
        self.assertEqual(out["routing"]["cv_tailoring"]["provider_id"], "gemini-1")

    def test_a_local_model_handles_the_cheapest_work_through_the_routers_own_policy(self):
        self.rt.stop()
        with mock.patch.object(llm, "local_runtime_status", return_value={"ollama": {"installed": True, "reachable": True, "models": ["llama3"]}, "lmstudio": {}, "llamacpp": {}}):
            regs = self.reg()
            regs["providers"].append(rec("ollama-1", "ollama", "local", url="http://127.0.0.1:11434/v1", name="Ollama", is_paid=False, is_local=True))
            providers.save_registry(regs, sync_config=False)
            out = free_starter.apply(self.data, allow_cloud=True, confirm_billing={"codex-1": "subscription"})
        self.assertEqual(out["routing"]["job_classification"]["provider_id"], "ollama-1")
        self.assertEqual(self.reg()["workflow_routing"]["job_classification"], "default", "left to the router's local-first policy")
        self.rt.start()

class MultiProviderTests(Base):
    """Free Starter uses what is really signed in, spreads the work, and never relies on one provider by default."""

    def setUp(self):
        super().setUp()
        self.rt = mock.patch.object(llm, "local_runtime_status", return_value={"ollama": {"installed": True, "reachable": False, "models": []}, "lmstudio": {}, "llamacpp": {}})
        self.rt.start()
        self.addCleanup(self.rt.stop)
        self.tp = mock.patch.object(providers, "test_provider", return_value={"ok": True, "status": "ok", "error": "", "models": [], "provider": {}})
        self.tp.start()
        self.addCleanup(self.tp.stop)

    def cli(self, name, script):
        p = self.tools / "bin" / name
        p.write_text("#!/bin/sh\ncase \"$1\" in --version) echo '%s 1.2.3';; esac\n%s\n" % (name, script))
        p.chmod(0o755)

    def signed(self, pid, provider, **kw):
        return rec(pid, provider, auth_verified=True, last_status="ok", tested_text_generation=True, name=pid, **kw)

    def plan(self, **kw):
        return free_starter.build_plan(self.reg(), "cloud-ok", kw.pop("cloud", True), revalidate=False)

    def test_proven_subscriptions_need_no_questions_and_share_the_strong_work(self):
        self.cli("claude", 'if [ "$1 $2" = "auth status" ]; then echo \'{"loggedIn": true, "authMethod": "claude.ai"}\'; fi')
        self.cli("codex", 'echo "Logged in using ChatGPT"')
        self.write_reg([self.signed("claude-1", "claude"), self.signed("codex-1", "codex")])
        pl = self.plan()
        self.assertEqual({c["id"] for c in pl["eligible"]}, {"claude-1", "codex-1"})
        self.assertFalse([e for e in pl["excluded"] if e.get("needs_confirmation")], "nothing left to confirm: both logins prove a subscription")
        strong = {r["provider_id"] for r in pl["routing"].values() if r["bucket"] == "strong"}
        self.assertEqual(strong, {"claude-1", "codex-1"}, "not everything on one provider")

    def test_an_api_key_login_is_excluded_even_when_the_provider_has_a_free_name(self):
        self.cli("codex", 'echo "Logged in using an API key"')
        self.write_reg([self.signed("codex-1", "codex")])
        pl = self.plan()
        self.assertEqual(pl["eligible"], [])
        self.assertIn("API key", [e for e in pl["excluded"] if e["id"] == "codex-1"][0]["reason"])

    def test_signed_out_or_expired_providers_are_not_given_work(self):
        self.cli("claude", 'if [ "$1 $2" = "auth status" ]; then echo \'{"loggedIn": false}\'; fi')
        self.write_reg([rec("claude-1", "claude", last_status="error", name="Claude")])
        pl = self.plan()
        self.assertEqual(pl["eligible"], [])
        self.assertEqual([e for e in pl["excluded"] if e["id"] == "claude-1"][0]["action"], "sign_in")

    def test_antigravity_counts_only_while_its_own_report_shows_gemini_allowance(self):
        self.cli("agy", 'if [ "$1" = "usage" ]; then printf "Gemini Models\\tWeekly Limit Remaining\\t60%%\\t-\\n"; fi')
        self.write_reg([self.signed("agy-1", "antigravity")])
        self.assertEqual([c["kind"] for c in self.plan()["eligible"]], ["subscription"])
        self.cli("agy", 'if [ "$1" = "usage" ]; then printf "Gemini Models\\tWeekly Limit Remaining\\t0%%\\t-\\n"; fi')
        pl = self.plan()
        self.assertEqual(pl["eligible"], [])
        self.assertEqual([e for e in pl["excluded"] if e["id"] == "agy-1"][0].get("needs_confirmation"), "billing")

    def remote_setup(self, tier_profile):
        self.cli("opencode", 'if [ "$1 $2" = "auth list" ]; then echo "Lemonade Qwen  API key  stored"; fi')
        cfg = Path(os.environ["OPENCODE_CONFIG_DIR"])
        cfg.mkdir(parents=True)
        (cfg / "opencode.json").write_text(json.dumps({"provider": {"lemonade": {"name": "Lemonade", "options": {"baseURL": "http://lemonade-share.x.ts.net/v1", "apiKey": "k"}, "models": {"Q": {}}}}}))
        r = self.signed("opencode-1", "opencode", model="lemonade/Q")
        if tier_profile is not None:
            r["remote_profile"] = tier_profile
        self.write_reg([r])

    GOOD = {"ok": True, "latency_ms": 9000, "retries": 0, "complete": True}
    SLOW = {"ok": True, "latency_ms": 90000, "retries": 2, "complete": True}

    def test_a_measured_remote_model_takes_light_work_only_and_never_cv_tailoring(self):
        self.remote_setup(self.GOOD)
        pl = self.plan(cloud=False)          # a model on your own tailnet needs no cloud consent
        self.assertEqual([c["kind"] for c in pl["eligible"]], ["remote"])
        used = {t for t, r in pl["routing"].items() if r["provider_id"] == "opencode-1"}
        self.assertIn("job_classification", used)
        self.assertNotIn("cv_tailoring", used)
        self.assertNotIn("career_strategy", used)

    def test_a_slow_remote_model_is_kept_to_the_simplest_tasks(self):
        self.remote_setup(self.SLOW)
        pl = self.plan(cloud=False)
        used = {r["bucket"] for r in pl["routing"].values() if r["provider_id"] == "opencode-1"}
        self.assertEqual(used, {"cheapest"})

    def test_an_unmeasured_remote_model_is_not_assigned_anything(self):
        self.remote_setup(None)
        pl = self.plan(cloud=False)
        self.assertEqual(pl["eligible"], [])
        self.assertEqual([e for e in pl["excluded"] if e["id"] == "opencode-1"][0]["action"], "test_remote")

    def test_when_the_remote_model_goes_away_work_moves_to_another_authorised_provider_or_to_rules_never_to_paid(self):
        self.remote_setup(self.GOOD)
        reg = self.reg()
        reg["providers"].append(rec("openai-1", "openai", "api", model="gpt", secret_name="OPENAI_API_KEY", name="OpenAI"))
        providers.save_registry(reg, sync_config=False)
        self.tp.stop()
        with mock.patch.object(providers, "test_provider", return_value={"ok": False, "status": "error", "error": "network", "models": [], "provider": {}}):
            pl = free_starter.build_plan(self.reg(), "cloud-ok", False, revalidate=True)
        self.addCleanup(self.tp.start)
        self.assertTrue(all(r["kind"] == "deterministic" for r in pl["routing"].values()))
        self.assertNotIn("openai-1", [r["provider_id"] for r in pl["routing"].values()])


class EstimatorTests(Base):
    def setUp(self):
        super().setUp()
        self.fake_cli("gemini")
        self.write_reg([rec("gemini-1", "gemini", auth_verified=True, last_status="ok", name="Gemini CLI")])
        automation.save_automation(self.data, {"cli_agent_execution_enabled": True})
        cfg = hfcore.read_config()
        cfg["PRIVACY"] = "cloud-ok"
        hfcore.write_config(cfg)
        regs = self.reg()
        regs["workflow_routing"].update({t: "gemini-1" for t in ("job_scoring", "job_analysis", "cv_tailoring", "cover_letter", "reception_interpretation")})
        providers.save_registry(regs, sync_config=False)

    def test_without_a_quota_the_remaining_amount_is_not_reported_not_invented(self):
        est = free_starter.estimate(self.data)
        g = est["providers"][0]
        self.assertEqual(g["quota"]["status"], "not reported")
        self.assertNotIn("estimated_days_of_capacity", g["quota"])
        self.assertEqual(est["verdict"]["state"], "unknown")
        self.assertEqual(g["basis"], "estimated")
        self.assertIn("No provider benchmark", est["basis_note"])
        self.assertTrue(all(t["tokens_basis"] == "estimated" for t in est["tasks"]))

    def test_an_entered_limit_gives_days_of_capacity_and_a_lean_suggestion_when_short(self):
        free_starter.set_quota("gemini-1", 40, "requests", "day")
        est = free_starter.estimate(self.data)
        g = est["providers"][0]
        self.assertEqual(g["quota"]["status"], "you entered")
        self.assertIsNotNone(g["quota"]["estimated_days_of_capacity"])
        free_starter.set_quota("gemini-1", 5, "requests", "day")
        est = free_starter.estimate(self.data)
        self.assertEqual(est["verdict"]["state"], "at_risk")
        self.assertEqual(est["verdict"]["suggestion"], "free_starter_lean")
        self.assertLess(est["providers"][0]["quota"]["estimated_days_of_capacity"], 30)

    def test_recorded_token_counts_replace_the_assumption_and_are_labelled_measured(self):
        for _ in range(4):
            usage.record_execution(self.data, {"task": "cv_tailoring", "provider_id": "gemini-1", "provider_name": "Gemini CLI", "integration_type": "subscription_cli",
                                               "input_tokens": 2000, "output_tokens": 1000, "usage_source": "provider"})
        est = free_starter.estimate(self.data)
        cv = [t for t in est["tasks"] if t["task"] == "cv_tailoring"][0]
        self.assertEqual((cv["tokens_basis"], cv["tokens_per_call"]), ("measured", 3000))
        self.assertEqual(est["providers"][0]["last_30_days"]["requests"], 4)

    def test_bad_quota_input_is_refused(self):
        with self.assertRaises(ValueError):
            free_starter.set_quota("gemini-1", -1, "requests", "day")
        with self.assertRaises(ValueError):
            free_starter.set_quota("gemini-1", 5, "dollars", "day")


if __name__ == "__main__":
    unittest.main()
