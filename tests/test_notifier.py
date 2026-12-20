"""Notifications: preferences, one event per run, privacy, delivery paths, and the HTTP surface (temp workspace, fake banner)."""
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("HIREFRAME_NO_SYSTEM_BANNER", "1")  # tests never raise a real system banner
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

import daily_engine  # noqa: E402
import hfcore  # noqa: E402
import notifier  # noqa: E402
import serve  # noqa: E402
from test_daily_engine import CAND, _seed  # noqa: E402


def run_obj(run_id="run-1", outcome="completed", added=2, qualified=2, cvs=2, forms=None, failed_stage=""):
    stages = {"discover": {"status": "completed"}}
    if failed_stage:
        stages[failed_stage] = {"status": "failed"}
    return {"id": run_id, "status": "failed" if outcome == "failed" else "completed", "outcome": outcome, "stages": stages,
            "artifacts": {"qualified_jobs": [{"company": "SecretCo", "role": "Secret Role"}] * qualified, "tracker_added": added,
                          "generated_cvs": [{"ok": True, "company": "SecretCo"}] * cvs,
                          "prepared_forms": forms if forms is not None else [{"company": "SecretCo", "status": "ready_for_user_review", "stage": "filled"}] * 2}}


class Base(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name)
        (self.data / "activity.csv").write_text("time,actor,action,detail,file\n", encoding="utf-8")
        self.banners = []

    def tearDown(self):
        self.tmp.cleanup()

    def banner(self, title, body):
        self.banners.append((title, body))
        return True

    def send(self, obj, **kw):
        return notifier.notify_run(self.data, obj, banner=self.banner, **kw)

    def box(self):
        return json.loads((self.data / notifier.OUTBOX_FILE).read_text())


class PreferencesTests(Base):
    def test_defaults_are_on_and_quiet(self):
        p = notifier.load_prefs(self.data)
        self.assertTrue(all(p[k] for k in ("enabled", "run_completed", "new_opportunity", "failure", "action_required")))
        self.assertEqual(p["background_banners"], "important")

    def test_save_persists_and_ignores_junk(self):
        p = notifier.save_prefs(self.data, {"run_completed": False, "failure": "yes", "background_banners": "loud", "evil": True})
        self.assertFalse(p["run_completed"])
        self.assertTrue(p["failure"])
        self.assertEqual(p["background_banners"], "important")
        self.assertNotIn("evil", json.loads((self.data / notifier.PREFS_FILE).read_text()))
        self.assertFalse(notifier.load_prefs(self.data)["run_completed"], "a fresh read, as a scheduled run does, sees it")

    def test_corrupt_file_falls_back_to_defaults(self):
        (self.data / notifier.PREFS_FILE).write_text("{not json", encoding="utf-8")
        self.assertTrue(notifier.load_prefs(self.data)["enabled"])


class EventTests(Base):
    def test_summary_text_carries_counts_only(self):
        self.assertEqual(self.send(run_obj()), "run_completed")
        text = json.dumps(self.box())
        self.assertIn("2 new opportunities match your criteria", text)
        self.assertNotIn("SecretCo", text)
        self.assertNotIn("Secret Role", text)

    def test_no_new_matches(self):
        self.send(run_obj(added=0, qualified=0, cvs=0, forms=[]))
        self.assertIn("No new matches today", self.box()[0]["body"])

    def test_failure_beats_everything_and_points_to_where_to_look(self):
        self.assertEqual(self.send(run_obj(outcome="failed", failed_stage="discover")), "failure")
        b = self.box()[0]["body"]
        self.assertIn("discover step", b)
        self.assertIn("logs/", b)

    def test_action_required_only_for_a_real_blocker(self):
        stuck = [{"company": "X", "status": "manual_handoff", "stage": "needs_login"}]
        self.assertEqual(self.send(run_obj("a", forms=stuck)), "action_required")
        self.assertEqual(self.send(run_obj("b", forms=[{"status": "manual_handoff", "stage": "opened_no_form"}])), "run_completed")

    def test_one_notification_per_run_even_when_called_twice(self):
        self.assertEqual(self.send(run_obj("same")), "run_completed")
        self.assertEqual(self.send(run_obj("same")), "", "a resumed or repeated finish must not notify again")
        self.assertEqual(len(self.box()), 1)

    def test_a_failure_then_the_resumed_success_are_two_different_events(self):
        self.assertEqual(self.send(run_obj("r", outcome="failed", failed_stage="discover")), "failure")
        self.assertEqual(self.send(run_obj("r")), "run_completed")

    def test_each_preference_is_respected(self):
        notifier.save_prefs(self.data, {"run_completed": False})
        self.assertEqual(self.send(run_obj("a")), "new_opportunity", "summary off: the matches still count")
        notifier.save_prefs(self.data, {"new_opportunity": False})
        self.assertEqual(self.send(run_obj("b")), "")
        notifier.save_prefs(self.data, {"failure": False})
        self.assertEqual(self.send(run_obj("c", outcome="failed")), "")
        notifier.save_prefs(self.data, {"action_required": False, "run_completed": True})
        self.assertEqual(self.send(run_obj("d", forms=[{"stage": "needs_login", "status": "manual_handoff"}])), "run_completed")
        notifier.save_prefs(self.data, {"enabled": False})
        self.assertEqual(self.send(run_obj("e")), "")
        self.assertEqual(self.banners, [])


