"""OpenCode and Mistral Vibe text-only adapters, exercised with fake executables. No real provider is called."""
import json
import os
import stat
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

import cli_agent_runner as runner  # noqa: E402

FAKE = """#!{py}
import json, os, sys
rec = {{"argv": sys.argv[1:], "env": {{k: v for k, v in os.environ.items() if k.startswith("OPENCODE_")}}, "cwd": os.getcwd()}}
open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "log.json"), "w").write(json.dumps(rec))
if "--version" in sys.argv:
    print("{version}"); sys.exit(0)
{body}
"""


class AdapterTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.log = self.root / "log.json"

    def tearDown(self):
        self.tmp.cleanup()

    def exe(self, name, body, version="opencode v2.6.1"):
        p = self.root / name
        p.write_text(FAKE.format(py=sys.executable, version=version, body=body), encoding="utf-8")
        p.chmod(p.stat().st_mode | stat.S_IXUSR)
        return str(p)

    def run_agent(self, agent, exe, **kw):
        with mock.patch.object(runner, "_resolve_executable", return_value=exe):
            return runner.run_agent_prompt(agent, kw.pop("prompt", "Reply ok"), timeout=20, **kw)

    # ---- OpenCode
    OC_OK = '''
for ev in ({"type": "step_start", "part": {"type": "step-start"}},
           {"type": "retry", "attempt": 2, "error": {"type": "provider.rate-limit"}},
           {"type": "text", "part": {"type": "text", "text": "ok"}},
           {"type": "step_finish", "part": {"type": "step-finish", "reason": "stop", "cost": 0, "tokens": {"input": 700, "output": 5, "cache": {"read": 0, "write": 0}}}}):
    print(json.dumps(ev))
'''

    def test_opencode_runs_text_only_with_every_tool_denied_and_reports_measured_usage(self):
        res = self.run_agent("opencode", self.exe("opencode", self.OC_OK), model="lemonade/Qwen4")
        self.assertTrue(res["ok"], res)
        self.assertEqual(res["output"], "ok")
        self.assertEqual((res["usage"]["input_tokens"], res["usage"]["output_tokens"], res["usage"]["usage_source"]), (700, 5, "provider"))
        self.assertEqual(res["meta"]["retries"], 1)
        rec = json.loads(self.log.read_text())
        a = rec["argv"]
        self.assertEqual(a[:1], ["run"])
        for flag in ("--standalone", "--agent", "hireframe-text", "--format", "json", "-m", "lemonade/Qwen4"):
            self.assertIn(flag, a)
        cfg = json.loads(rec["env"]["OPENCODE_CONFIG_CONTENT"])
        self.assertEqual(cfg["agents"]["hireframe-text"]["permissions"], [{"action": "*", "resource": "*", "effect": "deny"}])
        self.assertEqual(rec["env"]["OPENCODE_DISABLE_PROJECT_CONFIG"], "1")
        self.assertIn("hf-agent-cwd-", rec["cwd"], "runs in a disposable empty folder")

    def test_opencode_result_is_discarded_if_a_tool_was_used(self):
        body = 'print(json.dumps({"type": "text", "part": {"type": "text", "text": "done"}})); print(json.dumps({"type": "tool_use", "part": {"type": "tool", "tool": "bash"}}))'
        res = self.run_agent("opencode", self.exe("opencode", body))
        self.assertFalse(res["ok"])
        self.assertEqual(res["error_code"], "tool_used")

    def test_opencode_busy_server_is_named_not_dumped_as_json(self):
        body = ('print(json.dumps({"type": "retry", "attempt": 2}))\n'
                'print(json.dumps({"type": "error", "error": {"type": "provider.rate-limit", "message": "Busy with another request", "status": 429}}))\nsys.exit(1)')
        res = self.run_agent("opencode", self.exe("opencode", body))
        self.assertEqual(res["error_code"], "remote_busy")
        self.assertIn("busy", res["error"].lower())
        self.assertNotIn('{"type"', res["error"])

    def test_opencode_rejected_credentials_are_an_auth_failure(self):
        body = 'print(json.dumps({"type": "error", "error": {"type": "provider.auth", "message": "bad key", "status": 401}}))\nsys.exit(1)'
        self.assertEqual(self.run_agent("opencode", self.exe("opencode", body))["error_code"], "auth_failed")

    def test_opencode_truncated_answer_is_not_a_success(self):
        body = 'print(json.dumps({"type": "text", "part": {"text": "1, 2, 3"}})); print(json.dumps({"type": "step_finish", "part": {"reason": "length", "tokens": {"input": 1, "output": 9}}}))'
        res = self.run_agent("opencode", self.exe("opencode", body))
        self.assertFalse(res["ok"])
        self.assertEqual(res["error_code"], "model_truncated")
        self.assertTrue(res["truncated"])

    def test_old_opencode_is_refused_because_its_config_format_differs(self):
        res = self.run_agent("opencode", self.exe("opencode", self.OC_OK, version="opencode 0.9.4"))
        self.assertEqual(res["error_code"], "unsupported_version")

    # ---- Mistral Vibe
    def vibe_body(self, entries, usage=None, outcome="finished"):
        return ('d = sys.argv[sys.argv.index("--output-dir") + 1]\nos.makedirs(d, exist_ok=True)\n'
                'json.dump({"outcome": %r, "usage": %r, "cost_usd": 0.0, "error": None}, open(d + "/export.json", "w"))\n'
                'print(json.dumps(%r))' % (outcome, usage or {"input_tokens": 100, "output_tokens": 3, "cached_input_tokens": 0}, entries))

    USER = {"type": "message", "role": "user", "content": [{"type": "text", "text": "hi"}]}
    ASSIST = {"type": "message", "role": "assistant", "content": [{"type": "text", "text": "ok"}]}

    def test_vibe_runs_headless_with_a_zero_price_cap_and_tools_unapproved(self):
        res = self.run_agent("mistral_vibe", self.exe("vibe", self.vibe_body([self.USER, self.ASSIST]), version="vibe 3.2.7"))
        self.assertTrue(res["ok"], res)
        self.assertEqual((res["output"], res["usage"]["input_tokens"], res["usage"]["usage_source"]), ("ok", 100, "provider"))
        a = json.loads(self.log.read_text())["argv"]
        self.assertEqual(a[a.index("--approval-policy") + 1], "ask")
        self.assertEqual(a[a.index("--max-price") + 1], "0")
        self.assertIn("-p", a)
        self.assertNotIn("--auto-approve", a)
        self.assertNotIn("--trust", a)

    def test_vibe_denied_tool_attempts_are_counted_but_an_executed_tool_fails_the_request(self):
        denied = {"type": "effect", "state": {"status": "failed", "error": {"message": "Tool execution denied by approval policy"}}}
        ran = {"type": "effect", "state": {"status": "completed"}}
        ok = self.run_agent("mistral_vibe", self.exe("vibe", self.vibe_body([self.USER, denied, self.ASSIST]), version="vibe 3.2.7"))
        self.assertTrue(ok["ok"])
        self.assertEqual(ok["meta"]["tool_denied"], 1)
        bad = self.run_agent("mistral_vibe", self.exe("vibe", self.vibe_body([self.USER, ran, self.ASSIST]), version="vibe 3.2.7"))
        self.assertEqual(bad["error_code"], "tool_used")

    def test_agents_without_a_verified_mode_still_fail_closed(self):
        for agent in ("goose", "aider"):
            self.assertEqual(runner.run_agent_prompt(agent, "hi")["error_code"], "unsupported_agent")


if __name__ == "__main__":
    unittest.main()
