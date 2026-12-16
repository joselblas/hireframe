#!/usr/bin/env python3
import csv
import io
import json
import sys
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

import funnel  # noqa: E402
import hfcore  # noqa: E402
import recipes  # noqa: E402
import tracker_cli  # noqa: E402


class FunnelHistoryTests(unittest.TestCase):
    def _write_csv(self, path, head, rows):
        with open(path, "w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=head)
            w.writeheader()
            for r in rows:
                w.writerow({k: r.get(k, "") for k in head})

    def test_milestones_survive_terminal_transitions(self):
        # Interview -> rejected
        r1 = {"company": "Northstar", "role": "Lead", "status": "interview", "outcome": "interview", "date_applied": "2026-11-01", "date_outcome": "2026-11-10"}
        hfcore.latch_milestones(r1, "2026-11-10")
        r1["status"] = "closed"
        r1["outcome"] = "rejected"
        r1["date_outcome"] = "2026-11-20"
        self.assertTrue(hfcore.reached_interview(r1))
        self.assertTrue(hfcore.reached_response(r1))
        self.assertFalse(hfcore.reached_offer(r1))
        self.assertEqual(r1["date_interview"], "2026-11-10")

        # Interview -> withdrawn
        r2 = dict(r1, outcome="withdrawn")
        self.assertTrue(hfcore.reached_interview(r2))
        self.assertTrue(hfcore.reached_response(r2))

        # Interview -> no-response
        r3 = dict(r1, status="applied", outcome="no-response", date_outcome="")
        self.assertTrue(hfcore.reached_interview(r3))
        self.assertTrue(hfcore.reached_response(r3))

        # Offer -> withdrawn
        r4 = {"company": "Harbor", "role": "Staff", "status": "offer", "outcome": "offer", "date_applied": "2026-11-01", "date_outcome": "2026-11-25"}
        hfcore.latch_milestones(r4, "2026-11-25")
        r4["status"] = "closed"
        r4["outcome"] = "withdrawn"
        self.assertTrue(hfcore.reached_offer(r4))
        self.assertTrue(hfcore.reached_interview(r4))
        self.assertTrue(hfcore.reached_response(r4))

    def test_inbound_interview_not_counted_as_applied(self):
        inbound = {
            "company": "Inbound A",
            "role": "Product Designer",
            "status": "closed",
            "outcome": "rejected",
            "date_applied": "",
            "date_outcome": "2026-12-15",
            "reached_response": "1",
            "date_responded": "2026-11-23",
            "reached_interview": "1",
            "date_interview": "2026-12-08",
        }
        self.assertFalse(hfcore.is_applied_record(inbound))
        self.assertTrue(hfcore.is_inbound_opportunity(inbound))
        self.assertTrue(hfcore.reached_interview(inbound))
        self.assertTrue(hfcore.reached_response(inbound))

    def test_legacy_csv_and_cli_update_preserves_milestones(self):
        legacy_head = ["date_found", "company", "role", "source", "score", "gate_result", "status", "date_applied", "date_outcome", "outcome", "notes", "custom_col"]
        with tempfile.TemporaryDirectory() as tmp:
            tp = Path(tmp) / "tracker.csv"
            self._write_csv(tp, legacy_head, [
                {"date_found": "2026-11-01", "company": "Acme", "role": "Designer", "status": "interview", "outcome": "interview", "date_applied": "2026-11-02", "date_outcome": "2026-11-10", "custom_col": "keep-me"}
            ])
            # First update latches interview milestone; then reject preserves it and keeps custom_col
            rc1 = tracker_cli.main(["update", "--data", tmp, "--company", "Acme", "--role", "Designer", "--status", "closed", "--outcome", "rejected", "--date-outcome", "2026-11-18"])
            self.assertEqual(rc1, 0)
            rows = hfcore.read_csv(tp)
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["custom_col"], "keep-me")
            self.assertEqual(rows[0]["outcome"], "rejected")

            # Now set explicit milestone then transition to no-response
            rc2 = tracker_cli.main(["update", "--data", tmp, "--company", "Acme", "--role", "Designer", "--reached-interview", "1", "--date-interview", "2026-11-10", "--reached-response", "1", "--date-responded", "2026-11-05"])
            self.assertEqual(rc2, 0)
            rc3 = tracker_cli.main(["update", "--data", tmp, "--company", "Acme", "--role", "Designer", "--status", "applied", "--outcome", "no-response", "--date-outcome", ""])
            self.assertEqual(rc3, 0)
            rows_after = hfcore.read_csv(tp)
            self.assertEqual(rows_after[0]["reached_interview"], "1")
            self.assertEqual(rows_after[0]["date_interview"], "2026-11-10")
            self.assertTrue(hfcore.reached_interview(rows_after[0]))
            self.assertTrue(hfcore.reached_response(rows_after[0]))

            # Manual correction clears milestone
            rc4 = tracker_cli.main(["update", "--data", tmp, "--company", "Acme", "--role", "Designer", "--reached-interview", "", "--date-interview", ""])
            self.assertEqual(rc4, 0)
            rows_corr = hfcore.read_csv(tp)
            self.assertFalse(hfcore.reached_interview(rows_corr[0]))

    def test_analytics_and_funnel_cli_parity(self):
        with tempfile.TemporaryDirectory() as tmp:
            tp = Path(tmp) / "tracker.csv"
            rows = [
                # 1: Sent app, interviewed then rejected (synthetic EMBODI-like if applied, here sent)
                {"date_found": "2026-10-01", "company": "SentIntRej", "role": "PD", "source": "linkedin", "gate_result": "pass", "status": "closed", "date_applied": "2026-10-02", "date_outcome": "2026-10-20", "outcome": "rejected", "reached_response": "1", "date_responded": "2026-10-05", "reached_interview": "1", "date_interview": "2026-10-12"},
                # 2: Inbound interview with unknown date, then closed/rejected (synthetic EverAI-like)
                {"date_found": "2026-10-05", "company": "InboundUnknown", "role": "Senior PD", "source": "recruiter", "gate_result": "pass", "status": "closed", "date_applied": "", "date_outcome": "2026-10-21", "outcome": "rejected", "reached_response": "1", "reached_interview": "1"},
                # 3: Sent app, responded then no-response (synthetic Genetiq-like)
                {"date_found": "2026-11-20", "company": "SentRespSilent", "role": "Freelance", "source": "linkedin", "gate_result": "pass", "status": "applied", "date_applied": "2026-11-20", "date_outcome": "2026-12-15", "outcome": "no-response", "reached_response": "1", "date_responded": "2026-11-20"},
                # 4: Sent app, rejected without interview (synthetic Docplanner-like false-positive excluded)
                {"date_found": "2026-08-21", "company": "SentRejOnly", "role": "Director", "source": "linkedin", "gate_result": "pass", "status": "closed", "date_applied": "2026-08-21", "date_outcome": "2026-09-01", "outcome": "rejected"},
                # 5: Sent app, offer then withdrawn
                {"date_found": "2026-11-01", "company": "OfferWithdrawn", "role": "Staff", "source": "company-site", "gate_result": "pass", "status": "closed", "date_applied": "2026-11-02", "date_outcome": "2026-11-30", "outcome": "withdrawn", "reached_response": "1", "reached_interview": "1", "reached_offer": "1", "date_offer": "2026-11-25"},
            ]
            self._write_csv(tp, hfcore.TRACKER_HEAD, rows)

            res = recipes._run_pipeline_analytics(Path(tmp), "analyze_bottlenecks")
            self.assertTrue(res["ok"])
            m = res["metrics"]
            self.assertEqual(m["applied"], 4)
            self.assertEqual(m["inbound"], 1)
            self.assertEqual(m["heard_back"], 5)
            self.assertEqual(m["heard_from_applied"], 4)
            self.assertEqual(m["interviews"], 3)
            self.assertEqual(m["offers"], 1)

            buf = io.StringIO()
            with redirect_stdout(buf):
                funnel.main(str(tp))
            out = buf.getvalue()
            self.assertIn("| Applied (sent) | 4 |", out)
            self.assertIn("| Inbound opportunities | 1 |", out)
            self.assertIn("| Any outcome / response | 5 (100%) |", out)
            self.assertIn("| Interview or offer | 3 (60%) |", out)
            self.assertIn("| Offer | 1 |", out)

    def test_apply_recipe_proposals_latches_milestones(self):
        with tempfile.TemporaryDirectory() as tmp:
            tp = Path(tmp) / "tracker.csv"
            self._write_csv(tp, hfcore.TRACKER_HEAD, [
                {"date_found": "2026-12-01", "company": "Cedar", "role": "Systems", "status": "applied", "date_applied": "2026-12-02"}
            ])
            res = recipes.apply_recipe_proposals(tmp, "record_update", [{
                "kind": "tracker_update",
                "company": "Cedar",
                "role": "Systems",
                "after": {"status": "interview", "outcome": "interview", "date_outcome": "2026-12-10"}
            }])
            self.assertTrue(res["ok"])
            self.assertEqual(res["applied_count"], 1)
            rows = hfcore.read_csv(tp)
            self.assertEqual(rows[0]["reached_interview"], "1")
            self.assertEqual(rows[0]["date_interview"], "2026-12-10")
            self.assertEqual(rows[0]["reached_response"], "1")


if __name__ == "__main__":
    unittest.main()
