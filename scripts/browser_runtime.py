#!/usr/bin/env python3
"""Controlled Playwright browser runtime for Hireframe agents and Workspace Surface.
Standard library only, Python 3.8+.

Launches scripts/browser_worker.py in the detected Playwright Python interpreter
with an isolated persistent profile inside $DATA_DIR/browser-profile/.
Never exposes cookies, storageState, tokens, or passwords to models.
"""
import atexit
import base64
import json
import os
import re
import shutil
import subprocess
import sys
import threading
import urllib.request
import uuid
from datetime import datetime
from pathlib import Path
from urllib.parse import urlsplit

import automation
import hfcore
import hireframe

WORKER_PATH = Path(__file__).resolve().parent / "browser_worker.py"

SENSITIVE_FIELD_RE = re.compile(
    r"(password|passwd|pwd|passcode|otp|2fa|mfa|pin|cvv|cvc|card[-_ ]?num|credit|ssn|passport|secret|token|api[-_ ]?key)",
    re.I,
)
JUDGEMENT_FIELD_RE = re.compile(
    r"(salary|compensation|expected.*pay|gap|consent|gdpr|agree|terms|disability|veteran|gender|race|ethnicity|visa|sponsorship|authorized|citizenship|why.*company|cover.*letter)",
    re.I,
)
SUBMIT_TARGET_RE = re.compile(
    r'(type\s*=\s*["\']?submit|\bsubmit\b|\bapply\b|\benviar\b|\bpostular\b|\bsolicitar\b|\bsend\b|\bconfirm\b|\bpay\b|\bpagar\b|\bcheckout\b|\bpurchase\b|create[-_ ]?account|sign[-_ ]?up|\bregister\b|\bdelete\b)',
    re.I,
)

_RUNTIME_CACHE = {"ts": 0.0, "val": None}
_RUNTIME_LOCK = threading.Lock()


class BrowserRuntimeError(RuntimeError):
    def __init__(self, message, error_code="browser_error", action_blocked=None):
        super().__init__(message)
        self.error_code = error_code
        self.action_blocked = action_blocked


def _now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _candidate_pythons():
    seen = set()
    out = []

    def add(p):
        if not p:
            return
        sp = str(p).strip()
        if not sp or sp in seen:
            return
        if os.path.exists(sp) and os.access(sp, os.X_OK):
            seen.add(sp)
            out.append(sp)

    add(os.environ.get("HIREFRAME_BROWSER_PYTHON"))
    add(sys.executable)
    pw_bin = shutil.which("playwright")
    if pw_bin:
        try:
            first = Path(pw_bin).read_text(encoding="utf-8", errors="ignore").splitlines()[0]
            if first.startswith("#!"):
                parts = first[2:].strip().split()
                if parts:
                    if parts[0].endswith("/env") and len(parts) > 1:
                        add(shutil.which(parts[1]))
                    else:
                        add(parts[0])
        except OSError:
            pass
    add("/opt/homebrew/opt/python@3.12/bin/python3.12")
    for name in ("python3.12", "python3.11", "python3.10"):
        add(shutil.which(name))
    return out


def detect_runtime(force=False):
    """Detect whether Playwright is usable in any local Python interpreter."""
    import time
    now = time.monotonic()
    with _RUNTIME_LOCK:
        if not force and _RUNTIME_CACHE["val"] is not None and (now - _RUNTIME_CACHE["ts"]) < 60.0:
            return dict(_RUNTIME_CACHE["val"])

    sys_browsers = hireframe.browsers()
    found_py = None
    last_err = ""
    for py in _candidate_pythons():
        try:
            proc = subprocess.run(
                [py, "-c", "import playwright.sync_api; print('OK')"],
                capture_output=True,
                text=True,
                timeout=3.5,
            )
            if proc.returncode == 0 and "OK" in (proc.stdout or ""):
                found_py = py
                break
            last_err = (proc.stderr or proc.stdout or "").strip()[:160]
        except Exception as e:
            last_err = str(e)[:160]

    if found_py:
        res = {
            "available": True,
            "engine": "playwright-chromium",
            "python": found_py,
            "reason": "",
            "install_hint": "",
            "system_browsers": sys_browsers,
        }
    else:
        res = {
            "available": False,
            "engine": "playwright-chromium",
            "python": "",
            "reason": last_err or "Playwright Python package was not found in available Python interpreters.",
            "install_hint": "Install Playwright (`pip install playwright && playwright install chromium`) or set HIREFRAME_BROWSER_PYTHON.",
            "system_browsers": sys_browsers,
        }

    res["cdp"] = detect_cdp()
    with _RUNTIME_LOCK:
        _RUNTIME_CACHE["ts"] = now
        _RUNTIME_CACHE["val"] = dict(res)
    return res


