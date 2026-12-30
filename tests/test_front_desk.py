"""Nora's front desk: reading a CV, choosing sources, talking, switching AI, preparing one job.

Synthetic people only. No network, no real provider, no browser."""
import io
import sys
import unittest
import zipfile
import zlib
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import provider_test_base as base  # noqa: E402  (adds scripts/ to the path)

import ai_switch  # noqa: E402
import concierge  # noqa: E402
import cv_generator  # noqa: E402
import cv_import  # noqa: E402
import hfcore  # noqa: E402
import nora_workflows  # noqa: E402
import pdf_text  # noqa: E402
import receptionist  # noqa: E402
import source_finder  # noqa: E402

CV = """Marta Example
Registered Nurse
marta@example.com
+34 600 000 000
Valencia, Spain

Summary
Nurse with 8 years of experience in intensive care.

Experience
Registered Nurse, Hospital Example
2018 - Present
Cared for 12 patients per shift.

Education
BSc Nursing, Universidad de Ejemplo, 2015

Skills
Triage, Patient care, Wound care

Languages
Spanish (native), English (B2)
"""
HEAD = "date_found,company,role,source,url,score,gate_result,status,notes,cv_version,location,salary,match,gap\n"


def pdf(lines, extra=b""):
    body = b"BT /F1 11 Tf 50 780 Td 14 TL " + b" ".join(b"(" + x.replace("(", "\\(").replace(")", "\\)").encode("latin-1") + b") Tj T*" for x in lines) + b" ET"
    z = zlib.compress(body)
    objs = [b"<< /Type /Catalog /Pages 2 0 R >>", b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
            b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 595 842] /Contents 4 0 R /Resources << /Font << /F1 5 0 R >> >> >>",
            b"<< /Length %d /Filter /FlateDecode >>\nstream\n" % len(z) + z + b"\nendstream", b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica >>"]
    out, off = b"%PDF-1.4\n", []
    for i, o in enumerate(objs, 1):
        off.append(len(out))
        out += b"%d 0 obj\n" % i + o + b"\nendobj\n"
    x = len(out)
    out += b"xref\n0 6\n0000000000 65535 f \n" + b"".join(b"%010d 00000 n \n" % n for n in off)
    return out + b"trailer << /Size 6 /Root 1 0 R " + extra + b">>\nstartxref\n%d\n%%%%EOF\n" % x


def docx(text):
    b = io.BytesIO()
    ps = "".join("<w:p><w:r><w:t>%s</w:t></w:r></w:p>" % x for x in text.split("\n"))
    with zipfile.ZipFile(b, "w") as z:
        z.writestr("[Content_Types].xml", "<Types/>")
        z.writestr("word/document.xml", '<?xml version="1.0" encoding="UTF-8"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>%s</w:body></w:document>' % ps)
    return b.getvalue()


