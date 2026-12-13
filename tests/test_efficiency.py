import os
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

import cache_store  # noqa: E402
import context_engine  # noqa: E402
import hfcore  # noqa: E402
import providers  # noqa: E402
import router  # noqa: E402
import scout_feeds  # noqa: E402
import usage  # noqa: E402


class EfficiencyTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.orig_cfg_dir = hfcore.CONFIG_DIR
        self.orig_cfg = hfcore.CONFIG
        hfcore.CONFIG_DIR = self.root / "config"
        hfcore.CONFIG = hfcore.CONFIG_DIR / "config"
        self.data = self.root / "private"
        self.data.mkdir(parents=True, exist_ok=True)
        (self.data / "profile.yml").write_text("target_roles:\n  - Senior Product Designer\n", encoding="utf-8")
        (self.data / "career-context.md").write_text(
            "# Career context\n\n"
            "## Basics\nName: Alex\nLocation: Madrid\n\n"
            "## Skills\n- Figma, Design Systems, Accessibility\n\n"
            "## Employment history\n" + ("### Designer, Co\n- Worked on design systems.\n" * 30) + "\n"
            "## Do not claim\n- Kubernetes\n",
            encoding="utf-8",
        )

    def tearDown(self):
        hfcore.CONFIG_DIR = self.orig_cfg_dir
        hfcore.CONFIG = self.orig_cfg
        self.tmp.cleanup()

    def test_context_engine_reduces_size_and_preserves_constraints(self):
        job = {"company": "Acme", "role": "Product Designer", "location": "Remote", "text": "Figma and Design Systems.\nFigma and Design Systems.\n"}
        ctx = context_engine.build_context("job_matching", self.data, job=job)
        self.assertIn("Do not claim", ctx["user"])
        self.assertIn("Kubernetes", ctx["user"])
        self.assertGreater(ctx["metrics"]["reduction_pct"], 0.0)
        self.assertLess(ctx["metrics"]["sent_chars"], ctx["metrics"]["raw_chars"])

    def test_cache_store_url_norm_hit_and_invalidation(self):
        u1 = cache_store.normalize_url("https://Example.com/jobs/123/?utm_source=linkedin&ref=abc#top")
        u2 = cache_store.normalize_url("https://example.com/jobs/123")
        self.assertEqual(u1, u2)

        cs = cache_store.CacheStore(self.data)
        sig1 = cache_store.profile_signature(self.data)
        cs.put("job_scoring", {"url": u1}, {"score": 4.5}, config_sig=sig1)
        self.assertEqual(cs.get("job_scoring", {"url": u2}, config_sig=sig1)["score"], 4.5)

        # Invalidate when profile changes
        (self.data / "profile.yml").write_text("target_roles:\n  - Staff Designer\n", encoding="utf-8")
        sig2 = cache_store.profile_signature(self.data)
        self.assertNotEqual(sig1, sig2)
        self.assertIsNone(cs.get("job_scoring", {"url": u2}, config_sig=sig2))

    def test_router_deterministic_and_no_silent_paid_fallback(self):
        det = router.route_task("deduplication", privacy="cloud-ok")
        self.assertEqual(det["mode"], "deterministic")

        providers.upsert_provider({
            "id": "openai-1", "template": "openai", "provider": "openai", "type": "api",
            "model": "gpt-4o", "is_local": False, "is_paid": True, "enabled": True,
        })
        res = router.route_task("job_scoring", privacy="local-only", policy="quality_first")
        self.assertEqual(res["mode"], "deterministic")
        self.assertIsNone(res["provider"])

    def test_usage_efficiency_metrics(self):
        usage.record_execution(self.data, {
            "task": "Score", "workflow": "job_scoring", "integration_type": "none",
            "cache_hit": True, "duration_ms": 5,
        })
        usage.record_execution(self.data, {
            "task": "Score", "workflow": "job_scoring", "integration_type": "local",
            "model": "qwen3:14b", "context_chars_raw": 2000, "context_chars_sent": 800, "duration_ms": 300,
        })
        s = usage.summarize_usage(self.data)
        eff = s["efficiency"]
        self.assertEqual(eff["cache_hits"], 1)
        self.assertEqual(eff["model_calls"], 1)
        self.assertEqual(eff["cache_hit_rate_pct"], 50.0)
        self.assertEqual(eff["avg_context_reduction_pct"], 60.0)

    def test_scout_prefilter_skips_weak_matches(self):
        job = {"company": "X", "role": "Backend Engineer", "text": "analytics, experimentation, b2b, saas, amplitude, mixpanel."}
        score, scorer, _, _, _ = scout_feeds.score(job, "Figma, Design Systems", {"PRIVACY": "local-only"}, True, data_dir=self.data)
        self.assertEqual(scorer, "rough-prefilter")
        self.assertLess(score, 2.2)

    def test_shared_parser_markdown_plain_bold_and_spanish_aliases(self):
        import career_parser
        md_text = (
            "# Career context (source of truth)\n\n"
            "Basics\nName: Alex Rivera\n\n"
            "**Resumen profesional**\n10 años en diseño de producto.\n\n"
            "Skills and tools\n- Figma, SQL\n\n"
            "Tools\n- Storybook\n\n"
            "## Custom Notes\nKeep me.\n\n"
            "No afirmar\n- Never claim Rust\n"
        )
        secs = career_parser.parse_career_sections(md_text)
        self.assertIn("basics", secs)
        self.assertIn("profile summary", secs)
        self.assertIn("Figma, SQL", secs["skills"])
        self.assertIn("Storybook", secs["skills"])
        self.assertIn("custom notes", secs)
        self.assertIn("Never claim Rust", secs["do not claim"])

    def test_context_engine_plain_text_preserves_do_not_claim_and_budgets(self):
        plain = (
            "Career context\n\n"
            "Basics\nName: Alex Rivera\n\n"
            "Skills and tools\n- Design Systems, Figma\n\n"
            "Employment history\n" + ("Acme — Lead Designer\n- Shipped tokens.\n" * 120) + "\n"
            "Do not claim\n- Never claim Kubernetes\n"
        )
        (self.data / "career-context.md").write_text(plain, encoding="utf-8")
        (self.data / "profile.yml").write_text("target_roles:\n  - Staff Designer\n", encoding="utf-8")
        ctx = context_engine.build_context("job_matching", self.data, job={"company": "Beta", "role": "Staff Designer", "text": "Design Systems."})
        self.assertIn("Never claim Kubernetes", ctx["user"])
        self.assertIn("do not claim", ctx["metrics"]["sections_included"])
        self.assertLess(ctx["metrics"]["sent_chars"], ctx["metrics"]["raw_chars"])

    def test_prepare_application_context_cache_factcheck_and_approval(self):
        import threading
        from unittest import mock
        import automation, cv_factcheck, llm

        (self.data / "career-context.md").write_text(
            "Basics\nName: Alex Rivera\nContact email: alex@example.com\nLocation: Madrid\n\n"
            "Skills and tools\n- Figma\n\n"
            "Employment history\nAcme (2022-2025)\n\n"
            "Do not claim\n- Rust\n",
            encoding="utf-8",
        )
        (self.data / "profile.yml").write_text("target_roles:\n  - Staff Designer\n", encoding="utf-8")
        providers.upsert_provider({"id": "ollama-1", "template": "ollama", "provider": "ollama", "type": "local", "model": "qwen3:14b", "make_default": True, "enabled": True}, sync_config=False)

        calls = []
        def fake_ask(user, system="", **kw):
            calls.append((user, system))
            return "# Tailored Draft\nAlex Rivera — Figma designer.", {"duration_ms": 12, "input_tokens": 50, "output_tokens": 20, "usage_source": "provider_reported"}

        tm = automation.TaskManager()
        with mock.patch.object(llm, "ask_with_usage", side_effect=fake_ask), \
             mock.patch.object(cv_factcheck, "check", wraps=cv_factcheck.check) as mock_fc:
            # 1. Cache miss
            t1 = tm.start_task(self.data, "prepare_application", {"company": "Alpha", "role": "Designer", "url": "https://example.com/j1?utm_source=x", "text": "Figma role."})
            for _ in range(50):
                st1 = next(x for x in tm.list_tasks() if x["id"] == t1["id"])
                if st1["status"] != "running":
                    break
                threading.Event().wait(0.02)
            self.assertEqual(st1["status"], "paused_for_approval")
            self.assertEqual(st1["result"]["action_blocked"], "submit_application")
            self.assertFalse(st1["result"]["cache_hit"])
            self.assertEqual(len(calls), 1)
            self.assertIn("cv_adaptation", calls[0][1])

            # 2. Cache hit (same job, different tracking param) — must still run cv_factcheck
            t2 = tm.start_task(self.data, "prepare_application", {"company": "Alpha", "role": "Designer", "url": "https://example.com/j1?ref=hn", "text": "Figma role."})
            for _ in range(50):
                st2 = next(x for x in tm.list_tasks() if x["id"] == t2["id"])
                if st2["status"] != "running":
                    break
                threading.Event().wait(0.02)
            self.assertEqual(st2["status"], "paused_for_approval")
            self.assertTrue(st2["result"]["cache_hit"])
            self.assertEqual(len(calls), 1)
            self.assertEqual(mock_fc.call_count, 2)

            # 3. Different job does NOT reuse cached result
            t3 = tm.start_task(self.data, "prepare_application", {"company": "Beta", "role": "Lead", "url": "https://example.com/j2", "text": "Figma role."})
            for _ in range(50):
                st3 = next(x for x in tm.list_tasks() if x["id"] == t3["id"])
                if st3["status"] != "running":
                    break
                threading.Event().wait(0.02)
            self.assertFalse(st3["result"]["cache_hit"])
            self.assertEqual(len(calls), 2)

            # 4. Profile change invalidates cache
            (self.data / "career-context.md").write_text(
                (self.data / "career-context.md").read_text(encoding="utf-8") + "\n- Prototyping\n",
                encoding="utf-8",
            )
            t4 = tm.start_task(self.data, "prepare_application", {"company": "Alpha", "role": "Designer", "url": "https://example.com/j1", "text": "Figma role."})
            for _ in range(50):
                st4 = next(x for x in tm.list_tasks() if x["id"] == t4["id"])
                if st4["status"] != "running":
                    break
                threading.Event().wait(0.02)
            self.assertFalse(st4["result"]["cache_hit"])
            self.assertEqual(len(calls), 3)

        # 5. Failed/empty LLM output is NOT cached
        with mock.patch.object(llm, "ask_with_usage", return_value=("", {"duration_ms": 5})):
            t5 = tm.start_task(self.data, "prepare_application", {"company": "Gamma", "role": "PM", "url": "https://example.com/j3", "text": "PM role."})
            for _ in range(50):
                st5 = next(x for x in tm.list_tasks() if x["id"] == t5["id"])
                if st5["status"] != "running":
                    break
                threading.Event().wait(0.02)
            self.assertEqual(st5["status"], "error")
            cs = cache_store.CacheStore(self.data)
            self.assertIsNone(cs.get("cv_adaptation", {"company": "Gamma", "role": "PM", "location": "", "url": "https://example.com/j3", "text_sha256": "x", "provider": "Ollama", "model": "qwen3:14b"}, config_sig=cache_store.profile_signature(self.data)))

    def test_prepare_application_cache_collisions_and_factcheck_blocking(self):
        import threading
        from unittest import mock
        import automation, cv_factcheck, llm

        (self.data / "career-context.md").write_text(
            "Basics\nName: Alex Rivera\nLocation: Madrid\n\nSkills\n- Figma\n\nEmployment history\nAcme (2022-2025)\n\nDo not claim\n- Rust\n",
            encoding="utf-8",
        )
        (self.data / "profile.yml").write_text("target_roles:\n  - Designer\n", encoding="utf-8")
        providers.upsert_provider({"id": "ollama-1", "template": "ollama", "provider": "ollama", "type": "local", "model": "qwen3:14b", "make_default": True, "enabled": True}, sync_config=False)

        prefix = "Boilerplate line.\n" * 200  # > 3000 chars
        jd1 = prefix + "Must know Figma."
        jd2 = prefix + "Must know Python."
        calls = []

        def fake_clean(user, system="", **kw):
            calls.append(user)
            return "Alex Rivera — Figma designer.", {"duration_ms": 5, "usage_source": "provider_reported"}

        tm = automation.TaskManager()
        with mock.patch.object(llm, "ask_with_usage", side_effect=fake_clean):
            for params in (
                {"company": "Acme", "role": "Designer", "location": "Madrid", "text": jd1},
                {"company": "Acme", "role": "Designer", "location": "Madrid", "text": jd2},
                {"company": "Acme", "role": "Designer", "location": "Berlin", "text": jd1},
            ):
                t = tm.start_task(self.data, "prepare_application", params)
                for _ in range(50):
                    st = next(x for x in tm.list_tasks() if x["id"] == t["id"])
                    if st["status"] != "running":
                        break
                    threading.Event().wait(0.02)
                self.assertEqual(st["status"], "paused_for_approval")
                self.assertFalse(st["result"]["cache_hit"])
        self.assertEqual(len(calls), 3)

        # Unsupported number in draft must block approval (fact_check_failed)
        with mock.patch.object(llm, "ask_with_usage", return_value=("Led 999% growth in 2019.", {"duration_ms": 5})):
            t_bad = tm.start_task(self.data, "prepare_application", {"company": "BadCo", "role": "PM", "text": "PM"})
            for _ in range(50):
                st_bad = next(x for x in tm.list_tasks() if x["id"] == t_bad["id"])
                if st_bad["status"] != "running":
                    break
                threading.Event().wait(0.02)
            self.assertEqual(st_bad["status"], "fact_check_failed")
            self.assertFalse(st_bad["result"]["fact_check_ok"])
            self.assertTrue(st_bad["result"]["fact_errors"])

        # Exception in cv_factcheck.check must fail safely (status == error)
        with mock.patch.object(llm, "ask_with_usage", return_value=("Clean draft", {"duration_ms": 5})), \
             mock.patch.object(cv_factcheck, "check", side_effect=RuntimeError("factcheck crashed")):
            t_err = tm.start_task(self.data, "prepare_application", {"company": "ErrCo", "role": "PM", "text": "PM"})
            for _ in range(50):
                st_err = next(x for x in tm.list_tasks() if x["id"] == t_err["id"])
                if st_err["status"] != "running":
                    break
                threading.Event().wait(0.02)
            self.assertEqual(st_err["status"], "error")

    def test_career_parser_false_positive_sublabels_and_mixed_formats(self):
        import career_parser
        md_with_sublabels = (
            "## Basics\nName: Alex\n\n"
            "## Employment history\n"
            "Acme Corp — Staff Designer\n"
            "Summary\n"
            "Led 4 squads across Europe.\n"
            "**Tools**\n"
            "Figma, Storybook.\n\n"
            "## Do not claim\n- Rust\n"
        )
        secs = career_parser.parse_career_sections(md_with_sublabels)
        self.assertIn("Led 4 squads across Europe.", secs["employment history"])
        self.assertIn("Figma, Storybook.", secs["employment history"])
        self.assertNotIn("profile summary", secs)
        self.assertNotIn("skills", secs)

        mixed = (
            "## Basics\nName: Alex\n\n"
            "Professional summary\n"
            "10 years in product design.\n\n"
            "## Custom Notes\nKeep me.\n"
        )
        secs_mixed = career_parser.parse_career_sections(mixed)
        self.assertIn("10 years in product design.", secs_mixed["profile summary"])
        self.assertIn("Keep me.", secs_mixed["custom notes"])

    def test_failed_factcheck_not_cached_and_usage_excludes_failures(self):
        import threading
        from unittest import mock
        import automation, llm

        (self.data / "career-context.md").write_text(
            "Basics\nName: Alex Rivera\nLocation: Madrid\n\nSkills\n- Figma\n\nEmployment history\nAcme (2022-2025)\n\nDo not claim\n- Rust\n",
            encoding="utf-8",
        )
        (self.data / "profile.yml").write_text("target_roles:\n  - Designer\n", encoding="utf-8")
        providers.upsert_provider({"id": "ollama-1", "template": "ollama", "provider": "ollama", "type": "local", "model": "qwen3:14b", "make_default": True, "enabled": True}, sync_config=False)

        responses = [
            ("Led 999% growth in 2019.", {"duration_ms": 5, "input_tokens": 100, "output_tokens": 50, "usage_source": "provider_reported"}),
            ("Alex Rivera — Figma designer.", {"duration_ms": 6, "input_tokens": 80, "output_tokens": 40, "usage_source": "provider_reported"}),
        ]
        tm = automation.TaskManager()
        with mock.patch.object(llm, "ask_with_usage", side_effect=responses) as mock_llm:
            # 1. First attempt fails fact-check -> must NOT be cached
            t1 = tm.start_task(self.data, "prepare_application", {"company": "RetryCo", "role": "Designer", "text": "Figma"})
            for _ in range(50):
                st1 = next(x for x in tm.list_tasks() if x["id"] == t1["id"])
                if st1["status"] != "running":
                    break
                threading.Event().wait(0.02)
            self.assertEqual(st1["status"], "fact_check_failed")

            # 2. Second attempt for same job must regenerate (not hit cache) and then cache valid draft
            t2 = tm.start_task(self.data, "prepare_application", {"company": "RetryCo", "role": "Designer", "text": "Figma"})
            for _ in range(50):
                st2 = next(x for x in tm.list_tasks() if x["id"] == t2["id"])
                if st2["status"] != "running":
                    break
                threading.Event().wait(0.02)
            self.assertEqual(st2["status"], "paused_for_approval")
            self.assertFalse(st2["result"]["cache_hit"])
            self.assertEqual(mock_llm.call_count, 2)

            # 3. Third attempt hits cache without calling LLM again
            t3 = tm.start_task(self.data, "prepare_application", {"company": "RetryCo", "role": "Designer", "text": "Figma"})
            for _ in range(50):
                st3 = next(x for x in tm.list_tasks() if x["id"] == t3["id"])
                if st3["status"] != "running":
                    break
                threading.Event().wait(0.02)
            self.assertEqual(st3["status"], "paused_for_approval")
            self.assertTrue(st3["result"]["cache_hit"])
            self.assertEqual(mock_llm.call_count, 2)

        # 4. Usage accounting excludes fact_check_failed and error from successful-task metrics, but preserves records
        usage.record_execution(self.data, {"task": "err", "workflow": "prepare_application", "integration_type": "local", "status": "error", "input_tokens": 10, "output_tokens": 5})
        summary = usage.summarize_usage(self.data)
        self.assertEqual(summary["efficiency"]["failure_rate_pct"], 50.0)  # 2 failures (1 fact_check_failed + 1 error) out of 4 runs
        self.assertEqual(summary["efficiency"]["tokens_per_successful_task"], 60.0)  # 120 tokens / 2 successful runs (t2 + t3)
        execs = usage.list_executions(self.data, limit=10)
        self.assertEqual(len(execs), 4)


if __name__ == "__main__":
    unittest.main()
