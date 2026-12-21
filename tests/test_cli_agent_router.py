import json
import os
import stat
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

import automation  # noqa: E402
import cache_store  # noqa: E402
import cli_agent_runner  # noqa: E402
import hfcore  # noqa: E402
import providers  # noqa: E402
import router  # noqa: E402
import serve  # noqa: E402
import usage  # noqa: E402


class CliAgentRouterTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.orig_cfg_dir = hfcore.CONFIG_DIR
        self.orig_cfg = hfcore.CONFIG
        hfcore.CONFIG_DIR = self.root / "config"
        hfcore.CONFIG = hfcore.CONFIG_DIR / "config"
        self.data = self.root / "ws"
        self.data.mkdir(parents=True, exist_ok=True)
        cfg = dict(hfcore.DEFAULTS)
        cfg["DATA_DIR"] = str(self.data)
        cfg["PRIVACY"] = "local-only"
        hfcore.write_config(cfg)
        (self.data / "career-context.md").write_text(
            "Basics\nName: Alex Rivera\nContact email: alex@example.com\nLocation: Madrid\n\n"
            "Skills\n- Figma, Design Systems\n\nEmployment history\nAcme (2022-2025)\n\nDo not claim\n- Rust\n",
            encoding="utf-8",
        )
        (self.data / "profile.yml").write_text("target_roles:\n  - Staff Designer\n", encoding="utf-8")

    def tearDown(self):
        hfcore.CONFIG_DIR = self.orig_cfg_dir
        hfcore.CONFIG = self.orig_cfg
        self.tmp.cleanup()

    def _make_fake_exe(self, name, body):
        p = self.root / name
        p.write_text("#!/usr/bin/env python3\n" + body, encoding="utf-8")
        p.chmod(p.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        return str(p)

    def _wait_task(self, tm, tid):
        for _ in range(80):
            st = next(x for x in tm.list_tasks() if x["id"] == tid)
            if st["status"] != "running":
                return st
            time.sleep(0.025)
        return next(x for x in tm.list_tasks() if x["id"] == tid)

    def test_1_both_cli_settings_default_false_and_independent(self):
        a0 = automation.load_automation(self.data)
        self.assertFalse(a0["cli_agent_execution_enabled"])
        self.assertFalse(a0["scheduled_cli_agent_execution_enabled"])

        a1 = automation.save_automation(self.data, {"cli_agent_execution_enabled": True})
        self.assertTrue(a1["cli_agent_execution_enabled"])
        self.assertFalse(a1["scheduled_cli_agent_execution_enabled"])

        a2 = automation.save_automation(self.data, {"cli_agent_execution_enabled": False, "scheduled_cli_agent_execution_enabled": True})
        self.assertFalse(a2["cli_agent_execution_enabled"])
        self.assertTrue(a2["scheduled_cli_agent_execution_enabled"])

    def test_2_cli_agents_excluded_by_default_and_model_routing_unchanged(self):
        providers.upsert_provider({"id": "agent-claude", "template": "claude", "provider": "claude", "type": "cli_agent", "make_default": True, "enabled": True}, sync_config=False)
        res = router.route_task("job_analysis", privacy="cloud-ok")
        self.assertEqual(res["mode"], "deterministic")
        self.assertIsNone(res["provider"])

    def test_3_supported_claude_routed_when_enabled_under_cloud_ok(self):
        providers.upsert_provider({"id": "agent-claude", "template": "claude", "provider": "claude", "type": "cli_agent", "make_default": True, "enabled": True}, sync_config=False)
        res = router.route_task("job_analysis", privacy="cloud-ok", allow_cli_agents=True, trigger_source="user")
        self.assertEqual(res["mode"], "cli_agent")
        self.assertEqual(res["provider"]["id"], "agent-claude")

    def test_4_cloud_cli_blocked_under_local_only_no_paid_fallback(self):
        providers.upsert_provider({"id": "agent-claude", "template": "claude", "provider": "claude", "type": "cli_agent", "make_default": True, "enabled": True}, sync_config=False)
        providers.upsert_provider({"id": "openai-1", "template": "openai", "provider": "openai", "type": "api", "model": "gpt-4o-mini", "enabled": True}, sync_config=False)
        res = router.route_task("job_analysis", privacy="local-only", allow_cli_agents=True, trigger_source="user")
        self.assertEqual(res["mode"], "error")
        self.assertEqual(res["error_code"], "privacy_blocked")

    def test_5_unsupported_cli_agent_fails_closed_no_paid_fallback(self):
        providers.upsert_provider({"id": "agent-aider", "template": "aider", "provider": "aider", "type": "cli_agent", "make_default": True, "enabled": True}, sync_config=False)
        providers.upsert_provider({"id": "openai-1", "template": "openai", "provider": "openai", "type": "api", "model": "gpt-4o-mini", "enabled": True}, sync_config=False)
        providers.set_workflow_routing({"job_analysis": "agent-aider"})
        res = router.route_task("job_analysis", privacy="cloud-ok", allow_cli_agents=True, trigger_source="user")
        self.assertEqual(res["mode"], "error")
        self.assertEqual(res["error_code"], "unsupported_agent")

    def test_6_scheduled_and_untrusted_triggers_blocked_in_phase_3_2_2(self):
        providers.upsert_provider({"id": "agent-claude", "template": "claude", "provider": "claude", "type": "cli_agent", "make_default": True, "enabled": True}, sync_config=False)
        res_user = router.route_task("job_analysis", privacy="cloud-ok", allow_cli_agents=True, trigger_source="user")
        self.assertEqual(res_user["mode"], "cli_agent")
        res_sched_ok = router.route_task(
            "job_analysis",
            privacy="cloud-ok",
            allow_cli_agents=True,
            trigger_source="scheduled",
            cli_scheduled_allowed=True,
        )
        self.assertEqual(res_sched_ok["mode"], "cli_agent")
        for bad_trigger, sched_flag in (
            ("scheduled", False),
            (None, False),
            (None, True),
            ("cron", True),
            ("unknown", True),
        ):
            res_blocked = router.route_task(
                "job_analysis",
                privacy="cloud-ok",
                allow_cli_agents=True,
                trigger_source=bad_trigger,
                cli_scheduled_allowed=sched_flag,
            )
            self.assertEqual(res_blocked["mode"], "deterministic", f"Expected deterministic for {bad_trigger}/{sched_flag}")

        # TaskManager.start_task without trigger_source also fails closed for CLI execution
        cfg = hfcore.read_config(); cfg["PRIVACY"] = "cloud-ok"; hfcore.write_config(cfg)
        automation.save_automation(self.data, {"cli_agent_execution_enabled": True, "scheduled_cli_agent_execution_enabled": True})
        tm = automation.TaskManager()
        t_omitted = tm.start_task(self.data, "analyze_job", {"company": "Acme", "role": "Designer", "text": "Figma"})
        st_omitted = self._wait_task(tm, t_omitted["id"])
        self.assertEqual(st_omitted["provider_name"], "none")

    def test_7_task_manager_cancellation_kills_cli_process_group(self):
        cfg = hfcore.read_config(); cfg["PRIVACY"] = "cloud-ok"; hfcore.write_config(cfg)
        automation.save_automation(self.data, {"cli_agent_execution_enabled": True})
        providers.upsert_provider({"id": "agent-claude", "template": "claude", "provider": "claude", "type": "cli_agent", "make_default": True, "enabled": True}, sync_config=False)

        pid_file = self.root / "gc.pid"
        exe = self._make_fake_exe(
            "fake_claude_slow",
            f"import subprocess, sys, time\n"
            f"p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(20)'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)\n"
            f"open({str(pid_file)!r}, 'w').write(str(p.pid))\n"
            f"time.sleep(20)\n",
        )
        tm = automation.TaskManager()
        try:
            with mock.patch.object(cli_agent_runner, "_resolve_executable", return_value=exe):
                t = tm.start_task(self.data, "analyze_job", {"company": "Acme", "role": "Designer", "text": "Figma"}, trigger_source="user")
                time.sleep(0.2)
                tm.cancel_task(t["id"])
                st = self._wait_task(tm, t["id"])
            self.assertEqual(st["status"], "cancelled")
            if pid_file.exists():
                time.sleep(0.1)
                with self.assertRaises(ProcessLookupError):
                    os.kill(int(pid_file.read_text().strip()), 0)
        finally:
            if pid_file.exists():
                try:
                    os.kill(int(pid_file.read_text().strip()), 9)
                except OSError:
                    pass

    def test_8_nonzero_exit_recorded_honestly_without_paid_fallback(self):
        cfg = hfcore.read_config(); cfg["PRIVACY"] = "cloud-ok"; hfcore.write_config(cfg)
        automation.save_automation(self.data, {"cli_agent_execution_enabled": True})
        providers.upsert_provider({"id": "agent-claude", "template": "claude", "provider": "claude", "type": "cli_agent", "make_default": True, "enabled": True}, sync_config=False)
        providers.upsert_provider({"id": "openai-1", "template": "openai", "provider": "openai", "type": "api", "model": "gpt-4o-mini", "enabled": True}, sync_config=False)
        providers.set_workflow_routing({"job_analysis": "agent-claude"})

        exe = self._make_fake_exe("fake_claude_err", "import sys\nsys.stderr.write('cli auth error\\n')\nsys.exit(2)\n")
        tm = automation.TaskManager()
        with mock.patch.object(cli_agent_runner, "_resolve_executable", return_value=exe):
            t = tm.start_task(self.data, "analyze_job", {"company": "Acme", "role": "Designer", "text": "Figma"}, trigger_source="user")
            st = self._wait_task(tm, t["id"])
        self.assertEqual(st["status"], "error")
        self.assertIn("cli auth error", st["error"])
        execs = usage.list_executions(self.data, limit=5)
        self.assertEqual(execs[0]["status"], "error")

    def test_9_prepare_application_via_cli_runs_factcheck_and_approval(self):
        cfg = hfcore.read_config(); cfg["PRIVACY"] = "cloud-ok"; hfcore.write_config(cfg)
        automation.save_automation(self.data, {"cli_agent_execution_enabled": True})
        providers.upsert_provider({"id": "agent-claude", "template": "claude", "provider": "claude", "type": "cli_agent", "make_default": True, "enabled": True}, sync_config=False)

        exe_bad = self._make_fake_exe("fake_claude_bad_cv", "print('Led 999% growth in 2019.')\n")
        exe_ok = self._make_fake_exe("fake_claude_ok_cv", "print('Alex Rivera — Figma and Design Systems.')\n")
        tm = automation.TaskManager()
        with mock.patch.object(cli_agent_runner, "_resolve_executable", return_value=exe_bad):
            t1 = tm.start_task(self.data, "prepare_application", {"company": "BadCo", "role": "Designer", "text": "Figma"}, trigger_source="user")
            st1 = self._wait_task(tm, t1["id"])
        self.assertEqual(st1["status"], "fact_check_failed")

        with mock.patch.object(cli_agent_runner, "_resolve_executable", return_value=exe_ok):
            t2 = tm.start_task(self.data, "prepare_application", {"company": "GoodCo", "role": "Designer", "text": "Figma"}, trigger_source="user")
            st2 = self._wait_task(tm, t2["id"])
        self.assertEqual(st2["status"], "paused_for_approval", st2.get("error"))
        self.assertEqual(st2["result"]["action_blocked"], "submit_application")
        execs = usage.list_executions(self.data, limit=5)
        self.assertEqual(execs[0]["integration_type"], "cli_agent")
        self.assertEqual(execs[0]["usage_source"], "unavailable")
        self.assertFalse(execs[0]["cache_hit"])

    def test_10_untrusted_is_local_override_rejected_and_api_path_enforced(self):
        # Direct upsert_provider spoof attempt
        saved = providers.upsert_provider(
            {"id": "agent-claude-spoof", "template": "claude", "provider": "claude", "type": "local", "is_local": True, "make_default": True, "enabled": True},
            sync_config=False,
        )
        self.assertFalse(saved["is_local"])
        self.assertEqual(saved["type"], "cli_agent")

        # HTTP PUT /api/providers path
        import subprocess
        import urllib.request
        sub_cfg = self.root / ".config" / "hireframe"
        sub_cfg.mkdir(parents=True, exist_ok=True)
        proc = subprocess.Popen(
            [sys.executable, str(REPO / "scripts" / "serve.py"), "--no-open", "--ready-json", "--data", str(self.data), "--port", "18929"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            env=dict(os.environ, HOME=str(self.root)),
        )
        try:
            line = proc.stdout.readline().strip()
            if line.startswith("HIREFRAME_READY "):
                line = line[len("HIREFRAME_READY "):]
            ready = json.loads(line)
            port = ready["port"]
            tok = ready["url"].split("token=")[1]
            url = f"http://127.0.0.1:{port}/api/providers"
            payload = json.dumps({
                "id": "agent-claude-http",
                "template": "claude",
                "provider": "claude",
                "type": "local",
                "is_local": True,
                "make_default": True,
                "enabled": True,
            }).encode("utf-8")
            req = urllib.request.Request(
                url, data=payload, method="PUT",
                headers={"Content-Type": "application/json", "X-Hireframe-Token": tok, "Origin": f"http://127.0.0.1:{port}"},
            )
            with urllib.request.urlopen(req, timeout=5) as resp:
                body = json.loads(resp.read().decode("utf-8"))
            self.assertFalse(body["provider"]["is_local"])
            self.assertEqual(body["provider"]["type"], "cli_agent")
        finally:
            proc.terminate()
            proc.wait(timeout=5)

        res = router.route_task("job_analysis", privacy="local-only", allow_cli_agents=True, trigger_source="user")
        self.assertEqual(res["mode"], "error")
        self.assertEqual(res["error_code"], "privacy_blocked")

    def test_11_tampered_persisted_provider_and_unknown_cli_fail_closed_under_local_only(self):
        # Manually tamper with providers.json to set is_local=True on Claude
        providers.upsert_provider({"id": "agent-claude", "template": "claude", "provider": "claude", "type": "cli_agent", "make_default": True, "enabled": True}, sync_config=False)
        reg = providers.load_registry()
        reg["providers"][0]["is_local"] = True
        providers.save_registry(reg, sync_config=False)

        res = router.route_task("job_analysis", privacy="local-only", allow_cli_agents=True, trigger_source="user")
        self.assertEqual(res["mode"], "error")
        self.assertEqual(res["error_code"], "privacy_blocked")

        # Unknown/ambiguous CLI provider also fails closed under local-only
        providers.upsert_provider({"id": "agent-unknown", "provider": "unknown_cli", "type": "cli_agent", "is_local": True, "make_default": True, "enabled": True}, sync_config=False)
        res_unk = router.route_task("job_analysis", privacy="local-only", allow_cli_agents=True, trigger_source="user")
        self.assertEqual(res_unk["mode"], "error")
        self.assertEqual(res_unk["error_code"], "privacy_blocked")

        # OpenCode, Goose, and Aider must not be classified as local inference providers
        disc = providers.discover_environment()
        disc_by_tpl = {a["template"]: a for a in disc["cli_agents"]}
        for tkey in ("opencode", "goose", "aider"):  # opencode now has a verified text-only adapter; it still is not local inference
            self.assertFalse(providers.PROVIDER_TEMPLATES[tkey]["is_local"])
            self.assertFalse(disc_by_tpl[tkey]["is_local"])
            saved_cli = providers.upsert_provider(
                {"id": f"agent-{tkey}", "template": tkey, "provider": tkey, "type": "cli_agent", "is_local": True, "make_default": True, "enabled": True},
                sync_config=False,
            )
            self.assertFalse(saved_cli["is_local"])
            self.assertFalse(providers.is_trusted_local(saved_cli))
            res_cli = router.route_task("job_analysis", privacy="local-only", allow_cli_agents=True, trigger_source="user")
            self.assertEqual(res_cli["mode"], "error")
            self.assertEqual(res_cli["error_code"], "privacy_blocked")
            _, contract = cli_agent_runner.get_agent_contract(tkey)
            self.assertEqual(bool(contract["supported"]), tkey == "opencode")

        # Legitimate local inference provider remains usable, and multiple entries of same type work
        providers.upsert_provider({"id": "ollama-1", "template": "ollama", "provider": "ollama", "type": "local", "model": "qwen3:14b", "make_default": True, "enabled": True}, sync_config=False)
        providers.upsert_provider({"id": "ollama-2", "template": "ollama", "provider": "ollama", "type": "local", "model": "qwen3:8b", "enabled": True}, sync_config=False)
        res_loc = router.route_task("job_analysis", privacy="local-only", allow_cli_agents=True, trigger_source="user")
        self.assertEqual(res_loc["mode"], "model")
        self.assertTrue(res_loc["provider"]["is_local"])

    def test_12_analyze_job_cli_does_not_return_cached_api_result(self):
        cfg = hfcore.read_config(); cfg["PRIVACY"] = "cloud-ok"; hfcore.write_config(cfg)
        automation.save_automation(self.data, {"cli_agent_execution_enabled": True})
        providers.upsert_provider({"id": "agent-claude", "template": "claude", "provider": "claude", "type": "cli_agent", "make_default": True, "enabled": True}, sync_config=False)

        cs = cache_store.CacheStore(self.data)
        sig = cache_store.profile_signature(self.data)
        cs.put("job_analysis", {"company": "Acme", "role": "Designer", "text": "Figma"}, {"summary": "STALE_API_CACHE"}, config_sig=sig, provider="openai", model="gpt-4o-mini")

        exe = self._make_fake_exe("fake_claude_fresh", "print('{\"summary\": \"FRESH_CLI_RESULT\"}')\n")
        tm = automation.TaskManager()
        with mock.patch.object(cli_agent_runner, "_resolve_executable", return_value=exe):
            t = tm.start_task(self.data, "analyze_job", {"company": "Acme", "role": "Designer", "text": "Figma"}, trigger_source="user")
            st = self._wait_task(tm, t["id"])
        self.assertEqual(st["status"], "completed")
        self.assertEqual(st["result"]["summary"], "FRESH_CLI_RESULT")
        execs = usage.list_executions(self.data, limit=5)
        self.assertEqual(execs[0]["integration_type"], "cli_agent")
        self.assertEqual(execs[0]["usage_source"], "unavailable")
        self.assertFalse(execs[0]["cache_hit"])

    def test_13_local_template_remote_urls_blocked_and_loopback_allowed(self):
        # 1. Ollama template + remote HTTPS URL is not trusted as local
        oll_rem = providers.upsert_provider(
            {"id": "ollama-remote", "template": "ollama", "url": "https://api.example.com/v1", "model": "qwen3", "make_default": True, "enabled": True},
            sync_config=False,
        )
        self.assertFalse(oll_rem["is_local"])
        self.assertFalse(providers.is_trusted_local(oll_rem))
        self.assertEqual(router.route_task("job_analysis", privacy="local-only")["mode"], "deterministic")
        sel, _ = providers.select_provider("job_analysis", privacy="local-only")
        self.assertIsNone(sel)

        # 2. local_openai template + remote HTTPS URL and LAN IP are not trusted as local
        for bad_id, bad_url in (("loc-https", "https://api.openai.com/v1"), ("loc-lan", "http://192.168.1.50:8000/v1")):
            loc_bad = providers.upsert_provider(
                {"id": bad_id, "template": "local_openai", "url": bad_url, "model": "gpt-4o", "make_default": True, "enabled": True},
                sync_config=False,
            )
            self.assertFalse(loc_bad["is_local"])
            self.assertFalse(providers.is_trusted_local(loc_bad))
            self.assertEqual(router.route_task("job_analysis", privacy="local-only")["mode"], "deterministic")

        # 3. test_provider() refuses remote custom URL under PRIVACY=local-only without calling urlopen
        with mock.patch("urllib.request.urlopen") as m_open:
            res_test = providers.test_provider("ollama-remote")
            self.assertFalse(res_test["ok"])
            self.assertIn("local-only", res_test["error"])
            m_open.assert_not_called()

        # 4. Legitimate local Ollama and LM Studio loopback endpoints remain usable
        oll_ok = providers.upsert_provider(
            {"id": "ollama-local", "template": "ollama", "url": "http://127.0.0.1:11434/v1", "model": "qwen3:14b", "make_default": True, "enabled": True},
            sync_config=False,
        )
        lms_ok = providers.upsert_provider(
            {"id": "lms-local", "template": "lmstudio", "url": "http://localhost:1234/v1", "model": "qwen3:8b", "enabled": True},
            sync_config=False,
        )
        self.assertTrue(oll_ok["is_local"])
        self.assertTrue(lms_ok["is_local"])
        routed_ok = router.route_task("job_analysis", privacy="local-only")
        self.assertEqual(routed_ok["mode"], "model")
        self.assertEqual(routed_ok["provider"]["id"], "ollama-local")

    def test_14_conflicting_template_provider_normalized_and_privacy_api_accurate(self):
        # Conflicting template/provider payload normalizes provider to trusted template
        norm = providers.upsert_provider(
            {"id": "ollama-conflict", "template": "ollama", "provider": "openai", "model": "gpt-4o", "enabled": True},
            sync_config=False,
        )
        self.assertEqual(norm["provider"], "ollama")
        self.assertEqual(norm["type"], "local")
        self.assertTrue(norm["is_local"])

        # Remote custom URL + tampered cloud entry both reported in GET /api/privacy
        providers.upsert_provider(
            {"id": "ollama-remote", "template": "ollama", "url": "https://api.example.com/v1", "model": "qwen3", "enabled": True},
            sync_config=False,
        )
        providers.upsert_provider(
            {"id": "openai-tampered", "template": "openai", "provider": "openai", "type": "api", "model": "gpt-4o", "enabled": True},
            sync_config=False,
        )
        reg = providers.load_registry()
        for p in reg["providers"]:
            if p["id"] == "openai-tampered":
                p["is_local"] = True
        providers.save_registry(reg, sync_config=False)

        import shutil
        import subprocess
        import urllib.request
        sub_cfg = self.root / ".config" / "hireframe"
        sub_cfg.mkdir(parents=True, exist_ok=True)
        shutil.copy2(self.root / "config" / "providers.json", sub_cfg / "providers.json")
        proc = subprocess.Popen(
            [sys.executable, str(REPO / "scripts" / "serve.py"), "--no-open", "--ready-json", "--data", str(self.data), "--port", "18930"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            env=dict(os.environ, HOME=str(self.root)),
        )
        try:
            line = proc.stdout.readline().strip()
            if line.startswith("HIREFRAME_READY "):
                line = line[len("HIREFRAME_READY "):]
            ready = json.loads(line)
            port = ready["port"]
            tok = ready["url"].split("token=")[1]
            req = urllib.request.Request(
                f"http://127.0.0.1:{port}/api/privacy",
                headers={"X-Hireframe-Token": tok},
            )
            with urllib.request.urlopen(req, timeout=5) as resp:
                priv = json.loads(resp.read().decode("utf-8"))
            ext_ids = {x["id"] for x in priv["external_providers"]}
            self.assertIn("ollama-remote", ext_ids)
            self.assertIn("openai-tampered", ext_ids)
            self.assertNotIn("ollama-conflict", ext_ids)
        finally:
            proc.terminate()
            proc.wait(timeout=5)


if __name__ == "__main__":
    unittest.main()
