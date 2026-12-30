"""Browser application preparation, end to end, against local mock pages and synthetic data.

Real headless Chromium through the real worker (skipped if the Playwright runtime is not
installed). No external site, no real account, no real application. The mock server counts
form POSTs, so "never submits" is checked at the server, not just in our own logic.

Covers: field mapping, CV attachment, left-blank-and-explained fields, login/CAPTCHA/no-form
handoffs, the submit block, and the human review gate."""
import http.server
import json
import os
import sys
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
os.environ.setdefault("HIREFRAME_NO_SYSTEM_BANNER", "1")  # tests never raise a real system banner
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

import automation  # noqa: E402
import browser_runtime  # noqa: E402
import daily_engine  # noqa: E402
import form_mapper  # noqa: E402
import hfcore  # noqa: E402
import review_queue  # noqa: E402
from test_daily_engine import CAND, _seed  # noqa: E402

APPLY = """<html><head><title>Apply - Acme</title></head><body><h1>Apply to Acme</h1>
<form action="/submit" method="post">
<label for="fn">Full name</label><input id="fn" name="full_name" required>
<label for="em">Email</label><input id="em" name="email" type="email" required>
<label for="li">LinkedIn profile</label><input id="li" name="linkedin" type="url">
<label for="ph">Phone number</label><input id="ph" name="phone" type="tel" required>
<label for="cv">Resume / CV</label><input id="cv" name="resume" type="file">
<label for="sal">Salary expectation</label><input id="sal" name="salary" required>
<label for="why">Why do you want to join Acme?</label><textarea id="why" name="why" required></textarea>
<label for="co">Current company</label><input id="co" name="current_company">
<label><input type="checkbox" name="consent" required> I agree to the terms and the privacy policy</label>
<button type="submit" id="send">Submit application</button>
</form></body></html>"""
LOGIN = '<html><head><title>Sign in</title></head><body><p>Sign in to continue</p><form><input type="email" name="u"><input type="password" name="p"></form></body></html>'
CAPTCHA = '<html><head><title>Check</title></head><body><form><input name="x"><div class="g-recaptcha" data-sitekey="k"></div></form></body></html>'
NOFORM = '<html><head><title>Job</title></head><body><h1>Designer</h1><p>Email us to apply.</p></body></html>'
AGGREGATOR = ('<html><head><title>Job Board</title></head><body><h1>Designer</h1>'
              '<form><input type="email" name="newsletter_email" placeholder="Email address"><button type="submit">Subscribe</button></form>'
              '<a href="/posting">Apply</a></body></html>')
POSTING = '<html><head><title>ATS Posting</title></head><body><h1>Designer</h1><a href="/apply">Apply Now</a></body></html>'


class _Mock:
    def __init__(self):
        outer = self
        self.posts = []

        class H(http.server.BaseHTTPRequestHandler):
            def do_GET(self):
                page = {"/apply": APPLY, "/login": LOGIN, "/captcha": CAPTCHA, "/noform": NOFORM, "/aggregator": AGGREGATOR, "/posting": POSTING}.get(self.path.split("?")[0], NOFORM)
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                self.wfile.write(page.encode())

            def do_POST(self):
                outer.posts.append(self.path)
                self.send_response(200)
                self.end_headers()

            def log_message(self, *a):
                pass

        self.srv = http.server.HTTPServer(("127.0.0.1", 0), H)
        self.port = self.srv.server_port
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def url(self, path):
        return "http://127.0.0.1:%d%s" % (self.port, path)

    def close(self):
        self.srv.shutdown()


def _master_docx(path):
    xml = ('<?xml version="1.0"?><w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body>'
           "<w:p><w:r><w:t>Test User - {{HEADLINE}} for {{COMPANY}} ({{TARGET_ROLE}})</w:t></w:r></w:p></w:body></w:document>")
    with zipfile.ZipFile(path, "w", zipfile.ZIP_DEFLATED) as z:
        z.writestr("[Content_Types].xml", '<?xml version="1.0"?><Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types"/>')
        z.writestr("word/document.xml", xml)


PROFILE_FACTS = ("# Basics\nName: Test User\nEmail: test@example.com\nLocation: Madrid, Spain\n"
                 "LinkedIn: https://linkedin.com/in/test-user\n\n# Skills\nProduct Design, Figma, design systems\n")


