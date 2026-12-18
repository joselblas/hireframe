#!/usr/bin/env python3
"""Synthetic tests for read-only workspace discovery and readiness scoring."""
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import browser_runtime  # noqa: E402
import providers  # noqa: E402
import workspace_discovery  # noqa: E402
import hfcore  # noqa: E402


class WorkspaceDiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.data = self.root / "data"
        self.data.mkdir()
        self.cfg_path = self.root / "config"
        self.cfg_path.write_text("DATA_DIR=%s\nPRIVACY=local-only\nLANG=en\n" % self.data, encoding="utf-8")
        self.reg_path = self.root / "providers.json"
        self.reg_path.write_text(json.dumps({"version": 1, "routing_policy": "local_first", "providers": []}), encoding="utf-8")
        self._orig_cfg = hfcore.CONFIG
        self._orig_reg = providers._registry_path
        hfcore.CONFIG = self.cfg_path
        providers._registry_path = lambda: self.reg_path
        self._patch = mock.patch.object(browser_runtime, "detect_runtime", return_value={"available": False, "reason": "test", "python": "", "system_browsers": []})
        self._patch.start()

    def tearDown(self):
        self._patch.stop()
        hfcore.CONFIG = self._orig_cfg
        providers._registry_path = self._orig_reg
        self.tmp.cleanup()

    def test_empty_workspace_reports_missing_resources(self):
        res = workspace_discovery.discover_workspace(self.data)
        self.assertTrue(res["ok"])
        self.assertEqual(res["mode"], "new_empty")
        missing = res["missing_resources"]
        self.assertTrue(any("tracker.csv" in m for m in missing))
        self.assertTrue(any("career-context.md" in m for m in missing))
        self.assertTrue(any("profile.yml" in m for m in missing))
        self.assertLess(res["readiness_score_pct"], 50)

    def test_ready_workspace_scores_high(self):
        (self.data / "tracker.csv").write_text(
            "date_found,company,role,status,url\n2026-12-01,Acme,Designer,new,https://x.example/1\n", encoding="utf-8")
        (self.data / "career-context.md").write_text(
            "# Basics\nName: Test User\nEmail: t@example.com\nLocation: Madrid\n\n# Skills\nFigma\n", encoding="utf-8")
        (self.data / "profile.yml").write_text(
            "name: Test User\ntarget_roles:\n  - Designer\ngeography:\n  eligible_regions:\n    - Spain\n", encoding="utf-8")
        (self.data / "hooks.csv").write_text("id,title,evidence\nh1,Led design system,Shipped a design system used by 40 designers\n", encoding="utf-8")
        (self.data / "sources.csv").write_text("name,type,target,enabled\nFeed,rss,https://x.example/rss,yes\n", encoding="utf-8")
        (self.data / "cv").mkdir()
        (self.data / "cv" / "master-cv.docx").write_bytes(b"PK\x03\x04fake")
        res = workspace_discovery.discover_workspace(self.data)
        self.assertEqual(res["mode"], "existing_ready")
        self.assertGreaterEqual(res["readiness_score_pct"], 80)
        self.assertEqual(res["missing_resources"], [])
        self.assertTrue(res["tracker"]["schema_ok"])
        self.assertEqual(len(res["master_cvs"]), 1)

    def test_master_cv_language_detection(self):
        (self.data / "cv").mkdir()
        (self.data / "cv" / "Master-CV-es.docx").write_bytes(b"PK\x03\x04fake")
        (self.data / "cv" / "notes.txt").write_text("ignore me", encoding="utf-8")
        res = workspace_discovery.discover_workspace(self.data)
        self.assertEqual(len(res["master_cvs"]), 1)
        self.assertEqual(res["master_cvs"][0]["lang"], "ES")
        self.assertEqual(res["master_cvs"][0]["ext"], ".docx")

    def test_profile_missing_fields_reported(self):
        (self.data / "profile.yml").write_text("work_mode: remote_only\n", encoding="utf-8")
        (self.data / "career-context.md").write_text("# Basics\n", encoding="utf-8")
        res = workspace_discovery.discover_workspace(self.data)
        self.assertIn("name", res["missing_profile_fields"])
        self.assertIn("target_roles", res["missing_profile_fields"])

    def test_discovery_is_read_only(self):
        before = {p.name: p.read_bytes() for p in self.data.iterdir() if p.is_file()}
        workspace_discovery.discover_workspace(self.data)
        after = {p.name: p.read_bytes() for p in self.data.iterdir() if p.is_file()}
        self.assertEqual(before, after, "discover_workspace must not create or modify files")


if __name__ == "__main__":
    unittest.main()