class DeliveryTests(Base):
    def test_closed_app_only_banners_what_needs_you(self):
        self.send(run_obj("ok"))
        self.assertEqual(self.banners, [], "a normal summary never interrupts; it waits for the app")
        self.assertEqual(len(notifier.pending(self.data)), 1)
        self.send(run_obj("bad", outcome="failed", failed_stage="discover"))
        self.assertEqual(len(self.banners), 1)
        self.assertEqual(len(notifier.pending(self.data)), 1, "the failure was delivered by the system, the summary still waits")

    def test_banner_modes(self):
        notifier.save_prefs(self.data, {"background_banners": "all"})
        self.send(run_obj("a"))
        self.assertEqual(len(self.banners), 1)
        notifier.save_prefs(self.data, {"background_banners": "off"})
        self.send(run_obj("b", outcome="failed"))
        self.assertEqual(len(self.banners), 1)
        self.assertEqual(len(notifier.pending(self.data)), 1)

    def test_open_app_delivers_natively_not_by_banner(self):
        notifier.touch_heartbeat(self.data)
        self.assertTrue(notifier.app_active(self.data))
        self.send(run_obj("bad", outcome="failed"))
        self.assertEqual(self.banners, [])
        ev = notifier.pending(self.data)
        self.assertEqual(len(ev), 1)
        notifier.acknowledge(self.data, ev[0]["id"])
        self.assertEqual(notifier.pending(self.data), [])
        self.assertEqual(self.box()[0]["status"], "delivered")

    def test_a_refused_permission_or_broken_banner_never_breaks_the_run(self):
        def boom(title, body):
            raise OSError("no notification service")
        self.assertEqual(notifier.notify_run(self.data, run_obj("x", outcome="failed"), banner=boom), "")
        self.assertEqual(notifier.notify_run(self.data, run_obj("y", outcome="failed"), banner=lambda t, b: False), "failure")
        self.assertEqual(self.box()[-1]["status"], "failed")

    def test_old_events_are_not_replayed(self):
        self.send(run_obj("old"))
        items = self.box()
        items[0]["created"] = "2020-01-01T00:00:00"
        (self.data / notifier.OUTBOX_FILE).write_text(json.dumps(items), encoding="utf-8")
        self.assertEqual(notifier.pending(self.data), [])


class LegacyPathTests(Base):
    def test_legacy_commands_share_preferences_and_one_per_day(self):
        self.assertTrue(notifier.notify_simple(self.data, "legacy-daily:1", "run_completed", "t", "b", banner=self.banner))
        self.assertFalse(notifier.notify_simple(self.data, "legacy-daily:2", "run_completed", "t", "b", banner=self.banner), "same day, same kind")
        notifier.save_prefs(self.data, {"enabled": False})
        self.assertFalse(notifier.notify_simple(self.data, "reminders:1", "run_completed", "t", "b", banner=self.banner))

    def test_no_other_osascript_path_remains(self):
        offenders = []
        for p in (ROOT / "scripts").glob("*.py"):
            if p.name != "notifier.py" and ("osascript" in p.read_text(encoding="utf-8") or "display dialog" in p.read_text(encoding="utf-8")):
                offenders.append(p.name)
        self.assertEqual(offenders, [])
        src = (ROOT / "scripts" / "notifier.py").read_text(encoding="utf-8")
        self.assertNotIn("display dialog", src)


