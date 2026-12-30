"""CV integrity: every generated CV is traceable to its source and target, contains no fact
the confirmed career context does not support, and every output is validated. Failures are
explicit; nothing is silently replaced. Synthetic data only."""
import hashlib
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
sys.path.insert(0, str(ROOT / "tests"))

import browser_runtime  # noqa: E402
import cv_factcheck  # noqa: E402
import cv_generator  # noqa: E402
import hfcore  # noqa: E402
import providers  # noqa: E402
import router  # noqa: E402
from test_browser_prep import _master_docx  # noqa: E402

FACTS = ("# Basics\nName: Test User\nEmail: test@example.com\nLocation: Madrid, Spain\nHeadline: Product designer\n\n"
         "# Experience\nLed the design system at Acme Corp from 03/2019 to 05/2022, cutting design debt by 30%.\n\n"
         "# Skills\nProduct Design, Figma, design systems\n")
JOB = {"company": "Globex", "role": "Senior Product Designer", "url": "https://jobs.example/globex", "text": "Figma and design systems at scale"}


class CvIntegrityTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.data = self.root / "ws"
        (self.data / "cv").mkdir(parents=True)
        (self.data / "career-context.md").write_text(FACTS, encoding="utf-8")
        (self.data / "profile.yml").write_text("target_roles:\n  - Designer\n", encoding="utf-8")
        (self.data / "hooks.csv").write_text("id,title,evidence\nh1,Design system lead,Figma design systems at Acme\n", encoding="utf-8")
        (self.root / "config").write_text("DATA_DIR=%s\nPRIVACY=local-only\nLANG=en\nMODEL_PROVIDER=none\n" % self.data)
        reg = self.root / "providers.json"
        reg.write_text(json.dumps({"version": 1, "routing_policy": "local_first", "providers": []}))
        self._cfg, self._reg = hfcore.CONFIG, providers._registry_path
        hfcore.CONFIG = self.root / "config"
        providers._registry_path = lambda: reg
        self.master = self.data / "cv" / "master.docx"
        _master_docx(self.master)

    def tearDown(self):
        hfcore.CONFIG, providers._registry_path = self._cfg, self._reg
        browser_runtime.BROWSER.stop_all()
        self.tmp.cleanup()

    def gen(self, **kw):
        return cv_generator.generate_tailored_cv(self.data, JOB, master_cv_path=str(self.master), **kw)

    # -- truthfulness
    def test_output_contains_only_supported_facts(self):
        res = self.gen()
        self.assertTrue(res["ok"], res["error"])
        md = (self.data / res["md_path"]).read_text(encoding="utf-8")
        self.assertTrue(cv_factcheck.check(md, FACTS)["ok"])
        self.assertIn("Test User", md)
        self.assertNotIn("Candidate", md)

    def test_invented_claims_are_rejected_and_nothing_is_written(self):
        invented = "# Test User\n\nLed a team of 45 engineers at Globex since 2015 and raised revenue by 340%.\n" + "x" * 80
        with mock.patch.object(router, "route_task", return_value={"mode": "model", "provider": object()}), \
             mock.patch.object(cv_generator.llm, "ask_with_usage", return_value=(invented, {})), \
             mock.patch.object(cv_generator.context_engine, "build_context", return_value={"user": "u", "system": "s"}):
            res = self.gen()
        self.assertFalse(res["ok"])
        self.assertFalse(res["fact_check_ok"])
        self.assertTrue(any("340" in e or "2015" in e or "45" in e for e in res["fact_errors"]), res["fact_errors"])
        self.assertEqual(list((self.data / "cv").glob("*tailored*")), [], "a CV that failed the fact check must not be left on disk")

    def test_model_failure_is_recorded_not_hidden(self):
        with mock.patch.object(router, "route_task", return_value={"mode": "model", "provider": object()}), \
             mock.patch.object(cv_generator.llm, "ask_with_usage", side_effect=RuntimeError("boom")), \
             mock.patch.object(cv_generator.context_engine, "build_context", return_value={"user": "u", "system": "s"}):
            res = self.gen()
        self.assertTrue(res["ok"])
        prov = json.loads((self.data / res["provenance_path"]).read_text())
        self.assertEqual(prov["generator"], "deterministic")
        self.assertIn("boom", prov["fallback_reason"])

    def test_job_title_future_year_does_not_fail_fact_check(self):
        job_2027 = {"company": "SafetyWing", "role": "Product Designer - January 2027", "url": "https://jobs.example/sw", "text": "Figma"}
        res = cv_generator.generate_tailored_cv(self.data, job_2027, master_cv_path=str(self.master))
        self.assertTrue(res["ok"], res.get("error"))
        self.assertTrue(res["fact_check_ok"])

    # -- explicit failure when inputs are missing
    def test_missing_facts_or_name_fail_explicitly(self):
        (self.data / "career-context.md").write_text("", encoding="utf-8")
        r = self.gen()
        self.assertFalse(r["ok"])
        self.assertIn("career-context.md", r["error"])
        (self.data / "career-context.md").write_text("# Skills\nFigma\n", encoding="utf-8")
        r = self.gen()
        self.assertFalse(r["ok"])
        self.assertIn("no name", r["error"])

    # -- provenance
    def test_provenance_links_master_sources_target_and_outputs(self):
        before = self.master.read_bytes()
        res = self.gen()
        self.assertTrue(res["docx_tailored"])
        prov = json.loads((self.data / res["provenance_path"]).read_text())
        self.assertEqual(prov["target"]["company"], "Globex")
        self.assertEqual(prov["target"]["url"], JOB["url"])
        self.assertEqual(prov["target"]["listing_text_sha256"], hashlib.sha256(JOB["text"].encode()).hexdigest())
        self.assertEqual(prov["master"]["sha256"], hashlib.sha256(before).hexdigest())
        self.assertFalse(prov["master"]["modified"])
        self.assertEqual(prov["sources"]["career-context.md"], cv_generator.sha256_file(self.data / "career-context.md"))
        self.assertEqual([e["id"] for e in prov["evidence_used"]], ["h1"])
        for kind in ("md", "docx"):
            out = prov["outputs"][kind]
            self.assertEqual(out["sha256"], cv_generator.sha256_file(self.data / out["path"]))
        self.assertEqual(self.master.read_bytes(), before)

    # -- output validation
    def test_docx_is_valid_and_has_no_leftover_placeholders(self):
        res = self.gen()
        self.assertEqual(cv_generator.validate_docx(self.data / res["docx_path"], expect_tokens=["Globex", "Senior Product Designer"]), [])
        with zipfile.ZipFile(self.data / res["docx_path"]) as z:
            self.assertNotIn("{{", z.read("word/document.xml").decode())

    def test_docx_validation_catches_damage(self):
        bad = self.data / "cv" / "bad.docx"
        bad.write_bytes(b"not a zip")
        self.assertTrue(cv_generator.validate_docx(bad))
        broken = self.data / "cv" / "broken.docx"
        with zipfile.ZipFile(broken, "w") as z:
            z.writestr("[Content_Types].xml", "<Types/>")
            z.writestr("word/document.xml", "<w:document><w:p>")
        self.assertTrue(any("well-formed" in p for p in cv_generator.validate_docx(broken)))
        left = self.data / "cv" / "left.docx"
        with zipfile.ZipFile(left, "w") as z:
            z.writestr("[Content_Types].xml", "<Types/>")
            z.writestr("word/document.xml", "<d><t>{{COMPANY}}</t></d>")
        self.assertTrue(any("placeholder" in p for p in cv_generator.validate_docx(left)))

    def test_master_without_placeholders_does_not_pretend_to_be_tailored(self):
        plain = self.data / "cv" / "plain.docx"
        with zipfile.ZipFile(plain, "w") as z:
            z.writestr("[Content_Types].xml", "<Types/>")
            z.writestr("word/document.xml", "<w:document xmlns:w='x'><w:p><w:r><w:t>Static CV</w:t></w:r></w:p></w:document>")
        res = cv_generator.generate_tailored_cv(self.data, JOB, master_cv_path=str(plain))
        self.assertTrue(res["ok"])
        self.assertEqual((res["docx_path"], res["docx_tailored"]), ("", False))
        self.assertTrue(any("placeholder" in w for w in res["fact_warnings"]))
        self.assertEqual(list((self.data / "cv").glob("*.docx")).count(self.data / "cv" / "globex-senior-product-designer-tailored.docx"), 0)

    def test_pdf_validation(self):
        good = self.data / "cv" / "g.pdf"
        good.write_bytes(b"%PDF-1.4\n" + b"0" * 2000 + b"\n%%EOF\n")
        self.assertEqual(cv_generator.validate_pdf(good), [])
        for blob in (b"hello", b"%PDF-1.4\n" + b"0" * 2000, b"%PDF-1.4 tiny %%EOF"):
            p = self.data / "cv" / "b.pdf"
            p.write_bytes(blob)
            self.assertTrue(cv_generator.validate_pdf(p), blob[:12])

    def test_requested_pdf_without_runtime_fails_explicitly(self):
        with mock.patch.object(browser_runtime, "detect_runtime", return_value={"available": False, "reason": "playwright missing"}):
            res = self.gen(export_pdf=True)
        self.assertFalse(res["ok"])
        self.assertIn("PDF", res["error"])
        self.assertIn("playwright missing", res["error"])
        self.assertEqual(res["pdf_path"], "")
        self.assertEqual(list((self.data / "cv").glob("*.pdf")), [], "no stand-in PDF may be produced")
        self.assertTrue(res["md_path"], "the validated Markdown is kept so work is not lost")

    @unittest.skipUnless(browser_runtime.detect_runtime(force=True).get("available"), "Playwright runtime not installed")
    def test_real_pdf_renders_this_cv_not_the_open_page(self):
        res = self.gen(export_pdf=True)
        self.assertTrue(res["ok"], res["error"])
        self.assertTrue(res["pdf_generated"])
        pdf = self.data / res["pdf_path"]
        self.assertEqual(cv_generator.validate_pdf(pdf), [])
        self.assertGreater(pdf.stat().st_size, 1500)
        self.assertFalse(browser_runtime.BROWSER.status(self.data).get("active"), "a browser started only for the PDF is stopped again")
        prov = json.loads((self.data / res["provenance_path"]).read_text())
        self.assertEqual(prov["outputs"]["pdf"]["sha256"], cv_generator.sha256_file(pdf))


if __name__ == "__main__":
    unittest.main()
