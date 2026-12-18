#!/usr/bin/env python3
"""Focused synthetic tests for Smart Routing, enriched usage, scheduler, and Control Centre API."""
import json
import os
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
from datetime import datetime, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import automation  # noqa: E402
import browser_runtime  # noqa: E402
import hfcore  # noqa: E402
import providers  # noqa: E402
import router  # noqa: E402
import scheduler  # noqa: E402
import serve  # noqa: E402
import task_store  # noqa: E402
import usage  # noqa: E402


MOCK_WORKER_CODE = '''import json, sys
for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    req = json.loads(line)
    rid, cmd = req.get("id"), req.get("cmd")
    if cmd == "close":
        sys.stdout.write(json.dumps({"id": rid, "ok": True, "result": {"closed": True}}) + "\\n")
        sys.stdout.flush()
        break
    res = {"pong": True} if cmd == "ping" else {"url": "about:blank", "title": "Mock Blank", "headings": [], "text_excerpt": "", "links": [], "forms": [], "signals": {"captcha_detected": False, "login_detected": False}}
    sys.stdout.write(json.dumps({"id": rid, "ok": True, "result": res}) + "\\n")
    sys.stdout.flush()
'''


def _seed_workspace(data_dir):
    (data_dir / "cv").mkdir(parents=True, exist_ok=True)
    (data_dir / "career-context.md").write_text(
        "# Basics\nName: Test User\nEmail: test@example.com\nLocation: Madrid\n\n"
        "# Skills\nProduct Design, Figma\n",
        encoding="utf-8",
    )
    (data_dir / "profile.yml").write_text("name: Test User\nemail: test@example.com\nlocation: Madrid\n", encoding="utf-8")
    (data_dir / "tracker.csv").write_text(
        "date_found,company,role,source,url,score,status,outcome,notes\n"
        "2026-12-16,Acme,Product Designer,linkedin,https://example.com/acme,4.5,new,,Strong match\n",
        encoding="utf-8",
    )
    (data_dir / "today.json").write_text(
        json.dumps({"top": [{"company": "Acme", "role": "Product Designer", "score": 4.5, "url": "https://example.com/acme", "match": "Figma"}]}),
        encoding="utf-8",
    )
    (data_dir / "activity.csv").write_text("time,actor,action,detail,file\n", encoding="utf-8")


class SmartRoutingSchedulerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.data_dir = self.root / "data"
        self.data_dir.mkdir()
        _seed_workspace(self.data_dir)
        self.cfg_path = self.root / "config"
        self.cfg_path.write_text("DATA_DIR=%s\nPRIVACY=local-only\nLANG=en\n" % self.data_dir, encoding="utf-8")
        self.reg_path = self.root / "providers.json"
        self.reg_path.write_text(json.dumps({"version": 1, "routing_policy": "local_first", "providers": []}), encoding="utf-8")

        self._orig_cfg = hfcore.CONFIG
        self._orig_reg = providers._registry_path
        self._orig_env = {k: os.environ.get(k) for k in ("HIREFRAME_DATA", "HIREFRAME_BROWSER_WORKER", "HIREFRAME_BROWSER_WORKER_PYTHON")}
        hfcore.CONFIG = self.cfg_path
        providers._registry_path = lambda: self.reg_path
        os.environ["HIREFRAME_DATA"] = str(self.data_dir)

        self.worker_path = self.root / "mock_worker.py"
        self.worker_path.write_text(MOCK_WORKER_CODE, encoding="utf-8")
        os.environ["HIREFRAME_BROWSER_WORKER"] = str(self.worker_path)
        os.environ["HIREFRAME_BROWSER_WORKER_PYTHON"] = sys.executable

    def tearDown(self):
        scheduler.DAEMON.stop()
        browser_runtime.BROWSER.stop_all()
        hfcore.CONFIG = self._orig_cfg
        providers._registry_path = self._orig_reg
        for k, v in self._orig_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self.tmp.cleanup()

    def test_1_smart_routing_classification_budget_and_simulation(self):
        self.assertEqual(router.classify_access_kind(None), "deterministic")
        self.assertEqual(router.classify_access_kind({"type": "local"}), "local")
        self.assertEqual(router.classify_access_kind({"type": "api"}), "api_key")
        self.assertEqual(router.classify_access_kind({"type": "cli_agent"}), "subscription_cli")

        # Configure a paid API provider and exceed monthly budget -> must fall back without silent paid fallback
        providers.upsert_provider({
            "id": "ext-openai", "template": "openai", "provider": "openai",
            "type": "api", "model": "gpt-4o", "is_local": False, "is_paid": True,
            "make_default": True, "enabled": True,
        }, sync_config=False)
        usage.save_limits(self.data_dir, {"monthly_limit_usd": 0.01, "block_on_limit": True})
        usage.record_execution(self.data_dir, {
            "task": "Old run", "workflow": "job_analysis", "provider_name": "OpenAI",
            "integration_type": "api", "model": "gpt-4o", "input_tokens": 50000, "output_tokens": 10000,
        })
        r_over = router.route_task("job_analysis", privacy="cloud-ok", policy="local_first", data_dir=self.data_dir)
        self.assertEqual(r_over["mode"], "deterministic")
        self.assertFalse(r_over["budget_ok"])
        self.assertTrue(r_over["fallback_reason"])

        # Simulation must not mutate active policy or level
        before_pol = router.get_policy()
        sim = router.recommend_configuration(self.data_dir, level=4, privacy="cloud-ok", policy_override="quality_first")
        self.assertTrue(sim["is_simulation"])
        self.assertEqual(sim["level"], 4)
        self.assertEqual(router.get_policy(), before_pol)

        # Apply recommended restores policy and clears workflow overrides
        providers.set_workflow_routing({"job_analysis": "ext-openai"})
        applied = router.apply_recommended_configuration(self.data_dir, level=2)
        self.assertFalse(applied["is_simulation"])
        self.assertEqual(router.get_policy(), "local_first")
        self.assertEqual(providers.load_registry().get("workflow_routing", {}).get("job_analysis"), "default")

    def test_2_usage_provenance_and_errors(self):
        usage.record_execution(self.data_dir, {
            "task": "Test API", "workflow": "job_analysis", "provider_name": "OpenAI",
            "integration_type": "api", "model": "gpt-4o-mini", "status": "error",
            "error": "HTTP 429 rate limit", "input_tokens": 100, "output_tokens": 20, "usage_source": "provider",
        })
        usage.record_execution(self.data_dir, {
            "task": "Test Local", "workflow": "cv_adaptation", "provider_name": "Ollama",
            "integration_type": "local", "model": "qwen3:14b", "status": "ok", "cache_hit": True,
        })
        s = usage.summarize_usage(self.data_dir)
        self.assertEqual(len(s["recent_executions"]), 2)
        oa = next(x for x in s["by_provider"] if x["provider_name"] == "OpenAI")
        self.assertEqual(oa["access_kind"], "api_key")
        self.assertEqual(oa["errors"], 1)
        self.assertEqual(oa["rate_limits"], 1)
        self.assertTrue(oa["tokens_measured"])
        self.assertTrue(oa["last_activity"])

    def test_3_scheduler_permissions_idempotency_and_retries(self):
        st0 = scheduler.get_status(self.data_dir)
        self.assertTrue(all(not r["enabled"] for r in st0["routines"]))
        self.assertTrue(scheduler.compute_next_run("daily", "08:30", now=datetime(2026, 12, 17, 8, 0)))

        # Enable weekly-review -> tick when due runs once, second tick same day skips duplicate
        scheduler.save_routine(self.data_dir, {"id": "weekly-review", "enabled": True, "schedule": "daily", "time": "08:00"})
        t_due = datetime.now() + timedelta(days=1, hours=2)
        ran1 = scheduler.tick(self.data_dir, now=t_due)
        self.assertEqual(len(ran1), 1)
        self.assertEqual(ran1[0]["status"], "completed")

        # Force next_run_at back into the past and tick again same day -> skipped_duplicate.
        # Use midnight on t_due's date so the routine is due regardless of the wall-clock
        # hour (t_due = now + 1 day + 2 h can land before 08:00 when now crosses midnight).
        p = self.data_dir / "scheduler.json"
        raw = json.loads(p.read_text(encoding="utf-8"))
        for r in raw["routines"]:
            if r["id"] == "weekly-review":
                r["next_run_at"] = t_due.strftime("%Y-%m-%d 00:00:00")
        p.write_text(json.dumps(raw), encoding="utf-8")
        ran2 = scheduler.tick(self.data_dir, now=t_due)
        self.assertEqual(len(ran2), 1)
        self.assertEqual(ran2[0]["status"], "skipped_duplicate")

        # Paused automation skips scheduled run
        automation.save_automation(self.data_dir, {"paused": True})
        ran_paused = scheduler.run_routine(self.data_dir, "weekly-review", trigger="scheduled", now=t_due + timedelta(days=1))
        self.assertEqual(ran_paused["status"], "skipped_paused")
        automation.save_automation(self.data_dir, {"paused": False})

        # Granular permission: Level 2 has search_jobs='ask', so scheduled daily-discovery is skipped_needs_approval
        automation.save_automation(self.data_dir, {"level": 2, "apply_level_defaults": True})
        r_ask = scheduler.run_routine(self.data_dir, "daily-discovery", trigger="scheduled", now=t_due + timedelta(days=2))
        self.assertEqual(r_ask["status"], "skipped_needs_approval")

        # Level 3 has generate_cv_drafts='automatic' -> prepare_top_drafts creates paused_for_approval draft and deduplicates
        automation.save_automation(self.data_dir, {"level": 3, "apply_level_defaults": True})
        r_prep = scheduler.run_routine(self.data_dir, "daily-prep", trigger="user", only_steps=["prepare_top_drafts"])
        self.assertEqual(r_prep["status"], "completed")
        time.sleep(0.5)
        tasks = task_store.load_tasks(self.data_dir)["tasks"]
        self.assertTrue(any(t["workflow"] == "prepare_application" and t["status"] == "paused_for_approval" for t in tasks))
        r_prep2 = scheduler.run_routine(self.data_dir, "daily-prep", trigger="user", only_steps=["prepare_top_drafts"])
        self.assertEqual(r_prep2["steps"][0]["skipped_duplicates"], 1)

        # Retry failed run
        failed_entry = {
            "id": "run-fail1", "routine_id": "weekly-review", "trigger": "scheduled",
            "started_at": "2026-12-17 07:00:00", "completed_at": "2026-12-17 07:00:01",
            "status": "partial", "steps": [{"step": "review_pipeline", "status": "completed"}, {"step": "analyze_bottlenecks", "status": "error", "error": "boom"}],
            "error": "boom", "idempotency_key": "weekly-review:2026-12-16",
        }
        scheduler._append_history(self.data_dir, "weekly-review", failed_entry)
        retried = scheduler.retry_run(self.data_dir, "run-fail1")
        self.assertEqual(retried["status"], "completed")
        self.assertEqual(len(retried["steps"]), 1)
        self.assertEqual(retried["steps"][0]["step"], "analyze_bottlenecks")

    def test_4_control_centre_and_scheduler_http_endpoints(self):
        port = serve.free_port(18900)
        self.assertIsNotNone(port)
        serve.Handler.data_dir = self.data_dir
        serve.Handler.token = "tok-cc-99"
        serve.Handler.port = port
        httpd = serve._HireframeHTTPServer(("127.0.0.1", port), serve.Handler)
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        hdrs = {"X-Hireframe-Token": "tok-cc-99", "Content-Type": "application/json"}
        try:
            with urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:%d/api/control-centre" % port, headers=hdrs), timeout=5) as r:
                cc = json.loads(r.read().decode("utf-8"))
                self.assertIn("recommendation", cc)
                self.assertIn("scheduler", cc)

            req_sim = urllib.request.Request(
                "http://127.0.0.1:%d/api/routing/simulate" % port,
                data=json.dumps({"level": 3, "policy_override": "lowest_cost"}).encode("utf-8"),
                headers=hdrs, method="POST",
            )
            with urllib.request.urlopen(req_sim, timeout=5) as r:
                sim = json.loads(r.read().decode("utf-8"))
                self.assertTrue(sim["is_simulation"])

            req_bt = urllib.request.Request("http://127.0.0.1:%d/api/browser/test" % port, data=b"{}", headers=hdrs, method="POST")
            with urllib.request.urlopen(req_bt, timeout=10) as r:
                bt = json.loads(r.read().decode("utf-8"))
                self.assertTrue(bt["ok"])

            req_run = urllib.request.Request(
                "http://127.0.0.1:%d/api/scheduler/run" % port,
                data=json.dumps({"routine_id": "weekly-review"}).encode("utf-8"),
                headers=hdrs, method="POST",
            )
            with urllib.request.urlopen(req_run, timeout=5) as r:
                rr = json.loads(r.read().decode("utf-8"))
                self.assertTrue(rr["ok"])
                self.assertEqual(rr["run"]["status"], "completed")
        finally:
            httpd.shutdown()
            httpd.server_close()


if __name__ == "__main__":
    unittest.main()