def detect_cdp(cdp_url="http://127.0.0.1:9222"):
    """Probe an existing local Chrome remote debugging endpoint (loopback only)."""
    raw = str(cdp_url or "http://127.0.0.1:9222").strip().rstrip("/")
    parsed = urlsplit(raw)
    host = (parsed.hostname or "").lower()
    instructions = (
        'Launch Chrome with remote debugging enabled: '
        '/Applications/Google\\ Chrome.app/Contents/MacOS/Google\\ Chrome --remote-debugging-port=9222'
    )
    if parsed.scheme not in ("http", "https") or host not in ("127.0.0.1", "localhost", "::1"):
        return {"available": False, "cdp_url": raw, "browser": "", "reason": "CDP URL must be loopback (127.0.0.1/localhost).", "instructions": instructions}
    try:
        with urllib.request.urlopen(raw + "/json/version", timeout=1.5) as r:
            info = json.loads(r.read().decode("utf-8"))
        return {
            "available": True,
            "cdp_url": raw,
            "browser": info.get("Browser") or "Chrome",
            "reason": "",
            "instructions": instructions,
        }
    except Exception as e:
        return {
            "available": False,
            "cdp_url": raw,
            "browser": "",
            "reason": "No Chrome remote debugging endpoint detected on %s (%s)." % (raw, str(e)[:80]),
            "instructions": instructions,
        }


def validate_url(url, blocked_port=None):
    """Validate URL scheme and prevent navigating into Hireframe's own API server."""
    raw = str(url or "").strip()
    if not raw:
        raise BrowserRuntimeError("URL is required.", error_code="invalid_url")
    if raw == "about:blank":
        return raw
    parsed = urlsplit(raw)
    scheme = (parsed.scheme or "").lower()
    if scheme not in ("http", "https"):
        raise BrowserRuntimeError("Only http://, https://, or about:blank URLs are allowed.", error_code="invalid_url")
    if not parsed.netloc:
        raise BrowserRuntimeError("URL must include a host.", error_code="invalid_url")
    if blocked_port is not None:
        host = (parsed.hostname or "").lower()
        try:
            port = parsed.port
        except ValueError:
            port = None
        if host in ("127.0.0.1", "localhost", "::1") and port == int(blocked_port):
            raise BrowserRuntimeError("Navigating to Hireframe's local server port is blocked.", error_code="blocked_url")
    return raw


def _is_sensitive_field(selector, field_meta=None):
    parts = [str(selector or "")]
    if isinstance(field_meta, dict):
        for k in ("type", "name", "label", "placeholder", "selector"):
            if field_meta.get(k):
                parts.append(str(field_meta[k]))
    return bool(SENSITIVE_FIELD_RE.search(" ".join(parts)))


def is_sensitive_field(selector, field_meta=None):
    return _is_sensitive_field(selector, field_meta=field_meta)


def is_judgement_field(selector, field_meta=None):
    parts = [str(selector or "")]
    if isinstance(field_meta, dict):
        for k in ("type", "name", "label", "placeholder", "selector"):
            if field_meta.get(k):
                parts.append(str(field_meta[k]))
    return bool(JUDGEMENT_FIELD_RE.search(" ".join(parts)))


