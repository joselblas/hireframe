"""Tests for chat packs (any chat by copy and paste) and job alert emails.
No network. Run: python3 -m unittest discover tests
"""
import mailbox
import shutil
import sys
import tempfile
import unittest
from email.message import EmailMessage
from email.utils import format_datetime
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))
import alerts  # noqa: E402
import chatpack  # noqa: E402
import hfcore  # noqa: E402

LI_ALERT = """Your job alert for Senior Product Designer in European Economic Area
Lead UX Designer IRC307741
GlobalLogic
Krakow

This company is actively hiring
View job: https://www.linkedin.com/comm/jobs/view/4487932248/?trackingId=x&refId=y

---------------------------------------------------------

Senior Product Designer (Brightflag)
Wolters Kluwer
Dublin
Easy Apply
View job: https://www.linkedin.com/comm/jobs/view/4480213954/?trackingId=z
"""


class Blocks(unittest.TestCase):
    def test_markers_with_markdown_and_fences(self):
        t = "Sure!\n**=== career-context.md ===**\n```markdown\n# Facts\n```\n=== profile.yml ===\ntarget_roles:\n  - Designer\n=== end ===\nBye"
        b = chatpack.parse_blocks(t)
        self.assertEqual(b["career-context.md"], "# Facts")
        self.assertIn("target_roles", b["profile.yml"])
        self.assertNotIn("Bye", b["profile.yml"])

    def test_problems_listed(self):
        p = chatpack.check_onboarding({"career-context.md": "x", "profile.yml": "work_mode: remote_only", "sources.csv": "a,b\n1,2"})
        self.assertTrue(any("target_roles" in x for x in p))
        self.assertTrue(any("header" in x for x in p))

    def test_source_from_url(self):
        self.assertEqual(chatpack.source_from_url("", "https://jobs.ashbyhq.com/toggl/123")["type"], "ashby")
        self.assertEqual(chatpack.source_from_url("", "https://job-boards.greenhouse.io/acme/jobs/1")["target"], "acme")
        self.assertEqual(chatpack.source_from_url("", "https://jobs.lever.co/acme")["type"], "lever")
        self.assertEqual(chatpack.source_from_url("", "https://example.com/feed/")["type"], "rss")
        self.assertEqual(chatpack.source_from_url("", "https://www.infojobs.net/ofertas")["enabled"], "manual")


class Saving(unittest.TestCase):
    def setUp(self):
        self.d = Path(tempfile.mkdtemp())
        (self.d / "career-context.md").write_text("# Facts\n- Lead UX at Univa Health. Led 3 designers.\n", encoding="utf-8")
        (self.d / "sources.csv").write_text("enabled,type,name,target,notes\nyes,ashby,Toggl,toggl,x\n", encoding="utf-8")
        (self.d / "tracker.csv").write_text("date_found,company,role,source,score,gate_result,status\n", encoding="utf-8")

    def tearDown(self):
        shutil.rmtree(self.d)

    def test_onboarding_backs_up_and_merges(self):
        r = chatpack.save_onboarding(self.d, {"career-context.md": "# New", "profile.yml": "target_roles:\n  - X",
                                             "sources.csv": "enabled,type,name,target,notes\nyes,ashby,Toggl,toggl,x\nyes,lever,Acme,acme,y"})
        self.assertEqual(r["sources_added"], 1)
        self.assertTrue(list(self.d.glob("career-context.before-chat-*.md")))
        self.assertIn("date_found", (self.d / "tracker.csv").read_text())  # tracker untouched

    def test_job_factcheck_flags_invented_number(self):
        job = {"company": "Acme Co", "role": "Designer", "url": "https://x"}
        r = chatpack.save_job(self.d, job, {"headline": "Lead UX", "summary": "Led 9 designers at Univa Health.", "hooks": "none", "answers.md": "ok"})
        self.assertFalse(r["factcheck_ok"])
        self.assertTrue((self.d / r["cv"]).exists())


class Alerts(unittest.TestCase):
    def test_linkedin_plain_text(self):
        jobs = alerts.parse_linkedin(LI_ALERT)
        self.assertEqual(len(jobs), 2)
        self.assertEqual(jobs[0]["company"], "GlobalLogic")
        self.assertEqual(jobs[0]["role"], "Lead UX Designer IRC307741")
        self.assertEqual(jobs[1]["location"], "Dublin")
        self.assertEqual(jobs[0]["url"], "https://www.linkedin.com/jobs/view/4487932248/")

    def test_read_from_mbox(self):
        d = Path(tempfile.mkdtemp())
        try:
            box = mailbox.mbox(str(d / "mbox"))
            m = EmailMessage()
            m["From"] = "LinkedIn Job Alerts <jobalerts-noreply@linkedin.com>"
            m["Subject"] = "New jobs"
            m["Date"] = format_datetime(datetime.now(timezone.utc))
            m.set_content(LI_ALERT)
            box.add(m)
            box.flush()
            jobs = alerts.read_alerts(str(d), days=3)
            self.assertEqual(len(jobs), 2)
            self.assertEqual(jobs[0]["source"], "LinkedIn alert")
        finally:
            shutil.rmtree(d)


if __name__ == "__main__":
    unittest.main()
