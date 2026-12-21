"""OpenCode + Tailscale + a remote OpenAI-compatible model server (Lemonade). Everything is local and fake:
a throwaway HTTP server, fake `tailscale` output and a temporary OpenCode config. No real network or account."""
import json
import os
import subprocess
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))
sys.path.insert(0, str(ROOT / "tests"))

import provider_setup  # noqa: E402
import providers  # noqa: E402
import remote_ai  # noqa: E402
from provider_test_base import Base  # noqa: E402

KEY = "sk-test-secret-123"
MODEL = "Qwen4-35B-A3B-Loom"


class FakeServer(BaseHTTPRequestHandler):
    mode = "ok"

    def log_message(self, *a):
        pass

    def do_GET(self):
        auth = self.headers.get("Authorization", "")
        if self.path.endswith("/models"):
            if auth != "Bearer " + KEY:
                self.send_response(401)
                self.end_headers()
                self.wfile.write(b'{"error": "unauthorized"}')
                return
            if self.mode == "error":
                self.send_response(500)
                self.end_headers()
                return
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(json.dumps({"data": [{"id": MODEL}, {"id": "other-model"}]}).encode())
            return
        self.send_response(404)
        self.end_headers()


def ts_json(state="Running", online=True, host="lemonade-share.gaur-aeolian.ts.net"):
    return json.dumps({"BackendState": state, "Self": {"HostName": "rayito"}, "Peer": {"k": {"DNSName": host + ".", "HostName": "lemonade-share", "Online": online, "OS": "linux"}}})


def ts_runner(out, rc=0):
    return lambda argv, **kw: subprocess.CompletedProcess(argv, rc, stdout=out, stderr="")


class RemoteBase(Base):
    def setUp(self):
        super().setUp()
        FakeServer.mode = "ok"
        self.srv = HTTPServer(("127.0.0.1", 0), FakeServer)
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()
        self.base_url = "http://127.0.0.1:%d/v1" % self.srv.server_port
        self.cfgdir = Path(os.environ["OPENCODE_CONFIG_DIR"])
        self.cfgdir.mkdir(parents=True)
        self.write_opencode({"provider": {"lemonade": {"name": "Lemonade Qwen", "options": {"baseURL": self.base_url, "apiKey": KEY}, "models": {MODEL: {"tool_call": True}}}},
                             "model": "lemonade/" + MODEL})
        self.fake_ts = self.tools / "bin" / "tailscale"
        self.fake_ts.write_text("#!/bin/sh\n")
        self.fake_ts.chmod(0o755)
        self._tsb = mock.patch.object(remote_ai, "_tailscale_binary", return_value=str(self.fake_ts))
        self._tsb.start()
        self.addCleanup(self._tsb.stop)
        self.addCleanup(self.srv.shutdown)

    def write_opencode(self, cfg):
        (self.cfgdir / "opencode.json").write_text(json.dumps(cfg))


class DetectionTests(RemoteBase):
    def test_existing_opencode_provider_is_found_without_exposing_the_key(self):
        provs = remote_ai.opencode_providers()
        self.assertEqual(len(provs), 1)
        p = provs[0]
        self.assertEqual((p["id"], p["models"], p["has_key"]), ("lemonade", [MODEL], True))
        self.assertNotIn(KEY, json.dumps(provs))
        self.assertEqual(remote_ai.opencode_default_model(), "lemonade/" + MODEL)

    def test_the_v2_config_layout_is_read_too(self):
        self.write_opencode({"providers": {"lemonade": {"name": "L", "settings": {"baseURL": self.base_url, "apiKey": "{env:LEM_KEY}"}, "models": {MODEL: {}}}}, "model": {"providerID": "lemonade", "model": MODEL}})
        with mock.patch.dict(os.environ, {"LEM_KEY": KEY}):
            self.assertTrue(remote_ai.opencode_providers()[0]["has_key"])
            self.assertEqual(remote_ai._key_for("lemonade"), KEY)
        self.assertEqual(remote_ai.opencode_default_model(), "lemonade/" + MODEL)

    def test_tailscale_states_are_told_apart(self):
        up = remote_ai.tailscale_status(ts_runner(ts_json()))
        self.assertEqual(up["state"], "connected")
        self.assertTrue(up["peers"]["lemonade-share.gaur-aeolian.ts.net"]["online"])
        self.assertEqual(remote_ai.tailscale_status(ts_runner(ts_json("Stopped")))["state"], "stopped")
        self.assertEqual(remote_ai.tailscale_status(ts_runner(ts_json("NeedsLogin")))["state"], "needs_login")
        with mock.patch.object(remote_ai, "_tailscale_binary", return_value=""):
            gone = remote_ai.tailscale_status()
        self.assertEqual(gone["state"], "not_installed")
        self.assertIn("not installed", gone["detail"])

    def test_the_server_probe_names_the_failing_step(self):
        ok = remote_ai.probe(self.base_url, KEY)
        self.assertTrue(ok["ok"])
        self.assertIn(MODEL, ok["models"])
        self.assertIsNotNone(ok["latency_ms"])
        self.assertEqual(remote_ai.probe(self.base_url, "")["stage"], "auth_needed")
        self.assertEqual(remote_ai.probe(self.base_url, "wrong")["stage"], "auth")
        FakeServer.mode = "error"
        self.assertEqual(remote_ai.probe(self.base_url, KEY)["stage"], "server")
        self.assertEqual(remote_ai.probe("http://127.0.0.1:1/v1", KEY, timeout=2)["stage"], "network")
        self.assertEqual(remote_ai.probe("http://no-such-host.invalid/v1", KEY, timeout=2)["stage"], "dns")

    def test_inspect_reports_connected_and_the_model_that_is_really_served(self):
        # The test server is on 127.0.0.1, so mark it as a tailnet host to exercise the Tailscale path.
        with mock.patch.object(remote_ai, "opencode_providers", return_value=[dict(remote_ai.opencode_providers()[0], tailnet=True)]):
            info = remote_ai.inspect(runner=ts_runner(ts_json()))
        p = info["providers"][0]
        self.assertEqual((p["connection"], p["cause"]), ("connected", "ok"))
        self.assertEqual(p["configured_models_available"], [MODEL])
        self.assertTrue(p["is_default"])

    def test_tailscale_off_is_reported_as_the_cause_not_as_a_dead_server(self):
        with mock.patch.object(remote_ai, "opencode_providers", return_value=[dict(remote_ai.opencode_providers()[0], tailnet=True)]):
            info = remote_ai.inspect(runner=ts_runner(ts_json("Stopped")))
        p = info["providers"][0]
        self.assertEqual((p["connection"], p["cause"]), ("disconnected", "tailscale_off"))
        self.assertIn("turned off", p["message"])

    def test_a_rejected_key_needs_attention_and_never_leaks(self):
        self.write_opencode({"provider": {"lemonade": {"name": "L", "options": {"baseURL": self.base_url, "apiKey": "wrong"}, "models": {MODEL: {}}}}})
        info = remote_ai.inspect(runner=ts_runner(ts_json()))
        self.assertEqual((info["providers"][0]["connection"], info["providers"][0]["cause"]), ("needs_attention", "auth"))
        self.assertNotIn("wrong", json.dumps(info))