def _is_submit_target(selector, text="", field_meta=None):
    parts = [str(selector or ""), str(text or "")]
    if isinstance(field_meta, dict):
        if field_meta.get("is_submit"):
            return True
        for k in ("type", "name", "label", "value", "selector"):
            if field_meta.get(k):
                parts.append(str(field_meta[k]))
    return bool(SUBMIT_TARGET_RE.search(" ".join(parts)))


class _Session:
    def __init__(self, data_dir, blocked_port=None):
        self.data_dir = Path(data_dir)
        self.profile_dir = self.data_dir / "browser-profile"
        self.blocked_port = blocked_port
        self.proc = None
        self.io_lock = threading.Lock()
        self.status = "idle"
        self.control_mode = "user"
        self.headless = False
        self.connection_mode = "isolated_profile"
        self.url = ""
        self.title = ""
        self.task_id = ""
        self.agent_id = ""
        self.attention_reason = ""
        self.last_error = ""
        self.last_inspect = None
        self.updated_at = _now()

    def to_dict(self):
        alive = bool(self.proc and self.proc.poll() is None)
        return {
            "active": alive,
            "status": self.status if alive or self.status in ("error", "closed") else "idle",
            "control_mode": self.control_mode,
            "headless": self.headless,
            "connection_mode": self.connection_mode,
            "url": self.url,
            "title": self.title,
            "task_id": self.task_id,
            "agent_id": self.agent_id,
            "attention_reason": self.attention_reason,
            "last_error": self.last_error,
            "profile_dir": "browser-profile",
            "last_inspect": self.last_inspect,
            "updated_at": self.updated_at,
        }

    def rpc(self, cmd, args=None, timeout=30.0):
        with self.io_lock:
            if not self.proc or self.proc.poll() is not None:
                raise BrowserRuntimeError("Browser session is not running.", error_code="not_running")
            req_id = uuid.uuid4().hex[:10]
            payload = json.dumps({"id": req_id, "cmd": cmd, "args": args or {}}, ensure_ascii=False) + "\n"
            try:
                self.proc.stdin.write(payload)
                self.proc.stdin.flush()
            except (OSError, BrokenPipeError) as e:
                self.status = "error"
                self.last_error = "Browser worker pipe closed: %s" % e
                raise BrowserRuntimeError(self.last_error, error_code="worker_closed")

            result_holder = {}
            err_holder = {}

            def _read():
                try:
                    line = self.proc.stdout.readline()
                    result_holder["line"] = line
                except Exception as exc:
                    err_holder["err"] = exc

            t = threading.Thread(target=_read, daemon=True)
            t.start()
            t.join(timeout)
            if t.is_alive():
                raise BrowserRuntimeError("Browser command '%s' timed out." % cmd, error_code="timeout")
            if "err" in err_holder:
                raise BrowserRuntimeError(str(err_holder["err"]), error_code="worker_read_error")
            raw = (result_holder.get("line") or "").strip()
            if not raw:
                self.status = "error"
                self.last_error = "Browser worker exited unexpectedly."
                raise BrowserRuntimeError(self.last_error, error_code="worker_exited")
            try:
                resp = json.loads(raw)
            except ValueError:
                raise BrowserRuntimeError("Invalid JSON response from browser worker.", error_code="worker_bad_json")
            if not resp.get("ok"):
                raise BrowserRuntimeError(resp.get("error") or "Browser command failed.", error_code="command_failed")
            return resp.get("result") or {}


