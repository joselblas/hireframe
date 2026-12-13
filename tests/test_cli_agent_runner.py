import json
import os
import stat
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest import mock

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
        res = cli_agent_runner.run_agent_prompt("claude", "Analyze this role", _executable_override=exe)
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["exit_code"], 0)
        self.assertEqual(res["usage_source"], "unavailable")
        self.assertEqual(res["error_code"], "")
        payload = json.loads(res["output"])
        self.assertEqual(payload["prompt"], "Analyze this role")
        argv = payload["argv"]
        for req_flag in ("--print", "--bare", "--no-session-persistence", "--tools", "--strict-mcp-config", "--disable-slash-commands", "--permission-prompts"):
            self.assertIn(req_flag, argv)
        self.assertEqual(argv[argv.index("--tools") + 1], "")
        self.assertEqual(argv[argv.index("--permission-prompts") + 1], "none")
        self.assertNotIn("acceptEdits", argv)
        self.assertNotIn("auto_edit", argv)
        self.assertNotIn("--yes-always", argv)

    def test_2_missing_executable(self):
        res = cli_agent_runner.run_agent_prompt("claude", "Hello", _executable_override=str(self.root / "nonexistent"))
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
        res = cli_agent_runner.run_agent_prompt("claude", "Hello", _executable_override=exe)
        self.assertFalse(res["ok"])
        self.assertEqual(res["error_code"], "nonzero_exit")
        self.assertEqual(res["exit_code"], 42)
        self.assertIn("partial out", res["output"])
        self.assertIn("auth failed", res["stderr"])

    def test_6_empty_output(self):
        exe = self._make_fake_exe("fake_empty", "import sys\nsys.stdout.write('   \\n')\n")
        res = cli_agent_runner.run_agent_prompt("claude", "Hello", _executable_override=exe)
        self.assertFalse(res["ok"])
        self.assertEqual(res["error_code"], "empty_output")

    def test_7_malformed_configuration_and_numeric_bounds(self):
        self.assertEqual(cli_agent_runner.run_agent_prompt("claude", "")["error_code"], "invalid_config")
        self.assertEqual(cli_agent_runner.run_agent_prompt("claude", "hi", config="bad")["error_code"], "invalid_config")
        self.assertEqual(cli_agent_runner.run_agent_prompt("claude", "hi", config={"executable": "/bin/sh"})["error_code"], "invalid_config")
        self.assertEqual(cli_agent_runner.run_agent_prompt("claude", "X" * (cli_agent_runner.MAX_PROMPT_BYTES + 1))["error_code"], "invalid_config")
        for bad_t in (True, False, 0, -1, float("nan"), float("inf"), float("-inf"), cli_agent_runner.MAX_TIMEOUT_SEC + 1):
            self.assertEqual(cli_agent_runner.run_agent_prompt("claude", "hi", timeout=bad_t)["error_code"], "invalid_config", repr(bad_t))
        for bad_m in (True, False, 0, -5, cli_agent_runner.MAX_OUTPUT_BYTES_LIMIT + 1):
            self.assertEqual(cli_agent_runner.run_agent_prompt("claude", "hi", config={"max_output_bytes": bad_m})["error_code"], "invalid_config", repr(bad_m))

    def test_8_timeout_terminates_process(self):
        exe = self._make_fake_exe("fake_sleep", "import time\ntime.sleep(10)\n")
        res = cli_agent_runner.run_agent_prompt("claude", "Hello", timeout=0.25, _executable_override=exe)
        self.assertFalse(res["ok"])
        self.assertEqual(res["error_code"], "timeout")

    def test_9_cancellation_terminates_process(self):
        exe = self._make_fake_exe("fake_cancel", "import time\ntime.sleep(10)\n")
        ev = threading.Event()
        threading.Timer(0.15, ev.set).start()
        res = cli_agent_runner.run_agent_prompt("claude", "Hello", timeout=10, cancel_event=ev, _executable_override=exe)
        self.assertFalse(res["ok"])
        self.assertEqual(res["error_code"], "cancelled")

    def test_10_output_size_limit(self):
        exe = self._make_fake_exe("fake_big", "import sys\nsys.stdout.write('A' * 4096)\n")
        res = cli_agent_runner.run_agent_prompt("claude", "Hello", config={"max_output_bytes": 128}, _executable_override=exe)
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
            res = cli_agent_runner.run_agent_prompt("claude", "Hello", _executable_override=exe)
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
        res = cli_agent_runner.run_agent_prompt("claude", "Hello", _executable_override=exe)
        self.assertTrue(res["ok"], res)
        used_cwd = Path(res["output"].strip())
        self.assertNotEqual(used_cwd.resolve(), REPO.resolve())
        self.assertNotIn("hireframe-private", str(used_cwd))
        self.assertNotIn("hireframe-dev", str(used_cwd))
        self.assertFalse(used_cwd.exists())

    def test_13_large_stdin_concurrent_streams_and_broken_pipe(self):
        # 140 KiB prompt (> 64 KiB pipe buffer) + simultaneous stdout & stderr
        exe_echo = self._make_fake_exe(
            "fake_echo_big",
            "import sys\n"
            "sys.stderr.write('err-before\\n'); sys.stderr.flush()\n"
            "data = sys.stdin.read()\n"
            "sys.stdout.write('len=' + str(len(data)))\n",
        )
        big_prompt = "P" * 140000
        res = cli_agent_runner.run_agent_prompt("claude", big_prompt, timeout=5, _executable_override=exe_echo)
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["output"], "len=140000")
        self.assertIn("err-before", res["stderr"])

        # Child exits immediately without reading large stdin (broken pipe)
        exe_early = self._make_fake_exe("fake_early", "import sys\nprint('done')\n")
        res_early = cli_agent_runner.run_agent_prompt("claude", big_prompt, timeout=5, _executable_override=exe_early)
        self.assertTrue(res_early["ok"], res_early)
        self.assertEqual(res_early["output"], "done")

        # Child ignores stdin and sleeps -> timeout & cancel must not block on stdin
        exe_block = self._make_fake_exe("fake_block_stdin", "import time\ntime.sleep(10)\n")
        res_to = cli_agent_runner.run_agent_prompt("claude", big_prompt, timeout=0.25, _executable_override=exe_block)
        self.assertEqual(res_to["error_code"], "timeout")

        ev = threading.Event()
        threading.Timer(0.15, ev.set).start()
        res_ca = cli_agent_runner.run_agent_prompt("claude", big_prompt, timeout=10, cancel_event=ev, _executable_override=exe_block)
        self.assertEqual(res_ca["error_code"], "cancelled")

    def test_14_process_group_kills_grandchild_and_streaming_cancel(self):
        pid_file = self.root / "grandchild.pid"
        exe_tree = self._make_fake_exe(
            "fake_tree",
            f"import subprocess, sys, time\n"
            f"p = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(20)'])\n"
            f"open({str(pid_file)!r}, 'w').write(str(p.pid))\n"
            f"while True:\n"
            f"    sys.stdout.write('tick\\n'); sys.stdout.flush()\n"
            f"    sys.stderr.write('etick\\n'); sys.stderr.flush()\n"
            f"    time.sleep(0.05)\n",
        )
        ev = threading.Event()
        threading.Timer(0.25, ev.set).start()
        try:
            res = cli_agent_runner.run_agent_prompt("claude", "Hello", timeout=10, cancel_event=ev, _executable_override=exe_tree)
            self.assertEqual(res["error_code"], "cancelled")
            if pid_file.exists():
                gc_pid = int(pid_file.read_text().strip())
                time.sleep(0.1)
                with self.assertRaises(ProcessLookupError):
                    os.kill(gc_pid, 0)
        finally:
            if pid_file.exists():
                try:
                    os.kill(int(pid_file.read_text().strip()), 9)
                except OSError:
                    pass

    def test_15_temp_cwd_cleaned_up_on_popen_exception(self):
        exe = self._make_fake_exe("fake_ok", "print('ok')\n")
        created_cwds = []
        orig_td = tempfile.TemporaryDirectory

        class SpyTD(orig_td):
            def __enter__(self):
                d = super().__enter__()
                created_cwds.append(Path(d))
                return d

        with mock.patch("cli_agent_runner.tempfile.TemporaryDirectory", SpyTD), \
             mock.patch("cli_agent_runner.subprocess.Popen", side_effect=OSError("launch failed")):
            res = cli_agent_runner.run_agent_prompt("claude", "Hello", _executable_override=exe)
        self.assertEqual(res["error_code"], "executable_unavailable")
        self.assertEqual(len(created_cwds), 1)
        self.assertFalse(created_cwds[0].exists())


if __name__ == "__main__":
    unittest.main()
