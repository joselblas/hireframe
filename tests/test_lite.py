"""Tests for the lite pipeline: gates, rough score, shortlist, reminders, perspective.
No network: feeds are replaced with fixed listings. Run: python3 -m unittest discover tests
"""
import json
import shutil
import sys
import tempfile
import unittest
from datetime import date, timedelta
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import hfcore  # noqa: E402
import perspective  # noqa: E402
import scout_feeds  # noqa: E402
import hireframe  # noqa: E402
import llm  # noqa: E402

FIX = ROOT / "docs" / "test-fixtures"
PROFILE = hfcore.load_yaml(FIX / "profile.yml")


def job(role, loc="Remote, Spain", text="", company="Acme", remote=None, url=""):
    return dict(company=company, role=role, url=url or "https://example.com/%s" % role.replace(" ", "-"),
                location=loc, text=text, remote_flag=remote, source="test")


class Gates(unittest.TestCase):
    def test_pass(self):
        self.assertEqual(scout_feeds.gate(job("Senior Product Designer", text="Fully remote in Spain. Figma, design systems."), PROFILE), "pass")

    def test_title(self):
        self.assertTrue(scout_feeds.gate(job("Senior Backend Engineer"), PROFILE).startswith("fail: title"))

    def test_never_apply(self):
        self.assertTrue(scout_feeds.gate(job("Senior Product Designer", company="ExampleCorp"), PROFILE).startswith("fail: never"))

    def test_region(self):
        g = scout_feeds.gate(job("Senior Product Designer", loc="Remote", text="This role is US only."), PROFILE)
        self.assertTrue(g.startswith("fail: region"), g)

    def test_unclear_region(self):
        g = scout_feeds.gate(job("Lead UX Designer", loc="Remote, EMEA"), PROFILE)
        self.assertTrue(g.startswith("unclear"), g)

    def test_language(self):
        g = scout_feeds.gate(job("Senior Product Designer", text="You are fluent in German and English."), PROFILE)
        self.assertTrue(g.startswith("fail: language"), g)

    def test_hybrid(self):
        g = scout_feeds.gate(job("Senior Product Designer", loc="Madrid (hybrid)", remote=False), PROFILE)
        self.assertTrue(g.startswith("fail: not remote"), g)

    def test_same_verdict_every_run(self):
        j = job("Senior Product Designer", loc="Remote, EU")
        self.assertEqual({scout_feeds.gate(j, PROFILE) for _ in range(5)}, {scout_feeds.gate(j, PROFILE)})


class Privacy(unittest.TestCase):
    def test_local_only_blocks_cloud(self):
        with self.assertRaises(llm.ModelError):
            llm.check_privacy({"MODEL_PROVIDER": "anthropic", "PRIVACY": "local-only"})

    def test_local_only_allows_ollama(self):
        llm.check_privacy({"MODEL_PROVIDER": "ollama", "PRIVACY": "local-only"})

    def test_local_only_blocks_remote_url(self):
        with self.assertRaises(llm.ModelError):
            llm.check_privacy({"MODEL_PROVIDER": "ollama", "MODEL_URL": "http://10.0.0.5:11434/v1", "PRIVACY": "local-only"})