class BrowserSessionManager:
    """Thread-safe manager for persistent per-workspace Playwright sessions."""

    def __init__(self):
        self._lock = threading.Lock()
        self._sessions = {}

    def _key(self, data_dir):
        return str(Path(data_dir).resolve())

    def _get(self, data_dir):
        k = self._key(data_dir)
        with self._lock:
            return self._sessions.get(k)

    def _get_or_create(self, data_dir, blocked_port=None):
        k = self._key(data_dir)
        with self._lock:
            s = self._sessions.get(k)
            if s is None:
                s = _Session(data_dir, blocked_port=blocked_port)
                self._sessions[k] = s
            elif blocked_port is not None:
                s.blocked_port = blocked_port
            return s

    def status(self, data_dir):
        s = self._get(data_dir)
        if not s:
            return {
                "active": False,
                "status": "idle",
                "control_mode": "user",
                "headless": False,
                "url": "",
                "title": "",
                "task_id": "",
                "agent_id": "",
                "attention_reason": "",
                "last_error": "",
                "profile_dir": "browser-profile",
                "last_inspect": None,
                "updated_at": "",
            }
        return s.to_dict()

    def _check_agent_gate(self, data_dir, s, actor, action_name):
        if actor == "user":
            return
        auto = automation.load_automation(data_dir)
        if auto.get("paused"):
            raise BrowserRuntimeError("All agents are currently paused.", error_code="agents_paused")
        if s.status == "paused":
            raise BrowserRuntimeError("Browser session is paused.", error_code="session_paused")
        if s.status == "waiting_user" or s.control_mode == "user":
            raise BrowserRuntimeError(
                s.attention_reason or "Browser is currently under user control.",
                error_code="waiting_user",
            )
        if action_name == "fill":
            perm = (auto.get("permissions") or {}).get("fill_application_forms", "disabled")
            if perm == "disabled":
                raise BrowserRuntimeError(
                    "Form filling ('fill_application_forms') is disabled in Automation permissions.",
                    error_code="permission_disabled",
                )

    def start(self, data_dir, headless=False, url=None, task_id="", agent_id="", blocked_port=None, cdp_url=None, require_authenticated=False):
        data_dir = Path(data_dir)
        s = self._get_or_create(data_dir, blocked_port=blocked_port)
        if s.proc and s.proc.poll() is None:
            if task_id:
                s.task_id = str(task_id)
            if agent_id:
                s.agent_id = str(agent_id)
            if url:
                return self.navigate(data_dir, url, actor="user")
            return s.to_dict()

        worker_override = os.environ.get("HIREFRAME_BROWSER_WORKER")
        if require_authenticated and not worker_override:
            if not cdp_url:
                raise BrowserRuntimeError(
                    "Authenticated Chrome session required, but no Chrome CDP URL was provided.",
                    error_code="authenticated_browser_unavailable",
                )
            cdp_info = detect_cdp(cdp_url)
            if not cdp_info.get("available"):
                raise BrowserRuntimeError(
                    cdp_info.get("reason") or "Existing Chrome CDP session is not available.",
                    error_code="authenticated_browser_unavailable",
                )

        if worker_override:
            worker_script = Path(worker_override)
            py_exe = os.environ.get("HIREFRAME_BROWSER_WORKER_PYTHON") or sys.executable
        else:
            rt = detect_runtime()
            if not rt["available"]:
                raise BrowserRuntimeError(rt["reason"], error_code="runtime_unavailable")
            worker_script = WORKER_PATH
            py_exe = rt["python"]

        if cdp_url:
            cmd = [py_exe, str(worker_script), "--cdp-url", str(cdp_url)]
            s.connection_mode = "cdp_existing_chrome"
        else:
            s.profile_dir.mkdir(parents=True, exist_ok=True)
            cmd = [py_exe, str(worker_script), "--profile", str(s.profile_dir)]
            if headless:
                cmd.append("--headless")
            s.connection_mode = "isolated_profile"
        try:
            s.proc = subprocess.Popen(
                cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                bufsize=1,
            )
            s.rpc("ping", timeout=15.0)
        except Exception as e:
            if s.proc and s.proc.poll() is None:
                try:
                    s.proc.terminate()
                except OSError:
                    pass
            s.proc = None
            s.status = "error"
            s.last_error = str(e)[:240]
            raise BrowserRuntimeError(s.last_error, error_code="start_failed")

        s.headless = bool(headless)
        s.status = "ready"
        s.control_mode = "agent" if agent_id else "user"
        s.task_id = str(task_id or "")
        s.agent_id = str(agent_id or "")
        s.attention_reason = ""
        s.last_error = ""
        s.updated_at = _now()
        hfcore.log(data_dir, agent_id or "user", "browser start", "headless=%s" % bool(headless), "browser-profile")
        if url:
            return self.navigate(data_dir, url, actor=agent_id or "user")
        return s.to_dict()

    def navigate(self, data_dir, url, actor="user"):
        s = self._get(data_dir)
        if not s or not s.proc or s.proc.poll() is not None:
            raise BrowserRuntimeError("Browser session is not running. Start it first.", error_code="not_running")
        self._check_agent_gate(data_dir, s, actor, "navigate")
        clean_url = validate_url(url, blocked_port=s.blocked_port)
        s.status = "busy"
        res = s.rpc("navigate", {"url": clean_url}, timeout=30.0)
        s.url = res.get("url") or clean_url
        s.title = res.get("title") or ""
        s.status = "ready"
        s.attention_reason = ""
        s.updated_at = _now()
        hfcore.log(data_dir, actor, "browser navigate", s.url[:200], "browser-profile")
        return s.to_dict()

    def nav_action(self, data_dir, action, actor="user"):
        if action not in ("back", "forward", "reload", "bring_to_front"):
            raise BrowserRuntimeError("Unsupported browser navigation action: %s" % action, error_code="invalid_action")
        s = self._get(data_dir)
        if not s or not s.proc or s.proc.poll() is not None:
            raise BrowserRuntimeError("Browser session is not running.", error_code="not_running")
        res = s.rpc(action, {}, timeout=20.0)
        if res.get("url"):
            s.url = res["url"]
        if res.get("title") is not None:
            s.title = res["title"]
        s.updated_at = _now()
        return s.to_dict()

    def inspect(self, data_dir, actor="user"):
        s = self._get(data_dir)
        if not s or not s.proc or s.proc.poll() is not None:
            raise BrowserRuntimeError("Browser session is not running.", error_code="not_running")
        self._check_agent_gate(data_dir, s, actor, "inspect")
        res = s.rpc("inspect", {}, timeout=20.0)
        s.url = res.get("url") or s.url
        s.title = res.get("title") or s.title
        s.last_inspect = res
        sigs = res.get("signals") or {}
        if sigs.get("captcha_detected") or sigs.get("login_detected"):
            s.status = "waiting_user"
            s.control_mode = "user"
            s.attention_reason = (
                "CAPTCHA or verification detected. Complete it manually in the browser window, then return control."
                if sigs.get("captcha_detected")
                else "Login screen detected. Sign in manually in the browser window, then return control."
            )
        else:
            s.status = "ready"
        s.updated_at = _now()
        hfcore.log(data_dir, actor, "browser inspect", s.url[:200], "browser-profile")
        return {"session": s.to_dict(), "inspection": res}

    def fill(self, data_dir, selector, value, actor="agent", field_meta=None, frame_index=0):
        s = self._get(data_dir)
        if not s or not s.proc or s.proc.poll() is not None:
            raise BrowserRuntimeError("Browser session is not running.", error_code="not_running")
        self._check_agent_gate(data_dir, s, actor, "fill")
        sel = str(selector or "").strip()
        if not sel:
            raise BrowserRuntimeError("Field selector is required.", error_code="invalid_selector")
        if _is_sensitive_field(sel, field_meta=field_meta):
            hfcore.log(data_dir, actor, "browser fill blocked", "sensitive field: %s" % sel[:80], "browser-profile")
            raise BrowserRuntimeError(
                "Sensitive fields (passwords, OTP, payment, tokens) cannot be filled by automation.",
                error_code="sensitive_field_blocked",
                action_blocked="enter_password",
            )
        res = s.rpc("fill", {"selector": sel, "value": str(value or ""), "frame_index": int(frame_index or 0)}, timeout=15.0)
        s.updated_at = _now()
        # Never log field values
        hfcore.log(data_dir, actor, "browser fill", "selector=%s" % sel[:100], "browser-profile")
        return {"session": s.to_dict(), "result": res}

    def click(self, data_dir, selector, actor="agent", text="", field_meta=None):
        s = self._get(data_dir)
        if not s or not s.proc or s.proc.poll() is not None:
            raise BrowserRuntimeError("Browser session is not running.", error_code="not_running")
        self._check_agent_gate(data_dir, s, actor, "click")
        sel = str(selector or "").strip()
        if not sel:
            raise BrowserRuntimeError("Click selector is required.", error_code="invalid_selector")
        if actor != "user" and _is_submit_target(sel, text=text, field_meta=field_meta):
            hfcore.log(data_dir, actor, "browser submit blocked", "selector=%s" % sel[:80], "browser-profile")
            raise BrowserRuntimeError(
                "Submitting applications or irreversible actions always require explicit human action.",
                error_code="explicit_approval_required",
                action_blocked="submit_application",
            )
        res = s.rpc("click", {"selector": sel}, timeout=15.0)
        if res.get("url"):
            s.url = res["url"]
        if res.get("title") is not None:
            s.title = res["title"]
        s.updated_at = _now()
        hfcore.log(data_dir, actor, "browser click", "selector=%s" % sel[:100], "browser-profile")
        return {"session": s.to_dict(), "result": res}

    def new_tab(self, data_dir, url="about:blank", actor="user"):
        s = self._get(data_dir)
        if not s or not s.proc or s.proc.poll() is not None:
            raise BrowserRuntimeError("Browser session is not running.", error_code="not_running")
        self._check_agent_gate(data_dir, s, actor, "navigate")
        clean_url = validate_url(url, blocked_port=s.blocked_port)
        res = s.rpc("new_tab", {"url": clean_url}, timeout=30.0)
        s.url = res.get("url") or clean_url
        s.title = res.get("title") or ""
        s.updated_at = _now()
        hfcore.log(data_dir, actor, "browser new tab", s.url[:200], "browser-profile")
        return {"session": s.to_dict(), "tab": res}

    def list_tabs(self, data_dir):
        s = self._get(data_dir)
        if not s or not s.proc or s.proc.poll() is not None:
            raise BrowserRuntimeError("Browser session is not running.", error_code="not_running")
        return s.rpc("list_tabs", {}, timeout=10.0)

    def switch_tab(self, data_dir, tab_index):
        s = self._get(data_dir)
        if not s or not s.proc or s.proc.poll() is not None:
            raise BrowserRuntimeError("Browser session is not running.", error_code="not_running")
        res = s.rpc("switch_tab", {"tab_index": int(tab_index)}, timeout=10.0)
        s.url = res.get("url") or s.url
        s.title = res.get("title") or s.title
        s.updated_at = _now()
        return {"session": s.to_dict(), "tab": res}

    def upload_file(self, data_dir, selector, file_path, actor="agent", frame_index=0):
        data_dir = Path(data_dir)
        s = self._get(data_dir)
        if not s or not s.proc or s.proc.poll() is not None:
            raise BrowserRuntimeError("Browser session is not running.", error_code="not_running")
        self._check_agent_gate(data_dir, s, actor, "fill")
        cv_root = (data_dir / "cv").resolve()
        candidate = Path(file_path).resolve()
        if os.path.commonpath([str(cv_root), str(candidate)]) != str(cv_root) or not candidate.is_file():
            raise BrowserRuntimeError("Upload file must exist inside workspace cv/ directory.", error_code="invalid_upload_path")
        res = s.rpc("upload_file", {"selector": str(selector), "file_path": str(candidate), "frame_index": int(frame_index or 0)}, timeout=15.0)
        s.updated_at = _now()
        hfcore.log(data_dir, actor, "browser upload cv", candidate.name, "browser-profile")
        return {"session": s.to_dict(), "result": res}

    def export_pdf(self, data_dir, output_path):
        s = self._get(data_dir)
        if not s or not s.proc or s.proc.poll() is not None:
            raise BrowserRuntimeError("Browser session is not running.", error_code="not_running")
        return s.rpc("export_pdf", {"output_path": str(output_path)}, timeout=20.0)

    def render_html_pdf(self, data_dir, html, output_path):
        """Render HTML to a PDF in a throwaway page of the running session."""
        s = self._get(data_dir)
        if not s or not s.proc or s.proc.poll() is not None:
            raise BrowserRuntimeError("Browser session is not running.", error_code="not_running")
        return s.rpc("render_pdf", {"html": str(html), "output_path": str(output_path)}, timeout=40.0)

    def snapshot(self, data_dir):
        s = self._get(data_dir)
        if not s or not s.proc or s.proc.poll() is not None:
            raise BrowserRuntimeError("Browser session is not running.", error_code="not_running")
        res = s.rpc("snapshot", {}, timeout=15.0)
        b64 = res.get("png_b64") or ""
        if not b64:
            raise BrowserRuntimeError("Snapshot returned empty image.", error_code="snapshot_empty")
        return base64.b64decode(b64)

    def pause(self, data_dir):
        s = self._get(data_dir)
        if not s:
            return self.status(data_dir)
        s.status = "paused"
        s.updated_at = _now()
        hfcore.log(data_dir, "user", "browser pause", s.url[:160], "browser-profile")
        return s.to_dict()

    def resume(self, data_dir):
        s = self._get(data_dir)
        if not s or not s.proc or s.proc.poll() is not None:
            raise BrowserRuntimeError("Browser session is not running.", error_code="not_running")
        s.status = "ready"
        s.attention_reason = ""
        s.updated_at = _now()
        hfcore.log(data_dir, "user", "browser resume", s.url[:160], "browser-profile")
        return s.to_dict()

    def take_control(self, data_dir):
        s = self._get(data_dir)
        if not s:
            return self.status(data_dir)
        s.control_mode = "user"
        s.status = "waiting_user"
        s.attention_reason = "User took manual control of the browser."
        s.updated_at = _now()
        if s.proc and s.proc.poll() is None and not s.headless:
            try:
                s.rpc("bring_to_front", {}, timeout=5.0)
            except Exception:
                pass
        hfcore.log(data_dir, "user", "browser take control", s.url[:160], "browser-profile")
        return s.to_dict()

    def return_control(self, data_dir):
        s = self._get(data_dir)
        if not s or not s.proc or s.proc.poll() is not None:
            raise BrowserRuntimeError("Browser session is not running.", error_code="not_running")
        s.control_mode = "agent"
        s.status = "ready"
        s.attention_reason = ""
        s.updated_at = _now()
        hfcore.log(data_dir, "user", "browser return control", s.url[:160], "browser-profile")
        return s.to_dict()

    def stop(self, data_dir):
        k = self._key(data_dir)
        with self._lock:
            s = self._sessions.get(k)
        if not s:
            return self.status(data_dir)
        if s.proc and s.proc.poll() is None:
            try:
                s.rpc("close", {}, timeout=5.0)
            except Exception:
                pass
            try:
                s.proc.terminate()
                s.proc.wait(timeout=3.0)
            except Exception:
                try:
                    s.proc.kill()
                except Exception:
                    pass
        s.proc = None
        s.status = "closed"
        s.control_mode = "user"
        s.attention_reason = ""
        s.updated_at = _now()
        try:
            hfcore.log(data_dir, "user", "browser stop", s.url[:160], "browser-profile")
        except Exception:
            pass
        return s.to_dict()

    def stop_all(self):
        with self._lock:
            keys = list(self._sessions.keys())
        for k in keys:
            try:
                self.stop(k)
            except Exception:
                pass


BROWSER = BrowserSessionManager()
atexit.register(BROWSER.stop_all)
