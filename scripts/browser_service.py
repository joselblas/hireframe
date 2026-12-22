#!/usr/bin/env python3
"""Shared provider-independent Hireframe Browser Service.

Owns the single persistent browser connection, tab identity, navigation tracking,
human-verification pauses, and session state ($DATA_DIR/browser-session.json).
"""
import base64
import json
import uuid
from datetime import datetime, timezone
from pathlib import Path

import browser_runtime
import hfcore

CONNECTION_MODES = (
    "user_chrome_extension",
    "user_chrome_cdp",
    "hireframe_managed_browser",
)

BROWSER_TOOLS = (
    "browser_status",
    "browser_list_tabs",
    "browser_get_tab",
    "browser_select_tab",
    "browser_navigate",
    "browser_snapshot",
    "browser_screenshot",
    "browser_click",
    "browser_type",
    "browser_fill",
    "browser_select_option",
    "browser_upload_file",
    "browser_wait",
    "browser_back",
    "browser_forward",
)


def _now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _session_path(data_dir):
    return Path(data_dir) / "browser-session.json"


def load_session(data_dir):
    p = _session_path(data_dir)
    if p.is_file():
        try:
            d = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(d, dict):
                return d
        except Exception:
            pass
    return {
        "session_id": "bs-" + uuid.uuid4().hex[:10],
        "connection_mode": "none",
        "connected": False,
        "active_tab_id": None,
        "listing_tab_id": None,
        "form_tab_id": None,
        "form_url": "",
        "human_verification_required": False,
        "challenge_reason": "",
        "last_provider": "",
        "tabs": [],
        "updated_at": _now(),
    }


def save_session(data_dir, sess):
    sess["updated_at"] = _now()
    hfcore.write_text_atomic(str(_session_path(data_dir)), json.dumps(sess, indent=2, ensure_ascii=False))
    return sess


def _settings(data_dir):
    sp = Path(data_dir) / "settings.json"
    if sp.is_file():
        try:
            return json.loads(sp.read_text(encoding="utf-8")) or {}
        except Exception:
            pass
    return {}


def ensure_connected(data_dir, allow_hireframe_browser=False):
    st = browser_runtime.BROWSER.status(data_dir)
    if st.get("active"):
        m = st.get("mode") or ""
        cm = "user_chrome_cdp" if m == "cdp" else "hireframe_managed_browser"
        return True, cm, ""
    cfg = _settings(data_dir)
    mode = cfg.get("browser_mode") or ("hireframe_browser" if allow_hireframe_browser else "my_browser")
    cdp_url = cfg.get("cdp_url") or "http://127.0.0.1:9222"
    if mode == "my_browser" and not allow_hireframe_browser:
        cdp = browser_runtime.detect_cdp(cdp_url)
        if not cdp.get("available"):
            return False, "user_chrome_cdp", (
                "Chrome remote debugging is not active on %s. "
                "Start Chrome with --remote-debugging-port=9222 or use Claude in Chrome (user_chrome_extension)." % cdp_url
            )
        browser_runtime.BROWSER.start(data_dir, headless=False, cdp_url=cdp_url, agent_id="browser_service")
        return True, "user_chrome_cdp", ""
    browser_runtime.BROWSER.start(data_dir, headless=True, agent_id="browser_service")
    return True, "hireframe_managed_browser", ""