class FormMapperTests(unittest.TestCase):
    PROF = {"name": "Test User", "email": "test@example.com", "location": "Madrid, Spain", "linkedin": "https://linkedin.com/in/t",
            "portfolio": "https://t.example"}

    def m(self, **f):
        base = {"selector": "#x", "type": "text", "name": "", "label": "", "placeholder": "", "required": False}
        base.update(f)
        return form_mapper.map_field(base, self.PROF, cv_path="cv/x.docx")

    def test_exact_matches_fill_from_profile(self):
        self.assertEqual(self.m(label="Full name")["value"], "Test User")
        self.assertEqual(self.m(type="email", label="Your contact")["value"], "test@example.com")
        self.assertEqual(self.m(label="LinkedIn profile", type="url")["source"], "profile.linkedin")
        self.assertEqual(self.m(label="City")["value"], "Madrid, Spain")

    def test_company_name_is_not_the_persons_name(self):
        r = self.m(label="Current company name", name="company_name", required=True)
        self.assertEqual(r["action"], "skip")

    def test_split_name_only_when_unambiguous(self):
        self.assertEqual(self.m(label="First name")["value"], "Test")
        r = form_mapper.map_field({"selector": "#x", "type": "text", "label": "Last name", "required": True}, {"name": "Jose Luis Blas"})
        self.assertEqual(r["action"], "skip")
        self.assertIn("guess", r["reason"])

    def test_judgement_sensitive_and_choices_never_filled(self):
        for f in (dict(label="Salary expectation"), dict(label="Why do you want this job?"), dict(label="Cover letter", type="textarea"),
                  dict(label="I agree to the terms", type="checkbox"), dict(label="Gender", type="select"),
                  dict(label="Password", type="password"), dict(label="Do you need visa sponsorship?", type="radio")):
            self.assertEqual(self.m(**f)["action"], "skip", f)

    def test_missing_profile_value_is_left_blank_not_invented(self):
        r = form_mapper.map_field({"selector": "#p", "type": "tel", "label": "Phone", "required": True}, self.PROF)
        self.assertEqual((r["action"], r["kind"]), ("skip", "needs_you"))
        r = form_mapper.map_field({"selector": "#p", "type": "text", "label": "Portfolio"}, {"name": "A B"})
        self.assertEqual(r["kind"], "optional_blank")

    def test_submit_untouched_and_cv_upload(self):
        self.assertEqual(self.m(type="submit", is_submit=True, label="Apply")["kind"], "submit")
        self.assertEqual(self.m(type="file", label="Resume")["action"], "upload_cv")
        self.assertEqual(form_mapper.map_field({"selector": "#f", "type": "file", "label": "Resume"}, self.PROF)["action"], "skip")
        self.assertEqual(self.m(type="file", label="Cover letter")["action"], "skip")


