import io
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import automation
import providers


class _BrokenStdout(io.StringIO):
    def write(self, s):
        raise BrokenPipeError(32, "Broken pipe")


class SetupReliabilityTests(unittest.TestCase):
    def test_daily_scout_survives_broken_stdout_pipe(self):
        with tempfile.TemporaryDirectory() as td:
            data_dir = Path(td)
            (data_dir / "tracker.csv").write_text(
                "company,role,source,score,status,outcome,date_found,date_applied,date_outcome,gate_result,cv_version,portfolio_lead,notes,dream,dream_why\n"
            )
            (data_dir / "sources.csv").write_text("name,url,kind\n")
            (data_dir / "profile.yml").write_text("target_roles:\n  - Designer\n")
            mgr = automation.TaskManager()
            with mock.patch.object(sys, "stdout", _BrokenStdout()):
                with mock.patch("scout_feeds.run", return_value={"new": 0, "candidates": [], "scorer": "-"}):
                    res = mgr.start_task(data_dir, "daily_scout")
                    tid = res["id"] if isinstance(res, dict) else res
                    for _ in range(40):
                        tk = mgr.get_task(data_dir, tid)
                        if tk and tk["status"] != "running":
                            break
                        import time
                        time.sleep(0.05)
                    tk = mgr.get_task(data_dir, tid)
                    self.assertIsNotNone(tk)
                    self.assertEqual(tk["status"], "completed")

    def test_claude_cli_upsert_does_not_inherit_ollama_fields(self):
        with tempfile.TemporaryDirectory() as td:
            with mock.patch.dict(os.environ, {"HOME": td}):
                cfg_dir = Path(td) / ".config" / "hireframe"
                cfg_dir.mkdir(parents=True)
                p = providers.upsert_provider({"template": "claude", "enabled": True})
                self.assertEqual(p["type"], "cli_agent")
                self.assertEqual(p["provider"], "claude")
                self.assertFalse(p.get("url"))
                self.assertFalse(p.get("model"))


if __name__ == "__main__":
    unittest.main()
