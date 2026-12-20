#!/usr/bin/env python3
"""Synthetic tests for the tailored CV generator: fact-checking, .docx master
integrity, hook selection and deterministic fallback. No model, no network."""
import json
import os
import sys
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import cv_factcheck  # noqa: E402
import cv_generator  # noqa: E402
import hfcore  # noqa: E402
import providers  # noqa: E402


def _make_master_docx(path, text):
    xml = (
        "<?xml version=\"1.0\"?><w:document xmlns:w=\"http://schemas.openxmlformats.org/wordprocessingml/2006/main\">"
        "<w:body><w:p><w:r><w:t>%s</w:t></w:r></w:p></w:body></w:document>" % text
    )
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", "<?xml version=\"1.0\"?><Types xmlns=\"http://schemas.openxmlformats.org/package/2006/content-types\"/>")
        z.writestr("word/document.xml", xml)


def _read_docx_text(path):
    with zipfile.ZipFile(path) as z:
        xml = z.read("word/document.xml").decode("utf-8")
    return xml


class CvGeneratorTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.data = self.root / "data"
        self.data.mkdir()
        (self.data / "cv").mkdir()
        (self.data / "career-context.md").write_text(
            "# Basics\nName: Test User\nEmail: test@example.com\nLocation: Madrid, Spain\n\n"
            "# Skills\nProduct Design, Figma, design systems\n",
            encoding="utf-8",
        )
        (self.data / "profile.yml").write_text("name: Test User\nemail: test@example.com\n", encoding="utf-8")
        self.cfg_path = self.root / "config"
        self.cfg_path.write_text("DATA_DIR=%s\nPRIVACY=local-only\nLANG=en\nMODEL_PROVIDER=none\n" % self.data, encoding="utf-8")
        self.reg_path = self.root / "providers.json"
        self.reg_path.write_text(json.dumps({"version": 1, "routing_policy": "local_first", "providers": []}), encoding="utf-8")
        self._orig_cfg = hfcore.CONFIG
        self._orig_reg = providers._registry_path
        hfcore.CONFIG = self.cfg_path
        providers._registry_path = lambda: self.reg_path

    def tearDown(self):
        hfcore.CONFIG = self._orig_cfg
        providers._registry_path = self._orig_reg
        self.tmp.cleanup()

    # ---- fact check ----
    def test_factcheck_rejects_unsupported_number(self):
        res = cv_factcheck.check("Senior designer with 12 years of experience.", "# Basics\nName: Test User\n")
        self.assertFalse(res["ok"])
        self.assertTrue(any("number" in e for e in res["errors"]))

    def test_factcheck_accepts_supported_number(self):
        res = cv_factcheck.check("Designer with 12 years of experience.", "# Facts\n12 years designing products.\n")
        self.assertTrue(res["ok"], res["errors"])

    def test_factcheck_flags_unsupported_year(self):
        res = cv_factcheck.check("Lead designer since 2019.", "# Basics\nName: Test User\n")
        self.assertFalse(res["ok"])
        self.assertTrue(any("year" in e for e in res["errors"]))

    # ---- docx master integrity ----
    def test_clone_docx_replaces_tokens_and_preserves_master(self):
        master = self.data / "cv" / "master-cv.docx"
        _make_master_docx(master, "Target role: {{TARGET_ROLE}} at {{COMPANY}}")
        before = master.read_bytes()
        out = self.data / "cv" / "tailored.docx"
        ok = cv_generator.clone_and_tailor_docx(master, out, {"{{TARGET_ROLE}}": "Product Designer", "{{COMPANY}}": "Acme"})
        self.assertTrue(ok)
        self.assertTrue(out.is_file())
        text = _read_docx_text(out)
        self.assertIn("Product Designer", text)
        self.assertIn("Acme", text)
        self.assertNotIn("{{TARGET_ROLE}}", text)
        self.assertEqual(master.read_bytes(), before, "master CV must never be modified")

    def test_generate_tailored_cv_docx_master_integrity(self):
        master = self.data / "cv" / "master-cv.docx"
        _make_master_docx(master, "Role: {{TARGET_ROLE}} Company: {{COMPANY}} Headline: {{HEADLINE}} Summary: {{SUMMARY}}")
        before = master.read_bytes()
        job = {"company": "Acme", "role": "Product Designer", "text": "Figma design systems", "location": "Remote"}
        res = cv_generator.generate_tailored_cv(self.data, job, master_cv_path=str(master), export_pdf=False)
        self.assertTrue(res["ok"], res.get("fact_errors"))
        self.assertTrue(res["docx_path"])
        self.assertEqual(master.read_bytes(), before, "master CV must be untouched after generation")
        self.assertEqual(res["master_sha256"], cv_generator.sha256_file(master))

    # ---- hooks ----
    def test_select_relevant_hooks_ranks_by_overlap(self):
        (self.data / "hooks.csv").write_text(
            "id,title,evidence\n"
            "h1,Design systems at scale,Built a design system used across 40 products\n"
            "h2,Mobile launch,Shipped an iOS mobile app\n"
            "h3,Unrelated,Cooked a great pasta\n",
            encoding="utf-8",
        )
        hooks = cv_generator.select_relevant_hooks(self.data, "Product Designer", "Figma design systems product design", limit=3)
        self.assertTrue(hooks)
        self.assertEqual(hooks[0]["id"], "h1")

    def test_mark_hooks_placed_updates_csv(self):
        (self.data / "hooks.csv").write_text("id,title,evidence\nh1,Design systems,Built a design system\n", encoding="utf-8")
        updated = cv_generator.mark_hooks_placed(self.data, ["h1"], "Acme — Product Designer")
        self.assertEqual(updated, 1)
        rows = hfcore.read_csv(self.data / "hooks.csv")
        self.assertEqual(rows[0].get("placed_in"), "Acme — Product Designer")

    # ---- deterministic fallback ----
    def test_generate_tailored_cv_deterministic_fallback(self):
        job = {"company": "Acme", "role": "Product Designer", "text": "Figma design systems", "location": "Remote, Spain"}
        res = cv_generator.generate_tailored_cv(self.data, job, master_cv_path=None, export_pdf=False)
        self.assertTrue(res["ok"], res.get("fact_errors"))
        self.assertTrue(res["md_path"])
        md = (self.data / res["md_path"]).read_text(encoding="utf-8")
        self.assertIn("Test User", md)
        self.assertIn("Acme", md)
        self.assertFalse(res["pdf_generated"])


if __name__ == "__main__":
    unittest.main()