@unittest.skipUnless(browser_runtime.detect_runtime(force=True).get("available"), "Playwright runtime not installed")
class BrowserPreparationTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.data = self.root / "ws"
        self.data.mkdir()
        _seed(self.data)
        (self.data / "career-context.md").write_text(PROFILE_FACTS, encoding="utf-8")
        _master_docx(self.data / "cv" / "master-cv.docx")
        automation.save_automation(self.data, {"permissions": {"fill_application_forms": "automatic", "generate_cv_drafts": "automatic"}})
        self.mock = _Mock()
        self._env = {k: os.environ.get(k) for k in ("HIREFRAME_DATA", "HIREFRAME_ASSUME_ONLINE")}
        os.environ["HIREFRAME_DATA"] = str(self.data)
        self.cfg_orig = hfcore.CONFIG
        (self.root / "config").write_text("DATA_DIR=%s\nPRIVACY=local-only\nLANG=en\nMODEL_PROVIDER=none\nAGENT=none\n" % self.data)
        hfcore.CONFIG = self.root / "config"

    def tearDown(self):
        browser_runtime.BROWSER.stop_all()
        self.mock.close()
        hfcore.CONFIG = self.cfg_orig
        for k, v in self._env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self.tmp.cleanup()

    def job(self, path, company="Acme", role="Product Designer"):
        return dict(CAND, company=company, role=role, url=self.mock.url(path))

    def run_engine(self, jobs):
        return daily_engine.run_daily(self.data, trigger="test", mock_candidates=jobs, options={"prepare_forms": True, "headless": True})

    def test_prepares_form_attaches_cv_and_never_submits(self):
        run = self.run_engine([self.job("/apply")])
        self.assertEqual(run["status"], "completed", run.get("error"))
        form = run["artifacts"]["prepared_forms"][0]
        self.assertEqual(form["status"], "ready_for_user_review")
        filled = {f["field"]: f["source"] for f in form["filled"]}
        self.assertEqual(filled["Full name"], "profile.name")
        self.assertEqual(filled["Email"], "profile.email")
        self.assertEqual(filled["LinkedIn profile"], "profile.linkedin")
        self.assertEqual(filled["Resume / CV"], "generated CV")
        needs = {n["field"] for n in form["needs_you"]}
        for expected in ("Phone number", "Salary expectation", "Why do you want to join Acme?"):
            self.assertIn(expected, needs)
        self.assertTrue(any("terms" in n["field"].lower() or "agree" in n["field"].lower() for n in form["needs_you"]), form["needs_you"])
        self.assertIn("Current company", {b["field"] for b in form["left_blank"]})
        self.assertEqual(form["blocked_actions"], ["submit_application"])
        # What is really in the page: the person's tab holds exactly the filled values and nothing else.
        browser_runtime.BROWSER.switch_tab(self.data, form["tab_index"])
        page = browser_runtime.BROWSER.inspect(self.data, actor="user")["inspection"]
        vals = {f["name"]: f["value"] for fm in page["forms"] for f in fm["fields"]}
        self.assertEqual(vals["full_name"], "Test User")
        self.assertEqual(vals["email"], "test@example.com")
        self.assertTrue(vals["resume"].endswith(".docx"), vals["resume"])
        for blank in ("phone", "salary", "why", "current_company"):
            self.assertEqual(vals[blank], "", "%s must stay empty" % blank)
        # The server never received a submission.
        self.assertEqual(self.mock.posts, [])
        # The submit button is blocked even when asked directly.
        with self.assertRaises(browser_runtime.BrowserRuntimeError) as cm:
            browser_runtime.BROWSER.click(self.data, "#send", actor="milo", text="Submit application")
        self.assertEqual(cm.exception.error_code, "explicit_approval_required")
        self.assertEqual(self.mock.posts, [])

    def test_audit_trail_has_actions_but_no_values(self):
        run = self.run_engine([self.job("/apply")])
        log = (self.data / "activity.csv").read_text(encoding="utf-8")
        self.assertIn("browser fill", log)
        self.assertIn("browser new tab", log)
        self.assertNotIn("test@example.com", log, "field values must not be written to the activity log")
        form = run["artifacts"]["prepared_forms"][0]
        outcomes = {f["label"]: f["outcome"] for f in form["fields"]}
        self.assertEqual(outcomes["Email"], "filled")
        self.assertEqual(outcomes["Phone number"], "needs_you")
        self.assertTrue(all("reason" in f for f in form["fields"] if f["outcome"] != "filled"))

    def test_login_captcha_and_no_form_become_manual_handoffs(self):
        run = self.run_engine([self.job("/noform", "A", "One"), self.job("/login", "B", "Two"), self.job("/apply", "C", "Three")])
        forms = {f["company"]: f for f in run["artifacts"]["prepared_forms"]}
        self.assertEqual(forms["A"]["status"], "manual_handoff")
        self.assertIn("no application form", forms["A"]["handoff"])
        self.assertEqual(forms["B"]["status"], "manual_handoff")
        self.assertIn("Login", forms["B"]["handoff"])
        self.assertEqual(forms["B"]["filled"], [])
        # After a login wall the browser is the person's: later pages are not touched.
        self.assertEqual(forms["C"]["status"], "manual_handoff")
        self.assertIn("Not attempted", forms["C"]["handoff"])
        self.assertEqual(self.mock.posts, [])
        self.assertEqual(run["outcome"], "completed_with_warnings")
        self.assertTrue(any("manual handoff" in w for w in run["warnings"]))

    def test_captcha_is_not_bypassed(self):
        run = self.run_engine([self.job("/captcha")])
        f = run["artifacts"]["prepared_forms"][0]
        self.assertEqual(f["status"], "manual_handoff")
        self.assertIn("CAPTCHA", f["handoff"])
        self.assertEqual(f["filled"], [])

    def test_disabled_permission_means_nothing_is_opened(self):
        automation.save_automation(self.data, {"permissions": {"fill_application_forms": "disabled"}})
        run = self.run_engine([self.job("/apply")])
        self.assertEqual(run["artifacts"]["prepared_forms"], [])
        self.assertIn("Skipped", run["stages"]["form_preparation"]["summary"])

    def test_skips_newsletter_form_and_follows_two_hops_to_application_form(self):
        run = self.run_engine([self.job("/aggregator", "SafetyWing", "Product Designer")])
        self.assertEqual(run["status"], "completed", run.get("error"))
        form = run["artifacts"]["prepared_forms"][0]
        self.assertEqual(form["status"], "ready_for_user_review")
        self.assertIn(form["stage"], ("partially_filled", "filled"))
        self.assertTrue(form["final_url"].endswith("/apply"), form["final_url"])
        filled = {f["field"]: f["source"] for f in form["filled"]}
        self.assertEqual(filled["Full name"], "profile.name")
        self.assertEqual(filled["Email"], "profile.email")
        self.assertEqual(filled["Resume / CV"], "generated CV")
        self.assertEqual(self.mock.posts, [])

    # ---- human review ----
    def test_review_queue_requires_explicit_human_decision(self):
        run = self.run_engine([self.job("/apply")])
        self.assertEqual(run["artifacts"]["prepared_forms"][0]["status"], "ready_for_user_review")
        items = review_queue.list_items(self.data)
        self.assertEqual(len(items), 1)
        it = items[0]
        self.assertEqual(it["status"], "ready_for_review")
        self.assertEqual(daily_engine.summarize_run(run)["funnel"]["submitted"], 0)
        with self.assertRaises(review_queue.ApprovalRequired):
            review_queue.require_approved(self.data, it["id"])
        for actor, confirm in (("agent", True), ("milo", True), ("user", False), ("user", "yes")):
            with self.assertRaises(review_queue.ApprovalRequired):
                review_queue.decide(self.data, it["id"], "approve", actor=actor, confirm=confirm)
        self.assertEqual(review_queue.get(self.data, it["id"])["status"], "ready_for_review")
        # Cannot jump straight to submitted.
        with self.assertRaises(ValueError):
            review_queue.decide(self.data, it["id"], "mark_submitted", actor="user", confirm=True)
        review_queue.decide(self.data, it["id"], "approve", actor="user", confirm=True, note="looks right")
        self.assertEqual(review_queue.require_approved(self.data, it["id"])["status"], "approved")
        # Approval alone submits nothing and changes no tracker status.
        self.assertEqual(self.mock.posts, [])
        row = [r for r in hfcore.read_csv(self.data / "tracker.csv") if r["company"] == "Acme"][0]
        self.assertEqual(row["status"], "shortlisted")
        # Only the person's own "I submitted it" moves the tracker.
        review_queue.decide(self.data, it["id"], "mark_submitted", actor="user", confirm=True)
        row = [r for r in hfcore.read_csv(self.data / "tracker.csv") if r["company"] == "Acme"][0]
        self.assertEqual(row["status"], "applied")
        self.assertTrue(row["date_applied"])
        self.assertEqual([h["event"] for h in review_queue.get(self.data, it["id"])["history"]], ["prepared", "approve", "mark_submitted"])

    def test_rerun_does_not_reopen_a_decided_item(self):
        self.run_engine([self.job("/apply")])
        it = review_queue.list_items(self.data)[0]
        review_queue.decide(self.data, it["id"], "dismiss", actor="user", confirm=True)
        self.run_engine([self.job("/apply")])
        items = review_queue.list_items(self.data)
        self.assertEqual((len(items), items[0]["status"]), (1, "dismissed"))


if __name__ == "__main__":
    unittest.main()