class Pipeline(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        for f in ("profile.yml", "career-context.md"):
            shutil.copy(FIX / f, self.d / f)
        (self.d / "tracker.csv").write_text(",".join(hfcore.TRACKER_HEAD) + "\n", encoding="utf-8")
        (self.d / "sources.csv").write_text("enabled,type,name,target,notes\nyes,remotive,Test,design,\n", encoding="utf-8")
        self.cfg = dict(hfcore.DEFAULTS, DATA_DIR=str(self.d))

    def tearDown(self):
        shutil.rmtree(self.d)

    def feed(self, src):
        return [
            job("Senior Product Designer", text="Remote in Spain. Figma, design systems, WCAG, accessibility, B2B SaaS.", company="Good"),
            job("Lead UX Designer", text="Remote, EU. Figma, user research, React, Storybook.", company="Mid"),
            job("Senior Product Designer", loc="Remote", text="US only.", company="Far"),
            job("Data Engineer", company="Wrong"),
        ]

    def test_run_and_shortlist(self):
        with mock.patch.object(scout_feeds, "fetch_source", self.feed):
            res = scout_feeds.run(self.d, self.cfg)
        self.assertEqual(res["new"], 4)
        self.assertEqual(len(res["candidates"]), 2)
        rows = hfcore.read_csv(self.d / "tracker.csv")
        self.assertEqual(sum(1 for r in rows if r["status"] == "gated"), 2)
        top, by = hireframe.build_shortlist(self.d, self.cfg)
        self.assertEqual(by, "lite")
        self.assertEqual(top[0]["company"], "Good")
        rows = hfcore.read_csv(self.d / "tracker.csv")
        self.assertEqual(sum(1 for r in rows if r["status"] == "shortlisted"), 2)
        # A second run logs nothing twice
        with mock.patch.object(scout_feeds, "fetch_source", self.feed):
            self.assertEqual(scout_feeds.run(self.d, self.cfg)["new"], 0)
        act = hfcore.read_csv(self.d / "activity.csv")
        self.assertTrue(any(a["action"] == "listings logged" for a in act))

    def test_daily_writes_today(self):
        with mock.patch.object(scout_feeds, "fetch_source", self.feed), \
             mock.patch.object(hfcore, "read_config", lambda: dict(self.cfg)):
            hireframe.daily(mock.Mock(data=str(self.d), quick=False, lite=True))
        t = json.loads((self.d / "today.json").read_text(encoding="utf-8"))
        self.assertFalse(t["setup_needed"])
        self.assertEqual(len(t["top"]), 2)
        self.assertIn("line", t["perspective"])

    def test_reminders(self):
        old = (date.today() - timedelta(days=15)).isoformat()
        rows = [{"company": "A", "role": "R", "date_applied": old, "outcome": "", "status": "applied"}]
        rem = hireframe.reminders(rows, self.cfg, self.d)
        self.assertTrue(any(r["kind"] == "follow-up" for r in rem))


class Perspective(unittest.TestCase):
    def test_all_modes_both_languages(self):
        for m in perspective.MODES:
            for lang in ("en", "es"):
                p = perspective.pick(m, "steady", lang)
                self.assertTrue(p["line"] and p["question"] and p["action"])
                self.assertNotIn("—", p["line"] + p["question"] + p["action"])

    def test_avoid(self):
        for d in range(20):
            p = perspective.pick("auto", "silence", "en", avoid=["stoic"], today=date(2026, 1, 1) + timedelta(days=d))
            self.assertNotEqual(p["mode"], "stoic")

    def test_situation_lines_used(self):
        lines = perspective.load_lines()
        for sit, modes in perspective.AUTO.items():
            for m in modes:
                if sit == "steady":
                    continue
                for lang in ("en", "es"):
                    self.assertIn(sit + "_" + lang, lines[m], (m, sit, lang))
        p = perspective.pick("critical", "rejections", "en", today=date(2026, 12, 5))
        self.assertIn(p["line"], [x[0] for x in lines["critical"]["rejections_en"]])

    def test_auto_skips_all_avoided(self):
        p = perspective.pick("auto", "silence", "es", avoid=["stoic", "ubuntu", "pragmatist", "taoist"])
        self.assertNotIn(p["mode"], ["stoic", "ubuntu", "pragmatist", "taoist"])

    def test_settings_avoid_read(self):
        d = Path(tempfile.mkdtemp())
        (d / "settings.json").write_text('{"philosophy": "ikigai", "avoid": ["stoic"]}', encoding="utf-8")
        cfg = hfcore.settings(d, dict(hfcore.DEFAULTS))
        self.assertEqual(cfg["PHILOSOPHY"], "ikigai")
        self.assertEqual(cfg["AVOID"], "stoic")
        shutil.rmtree(d)

    def test_off(self):
        self.assertIsNone(perspective.pick("off", "steady"))

    def test_situation(self):
        today = date.today()
        rows = [{"date_applied": today.isoformat(), "outcome": "rejected", "date_outcome": today.isoformat()} for _ in range(3)]
        self.assertEqual(perspective.situation(rows), "rejections")


if __name__ == "__main__":
    unittest.main()
