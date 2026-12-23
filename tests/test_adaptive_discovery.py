import http.server
import socketserver
import sys
import tempfile
import threading
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import adaptive_discovery  # noqa: E402
import daily_engine  # noqa: E402
import hfcore  # noqa: E402


class AdaptiveDiscoveryTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ws = Path(self.tmp.name) / "ws"
        (self.ws / "cv").mkdir(parents=True)
        (self.ws / "career-context.md").write_text(
            "# Career Context\n- Skills: design systems, figma, prototyping, user research, product design\n",
            encoding="utf-8",
        )
        (self.ws / "profile.yml").write_text(
            "name: Ada Lovelace\n"
            "remote_only: true\n"
            "regions: [eu, remote, global]\n"
            "languages: [en]\n"
            "roles: [product designer, staff product designer]\n"
            "never_apply: [BlockedCo]\n",
            encoding="utf-8",
        )
        (self.ws / "tracker.csv").write_text("id,company,role,url,status,date_seen,score,notes\n", encoding="utf-8")

    def tearDown(self):
        self.tmp.cleanup()

    def _seed_run(self, sources_checked, shortlist=None, rejected=None):
        run = {
            "id": "run-test-1",
            "trigger": "dashboard",
            "status": "completed",
            "created_at": "2026-12-23T00:00:00",
            "updated_at": "2026-12-23T00:00:00",
            "completed_at": "2026-12-23T00:00:01",
            "stages": {},
            "artifacts": {
                "sources_checked": sources_checked,
                "qualified_jobs": shortlist or [],
                "rejected": rejected or [],
            },
        }
        daily_engine._save_run(self.ws, run)
        return run

    def test_rss_zero_results_proposes_contextual_alternatives(self):
        (self.ws / "sources.csv").write_text(
            "enabled,type,name,target,notes\n"
            "yes,rss,Main RSS,https://example.com/feed.xml,Primary\n"
            "no,rss,Backup RSS,https://example.com/backup.xml,Fallback\n",
            encoding="utf-8",
        )
        self._seed_run([{"name": "Main RSS", "type": "rss", "status": "ok", "fetched": 0, "passed": 0}])
        st = daily_engine.engine_status(self.ws)
        adp = st["adaptive"]
        self.assertEqual(adp["coverage"], "incomplete")
        acts = [a["action"] for a in adp["actions"]]
        self.assertIn("expand_public_sources", acts)
        self.assertIn("search_with_browser", acts)
        li = next(s for s in adp["sources"] if s["id"] == "builtin-linkedin-jobs")
        self.assertTrue(li["requires_authorization"])
        self.assertIn("linkedin.com/jobs/search/?keywords=product+designer", li["target"])

    def test_rss_unavailable_and_retry_recovers_into_shortlist(self):
        (self.ws / "sources.csv").write_text(
            "enabled,type,name,target,notes\n"
            "yes,rss,Main RSS,https://example.com/feed.xml,Primary\n",
            encoding="utf-8",
        )
        self._seed_run([{"name": "Main RSS", "type": "rss", "status": "failed", "fetched": 0, "passed": 0, "error": "HTTP 503"}])
        adp = daily_engine.engine_status(self.ws)["adaptive"]
        self.assertEqual(adp["sources"][0]["outcome"], "source_unavailable")
        self.assertIn("retry_unavailable", [a["action"] for a in adp["actions"]])

        def fake_fetch(src):
            return [{
                "company": "Acme Corp", "role": "Staff Product Designer",
                "url": "https://jobs.example/acme-1", "location": "Remote (EU)",
                "text": "design systems, figma, prototyping, user research, product design",
                "remote_flag": True,
            }]

        res = adaptive_discovery.run_adaptive_search(self.ws, "retry_unavailable", fetcher=fake_fetch)
        self.assertTrue(res["ok"])
        self.assertEqual(len(res["shortlist"]), 1)
        self.assertEqual(res["adaptive"]["coverage"], "sufficient")
        st = daily_engine.engine_status(self.ws)
        self.assertEqual(len(st["last_run"]["shortlist"]), 1)

    def test_real_http_alternative_source_and_dedup_and_gates(self):
        class H(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a):
                pass

            def do_GET(self):
                xml = (
                    '<?xml version="1.0" encoding="UTF-8"?>'
                    '<rss version="2.0"><channel><title>Backup</title>'
                    '<item><title>GoodCo: Staff Product Designer</title>'
                    '<link>http://127.0.0.1/good-1</link>'
                    '<description>Remote EU. design systems, figma, prototyping, user research, product design.</description></item>'
                    '<item><title>GoodCo: Staff Product Designer</title>'
                    '<link>http://127.0.0.1/good-1?utm_source=dup</link>'
                    '<description>Duplicate URL.</description></item>'
                    '<item><title>BlockedCo: Staff Product Designer</title>'
                    '<link>http://127.0.0.1/blocked-1</link>'
                    '<description>Remote EU. design systems, figma.</description></item>'
                    '</channel></rss>'
                ).encode("utf-8")
                self.send_response(200)
                self.send_header("Content-Type", "application/rss+xml")
                self.end_headers()
                self.wfile.write(xml)

        srv = socketserver.TCPServer(("127.0.0.1", 0), H)
        port = srv.server_address[1]
        threading.Thread(target=srv.serve_forever, daemon=True).start()
        try:
            (self.ws / "sources.csv").write_text(
                "enabled,type,name,target,notes\n"
                "yes,rss,Main RSS,https://example.com/empty.xml,Primary\n"
                f"no,rss,WWR Backup,http://127.0.0.1:{port}/feed.xml,Backup\n",
                encoding="utf-8",
            )
            self._seed_run([{"name": "Main RSS", "type": "rss", "status": "ok", "fetched": 0, "passed": 0}])
            res = adaptive_discovery.run_adaptive_search(self.ws, "expand_public_sources")
            self.assertTrue(res["ok"])
            self.assertEqual(len(res["shortlist"]), 1)
            self.assertEqual(res["shortlist"][0]["company"], "GoodCo")
            self.assertEqual(len(res["rejected"]), 1)
            self.assertIn("never-apply", res["rejected"][0]["reason"])
            self.assertEqual(res["reports"][0]["duplicates"], 1)
        finally:
            srv.shutdown()

    def test_browser_search_requires_auth_and_pauses_on_user_intervention(self):
        self._seed_run([])
        r_unauth = adaptive_discovery.run_adaptive_search(self.ws, "search_with_browser", authorized=False)
        self.assertFalse(r_unauth["ok"])
        self.assertEqual(r_unauth["status"], "authorization_required")

        def wall_runner(src, provider=None):
            return {"needs_user_intervention": True, "reason": "LinkedIn login required", "tab_id": 9, "url": src["target"]}

        r_pause = adaptive_discovery.run_adaptive_search(self.ws, "search_with_browser", authorized=True, browser_runner=wall_runner)
        self.assertTrue(r_pause["ok"])
        self.assertEqual(r_pause["status"], "needs_user_intervention")
        self.assertEqual(r_pause["tab_id"], 9)

    def test_browser_discovery_workflow_pauses_resumes_and_ingests_with_gates(self):
        self._seed_run([])
        reg = {
            "routing_policy": "local_first",
            "providers": [{
                "id": "claude", "type": "cli_agent", "provider": "claude", "cli_agent": "claude",
                "enabled": True, "installed": True, "authenticated": True, "auth_status": "authenticated", "usable": True,
                "capabilities": {"workspace_rw": True, "browser_access": True, "interactive": True, "session_resume": True},
            }],
        }
        calls = []

        def fake_runner(agent_id, prompt, workdir, repo_dir, resume_id="", model=None):
            calls.append({"resume_id": resume_id})
            if not resume_id:
                return {
                    "ok": True,
                    "provider_session_id": "ps-bd-1",
                    "output": 'HUMAN_VERIFICATION_REQUIRED: {"tab_id": 7, "url": "https://www.linkedin.com/jobs/search/", "reason": "Sign in to LinkedIn"}',
                }
            return {
                "ok": True,
                "provider_session_id": "ps-bd-1",
                "output": (
                    'DISCOVERED_LISTINGS: {"browser_opened": true, "search_executed": true, "tab_id": 7, '
                    '"search_url": "https://www.linkedin.com/jobs/search/", "listings_observed": 3, "jobs": ['
                    '{"company": "GoodCo", "role": "Staff Product Designer", "location": "Remote (EU)", "work_mode": "remote", "url": "https://www.linkedin.com/jobs/view/101", "text": "design systems, figma, prototyping, user research, product design"},'
                    '{"company": "GoodCo", "role": "Staff Product Designer", "location": "Remote (EU)", "work_mode": "remote", "url": "https://www.linkedin.com/jobs/view/101?trk=dup", "text": "dup"},'
                    '{"company": "BlockedCo", "role": "Staff Product Designer", "location": "Remote (EU)", "work_mode": "remote", "url": "https://www.linkedin.com/jobs/view/102", "text": "design systems, figma"}'
                    ']}'
                ),
            }

        r1 = adaptive_discovery.run_adaptive_search(
            self.ws, "search_with_browser", authorized=True, provider="claude",
            runner=fake_runner, registry_override=reg, privacy="cloud-ok",
        )
        self.assertTrue(r1["ok"], r1)
        self.assertEqual(r1["status"], "authentication_required")
        self.assertEqual(r1["tab_id"], 7)

        r2 = adaptive_discovery.run_adaptive_search(
            self.ws, "search_with_browser", authorized=True, provider="claude",
            runner=fake_runner, registry_override=reg, privacy="cloud-ok",
        )
        self.assertTrue(r2["ok"])
        self.assertEqual(r2["status"], "completed")
        self.assertTrue(r2["browser_opened"])
        self.assertTrue(r2["search_executed"])
        self.assertEqual(r2["listings_observed"], 3)
        self.assertEqual(r2["listings_extracted"], 3)
        self.assertEqual(r2["accepted"], 1)
        self.assertEqual(r2["rejected"], 1)
        self.assertEqual(r2["duplicates"], 1)
        self.assertEqual(calls[1]["resume_id"], "ps-bd-1")
        st = daily_engine.engine_status(self.ws)
        self.assertEqual(len(st["last_run"]["shortlist"]), 1)
        self.assertEqual(st["last_run"]["shortlist"][0]["company"], "GoodCo")

    def test_ingest_assisted_listings_uses_same_pipeline(self):
        self._seed_run([])
        res = adaptive_discovery.run_adaptive_search(
            self.ws, "ingest_assisted_listings",
            jobs=[
                {"company": "AssistCo", "role": "Staff Product Designer", "location": "Remote (EU)", "work_mode": "remote", "url": "https://www.linkedin.com/jobs/view/201", "text": "design systems, figma, prototyping, user research, product design"},
                {"company": "BlockedCo", "role": "Product Designer", "location": "Remote (EU)", "work_mode": "remote", "url": "https://www.linkedin.com/jobs/view/202", "text": "design systems"},
            ],
        )
        self.assertTrue(res["ok"])
        self.assertEqual(res["accepted"], 1)
        self.assertEqual(res["rejected"], 1)
        self.assertEqual(res["shortlist"][0]["company"], "AssistCo")

    def test_linkedin_url_canonicalization_and_needs_url_blocks_prepare(self):
        import profile_store
        self._seed_run([])
        canon = adaptive_discovery._canonicalize_job_url("https://www.linkedin.com/jobs/view/4123456789/?trk=abc&refId=xyz")
        self.assertEqual(canon, "https://www.linkedin.com/jobs/view/4123456789/")
        ing = adaptive_discovery.ingest_discovered_jobs(
            self.ws,
            [
                {"company": "NoUrlCo", "role": "Staff Product Designer", "location": "Remote (EU)", "url": "", "text": "design systems, figma, prototyping, user research, product design", "remote_flag": True},
                {"company": "UrlCo", "role": "Staff Product Designer", "location": "Remote (EU)", "url": "https://www.linkedin.com/jobs/view/4123456789/?trk=abc", "text": "design systems, figma, prototyping, user research, product design", "remote_flag": True},
            ],
            "LinkedIn Jobs",
            "browser",
        )
        self.assertEqual(len(ing["shortlist"]), 1)
        self.assertEqual(ing["shortlist"][0]["url"], "https://www.linkedin.com/jobs/view/4123456789/")
        self.assertEqual(ing["shortlist"][0]["readiness"], "ready_for_preparation")
        self.assertEqual(len(ing["needs_url"]), 1)
        self.assertEqual(ing["needs_url"][0]["company"], "NoUrlCo")
        self.assertEqual(ing["needs_url"][0]["readiness"], "needs_url")

    def test_never_apply_merge_and_case_whitespace_exclusion_across_all_paths(self):
        import profile_store
        merged = profile_store.merge_never_apply(["ExistingCo"], ["  BlockedCo  ", "existingco"])
        self.assertEqual(merged, ["ExistingCo", "BlockedCo"])
        self._seed_run([])
        # Assisted ingestion with whitespace & mixed-case BlockedCo
        res = adaptive_discovery.run_adaptive_search(
            self.ws, "ingest_assisted_listings",
            jobs=[
                {"company": "  blockedco  ", "role": "Staff Product Designer", "location": "Remote (EU)", "work_mode": "remote", "url": "https://www.linkedin.com/jobs/view/501", "text": "design systems, figma, prototyping, user research, product design"},
                {"company": "BLOCKEDCO", "role": "Product Designer", "location": "Remote (EU)", "work_mode": "remote", "url": "https://www.linkedin.com/jobs/view/502", "text": "design systems"},
            ],
        )
        self.assertEqual(res["accepted"], 0)
        self.assertEqual(res["rejected"], 2)

    def test_timeout_and_partial_results_and_error_states(self):
        reg = {
            "routing_policy": "local_first",
            "providers": [{
                "id": "claude", "type": "cli_agent", "provider": "claude", "cli_agent": "claude",
                "enabled": True, "installed": True, "authenticated": True, "auth_status": "authenticated", "usable": True,
                "capabilities": {"workspace_rw": True, "browser_access": True, "interactive": True, "session_resume": True},
            }],
        }
        self._seed_run([])

        # 1. Unresponsive provider -> timeout (not no_results)
        def runner_timeout(agent_id, prompt, workdir, repo_dir, resume_id="", model=None):
            return {"ok": False, "error_code": "timeout", "error": "Execution timed out after 60s."}
        rt = adaptive_discovery.run_adaptive_search(self.ws, "search_with_browser", authorized=True, provider="claude", runner=runner_timeout, registry_override=reg, privacy="cloud-ok")
        self.assertFalse(rt["ok"])
        self.assertEqual(rt["status"], "timeout")

        # 2. MCP disconnected mid-search -> browser_disconnected
        def runner_mcp(agent_id, prompt, workdir, repo_dir, resume_id="", model=None):
            return {"ok": False, "error": "MCP server disconnected during search"}
        rm = adaptive_discovery.run_adaptive_search(self.ws, "search_with_browser", authorized=True, provider="claude", runner=runner_mcp, registry_override=reg, privacy="cloud-ok")
        self.assertEqual(rm["status"], "browser_disconnected")

        # 3. Browser lost connection -> browser_disconnected
        def runner_chrome(agent_id, prompt, workdir, repo_dir, resume_id="", model=None):
            return {"ok": True, "output": "CHROME_BLOCKED: Chrome extension disconnected"}
        rc = adaptive_discovery.run_adaptive_search(self.ws, "search_with_browser", authorized=True, provider="claude", runner=runner_chrome, registry_override=reg, privacy="cloud-ok")
        self.assertEqual(rc["status"], "browser_disconnected")

        # 4. Human verification vs authentication_required
        def runner_hv(agent_id, prompt, workdir, repo_dir, resume_id="", model=None):
            return {"ok": True, "output": 'HUMAN_VERIFICATION_REQUIRED: {"tab_id": 5, "url": "https://www.linkedin.com/jobs/", "reason": "Cloudflare CAPTCHA"}'}
        rhv = adaptive_discovery.run_adaptive_search(self.ws, "search_with_browser", authorized=True, provider="claude", runner=runner_hv, registry_override=reg, privacy="cloud-ok")
        self.assertEqual(rhv["status"], "human_verification_required")

        # 5. Partial valid results before timeout -> saved to shortlist & tracker
        def runner_partial(agent_id, prompt, workdir, repo_dir, resume_id="", model=None):
            return {
                "ok": False, "error_code": "timeout", "error": "Execution timed out after 60s.",
                "output": 'DISCOVERED_LISTINGS: {"browser_connected": true, "browser_opened": true, "tab_id": 5, "jobs": [{"company": "PartialCo", "role": "Staff Product Designer", "location": "Remote (EU)", "work_mode": "remote", "url": "https://www.linkedin.com/jobs/view/777/", "text": "design systems, figma, prototyping, user research, product design"}]}',
            }
        rp = adaptive_discovery.run_adaptive_search(self.ws, "search_with_browser", authorized=True, provider="claude", runner=runner_partial, registry_override=reg, privacy="cloud-ok")
        self.assertEqual(rp["status"], "timeout")
        self.assertEqual(rp["accepted"], 1)
        st = daily_engine.engine_status(self.ws)
        self.assertEqual(st["last_run"]["shortlist"][0]["company"], "PartialCo")

        # 6. Generic provider error -> provider_error (never no_results)
        def runner_err(agent_id, prompt, workdir, repo_dir, resume_id="", model=None):
            return {"ok": False, "error": "Unexpected 500"}
        re_ = adaptive_discovery.run_adaptive_search(self.ws, "search_with_browser", authorized=True, provider="claude", runner=runner_err, registry_override=reg, privacy="cloud-ok")
        self.assertEqual(re_["status"], "provider_error")


if __name__ == "__main__":
    unittest.main()
