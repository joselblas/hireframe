import json
import subprocess
import sys
import tempfile
import unittest
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
SERVE = REPO / "scripts" / "serve.py"


class ServeDesktopTests(unittest.TestCase):
    def test_ready_json_ensure_data_and_ping(self):
        with tempfile.TemporaryDirectory() as tmp:
            data_dir = Path(tmp) / "private-new"
            self.assertFalse(data_dir.exists())

            proc = subprocess.Popen(
                [
                    sys.executable,
                    str(SERVE),
                    "--no-open",
                    "--ready-json",
                    "--ensure-data",
                    "--data",
                    str(data_dir),
                    "--repo",
                    str(REPO),
                    "--port",
                    "18765",
                ],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
            )
            try:
                ready = None
                for _ in range(50):
                    line = proc.stdout.readline()
                    if not line:
                        break
                    if line.startswith("HIREFRAME_READY "):
                        ready = json.loads(line[len("HIREFRAME_READY "):].strip())
                        break

                self.assertIsNotNone(ready, "Expected HIREFRAME_READY line on stdout")
                self.assertTrue(data_dir.is_dir(), "Expected --ensure-data to create data directory")
                self.assertEqual(Path(ready["data"]).resolve(), data_dir.resolve())

                url = ready["url"]
                port = ready["port"]
                token = url.split("token=")[1]

                # Static app/index.html, design, and story should return 200
                for route in ("/app/", "/design/", "/design/es/", "/story/"):
                    with urllib.request.urlopen(f"http://127.0.0.1:{port}{route}", timeout=5) as resp:
                        self.assertEqual(resp.status, 200)

                # /api/ping with token should return 200
                req = urllib.request.Request(
                    f"http://127.0.0.1:{port}/api/ping",
                    headers={"X-Hireframe-Token": token},
                )
                with urllib.request.urlopen(req, timeout=5) as resp:
                    self.assertEqual(resp.status, 200)
                    payload = json.loads(resp.read().decode("utf-8"))
                    self.assertTrue(payload["ok"])
            finally:
                proc.terminate()
                proc.wait(timeout=5)


if __name__ == "__main__":
    unittest.main()