def call_tool(data_dir, name, args=None, provider="", allow_hireframe_browser=False):
    args = dict(args or {})
    sess = load_session(data_dir)
    if provider:
        sess["last_provider"] = str(provider)

    if name == "browser_status":
        st = browser_runtime.BROWSER.status(data_dir)
        cfg = _settings(data_dir)
        cdp_url = cfg.get("cdp_url") or "http://127.0.0.1:9222"
        cdp = browser_runtime.detect_cdp(cdp_url)
        active = bool(st.get("active"))
        session_lost = bool(not active and (sess.get("connected") or sess.get("session_lost")) and sess.get("form_tab_id") is not None)
        cm = ("user_chrome_cdp" if st.get("mode") == "cdp" else "hireframe_managed_browser") if active else (
            "user_chrome_cdp" if (cfg.get("browser_mode") == "my_browser" and cdp.get("available")) else (
                "hireframe_managed_browser" if allow_hireframe_browser else "none"
            )
        )
        sess["connected"] = active
        sess["session_lost"] = session_lost
        sess["connection_mode"] = cm
        save_session(data_dir, sess)
        return {
            "ok": True,
            "connected": active,
            "session_lost": session_lost,
            "lost_reason": "Previous browser session is no longer active (service restarted or browser closed)." if session_lost else "",
            "connection_mode": cm,
            "controlled_browser": "User Chrome (CDP)" if cm == "user_chrome_cdp" else ("Hireframe-managed Playwright Chromium" if cm == "hireframe_managed_browser" else "Disconnected"),
            "browser_mode": cfg.get("browser_mode") or "my_browser",
            "cdp": cdp,
            "tabs": sess.get("tabs") or [],
            "session": sess,
        }

    st_now = browser_runtime.BROWSER.status(data_dir)
    if not st_now.get("active") and (sess.get("connected") or sess.get("session_lost")) and sess.get("form_tab_id") is not None and name != "browser_navigate":
        sess["connected"] = False
        sess["session_lost"] = True
        save_session(data_dir, sess)
        return {
            "ok": False,
            "session_lost": True,
            "error": "Previous browser session was lost; reopen or call browser_navigate explicitly to start a fresh session.",
            "session": sess,
        }

    ok, conn_mode, err = ensure_connected(data_dir, allow_hireframe_browser=allow_hireframe_browser)
    if not ok:
        sess["connected"] = False
        sess["connection_mode"] = conn_mode
        save_session(data_dir, sess)
        return {"ok": False, "error": err, "session": sess}

    sess["connected"] = True
    sess["connection_mode"] = conn_mode

    if sess.get("human_verification_required") and name not in ("browser_list_tabs", "browser_get_tab", "browser_select_tab", "browser_snapshot", "browser_screenshot"):
        return {
            "ok": False,
            "human_verification_required": True,
            "error": sess.get("challenge_reason") or "Human verification required in browser.",
            "session": sess,
        }

    try:
        if name == "browser_list_tabs":
            res = browser_runtime.BROWSER._get(data_dir).rpc("list_tabs", {})
            sess["tabs"] = res.get("tabs") or []
            act = next((t for t in sess["tabs"] if t.get("active")), None)
            if act:
                sess["active_tab_id"] = act.get("tab_id")
            save_session(data_dir, sess)
            return {"ok": True, "tabs": sess["tabs"], "session": sess}

        if name == "browser_get_tab":
            res = browser_runtime.BROWSER._get(data_dir).rpc("get_tab", {"tab_id": args.get("tab_id")})
            save_session(data_dir, sess)
            return {"ok": True, **res}

        if name == "browser_select_tab":
            res = browser_runtime.BROWSER._get(data_dir).rpc("select_tab", {"tab_id": args.get("tab_id", 0)})
            sess["active_tab_id"] = res.get("tab_id")
            save_session(data_dir, sess)
            return {"ok": True, **res}

        if name == "browser_navigate":
            res = browser_runtime.BROWSER._get(data_dir).rpc("navigate", {"url": args.get("url", ""), "tab_id": args.get("tab_id")})
            sess["active_tab_id"] = res.get("tab_id")
            sess["session_lost"] = False
            if res.get("human_verification_required"):
                sess["human_verification_required"] = True
                sess["challenge_reason"] = res.get("challenge_reason") or "Human verification required."
            else:
                sess["human_verification_required"] = False
                sess["challenge_reason"] = ""
            save_session(data_dir, sess)
            return {"ok": True, **res}

        if name == "browser_snapshot":
            if args.get("tab_id") is not None:
                browser_runtime.BROWSER._get(data_dir).rpc("select_tab", {"tab_id": args.get("tab_id")})
            res = browser_runtime.BROWSER._get(data_dir).rpc("inspect", {})
            tab_info = browser_runtime.BROWSER._get(data_dir).rpc("get_tab", {})
            if tab_info.get("human_verification_required"):
                sess["human_verification_required"] = True
                sess["challenge_reason"] = tab_info.get("challenge_reason") or "Human verification required."
            save_session(data_dir, sess)
            return {"ok": True, **tab_info, **res}

        if name == "browser_screenshot":
            if args.get("tab_id") is not None:
                browser_runtime.BROWSER._get(data_dir).rpc("select_tab", {"tab_id": args.get("tab_id")})
            res = browser_runtime.BROWSER._get(data_dir).rpc("snapshot", {})
            out_path = Path(data_dir) / "logs" / ("screenshot-%s.png" % uuid.uuid4().hex[:8])
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_bytes(base64.b64decode(res.get("png_b64") or ""))
            return {"ok": True, "path": str(out_path)}

        if name == "browser_click":
            res = browser_runtime.BROWSER._get(data_dir).rpc("click", {"selector": args.get("selector", ""), "tab_id": args.get("tab_id")})
            if res.get("new_tab_id") is not None:
                if sess.get("listing_tab_id") is None:
                    sess["listing_tab_id"] = res.get("tab_id")
                sess["form_tab_id"] = res.get("new_tab_id")
                sess["form_url"] = res.get("new_tab_url") or ""
                sess["active_tab_id"] = res.get("new_tab_id")
            save_session(data_dir, sess)
            return {"ok": True, **res}

        if name == "browser_type":
            res = browser_runtime.BROWSER._get(data_dir).rpc("type", {"selector": args.get("selector", ""), "text": args.get("text", ""), "tab_id": args.get("tab_id")})
            return {"ok": True, **res}

        if name == "browser_fill":
            if args.get("tab_id") is not None:
                browser_runtime.BROWSER._get(data_dir).rpc("select_tab", {"tab_id": args.get("tab_id")})
            res = browser_runtime.BROWSER._get(data_dir).rpc("fill", {"selector": args.get("selector", ""), "value": args.get("value", ""), "frame_index": args.get("frame_index", 0)})
            return {"ok": True, **res}

        if name == "browser_select_option":
            res = browser_runtime.BROWSER._get(data_dir).rpc("select_option", {"selector": args.get("selector", ""), "value": args.get("value", ""), "tab_id": args.get("tab_id")})
            return {"ok": True, **res}

        if name == "browser_upload_file":
            if args.get("tab_id") is not None:
                browser_runtime.BROWSER._get(data_dir).rpc("select_tab", {"tab_id": args.get("tab_id")})
            res = browser_runtime.BROWSER._get(data_dir).rpc("upload_file", {"selector": args.get("selector", ""), "file_path": args.get("file_path", ""), "frame_index": args.get("frame_index", 0)})
            return {"ok": True, **res}

        if name == "browser_wait":
            res = browser_runtime.BROWSER._get(data_dir).rpc("wait", {"selector": args.get("selector", ""), "timeout_ms": args.get("timeout_ms", 1500), "tab_id": args.get("tab_id")})
            return {"ok": True, **res}

        if name == "browser_back":
            if args.get("tab_id") is not None:
                browser_runtime.BROWSER._get(data_dir).rpc("select_tab", {"tab_id": args.get("tab_id")})
            res = browser_runtime.BROWSER._get(data_dir).rpc("back", {})
            return {"ok": True, **res}

        if name == "browser_forward":
            if args.get("tab_id") is not None:
                browser_runtime.BROWSER._get(data_dir).rpc("select_tab", {"tab_id": args.get("tab_id")})
            res = browser_runtime.BROWSER._get(data_dir).rpc("forward", {})
            return {"ok": True, **res}

        return {"ok": False, "error": "Unknown browser tool: %s" % name}
    except Exception as e:
        return {"ok": False, "error": str(e)}