class EngineIntegrationTests(Base):
    def setUp(self):
        super().setUp()
        _seed(self.data)
        self._env = os.environ.get("HIREFRAME_DATA")
        os.environ["HIREFRAME_DATA"] = str(self.data)
        p = mock.patch.object(notifier, "system_banner", self.banner)
        p.start()
        self.addCleanup(p.stop)
        self.addCleanup(lambda: os.environ.pop("HIREFRAME_DATA", None) if self._env is None else os.environ.__setitem__("HIREFRAME_DATA", self._env))

    def test_a_scheduled_style_run_notifies_once_and_a_second_run_of_the_day_does_not_repeat_the_id(self):
        res = daily_engine.run_daily(self.data, trigger="scheduled", mock_candidates=[dict(CAND)])
        self.assertEqual(res["status"], "completed")
        self.assertEqual(res["artifacts"]["notification_sent"], "run_completed")
        self.assertEqual(len([e for e in self.box() if e["run_id"] == res["id"]]), 1)
        self.assertNotIn("Acme", json.dumps(self.box()), "no company name in a notification")

    def test_disabled_notifications_do_not_stop_the_run(self):
        notifier.save_prefs(self.data, {"enabled": False})
        res = daily_engine.run_daily(self.data, trigger="scheduled", mock_candidates=[dict(CAND)])
        self.assertEqual((res["status"], res["artifacts"]["notification_sent"]), ("completed", ""))
        self.assertEqual(self.banners, [])

    def test_a_failed_run_is_reported_with_a_banner_when_the_app_is_closed(self):
        with mock.patch.object(daily_engine, "_stage_discover", side_effect=RuntimeError("network down")):
            res = daily_engine.run_daily(self.data, trigger="scheduled", mock_candidates=[dict(CAND)])
        self.assertEqual(res["status"], "failed")
        self.assertEqual(res["artifacts"]["notification_sent"], "failure")
        self.assertEqual(len(self.banners), 1)
        self.assertNotIn("network down", self.banners[0][1], "raw error text stays in the logs")


class HttpTests(Base):
    def setUp(self):
        super().setUp()
        port = serve.free_port(18990)
        serve.Handler.data_dir = self.data
        serve.Handler.token = "tok-n"
        serve.Handler.port = port
        self.httpd = serve._HireframeHTTPServer(("127.0.0.1", port), serve.Handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.base = "http://127.0.0.1:%d/api/" % port
        self._cfg = hfcore.CONFIG
        cfg = self.data / "config"
        cfg.write_text("DATA_DIR=%s\nPRIVACY=local-only\nLANG=en\n" % self.data, encoding="utf-8")
        hfcore.CONFIG = cfg

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        hfcore.CONFIG = self._cfg
        super().tearDown()

    def call(self, path, body=None):
        req = urllib.request.Request(self.base + path, data=None if body is None else json.dumps(body).encode(),
                                     headers={"X-Hireframe-Token": "tok-n", "Content-Type": "application/json"}, method="POST" if body is not None else "GET")
        with urllib.request.urlopen(req, timeout=10) as r:
            return json.loads(r.read().decode())

    def test_prefs_roundtrip_pending_and_ack(self):
        self.assertTrue(self.call("notifications/prefs")["enabled"])
        saved = self.call("notifications/prefs", {"failure": False, "background_banners": "off"})
        self.assertFalse(saved["failure"])
        self.assertFalse(notifier.load_prefs(self.data)["failure"], "stored for scheduled runs, which never touch the server")
        notifier.notify_run(self.data, run_obj("h"), banner=self.banner)
        ev = self.call("notifications/pending")["events"]
        self.assertEqual(len(ev), 1)
        self.assertTrue(notifier.app_active(self.data), "polling marks the app as open")
        self.call("notifications/ack", {"id": ev[0]["id"], "delivered": True})
        self.assertEqual(self.call("notifications/pending")["events"], [])


if __name__ == "__main__":
    unittest.main()
