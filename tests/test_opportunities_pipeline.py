#!/usr/bin/env python3
"""Targeted tests for Opportunities vs Application Pipeline backend alignment."""
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

import cache_store  # noqa: E402
import hfcore  # noqa: E402
import hireframe  # noqa: E402


class OpportunitiesPipelineBackendTests(unittest.TestCase):
    def test_normalize_url_strips_www_http_and_tracking(self):
        u1 = cache_store.normalize_url("http://www.nngroup.com/careers/sr-ux/?utm_source=linkedin&ref=abc#top")
        u2 = cache_store.normalize_url("https://nngroup.com/careers/sr-ux/")
        self.assertEqual(u1, u2)
        self.assertEqual(u1, "https://nngroup.com/careers/sr-ux")

    def test_is_applied_record_canonical_statuses(self):
        for st in ("applied", "submitted", "waiting", "follow-up", "screen", "interview", "offer", "in conversation (at risk)"):
            self.assertTrue(hfcore.is_applied_record({"status": st}), st)
        self.assertFalse(hfcore.is_applied_record({"status": "found"}))
        self.assertFalse(hfcore.is_applied_record({"status": "new"}))

    def test_build_shortlist_excludes_applied_and_cross_source_duplicates(self):
        today = date.today().isoformat()
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            tracker_p = data / "tracker.csv"
            rows = [
                {
                    "date_found": today,
                    "company": "Nielsen Norman Group",
                    "role": "Senior Experience Designer (EU)",
                    "source": "linkedin",
                    "score": "4.8",
                    "gate_result": "pass",
                    "status": "applied",
                    "date_applied": today,
                    "url": "https://www.nngroup.com/careers/sr-ux/?utm_source=linkedin",
                },
                {
                    "date_found": today,
                    "company": "NN/g",
                    "role": "Sr Experience Designer",
                    "source": "indeed",
                    "score": "4.7",
                    "gate_result": "pass",
                    "status": "new",
                    "date_applied": "",
                    "url": "http://nngroup.com/careers/sr-ux?ref=indeed",
                },
                {
                    "date_found": today,
                    "company": "Cedar Labs",
                    "role": "Staff Product Designer",
                    "source": "ashby",
                    "score": "4.5",
                    "gate_result": "pass",
                    "status": "new",
                    "date_applied": "",
                    "url": "https://cedar.example/jobs/staff-designer",
                },
            ]
            hfcore.write_csv(tracker_p, rows, hfcore.TRACKER_HEAD)
            picked, made_by = hireframe.build_shortlist(data, {"TOP_N": "5"})
            self.assertEqual(made_by, "lite")
            self.assertEqual(len(picked), 1)
            self.assertEqual(picked[0]["company"], "Cedar Labs")


if __name__ == "__main__":
    unittest.main()
