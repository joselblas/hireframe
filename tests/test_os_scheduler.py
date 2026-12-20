"""Scheduler tests. The OS is faked through an injectable runner and a temp HOME, so these run
on any platform and never touch the real launchd, Task Scheduler, systemd or crontab.

They exercise the real install / status / remove logic for each backend, and the rule that
a schedule is only reported active when the (fake) OS confirms it."""
import json
import os
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

import daily_engine  # noqa: E402
import hfcore  # noqa: E402
import os_scheduler  # noqa: E402
from test_daily_engine import CAND, _seed  # noqa: E402


class FakeOS:
    """Records calls and answers like a minimal OS scheduler."""

    def __init__(self, accept=True):
        self.calls = []
        self.loaded = False
        self.accept = accept
        self.cron = ""
        self.tasks = set()
        self.enabled = False

    def __call__(self, argv, input_text=None):
        self.calls.append(list(argv))
        a = argv
        if a[0] == "launchctl":
            if a[1] == "bootstrap":
                self.loaded = self.accept
                return (0, "", "") if self.accept else (5, "", "Bootstrap failed: 5: Input/output error")
            if a[1] == "load":
                return (1, "", "load failed")
            if a[1] == "bootout":
                self.loaded = False
                return 0, "", ""
            if a[1] == "print":
                return (0, "state = waiting\n\tlast exit code = 0\n", "") if self.loaded else (113, "", "Could not find service")
        if a[0] == "schtasks":
            if a[1] == "/Create":
                if self.accept:
                    self.tasks.add(a[a.index("/TN") + 1])
                return (0, "SUCCESS", "") if self.accept else (1, "", "ERROR: Access is denied.")
            if a[1] == "/Query":
                tn = a[a.index("/TN") + 1]
                if tn in self.tasks:
                    return 0, "Next Run Time:  21/12/2026 8:30:00\nLast Result:    0\nScheduled Task State: Enabled\n", ""
                return 1, "", "ERROR: The system cannot find the file specified."
            if a[1] == "/Delete":
                self.tasks.discard(a[a.index("/TN") + 1])
                return 0, "", ""
        if a[0] == "systemctl":
            if a[2:3] == ["show-environment"]:
                return 0, "", ""
            if "enable" in a:
                self.enabled = self.accept
                return (0, "", "") if self.accept else (1, "", "Failed to connect to bus")
            if "disable" in a:
                self.enabled = False
                return 0, "", ""
            if "is-enabled" in a:
                return (0, "enabled\n", "") if self.enabled else (1, "disabled\n", "")
            if "is-active" in a:
                return (0, "active\n", "") if self.enabled else (3, "inactive\n", "")
            if "show" in a:
                return 0, "NextElapseUSecRealtime=Mon 2026-12-21 08:30:00 CET\n", ""
            return 0, "", ""
        if a[0] == "crontab":
            if a[1] == "-l":
                return 0, self.cron, ""
            if a[1] == "-":
                self.cron = input_text or ""
                return 0, "", ""
        return 127, "", "unknown"


def has_all(name):
    return "/usr/bin/" + name


class OSSchedulerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.data = self.root / "dev-workspace"
        self.data.mkdir()
        self.home = self.root / "home"
        self.home.mkdir()
        self.fake = FakeOS()

    def tearDown(self):
        self.tmp.cleanup()

    def sched(self, system, fake=None, has=has_all):
        return os_scheduler.OSScheduler(self.data, system=system, home=self.home, runner=fake or self.fake, uid=501,
                                        py="/usr/bin/python3", script="/repo/scripts/hireframe.py", has=has)

    # -- macOS
    def test_launchd_install_status_remove(self):
        s = self.sched("Darwin")
        self.assertFalse(s.status()["active"])
        st = s.install("07:45", "weekdays")
        self.assertTrue(st["active"], st["diagnostics"])
        self.assertEqual(st["confirmed_by"], "launchctl print")
        self.assertTrue(st["enabled"])
        plist = s.plist_path.read_text()
        self.assertIn("<string>--engine</string>", plist)
        self.assertIn("<string>--scheduled</string>", plist)
        self.assertIn(str(self.data.resolve()), plist, "the unit must name the workspace explicitly")
        self.assertEqual(plist.count("<key>Weekday</key>"), 5)
        self.assertIn("<key>Hour</key><integer>7</integer>", plist)
        self.assertTrue(st["next_run"])
        cfg = os_scheduler.load_config(self.data)
        self.assertEqual((cfg["time"], cfg["frequency"], cfg["enabled"]), ("07:45", "weekdays", True))
        st = s.remove()
        self.assertFalse(st["active"])
        self.assertFalse(s.plist_path.exists())
        self.assertFalse(os_scheduler.load_config(self.data)["enabled"])

    def test_not_reported_active_when_os_refuses(self):
        fake = FakeOS(accept=False)
        s = self.sched("Darwin", fake)
        st = s.install("08:30")
        self.assertFalse(st["active"])
        self.assertFalse(st["enabled"], "saved config must not claim enabled when the OS did not confirm")
        self.assertTrue(any("bootstrap" in d for d in st["diagnostics"]))
        self.assertTrue(s.plist_path.exists())

    def test_file_present_but_not_loaded_is_not_active(self):
        s = self.sched("Darwin")
        s.install("08:30")
        self.fake.loaded = False  # e.g. user logged out / agent unloaded
        st = s.status()
        self.assertTrue(st["installed"])
        self.assertFalse(st["active"])
        self.assertTrue(st["diagnostics"])

    def test_two_workspaces_get_separate_units(self):
        other = self.root / "live-workspace"
        other.mkdir()
        self.assertNotEqual(os_scheduler.label_for(self.data), os_scheduler.label_for(other))

    # -- Windows
    def test_windows_task_scheduler(self):
        s = self.sched("Windows")
        st = s.install("09:15", "daily")
        self.assertTrue(st["active"], st["diagnostics"])
        self.assertEqual(st["next_run_source"], "os")
        xml = (self.data / "logs" / (s.task + ".xml")).read_bytes().decode("utf-16")
        self.assertIn("<StartWhenAvailable>true</StartWhenAvailable>", xml, "must catch up after sleep")
        self.assertIn("<RunOnlyIfNetworkAvailable>true</RunOnlyIfNetworkAvailable>", xml)
        self.assertIn("IgnoreNew", xml, "must not start a second instance")
        self.assertIn("--scheduled", xml)
        self.assertFalse(s.remove()["active"])

    # -- Linux
    def test_systemd_timer(self):
        s = self.sched("Linux")
        st = s.install("06:00", "weekdays")
        self.assertEqual(st["backend"], "systemd")
        self.assertTrue(st["active"], st["diagnostics"])
        timer = (s.systemd_dir / (s.task + ".timer")).read_text()
        self.assertIn("OnCalendar=Mon..Fri *-*-* 06:00:00", timer)
        self.assertIn("Persistent=true", timer, "missed runs must fire after the machine wakes")
        service = (s.systemd_dir / (s.task + ".service")).read_text()
        self.assertIn("--engine", service)
        self.assertIn("Next", "Next" if st["next_run"] else "")
        self.assertFalse(s.remove()["active"])
        self.assertFalse((s.systemd_dir / (s.task + ".timer")).exists())

    def test_cron_fallback_when_no_systemd(self):
        def has(name):
            return "/usr/bin/crontab" if name == "crontab" else None
        s = self.sched("Linux", has=has)
        st = s.install("10:05")
        self.assertEqual(st["backend"], "cron")
        self.assertTrue(st["active"])
        self.assertIn("5 10 * * *", self.fake.cron)
        self.assertIn("--scheduled", self.fake.cron)
        self.assertFalse(s.remove()["active"])
        self.assertNotIn(s.task, self.fake.cron)

    def test_no_scheduler_available(self):
        s = self.sched("Linux", has=lambda n: None)
        with self.assertRaises(os_scheduler.SchedulerError):
            s.install("08:30")

    def test_invalid_input_rejected(self):
        s = self.sched("Darwin")
        for bad in ("25:00", "8", "08:61", ""):
            with self.assertRaises(os_scheduler.SchedulerError):
                s.install(bad)
        with self.assertRaises(os_scheduler.SchedulerError):
            s.install("08:30", "hourly")

    def test_legacy_unit_replaced(self):
        legacy = self.home / "Library" / "LaunchAgents" / (os_scheduler.LEGACY_LABEL + ".plist")
        legacy.parent.mkdir(parents=True)
        legacy.write_text("<plist/>")
        self.sched("Darwin").install("08:30")
        self.assertFalse(legacy.exists(), "the old schedule ran the legacy workflow and must not coexist")

    def test_next_run_computation(self):
        from datetime import datetime
        fri = datetime(2026, 12, 18, 12, 0)  # Friday noon
        self.assertEqual(os_scheduler.compute_next_run("08:30", "daily", now=fri), "2026-12-19 08:30")
        self.assertEqual(os_scheduler.compute_next_run("08:30", "weekdays", now=fri), "2026-12-21 08:30")
        self.assertEqual(os_scheduler.compute_next_run("13:00", "weekdays", now=fri), "2026-12-18 13:00")


