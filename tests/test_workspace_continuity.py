import csv
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

import automation  # noqa: E402
import hfcore  # noqa: E402
import profile_store  # noqa: E402
import providers  # noqa: E402
import workspace_state  # noqa: E402


class WorkspaceContinuityTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.orig_cfg_dir = hfcore.CONFIG_DIR
        self.orig_cfg = hfcore.CONFIG
        hfcore.CONFIG_DIR = self.root / "config"
        hfcore.CONFIG = hfcore.CONFIG_DIR / "config"
        self.data = self.root / "private"
        self.data.mkdir(parents=True, exist_ok=True)

    def tearDown(self):
        hfcore.CONFIG_DIR = self.orig_cfg_dir
        hfcore.CONFIG = self.orig_cfg
        self.tmp.cleanup()

    def test_legacy_career_context_parsing_and_preservation(self):
        cc = self.data / "career-context.md"
        cc.write_text(
            "# Career context\n"
            "**Name:** Alex Rivera\n"
            "**Location:** Seville, Spain\n"
            "Headline: Senior Product Designer\n\n"
            "## Employment\n"
            "### Lead Designer, Corvid Health (03/2022 to 08/2026)\n"
            "- Led 4 designers\n\n"
            "## Educación\n"
            "- BA Design, University of Seville\n\n"
            "## Custom Notes\n"
            "- Keep this unrecognized section intact\n",
            encoding="utf-8",
        )
        loaded = profile_store.load_profile(self.data)
        self.assertEqual(loaded["name"], "Alex Rivera")
        self.assertEqual(loaded["location"], "Seville, Spain")
        self.assertEqual(loaded["headline"], "Senior Product Designer")
        self.assertIn("Lead Designer, Corvid Health", loaded["experience_summary"])
        self.assertIn("University of Seville", loaded["education_summary"])

        # Saving partial update with empty name (not explicitly cleared) must NOT overwrite Alex Rivera
        profile_store.save_profile(self.data, {
            "name": "",
            "target_roles": ["Staff Product Designer"],
        })
        reloaded = profile_store.load_profile(self.data)
        self.assertEqual(reloaded["name"], "Alex Rivera")
        self.assertEqual(reloaded["target_roles"], ["Staff Product Designer"])
        raw_after = cc.read_text(encoding="utf-8")
        self.assertIn("## Custom Notes", raw_after)
        self.assertIn("Keep this unrecognized section intact", raw_after)

        # Explicit clear works
        profile_store.save_profile(self.data, {
            "name": "",
            "explicitly_cleared": ["name"],
        })
        self.assertEqual(profile_store.load_profile(self.data)["name"], "")

    def test_workspace_state_clean_vs_legacy_returning_user(self):
        ws_clean = workspace_state.get_workspace_state(self.data)
        self.assertEqual(ws_clean["experience_state"], "first_time_user")
        self.assertEqual(ws_clean["onboarding"]["status"], "not_configured")
        self.assertEqual(ws_clean["automation"]["status"], "not_configured")
        self.assertFalse(ws_clean["automation"]["explicitly_configured"])
        self.assertEqual(ws_clean["telemetry"]["status"], "not_configured")

        # Legacy returning user: tracker.csv + proposals.csv, NO today.json, NO onboarding_completed
        (self.data / "tracker.csv").write_text(
            "date_found,company,role,source,score,gate_result,status,date_applied,date_outcome,outcome,notes\n"
            "2026-10-01,Acme,Designer,greenhouse,4.5,pass,applied,2026-10-01,,,\n",
            encoding="utf-8",
        )
        (self.data / "proposals.csv").write_text(
            "kind,company,role,outcome,date,evidence,source\n"
            "outcome,Acme,Designer,interview,2026-10-10,Invite,email\n",
            encoding="utf-8",
        )
        ws_ret = workspace_state.get_workspace_state(self.data)
        self.assertEqual(ws_ret["experience_state"], "needs_attention")
        self.assertTrue(ws_ret["onboarding"]["inferred_from_existing_data"])
        self.assertEqual(ws_ret["data_sources"]["tracker"]["rows"], 1)
        self.assertEqual(ws_ret["data_sources"]["tracker"]["waiting_followups"], 1)
        self.assertEqual(ws_ret["data_sources"]["proposals"]["pending"], 1)
        self.assertEqual(ws_ret["data_sources"]["daily_discovery"]["status"], "not_configured")

    def test_automation_explicit_flag_and_provider_conflict_detection(self):
        self.assertFalse(automation.load_automation(self.data)["explicitly_configured"])
        automation.save_automation(self.data, {"level": 3})
        self.assertTrue(automation.load_automation(self.data)["explicitly_configured"])

        providers.upsert_provider({
            "id": "ollama-1", "template": "ollama", "provider": "ollama",
            "type": "local", "model": "qwen3:14b", "make_default": True, "enabled": True,
        })
        cfg = hfcore.read_config()
        cfg["MODEL_PROVIDER"] = "openai"
        hfcore.write_config(cfg)
        conflicts = providers.detect_config_conflicts()
        self.assertEqual(len(conflicts), 1)
        self.assertEqual(conflicts[0]["field"], "MODEL_PROVIDER")

    def test_fit_proposals_counted_when_proposals_csv_absent(self):
        with open(self.data / "fit-proposals.csv", "w", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            w.writerow(["kind", "company", "role", "domain", "skill", "level", "evidence", "terms", "reason", "source"])
            w.writerow(["domain", "Acme", "Designer", "fintech", "", "", "", "", "match", "fit"])
            w.writerow(["skill", "Beta", "PM", "", "SQL", "", "", "", "match", "fit"])
        ws = workspace_state.get_workspace_state(self.data)
        self.assertEqual(ws["data_sources"]["proposals"]["pending"], 2)
        self.assertEqual(ws["data_sources"]["proposals"]["status"], "available")
        self.assertEqual(ws["experience_state"], "needs_attention")

    def test_plain_text_headings_career_context_recovery(self):
        (self.data / "career-context.md").write_text(
            "Career context\n\n"
            "Basics\n"
            "Name: Sam Taylor\n"
            "Headline: Product Lead\n"
            "Location: Madrid\n\n"
            "Professional summary\n"
            "10 years building developer tools.\n\n"
            "Education\n"
            "MSc Computer Science\n\n"
            "Employment history\n"
            "Acme Corp — Staff PM (2021-2025)\n\n"
            "Skills and tools\n"
            "- Product Strategy, SQL\n\n"
            "Do not claim\n"
            "- Never claim PhD\n",
            encoding="utf-8",
        )
        p = profile_store.load_profile(self.data)
        self.assertEqual(p["name"], "Sam Taylor")
        self.assertEqual(p["headline"], "Product Lead")
        self.assertIn("10 years building developer tools", p["experience_summary"])
        self.assertIn("MSc Computer Science", p["education_summary"])
        self.assertIn("Product Strategy", p["skills"])
        self.assertIn("SQL", p["skills"])
        self.assertIsInstance(p.get("extraction_meta"), dict)

    def test_partial_save_profile_preserves_profile_yml_fields(self):
        profile_store.save_profile(self.data, {
            "name": "Sam Taylor",
            "headline": "Product Lead",
            "target_roles": ["Product Manager"],
            "eligible_regions": ["EU", "UK"],
            "languages": [{"lang": "English", "level": "native"}],
        })
        updated = profile_store.save_profile(self.data, {"headline": "Principal PM"})
        self.assertEqual(updated["headline"], "Principal PM")
        self.assertEqual(updated["name"], "Sam Taylor")
        self.assertEqual(updated["target_roles"], ["Product Manager"])
        self.assertEqual(updated["eligible_regions"], ["EU", "UK"])
        self.assertEqual(len(updated["languages"]), 1)

    def test_file_fingerprint_and_profile_conflict_detection(self):
        saved = profile_store.save_profile(self.data, {"name": "Sam Taylor", "headline": "PM"})
        fps = saved.get("fingerprints") or {}
        self.assertTrue(fps.get("career-context.md"))
        self.assertTrue(fps.get("profile.yml"))

        # Simulate concurrent external edit to career-context.md
        cc_path = self.data / "career-context.md"
        cc_path.write_text(cc_path.read_text(encoding="utf-8") + "\n# External edit\n", encoding="utf-8")

        with self.assertRaises(hfcore.ConflictError):
            profile_store.save_profile(self.data, {
                "headline": "Overwrite attempt",
                "expected_fingerprints": fps,
            })
        self.assertIn("# External edit", cc_path.read_text(encoding="utf-8"))

    def test_workspace_version_read_only_exposure(self):
        ws_absent = workspace_state.get_workspace_state(self.data)
        self.assertIsNone(ws_absent["workspace_version"])
        self.assertFalse((self.data / "settings.json").exists())

        (self.data / "settings.json").write_text(json.dumps({"philosophy": "stoic", "workspace_version": 1}), encoding="utf-8")
        ws_present = workspace_state.get_workspace_state(self.data)
        self.assertEqual(ws_present["workspace_version"], 1)

    def test_serve_file_fingerprint_conflict_returns_409(self):
        import subprocess, urllib.error, urllib.request
        tr = self.data / "tracker.csv"
        tr.write_text("company,role,status\nAcme,PM,applied\n", encoding="utf-8")
        proc = subprocess.Popen(
            [sys.executable, str(REPO / "scripts" / "serve.py"), "--no-open", "--ready-json", "--data", str(self.data), "--port", "18925"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        try:
            line = proc.stdout.readline().strip()
            if line.startswith("HIREFRAME_READY "):
                line = line[len("HIREFRAME_READY "):]
            ready = json.loads(line)
            port = ready["port"]
            tok = ready["url"].split("token=")[1]
            url = f"http://127.0.0.1:{port}/api/file/tracker.csv"

            req = urllib.request.Request(url, headers={"X-Hireframe-Token": tok})
            with urllib.request.urlopen(req, timeout=5) as resp:
                fp1 = resp.headers.get("X-File-Fingerprint")
                self.assertTrue(fp1)

            # Concurrent external edit
            tr.write_text("company,role,status\nAcme,PM,applied\nBeta,Designer,shortlisted\n", encoding="utf-8")

            put_stale = urllib.request.Request(
                url,
                data=b"company,role,status\nStale,PM,applied\n",
                method="PUT",
                headers={"X-Hireframe-Token": tok, "X-Expected-Fingerprint": fp1, "Content-Type": "text/plain"},
            )
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(put_stale, timeout=5)
            self.assertEqual(ctx.exception.code, 409)
            self.assertIn("Beta,Designer", tr.read_text(encoding="utf-8"))

            fp2 = hfcore.file_fingerprint(tr)
            put_fresh = urllib.request.Request(
                url,
                data=b"company,role,status\nBeta,Designer,applied\n",
                method="PUT",
                headers={"X-Hireframe-Token": tok, "X-Expected-Fingerprint": fp2, "Content-Type": "text/plain"},
            )
            with urllib.request.urlopen(put_fresh, timeout=5) as resp2:
                self.assertEqual(resp2.status, 200)
                self.assertTrue(resp2.headers.get("X-File-Fingerprint"))
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except Exception:
                proc.kill()



if __name__ == "__main__":
    unittest.main()
