#!/usr/bin/env python3
"""Tests for Web Intelligence (WI1): Increment A & Increment B."""
import http.server
import json
import os
import shutil
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

import automation  # noqa: E402
import hfcore  # noqa: E402
import hireframe  # noqa: E402
import providers  # noqa: E402
import scout_feeds  # noqa: E402
import web_intel  # noqa: E402


class _FixtureHandler(http.server.BaseHTTPRequestHandler):
    routes = {}

    def log_message(self, format, *args):
        return

    def do_GET(self):
        item = self.routes.get(self.path)
        if not item:
            self.send_response(404)
            self.end_headers()
            return
        code, ctype, body = item
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.end_headers()
        self.wfile.write(body.encode("utf-8"))


class WebIntelTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="hf-wi1-"))
        self.cfg_dir = self.tmp / "cfg"
        self.data_dir = self.tmp / "data"
        self.cfg_dir.mkdir(parents=True, exist_ok=True)
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.prev_cfg = os.environ.get("HIREFRAME_CONFIG_DIR")
        os.environ["HIREFRAME_CONFIG_DIR"] = str(self.cfg_dir)
        hfcore.CONFIG_DIR = self.cfg_dir
        hfcore.CONFIG = self.cfg_dir / "config"
        (self.cfg_dir / "config").write_text("PRIVACY=local-only\nMODEL_PROVIDER=none\nAGENT=none\n", encoding="utf-8")
        (self.data_dir / "profile.yml").write_text(
            "name: Alex Rivera\n"
            "work_mode: remote_only\n"
            "target_roles:\n  - Product Designer\n"
            "geography:\n  eligible_regions:\n    - Europe\n    - Remote\n"
            "languages:\n  - English\n"
            "never_apply:\n  - BlockedCorp\n",
            encoding="utf-8",
        )
        (self.data_dir / "career-context.md").write_text(
            "# Career Context\n- 7 years Product Design, Figma, Design Systems, WCAG accessibility\n",
            encoding="utf-8",
        )
        hfcore.write_csv(self.data_dir / "tracker.csv", [], hfcore.TRACKER_HEAD)

    def tearDown(self):
        if self.prev_cfg is None:
            os.environ.pop("HIREFRAME_CONFIG_DIR", None)
        else:
            os.environ["HIREFRAME_CONFIG_DIR"] = self.prev_cfg
        hfcore.CONFIG_DIR = Path(os.environ.get("HIREFRAME_CONFIG_DIR") or (Path.home() / ".config" / "hireframe"))
        hfcore.CONFIG = hfcore.CONFIG_DIR / "config"
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_1_url_normalization_and_conservative_reconciliation(self):
        records = {
            "rec-1": {
                "record_id": "rec-1",
                "source_facts": {
                    "company": "Northstar Labs",
                    "role": "Staff Product Designer",
                    "normalized_url": "https://boards.greenhouse.io/northstar/jobs/123",
                },
            }
        }
        # Same listing with tracking params -> confirmed duplicate
        r1 = web_intel.reconcile_listing(records, [], {
            "company": "Northstar Labs",
            "role": "Staff Product Designer (EU)",
            "url": "https://boards.greenhouse.io/northstar/jobs/123?utm_source=linkedin&gh_src=abc",
        })
        self.assertTrue(r1["confirmed_duplicate"])
        self.assertEqual(r1["matched_record_id"], "rec-1")

        # Similar role at same company with DIFFERENT URL -> NOT silently merged; flagged as possible_duplicate_of
        r2 = web_intel.reconcile_listing(records, [], {
            "company": "Northstar Labs",
            "role": "Staff Product Designer Design Systems",
            "url": "https://jobs.lever.co/northstar/999",
        })
        self.assertFalse(r2["confirmed_duplicate"])
        self.assertEqual(r2["possible_duplicate_of"], "rec-1")

    def test_2_partial_source_failure_skipped_manual_and_dreams_isolation(self):
        _FixtureHandler.routes = {
            "/good.rss": (
                200,
                "application/rss+xml",
                """<?xml version="1.0"?>
                <rss version="2.0"><channel><title>Jobs</title>
                  <item><title>Verve: Senior Product Designer</title><link>https://example.test/jobs/verve-1?utm_source=rss</link><description>Remote in Europe. Figma and design systems.</description></item>
                  <item><title>BlockedCorp: Product Designer</title><link>https://example.test/jobs/blocked-1</link><description>Remote in Europe.</description></item>
                </channel></rss>""",
            ),
            "/broken.rss": (500, "text/plain", "Server error"),
            "/dream-unwatched": (200, "text/html", '<a href="/jobs/secret">Product Designer</a>'),
        }
        srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _FixtureHandler)
        port = srv.server_address[1]
        t = threading.Thread(target=srv.serve_forever, daemon=True)
        t.start()
        try:
            hfcore.write_csv(self.data_dir / "sources.csv", [
                {"enabled": "yes", "type": "rss", "name": "RSS Good Feed", "target": f"http://127.0.0.1:{port}/good.rss", "notes": ""},
                {"enabled": "yes", "type": "rss", "name": "Broken Feed", "target": f"http://127.0.0.1:{port}/broken.rss", "notes": ""},
                {"enabled": "manual", "type": "browser", "name": "LinkedIn Jobs", "target": "https://www.linkedin.com/jobs", "notes": ""},
            ], ["enabled", "type", "name", "target", "notes"])
            # Dream without watch_feed=1 must NEVER be fetched
            hfcore.write_csv(self.data_dir / "dreams.csv", [
                {"company": "DreamUnwatched", "careers_url": f"http://127.0.0.1:{port}/dream-unwatched", "news_url": "", "why": "Aspiration", "added": "2026-12-16", "watch_feed": ""},
            ], hfcore.DREAMS_HEAD + ["watch_feed"])

            res = scout_feeds.run(self.data_dir, hfcore.read_config())
            rep = res["discovery_report"]
            self.assertEqual(rep["status"], "partial")
            self.assertEqual(rep["totals"]["sources_ok"], 1)
            self.assertEqual(rep["totals"]["sources_failed"], 1)
            self.assertEqual(rep["totals"]["sources_skipped_manual"], 1)
            self.assertEqual(rep["totals"]["fetched"], 2)
            self.assertEqual(rep["totals"]["gated"], 1)
            self.assertEqual(rep["totals"]["passed"], 1)
            self.assertEqual(rep["totals"]["new"], 2)

            # Verify tracker.csv preserves canonical 27-col schema and includes both rows
            trows = hfcore.read_csv(self.data_dir / "tracker.csv")
            self.assertEqual(len(trows), 2)
            self.assertEqual(hfcore.tracker_head(self.data_dir / "tracker.csv"), hfcore.TRACKER_HEAD)

            # Verify records.json and runs.jsonl persisted
            recs = web_intel.load_records(self.data_dir)
            self.assertEqual(len(recs), 2)
            runs = web_intel.load_runs(self.data_dir)
            self.assertEqual(len(runs), 1)
            self.assertEqual(runs[0]["status"], "partial")
        finally:
            srv.shutdown()
            srv.server_close()

    def test_3_records_preserve_first_discovered_and_detect_snapshot_change(self):
        job1 = {
            "company": "Acme",
            "role": "Product Designer",
            "url": "https://example.test/acme/1?utm_medium=email",
            "location": "Remote Europe",
            "source": "Acme Feed",
            "text": "Original job posting text for Product Designer in Europe.",
            "remote_flag": True,
        }
        recs1 = web_intel.upsert_records_batch(self.data_dir, [{"job": job1, "source_type": "rss", "gate_result": "pass"}])
        rid = list(recs1.keys())[0]
        first_ts = recs1[rid]["timestamps"]["first_discovered_at"]
        hash1 = recs1[rid]["source_facts"]["snapshot_sha256"]

        # Second run with modified posting text and missing location must preserve first_discovered_at and non-empty location
        job2 = dict(job1, location="", text="Updated job posting text with new requirements.")
        recs2 = web_intel.upsert_records_batch(self.data_dir, [{"job": job2, "source_type": "rss", "gate_result": "pass", "matched_record_id": rid}])
        self.assertEqual(recs2[rid]["timestamps"]["first_discovered_at"], first_ts)
        self.assertEqual(recs2[rid]["source_facts"]["location"], "Remote Europe")
        self.assertNotEqual(recs2[rid]["source_facts"]["snapshot_sha256"], hash1)
        self.assertEqual(len(recs2[rid]["changes"]), 1)
        self.assertEqual(recs2[rid]["changes"][0]["field"], "snapshot_sha256")

    def test_4_concurrent_writes_to_records_and_runs_are_safe(self):
        errs = []

        def worker(i):
            try:
                web_intel.upsert_records_batch(self.data_dir, [{
                    "job": {"company": f"Co{i}", "role": "Product Designer", "url": f"https://example.test/j/{i}", "source": "Test", "text": f"Job {i}"},
                    "source_type": "rss",
                    "gate_result": "pass",
                }])
                web_intel.append_run(self.data_dir, {"run_id": f"r-{i}", "status": "ok", "sources": [], "totals": {}})
            except Exception as e:
                errs.append(e)

        threads = [threading.Thread(target=worker, args=(i,)) for i in range(6)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()
        self.assertEqual(errs, [])
        self.assertEqual(len(web_intel.load_records(self.data_dir)), 6)
        self.assertEqual(len(web_intel.load_runs(self.data_dir, limit=20)), 6)

    def test_5_public_connectors_jsonld_workable_smartrecruiters_recruitee(self):
        # JSON-LD (missing salary stays empty, TELECOMMUTE -> remote_flag=True)
        html_doc = """
        <html><head><script type="application/ld+json">
        {"@context":"https://schema.org","@type":"JobPosting","title":"Staff UX Designer",
         "hiringOrganization":{"@type":"Organization","name":"Aura Health"},
         "jobLocationType":"TELECOMMUTE","datePosted":"2026-12-10",
         "description":"<p>Design systems and accessibility.</p>"}
        </script></head><body></body></html>
        """
        jl = web_intel.parse_jsonld_jobpostings(html_doc, base_url="https://aura.example/careers", default_company="Aura")
        self.assertEqual(len(jl), 1)
        self.assertEqual(jl[0]["company"], "Aura Health")
        self.assertEqual(jl[0]["role"], "Staff UX Designer")
        self.assertTrue(jl[0]["remote_flag"])
        self.assertEqual(jl[0]["salary"], "")
        self.assertEqual(jl[0]["published_at"], "2026-12-10")

        # Workable
        wk = web_intel.parse_workable_jobs({
            "jobs": [{"title": "Product Designer", "url": "https://apply.workable.com/co/j/1", "city": "Madrid", "country": "Spain", "telecommuting": True, "published_on": "2026-12-09"}]
        }, default_company="WorkCo")
        self.assertEqual(len(wk), 1)
        self.assertEqual(wk[0]["company"], "WorkCo")
        self.assertTrue(wk[0]["remote_flag"])

        # SmartRecruiters
        sr = web_intel.parse_smartrecruiters_jobs({
            "content": [{"id": "99", "name": "Lead Designer", "company": {"name": "SmartCo"}, "location": {"city": "Berlin", "country": "DE", "remote": False}, "releasedDate": "2026-12-08"}]
        }, default_company="SmartCo")
        self.assertEqual(len(sr), 1)
        self.assertFalse(sr[0]["remote_flag"])
        self.assertEqual(sr[0]["location"], "Berlin, DE")

        # Recruitee
        rc = web_intel.parse_recruitee_jobs({
            "offers": [{"title": "UX Researcher", "careers_url": "https://rc.recruitee.com/o/ux", "location": "Remote", "remote": True, "description": "<p>Mixed methods</p>"}]
        }, default_company="RecCo")
        self.assertEqual(len(rc), 1)
        self.assertEqual(rc[0]["company"], "RecCo")
        self.assertTrue(rc[0]["remote_flag"])

    def test_6_usage_level_1_and_privacy_local_only_block_remote_ai(self):
        job = {"company": "Northstar", "role": "Product Designer", "location": "Remote Europe", "text": "Figma design systems WCAG accessibility"}
        # Level 1 Manual -> deterministic rough_score only, even if paid external provider exists
        automation.save_automation(self.data_dir, {"level": 1, "apply_level_defaults": True})
        providers.upsert_provider({"id": "openai-1", "template": "openai", "model": "gpt-4o-mini", "make_default": True, "enabled": True}, sync_config=False)
        with mock.patch("llm.ask_with_usage") as m_ask:
            s, who, _, _, _ = scout_feeds.score(job, "Figma design systems", {"PRIVACY": "cloud-ok"}, True, data_dir=self.data_dir)
        m_ask.assert_not_called()
        self.assertEqual(who, "rough")
        self.assertGreaterEqual(s, 1.0)

        # Level 2 + PRIVACY=local-only -> blocks remote paid provider cleanly, no silent fallback
        automation.save_automation(self.data_dir, {"level": 2, "apply_level_defaults": True})
        with mock.patch("llm.ask_with_usage") as m_ask2:
            _, who2, _, _, _ = scout_feeds.score(job, "Figma design systems", {"PRIVACY": "local-only"}, True, data_dir=self.data_dir)
        m_ask2.assert_not_called()
        self.assertEqual(who2, "rough")

    def test_7_http_intel_summary_endpoint(self):
        import subprocess
        import urllib.request
        web_intel.upsert_records_batch(self.data_dir, [{
            "job": {"company": "Aura", "role": "Product Designer", "url": "https://aura.example/jobs/1?utm_source=x", "location": "Remote", "source": "Aura Feed", "text": "Remote role"},
            "source_type": "jsonld",
            "gate_result": "pass",
        }])
        web_intel.append_run(self.data_dir, {
            "run_id": "run-1", "status": "ok", "sources": [{"name": "Aura Feed", "type": "jsonld", "status": "ok", "fetched": 1, "duplicates": 0, "gated": 0, "new": 1, "error": ""}],
            "totals": {"sources_ok": 1, "sources_failed": 0, "sources_skipped_manual": 0, "new": 1, "duplicates": 0, "gated": 0},
        })
        proc = subprocess.Popen(
            [sys.executable, str(REPO / "scripts" / "serve.py"), "--no-open", "--ready-json", "--data", str(self.data_dir), "--port", "18935"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            env=dict(os.environ, HIREFRAME_CONFIG_DIR=str(self.cfg_dir)),
        )
        try:
            line = proc.stdout.readline().strip()
            self.assertTrue(line.startswith("HIREFRAME_READY "), line)
            ready = json.loads(line[len("HIREFRAME_READY "):])
            base_url = ready["url"].split("/app/")[0]
            token = ready["url"].split("token=")[-1]
            req = urllib.request.Request(f"{base_url}/api/intel/summary", headers={"X-Hireframe-Token": token})
            with urllib.request.urlopen(req, timeout=5) as r:
                payload = json.loads(r.read().decode("utf-8"))
            self.assertEqual(payload["record_count"], 1)
            self.assertEqual(payload["latest_run"]["status"], "ok")
            self.assertIn("https://aura.example/jobs/1", payload["by_url"])
        finally:
            proc.terminate()
            proc.wait(timeout=5)


if __name__ == "__main__":
    unittest.main()
