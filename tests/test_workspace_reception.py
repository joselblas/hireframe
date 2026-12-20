#!/usr/bin/env python3
"""Focused synthetic tests for workspace_docs, browser_runtime, receptionist, and serve.py."""
import json
import os
import sys
import tempfile
import threading
import time
import unittest
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "scripts"))

import automation  # noqa: E402
import browser_runtime  # noqa: E402
import hfcore  # noqa: E402
import providers  # noqa: E402
import receptionist  # noqa: E402
import serve  # noqa: E402
import workspace_docs  # noqa: E402


MOCK_WORKER_CODE = '''import base64, json, sys
PNG_1X1 = base64.b64encode(b"\\x89PNG\\r\\n\\x1a\\n" + b"0" * 32).decode("ascii")
state = {"url": "about:blank", "title": "Blank", "captcha": False, "filled": []}
for line in sys.stdin:
    line = line.strip()
    if not line:
        continue
    req = json.loads(line)
    rid, cmd, args = req.get("id"), req.get("cmd"), req.get("args") or {}
    if cmd == "ping":
        res = {"pong": True}
    elif cmd == "close":
        sys.stdout.write(json.dumps({"id": rid, "ok": True, "result": {"closed": True}}) + "\\n")
        sys.stdout.flush()
        break
    elif cmd == "navigate":
        state["url"] = args.get("url") or state["url"]
        state["title"] = "Mock Job Page"
        state["captcha"] = "captcha" in state["url"]
        res = {"url": state["url"], "title": state["title"], "http_status": 200}
    elif cmd == "inspect":
        res = {
            "url": state["url"],
            "title": state["title"],
            "headings": [{"tag": "h1", "text": "Product Designer at Acme"}],
            "text_excerpt": "Remote Product Designer role at Acme. Requirements: Figma, design systems.",
            "links": [{"text": "Apply", "href": "https://example.com/apply"}],
            "forms": [{"index": 0, "fields": [
                {"selector": "#name", "tag": "input", "type": "text", "name": "name", "label": "Full Name", "placeholder": "", "required": True, "is_submit": False, "value": ""},
                {"selector": "#pwd", "tag": "input", "type": "password", "name": "password", "label": "Password", "placeholder": "", "required": False, "is_submit": False, "value": ""},
                {"selector": "#submitBtn", "tag": "button", "type": "submit", "name": "submit", "label": "Submit Application", "placeholder": "", "required": False, "is_submit": True, "value": "Submit Application"}
            ]}],
            "signals": {"captcha_detected": state["captcha"], "login_detected": False},
        }
    elif cmd == "fill":
        state["filled"].append(args.get("selector"))
        res = {"selector": args.get("selector"), "filled": True}
    elif cmd == "click":
        res = {"selector": args.get("selector"), "url": state["url"], "title": state["title"]}
    elif cmd == "snapshot":
        res = {"png_b64": PNG_1X1}
    else:
        res = {"url": state["url"], "title": state["title"]}
    sys.stdout.write(json.dumps({"id": rid, "ok": True, "result": res}) + "\\n")
    sys.stdout.flush()
'''


def _seed_workspace(data_dir):
    (data_dir / "cv").mkdir(parents=True, exist_ok=True)
    (data_dir / "reports").mkdir(parents=True, exist_ok=True)
    (data_dir / "career-context.md").write_text(
        "# Basics\nName: Test User\nEmail: test@example.com\nLocation: Madrid\n\n"
        "# Skills\nProduct Design, Figma, Design Systems\n\n"
        "# Employment History\nSenior Product Designer at SampleCo (2022-2025)\n\n"
        "# Do Not Claim\nNo backend engineering experience.\n",
        encoding="utf-8",
    )
    (data_dir / "profile.yml").write_text("name: Test User\nemail: test@example.com\nlocation: Madrid\ntarget_roles:\n  - Product Designer\n", encoding="utf-8")
    (data_dir / "cv" / "base-cv.md").write_text("# Test User\nSenior Product Designer\n", encoding="utf-8")
    (data_dir / "tracker.csv").write_text(
        "date_found,company,role,source,url,score,status,outcome,notes\n"
        "2026-12-16,Acme,Product Designer,linkedin,https://example.com/acme,4.5,new,,Great fit\n"
        "2026-12-10,BetaCorp,Staff Designer,board,https://example.com/beta,4.0,applied,,Waiting\n",
        encoding="utf-8",
    )
    (data_dir / "today.json").write_text(
        json.dumps({"top": [{"company": "Acme", "role": "Product Designer", "score": 4.5, "url": "https://example.com/acme"}]}),
        encoding="utf-8",
    )
    (data_dir / "proposals.csv").write_text("id,company,role,status\n", encoding="utf-8")
    (data_dir / "activity.csv").write_text("time,actor,action,detail,file\n", encoding="utf-8")


class WorkspaceReceptionTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.data_dir = self.root / "data"
        self.data_dir.mkdir()
        _seed_workspace(self.data_dir)
        self.cfg_path = self.root / "config"
        self.cfg_path.write_text("DATA_DIR=%s\nPRIVACY=local-only\nLANG=en\n" % self.data_dir, encoding="utf-8")
        self.reg_path = self.root / "providers.json"
        self.reg_path.write_text(json.dumps({"version": 1, "routing_policy": "local_first", "providers": []}), encoding="utf-8")

        self._orig_cfg = hfcore.CONFIG
        self._orig_reg = providers._registry_path
        self._orig_env = {k: os.environ.get(k) for k in ("HIREFRAME_DATA", "HIREFRAME_BROWSER_WORKER", "HIREFRAME_BROWSER_WORKER_PYTHON")}
        hfcore.CONFIG = self.cfg_path
        providers._registry_path = lambda: self.reg_path
        os.environ["HIREFRAME_DATA"] = str(self.data_dir)

        self.worker_path = self.root / "mock_worker.py"
        self.worker_path.write_text(MOCK_WORKER_CODE, encoding="utf-8")
        os.environ["HIREFRAME_BROWSER_WORKER"] = str(self.worker_path)
        os.environ["HIREFRAME_BROWSER_WORKER_PYTHON"] = sys.executable

    def tearDown(self):
        browser_runtime.BROWSER.stop_all()
        hfcore.CONFIG = self._orig_cfg
        providers._registry_path = self._orig_reg
        for k, v in self._orig_env.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v
        self.tmp.cleanup()

    def test_1_workspace_docs_listing_reading_and_security(self):
        res = workspace_docs.list_documents(self.data_dir)
        paths = [d["path"] for d in res["documents"]]
        self.assertIn("career-context.md", paths)
        self.assertIn("cv/base-cv.md", paths)

        doc = workspace_docs.read_document(self.data_dir, "cv/base-cv.md")
        self.assertTrue(doc["ok"])
        self.assertIn("Senior Product Designer", doc["content"])

        # Traversal & sensitive files blocked
        with self.assertRaises(PermissionError):
            workspace_docs.read_document(self.data_dir, "../config")
        with self.assertRaises(PermissionError):
            workspace_docs.read_document(self.data_dir, "tasks.json")
        (self.data_dir / "secrets.txt").write_text("SECRET=123", encoding="utf-8")
        with self.assertRaises(PermissionError):
            workspace_docs.read_document(self.data_dir, "secrets.txt")

        # Symlink escape blocked
        outside = self.root / "outside.md"
        outside.write_text("outside", encoding="utf-8")
        link_p = self.data_dir / "cv" / "escape.md"
        link_p.symlink_to(outside)
        with self.assertRaises(PermissionError):
            workspace_docs.read_document(self.data_dir, "cv/escape.md")

    def test_2_browser_runtime_guards_and_lifecycle(self):
        rt = browser_runtime.detect_runtime()
        self.assertIn("available", rt)

        st = browser_runtime.BROWSER.start(self.data_dir, headless=True, url="https://example.com/acme", agent_id="scout")
        self.assertTrue(st["active"])
        self.assertTrue((self.data_dir / "browser-profile").is_dir())

        with self.assertRaises(browser_runtime.BrowserRuntimeError) as ctx_url:
            browser_runtime.BROWSER.navigate(self.data_dir, "file:///etc/passwd", actor="user")
        self.assertEqual(ctx_url.exception.error_code, "invalid_url")

        insp = browser_runtime.BROWSER.inspect(self.data_dir, actor="scout")
        self.assertEqual(insp["inspection"]["title"], "Mock Job Page")
        self.assertNotIn("cookies", insp["inspection"])

        # Default Level 2 has fill_application_forms=disabled
        with self.assertRaises(browser_runtime.BrowserRuntimeError) as ctx_perm:
            browser_runtime.BROWSER.fill(self.data_dir, "#name", "Test User", actor="agent")
        self.assertEqual(ctx_perm.exception.error_code, "permission_disabled")

        # Enable fill_application_forms -> normal field works, sensitive field always blocked
        automation.save_automation(self.data_dir, {"permissions": {"fill_application_forms": "automatic"}})
        browser_runtime.BROWSER.return_control(self.data_dir)
        filled = browser_runtime.BROWSER.fill(self.data_dir, "#name", "SUPER_SECRET_VALUE_99", actor="agent")
        self.assertTrue(filled["result"]["filled"])

        with self.assertRaises(browser_runtime.BrowserRuntimeError) as ctx_sens:
            browser_runtime.BROWSER.fill(self.data_dir, "#pwd", "mypassword", actor="agent")
        self.assertEqual(ctx_sens.exception.error_code, "sensitive_field_blocked")

        # Submit click always blocked for agents
        with self.assertRaises(browser_runtime.BrowserRuntimeError) as ctx_sub:
            browser_runtime.BROWSER.click(self.data_dir, "#submitBtn", actor="agent", text="Submit Application")
        self.assertEqual(ctx_sub.exception.error_code, "explicit_approval_required")

        # Pause/resume and take/return control
        p = browser_runtime.BROWSER.pause(self.data_dir)
        self.assertEqual(p["status"], "paused")
        with self.assertRaises(browser_runtime.BrowserRuntimeError):
            browser_runtime.BROWSER.inspect(self.data_dir, actor="scout")
        browser_runtime.BROWSER.resume(self.data_dir)

        tc = browser_runtime.BROWSER.take_control(self.data_dir)
        self.assertEqual(tc["control_mode"], "user")
        rc = browser_runtime.BROWSER.return_control(self.data_dir)
        self.assertEqual(rc["control_mode"], "agent")

        # CAPTCHA signal transitions to waiting_user
        browser_runtime.BROWSER.navigate(self.data_dir, "https://example.com/captcha", actor="scout")
        cap = browser_runtime.BROWSER.inspect(self.data_dir, actor="scout")
        self.assertEqual(cap["session"]["status"], "waiting_user")

        # Activity log must not contain filled value
        act_txt = (self.data_dir / "activity.csv").read_text(encoding="utf-8")
        self.assertIn("browser fill", act_txt)
        self.assertNotIn("SUPER_SECRET_VALUE_99", act_txt)

        stopped = browser_runtime.BROWSER.stop(self.data_dir)
        self.assertFalse(stopped["active"])

    def test_3_receptionist_simple_compound_and_safety(self):
        # Simple deterministic request -> no confirmation needed, 0 LLM calls
        pl_simple = receptionist.plan_request(self.data_dir, "Comprueba qué oportunidades nuevas hay hoy", lang="es")
        self.assertFalse(pl_simple["requires_plan_confirmation"])
        self.assertEqual(len(pl_simple["steps"]), 1)
        self.assertEqual(pl_simple["steps"][0]["execution_mode"], "deterministic")
        done_simple = receptionist.execute_plan(self.data_dir, pl_simple["id"], sync=True)
        self.assertEqual(done_simple["status"], "completed")
        self.assertIn("1 top role", done_simple["consolidated_summary"])

        # Compound dependent request (analyze + prepare_application): starts without asking, pauses at the approval gate
        pl_comp = receptionist.plan_request(
            self.data_dir,
            "Analiza esta oferta y prepara una candidatura para Acme",
            context={"text": "Senior Product Designer role at Acme"},
            lang="es",
        )
        self.assertFalse(pl_comp["requires_plan_confirmation"])
        self.assertEqual([s["agent_id"] for s in pl_comp["steps"]], ["scout", "milo"])
        self.assertTrue(pl_comp["steps"][1]["depends_on"])
        done_comp = receptionist.execute_plan(self.data_dir, pl_comp["id"], sync=True)
        self.assertEqual(done_comp["status"], "waiting_user")
        self.assertTrue(any(d["type"] == "approval" for d in done_comp["decisions_needed"]))

        # Compound parallel request (pipeline + strategy)
        pl_par = receptionist.plan_request(self.data_dir, "Revisa mi pipeline y reflexiona sobre estrategia", lang="es")
        self.assertEqual(len(pl_par["steps"]), 2)
        self.assertEqual([s["parallel_group"] for s in pl_par["steps"]], [1, 1])
        done_par = receptionist.execute_plan(self.data_dir, pl_par["id"], sync=True)
        self.assertEqual(done_par["status"], "completed")

        # Submit warning
        pl_sub = receptionist.plan_request(self.data_dir, "Envía la candidatura a Acme", lang="es")
        self.assertTrue(pl_sub["warnings"])

        # Paused automation refuses execution
        automation.save_automation(self.data_dir, {"paused": True})
        with self.assertRaises(RuntimeError):
            receptionist.execute_plan(self.data_dir, pl_par["id"], sync=True)
        automation.save_automation(self.data_dir, {"paused": False})

        # Persistence & cancel
        plans = receptionist.list_plans(self.data_dir)
        self.assertGreaterEqual(len(plans), 3)
        cancelled = receptionist.cancel_plan(self.data_dir, pl_par["id"])
        self.assertEqual(cancelled["status"], "cancelled")

        # Telemetry distinguishes deterministic (usage_source='none')
        execs = (self.data_dir / "executions.jsonl").read_text(encoding="utf-8")
        self.assertIn('"usage_source": "none"', execs)

    def test_4_http_endpoints(self):
        port = serve.free_port(18800)
        self.assertIsNotNone(port)
        serve.Handler.data_dir = self.data_dir
        serve.Handler.token = "test-tok-123"
        serve.Handler.port = port
        httpd = serve._HireframeHTTPServer(("127.0.0.1", port), serve.Handler)
        t = threading.Thread(target=httpd.serve_forever, daemon=True)
        t.start()
        try:
            # 401 without token
            with self.assertRaises(urllib.error.HTTPError) as ctx401:
                urllib.request.urlopen("http://127.0.0.1:%d/api/workspace/docs" % port, timeout=5)
            self.assertEqual(ctx401.exception.code, 401)

            hdrs = {"X-Hireframe-Token": "test-tok-123"}
            with urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:%d/api/workspace/docs" % port, headers=hdrs), timeout=5) as r:
                docs = json.loads(r.read().decode("utf-8"))
                self.assertTrue(docs["ok"])

            with urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:%d/api/browser/status" % port, headers=hdrs), timeout=5) as r:
                bst = json.loads(r.read().decode("utf-8"))
                self.assertIn("runtime", bst)

            with urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:%d/api/reception/state" % port, headers=hdrs), timeout=5) as r:
                rst = json.loads(r.read().decode("utf-8"))
                self.assertIn("capabilities", rst)

            req = urllib.request.Request(
                "http://127.0.0.1:%d/api/reception/ask" % port,
                data=json.dumps({"message": "Check today's opportunities", "lang": "en"}).encode("utf-8"),
                headers={**hdrs, "Content-Type": "application/json"},
                method="POST",
            )
            with urllib.request.urlopen(req, timeout=5) as r:
                ask_res = json.loads(r.read().decode("utf-8"))
                self.assertTrue(ask_res["ok"])
                self.assertEqual(ask_res["plan"]["status"], "completed")
        finally:
            httpd.shutdown()
            httpd.server_close()


if __name__ == "__main__":
    unittest.main()
