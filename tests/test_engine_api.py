"""HTTP API for the daily engine, review queue and OS schedule (fake OS, temp workspace)."""
import functools
import json
import os
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("HIREFRAME_NO_SYSTEM_BANNER", "1")  # tests never raise a real system banner
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

import daily_engine  # noqa: E402
import hfcore  # noqa: E402
import os_scheduler  # noqa: E402
import review_queue  # noqa: E402
import serve  # noqa: E402
from test_daily_engine import _seed  # noqa: E402
from test_os_scheduler import FakeOS  # noqa: E402


class EngineApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.data = self.root / "ws"
        self.data.mkdir()
        _seed(self.data)
        (self.root / "config").write_text("DATA_DIR=%s\nPRIVACY=local-only\nLANG=en\nMODEL_PROVIDER=none\nAGENT=none\n" % self.data)
        self._cfg = hfcore.CONFIG
        hfcore.CONFIG = self.root / "config"
        self._env = os.environ.get("HIREFRAME_DATA")
        os.environ["HIREFRAME_DATA"] = str(self.data)
        self.fake = FakeOS()
        self._orig_cls = serve.os_scheduler.OSScheduler
        serve.os_scheduler.OSScheduler = functools.partial(self._orig_cls, system="Darwin", home=self.root / "home", runner=self.fake, uid=501)
        port = serve.free_port(18950)
        serve.Handler.data_dir = self.data
        serve.Handler.token = "tok-eng"
        serve.Handler.port = port
        self.httpd = serve._HireframeHTTPServer(("127.0.0.1", port), serve.Handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.base = "http://127.0.0.1:%d/api/" % port

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        serve.os_scheduler.OSScheduler = self._orig_cls
        hfcore.CONFIG = self._cfg
        if self._env is None:
            os.environ.pop("HIREFRAME_DATA", None)
        else:
            os.environ["HIREFRAME_DATA"] = self._env
        self.tmp.cleanup()

    def call(self, path, body=None, method=None):
        req = urllib.request.Request(self.base + path, data=None if body is None else json.dumps(body).encode(),
                                     headers={"X-Hireframe-Token": "tok-eng", "Content-Type": "application/json"},
                                     method=method or ("POST" if body is not None else "GET"))
        try:
            with urllib.request.urlopen(req, timeout=20) as r:
                return r.status, json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            raw = e.read().decode()
            try:
                return e.code, json.loads(raw or "{}")
            except ValueError:
                return e.code, {"text": raw}

    def test_status_run_and_history(self):
        code, st = self.call("engine/status")
        self.assertEqual((code, st["state"], st["last_run"]), (200, "idle", None))
        self.assertIn("submit any application", st["boundaries"]["needs_your_approval"])
        self.assertFalse(st["schedule"]["active"])
        code, r = self.call("engine/run", {})
        self.assertEqual((code, r["started"]), (202, True))
        for _ in range(100):
            time.sleep(0.1)
            st = self.call("engine/status")[1]
            if st["state"] == "idle" and st["last_run"]:
                break
        self.assertEqual(st["last_run"]["status"], "completed")
        self.assertEqual(st["last_run"]["progress"]["done"], 7)
        self.assertEqual(st["history"][0]["trigger"], "dashboard")
        code, run = self.call("engine/runs/" + st["last_run"]["id"])
        self.assertEqual((code, run["id"]), (200, st["last_run"]["id"]))
        self.assertEqual(self.call("engine/runs/nope")[0], 404)
        self.assertEqual(self.call("engine/resume", {})[0], 404)

    def test_run_refused_while_running(self):
        started, release = threading.Event(), threading.Event()
        orig = daily_engine._stage_discover

        def slow(*a, **k):
            started.set()
            release.wait(10)
            return orig(*a, **k)

        daily_engine._stage_discover = slow
        try:
            self.assertEqual(self.call("engine/run", {})[0], 202)
            self.assertTrue(started.wait(5))
            code, st = self.call("engine/status")
            self.assertEqual(st["state"], "running")
            self.assertEqual(st["current"]["progress"]["current"], "discover")
            self.assertEqual(self.call("engine/run", {})[0], 409)
        finally:
            release.set()
            daily_engine._stage_discover = orig
            time.sleep(1.0)

    def test_resume_endpoint_finishes_interrupted_run(self):
        run = daily_engine._new_run("api0000001", "user", {})
        run["stages"]["preflight"]["status"] = "completed"
        run["status"] = "interrupted"
        daily_engine._save_run(self.data, run)
        st = self.call("engine/status")[1]
        self.assertEqual((st["state"], st["resumable_run_id"]), ("needs_attention", "api0000001"))
        self.assertEqual(self.call("engine/resume", {})[0], 202)
        for _ in range(100):
            time.sleep(0.1)
            if daily_engine.get_run(self.data, "api0000001")["status"] == "completed":
                break
        self.assertEqual(daily_engine.get_run(self.data, "api0000001")["status"], "completed")

    def test_review_decisions_need_explicit_human_confirmation(self):
        it = review_queue.add_prepared(self.data, {"company": "Acme", "role": "Designer", "url": "https://x.example/a", "filled": [], "needs_you": []})
        for body in ({}, {"actor": "user"}, {"actor": "agent", "confirm": True}, {"actor": "user", "confirm": "true"}):
            self.assertEqual(self.call("review/%s/approve" % it["id"], body)[0], 403, body)
        self.assertEqual(self.call("review")[1]["items"][0]["status"], "ready_for_review")
        self.assertEqual(self.call("review/%s/mark_submitted" % it["id"], {"actor": "user", "confirm": True})[0], 409)
        code, r = self.call("review/%s/approve" % it["id"], {"actor": "user", "confirm": True})
        self.assertEqual((code, r["item"]["status"]), (200, "approved"))
        self.assertEqual(self.call("review/rv-none/approve", {"actor": "user", "confirm": True})[0], 404)
        self.assertEqual(self.call("review/%s/send_it" % it["id"], {"actor": "user", "confirm": True})[0], 404)

    def test_schedule_install_reports_os_confirmation_and_removal(self):
        code, st = self.call("schedule", {"time": "07:30", "frequency": "weekdays"})
        self.assertEqual(code, 200)
        self.assertTrue(st["active"])
        self.assertEqual((st["time"], st["frequency"]), ("07:30", "weekdays"))
        self.assertTrue(self.call("engine/status")[1]["schedule"]["active"])
        self.fake.loaded = False  # the OS drops it behind our back
        self.assertFalse(self.call("schedule")[1]["active"])
        self.assertEqual(self.call("schedule", {"time": "99:99"})[0], 400)
        code, st = self.call("schedule", {"action": "remove"})
        self.assertFalse(st["active"])


if __name__ == "__main__":
    unittest.main()
