import io
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import automation
import hfcore
import providers


class _BrokenStdout(io.StringIO):
    def write(self, s):
        raise BrokenPipeError(32, "Broken pipe")


class SetupReliabilityTests(unittest.TestCase):
    def test_daily_scout_survives_broken_stdout_pipe(self):
        with tempfile.TemporaryDirectory() as td:
            data_dir = Path(td)
            (data_dir / "tracker.csv").write_text(
                "company,role,source,score,status,outcome,date_found,date_applied,date_outcome,gate_result,cv_version,portfolio_lead,notes,dream,dream_why\n"
            )
            (data_dir / "sources.csv").write_text("name,url,kind\n")
            (data_dir / "profile.yml").write_text("target_roles:\n  - Designer\n")
            mgr = automation.TaskManager()
            with mock.patch.object(sys, "stdout", _BrokenStdout()):
                with mock.patch("scout_feeds.run", return_value={"new": 0, "candidates": [], "scorer": "-"}):
                    res = mgr.start_task(data_dir, "daily_scout")
                    tid = res["id"] if isinstance(res, dict) else res
                    for _ in range(40):
                        tk = mgr.get_task(data_dir, tid)
                        if tk and tk["status"] != "running":
                            break
                        import time
                        time.sleep(0.05)
                    tk = mgr.get_task(data_dir, tid)
                    self.assertIsNotNone(tk)
                    self.assertEqual(tk["status"], "completed")

    def test_claude_cli_upsert_does_not_inherit_ollama_fields(self):
        with tempfile.TemporaryDirectory() as td:
            cfg_dir = Path(td) / ".config" / "hireframe"
            cfg_dir.mkdir(parents=True)
            # hfcore.CONFIG_DIR is fixed at import, so HOME alone would write to the real registry.
            with mock.patch.dict(os.environ, {"HOME": td}), mock.patch.object(hfcore, "CONFIG_DIR", cfg_dir), \
                    mock.patch.object(hfcore, "CONFIG", cfg_dir / "config"):
                p = providers.upsert_provider({"template": "claude", "enabled": True})
                self.assertEqual(p["type"], "cli_agent")
                self.assertEqual(p["provider"], "claude")
                self.assertFalse(p.get("url"))
                self.assertFalse(p.get("model"))

    def test_cli_agent_version_nonzero_fails_test_provider(self):
        with tempfile.TemporaryDirectory() as td:
            cfg_dir = Path(td) / ".config" / "hireframe"
            cfg_dir.mkdir(parents=True)
            # hfcore.CONFIG_DIR is fixed at import, so HOME alone would write to the real registry.
            with mock.patch.dict(os.environ, {"HOME": td}), mock.patch.object(hfcore, "CONFIG_DIR", cfg_dir), \
                    mock.patch.object(hfcore, "CONFIG", cfg_dir / "config"):
                p = providers.upsert_provider({"template": "claude", "enabled": True})
                fake_proc = mock.Mock(returncode=1, stdout="", stderr="claude: not authenticated")
                with mock.patch("providers.cli_agent_runner._resolve_executable", return_value="/usr/bin/claude"), \
                     mock.patch("providers.subprocess.run", return_value=fake_proc):
                    res = providers.test_provider(p["id"])
                self.assertFalse(res["ok"])
                self.assertEqual(res["status"], "error")
                self.assertIn("not authenticated", res["error"])

    def test_scout_http_exception_and_html_rss_do_not_abort_other_sources(self):
        import http.client
        import scout_feeds
        with tempfile.TemporaryDirectory() as td:
            data = Path(td)
            (data / "profile.yml").write_text("roles: [Designer]\n", encoding="utf-8")
            (data / "career-context.md").write_text("# Facts\nDesigner\n", encoding="utf-8")
            (data / "tracker.csv").write_text("date_found,company,role,source,gate_result,status,url,notes\n", encoding="utf-8")
            (data / "sources.csv").write_text(
                "name,type,target,enabled\n"
                "BrokenFeed,rss,https://broken.example/rss,1\n"
                "HtmlFeed,rss,https://html.example/rss,1\n"
                "GoodFeed,rss,https://good.example/rss,1\n",
                encoding="utf-8",
            )
            good_rss = "<rss><channel><item><title>Product Designer</title><link>https://good.example/job/1</link><description>Remote</description></item></channel></rss>"

            def fake_get(url):
                if "broken.example" in url:
                    raise http.client.IncompleteRead(b"partial")
                if "html.example" in url:
                    return "<!DOCTYPE html><html><body>Not a feed</body></html>"
                return good_rss

            with mock.patch("scout_feeds.get", side_effect=fake_get):
                res = scout_feeds.run(data, {"PRIVACY": "local-only"}, dry=True)
            self.assertEqual(res["new"], 1)
            self.assertEqual(len(res["errors"]), 2)
            self.assertTrue(any("BrokenFeed" in e for e in res["errors"]))
            self.assertTrue(any("HtmlFeed" in e and "HTML instead of XML/RSS" in e for e in res["errors"]))

    def test_dream_company_careers_failure_still_attempts_news_url(self):
        import http.client
        import scout_feeds
        news_rss = "<rss><channel><item><title>Design Lead</title><link>https://dream.example/jobs/1</link><description>Remote</description></item></channel></rss>"

        def fake_get(url):
            if "careers" in url:
                raise http.client.RemoteDisconnected("closed")
            return news_rss

        errs = []
        with mock.patch("scout_feeds.get", side_effect=fake_get):
            jobs = scout_feeds.fetch_dream_company(
                {"company": "DreamCo", "why": "great", "careers_url": "https://dream.example/careers", "news_url": "https://dream.example/news"},
                errors=errs,
            )
        self.assertEqual(len(jobs), 1)
        self.assertEqual(jobs[0]["role"], "Design Lead")
        self.assertEqual(len(errs), 1)
        self.assertIn("careers_url", errs[0])

    def test_dreams_do_not_auto_subscribe_or_auto_tag_feed_jobs(self):
        import hfcore
        import scout_feeds
        with tempfile.TemporaryDirectory() as td:
            data = Path(td)
            (data / "profile.yml").write_text("roles: [Designer]\n", encoding="utf-8")
            (data / "career-context.md").write_text("# Facts\nDesigner\n", encoding="utf-8")
            (data / "tracker.csv").write_text("date_found,company,role,source,gate_result,status,url,notes,dream\n", encoding="utf-8")
            (data / "dreams.csv").write_text(
                "company,careers_url,news_url,why\n"
                "NNG,https://nng.example/careers,,Liked one article\n",
                encoding="utf-8",
            )
            (data / "sources.csv").write_text(
                "name,type,target,enabled\n"
                "GeneralFeed,rss,https://feed.example/rss,1\n",
                encoding="utf-8",
            )
            rss_body = "<rss><channel><item><title>NNG: Senior UX Designer</title><link>https://nng.example/job/1</link><description>Remote</description></item></channel></rss>"

            def fake_get(url):
                if "nng.example/careers" in url:
                    raise AssertionError("dreams.csv without watch_feed=1 must not be scraped")
                return rss_body

            with mock.patch("scout_feeds.get", side_effect=fake_get):
                res = scout_feeds.run(data, {"PRIVACY": "local-only"}, dry=False)
            self.assertEqual(res["new"], 1)
            rows = hfcore.read_csv(data / "tracker.csv")
            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0].get("dream", ""), "")

    def test_tolerant_xml_sanitizes_bare_ampersands_and_rejects_broken_xml(self):
        import xml.etree.ElementTree as ET
        import scout_feeds
        bare_amp_rss = "<rss><channel><item><title>UX & Product Designer</title><link>https://example.com/1</link></item></channel></rss>"
        root = scout_feeds._parse_xml_tolerant(bare_amp_rss)
        self.assertEqual(root.find(".//title").text, "UX & Product Designer")
        with self.assertRaises(ET.ParseError):
            scout_feeds._parse_xml_tolerant("<rss><channel><unclosed></rss>")

    def test_browser_agents_endpoint_reflects_registry_and_executable_status(self):
        import json
        import threading
        import urllib.request
        import hfcore
        import serve
        with tempfile.TemporaryDirectory() as td:
            root = Path(td)
            data = root / "data"
            data.mkdir()
            (data / "tracker.csv").write_text("date_found,company,role,source,gate_result,status,url,notes\n", encoding="utf-8")
            cfg_dir = root / ".config" / "hireframe"
            cfg_dir.mkdir(parents=True)
            with mock.patch.dict(os.environ, {"HOME": td}), \
                 mock.patch.object(hfcore, "CONFIG_DIR", cfg_dir), \
                 mock.patch.object(hfcore, "CONFIG", cfg_dir / "config"):
                providers.upsert_provider({"template": "claude", "enabled": True})
                reg = providers.load_registry()
                reg["providers"][0]["last_status"] = "ok"
                reg["providers"][0]["last_tested"] = "2026-12-14 10:00"
                providers.save_registry(reg, sync_config=False)
                orig = (serve.Handler.data_dir, serve.Handler.token, serve.Handler.port)
                with mock.patch("providers.cli_agent_runner._resolve_executable", return_value="/opt/homebrew/bin/claude"):
                    httpd = serve.ThreadingHTTPServer(("127.0.0.1", 0), serve.Handler)
                    port = httpd.server_port
                    serve.Handler.data_dir = data
                    serve.Handler.token = "tok-test"
                    serve.Handler.port = port
                    t = threading.Thread(target=httpd.serve_forever, daemon=True)
                    t.start()
                    try:
                        req = urllib.request.Request(f"http://127.0.0.1:{port}/api/browser-agents", headers={"X-Hireframe-Token": "tok-test"})
                        with urllib.request.urlopen(req, timeout=5) as resp:
                            body = json.loads(resp.read().decode("utf-8"))
                    finally:
                        httpd.shutdown()
                        httpd.server_close()
                        serve.Handler.data_dir, serve.Handler.token, serve.Handler.port = orig
                cl = next(a for a in body["cli_agents"] if a["provider"] == "claude")
                self.assertTrue(cl["installed"])
                self.assertTrue(cl["executable_ready"])
                self.assertTrue(cl["configured"])
                self.assertEqual(cl["last_status"], "ok")
                self.assertTrue(cl["cli_tested_ok"])
                self.assertFalse(cl["auth_verified"])
                cx = next(a for a in body["cli_agents"] if a["provider"] == "codex")
                self.assertFalse(cx["configured"])
                self.assertEqual(cx["last_status"], "not_tested")
                self.assertFalse(cx["cli_tested_ok"])
                self.assertFalse(cx["auth_verified"])


if __name__ == "__main__":
    unittest.main()
