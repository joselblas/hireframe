#!/usr/bin/env python3
"""Unit tests for Hireframe 2.0 Recipe System, Provider Honesty, and Safe Apply."""
import csv
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import cli_agent_runner  # noqa: E402
import providers  # noqa: E402
import recipes  # noqa: E402


class RecipeSystemTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name)
        tracker = self.data / "tracker.csv"
        with tracker.open("w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow([
                "date_found", "company", "role", "url", "source", "gate_result",
                "score", "status", "date_applied", "outcome", "date_outcome",
                "cv_version", "portfolio_lead", "notes", "dream", "dream_why",
            ])
            w.writerow([
                "2026-11-01", "Acme Design", "Senior Product Designer", "https://example.com/1",
                "greenhouse", "pass", "4.3", "applied", "2026-11-02", "", "",
                "cv-2026-11", "design-system", "Initial submission", "", "",
            ])
            w.writerow([
                "2026-11-05", "Beta Labs", "Design Systems Lead", "https://example.com/2",
                "lever", "pass", "4.6", "interview", "2026-11-06", "interview", "2026-11-12",
                "cv-2026-11", "tokens-case", "Recruiter screen passed", "", "",
            ])
        (self.data / "career-context.md").write_text(
            "# Career Context\n\nPortfolio: https://example.com/portfolio\n\n"
            "- Led design system adoption across 4 product squads\n"
            "- Built token pipeline in Figma and CSS\n",
            encoding="utf-8",
        )
        hooks = self.data / "hooks.csv"
        with hooks.open("w", encoding="utf-8", newline="") as f:
            w = csv.writer(f)
            w.writerow(["title", "claim", "placed_in"])
            w.writerow(["Token Architecture", "Unified design tokens across web and mobile", "design-system"])
            w.writerow(["Checkout Redesign", "Simplified 3-step flow", "growth"])

    def tearDown(self):
        self.tmp.cleanup()

    def test_catalogue_schema_complete(self):
        cat = recipes.list_recipes()
        phase_ids = [p["id"] for p in cat["phases"]]
        self.assertEqual(phase_ids, ["discover", "prepare", "manage", "interview", "improve"])
        self.assertEqual(len(cat["recipes"]), 14)
        by_id = {r["id"]: r for r in cat["recipes"]}
        expected_owners = {
            "discover_opportunities": "scout",
            "analyze_job": "scout",
            "evaluate_fit": "scout",
            "prepare_application": "milo",
            "review_improve_cv": "milo",
            "select_case_studies": "milo",
            "record_update_from_text": "iris",
            "draft_followup": "piper",
            "review_pipeline": "piper",
            "prepare_interview_brief": "echo",
            "practice_interview": "echo",
            "debrief_interview": "echo",
            "analyze_bottlenecks": "piper",
            "reflect_search_strategy": "echo",
        }
        for rid, owner in expected_owners.items():
            self.assertEqual(by_id[rid]["specialist"], owner)
        for r in cat["recipes"]:
            for key in ("id", "phase", "specialist", "execution_mode", "requires_review", "title", "summary", "when_to_use", "expected_output"):
                self.assertIn(key, r)

    def test_record_update_from_text_and_locked_apply(self):
        email_text = (
            "Hello, thank you for applying to Acme Design for the Senior Product Designer role. "
            "Unfortunately we have decided not to proceed with your application at this time."
        )
        res = recipes.run_recipe(self.data, "record_update_from_text", {"text": email_text}, provider_id="deterministic")
        self.assertTrue(res["ok"])
        self.assertEqual(len(res["proposals"]), 1)
        prop = res["proposals"][0]
        self.assertEqual(prop["company"], "Acme Design")
        self.assertEqual(prop["after"]["outcome"], "rejected")

        # Apply proposal safely
        app_res = recipes.apply_recipe_proposals(self.data, "record_update_from_text", [prop])
        self.assertTrue(app_res["ok"])
        self.assertEqual(app_res["applied_count"], 1)

        with (self.data / "tracker.csv").open(encoding="utf-8", newline="") as f:
            rows = list(csv.DictReader(f))
        acme = next(r for r in rows if r["company"] == "Acme Design")
        self.assertEqual(acme["outcome"], "rejected")
        self.assertEqual(acme["status"], "rejected")
        self.assertTrue((self.data / "activity.csv").exists())

    def test_review_improve_cv_and_select_case_studies(self):
        cv_res = recipes.run_recipe(self.data, "review_improve_cv", {}, provider_id="deterministic")
        self.assertTrue(cv_res["ok"])
        self.assertIn("findings", cv_res)

        cs_res = recipes.run_recipe(
            self.data,
            "select_case_studies",
            {"opportunity": {"company": "Acme Design", "role": "Design Systems Token Lead"}},
            provider_id="deterministic",
        )
        self.assertTrue(cs_res["ok"])
        self.assertGreaterEqual(len(cs_res["case_studies"]), 1)
        self.assertEqual(cs_res["case_studies"][0]["title"], "Token Architecture")

    def test_interview_and_pipeline_recipes(self):
        brief = recipes.run_recipe(
            self.data,
            "prepare_interview_brief",
            {"opportunity": {"company": "Beta Labs", "role": "Design Systems Lead", "cv_version": "cv-2026-11"}},
            provider_id="deterministic",
        )
        self.assertTrue(brief["ok"])
        self.assertTrue(any("Beta Labs" in tp for tp in brief["talking_points"]))

        debrief = recipes.run_recipe(
            self.data,
            "debrief_interview",
            {"opportunity": {"company": "Beta Labs", "role": "Design Systems Lead"}, "notes": "Strong alignment on tokens."},
            provider_id="deterministic",
        )
        self.assertTrue(debrief["ok"])
        self.assertEqual(len(debrief["proposals"]), 1)

        pipe = recipes.run_recipe(self.data, "analyze_bottlenecks", {})
        self.assertTrue(pipe["ok"])
        self.assertEqual(pipe["metrics"]["applied"], 2)
        self.assertEqual(pipe["metrics"]["interviews"], 1)

    def test_provider_honesty_and_unverified_cli_fail_closed(self):
        key, contract = cli_agent_runner.get_agent_contract("antigravity")
        self.assertEqual(key, "antigravity")
        # Checked for real: in plan mode it wrote an implementation plan file instead of answering and has no tools-off flag.
        self.assertFalse(contract["supported"])
        self.assertFalse(contract["restrictions_enforceable"])
        self.assertIn("no verified text-only mode", contract["unsupported_reason"])

        vkey, vcontract = cli_agent_runner.get_agent_contract("mistral_vibe")
        self.assertEqual(vkey, "mistral_vibe")
        self.assertTrue(vcontract["supported"])  # verified headless mode with every tool call denied

        pub_local = providers._public_provider({"id": "ol", "type": "local", "provider": "ollama", "url": "http://127.0.0.1:11434/v1", "enabled": True, "last_tested": "", "last_status": ""}, privacy="local-only")
        self.assertTrue(pub_local["status_honest"]["installed"])
        self.assertTrue(pub_local["status_honest"]["available"])
        self.assertFalse(pub_local["status_honest"]["tested"])
        self.assertFalse(pub_local["status_honest"]["working"])

        pub_cli = providers._public_provider({"id": "ag", "type": "cli_agent", "provider": "antigravity", "executable": "nonexistent_agy_bin_xyz", "enabled": True}, privacy="local-only")
        self.assertFalse(pub_cli["status_honest"]["installed"])
        self.assertIsNone(pub_cli["status_honest"]["authenticated"])
        self.assertFalse(pub_cli["status_honest"]["working"])


if __name__ == "__main__":
    unittest.main()
