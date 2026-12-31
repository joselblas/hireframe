"""Tests for Phase 4 Mailbox discovery & extraction API."""
import json
import os
import sys
import tempfile
import threading
import unittest
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import serve


class MailboxApiTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name) / "data"
        self.data.mkdir(parents=True)
        (self.data / "tracker.csv").write_text(
            "date_found,company,role,source,url,score,gate_result,status,date_applied,outcome,date_outcome,notes\n"
            "2026-12-15,Acme,Staff Engineer,company-site,https://jobs.example.com/apply,8.5,pass,applied,2026-12-16,,,\n",
            encoding="utf-8",
        )
        self.token = "test-mailbox-tok"
        serve.Handler.data_dir = str(self.data)
        serve.Handler.token = self.token
        self.srv = serve._HireframeHTTPServer(("127.0.0.1", 0), serve.Handler)
        self.port = self.srv.server_address[1]
        serve.Handler.port = self.port
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def tearDown(self):
        self.srv.shutdown()
        self.srv.server_close()
        self.tmp.cleanup()

    def call(self, path, method="GET", body=None):
        req = urllib.request.Request(
            f"http://127.0.0.1:{self.port}/api/{path}",
            method=method,
            headers={
                "Origin": f"http://127.0.0.1:{self.port}",
                "X-Hireframe-Token": self.token,
                "Content-Type": "application/json",
            },
            data=json.dumps(body).encode("utf-8") if body is not None else None,
        )
        with urllib.request.urlopen(req, timeout=10) as r:
            return r.status, json.loads(r.read().decode("utf-8"))

    def test_unconfigured_mailbox_returns_guidance_without_pretending_to_scan(self):
        code, st = self.call("mailbox/status")
        self.assertEqual(code, 200)
        self.assertFalse(st["configured"])
        self.assertTrue(st["guidance"])

        code, scan = self.call("mailbox/scan", method="POST", body={})
        self.assertEqual(code, 200)
        self.assertFalse(scan["ok"])
        self.assertFalse(scan["configured"])
        self.assertEqual(scan["scanned"], 0)

    def test_scan_eml_extracts_interview_proposal_and_matches_company(self):
        inbox = self.data / "mail-inbox"
        inbox.mkdir()
        (inbox / "invite.eml").write_text(
            "From: Recruiter <recruiting@acme.com>\n"
            "Subject: Interview invitation - Staff Engineer at Acme\n"
            "Date: Mon, 21 Dec 2026 10:00:00 +0000\n"
            "\n"
            "Hi, we would like to invite you to an interview with our engineering team.\n",
            encoding="utf-8",
        )
        code, scan = self.call("mailbox/scan", method="POST", body={})
        self.assertEqual(code, 200)
        self.assertTrue(scan["ok"])
        self.assertTrue(scan["configured"])
        self.assertEqual(scan["scanned"], 1)
        self.assertEqual(len(scan["proposals"]), 1)
        self.assertEqual(scan["proposals"][0]["company"], "Acme")
        self.assertEqual(scan["proposals"][0]["outcome"], "interview")
        self.assertTrue((self.data / "proposals.csv").exists())

    def test_scan_apple_mail_mbox_bundle_and_nested_emlx(self):
        inbox = self.data / "mail-inbox"
        bundle = inbox / "INBOX.mbox"
        bundle.mkdir(parents=True)
        (bundle / "table_of_contents").write_bytes(b"toc")
        (bundle / "mbox").write_text(
            "From recruiting@acme.com Mon Dec 21 10:00:00 2026\n"
            "From: Recruiter <recruiting@acme.com>\n"
            "Subject: Interview invitation - Staff Engineer at Acme\n"
            "Date: Mon, 21 Dec 2026 10:00:00 +0000\n"
            "\n"
            "Hi, we would like to invite you to an interview with our engineering team.\n",
            encoding="utf-8",
        )
        code, st = self.call("mailbox/status")
        self.assertEqual(code, 200)
        self.assertTrue(st["configured"])
        self.assertEqual(st["file_count"], 1)

        code, scan = self.call("mailbox/scan", method="POST", body={})
        self.assertEqual(code, 200)
        self.assertTrue(scan["ok"])
        self.assertEqual(scan["scanned"], 1)
        self.assertEqual(len(scan["proposals"]), 1)
        self.assertEqual(scan["proposals"][0]["company"], "Acme")

    def test_scan_ignores_noise_gated_and_old_emails(self):
        (self.data / "tracker.csv").write_text(
            "date_found,company,role,source,score,gate_result,status,date_applied\n"
            "2026-12-10,Make,Staff Product Designer,rss,3.0,fail:onsite,gated,\n"
            "2026-12-20,Acme,Product Designer,rss,4.0,pass,applied,2026-12-20\n",
            encoding="utf-8",
        )
        inbox = self.data / "mail-inbox"
        inbox.mkdir(exist_ok=True)
        # 1. Drupal security newsletter (must be ignored)
        (inbox / "drupal.eml").write_text(
            "From: security-news@drupal.org\n"
            "Subject: [Security-news] Drupal core - Critical\n"
            "Date: Wed, 30 Dec 2026 10:00:00 +0000\n\n"
            "Please make sure to update your site.\n",
            encoding="utf-8",
        )
        # 2. Old rejection (>30 days, must be ignored)
        (inbox / "old.eml").write_text(
            "From: jobs@acme.com\n"
            "Subject: Update on your application\n"
            "Date: Sun, 01 Nov 2026 10:00:00 +0000\n\n"
            "We regret to inform you that we will not be moving forward.\n",
            encoding="utf-8",
        )
        # 3. Recent rejection for applied Acme (must be proposed once)
        (inbox / "acme_reject.eml").write_text(
            "From: jobs@acme.com\n"
            "Subject: Your application to Acme\n"
            "Date: Wed, 30 Dec 2026 11:00:00 +0000\n\n"
            "Unfortunately, we will not be moving forward with your application.\n",
            encoding="utf-8",
        )
        code, scan = self.call("mailbox/scan", method="POST", body={})
        self.assertEqual(code, 200)
        self.assertTrue(scan["ok"])
        self.assertEqual(len(scan["proposals"]), 1)
        self.assertEqual(scan["proposals"][0]["company"], "Acme")
        self.assertEqual(scan["proposals"][0]["outcome"], "rejected")


if __name__ == "__main__":
    unittest.main()
