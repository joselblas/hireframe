import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

import automation  # noqa: E402
import hfcore  # noqa: E402
import task_store  # noqa: E402
import usage  # noqa: E402


class TaskStoreTests(unittest.TestCase):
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
            "Basics\nName: Alex Rivera\nContact email: alex@example.com\nLocation: Madrid\n\nSkills\n- Figma\n",
            encoding="utf-8",
        )

    def tearDown(self):
        hfcore.CONFIG_DIR = self.orig_cfg_dir
        hfcore.CONFIG = self.orig_cfg
        self.tmp.cleanup()

    def _wait_task(self, tm, tid):
        for _ in range(80):
            t = tm.get_task(self.data, tid)
            if t and t["status"] != "running":
                return t
            time.sleep(0.025)
        return tm.get_task(self.data, tid)

    def test_1_persistent_creation_update_and_restart_survival(self):
        tm1 = automation.TaskManager()
        t = tm1.start_task(self.data, "analyze_job", {"company": "Acme", "role": "Designer", "text": "Figma"}, trigger_source="user")
        done = self._wait_task(tm1, t["id"])
        self.assertEqual(done["status"], "completed")

        # New TaskManager instance (simulating restart) sees the persisted task
        tm2 = automation.TaskManager()
        listed = tm2.list_tasks(self.data)
        self.assertTrue(any(x["id"] == t["id"] and x["status"] == "completed" for x in listed))

    def test_2_atomic_concurrent_updates_preserve_all_tasks(self):
        errs = []

        def worker(i):
            try:
                tid = f"task-conc-{i}"
                task_store.create_task(self.data, tid, "analyze_job", {"company": f"Co{i}", "role": "PM"}, trigger_source="user", boot_id="boot-1")
                task_store.update_task(self.data, tid, status="completed", summary=f"done-{i}")
            except Exception as e:
                errs.append(e)

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(12)]
        for th in threads:
            th.start()
        for th in threads:
            th.join()
        self.assertEqual(errs, [])
        loaded = task_store.load_tasks(self.data)["tasks"]
        self.assertEqual(len(loaded), 12)

    def test_3_boot_reconciliation_marks_stale_running_as_interrupted(self):
        task_store.create_task(self.data, "task-stale-1", "prepare_application", {"company": "OldCo", "role": "Lead"}, trigger_source="user", boot_id="old-boot")
        tm = automation.TaskManager()
        tasks = tm.list_tasks(self.data)
        stale = next(x for x in tasks if x["id"] == "task-stale-1")
        self.assertEqual(stale["status"], "interrupted")
        self.assertIn("restart", stale["error"].lower())

    def test_4_independent_jobs_allowed_and_duplicate_running_blocked(self):
        task_store.create_task(self.data, "task-a", "analyze_job", {"company": "Alpha", "role": "PM"}, trigger_source="user", boot_id="b1")
        # Independent job of same workflow succeeds
        task_store.create_task(self.data, "task-b", "analyze_job", {"company": "Beta", "role": "PM"}, trigger_source="user", boot_id="b1")
        # Duplicate concurrent run for Alpha PM is blocked
        with self.assertRaises(RuntimeError):
            task_store.create_task(self.data, "task-a2", "analyze_job", {"company": "Alpha", "role": "PM"}, trigger_source="user", boot_id="b1")
        # After completion, deliberate re-analysis is allowed
        task_store.update_task(self.data, "task-a", status="completed")
        task_store.create_task(self.data, "task-a3", "analyze_job", {"company": "Alpha", "role": "PM"}, trigger_source="user", boot_id="b1")

    def test_5_corrupted_tasks_json_not_overwritten(self):
        p = task_store.tasks_path(self.data)
        p.write_text("{not valid json", encoding="utf-8")
        res = task_store.load_tasks(self.data)
        self.assertTrue(res["corrupted"])
        self.assertEqual(res["tasks"], [])
        self.assertEqual(p.read_text(encoding="utf-8"), "{not valid json")

    def test_6_executions_linked_to_task_id_and_historical_compat(self):
        # Historical row without task_id
        (self.data / "executions.jsonl").write_text(
            json.dumps({"id": "exec-old", "workflow": "job_scoring", "status": "ok", "provider_name": "ollama"}) + "\n",
            encoding="utf-8",
        )
        tm = automation.TaskManager()
        t = tm.start_task(self.data, "analyze_job", {"company": "Acme", "role": "Designer", "text": "Figma"}, trigger_source="user")
        self._wait_task(tm, t["id"])
        execs = usage.list_executions(self.data, limit=10)
        self.assertEqual(execs[0]["task_id"], t["id"])
        self.assertEqual(execs[1]["id"], "exec-old")

    def test_7_retention_pruning_keeps_attention_and_200_terminal_without_losing_audit(self):
        task_store.create_task(self.data, "task-attn", "prepare_application", {"company": "AttnCo", "role": "PM"}, trigger_source="user", boot_id="b1")
        task_store.update_task(self.data, "task-attn", status="paused_for_approval")
        for i in range(210):
            tid = f"task-term-{i:03d}"
            task_store.create_task(self.data, tid, "analyze_job", {"company": f"Co{i}", "role": "PM"}, trigger_source="user", boot_id="b1")
            task_store.update_task(self.data, tid, status="completed")
        usage.record_execution(self.data, {"task_id": "task-term-000", "workflow": "analyze_job", "status": "ok", "summary": "kept"})
        tasks = task_store.load_tasks(self.data)["tasks"]
        self.assertEqual(len(tasks), 201)
        self.assertTrue(any(t["id"] == "task-attn" for t in tasks))
        self.assertEqual(len(usage.list_executions(self.data, limit=10)), 1)
        self.assertTrue((self.data / "activity.csv").exists())

    def test_8_http_tasks_and_executions_endpoints(self):
        task_store.create_task(self.data, "task-http-1", "prepare_application", {"company": "HttpCo", "role": "Designer"}, trigger_source="user", boot_id="old-boot")
        sub_cfg = self.root / ".config" / "hireframe"
        sub_cfg.mkdir(parents=True, exist_ok=True)
        proc = subprocess.Popen(
            [sys.executable, str(REPO / "scripts" / "serve.py"), "--no-open", "--ready-json", "--data", str(self.data), "--port", "18931"],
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
            with urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{port}/api/tasks", headers={"X-Hireframe-Token": tok}), timeout=5) as r:
                d = json.loads(r.read().decode("utf-8"))
            self.assertEqual(d["attention_count"], 1)
            self.assertEqual(d["tasks"][0]["status"], "interrupted")
            with urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{port}/api/tasks/task-http-1", headers={"X-Hireframe-Token": tok}), timeout=5) as r:
                one = json.loads(r.read().decode("utf-8"))
            self.assertEqual(one["id"], "task-http-1")
            with urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{port}/api/executions", headers={"X-Hireframe-Token": tok}), timeout=5) as r:
                ex = json.loads(r.read().decode("utf-8"))
            self.assertIn("active", ex)
            self.assertIn("history", ex)
        finally:
            proc.terminate()
            proc.wait(timeout=5)


if __name__ == "__main__":
    unittest.main()
