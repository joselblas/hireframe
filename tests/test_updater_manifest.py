import base64
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))
import build_updater_manifest as bum  # noqa: E402

V = "0.11.1"
ASSETS = [a for a, _ in bum.mapping(V)]


def fake_sig(asset):  # test fixture only, never published
    txt = f"untrusted comment: x\nkey\ntrusted comment: timestamp:1\tfile:{asset}\tversion:{V}\nsig\n"
    return base64.b64encode(txt.encode()).decode()


def setup(tmp, skip=()):
    d = Path(tmp)
    names = []
    for a in ASSETS:
        names.append(a)
        if a not in skip:
            (d / (a + ".sig")).write_text(fake_sig(a))
    (d / "assets.txt").write_text("\n".join(names))
    return d


def run_validator(manifest, assets):
    return subprocess.run(
        [sys.executable, str(REPO / "scripts/validate_updater_manifest.py"), str(manifest), "--version", V, "--assets", str(assets)],
        capture_output=True, text=True)


class ManifestTests(unittest.TestCase):
    def build(self, d):
        assets = set((d / "assets.txt").read_text().split("\n"))
        m = bum.build(d, assets, V, "o/r", "v" + V, "n")
        out = d / "latest.json"
        out.write_text(json.dumps(m))
        return m, out

    def test_all_required_platforms_and_validator_pass(self):
        with tempfile.TemporaryDirectory() as t:
            d = setup(t)
            m, out = self.build(d)
            p = m["platforms"]
            for k in ("darwin-aarch64-app", "darwin-aarch64", "windows-x86_64", "linux-x86_64"):
                self.assertIn(k, p)
            self.assertEqual(p["darwin-aarch64"], p["darwin-aarch64-app"])
            self.assertTrue(p["windows-x86_64"]["url"].endswith(f"Hireframe_{V}_x64-setup.exe"))
            r = run_validator(out, d / "assets.txt")
            self.assertEqual(r.returncode, 0, r.stderr)

    def test_missing_windows_signature_is_not_faked(self):
        with tempfile.TemporaryDirectory() as t:
            d = setup(t, skip=[f"Hireframe_{V}_x64-setup.exe"])
            m, out = self.build(d)
            self.assertNotIn("windows-x86_64", m["platforms"])
            r = run_validator(out, d / "assets.txt")
            self.assertEqual(r.returncode, 1)
            self.assertIn("windows-x86_64", r.stderr)

    def test_wrong_version_rejected(self):
        with tempfile.TemporaryDirectory() as t:
            d = setup(t)
            m, out = self.build(d)
            m["version"] = "0.11.0"
            out.write_text(json.dumps(m))
            self.assertEqual(run_validator(out, d / "assets.txt").returncode, 1)


if __name__ == "__main__":
    unittest.main()
