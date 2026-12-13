import json
import os
import stat
import sys
import tempfile
import threading
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

import cli_agent_runner  # noqa: E402


class CliAgentRunnerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def _make_fake_exe(self, name, body):
        p = self.root / name
        p.write_text("#!/usr/bin/env python3\n" + body, encoding="utf-8")
        p.chmod(p.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        return str(p)

    def test_1_successful_execution_and_restricted_flags(self):
        exe = self._make_fake_exe(
            "fake_claude",
            "import json, os, sys\n"
            "prompt = sys.stdin.read()\n"
            "print(json.dumps({'argv': sys.argv[1:], 'prompt': prompt, 'cwd': os.getcwd()}))\n",
        )
        res = cli_agent_runner.run_agent_prompt("claude", "Analyze this role", config={"executable": exe})
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["exit_code"], 0)
        self.assertEqual(res["usage_source"], "unavailable")
        self.assertEqual(res["error_code"], "")
        payload = json.loads(res["output"])
        self.assertEqual(payload["prompt"], "Analyze this role")
        argv = payload["argv"]
        self.assertIn("--print", argv)
        self.assertIn("--tools", argv)
        self.assertEqual(argv[argv.index("--tools") + 1], "")
        self.assertIn("--strict-mcp-config", argv)
        self.assertIn("--disable-slash-commands", argv)
        self.assertIn("--permission-prompts", argv)
        self.assertNotIn("acceptEdits", argv)
        self.assertNotIn("auto_edit", argv)
        self.assertNotIn("--yes-always", argv)

    def test_2_missing_executable(self):
        res = cli_agent_runner.run_agent_prompt("claude", "Hello", config={"executable": str(self.root / "nonexistent")})
        self.assertFalse(res["ok"])
        self.assertEqual(res["error_code"], "executable_unavailable")

    def test_3_unsupported_agents_fail_closed(self):
        for agent_id in ("gemini", "gemini_cli", "aider", "codex", "opencode", "goose", "unknown_agent"):
            res = cli_agent_runner.run_agent_prompt(agent_id, "Hello")
            self.assertFalse(res["ok"], agent_id)
            self.assertEqual(res["error_code"], "unsupported_agent", agent_id)

    def test_4_invalid_execution_mode(self):
        res = cli_agent_runner.run_agent_prompt("claude", "Hello", mode="edit_files")
        self.assertFalse(res["ok"])
        self.assertEqual(res["error_code"], "unsupported_mode")

    def test_5_nonzero_exit_and_stderr_separation(self):
        exe = self._make_fake_exe(
            "fake_fail",
            "import sys\n"
            "sys.stdout.write('partial out')\n"
            "sys.stderr.write('auth failed on line 2\\n')\n"
            "sys.exit(42)\n",
        )
        res = cli_agent_runner.run_agent_prompt("claude", "Hello", config={"executable": exe})
        self.assertFalse(res["ok"])
        self.assertEqual(res["error_code"], "nonzero_exit")
        self.assertEqual(res["exit_code"], 42)
        self.assertIn("partial out", res["output"])
        self.assertIn("auth failed", res["stderr"])

    def test_6_empty_output(self):
        exe = self._make_fake_exe("fake_empty", "import sys\nsys.stdout.write('   \\n')\n")
        res = cli_agent_runner.run_agent_prompt("claude", "Hello", config={"executable": exe})
        self.assertFalse(res["ok"])
        self.assertEqual(res["error_code"], "empty_output")

    def test_7_malformed_configuration(self):
        self.assertEqual(cli_agent_runner.run_agent_prompt("claude", "")["error_code"], "invalid_config")
        self.assertEqual(cli_agent_runner.run_agent_prompt("claude", "hi", timeout=-1)["error_code"], "invalid_config")
        self.assertEqual(cli_agent_runner.run_agent_prompt("claude", "hi", config="bad")["error_code"], "invalid_config")
        self.assertEqual(cli_agent_runner.run_agent_prompt("claude", "hi", config={"max_output_bytes": 0})["error_code"], "invalid_config")

    def test_8_timeout_terminates_process(self):
        exe = self._make_fake_exe("fake_sleep", "import time\ntime.sleep(10)\n")
        res = cli_agent_runner.run_agent_prompt("claude", "Hello", timeout=0.25, config={"executable": exe})
        self.assertFalse(res["ok"])
        self.assertEqual(res["error_code"], "timeout")

    def test_9_cancellation_terminates_process(self):
        exe = self._make_fake_exe("fake_cancel", "import time\ntime.sleep(10)\n")
        ev = threading.Event()
        threading.Timer(0.15, ev.set).start()
        res = cli_agent_runner.run_agent_prompt("claude", "Hello", timeout=10, cancel_event=ev, config={"executable": exe})
        self.assertFalse(res["ok"])
        self.assertEqual(res["error_code"], "cancelled")

    def test_10_output_size_limit(self):
        exe = self._make_fake_exe("fake_big", "import sys\nsys.stdout.write('A' * 4096)\n")
        res = cli_agent_runner.run_agent_prompt("claude", "Hello", config={"executable": exe, "max_output_bytes": 128})
        self.assertTrue(res["ok"])
        self.assertTrue(res["truncated"])
        self.assertLessEqual(len(res["output"].encode("utf-8")), 128)

    def test_11_environment_sanitization(self):
        exe = self._make_fake_exe("fake_env", "import json, os\nprint(json.dumps(sorted(os.environ.keys())))\n")
        orig = {k: os.environ.get(k) for k in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GEMINI_API_KEY", "HIREFRAME_DATA")}
        try:
            os.environ["OPENAI_API_KEY"] = "sk-test-secret"
            os.environ["ANTHROPIC_API_KEY"] = "sk-ant-secret"
            os.environ["GEMINI_API_KEY"] = "AIza-secret"
            os.environ["HIREFRAME_DATA"] = "/tmp/secret-data"
            res = cli_agent_runner.run_agent_prompt("claude", "Hello", config={"executable": exe})
            self.assertTrue(res["ok"], res)
            keys = set(json.loads(res["output"]))
            for forbidden in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GEMINI_API_KEY", "HIREFRAME_DATA"):
                self.assertNotIn(forbidden, keys)
        finally:
            for k, v in orig.items():
                if v is None:
                    os.environ.pop(k, None)
                else:
                    os.environ[k] = v

    def test_12_temp_cwd_isolation_and_cleanup(self):
        exe = self._make_fake_exe(
            "fake_cwd",
            "import os\nfrom pathlib import Path\n"
            "Path('marker.txt').write_text('x')\n"
            "print(os.getcwd())\n",
        )
        res = cli_agent_runner.run_agent_prompt("claude", "Hello", config={"executable": exe})
        self.assertTrue(res["ok"], res)
        used_cwd = Path(res["output"].strip())
        self.assertNotEqual(used_cwd.resolve(), REPO.resolve())
        self.assertNotIn("hireframe-private", str(used_cwd))
        self.assertNotIn("hireframe-dev", str(used_cwd))
        self.assertFalse(used_cwd.exists())


if __name__ == "__main__":
    unittest.main()