class ScheduledEngineTests(unittest.TestCase):
    """What the scheduled job actually does: same engine, no overlap, no repeats, offline safe."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name) / "data"
        self.data.mkdir()
        _seed(self.data)
        self._env = os.environ.get("HIREFRAME_DATA")
        os.environ["HIREFRAME_DATA"] = str(self.data)

    def tearDown(self):
        if self._env is None:
            os.environ.pop("HIREFRAME_DATA", None)
        else:
            os.environ["HIREFRAME_DATA"] = self._env
        self.tmp.cleanup()

    def _patch_cv(self):
        return mock.patch.object(daily_engine.cv_generator, "generate_tailored_cv", return_value={
            "ok": True, "md_path": "cv/x.md", "docx_path": "", "pdf_path": "", "evidence_used": []})

    def test_offline_defers_without_creating_a_run(self):
        res = daily_engine.run_scheduled(self.data, online_check=lambda: False)
        self.assertEqual((res["status"], res["reason"]), ("deferred", "offline"))
        self.assertEqual(daily_engine.list_runs(self.data), [])

    def test_no_second_run_after_a_good_one_today(self):
        with self._patch_cv():
            first = daily_engine.run_daily(self.data, trigger="user", mock_candidates=[dict(CAND)])
        self.assertEqual(first["status"], "completed")
        res = daily_engine.run_scheduled(self.data, online_check=lambda: True)
        self.assertEqual((res["status"], res["reason"]), ("skipped", "already_done_today"))
        self.assertEqual(len(daily_engine.list_runs(self.data)), 1)

    def test_scheduled_run_resumes_todays_interrupted_run(self):
        with self._patch_cv():
            part = daily_engine.run_daily(self.data, trigger="user", mock_candidates=[dict(CAND)], stop_after_stage="fit_assessment")
            self.assertEqual(part["status"], "interrupted")
            res = daily_engine.run_scheduled(self.data, online_check=lambda: True)
        self.assertEqual(res["id"], part["id"], "must continue the same run, not start a duplicate")
        self.assertEqual(res["status"], "completed")
        self.assertEqual(len(daily_engine.list_runs(self.data)), 1)

    def test_overlap_is_skipped_not_queued(self):
        started, release = threading.Event(), threading.Event()

        def slow(data_dir, run_obj, mock_sources=None, mock_candidates=None):
            started.set()
            release.wait(10)
            run_obj["artifacts"]["candidates_raw"] = []
            return "slow"

        with mock.patch.object(daily_engine, "_stage_discover", slow):
            t = threading.Thread(target=lambda: daily_engine.run_daily(self.data, trigger="user"))
            t.start()
            self.assertTrue(started.wait(5))
            res = daily_engine.run_scheduled(self.data, online_check=lambda: True)
            self.assertEqual((res["status"], res["reason"]), ("skipped", "already_running"))
            st = daily_engine.engine_status(self.data)
            self.assertEqual(st["state"], "running")
            release.set()
            t.join(15)

    def test_cross_process_lock_blocks_second_process(self):
        script = (
            "import sys,time;sys.path.insert(0,%r);import hfcore,daily_engine;"
            "from pathlib import Path;d=Path(%r)\n"
            "with hfcore.locked_file(daily_engine._engine_lock(d)):\n print('locked',flush=True);time.sleep(6)\n"
        ) % (str(ROOT / "scripts"), str(self.data))
        p = subprocess.Popen([sys.executable, "-c", script], stdout=subprocess.PIPE, text=True)
        try:
            self.assertEqual(p.stdout.readline().strip(), "locked")
            with self.assertRaises(daily_engine.EngineBusy):
                daily_engine.run_daily(self.data, trigger="test", mock_candidates=[])
            self.assertEqual(daily_engine.engine_status(self.data)["state"], "running")
        finally:
            p.kill()
            p.wait()

    def test_crashed_run_is_recovered_as_resumable(self):
        run = daily_engine._new_run("crash00001", "user", {})
        run["stages"]["preflight"]["status"] = "completed"
        run["stages"]["discover"]["status"] = "running"
        daily_engine._save_run(self.data, run)
        st = daily_engine.engine_status(self.data)
        self.assertEqual(st["state"], "needs_attention")
        self.assertEqual(st["resumable_run_id"], "crash00001")
        self.assertEqual(daily_engine.get_run(self.data, "crash00001")["stages"]["discover"]["status"], "pending")
        with self._patch_cv():
            res = daily_engine.resume_run(self.data, "crash00001", mock_candidates=[dict(CAND)])
        self.assertEqual(res["status"], "completed")
        self.assertEqual(daily_engine.engine_status(self.data)["state"], "idle")

    def test_resume_rejects_completed_and_unknown(self):
        with self._patch_cv():
            done = daily_engine.run_daily(self.data, mock_candidates=[dict(CAND)])
        with self.assertRaises(ValueError):
            daily_engine.resume_run(self.data, done["id"])
        with self.assertRaises(LookupError):
            daily_engine.resume_run(self.data, "nope")

    def test_protected_tracker_status_never_overwritten(self):
        with self._patch_cv():
            daily_engine.run_daily(self.data, mock_candidates=[dict(CAND)])
            hfcore.write_csv(self.data / "tracker.csv", [dict(r, status="applied") for r in hfcore.read_csv(self.data / "tracker.csv")],
                             hfcore.tracker_head(self.data / "tracker.csv"))
            run = daily_engine.run_daily(self.data, mock_candidates=[dict(CAND)])
        self.assertEqual(hfcore.read_csv(self.data / "tracker.csv")[0]["status"], "applied")
        self.assertEqual(run["artifacts"]["tracker_protected"], 1)

    def test_rejected_listings_recorded_with_reason_and_funnel(self):
        low = dict(CAND, company="Lowco", role="Designer II", url="https://jobs.example/low", score=1.2)
        failed = dict(CAND, company="Gatedco", role="Designer III", url="https://jobs.example/gated", gate_result="fail: region")
        with self._patch_cv():
            run = daily_engine.run_daily(self.data, mock_candidates=[dict(CAND), low, failed])
        rows = {r["company"]: r for r in hfcore.read_csv(self.data / "tracker.csv")}
        self.assertEqual(rows["Acme"]["status"], "shortlisted")
        self.assertEqual(rows["Lowco"]["status"], "low-fit")
        self.assertIn("below threshold", rows["Lowco"]["notes"])
        self.assertEqual(rows["Gatedco"]["status"], "gated")
        self.assertIn("fail: region", rows["Gatedco"]["gate_result"])
        f = daily_engine.summarize_run(run)["funnel"]
        self.assertEqual((f["discovered"], f["evaluated"], f["shortlisted"], f["rejected"]), (3, 2, 1, 2))
        self.assertEqual((f["reviewed"], f["submitted"]), (0, 0), "the engine never reviews or submits")

    def test_partial_success_is_reported_not_hidden(self):
        sources = [{"name": "Good", "status": "ok", "jobs": [dict(CAND)]},
                   {"name": "Walled", "status": "blocked", "login_wall": True, "error": "login required"}]
        with self._patch_cv():
            run = daily_engine.run_daily(self.data, mock_sources=sources)
        self.assertEqual(run["status"], "completed")
        self.assertEqual(run["outcome"], "completed_with_warnings")
        self.assertTrue(any("Walled" in w for w in run["warnings"]))


class CliEndToEndTests(unittest.TestCase):
    """The real CLI in a subprocess, against a local RSS feed: discovery to report, then the
    schedule lifecycle with a faked OS. Isolated HOME and workspace; no network."""

    def setUp(self):
        import http.server
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.data = self.root / "ws"
        self.data.mkdir()
        rss = ("<rss><channel><item><title>Senior Product Designer</title><link>http://feed.local/job/acme</link>"
               "<description>Remote, Spain. Figma, design systems. Salary 60000 EUR.</description></item>"
               "<item><title>Software Engineer</title><link>http://feed.local/job/eng</link>"
               "<description>Remote engineering role</description></item></channel></rss>")

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                self.send_response(200)
                self.end_headers()
                self.wfile.write(rss.encode())

            def log_message(self, *a):
                pass

        self.srv = http.server.HTTPServer(("127.0.0.1", 0), H)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        _seed(self.data)
        (self.data / "sources.csv").write_text("name,type,target,enabled\nLocal,rss,http://127.0.0.1:%d/rss,yes\n" % self.srv.server_port)
        self.env = dict(os.environ, HOME=str(self.root / "home"), HIREFRAME_DATA=str(self.data), HIREFRAME_ASSUME_ONLINE="1",
                        PRIVACY="local-only")
        (self.root / "home").mkdir()

    def tearDown(self):
        self.srv.shutdown()
        self.tmp.cleanup()

    def cli(self, *args):
        return subprocess.run([sys.executable, str(ROOT / "scripts" / "hireframe.py")] + list(args) + ["--data", str(self.data)],
                              env=self.env, capture_output=True, text=True, timeout=120)

    def test_daily_engine_cli_flow(self):
        r = self.cli("daily", "--engine", "--json")
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        out = json.loads(r.stdout)
        self.assertEqual(out["status"], "completed")
        self.assertEqual(out["funnel"]["discovered"], 2)
        self.assertEqual(out["funnel"]["shortlisted"], 1)
        rows = {x["role"]: x for x in hfcore.read_csv(self.data / "tracker.csv")}
        self.assertEqual(rows["Senior Product Designer"]["status"], "shortlisted")
        self.assertEqual(rows["Software Engineer"]["status"], "gated")
        self.assertTrue((self.data / out["report_path"]).is_file())
        # Idempotent: a second run adds no rows.
        before = len(rows)
        self.assertEqual(self.cli("daily", "--engine", "--json").returncode, 0)
        self.assertEqual(len(hfcore.read_csv(self.data / "tracker.csv")), before)
        # Status command reports the last run and nothing to resume.
        st = json.loads(self.cli("daily", "--engine", "--status", "--json").stdout)
        self.assertEqual(st["state"], "idle")
        self.assertEqual(st["last_run"]["outcome"], out["outcome"].replace("", "") or st["last_run"]["outcome"])
        # Scheduled mode after a good run today: skip, do not run again.
        sk = self.cli("daily", "--engine", "--scheduled", "--json")
        self.assertEqual(sk.returncode, 0)
        self.assertEqual(json.loads(sk.stdout)["status"], "skipped")

    def test_resume_cli_after_interruption(self):
        run = daily_engine._new_run("cli0000001", "user", {})
        run["stages"]["preflight"]["status"] = "completed"
        run["status"] = "interrupted"
        daily_engine._save_run(self.data, run)
        r = self.cli("daily", "--engine", "--resume", "--json")
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        out = json.loads(r.stdout)
        self.assertEqual((out["id"], out["status"]), ("cli0000001", "completed"))
        self.assertEqual(len([x for x in hfcore.read_csv(self.data / "tracker.csv") if x["role"] == "Senior Product Designer"]), 1)
        self.assertEqual(self.cli("daily", "--engine", "--resume").returncode, 1, "nothing left to resume")

    def test_schedule_lifecycle_runs_same_engine(self):
        """install -> status -> the exact command the unit contains -> result -> remove."""
        fake = FakeOS()
        s = os_scheduler.OSScheduler(self.data, system="Darwin", home=self.root / "home", runner=fake, uid=501)
        st = s.install("08:30")
        self.assertTrue(st["active"])
        argv = os_scheduler.load_config(self.data)["command"]
        self.assertEqual(argv[2:5], ["daily", "--engine", "--scheduled"])
        r = subprocess.run(argv, env=self.env, capture_output=True, text=True, timeout=120)
        self.assertEqual(r.returncode, 0, r.stderr + r.stdout)
        runs = daily_engine.list_runs(self.data)
        self.assertEqual(len(runs), 1)
        self.assertEqual((runs[0]["trigger"], runs[0]["status"]), ("scheduled", "completed"))
        ev = s.status()["last_event"]
        self.assertEqual(ev["event"], runs[0]["outcome"])
        self.assertFalse(s.remove()["active"])


if __name__ == "__main__":
    unittest.main()
