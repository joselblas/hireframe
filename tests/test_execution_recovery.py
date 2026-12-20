#!/usr/bin/env python3
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

import automation  # noqa: E402
import cli_agent_runner  # noqa: E402
import hfcore  # noqa: E402
import llm  # noqa: E402
import providers  # noqa: E402
import recipes  # noqa: E402
import usage  # noqa: E402


class ExecutionRecoveryTests(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        self.tmp = Path(self._tmp.name)
        self.cfg_dir = self.tmp / "cfg"
        self.cfg_dir.mkdir(parents=True, exist_ok=True)
        self.orig_cfg_dir = hfcore.CONFIG_DIR
        self.orig_cfg = hfcore.CONFIG
        hfcore.CONFIG_DIR = self.cfg_dir
        hfcore.CONFIG = self.cfg_dir / "config"
        hfcore.write_config({"DATA_DIR": str(self.tmp / "data"), "PRIVACY": "cloud-ok"})

    def tearDown(self):
        hfcore.CONFIG_DIR = self.orig_cfg_dir
        hfcore.CONFIG = self.orig_cfg
        self._tmp.cleanup()

    def test_cli_argv_and_json_jsonl_usage_parsing(self):
        for key, exe in (("claude", "/usr/bin/claude"), ("codex", "/usr/bin/codex"), ("gemini", "/usr/bin/gemini"), ("antigravity", "/usr/bin/agy")):
            argv = cli_agent_runner._build_argv(key, exe, "text_only", model="test-model")
            self.assertIn("test-model", argv)

        codex_out = (
            '{"type":"thread.started","thread_id":"t1"}\n'
            '{"type":"item.completed","item":{"id":"i1","type":"agent_message","text":"{\\"ok\\":true}"}}\n'
            '{"type":"turn.completed","usage":{"input_tokens":120,"cached_input_tokens":40,"output_tokens":15}}\n'
        )
        txt, u = cli_agent_runner._parse_cli_output("codex", codex_out)
        self.assertEqual(txt, '{"ok":true}')
        self.assertEqual(u["input_tokens"], 120)
        self.assertEqual(u["cached_tokens"], 40)
        self.assertEqual(u["output_tokens"], 15)
        self.assertEqual(u["usage_source"], "provider")

        claude_out = json.dumps({
            "type": "result",
            "result": "Summary ready.",
            "total_cost_usd": 0.0042,
            "usage": {"input_tokens": 50, "output_tokens": 12, "cache_read_input_tokens": 10},
        })
        txt2, u2 = cli_agent_runner._parse_cli_output("claude", claude_out)
        self.assertEqual(txt2, "Summary ready.")
        self.assertEqual(u2["reported_cost_usd"], 0.0042)
        self.assertEqual(u2["usage_source"], "provider")

    def test_streaming_on_chunk_delivers_progressively(self):
        script = self.tmp / "fake_stream.py"
        script.write_text(
            "#!/usr/bin/env python3\n"
            "import sys, time\n"
            "sys.stdin.read()\n"
            "sys.stdout.write('line-1\\n'); sys.stdout.flush(); time.sleep(0.05)\n"
            "sys.stdout.write('line-2\\n'); sys.stdout.flush()\n",
            encoding="utf-8",
        )
        script.chmod(0o755)
        chunks = []
        with mock.patch.object(cli_agent_runner, "_resolve_executable", return_value=str(script)):
            res = cli_agent_runner.run_agent_prompt("claude", "Hello", on_chunk=chunks.append)
        self.assertTrue(res["ok"])
        self.assertGreaterEqual(len(chunks), 2)

    def test_mistral_api_and_vibe_templates(self):
        self.assertEqual(llm.CLOUD_URLS["mistral"], "https://api.mistral.ai/v1")
        self.assertIn("mistral", providers.PROVIDER_TEMPLATES)
        self.assertIn("mistral_vibe", providers.PROVIDER_TEMPLATES)
        self.assertEqual(providers.PROVIDER_TEMPLATES["mistral"]["secret_name"], "MISTRAL_API_KEY")
        res = cli_agent_runner.run_agent_prompt("mistral_vibe", "Hello")
        self.assertFalse(res["ok"])
        self.assertEqual(res["error_code"], "unsupported_agent")

    def test_honest_local_status_when_zero_models(self):
        providers.upsert_provider({"id": "ollama-1", "template": "ollama", "model": "qwen2.5-coder:7b", "enabled": True}, sync_config=False)
        fake_rt = {
            "ollama": {"installed": True, "reachable": True, "models": [], "model_count": 0, "error": ""},
            "lmstudio": {"installed": True, "reachable": False, "models": [], "model_count": 0, "error": "refused"},
            "llamacpp": {"installed": False, "reachable": False, "models": [], "model_count": 0, "error": "refused"},
        }
        with mock.patch.object(llm, "local_runtime_status", return_value=fake_rt):
            listed = providers.list_providers(privacy="local-only", check_local=True)
        p = listed["providers"][0]
        self.assertFalse(p["status_honest"]["available"])
        self.assertIn("0 models", p["status_honest"]["reason"])

    def test_usage_levels_and_recipe_try_ai(self):
        data_dir = self.tmp / "data"
        data_dir.mkdir(parents=True, exist_ok=True)
        # Level 1 (Manual) disables AI execution in _try_ai
        automation.save_automation(data_dir, {"level": 1, "apply_level_defaults": True})
        txt, reason = recipes._try_ai(data_dir, "Analyze this", workflow="job_analysis")
        self.assertIsNone(txt)
        self.assertIn("Level 1", reason)

        # Level 4 (Maximum) routes to quality_first and executes via mock CLI agent when enabled
        automation.save_automation(data_dir, {"level": 4, "apply_level_defaults": True, "cli_agent_execution_enabled": True})
        providers.upsert_provider({"id": "agent-codex", "template": "codex", "provider": "codex", "type": "cli_agent", "make_default": True, "enabled": True}, sync_config=False)
        with mock.patch.object(cli_agent_runner, "run_agent_prompt", return_value={
            "ok": True, "output": "Mock analysis", "duration_ms": 12,
            "usage": {"input_tokens": 10, "output_tokens": 5, "cached_tokens": 0, "usage_source": "provider", "reported_cost_usd": None},
        }):
            txt4, meta4 = recipes._try_ai(data_dir, "Analyze this", workflow="job_analysis")
        self.assertEqual(txt4, "Mock analysis")
        self.assertEqual(meta4["provider"], "Codex CLI")
        self.assertEqual(usage.list_executions(data_dir)[0]["input_tokens"], 10)

    def test_phase2_task_recipe_provider_routing_and_provenance(self):
        import threading
        data_dir = self.tmp / "data_p2"
        data_dir.mkdir(parents=True, exist_ok=True)
        (data_dir / "career-context.md").write_text("# Career Context\n- Python, Design Systems\n", encoding="utf-8")
        providers.upsert_provider({"id": "agent-codex", "template": "codex", "provider": "codex", "type": "cli_agent", "enabled": True}, sync_config=False)

        # 1) run_recipe forwards job_text -> text and explicit provider_id to start_task
        with mock.patch.object(automation.TASKS, "start_task", return_value={"id": "t1", "status": "queued"}) as m_start:
            res = recipes.run_recipe(
                data_dir,
                "analyze_job",
                params={"company": "Acme", "role": "Designer", "job_text": "Remote Figma role"},
                provider_id="agent-codex",
            )
        self.assertTrue(res["ok"])
        called_params = m_start.call_args[0][2]
        self.assertEqual(called_params["text"], "Remote Figma role")
        self.assertEqual(called_params["provider_id"], "agent-codex")

        # 2) Level 1 (Manual): auto -> deterministic with manual policy & usage; explicit AI -> error
        automation.save_automation(data_dir, {"level": 1, "apply_level_defaults": True})
        t_auto = automation.TASKS.start_task(data_dir, "analyze_job", {"company": "Acme", "role": "Designer", "text": "Remote Figma", "provider_id": "auto"}, trigger_source="user")
        for _ in range(40):
            cur = automation.TASKS.get_task(data_dir, t_auto["id"])
            if cur and cur["status"] not in ("queued", "running"):
                break
            threading.Event().wait(0.05)
        self.assertEqual(cur["status"], "completed")
        self.assertEqual(cur["routing_policy"], "manual")
        self.assertIn("Level 1", cur["routing_reason"])
        self.assertEqual((cur.get("usage") or {}).get("usage_source"), "none")

        t_req = automation.TASKS.start_task(data_dir, "analyze_job", {"company": "Acme", "role": "Designer", "text": "Remote Figma", "provider_id": "agent-codex"}, trigger_source="user")
        for _ in range(40):
            cur_req = automation.TASKS.get_task(data_dir, t_req["id"])
            if cur_req and cur_req["status"] not in ("queued", "running"):
                break
            threading.Event().wait(0.05)
        self.assertEqual(cur_req["status"], "error")
        self.assertIn("Level 1", cur_req["error"])

        # 3) Level 2 + explicit unavailable provider -> honest error
        automation.save_automation(data_dir, {"level": 2, "apply_level_defaults": True, "cli_agent_execution_enabled": True})
        t_bad = automation.TASKS.start_task(data_dir, "analyze_job", {"company": "Acme", "role": "Designer", "text": "Remote Figma", "provider_id": "nonexistent-prov"}, trigger_source="user")
        for _ in range(40):
            cur_bad = automation.TASKS.get_task(data_dir, t_bad["id"])
            if cur_bad and cur_bad["status"] not in ("queued", "running"):
                break
            threading.Event().wait(0.05)
        self.assertEqual(cur_bad["status"], "error")
        self.assertIn("not configured", cur_bad["error"])

        # 4) Level 2 + explicit available CLI provider -> routing_policy=user_selected & usage stored on task
        with mock.patch.object(automation.router, "_evaluate_cli_agent", return_value=("ok", "", "")), \
             mock.patch.object(cli_agent_runner, "run_agent_prompt", return_value={
                 "ok": True,
                 "output": '{"summary": "Strong design systems fit"}',
                 "duration_ms": 25,
                 "usage": {"input_tokens": 42, "output_tokens": 11, "cached_tokens": 0, "usage_source": "provider", "reported_cost_usd": None},
             }):
            t_ok = automation.TASKS.start_task(data_dir, "analyze_job", {"company": "Acme", "role": "Designer", "text": "Remote Figma", "provider_id": "agent-codex"}, trigger_source="user")
            for _ in range(40):
                cur_ok = automation.TASKS.get_task(data_dir, t_ok["id"])
                if cur_ok and cur_ok["status"] not in ("queued", "running"):
                    break
                threading.Event().wait(0.05)
        self.assertEqual(cur_ok["status"], "completed")
        self.assertEqual(cur_ok["routing_policy"], "user_selected")
        self.assertEqual(cur_ok["provider_name"], "Codex CLI")
        self.assertEqual((cur_ok.get("usage") or {}).get("input_tokens"), 42)
        self.assertEqual((cur_ok.get("usage") or {}).get("output_tokens"), 11)
        self.assertEqual((cur_ok.get("usage") or {}).get("usage_source"), "provider")

    def test_phase3_unified_provider_status_and_level3_persistence(self):
        # 1) LM Studio stopped & Ollama 0 models -> available=False with honest reasons
        providers.upsert_provider({"id": "ollama-1", "template": "ollama", "enabled": True}, sync_config=False)
        providers.upsert_provider({"id": "lms-1", "template": "lmstudio", "enabled": True}, sync_config=False)
        fake_rt = {
            "ollama": {"installed": True, "reachable": True, "models": [], "model_count": 0, "error": ""},
            "lmstudio": {"installed": True, "reachable": False, "models": [], "model_count": 0, "error": "refused"},
            "llamacpp": {"installed": False, "reachable": False, "models": [], "model_count": 0, "error": "refused"},
        }
        with mock.patch.object(llm, "local_runtime_status", return_value=fake_rt):
            listed = providers.list_providers(privacy="local-only", check_local=True)
        by_id = {p["id"]: p for p in listed["providers"]}
        self.assertFalse(by_id["ollama-1"]["status_honest"]["available"])
        self.assertEqual(by_id["ollama-1"]["status_honest"]["reason"], "Server running with 0 models installed.")
        self.assertFalse(by_id["lms-1"]["status_honest"]["available"])
        self.assertFalse(by_id["lms-1"]["status_honest"]["authenticated"])
        self.assertEqual(by_id["lms-1"]["status_honest"]["reason"], "Local server is not running.")

        # 2) Antigravity executable ("agy") resolution consistency even when executable field is empty
        providers.upsert_provider({"id": "agent-agy", "template": "antigravity", "provider": "antigravity", "type": "cli_agent", "executable": "", "enabled": True}, sync_config=False)
        with mock.patch.object(cli_agent_runner, "_resolve_executable", side_effect=lambda exe: "/usr/local/bin/agy" if exe == "agy" else None):
            lp = providers.list_providers(privacy="cloud-ok", check_local=False)
            agy_prov = next(p for p in lp["providers"] if p["id"] == "agent-agy")
            agy_ba = providers.compute_provider_status(
                {"type": "cli_agent", "provider": "antigravity", "executable": "agy", "is_local": False, "enabled": True},
                privacy="cloud-ok",
                configured=True,
            )
        self.assertTrue(agy_prov["status_honest"]["installed"])
        self.assertEqual(agy_prov["status_honest"]["installed"], agy_ba["installed"])
        self.assertEqual(agy_prov["status_honest"]["available"], agy_ba["available"])

        # 3) test_provider() on a CLI agent succeeds without stray "0 models" error
        providers.upsert_provider({"id": "agent-codex", "template": "codex", "provider": "codex", "type": "cli_agent", "enabled": True}, sync_config=False)
        fake_proc = mock.Mock(returncode=0, stdout="codex 0.177.4\n", stderr="")
        with mock.patch.object(cli_agent_runner, "_resolve_executable", return_value="/usr/local/bin/codex"), \
             mock.patch("subprocess.run", return_value=fake_proc), \
             mock.patch.object(cli_agent_runner, "run_agent_prompt", return_value={"ok": True, "output": "ok", "usage": {}}):
            tp = providers.test_provider("agent-codex")
        self.assertTrue(tp["ok"])
        self.assertEqual(tp["status"], "ok")

        # 4) record_execution_outcome updates tested/authenticated/working consistently
        providers.record_execution_outcome("agent-codex", True)
        with mock.patch.object(cli_agent_runner, "_resolve_executable", return_value="/usr/local/bin/codex"):
            ok_prov = next(p for p in providers.list_providers(privacy="cloud-ok")["providers"] if p["id"] == "agent-codex")
        self.assertTrue(ok_prov["status_honest"]["tested"])
        self.assertTrue(ok_prov["status_honest"]["authenticated"])
        self.assertTrue(ok_prov["status_honest"]["working"])

        providers.record_execution_outcome("agent-codex", False, "HTTP 401 unauthorized")
        with mock.patch.object(cli_agent_runner, "_resolve_executable", return_value="/usr/local/bin/codex"):
            err_prov = next(p for p in providers.list_providers(privacy="cloud-ok")["providers"] if p["id"] == "agent-codex")
        self.assertTrue(err_prov["status_honest"]["tested"])
        self.assertFalse(err_prov["status_honest"]["authenticated"])
        self.assertFalse(err_prov["status_honest"]["available"])
        self.assertFalse(err_prov["status_honest"]["working"])

        # 5) Level 3 permission override persistence with locked submit_application
        d3 = self.tmp / "data_p3_lvl3"
        d3.mkdir(parents=True, exist_ok=True)
        automation.save_automation(d3, {"level": 3, "apply_level_defaults": True})
        saved = automation.save_automation(d3, {"permissions": {"fill_application_forms": "disabled", "submit_application": "automatic"}})
        reloaded = automation.load_automation(d3)
        self.assertEqual(saved["level"], 3)
        self.assertEqual(reloaded["permissions"]["fill_application_forms"], "disabled")
        self.assertEqual(reloaded["permissions"]["search_jobs"], "automatic")
        self.assertEqual(reloaded["permissions"]["submit_application"], "explicit_approval")


if __name__ == "__main__":
    unittest.main()
