"""HTTP surface of provider setup, Free Starter and the usage estimate. Temp config only."""
import json
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

import free_starter  # noqa: E402
import providers  # noqa: E402
import usage  # noqa: E402

from provider_test_base import Base, rec  # noqa: E402
import json
import threading
import urllib.request
import urllib.error
import serve  # noqa: E402


class HttpTests(Base):
    def setUp(self):
        super().setUp()
        self.write_reg([])
        port = serve.free_port(19010)
        serve.Handler.data_dir = self.data
        serve.Handler.token = "tok-p"
        serve.Handler.port = port
        self.httpd = serve._HireframeHTTPServer(("127.0.0.1", port), serve.Handler)
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()
        self.base = "http://127.0.0.1:%d/api/" % port

    def tearDown(self):
        self.httpd.shutdown()
        self.httpd.server_close()
        super().tearDown()

    def call(self, path, body=None):
        req = urllib.request.Request(self.base + path, data=None if body is None else json.dumps(body).encode(),
                                     headers={"X-Hireframe-Token": "tok-p", "Content-Type": "application/json"}, method="POST" if body is not None else "GET")
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                return r.status, json.loads(r.read().decode())
        except urllib.error.HTTPError as e:
            return e.code, json.loads(e.read().decode() or "{}")

    def test_catalogue_plan_and_estimate_endpoints(self):
        code, cat = self.call("provider-setup/catalog")
        self.assertEqual(code, 200)
        self.assertIn("codex", [p["id"] for p in cat["providers"]])
        self.assertIn("os", cat["environment"])
        code, pl = self.call("free-starter/plan", {"profile": "free_starter"})
        self.assertEqual(code, 200)
        self.assertEqual(pl["label"], "Free Starter")
        code, est = self.call("usage/plan")
        self.assertEqual(code, 200)
        self.assertIn("scenario", est)

    def test_install_and_apply_refuse_without_consent(self):
        code, r = self.call("provider-setup/install", {"provider": "codex"})
        self.assertEqual(code, 400)
        code, r = self.call("free-starter/apply", {"profile": "free_starter"})
        self.assertEqual(code, 400)
        code, r = self.call("provider-setup/install", {"provider": "nope", "consent": True})
        self.assertEqual(code, 404)


if __name__ == "__main__":
    unittest.main()
