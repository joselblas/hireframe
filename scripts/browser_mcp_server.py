#!/usr/bin/env python3
"""Stdio MCP server exposing Hireframe's shared Browser Service.

Standard library only. Implements JSON-RPC 2.0 over stdio for:
- initialize / notifications/initialized / ping
- tools/list (15 browser_* tools)
- tools/call (routes to local BrowserService or shared serve.py HTTP endpoint)
"""
import argparse
import json
import sys
import urllib.error
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import browser_service  # noqa: E402


def _schema(props, required=()):
    return {"type": "object", "properties": props, "required": list(required)}


TOOL_DEFS = [
    ("browser_status", "Check browser connection, mode, CDP availability, and current session state.", _schema({})),
    ("browser_list_tabs", "List all open browser tabs with tab_id, url, title, and active status.", _schema({})),
    ("browser_get_tab", "Get metadata and human-verification status for a tab.", _schema({"tab_id": {"type": "integer"}})),
    ("browser_select_tab", "Switch focus to an existing tab by tab_id.", _schema({"tab_id": {"type": "integer"}}, ["tab_id"])),
    ("browser_navigate", "Navigate the active or specified tab to a URL.", _schema({"url": {"type": "string"}, "tab_id": {"type": "integer"}}, ["url"])),
    ("browser_snapshot", "Inspect live DOM forms, fields, links, and frames on the target tab.", _schema({"tab_id": {"type": "integer"}})),
    ("browser_screenshot", "Capture a PNG screenshot of the target tab.", _schema({"tab_id": {"type": "integer"}})),
    ("browser_click", "Click an element by CSS selector; detects new tabs opened by target=_blank. Refuses Submit.", _schema({"selector": {"type": "string"}, "tab_id": {"type": "integer"}}, ["selector"])),
    ("browser_type", "Type text into an input/textarea by CSS selector.", _schema({"selector": {"type": "string"}, "text": {"type": "string"}, "tab_id": {"type": "integer"}}, ["selector", "text"])),
    ("browser_fill", "Fill an input/textarea by CSS selector and verify its DOM value.", _schema({"selector": {"type": "string"}, "value": {"type": "string"}, "tab_id": {"type": "integer"}, "frame_index": {"type": "integer"}}, ["selector", "value"])),
    ("browser_select_option", "Select an option in a <select> element by CSS selector.", _schema({"selector": {"type": "string"}, "value": {"type": "string"}, "tab_id": {"type": "integer"}}, ["selector", "value"])),
    ("browser_upload_file", "Upload a local file to an <input type=file> and verify filename in DOM.", _schema({"selector": {"type": "string"}, "file_path": {"type": "string"}, "tab_id": {"type": "integer"}, "frame_index": {"type": "integer"}}, ["selector", "file_path"])),
    ("browser_wait", "Wait for a selector to become visible or wait timeout_ms.", _schema({"selector": {"type": "string"}, "timeout_ms": {"type": "integer"}, "tab_id": {"type": "integer"}})),
    ("browser_back", "Navigate back in tab history.", _schema({"tab_id": {"type": "integer"}})),
    ("browser_forward", "Navigate forward in tab history.", _schema({"tab_id": {"type": "integer"}})),
]


def _dispatch_http(server_url, token, name, arguments, provider, allow_hf):
    payload = json.dumps({
        "name": name,
        "arguments": arguments or {},
        "provider": provider or "",
        "allow_hireframe_browser": bool(allow_hf),
    }).encode("utf-8")
    req = urllib.request.Request(
        server_url.rstrip("/") + "/api/browser-service/call",
        data=payload,
        headers={"Content-Type": "application/json", "X-Hireframe-Token": token or ""},
        method="POST",
    )
    try:
        with urllib.request.urlopen(req, timeout=45) as r:
            return json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        try:
            return json.loads(e.read().decode("utf-8"))
        except Exception:
            return {"ok": False, "error": f"HTTP {e.code}: {e.reason}"}
    except Exception as e:
        return {"ok": False, "error": f"Browser service unreachable: {e}"}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True)
    ap.add_argument("--server-url", default="")
    ap.add_argument("--token", default="")
    ap.add_argument("--provider", default="")
    ap.add_argument("--allow-hireframe-browser", action="store_true")
    args = ap.parse_args()

    tools_list = [{"name": n, "description": d, "inputSchema": s} for n, d, s in TOOL_DEFS]

    for line in sys.stdin:
        raw = line.strip()
        if not raw:
            continue
        try:
            req = json.loads(raw)
        except Exception:
            continue
        req_id = req.get("id")
        method = req.get("method")
        params = req.get("params") or {}

        if method == "notifications/initialized":
            continue
        if method == "initialize":
            resp = {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {"tools": {}},
                    "serverInfo": {"name": "hireframe-browser", "version": "0.19.0"},
                },
            }
        elif method == "ping":
            resp = {"jsonrpc": "2.0", "id": req_id, "result": {}}
        elif method == "tools/list":
            resp = {"jsonrpc": "2.0", "id": req_id, "result": {"tools": tools_list}}
        elif method == "tools/call":
            tname = params.get("name") or ""
            targs = params.get("arguments") or {}
            try:
                if args.server_url:
                    out = _dispatch_http(args.server_url, args.token, tname, targs, args.provider, args.allow_hireframe_browser)
                else:
                    out = browser_service.call_tool(args.data, tname, args=targs, provider=args.provider, allow_hireframe_browser=args.allow_hireframe_browser)
            except Exception as e:
                out = {"ok": False, "error": str(e)}
            resp = {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(out, ensure_ascii=False)}],
                    "isError": not bool(out.get("ok")),
                },
            }
        else:
            if req_id is None:
                continue
            resp = {"jsonrpc": "2.0", "id": req_id, "error": {"code": -32601, "message": "Method not found: %s" % method}}

        sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
        sys.stdout.flush()


if __name__ == "__main__":
    main()
