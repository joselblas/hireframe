#!/usr/bin/env python3
"""Synthetic tests for the autonomous daily engine: resume/recovery, duplicate
execution, canonical tracker writes, rejected-listing logging and today.json.

No network, no paid providers, no real user data: every test runs against an
isolated temporary workspace with mocked discovery and browser runtimes.
"""
import json
import os
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("HIREFRAME_NO_SYSTEM_BANNER", "1")  # tests never raise a real system banner
sys.path.insert(0, str(ROOT / "scripts"))

import browser_runtime  # noqa: E402
import daily_engine  # noqa: E402
import hfcore  # noqa: E402
import providers  # noqa: E402

CAND = {
    "company": "Acme",
    "role": "Product Designer",
    "url": "https://jobs.example/acme-designer",
    "location": "Remote, Spain",
    "source": "synthetic",
    "gate_result": "pass",
    "score": 4.5,
    "scorer": "rough",
    "match": "Figma and design systems",
    "gap": "no mobile work",
    "skills_missing": "swiftui",
    "text": "Remote product design role using Figma and design systems.",
}


def _seed(data_dir, with_sources=False):
    (data_dir / "cv").mkdir(parents=True, exist_ok=True)
    (data_dir / "career-context.md").write_text(
        "# Basics\nName: Test User\nEmail: test@example.com\nLocation: Madrid, Spain\n\n"
        "# Skills\nProduct Design, Figma, design systems\n",
        encoding="utf-8",
    )
    (data_dir / "profile.yml").write_text(
        "target_roles:\n  - Designer\nwork_mode: any\nnever_apply: []\n",
        encoding="utf-8",
    )
    (data_dir / "tracker.csv").write_text(
        "date_found,company,role,source,url,score,gate_result,status,notes,cv_version\n",
        encoding="utf-8",
    )
    (data_dir / "activity.csv").write_text("time,actor,action,detail,file\n", encoding="utf-8")
    if with_sources:
        (data_dir / "sources.csv").write_text(
            "name,type,target,enabled\nTestFeed,rss,https://feed.example/rss,yes\n",
            encoding="utf-8",
        )


class DailyEngineTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.data = self.root / "data"
        self.data.mkdir()
        _seed(self.data)
        self.cfg_path = self.root / "config"
        self.cfg_path.write_text(
            "DATA_DIR=%s\nPRIVACY=local-only\nLANG=en\nMODEL_PROVIDER=none\nAGENT=none\n" % self.data,
            encoding="utf-8",
        )
        self.reg_path = self.root / "providers.json"
        self.reg_path.write_text(json.dumps({"version": 1, "routing_policy": "local_first", "providers": []}), encoding="utf-8")

        self._orig_cfg = hfcore.CONFIG
        self._orig_reg = providers._registry_path
        self._orig_env = {k: os.environ.get(k) for k in ("HIREFRAME_DATA", "HIREFRAME_BROWSER_WORKER", "HIREFRAME_BROWSER_WORKER_PYTHON")}
        hfcore.CONFIG = self.cfg_path
        providers._registry_path = lambda: self.reg_path
        os.environ["HIREFRAME_DATA"] = str(self.data)
        for k in ("HIREFRAME_BROWSER_WORKER", "HIREFRAME_BROWSER_WORKER_PYTHON"):
            os.environ.pop(k, None)

        self._patches = [
            mock.patch.object(browser_runtime, "detect_runtime", return_value={"available": False, "reason": "test", "python": "", "system_browsers": []}),
            mock.patch.object(daily_engine.cv_generator, "generate_tailored_cv", return_value={
                "ok": True, "fact_check_ok": True, "fact_errors": [], "fact_warnings": [],
                "md_path": "cv/acme-product-designer-tailored.md", "docx_path": "", "pdf_path": "",
                "pdf_generated": False, "evidence_used": [], "master_sha256": "",
            }),
        ]
        for p in self._patches:
            p.start()

    def tearDown(self):
        for p in self._patches:
            p.stop()
        hfcore.CONFIG = self._orig_cfg
        providers._registry_path = self._orig_reg
        for k, v in self._orig_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        browser_runtime.BROWSER.stop_all()
        self.tmp.cleanup()

    def test_resume_after_interrupt(self):
        res = daily_engine.run_daily(self.data, trigger="test", mock_candidates=[dict(CAND)], stop_after_stage="fit_assessment")
        self.assertEqual(res["status"], "interrupted")
        self.assertEqual(res["stages"]["preflight"]["status"], "completed")
        self.assertEqual(res["stages"]["discover"]["status"], "completed")
        self.assertEqual(res["stages"]["fit_assessment"]["status"], "completed")
        self.assertEqual(res["stages"]["cv_generation"]["status"], "pending")
        run_id = res["id"]

        res2 = daily_engine.resume_run(self.data, run_id)
        self.assertEqual(res2["status"], "completed")
        self.assertEqual(res2["stages"]["record_and_notify"]["status"], "completed")

        rows = hfcore.read_csv(self.data / "tracker.csv")
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["company"], "Acme")
        self.assertEqual(rows[0]["status"], "shortlisted")
        self.assertEqual(rows[0]["cv_version"], "cv/acme-product-designer-tailored.md")

        self.assertTrue((self.data / "today.json").is_file())
        today = json.loads((self.data / "today.json").read_text(encoding="utf-8"))
        self.assertEqual(len(today["top"]), 1)
        self.assertEqual(today["top"][0]["company"], "Acme")

    def test_concurrent_run_guard(self):
        ev = threading.Event()
        started = threading.Event()

        def blocking_discover(data_dir, run_obj, mock_sources=None, mock_candidates=None):
            started.set()
            ev.wait(timeout=5)
            run_obj["artifacts"]["candidates_raw"] = []
            run_obj["artifacts"]["sources_checked"] = []
            return "blocked"

        with mock.patch.object(daily_engine, "_stage_discover", side_effect=blocking_discover):
            t = threading.Thread(target=lambda: daily_engine.run_daily(self.data, trigger="test", mock_candidates=[]))
            t.start()
            self.assertTrue(started.wait(timeout=5), "first run did not start")
            with self.assertRaises(RuntimeError):
                daily_engine.run_daily(self.data, trigger="test", mock_candidates=[])
            ev.set()
            t.join(timeout=10)
        self.assertFalse(t.is_alive())

    def test_idempotent_no_duplicate_rows(self):
        for _ in range(2):
            res = daily_engine.run_daily(self.data, trigger="test", mock_candidates=[dict(CAND)])
            self.assertEqual(res["status"], "completed")
        rows = hfcore.read_csv(self.data / "tracker.csv")
        matches = [r for r in rows if r.get("company") == "Acme"]
        self.assertEqual(len(matches), 1, "tracker must not accumulate duplicate rows across runs")
        self.assertEqual(matches[0]["status"], "shortlisted")

    def test_tracker_backup_created(self):
        daily_engine.run_daily(self.data, trigger="test", mock_candidates=[dict(CAND)])
        backups = list(self.data.glob("tracker.before-*.csv"))
        self.assertTrue(backups, "canonical tracker writes must keep a backup")

    def test_rejected_listing_logged(self):
        _seed(self.data, with_sources=True)
        gated_rss = (
            "<rss><channel><item><title>Software Engineer</title>"
            "<link>https://feed.example/job/eng</link><description>Remote engineering role</description>"
            "</item></channel></rss>"
        )
        with mock.patch("scout_feeds.get", return_value=gated_rss):
            res = daily_engine.run_daily(self.data, trigger="test")
        self.assertEqual(res["status"], "completed")
        rows = hfcore.read_csv(self.data / "tracker.csv")
        gated = [r for r in rows if str(r.get("gate_result", "")).startswith("fail")]
        self.assertEqual(len(gated), 1, "rejected listings must be recorded with a reason")
        self.assertIn("title", gated[0]["gate_result"])
        self.assertEqual(gated[0]["status"], "gated")

    def test_today_json_compatible(self):
        daily_engine.run_daily(self.data, trigger="test", mock_candidates=[dict(CAND)])
        today = json.loads((self.data / "today.json").read_text(encoding="utf-8"))
        for key in ("date", "generated", "mode", "top", "reminders", "skills_to_check", "perspective"):
            self.assertIn(key, today)
        self.assertEqual(today["mode"], "engine")


if __name__ == "__main__":
    unittest.main()