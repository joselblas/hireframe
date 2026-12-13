import json
import os
import subprocess
import sys
import tempfile
import unittest
import urllib.request
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

import automation  # noqa: E402
import hfcore  # noqa: E402
import profile_store  # noqa: E402
import providers  # noqa: E402
import secrets_store  # noqa: E402
import workspace_state  # noqa: E402


class ConfigOwnershipTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.orig_cfg_dir = hfcore.CONFIG_DIR
        self.orig_cfg = hfcore.CONFIG
        hfcore.CONFIG_DIR = self.root / "config"
        hfcore.CONFIG = hfcore.CONFIG_DIR / "config"
        self.data = self.root / "ws"
        self.data.mkdir(parents=True, exist_ok=True)
        cfg = dict(hfcore.DEFAULTS)
        cfg["DATA_DIR"] = str(self.data)
        cfg["PHILOSOPHY"] = "auto"
        cfg["DAILY_TIME"] = "08:30"
        hfcore.write_config(cfg)

    def tearDown(self):
        hfcore.CONFIG_DIR = self.orig_cfg_dir
        hfcore.CONFIG = self.orig_cfg
        self.tmp.cleanup()

    def test_workspace_philosophy_overrides_global_in_state_and_status(self):
        (self.data / "settings.json").write_text(json.dumps({"philosophy": "ikigai", "avoid": []}), encoding="utf-8")
        ws = workspace_state.get_workspace_state(self.data)
        self.assertEqual(ws["philosophy"]["effective"], "ikigai")
        self.assertEqual(ws["philosophy"]["source"], "workspace")

        proc = subprocess.Popen(
            [sys.executable, str(REPO / "scripts" / "serve.py"), "--no-open", "--ready-json", "--data", str(self.data), "--port", "18945"],
            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        try:
            line = proc.stdout.readline().strip()
            if line.startswith("HIREFRAME_READY "):
                line = line[len("HIREFRAME_READY "):]
            ready = json.loads(line)
            port = ready["port"]
            tok = ready["url"].split("token=")[1]
            req = urllib.request.Request(f"http://127.0.0.1:{port}/api/system/status", headers={"X-Hireframe-Token": tok})
            with urllib.request.urlopen(req, timeout=5) as r:
                st = json.loads(r.read().decode("utf-8"))
            self.assertEqual(st["philosophy"], "ikigai")
            self.assertEqual(st["philosophy_source"], "workspace")
        finally:
            proc.terminate()
            try:
                proc.wait(timeout=5)
            except Exception:
                proc.kill()

    def test_missing_automation_inherits_global_without_persisting(self):
        auto = automation.load_automation(self.data)
        self.assertFalse(auto["explicitly_configured"])
        self.assertEqual(auto["schedule_time_source"], "inherited_global")
        self.assertEqual(auto["effective_daily_time"], "08:30")
        self.assertFalse((self.data / "automation.json").exists())

    def test_save_automation_preserves_locked_rules_and_does_not_overwrite_global_config(self):
        saved = automation.save_automation(self.data, {
            "level": 3,
            "constraints": {"daily_time": "09:15"},
            "permissions": {"submit_application": "automatic"},
        })
        self.assertTrue(saved["explicitly_configured"])
        self.assertEqual(saved["schedule_time_source"], "workspace")
        self.assertEqual(saved["effective_daily_time"], "09:15")
        for act in automation.LOCKED_APPROVAL_ACTIONS:
            self.assertEqual(saved["permissions"][act], "explicit_approval")
        self.assertEqual(hfcore.read_config()["DAILY_TIME"], "08:30")

    def test_profile_store_preserves_unknown_keys_and_enforces_fingerprints(self):
        (self.data / "profile.yml").write_text("target_roles:\n  - PM\nsearch_scope: europe\n", encoding="utf-8")
        (self.data / "career-context.md").write_text("## Basics\nName: Alex\n", encoding="utf-8")
        p0 = profile_store.load_profile(self.data)
        p1 = profile_store.save_profile(self.data, {"headline": "Lead PM", "name": "", "expected_fingerprints": p0["fingerprints"]})
        self.assertEqual(p1["name"], "Alex")
        self.assertEqual(hfcore.load_yaml(self.data / "profile.yml").get("search_scope"), "europe")

    def test_unrelated_automation_save_does_not_persist_inherited_daily_time(self):
        cfg = hfcore.read_config()
        cfg["DAILY_TIME"] = "07:45"
        hfcore.write_config(cfg)

        a0 = automation.load_automation(self.data)
        self.assertEqual(a0["schedule_time_source"], "inherited_global")
        self.assertEqual(a0["effective_daily_time"], "07:45")

        # Save unrelated field (paused=True)
        a1 = automation.save_automation(self.data, {"paused": True})
        raw = json.loads((self.data / "automation.json").read_text(encoding="utf-8"))
        self.assertNotIn("daily_time", raw.get("constraints", {}))
        self.assertEqual(a1["schedule_time_source"], "inherited_global")
        self.assertEqual(a1["effective_daily_time"], "07:45")
        self.assertEqual(a1["level"], 2)
        for act in automation.LOCKED_APPROVAL_ACTIONS:
            self.assertEqual(a1["permissions"][act], "explicit_approval")

        # Explicit daily_time save becomes workspace-owned and survives subsequent unrelated save
        a2 = automation.save_automation(self.data, {"constraints": {"daily_time": "09:15"}})
        self.assertEqual(a2["schedule_time_source"], "workspace")
        self.assertEqual(a2["effective_daily_time"], "09:15")

        a3 = automation.save_automation(self.data, {"paused": False})
        self.assertEqual(a3["schedule_time_source"], "workspace")
        self.assertEqual(a3["effective_daily_time"], "09:15")

    def test_concurrent_provider_registry_updates_and_secret_redaction(self):
        script_tpl = (
            "import sys; from pathlib import Path; "
            f"sys.path.insert(0, {str(REPO / 'scripts')!r}); "
            "import hfcore, providers; "
            f"hfcore.CONFIG_DIR = Path({str(hfcore.CONFIG_DIR)!r}); "
            "hfcore.CONFIG = hfcore.CONFIG_DIR / 'config'; "
            "providers.upsert_provider({'id': %r, 'template': %r, 'provider': %r, 'type': 'local', 'model': %r, 'enabled': True}, sync_config=False)"
        )
        p1 = subprocess.Popen([sys.executable, "-c", script_tpl % ("ollama-a", "ollama", "ollama", "qwen3:14b")], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        p2 = subprocess.Popen([sys.executable, "-c", script_tpl % ("lmstudio-b", "lmstudio", "lmstudio", "llama3:8b")], stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        _, e1 = p1.communicate(timeout=10)
        _, e2 = p2.communicate(timeout=10)
        self.assertEqual(p1.returncode, 0, e1)
        self.assertEqual(p2.returncode, 0, e2)

        reg = providers.load_registry()
        ids = {p["id"] for p in reg["providers"]}
        self.assertEqual(ids, {"ollama-a", "lmstudio-b"})
        # Legacy sync_config=False did not mutate MODEL_PROVIDER
        self.assertEqual(hfcore.read_config()["MODEL_PROVIDER"], "none")

        # Explicit sync_config=True updates legacy config
        providers.upsert_provider({"id": "openai-c", "template": "openai", "provider": "openai", "type": "api", "model": "gpt-4o-mini", "make_default": True, "enabled": True}, sync_config=True)
        self.assertEqual(hfcore.read_config()["MODEL_PROVIDER"], "openai")
        raw_reg = (hfcore.CONFIG_DIR / "providers.json").read_text(encoding="utf-8")
        self.assertNotIn("sk-", raw_reg)


if __name__ == "__main__":
    unittest.main()
