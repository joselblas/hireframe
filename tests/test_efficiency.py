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


if __name__ == "__main__":
    unittest.main()
