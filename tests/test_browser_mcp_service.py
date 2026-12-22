import http.server
import json
import os
import shutil
import socketserver
import subprocess
import sys
import tempfile
import threading
import unittest
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
MCP_SERVER = REPO / "scripts" / "browser_mcp_server.py"

LISTING_HTML = """<!doctype html><html><head><meta charset="utf-8"><title>Acme Listing</title></head>
<body><h1>Staff Designer</h1><a id="apply-link" href="/apply" target="_blank">Apply now</a></body></html>"""

FORM_HTML = """<!doctype html><html><head><meta charset="utf-8"><title>Acme Form</title></head>
<body><form id="f" action="/submit" method="post">
  <input id="first_name" name="first_name" type="text" required />
  <input id="resume_pdf" name="resume_pdf" type="file" accept=".pdf" />
  <button id="submit-btn" type="submit">Submit</button>
</form></body></html>"""

CHALLENGE_HTML = """<!doctype html><html><head><meta charset="utf-8"><title>Just a moment...</title></head>
<body><h1>Verify you are human</h1><p>Cloudflare security check</p></body></html>"""


class BrowserMcpServiceTests(unittest.TestCase):
    def setUp(self):
        self.tmp = Path(tempfile.mkdtemp(prefix="hf-mcp-srv-"))
        self.ws = self.tmp / "ws"
        self.ws.mkdir(parents=True)
        self.pdf = self.ws / "cv.pdf"
        self.pdf.write_bytes(b"%PDF-1.4\n" + (b"0" * 2000) + b"\n%%EOF\n")
        self.submits = []
        submits = self.submits

        class Handler(http.server.BaseHTTPRequestHandler):
            def log_message(self, *a): pass
            def do_GET(self):
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.end_headers()
                if self.path.startswith("/apply"):
                    self.wfile.write(FORM_HTML.encode("utf-8"))
                elif self.path.startswith("/challenge"):
                    self.wfile.write(CHALLENGE_HTML.encode("utf-8"))
                else:
                    self.wfile.write(LISTING_HTML.encode("utf-8"))
            def do_POST(self):
                submits.append(self.path)
                self.send_response(200)
                self.end_headers()
                self.wfile.write(b"ok")

        self.srv = socketserver.TCPServer(("127.0.0.1", 0), Handler)
        self.port = self.srv.server_address[1]
        threading.Thread(target=self.srv.serve_forever, daemon=True).start()

    def tearDown(self):
        self.srv.shutdown()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _rpc(self, proc, rid, method, params=None):
        msg = {"jsonrpc": "2.0", "id": rid, "method": method}
        if params is not None:
            msg["params"] = params
        proc.stdin.write(json.dumps(msg) + "\n")
        proc.stdin.flush()
        return json.loads(proc.stdout.readline())

    def test_stdio_mcp_15_tools_multitab_upload_refuse_submit_and_cloudflare(self):
        proc = subprocess.Popen(
            [sys.executable, str(MCP_SERVER), "--data", str(self.ws), "--allow-hireframe-browser"],
            stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
        )
        try:
            init = self._rpc(proc, 1, "initialize", {"protocolVersion": "2024-11-05", "capabilities": {}, "clientInfo": {"name": "test", "version": "1"}})
            self.assertEqual(init["result"]["serverInfo"]["name"], "hireframe-browser")

            tl = self._rpc(proc, 2, "tools/list")
            names = [t["name"] for t in tl["result"]["tools"]]
            self.assertEqual(len(names), 15)
            for req_tool in ("browser_status", "browser_list_tabs", "browser_select_tab", "browser_navigate", "browser_snapshot", "browser_click", "browser_fill", "browser_upload_file"):
                self.assertIn(req_tool, names)

            def call(rid, name, args):
                r = self._rpc(proc, rid, "tools/call", {"name": name, "arguments": args})
                return json.loads(r["result"]["content"][0]["text"])

            nav = call(3, "browser_navigate", {"url": f"http://127.0.0.1:{self.port}/listing"})
            self.assertTrue(nav["ok"])

            clk = call(4, "browser_click", {"selector": "#apply-link"})
            self.assertTrue(clk["ok"])
            self.assertIn("new_tab_id", clk)
            new_tid = clk["new_tab_id"]

            tabs = call(5, "browser_list_tabs", {})
            self.assertGreaterEqual(len(tabs["tabs"]), 2)

            sel = call(6, "browser_select_tab", {"tab_id": new_tid})
            self.assertTrue(sel["ok"])

            snap = call(7, "browser_snapshot", {"tab_id": new_tid})
            self.assertTrue(snap["ok"])
            self.assertTrue(any(f["selector"] == "#first_name" for f in snap["forms"][0]["fields"]))

            fill = call(8, "browser_fill", {"selector": "#first_name", "value": "Ada", "tab_id": new_tid})
            self.assertTrue(fill["ok"])
            self.assertEqual(fill["actual_value"], "Ada")

            up = call(9, "browser_upload_file", {"selector": "#resume_pdf", "file_path": str(self.pdf), "tab_id": new_tid})
            self.assertTrue(up["ok"])
            self.assertIn("cv.pdf", up["files"])

            sub = call(10, "browser_click", {"selector": "#submit-btn", "tab_id": new_tid})
            self.assertFalse(sub["ok"])
            self.assertIn("Refused", sub["error"])
            self.assertEqual(len(self.submits), 0)

            cf = call(11, "browser_navigate", {"url": f"http://127.0.0.1:{self.port}/challenge", "tab_id": new_tid})
            self.assertTrue(cf["ok"])
            self.assertTrue(cf["human_verification_required"])
        finally:
            proc.terminate()
            proc.wait(timeout=5)

    def test_lost_session_is_detected_without_silent_replacement(self):
        sys.path.insert(0, str(REPO / "scripts"))
        import browser_service  # noqa: E402
        lost_ws = Path(tempfile.mkdtemp(prefix="hf-lost-"))
        try:
            browser_service.save_session(lost_ws, {
                "session_id": "bs-lost-1",
                "connection_mode": "hireframe_managed_browser",
                "connected": True,
                "active_tab_id": 1,
                "listing_tab_id": 0,
                "form_tab_id": 1,
                "form_url": "https://ats.example/apply",
                "tabs": [{"tab_id": 0}, {"tab_id": 1}],
            })
            st = browser_service.call_tool(lost_ws, "browser_status", {}, allow_hireframe_browser=True)
            self.assertTrue(st["ok"])
            self.assertTrue(st["session_lost"])
            snap = browser_service.call_tool(lost_ws, "browser_snapshot", {"tab_id": 1}, allow_hireframe_browser=True)
            self.assertFalse(snap["ok"])
            self.assertTrue(snap["session_lost"])
        finally:
            shutil.rmtree(lost_ws, ignore_errors=True)


if __name__ == "__main__":
    unittest.main()
