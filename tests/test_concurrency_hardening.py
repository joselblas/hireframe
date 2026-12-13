import concurrent.futures
import csv
import json
import subprocess
import sys
import tempfile
import unittest
import urllib.error
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

import hfcore  # noqa: E402
import profile_store  # noqa: E402
import tracker_cli  # noqa: E402


LEGACY_16_COLS = [
    "date_found", "company", "role", "source", "score", "gate_result", "status",
    "date_applied", "date_outcome", "outcome", "notes", "domain", "skill",
    "level", "evidence", "terms",
]


class ConcurrencyHardeningTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.data = Path(self.tmp.name) / "ws"
        self.data.mkdir(parents=True, exist_ok=True)
        self.tracker = self.data / "tracker.csv"

    def tearDown(self):
        self.tmp.cleanup()

    def _write_legacy_tracker(self, rows):
        with open(self.tracker, "w", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=LEGACY_16_COLS, lineterminator="\n")
            w.writeheader()
            for r in rows:
                w.writerow({c: r.get(c, "") for c in LEGACY_16_COLS})

    def _start_server(self, port):
        proc = subprocess.Popen(
            [sys.executable, str(REPO / "scripts" / "serve.py"), "--no-open", "--ready-json", "--data", str(self.data), "--port", str(port)],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        line = proc.stdout.readline().strip()
        if line.startswith("HIREFRAME_READY "):
            line = line[len("HIREFRAME_READY "):]
        ready = json.loads(line)
        return proc, ready["port"], ready["url"].split("token=")[1]

    def _stop_server(self, proc):
        proc.terminate()
        try:
            proc.wait(timeout=5)
        except Exception:
            proc.kill()

    def test_1_two_processes_concurrent_cli_adds_preserve_both(self):
        self._write_legacy_tracker([{"date_found": "2026-12-01", "company": "SeedCo", "role": "PM", "status": "applied"}])
        cmd1 = [sys.executable, str(REPO / "scripts" / "tracker_cli.py"), "add", "--data", str(self.data), "--company", "ProcOne", "--role", "Designer"]
        cmd2 = [sys.executable, str(REPO / "scripts" / "tracker_cli.py"), "add", "--data", str(self.data), "--company", "ProcTwo", "--role", "Engineer"]
        p1 = subprocess.Popen(cmd1, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        p2 = subprocess.Popen(cmd2, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        o1, _ = p1.communicate(timeout=10)
        o2, _ = p2.communicate(timeout=10)
        self.assertEqual(p1.returncode, 0, o1)
        self.assertEqual(p2.returncode, 0, o2)
        rows = hfcore.read_csv(self.tracker)
        companies = {r["company"] for r in rows}
        self.assertEqual(companies, {"SeedCo", "ProcOne", "ProcTwo"})

    def test_2_two_writers_same_initial_fingerprint_only_one_succeeds(self):
        self._write_legacy_tracker([{"date_found": "2026-12-01", "company": "Acme", "role": "PM", "status": "new"}])
        proc, port, tok = self._start_server(18940)
        try:
            url = f"http://127.0.0.1:{port}/api/file/tracker.csv"

            def get_tr():
                req = urllib.request.Request(url, headers={"X-Hireframe-Token": tok})
                with urllib.request.urlopen(req, timeout=5) as r:
                    return r.headers.get("X-File-Fingerprint"), r.read()

            def put_tr(body, fp):
                req = urllib.request.Request(
                    url, data=body, method="PUT",
                    headers={"X-Hireframe-Token": tok, "X-Expected-Fingerprint": fp, "Content-Type": "text/plain"},
                )
                try:
                    with urllib.request.urlopen(req, timeout=5) as r:
                        return r.status
                except urllib.error.HTTPError as e:
                    return e.code

            for trial in range(10):
                fp, body = get_tr()
                with concurrent.futures.ThreadPoolExecutor(max_workers=2) as ex:
                    f1 = ex.submit(put_tr, body + f"2026-12-13,RaceA{trial},R,t,4,pass,saved,,,,,,,,,\n".encode(), fp)
                    f2 = ex.submit(put_tr, body + f"2026-12-13,RaceB{trial},R,t,4,pass,saved,,,,,,,,,\n".encode(), fp)
                    statuses = sorted([f1.result(), f2.result()])
                self.assertEqual(statuses, [200, 409], f"Trial {trial} lost update: {statuses}")
        finally:
            self._stop_server(proc)

    def test_3_cli_writer_and_http_writer_competing(self):
        self._write_legacy_tracker([{"date_found": "2026-12-01", "company": "Acme", "role": "PM", "status": "new"}])
        proc, port, tok = self._start_server(18941)
        try:
            url = f"http://127.0.0.1:{port}/api/file/tracker.csv"
            req = urllib.request.Request(url, headers={"X-Hireframe-Token": tok})
            with urllib.request.urlopen(req, timeout=5) as r:
                fp_http = r.headers.get("X-File-Fingerprint")
                body_http = r.read()

            # Direct CLI writer updates tracker
            res = subprocess.run(
                [sys.executable, str(REPO / "scripts" / "tracker_cli.py"), "add", "--data", str(self.data), "--company", "CliCo", "--role", "PM"],
                capture_output=True, text=True, timeout=10,
            )
            self.assertEqual(res.returncode, 0, res.stdout + res.stderr)

            # Stale HTTP PUT must return 409 and preserve CliCo
            put_req = urllib.request.Request(
                url, data=body_http + b"2026-12-13,HttpCo,PM,t,4,pass,saved,,,,,,,,,\n",
                method="PUT", headers={"X-Hireframe-Token": tok, "X-Expected-Fingerprint": fp_http, "Content-Type": "text/plain"},
            )
            with self.assertRaises(urllib.error.HTTPError) as ctx:
                urllib.request.urlopen(put_req, timeout=5)
            self.assertEqual(ctx.exception.code, 409)
            raw = self.tracker.read_text(encoding="utf-8")
            self.assertIn("CliCo", raw)
            self.assertNotIn("HttpCo", raw)
        finally:
            self._stop_server(proc)

    def test_4_stale_fingerprint_cli_rejected(self):
        self._write_legacy_tracker([{"date_found": "2026-12-01", "company": "Acme", "role": "PM", "status": "new"}])
        fp0 = hfcore.file_fingerprint(self.tracker)
        r1 = subprocess.run(
            [sys.executable, str(REPO / "scripts" / "tracker_cli.py"), "update", "--data", str(self.data), "--company", "Acme", "--role", "PM", "--status", "applied", "--expected-fingerprint", fp0],
            capture_output=True, text=True,
        )
        self.assertEqual(r1.returncode, 0)
        r2 = subprocess.run(
            [sys.executable, str(REPO / "scripts" / "tracker_cli.py"), "update", "--data", str(self.data), "--company", "Acme", "--role", "PM", "--status", "closed", "--expected-fingerprint", fp0],
            capture_output=True, text=True,
        )
        self.assertEqual(r2.returncode, 2)
        self.assertEqual(hfcore.read_csv(self.tracker)[0]["status"], "applied")

    def test_5_profile_update_preserves_unrelated_fields(self):
        (self.data / "profile.yml").write_text("target_roles:\n  - Staff PM\nsearch_scope: europe\n", encoding="utf-8")
        (self.data / "career-context.md").write_text("## Basics\nName: Alex\n\n## Do not claim\n- Never claim PhD\n", encoding="utf-8")
        p0 = profile_store.load_profile(self.data)
        profile_store.save_profile(self.data, {"headline": "Principal PM", "expected_fingerprints": p0["fingerprints"]})
        yml = hfcore.load_yaml(self.data / "profile.yml")
        self.assertEqual(yml.get("search_scope"), "europe")
        self.assertEqual(yml.get("target_roles"), ["Staff PM"])
        self.assertIn("Never claim PhD", (self.data / "career-context.md").read_text(encoding="utf-8"))

    def test_6_concurrent_updates_different_files_no_deadlock(self):
        self._write_legacy_tracker([])
        s_path = self.data / "settings.json"
        s_path.write_text('{"philosophy": "auto"}\n', encoding="utf-8")
        with hfcore.locked_files([self.tracker, s_path]):
            hfcore.write_text_atomic(s_path, '{"philosophy": "stoic"}\n')
        self.assertIn("stoic", s_path.read_text(encoding="utf-8"))

    def test_7_exception_releases_lock_cleanly(self):
        with self.assertRaises(RuntimeError):
            with hfcore.locked_file(self.tracker):
                raise RuntimeError("boom")
        # Subsequent lock acquisition in another process must succeed immediately
        res = subprocess.run(
            [sys.executable, "-c", f"import sys; sys.path.insert(0, {str(REPO / 'scripts')!r}); import hfcore; \nwith hfcore.locked_file({str(self.tracker)!r}): print('OK')"],
            capture_output=True, text=True, timeout=5,
        )
        self.assertEqual(res.returncode, 0)
        self.assertIn("OK", res.stdout)

    def test_8_and_9_cli_ambiguous_match_and_legacy_16_columns_intact(self):
        self._write_legacy_tracker([
            {"date_found": "2026-12-01", "company": "DupCo", "role": "PM", "status": "new"},
            {"date_found": "2026-12-02", "company": "DupCo", "role": "PM", "status": "applied"},
        ])
        rc_ambig = tracker_cli.main(["update", "--data", str(self.data), "--company", "DupCo", "--role", "PM", "--status", "closed"])
        self.assertEqual(rc_ambig, 3)

        rc_ok = tracker_cli.main(["update", "--data", str(self.data), "--company", "DupCo", "--role", "PM", "--row-index", "1", "--status", "shortlisted"])
        self.assertEqual(rc_ok, 0)
        with open(self.tracker, newline="", encoding="utf-8") as f:
            head = next(csv.reader(f))
        self.assertEqual(head, LEGACY_16_COLS)

    def test_10_frontend_fingerprint_and_conflict_guards(self):
        app_js = (REPO / "app" / "app.js").read_text(encoding="utf-8")
        settings_js = (REPO / "app" / "settings.js").read_text(encoding="utf-8")
        onboarding_js = (REPO / "app" / "onboarding.js").read_text(encoding="utf-8")
        self.assertNotIn('method: "HEAD" }).then(recordFp)', app_js)
        self.assertIn("expected_fingerprints", settings_js)
        self.assertIn("ConflictError", settings_js)
        self.assertIn("expected_fingerprints", onboarding_js)
        self.assertIn("ConflictError", onboarding_js)


if __name__ == "__main__":
    unittest.main()
