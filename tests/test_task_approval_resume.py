import hashlib
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

import automation  # noqa: E402
import cache_store  # noqa: E402
import hfcore  # noqa: E402
import task_store  # noqa: E402


class TaskApprovalResumeTests(unittest.TestCase):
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
        (self.data / "cv").mkdir(parents=True, exist_ok=True)

    def tearDown(self):
        hfcore.CONFIG_DIR = self.orig_cfg_dir
        hfcore.CONFIG = self.orig_cfg
        self.tmp.cleanup()

    def _seed_pending(self, tid="task-app-1", company="Acme", role="Staff Designer", content="# Draft\nAlex Rivera\n"):
        rel = f"cv/{company.lower()}-{role.lower().replace(' ', '-')}-draft.md"
        (self.data / rel).write_text(content, encoding="utf-8")
        task_store.create_task(self.data, tid, "prepare_application", {"company": company, "role": role, "text": "Figma"}, trigger_source="user", boot_id="b1")
        app = {
            "required": True,
            "action_blocked": "submit_application",
            "state": "pending",
            "draft_file": rel,
            "draft_sha256": hashlib.sha256(content.encode("utf-8")).hexdigest(),
            "profile_sig": cache_store.profile_signature(self.data),
        }
        task_store.update_task(
            self.data, tid,
            status="paused_for_approval",
            completed_at="2026-12-14 00:00:00",
            result={"draft_file": rel, "action_blocked": "submit_application"},
            approval=app,
            summary="Draft ready; paused before submit for explicit user approval",
        )
        return rel

    def test_1_valid_approval_logs_activity_and_persists(self):
        self._seed_pending("task-ok-1")
        t, st, reason = task_store.approve_task(self.data, "task-ok-1", note="Looks good")
        self.assertEqual(st, "approved")
        self.assertEqual(reason, "")
        self.assertEqual(t["status"], "completed")
        self.assertEqual(t["approval"]["state"], "approved")
        self.assertEqual(t["approval"]["note"], "Looks good")
        act = (self.data / "activity.csv").read_text(encoding="utf-8")
        self.assertIn("approve draft", act)
        self.assertEqual(task_store.get_task(self.data, "task-ok-1")["approval"]["state"], "approved")

    def test_2_missing_modified_or_profile_changed_draft_expires(self):
        rel1 = self._seed_pending("task-miss")
        (self.data / rel1).unlink()
        t1, st1, _ = task_store.approve_task(self.data, "task-miss")
        self.assertEqual(st1, "expired")
        self.assertEqual(t1["approval"]["state"], "expired")

        rel2 = self._seed_pending("task-mod", company="Beta")
        (self.data / rel2).write_text("Tampered draft", encoding="utf-8")
        t2, st2, _ = task_store.approve_task(self.data, "task-mod")
        self.assertEqual(st2, "expired")

        self._seed_pending("task-prof", company="Gamma")
        (self.data / "career-context.md").write_text("Basics\nName: Alex Rivera\nLocation: Barcelona\n", encoding="utf-8")
        t3, st3, _ = task_store.approve_task(self.data, "task-prof")
        self.assertEqual(st3, "expired")

    def test_3_ineligible_approval_and_rejection_with_note(self):
        task_store.create_task(self.data, "task-an", "analyze_job", {"company": "Acme", "role": "PM"}, trigger_source="user", boot_id="b1")
        task_store.update_task(self.data, "task-an", status="completed")
        with self.assertRaises(task_store.TaskIneligibleError):
            task_store.approve_task(self.data, "task-an")

        self._seed_pending("task-rej-1", company="Vega")
        rej = task_store.reject_task(self.data, "task-rej-1", note="Wrong seniority")
        self.assertEqual(rej["status"], "cancelled")
        self.assertEqual(rej["approval"]["state"], "rejected")
        self.assertEqual(rej["approval"]["note"], "Wrong seniority")
        self.assertIn("reject draft", (self.data / "activity.csv").read_text(encoding="utf-8"))

    def test_4_concurrent_approve_reject_allows_only_one(self):
        self._seed_pending("task-race")
        results = []

        def do_app():
            try:
                _, st, _ = task_store.approve_task(self.data, "task-race")
                results.append(("approve", st))
            except task_store.TaskConflictError:
                results.append(("approve", "conflict"))

        def do_rej():
            try:
                task_store.reject_task(self.data, "task-race", note="nope")
                results.append(("reject", "ok"))
            except task_store.TaskConflictError:
                results.append(("reject", "conflict"))

        t1 = threading.Thread(target=do_app)
        t2 = threading.Thread(target=do_rej)
        t1.start(); t2.start()
        t1.join(); t2.join()
        conflicts = [r for r in results if r[1] == "conflict"]
        self.assertEqual(len(conflicts), 1)

    def test_5_path_traversal_blocked(self):
        for bad in ("../career-context.md", "/etc/passwd", "cv/../../secret.txt"):
            with self.assertRaises(task_store.TaskAccessError):
                task_store.resolve_safe_draft_path(self.data, bad)

    def test_6_retry_eligible_states_parent_child_and_ineligible_blocked(self):
        for st in task_store.RESUMABLE_STATUSES:
            tid = f"task-orig-{st}"
            task_store.create_task(self.data, tid, "analyze_job", {"company": f"Co-{st}", "role": "PM"}, trigger_source="user", boot_id="b1")
            task_store.update_task(self.data, tid, status=st)
            child, _ = task_store.create_retry_task(self.data, tid, f"task-child-{st}", trigger_source="user", boot_id="b2")
            self.assertEqual(child["parent_task_id"], tid)
            self.assertEqual(task_store.get_task(self.data, tid)["status"], st)
            with self.assertRaises(task_store.TaskConflictError):
                task_store.create_retry_task(self.data, tid, f"task-dup-{st}", trigger_source="user", boot_id="b2")

        # Completed and pending-approval tasks cannot be retried
        task_store.create_task(self.data, "task-comp", "analyze_job", {"company": "DoneCo", "role": "PM"}, trigger_source="user", boot_id="b1")
        task_store.update_task(self.data, "task-comp", status="completed")
        with self.assertRaises(task_store.TaskIneligibleError):
            task_store.create_retry_task(self.data, "task-comp", "task-comp-2", trigger_source="user", boot_id="b1")

        self._seed_pending("task-pend", company="PendCo")
        with self.assertRaises(task_store.TaskIneligibleError):
            task_store.create_retry_task(self.data, "task-pend", "task-pend-2", trigger_source="user", boot_id="b1")

    def test_7_http_draft_approve_reject_and_resume_endpoints(self):
        self._seed_pending("task-http-app", company="Acme")
        self._seed_pending("task-http-rej", company="Vega")
        task_store.create_task(self.data, "task-http-int", "analyze_job", {"company": "Beta", "role": "PM", "text": "Figma"}, trigger_source="user", boot_id="old-boot")

        sub_cfg = self.root / ".config" / "hireframe"
        sub_cfg.mkdir(parents=True, exist_ok=True)
        proc = subprocess.Popen(
            [sys.executable, str(REPO / "scripts" / "serve.py"), "--no-open", "--ready-json", "--data", str(self.data), "--port", "18932"],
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
            hdr = {"Content-Type": "application/json", "X-Hireframe-Token": tok, "Origin": f"http://127.0.0.1:{port}"}

            # GET /draft
            with urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{port}/api/tasks/task-http-app/draft", headers=hdr), timeout=5) as r:
                dr = json.loads(r.read().decode("utf-8"))
            self.assertEqual(dr["freshness"], "fresh")
            self.assertIn("Alex Rivera", dr["content"])

            # POST /approve
            with urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{port}/api/tasks/task-http-app/approve", data=b"{}", method="POST", headers=hdr), timeout=5) as r:
                ap = json.loads(r.read().decode("utf-8"))
            self.assertEqual(ap["state"], "approved")

            # POST /reject
            with urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{port}/api/tasks/task-http-rej/reject", data=b'{"note":"Not now"}', method="POST", headers=hdr), timeout=5) as r:
                rj = json.loads(r.read().decode("utf-8"))
            self.assertEqual(rj["state"], "rejected")

            # POST /resume on interrupted task
            with urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{port}/api/tasks/task-http-int/resume", data=b"{}", method="POST", headers=hdr), timeout=5) as r:
                rs = json.loads(r.read().decode("utf-8"))
            self.assertEqual(rs["task"]["parent_task_id"], "task-http-int")

            # Rejected draft cannot be retried via HTTP (400)
            with self.assertRaises(urllib.error.HTTPError) as ctx_rej:
                urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{port}/api/tasks/task-http-rej/resume", data=b"{}", method="POST", headers=hdr), timeout=5)
            self.assertEqual(ctx_rej.exception.code, 400)

            # Malformed and non-object JSON on /approve and /reject return 400
            for ep in ("approve", "reject"):
                for bad_body in (b"{bad", b'["not-an-object"]'):
                    with self.assertRaises(urllib.error.HTTPError) as ctx_bad:
                        urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{port}/api/tasks/task-http-app/{ep}", data=bad_body, method="POST", headers=hdr), timeout=5)
                    self.assertEqual(ctx_bad.exception.code, 400)
        finally:
            proc.terminate()
            proc.wait(timeout=5)

    def test_8_missing_integrity_metadata_and_rejected_retry_fail_closed(self):
        # Missing/empty draft_sha256 or profile_sig fails closed
        self._seed_pending("task-no-sha", company="NoSha")
        reg = task_store.load_tasks(self.data)["tasks"]
        for t in reg:
            if t["id"] == "task-no-sha":
                t["approval"]["draft_sha256"] = ""
        task_store._atomic_write(task_store.tasks_path(self.data), {"version": 1, "tasks": reg})
        _, st_sha, _ = task_store.approve_task(self.data, "task-no-sha")
        self.assertEqual(st_sha, "expired")

        self._seed_pending("task-no-sig", company="NoSig")
        reg2 = task_store.load_tasks(self.data)["tasks"]
        for t in reg2:
            if t["id"] == "task-no-sig":
                t["approval"]["profile_sig"] = ""
        task_store._atomic_write(task_store.tasks_path(self.data), {"version": 1, "tasks": reg2})
        _, st_sig, _ = task_store.approve_task(self.data, "task-no-sig")
        self.assertEqual(st_sig, "expired")

        # Direct backend create_retry_task on rejected draft raises TaskIneligibleError
        self._seed_pending("task-rej-direct", company="RejCo")
        task_store.reject_task(self.data, "task-rej-direct", note="no")
        with self.assertRaises(task_store.TaskIneligibleError):
            task_store.create_retry_task(self.data, "task-rej-direct", "task-rej-child", trigger_source="user", boot_id="b1")

    def test_9_corrupted_storage_and_non_utf8_draft_return_clean_500(self):
        rel = self._seed_pending("task-bin", company="BinCo")
        (self.data / rel).write_bytes(b"\xff\xfe\x00\x80")
        sub_cfg = self.root / ".config" / "hireframe"
        sub_cfg.mkdir(parents=True, exist_ok=True)
        proc = subprocess.Popen(
            [sys.executable, str(REPO / "scripts" / "serve.py"), "--no-open", "--ready-json", "--data", str(self.data), "--port", "18933"],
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
            hdr = {"X-Hireframe-Token": tok}
            with self.assertRaises(urllib.error.HTTPError) as ctx_bin:
                urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{port}/api/tasks/task-bin/draft", headers=hdr), timeout=5)
            self.assertEqual(ctx_bin.exception.code, 500)

            task_store.tasks_path(self.data).write_text("{corrupt", encoding="utf-8")
            with self.assertRaises(urllib.error.HTTPError) as ctx_cor:
                urllib.request.urlopen(urllib.request.Request(f"http://127.0.0.1:{port}/api/tasks/task-bin/approve", data=b"{}", method="POST", headers=dict(hdr, **{"Origin": f"http://127.0.0.1:{port}"})), timeout=5)
            self.assertEqual(ctx_cor.exception.code, 500)
        finally:
            proc.terminate()
            proc.wait(timeout=5)


if __name__ == "__main__":
    unittest.main()