class MeasureTests(RemoteBase):
    def fake_run(self, **over):
        res = {"ok": True, "output": ", ".join(str(i) for i in range(1, 31)), "duration_ms": 8000, "usage": {"output_tokens": 70}, "meta": {"retries": 0, "finish_reason": "stop"}}
        res.update(over)
        return lambda agent, prompt, **kw: res

    def test_a_fast_complete_answer_is_standard(self):
        prof = remote_ai.measure("lemonade/" + MODEL, run=self.fake_run())
        self.assertEqual((prof["ok"], prof["complete"], prof["tier"]), (True, True, "standard"))

    def test_slow_busy_or_cut_off_answers_are_only_light(self):
        self.assertEqual(remote_ai.measure("m", run=self.fake_run(duration_ms=80000))["tier"], "light")
        self.assertEqual(remote_ai.measure("m", run=self.fake_run(meta={"retries": 4, "finish_reason": "stop"}))["tier"], "light")
        cut = remote_ai.measure("m", run=self.fake_run(output="1, 2, 3, 4, 5, 6"))
        self.assertEqual((cut["complete"], cut["tier"]), (False, "light"))

    def test_a_failed_or_truncated_request_is_unavailable_and_never_strong(self):
        busy = remote_ai.measure("m", run=self.fake_run(ok=False, output="", error_code="remote_busy", error="busy"))
        self.assertEqual(busy["tier"], "unavailable")
        trunc = remote_ai.measure("m", run=self.fake_run(ok=False, error_code="model_truncated", truncated=True))
        self.assertTrue(trunc["truncated"])
        self.assertEqual(trunc["tier"], "unavailable")
        for t in ("standard", "light", "unavailable", "untested"):
            self.assertNotEqual(t, "strong")

    def test_the_test_uses_the_one_opencode_record_and_stores_the_measurement(self):
        self.fake_cli("opencode", out="opencode v2.6.1")
        done = threading.Event()
        real = remote_ai._record_result
        remote_ai._record_result = lambda *a, **k: (real(*a, **k), done.set())
        self.addCleanup(setattr, remote_ai, "_record_result", real)
        remote_ai.start_test("lemonade", MODEL, run=self.fake_run())
        self.assertTrue(done.wait(10))
        for _ in range(100):
            if remote_ai.job("lemonade")["status"] != "running":
                break
            threading.Event().wait(0.05)
        self.assertEqual(remote_ai.job("lemonade")["status"], "done")
        recs = [p for p in providers.load_registry()["providers"] if p["provider"] == "opencode"]
        self.assertEqual(len(recs), 1)
        r = recs[0]
        self.assertEqual(r["model"], "lemonade/" + MODEL)
        self.assertEqual((r["last_status"], r["remote_profile"]["tier"], r["tested_text_generation"]), ("ok", "standard", True))
        self.assertNotIn(KEY, json.dumps(providers.load_registry()), "the key is never copied into Hireframe's registry")
        # the user's own OpenCode config is untouched
        self.assertEqual(json.loads((self.cfgdir / "opencode.json").read_text())["provider"]["lemonade"]["options"]["apiKey"], KEY)

    def test_card_describes_local_agent_remote_inference_and_status(self):
        self.fake_cli("opencode", out="opencode v2.6.1")
        remote_ai.use("lemonade", MODEL, profile=dict(remote_ai.measure("lemonade/" + MODEL, run=self.fake_run()), host="h"))
        with mock.patch.object(remote_ai, "opencode_providers", return_value=[dict(remote_ai.opencode_providers()[0], tailnet=True)]):
            with mock.patch.object(remote_ai, "tailscale_status", return_value=remote_ai.tailscale_status(ts_runner(ts_json()))):
                c = remote_ai.card()["cards"][0]
        self.assertEqual(c["name"], "OpenCode + Tailscale")
        self.assertEqual(c["local_agent"]["where"], "this computer")
        self.assertIn("generates text only", c["remote_inference"]["role"])
        self.assertEqual((c["status"], c["tier"], c["in_use"]), ("Connected", "standard", True))


if __name__ == "__main__":
    unittest.main()