class FrontDesk(base.Base):
    def setUp(self):
        super().setUp()
        ai_switch.invalidate()
        p = mock.patch.object(pdf_text.shutil, "which", return_value=None)  # always our own reader, never pdftotext
        p.start()
        self.addCleanup(p.stop)

    def ready(self, rows=""):
        cv_import.stage(self.data, "", text=CV)
        cv_import.confirm(self.data, dict(cv_import.load_draft(self.data)["fields"], target_roles=["Registered Nurse"]))
        if rows:
            (self.data / "tracker.csv").write_text(HEAD + rows, encoding="utf-8")

    # ---- reading a CV
    def test_pdf_docx_and_text_give_the_same_facts(self):
        for name, data in (("cv.pdf", pdf(CV.split("\n"))), ("cv.docx", docx(CV)), ("cv.txt", CV.encode())):
            text, _how = cv_import.extract(name, data)
            f = cv_import.propose(text)["fields"]
            self.assertEqual((f["name"], f["email"], f["current_role"]), ("Marta Example", "marta@example.com", "Registered Nurse"), name)
            self.assertIn("Triage", f["skills"], name)

    def test_unreadable_files_say_why(self):
        with self.assertRaises(ValueError) as e:
            cv_import.extract("scan.pdf", pdf([]))
        self.assertIn("scan", str(e.exception))
        with self.assertRaises(ValueError) as e:
            cv_import.extract("locked.pdf", pdf(CV.split("\n"), b"/Encrypt << /V 1 >> "))
        self.assertIn("protected", str(e.exception))
        with self.assertRaises(ValueError):
            cv_import.extract("notes.pdf", b"hello")

    def test_nothing_is_saved_until_the_person_confirms(self):
        cv_import.stage(self.data, "cv.pdf", pdf(CV.split("\n")))
        self.assertFalse((self.data / "career-context.md").exists())
        self.assertFalse((self.data / "sources.csv").exists())
        cv_import.discard(self.data)
        self.assertIsNone(cv_import.load_draft(self.data))

    def test_confirmed_values_win_over_the_file(self):
        self.ready()
        facts = (self.data / "career-context.md").read_text(encoding="utf-8")
        self.assertIn("Cared for 12 patients per shift.", facts)
        self.assertIn("+34 600 000 000", facts)
        cv_import.stage(self.data, "", text=CV.replace("marta@example.com", "other@example.com"))
        self.assertEqual(cv_import.load_draft(self.data)["conflicts"].get("email"), "marta@example.com")

    def test_portfolio_reader_refuses_private_addresses(self):
        for u in ("http://127.0.0.1:8000/", "http://192.168.1.10/x", "file:///etc/passwd", "http://user:pw@example.com/"):
            with self.assertRaises(cv_import.ImportProblem):
                cv_import.read_portfolio(u)

    # ---- sources
    def test_sources_follow_the_job_and_respect_edits(self):
        self.ready()
        rows = hfcore.read_csv(self.data / "sources.csv")
        self.assertTrue(rows)
        self.assertFalse([r for r in rows if "design" in (r.get("name") or "").lower()])
        hfcore.write_csv(self.data / "sources.csv", rows + [dict(rows[0], name="My board", url="https://mine.example/feed")], list(rows[0]))
        source_finder.ensure_sources(self.data)
        self.assertIn("My board", [r.get("name") for r in hfcore.read_csv(self.data / "sources.csv")])

    def test_titles_match_by_meaning_not_by_loose_words(self):
        self.assertTrue(source_finder.title_matches("Senior Registered Nurse, ICU", ["Registered Nurse"]))
        self.assertFalse(source_finder.title_matches("Backend Engineer", ["Registered Nurse"]))

    # ---- conversation
    def test_small_talk_and_questions_never_start_work(self):
        self.ready()
        for m in ("hi", "hola", "thanks", "help", "is my data private?", "will you submit for me?", "how is it going?", "¿cómo va?", "what needs my attention?"):
            r = concierge.handle(self.data, m)
            self.assertNotIn("plan", r, m)
            self.assertTrue(r["turns"][1]["text"], m)
        self.assertEqual(receptionist.list_plans(self.data), [])

    def test_work_before_a_profile_asks_for_the_cv(self):
        r = concierge.handle(self.data, "find me jobs")
        self.assertNotIn("plan", r)
        self.assertEqual(r["turns"][1]["actions"][0]["act"], "home-attach")

    def test_a_preference_is_proposed_not_saved(self):
        self.ready()
        before = (self.data / "profile.yml").read_text(encoding="utf-8")
        r = concierge.handle(self.data, "only remote jobs please")
        self.assertEqual(r["turns"][1]["card"]["type"], "prefs")
        self.assertEqual((self.data / "profile.yml").read_text(encoding="utf-8"), before)

    def test_repeating_a_request_moves_the_answer_with_its_question(self):
        concierge.append(self.data, concierge.turn("you", "a"), concierge.turn("nora", "", plan_id="p1"))
        concierge.append(self.data, concierge.turn("you", "b"), concierge.turn("nora", "x"))
        concierge.append(self.data, concierge.turn("you", "a"), concierge.turn("nora", "", plan_id="p1"))
        self.assertEqual([(t["who"], t["text"]) for t in concierge.thread(self.data)], [("you", "b"), ("nora", "x"), ("you", "a"), ("nora", "")])

    def test_new_chat_keeps_the_old_one_on_disk(self):
        concierge.handle(self.data, "hi")
        concierge.reset(self.data)
        self.assertEqual(concierge.thread(self.data), [])
        self.assertTrue(list((self.data / "logs").glob("chat-*.json")))

    # ---- naming and preparing one job
    def test_company_names_match_whole_words(self):
        rows = [{"company": "Ro", "role": "X"}, {"company": "Remote", "role": "Y"}, {"company": "Stripe", "role": "A"}, {"company": "Stripe", "role": "Product Designer, Terminal"}]
        m = lambda t: receptionist._match_company_role(t, rows, {})  # noqa: E731
        self.assertEqual((m("Product Designer, Terminal at Stripe")["company"], m("Product Designer, Terminal at Stripe")["role"]), ("Stripe", "Product Designer, Terminal"))
        self.assertEqual(m("find remote jobs")["company"], "")
        self.assertEqual(m("prepare the product role")["company"], "")
        self.assertEqual(m("prepare Ro")["company"], "Ro")

    def test_a_picked_job_skips_the_score_but_never_a_gate(self):
        self.ready("2026-12-18,Low,Registered Nurse,feed,https://jobs.example/low,2.9,pass,new,,,Remote,,,\n"
                   "2026-12-18,Gated,Registered Nurse,feed,https://jobs.example/gated,4.9,fail: language,new,,,Remote,,,\n")
        def rank(co):
            return nora_workflows.rank_opportunities(self.data, {"pick": {"company": co, "role": "Registered Nurse", "url": "https://jobs.example/" + co.lower()}})
        self.assertEqual([i["company"] for i in rank("Low")["selection"]], ["Low"])
        self.assertEqual(rank("Gated")["selection"], [])

    def test_naming_a_tracked_job_in_the_chat_equals_pressing_prepare(self):
        self.ready("2026-12-18,Low,Registered Nurse,feed,https://jobs.example/low,2.9,pass,new,,,Remote,,,\n")
        p = receptionist.plan_request(self.data, "Prepare my application for Registered Nurse at Low", context={"front_desk": True})
        self.assertIn("generate_cvs", [s["workflow_or_recipe"] for s in p["steps"]])

    def test_a_missing_pdf_does_not_cost_the_cv(self):
        self.ready("2026-12-18,Low,Registered Nurse,feed,https://jobs.example/low,2.9,pass,new,,,Remote,,,\n")
        seen = []
        real = cv_generator.generate_tailored_cv
        def fake(d, job, master_cv_path=None, export_pdf=False):
            seen.append(export_pdf)
            return cv_generator._fail(["PDF export failed (start_failed)"], md_path="cv/x.md") if export_pdf else real(d, job, master_cv_path=None, export_pdf=False)
        item = {"company": "Low", "role": "Registered Nurse", "url": "https://jobs.example/low"}
        with mock.patch.object(cv_generator, "generate_tailored_cv", side_effect=fake), \
                mock.patch.object(nora_workflows.browser_runtime, "detect_runtime", return_value={"available": True}, create=True):
            r = nora_workflows.generate_cvs(self.data, [item])
        self.assertEqual(seen, [True, False])
        self.assertTrue(r["items"][0]["cv"]["ok"])
        self.assertTrue(any("no PDF" in u for u in r["items"][0]["uncertainties"]))

    def test_the_cv_has_the_whole_history_and_only_confirmed_facts(self):
        self.ready()
        r = cv_generator.generate_tailored_cv(self.data, {"company": "Low", "role": "Registered Nurse", "text": "Wound care needed"})
        self.assertTrue(r["ok"], r["error"])
        md = (self.data / r["md_path"]).read_text(encoding="utf-8")
        for x in ("# Marta Example", "## Experience", "Cared for 12 patients per shift.", "## Education", "Spanish (native)"):
            self.assertIn(x, md)
        self.assertTrue(md.split("## Skills\n")[1].startswith("Wound care"))
        self.assertNotIn("Tailored for", cv_generator._md_to_html(md, "cv"))

    def test_a_cover_note_stays_out_of_the_cv(self):
        cv, note = cv_generator._split_model_text("# Someone\n\n## Profile\nCalm nurse.\n\n## Cover note\nDear team")
        self.assertEqual((cv, note), ("## Profile\nCalm nurse.", "Dear team"))

    # ---- switching AI
    def cards(self, kind):
        return [{"id": "x1", "setup_id": "", "name": "Example AI", "kind": kind, "where": "Example", "ready": True, "next": "", "detail": "", "models": []}]

    def test_online_and_paid_ai_need_a_yes(self):
        for kind, need in (("included", "cloud"), ("paid", "paid")):
            with mock.patch.object(ai_switch, "_cards", return_value=self.cards(kind)):
                r = ai_switch.choose(self.data, "x1")
            self.assertEqual((r["ok"], r["needs"]), (False, need))
        self.assertIn("PRIVACY=local-only", self.cfg.read_text(encoding="utf-8"))

    def test_paid_and_online_are_two_separate_questions(self):
        with mock.patch.object(ai_switch, "_cards", return_value=self.cards("paid")):
            self.assertEqual(ai_switch.choose(self.data, "x1", allow_paid=True)["needs"], "cloud")

    def test_no_ai_and_back(self):
        self.assertTrue(ai_switch.choose(self.data, "none")["ok"])
        self.assertEqual(ai_switch.current(self.data)["choice"], "none")
        ai_switch._restore_level(self.data)
        self.assertNotEqual(ai_switch.current(self.data)["choice"], "none")


if __name__ == "__main__":
    unittest.main()
