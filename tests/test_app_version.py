import json
import os
import re
import sys
import unittest
from pathlib import Path
from unittest import mock

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import serve  # noqa: E402


class AppVersionTests(unittest.TestCase):
    def test_env_version_wins(self):
        for v in ("0.10.0", "0.11.0"):
            with mock.patch.dict(os.environ, {"HIREFRAME_APP_VERSION": v}):
                self.assertEqual(serve.app_version(), v)

    def test_fallback_is_tauri_conf(self):
        conf = json.loads((REPO / "desktop/src-tauri/tauri.conf.json").read_text())
        with mock.patch.dict(os.environ, {}, clear=False):
            os.environ.pop("HIREFRAME_APP_VERSION", None)
            self.assertEqual(serve.app_version(), conf["version"])

    def test_manifests_agree(self):
        conf = json.loads((REPO / "desktop/src-tauri/tauri.conf.json").read_text())["version"]
        pkg = json.loads((REPO / "desktop/package.json").read_text())["version"]
        cargo = re.search(r'^version\s*=\s*"([^"]+)"', (REPO / "desktop/src-tauri/Cargo.toml").read_text(), re.M).group(1)
        self.assertEqual({conf, pkg, cargo}, {conf})

    def test_no_hardcoded_versions_in_ui(self):
        pats = [r'version:\s*"\d+\.\d+\.\d+"', r'\|\|\s*"\d+\.\d+\.\d+"', r'"version":\s*"\d+\.\d+\.\d+"']
        for f in ("app/app.js", "app/settings.js", "scripts/serve.py"):
            text = (REPO / f).read_text()
            for p in pats:
                self.assertIsNone(re.search(p, text), f"{f} hardcodes a version ({p})")


if __name__ == "__main__":
    unittest.main()
