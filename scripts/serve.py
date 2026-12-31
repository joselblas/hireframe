#!/usr/bin/env python3
"""Serve the hireframe dashboard on this computer and connect it to your private folder.

The dashboard opens with your tracker already loaded, in any browser. Nothing leaves
your computer: the server listens on 127.0.0.1 only.

Usage:
    python3 scripts/serve.py                 # folder from config, opens the browser
    python3 scripts/serve.py --data ~/x      # another folder
    python3 scripts/serve.py --no-open       # do not open the browser

Folder, in order: --data, $HIREFRAME_DATA, DATA_DIR in ~/.config/hireframe/config,
then ~/Documents/hireframe-private.

Safety:
- Listens on 127.0.0.1 only. Host and Origin headers must match, which blocks
  DNS rebinding and other sites calling the API.
- A random token is made at each start. The API answers only requests that carry it.
- Only a fixed list of files can be read. Only tracker.csv, its daily backups and
  settings.json (your dashboard choices) can be written as files. No paths from the request reach the disk.
- Chat packs (chatpack.py): the dashboard can ask for a text to paste into any chat, and
  send the answer back. Saving writes only career-context.md, profile.yml, sources.csv
  (new rows only), hooks.csv (placed_in) and new files in cv/, each with a backup first.
- Static files come only from app/ and design/brand/assets/.

Standard library only. Python 3.8 or later.
"""

import argparse
import hmac
import json
import mimetypes
mimetypes.add_type("font/woff2", ".woff2")
import os
import re
import secrets
import socket
import sys
import tempfile
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import parse_qs, unquote, urlsplit

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
import automation  # noqa: E402
import browser_runtime
import browser_service  # noqa: E402
import cache_store  # noqa: E402
import chatpack  # noqa: E402
import cli_agent_runner  # noqa: E402
import concierge  # noqa: E402
import cv_import  # noqa: E402
import ai_switch  # noqa: E402
import daily_engine  # noqa: E402
import free_starter  # noqa: E402
import notifier  # noqa: E402
import os_scheduler  # noqa: E402
import provider_setup  # noqa: E402
import remote_ai  # noqa: E402
import review_queue  # noqa: E402
import agent_sessions
import agent_workflows
import csv
import cv_generator
import email_sweep


def _discover_mailbox_sources(inbox_dir):
    """Find exported email files (.eml, .emlx, .mbox, .txt) and Apple Mail .mbox bundle 'mbox' files."""
    if not inbox_dir.exists():
        return []
    found = []
    for root, dirs, files in os.walk(inbox_dir):
        dirs[:] = sorted(d for d in dirs if not d.startswith("."))
        for fn in sorted(files):
            if fn.startswith(".") or fn == "table_of_contents":
                continue
            p = Path(root) / fn
            if p.suffix.lower() in (".eml", ".emlx", ".mbox", ".txt") or fn.lower() == "mbox":
                found.append(p)
    return sorted(found)
import hfcore  # noqa: E402
import hireframe  # noqa: E402
import profile_store  # noqa: E402
import providers  # noqa: E402
import receptionist  # noqa: E402
import recipes  # noqa: E402
import router  # noqa: E402
import scheduler  # noqa: E402
import secrets_store  # noqa: E402
import task_store  # noqa: E402
import usage
import web_intel  # noqa: E402
import workspace_docs  # noqa: E402
import workspace_state  # noqa: E402
CONFIG = Path.home() / ".config" / "hireframe" / "config"
DEFAULT_DATA = Path.home() / "Documents" / "hireframe-private"
DEFAULT_PORT = 8765

READABLE = ("tracker.csv", "proposals.csv", "fit-proposals.csv", "career-vault.md", "hooks.csv",
            "today.json", "activity.csv", "shortlist.csv", "candidates.csv", "settings.json", "dreams.csv",
            "automation.json", "usage-limits.json")
WRITABLE = ("tracker.csv", "settings.json", "dreams.csv")
BACKUP = re.compile(r"^tracker\.before-dashboard-\d{4}-\d{2}-\d{2}\.csv$")
STATIC = {"/app/": REPO / "app", "/design/": REPO / "design", "/story/": REPO / "story"}
MAX_BODY = 5 * 1024 * 1024


def app_version():
    """Installed app version: set by the desktop shell from its build metadata,
    else read from tauri.conf.json (dev/browser mode)."""
    v = (os.environ.get("HIREFRAME_APP_VERSION") or "").strip()
    if v:
        return v
    try:
        conf = Path(__file__).resolve().parent.parent / "desktop" / "src-tauri" / "tauri.conf.json"
        return str(json.loads(conf.read_text(encoding="utf-8"))["version"])
    except Exception:
        return "unknown"


def can_read(name):
    return name in READABLE or bool(BACKUP.match(name))


def can_write(name):
    return name in WRITABLE or bool(BACKUP.match(name))


def read_config():
    try:
        for line in CONFIG.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if line.startswith("DATA_DIR="):
                return line.split("=", 1)[1].strip().strip('"').strip("'")
    except OSError:
        pass
    return None


def resolve_data(flag):
    return hfcore.data_dir(flag)


def mtime_ms(path):
    return os.stat(path).st_mtime_ns // 1_000_000


def write_atomic(path, data):
    fd, tmp = tempfile.mkstemp(prefix=".hireframe-", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        if path.exists():
            os.chmod(tmp, os.stat(path).st_mode & 0o777)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


class Handler(BaseHTTPRequestHandler):
    server_version = "hireframe"
    sys_version = ""

    # Set on the class by main()
    data_dir = None
    token = ""
    port = 0

    def log_message(self, fmt, *args):
        # Quiet by default; never log the token in a URL.
        if os.environ.get("HIREFRAME_DEBUG"):
            sys.stderr.write("%s %s\n" % (self.command, urlsplit(self.path).path))

    # ---------- helpers ----------
    def allowed_hosts(self):
        return {"127.0.0.1:%d" % self.port, "localhost:%d" % self.port}

    def host_ok(self):
        return (self.headers.get("Host") or "").lower() in self.allowed_hosts()

    def origin_ok(self):
        origin = self.headers.get("Origin")
        if origin is None:
            return True
        return origin.lower() in {"http://" + h for h in self.allowed_hosts()}

    def token_ok(self):
        given = self.headers.get("X-Hireframe-Token") or ""
        return hmac.compare_digest(given.encode(), self.token.encode())

    def send(self, code, body=b"", ctype="text/plain; charset=utf-8", extra=None, head=False):
        if isinstance(body, str):
            body = body.encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("Cache-Control", "no-store")
        for k, v in (extra or {}).items():
            self.send_header(k, v)
        self.end_headers()
        if not head and body:
            self.wfile.write(body)

    def send_json(self, code, obj, head=False):
        self.send(code, json.dumps(obj), "application/json; charset=utf-8", head=head)

    # ---------- routing ----------
    def do_HEAD(self):
        self.route("HEAD")

    def do_GET(self):
        self.route("GET")

    def do_PUT(self):
        self.route("PUT")

    def do_POST(self):
        path = urlsplit(self.path).path
        if path.startswith("/api/"):
            return self.route("POST")
        self.send(405, "Method not allowed")

    do_DELETE = do_PATCH = do_OPTIONS = do_POST

    def route(self, method):
        if not self.host_ok():
            return self.send(403, "Bad host")
        path = urlsplit(self.path).path
        if path.startswith("/api/"):
            if not self.origin_ok():
                return self.send(403, "Bad origin")
            if not self.token_ok():
                return self.send(401, "Bad token")
            return self.api(method, path[len("/api/"):])
        if method == "PUT":
            return self.send(405, "Method not allowed")
        if path in ("/", "/app"):
            return self.send(302, "", extra={"Location": "/app/"})
        if path in ("/design", "/story"):
            return self.send(302, "", extra={"Location": path + "/"})
        return self.static(path, head=(method == "HEAD"))

    def static(self, path, head=False):
        path = unquote(path)
        for prefix, root in STATIC.items():
            if not path.startswith(prefix):
                continue
            rel = path[len(prefix):] or "index.html"
            target = (root / rel).resolve()
            if target.is_dir():
                target = (target / "index.html").resolve()
            root_r = root.resolve()
            if os.path.commonpath([str(root_r), str(target)]) != str(root_r) or not target.is_file():
                break
            ctype = mimetypes.guess_type(str(target))[0] or "application/octet-stream"
            if ctype.startswith("text/") or ctype in ("application/javascript", "image/svg+xml"):
                ctype += "; charset=utf-8"
            return self.send(200, target.read_bytes(), ctype, head=head)
        return self.send(404, "Not found", head=head)

    def read_json(self):
        try:
            length = int(self.headers.get("Content-Length") or "-1")
        except ValueError:
            length = -1
        if length < 0 or length > MAX_BODY:
            return None
        try:
            return json.loads(self.rfile.read(length).decode("utf-8") or "{}")
        except (ValueError, UnicodeDecodeError):
            return None

    def chat_api(self, method, rest, query):
        data = self.data_dir
        lang = chatpack.lang_of(data)
        if method == "GET" and rest == "chat/onboarding":
            return self.send_json(200, {"prompt": chatpack.onboarding_prompt(data, lang)})
        if method == "GET" and rest == "chat/job":
            q = parse_qs(query)
            idx = q.get("i", [None])[0]
            job = chatpack.find_job(data, url=q.get("url", [None])[0], index=int(idx) if idx and idx.isdigit() else None)
            if not job:
                return self.send(404, "Job not found")
            return self.send_json(200, {"prompt": chatpack.job_prompt(data, job, lang),
                                        "job": {k: job.get(k, "") for k in ("company", "role", "url")}})
        if method != "PUT":
            return self.send(405, "Method not allowed")
        body = self.read_json()
        if body is None:
            return self.send(400, "Bad body")
        if rest == "chat/parse":
            blocks = chatpack.parse_blocks(body.get("text", ""))
            probs = chatpack.check_onboarding(blocks) if body.get("kind") == "onboarding" else []
            return self.send_json(200, {"blocks": blocks, "problems": probs})
        if rest == "chat/onboarding":
            blocks = {k: str(v) for k, v in (body.get("blocks") or {}).items() if k in chatpack.ONBOARD_FILES}
            return self.send_json(200, chatpack.save_onboarding(data, blocks))
        if rest == "chat/job":
            idx = body.get("i")
            job = chatpack.find_job(data, url=body.get("url"), index=idx if isinstance(idx, int) else None)
            if not job:
                return self.send(404, "Job not found")
            blocks = {k: str(v) for k, v in (body.get("blocks") or {}).items() if k in chatpack.JOB_BLOCKS}
            return self.send_json(200, chatpack.save_job(data, job, blocks))
        if rest == "sources/add":
            url = str(body.get("url") or "").strip()
            if not re.match(r"^https?://", url):
                return self.send(400, "Give a link that starts with http")
            row = chatpack.source_from_url(str(body.get("name") or "").strip()[:80], url[:500])
            added = chatpack.merge_sources(data, [row], "dashboard")
            if added:
                chatpack.hfcore.log(data, "dashboard", "source added", "%s (%s)" % (row["name"], row["type"]), "sources.csv")
            return self.send_json(200, {"row": row, "added": added})
        return self.send(404, "Not found")

    def _load_settings_json(self):
        p = self.data_dir / "settings.json"
        if p.exists():
            try:
                return json.loads(p.read_text(encoding="utf-8"))
            except (OSError, ValueError):
                pass
        return {}

    def _save_settings_json(self, s):
        p = self.data_dir / "settings.json"
        with hfcore.locked_file(p):
            hfcore.write_text_atomic(p, json.dumps(s, indent=2, ensure_ascii=False) + "\n")

    def _update_settings_json(self, mutate_fn):
        p = self.data_dir / "settings.json"
        with hfcore.locked_file(p):
            s = {}
            if p.exists():
                try:
                    s = json.loads(p.read_text(encoding="utf-8")) or {}
                except (OSError, ValueError):
                    s = {}
            mutate_fn(s)
            hfcore.write_text_atomic(p, json.dumps(s, indent=2, ensure_ascii=False) + "\n")
            return s

    def system_api(self, method, rest):
        data = self.data_dir
        if rest == "workspace/state" and method in ("GET", "HEAD"):
            return self.send_json(200, workspace_state.get_workspace_state(data), head=(method == "HEAD"))

        if rest == "system/status" and method in ("GET", "HEAD"):
            cfg = hfcore.settings(data, hfcore.read_config())
            sjson = self._load_settings_json()
            auto = automation.load_automation(data)
            prov = providers.list_providers(check_local=True)
            dp = next((p for p in prov["providers"] if p["id"] == prov.get("default_provider_id")), None)
            return self.send_json(200, {
                "version": app_version(),
                "data_dir": str(data),
                "onboarding_completed": bool(sjson.get("onboarding_completed", False)),
                "profile_configured": profile_store.is_profile_configured(data),
                "privacy": cfg.get("PRIVACY", "local-only"),
                "lang": cfg.get("LANG", "en"),
                "philosophy": cfg.get("PHILOSOPHY", "auto"),
                "philosophy_source": "workspace" if sjson.get("philosophy") else "global_default",
                "philosophy_avoid": list(sjson.get("avoid") or []),
                "daily_time": cfg.get("DAILY_TIME", "08:30"),
                "top_n": int(cfg.get("TOP_N", "5") or 5),
                "notify": cfg.get("NOTIFY", "on"),
                "automation_level": auto["level"],
                "paused": auto["paused"],
                "active_tasks_count": automation.TASKS.active_count(),
                "scheduler_status": hireframe.schedule_status(data),
                "secret_storage": secrets_store.storage_info(),
                "browsers": hireframe.browsers(),
                "default_provider": dp,
            }, head=(method == "HEAD"))

        if rest == "profile":
            if method == "GET":
                return self.send_json(200, profile_store.load_profile(data))
            if method == "PUT":
                body = self.read_json()
                if body is None:
                    return self.send(400, "Bad body")
                try:
                    prof = profile_store.save_profile(data, body)
                except hfcore.ConflictError as e:
                    return self.send_json(409, {"error": str(e), "conflict": True})
                if body.get("mark_onboarding_completed"):
                    self._update_settings_json(lambda s: s.__setitem__("onboarding_completed", True))
                return self.send_json(200, prof)
            return self.send(405, "Method not allowed")

        if rest == "providers":
            if method == "GET":
                res = providers.list_providers(check_local=True)
                res["discovery"] = providers.discover_environment()
                res["workflows"] = list(providers.WORKFLOWS)
                res["capabilities"] = list(providers.CAPABILITIES)
                return self.send_json(200, res)
            if method == "PUT":
                body = self.read_json()
                if body is None:
                    return self.send(400, "Bad body")
                action = body.get("action") or "upsert"
                if action == "delete":
                    return self.send_json(200, providers.delete_provider(str(body.get("id") or "")))
                if action == "set_default":
                    return self.send_json(200, providers.set_default(str(body.get("id") or "")))
                if action == "routing":
                    return self.send_json(200, providers.set_workflow_routing(body.get("workflow_routing") or {}))
                p = providers.upsert_provider(body)
                return self.send_json(200, {"provider": p, "registry": providers.list_providers()})
            return self.send(405, "Method not allowed")

        if rest == "providers/secret" and method == "PUT":
            body = self.read_json()
            if body is None:
                return self.send(400, "Bad body")
            sname = str(body.get("secret_name") or "").strip()
            if not sname:
                return self.send(400, "secret_name required")
            res = secrets_store.set_secret(sname, str(body.get("value") or ""))
            res["status"] = secrets_store.secret_status(sname)
            return self.send_json(200, res)

        if rest == "providers/test" and method == "PUT":
            body = self.read_json()
            if body is None:
                return self.send(400, "Bad body")
            try:
                return self.send_json(200, providers.test_provider(str(body.get("id") or "")))
            except ValueError as e:
                return self.send(404, str(e))

        if rest == "automation":
            if method == "GET":
                out = automation.load_automation(data)
                out["levels"] = automation.AUTOMATION_LEVELS
                out["configurable_actions"] = list(automation.CONFIGURABLE_ACTIONS)
                out["locked_actions"] = list(automation.LOCKED_APPROVAL_ACTIONS)
                out["scheduler_status"] = hireframe.schedule_status(data)
                return self.send_json(200, out)
            if method == "PUT":
                body = self.read_json()
                if body is None:
                    return self.send(400, "Bad body")
                out = automation.save_automation(data, body)
                if "schedule_action" in body:
                    cfg = hfcore.read_config()
                    if out["constraints"].get("daily_time"):
                        cfg["DAILY_TIME"] = out["constraints"]["daily_time"]
                        hfcore.write_config(cfg)
                    if body["schedule_action"] == "install":
                        out["schedule_result"] = hireframe.schedule_install(cfg, data)
                    elif body["schedule_action"] == "remove":
                        out["schedule_result"] = hireframe.schedule_remove(data)
                out["scheduler_status"] = hireframe.schedule_status(data)
                return self.send_json(200, out)
            return self.send(405, "Method not allowed")

        if rest == "browser-agents" and method == "GET":
            disc = providers.discover_environment()
            auto = automation.load_automation(data)
            reg_provs = [p for p in providers.load_registry().get("providers", []) if p.get("type") == "cli_agent"]
            agents_out = []
            for a in disc["cli_agents"]:
                item = dict(a)
                prov_key = (a.get("provider") or a.get("template") or "").lower()
                _, contract = cli_agent_runner.get_agent_contract(prov_key)
                reg_match = next((p for p in reg_provs if (p.get("provider") or "").lower() == prov_key), None)
                item["supported_by_runner"] = bool(contract and contract.get("supported") and contract.get("restrictions_enforceable"))
                item["unsupported_reason"] = (contract or {}).get("unsupported_reason", "")
                item["executable_ready"] = bool(a.get("installed"))
                item["configured"] = bool(reg_match and reg_match.get("enabled", True))
                item["last_status"] = (reg_match or {}).get("last_status") or "not_tested"
                item["last_tested"] = (reg_match or {}).get("last_tested") or ""
                item["last_error"] = (reg_match or {}).get("last_error") or ""
                item["cli_tested_ok"] = bool(reg_match and reg_match.get("last_status") == "ok")
                cfg = hfcore.read_config()
                privacy = (cfg.get("PRIVACY") or "local-only").strip().lower()
                status_target = reg_match or {
                    "type": "cli_agent",
                    "provider": a.get("provider") or a.get("template") or "",
                    "executable": a.get("executable") or "",
                    "is_local": a.get("is_local", False),
                    "enabled": True,
                }
                sh = providers.compute_provider_status(status_target, privacy=privacy, configured=item["configured"])
                item["auth_verified"] = sh["authenticated"] is True
                item["status_honest"] = sh
                agents_out.append(item)
            return self.send_json(200, {
                "browsers": hireframe.browsers(),
                "agent_browser_runtime": browser_runtime.detect_runtime(),
                "cli_agents": agents_out,
                "cli_agent_execution_enabled": bool(auto.get("cli_agent_execution_enabled", False)),
                "scheduled_cli_agent_execution_enabled": bool(auto.get("scheduled_cli_agent_execution_enabled", False)),
                "scheduled_cli_agent_execution_active": bool(auto.get("cli_agent_execution_enabled") and auto.get("scheduled_cli_agent_execution_enabled")),
                "paused": auto["paused"],
                "active_tasks": [t for t in automation.TASKS.list_tasks() if t["status"] == "running"],
                "supported_workflows": [
                    {"id": "daily_scout", "name": "Job discovery & scoring", "requires_browser": False},
                    {"id": "analyze_job", "name": "Job description analysis", "requires_browser": False},
                    {"id": "prepare_application", "name": "Application draft & form prep (pauses before Submit)", "requires_browser": False},
                ],
                "safety_rules": [
                    "Hireframe never stores job-board passwords.",
                    "Hireframe never bypasses CAPTCHA, MFA, or anti-bot checks.",
                    "You authenticate directly on external websites.",
                    "Submitting applications and sending messages always require your explicit approval.",
                ],
            })

        if rest == "intel/summary" and method == "GET":
            return self.send_json(200, web_intel.latest_summary(data))

        if rest == "usage" and method == "GET":
            return self.send_json(200, usage.summarize_usage(data))

        if rest == "efficiency" and method == "GET":
            summary = usage.summarize_usage(data)
            summary["cache"] = cache_store.CacheStore(data).stats()
            summary["routing_policy"] = router.get_policy()
            summary["routing_policies"] = list(router.ROUTING_POLICIES)
            return self.send_json(200, summary)

        if rest == "efficiency/policy" and method == "PUT":
            body = self.read_json()
            if body is None:
                return self.send(400, "Bad body")
            if body.get("clear_cache"):
                cache_store.CacheStore(data).invalidate()
            if body.get("policy"):
                try:
                    router.set_policy(str(body["policy"]))
                except ValueError as e:
                    return self.send(400, str(e))
            return self.send_json(200, {
                "ok": True,
                "routing_policy": router.get_policy(),
                "cache": cache_store.CacheStore(data).stats(),
            })

        if rest == "usage/limits" and method == "PUT":
            body = self.read_json()
            if body is None:
                return self.send(400, "Bad body")
            return self.send_json(200, usage.save_limits(data, body))

        if rest == "tasks" and method == "GET":
            automation.TASKS._ensure_reconciled(data)
            res = task_store.load_tasks(data)
            tasks = res["tasks"]
            qs = parse_qs(urlsplit(self.path).query)
            st_filter = (qs.get("status") or [""])[0].strip()
            if st_filter:
                tasks = [t for t in tasks if t.get("status") == st_filter]
            elif (qs.get("attention") or [""])[0] == "1":
                tasks = [t for t in tasks if t.get("status") in task_store.ATTENTION_STATUSES]
            return self.send_json(200, {
                "tasks": tasks,
                "attention_count": task_store.attention_count(res["tasks"]),
                "running_count": sum(1 for t in res["tasks"] if t.get("status") in task_store.ACTIVE_STATUSES),
                "corrupted": res["corrupted"],
                "error": res["error"],
            })

        if rest.startswith("tasks/") and method == "GET":
            sub = rest[len("tasks/"):].strip("/")
            if sub.endswith("/draft"):
                tid = sub[:-len("/draft")].strip("/")
                try:
                    return self.send_json(200, task_store.read_task_draft(data, tid))
                except task_store.TaskNotFoundError as e:
                    return self.send(404, str(e))
                except task_store.TaskAccessError as e:
                    return self.send(403, str(e))
                except task_store.TaskStoreError:
                    return self.send(500, "Task storage or draft file could not be read.")
            if sub and "/" not in sub:
                t = automation.TASKS.get_task(data, sub)
                if not t:
                    return self.send(404, "Task not found")
                return self.send_json(200, t)

        if rest.startswith("tasks/") and method == "POST":
            sub = rest[len("tasks/"):].strip("/")
            if sub.endswith("/approve"):
                tid = sub[:-len("/approve")].strip("/")
                body = self.read_json()
                if not isinstance(body, dict):
                    return self.send(400, "Invalid JSON object")
                try:
                    t, state_out, reason = task_store.approve_task(data, tid, note=str(body.get("note") or ""))
                    if state_out == "expired":
                        return self.send_json(409, {"ok": False, "state": "expired", "error": reason, "task": t})
                    return self.send_json(200, {"ok": True, "state": state_out, "task": t})
                except task_store.TaskNotFoundError as e:
                    return self.send(404, str(e))
                except task_store.TaskIneligibleError as e:
                    return self.send(400, str(e))
                except task_store.TaskConflictError as e:
                    return self.send(409, str(e))
                except task_store.TaskStoreError:
                    return self.send(500, "Task storage could not be read.")
            if sub.endswith("/reject"):
                tid = sub[:-len("/reject")].strip("/")
                body = self.read_json()
                if not isinstance(body, dict):
                    return self.send(400, "Invalid JSON object")
                try:
                    t = task_store.reject_task(data, tid, note=str(body.get("note") or ""))
                    return self.send_json(200, {"ok": True, "state": "rejected", "task": t})
                except task_store.TaskNotFoundError as e:
                    return self.send(404, str(e))
                except task_store.TaskIneligibleError as e:
                    return self.send(400, str(e))
                except task_store.TaskConflictError as e:
                    return self.send(409, str(e))
                except task_store.TaskStoreError:
                    return self.send(500, "Task storage could not be read.")
            if sub.endswith("/resume"):
                tid = sub[:-len("/resume")].strip("/")
                try:
                    child = automation.TASKS.resume_task(data, tid, trigger_source="user")
                    return self.send_json(200, {"ok": True, "task": child})
                except task_store.TaskNotFoundError as e:
                    return self.send(404, str(e))
                except task_store.TaskIneligibleError as e:
                    return self.send(400, str(e))
                except task_store.TaskStoreError:
                    return self.send(500, "Task storage could not be read.")
                except (task_store.TaskConflictError, RuntimeError) as e:
                    return self.send(409, str(e))

        if rest == "executions" and method == "GET":
            return self.send_json(200, {
                "active": automation.TASKS.list_tasks(data),
                "history": usage.list_executions(data, limit=200),
            })

        if rest == "tasks/run" and method == "POST":
            body = self.read_json()
            if body is None:
                return self.send(400, "Bad body")
            try:
                task = automation.TASKS.start_task(data, str(body.get("workflow") or ""), body.get("params") or {}, trigger_source="user")
                return self.send_json(200, task)
            except RuntimeError as e:
                return self.send(409, str(e))

        if rest == "tasks/cancel" and method == "POST":
            body = self.read_json()
            if body is None:
                return self.send(400, "Bad body")
            ok = automation.TASKS.cancel_task(str(body.get("id") or ""), data_dir=data)
            return self.send_json(200, {"cancelled": ok})

        if rest == "privacy":
            if method == "GET":
                cfg = hfcore.read_config()
                reg = providers.list_providers()
                ext = [p for p in reg["providers"] if p.get("enabled") and not providers.is_trusted_local(p)]
                return self.send_json(200, {
                    "privacy": cfg.get("PRIVACY", "local-only"),
                    "data_dir": str(data),
                    "secret_storage": secrets_store.storage_info(),
                    "external_providers": [{"id": p["id"], "name": p["name"], "type": p["type"], "model": p.get("model", "")} for p in ext],
                })
            if method == "PUT":
                body = self.read_json()
                if body is None:
                    return self.send(400, "Bad body")
                cfg = hfcore.read_config()
                if body.get("privacy") in ("local-only", "cloud-ok"):
                    cfg["PRIVACY"] = body["privacy"]
                    hfcore.write_config(cfg)
                    hfcore.log(data, "dashboard", "privacy updated", cfg["PRIVACY"])
                if body.get("disable_external"):
                    reg = providers.load_registry()
                    for p in reg["providers"]:
                        if not p.get("is_local"):
                            p["enabled"] = False
                    providers.save_registry(reg)
                    hfcore.log(data, "dashboard", "external providers disabled", "all external providers disabled")
                if body.get("reset_onboarding"):
                    sjson = self._load_settings_json()
                    sjson["onboarding_completed"] = False
                    self._save_settings_json(sjson)
                return self.send_json(200, {"ok": True, "privacy": cfg.get("PRIVACY", "local-only")})
            return self.send(405, "Method not allowed")

        if rest == "general" and method == "PUT":
            body = self.read_json()
            if body is None:
                return self.send(400, "Bad body")
            cfg = hfcore.read_config()
            sjson = self._load_settings_json()
            if body.get("lang") in ("en", "es"):
                cfg["LANG"] = body["lang"]
                sjson["lang"] = body["lang"]
            if body.get("notify") in ("on", "off"):
                cfg["NOTIFY"] = body["notify"]
                sjson["notify"] = body["notify"]
            if "top_n" in body:
                try:
                    n = max(1, min(20, int(body["top_n"])))
                    cfg["TOP_N"] = str(n)
                    sjson["top_n"] = n
                except (TypeError, ValueError):
                    pass
            if body.get("daily_time"):
                cfg["DAILY_TIME"] = str(body["daily_time"])[:5]
                if (data / "automation.json").exists():
                    automation.save_automation(data, {"constraints": {"daily_time": cfg["DAILY_TIME"]}})
            if body.get("philosophy"):
                cfg["PHILOSOPHY"] = str(body["philosophy"])
                sjson["philosophy"] = str(body["philosophy"])
            if "onboarding_completed" in body:
                sjson["onboarding_completed"] = bool(body["onboarding_completed"])
            hfcore.write_config(cfg)
            self._save_settings_json(sjson)
            return self.send_json(200, {"ok": True})

        if rest == "recipes" and method == "GET":
            out = recipes.list_recipes()
            out["providers"] = providers.list_providers()
            return self.send_json(200, out)

        if rest == "recipes/run" and method == "POST":
            body = self.read_json()
            if body is None:
                return self.send(400, "Bad body")
            res = recipes.run_recipe(
                data,
                str(body.get("recipe_id") or ""),
                params=body.get("params") or {},
                provider_id=body.get("provider_id"),
            )
            return self.send_json(200 if res.get("ok") else 400, res)

        if rest == "recipes/apply" and method == "POST":
            body = self.read_json()
            if body is None:
                return self.send(400, "Bad body")
            res = recipes.apply_recipe_proposals(
                data,
                str(body.get("recipe_id") or ""),
                body.get("approved_items") or [],
            )
            return self.send_json(200 if res.get("ok") else 400, res)

        if rest == "workspace/docs" and method == "GET":
            return self.send_json(200, workspace_docs.list_documents(data))

        if rest == "workspace/docs/read" and method == "GET":
            q = parse_qs(urlsplit(self.path).query)
            rel = (q.get("path") or [""])[0]
            try:
                return self.send_json(200, workspace_docs.read_document(data, rel))
            except PermissionError as e:
                return self.send(403, str(e))
            except FileNotFoundError as e:
                return self.send(404, str(e))

        if rest == "workspace/docs/raw" and method == "GET":
            q = parse_qs(urlsplit(self.path).query)
            rel = (q.get("path") or [""])[0]
            try:
                raw_bytes, ctype, _fname = workspace_docs.read_document_bytes(data, rel)
                return self.send(200, raw_bytes, ctype)
            except PermissionError as e:
                return self.send(403, str(e))
            except FileNotFoundError as e:
                return self.send(404, str(e))
            except ValueError as e:
                return self.send(413, str(e))

        if rest == "browser/status" and method == "GET":
            auto = automation.load_automation(data)
            return self.send_json(200, {
                "runtime": browser_runtime.detect_runtime(),
                "session": browser_runtime.BROWSER.status(data),
                "fill_permission": (auto.get("permissions") or {}).get("fill_application_forms", "disabled"),
            })

        if rest == "browser/snapshot" and method == "GET":
            try:
                png = browser_runtime.BROWSER.snapshot(data)
                return self.send(200, png, "image/png")
            except browser_runtime.BrowserRuntimeError as e:
                return self.send_json(409, {"ok": False, "error": str(e), "error_code": e.error_code})

        if rest.startswith("browser/") and method == "POST":
            sub = rest[len("browser/"):]
            body = self.read_json()
            if body is None:
                body = {}
            try:
                if sub == "start":
                    st = browser_runtime.BROWSER.start(
                        data,
                        headless=bool(body.get("headless", False)),
                        url=body.get("url") or None,
                        task_id=str(body.get("task_id") or ""),
                        agent_id=str(body.get("agent_id") or ""),
                        blocked_port=self.port,
                    )
                    return self.send_json(200, {"ok": True, "session": st})
                if sub == "navigate":
                    st = browser_runtime.BROWSER.navigate(data, str(body.get("url") or ""), actor=str(body.get("actor") or "user"))
                    return self.send_json(200, {"ok": True, "session": st})
                if sub == "inspect":
                    res = browser_runtime.BROWSER.inspect(data, actor=str(body.get("actor") or "user"))
                    return self.send_json(200, {"ok": True, **res})
                if sub == "fill":
                    res = browser_runtime.BROWSER.fill(
                        data,
                        str(body.get("selector") or ""),
                        str(body.get("value") or ""),
                        actor=str(body.get("actor") or "agent"),
                        field_meta=body.get("field_meta"),
                    )
                    return self.send_json(200, {"ok": True, **res})
                if sub == "click":
                    res = browser_runtime.BROWSER.click(
                        data,
                        str(body.get("selector") or ""),
                        actor=str(body.get("actor") or "agent"),
                        text=str(body.get("text") or ""),
                        field_meta=body.get("field_meta"),
                    )
                    return self.send_json(200, {"ok": True, **res})
                if sub == "nav-action":
                    st = browser_runtime.BROWSER.nav_action(data, str(body.get("action") or ""))
                    return self.send_json(200, {"ok": True, "session": st})
                if sub == "pause":
                    return self.send_json(200, {"ok": True, "session": browser_runtime.BROWSER.pause(data)})
                if sub == "resume":
                    return self.send_json(200, {"ok": True, "session": browser_runtime.BROWSER.resume(data)})
                if sub == "take-control":
                    return self.send_json(200, {"ok": True, "session": browser_runtime.BROWSER.take_control(data)})
                if sub == "return-control":
                    return self.send_json(200, {"ok": True, "session": browser_runtime.BROWSER.return_control(data)})
                if sub == "stop":
                    return self.send_json(200, {"ok": True, "session": browser_runtime.BROWSER.stop(data)})
            except browser_runtime.BrowserRuntimeError as e:
                code = 403 if e.error_code in ("explicit_approval_required", "sensitive_field_blocked", "permission_disabled", "blocked_url") else 400
                return self.send_json(code, {"ok": False, "error": str(e), "error_code": e.error_code, "action_blocked": e.action_blocked})

        if rest == "control-centre" and method == "GET":
            return self.send_json(200, router.get_control_centre_state(data))

        if rest == "routing/recommend" and method == "GET":
            qs = parse_qs(urlsplit(self.path).query)
            lvl_raw = (qs.get("level") or [None])[0]
            lvl = int(lvl_raw) if lvl_raw and lvl_raw.isdigit() else None
            return self.send_json(200, router.recommend_configuration(data, level=lvl))

        if rest == "routing/simulate" and method == "POST":
            body = self.read_json() or {}
            lvl = body.get("level")
            return self.send_json(200, router.recommend_configuration(
                data,
                level=int(lvl) if lvl is not None else None,
                privacy=body.get("privacy"),
                policy_override=body.get("policy_override"),
                workflow_routing_override=body.get("workflow_routing_override"),
                allow_cli_override=body.get("allow_cli_override"),
                allow_sched_cli_override=body.get("allow_sched_cli_override"),
            ))

        if rest == "routing/apply-recommended" and method == "POST":
            body = self.read_json() or {}
            lvl = body.get("level")
            return self.send_json(200, router.apply_recommended_configuration(data, level=int(lvl) if lvl is not None else None))

        if rest == "browser/test" and method == "POST":
            rt = browser_runtime.detect_runtime(force=True)
            t0 = time.monotonic()
            if not rt.get("available") and not os.environ.get("HIREFRAME_BROWSER_WORKER"):
                return self.send_json(200, {
                    "ok": False,
                    "runtime": rt,
                    "duration_ms": int((time.monotonic() - t0) * 1000),
                    "error": rt.get("reason") or "Playwright runtime unavailable.",
                })
            tmp_dir = tempfile.TemporaryDirectory()
            try:
                browser_runtime.BROWSER.start(Path(tmp_dir.name), headless=True, url="about:blank", agent_id="user")
                insp = browser_runtime.BROWSER.inspect(Path(tmp_dir.name), actor="user")
                browser_runtime.BROWSER.stop(Path(tmp_dir.name))
                return self.send_json(200, {
                    "ok": True,
                    "runtime": rt,
                    "duration_ms": int((time.monotonic() - t0) * 1000),
                    "title": (insp.get("inspection") or {}).get("title") or "about:blank",
                    "error": "",
                })
            except Exception as e:
                try:
                    browser_runtime.BROWSER.stop(Path(tmp_dir.name))
                except Exception:
                    pass
                return self.send_json(200, {
                    "ok": False,
                    "runtime": rt,
                    "duration_ms": int((time.monotonic() - t0) * 1000),
                    "error": str(e)[:240],
                })
            finally:
                tmp_dir.cleanup()

        if rest == "scheduler" and method == "GET":
            return self.send_json(200, scheduler.get_status(data))

        if rest == "scheduler/routine" and method == "PUT":
            body = self.read_json()
            if not isinstance(body, dict):
                return self.send(400, "Bad body")
            try:
                return self.send_json(200, {"ok": True, "routine": scheduler.save_routine(data, body)})
            except ValueError as e:
                return self.send(400, str(e))
            except LookupError as e:
                return self.send(404, str(e))

        if rest == "scheduler/run" and method == "POST":
            body = self.read_json() or {}
            try:
                entry = scheduler.run_routine(data, str(body.get("routine_id") or ""), trigger="user")
                return self.send_json(200, {"ok": True, "run": entry, "scheduler": scheduler.get_status(data)})
            except LookupError as e:
                return self.send(404, str(e))

        if rest == "scheduler/retry" and method == "POST":
            body = self.read_json() or {}
            try:
                entry = scheduler.retry_run(data, str(body.get("run_id") or ""))
                return self.send_json(200, {"ok": True, "run": entry, "scheduler": scheduler.get_status(data)})
            except LookupError as e:
                return self.send(404, str(e))

        if rest == "reception/state" and method == "GET":
            return self.send_json(200, {
                "capabilities": receptionist.get_live_capabilities(data),
                "plans": receptionist.list_plans(data, limit=15),
            })

        if rest.startswith("reception/plan/") and method == "GET":
            pid = rest[len("reception/plan/"):].strip("/")
            pl = receptionist.get_plan(data, pid)
            if not pl:
                return self.send(404, "Plan not found")
            return self.send_json(200, pl)

        if rest == "reception/ask" and method == "POST":
            body = self.read_json()
            if body is None:
                return self.send(400, "Bad body")
            msg = str(body.get("message") or "").strip()
            if not msg:
                return self.send(400, "message required")
            plan = receptionist.plan_request(
                data,
                msg,
                context=body.get("context"),
                lang=body.get("lang"),
                provider_id=body.get("provider_id"),
            )
            auto_exec = body.get("auto_execute", True)
            if plan.get("status") == "ready" and not auto_exec:
                plan = receptionist.mark_proposed(data, plan["id"]) or plan
            if auto_exec and plan.get("status") == "ready":
                is_single_det = len(plan.get("steps") or []) == 1 and plan["steps"][0].get("kind") == "deterministic_query"
                try:
                    plan = receptionist.execute_plan(data, plan["id"], sync=is_single_det)
                except RuntimeError as e:
                    return self.send_json(409, {"ok": False, "error": str(e), "plan": plan})
            return self.send_json(200, {"ok": True, "plan": plan})

        if rest == "reception/execute" and method == "POST":
            body = self.read_json()
            if body is None:
                return self.send(400, "Bad body")
            pid = str(body.get("plan_id") or "").strip()
            try:
                plan = receptionist.execute_plan(
                    data,
                    pid,
                    enabled_step_ids=body.get("enabled_step_ids"),
                    sync=bool(body.get("sync", False)),
                )
                return self.send_json(200, {"ok": True, "plan": plan})
            except LookupError as e:
                return self.send(404, str(e))
            except RuntimeError as e:
                return self.send_json(409, {"ok": False, "error": str(e)})

        if rest == "reception/cancel" and method == "POST":
            body = self.read_json()
            if body is None:
                return self.send(400, "Bad body")
            pid = str(body.get("plan_id") or "").strip()
            plan = receptionist.cancel_plan(data, pid)
            if not plan:
                return self.send(404, "Plan not found")
            return self.send_json(200, {"ok": True, "plan": plan})

        return None

    def engine_api(self, method, rest):
        """Daily engine, review queue and OS schedule. Returns None when `rest` is not ours."""
        data = self.data_dir
        if rest == "engine/status" and method == "GET":
            hint = os_scheduler.next_run_hint(data)
            st = daily_engine.engine_status(data, next_run=hint)
            st["schedule"] = os_scheduler.OSScheduler(data).status()
            st["review_pending"] = len(review_queue.list_items(data, "ready_for_review"))
            return self.send_json(200, st)
        if rest == "engine/run" and method == "POST":
            body = self.read_json() or {}
            return self._engine_start(lambda: daily_engine.run_daily(
                data, trigger="dashboard", options={
                    "prepare_forms": bool(body.get("prepare_forms")),
                    "use_agent": bool(body.get("use_agent", False)),
                }))
        if rest == "engine/resume" and method == "POST":
            body = self.read_json() or {}
            run_id = str(body.get("run_id") or "")
            if not run_id:
                cand = daily_engine.latest_resumable(data)
                if not cand:
                    return self.send_json(404, {"ok": False, "error": "Nothing to resume."})
                run_id = cand["id"]
            return self._engine_start(lambda: daily_engine.resume_run(data, run_id))
        if rest == "engine/sources" and method == "GET":
            import adaptive_discovery
            st = daily_engine.engine_status(data)
            return self.send_json(200, adaptive_discovery.evaluate_sources(data, last_run=st.get("last_run")))
        if rest == "engine/adaptive-search" and method == "POST":
            import adaptive_discovery
            body = self.read_json() or {}
            srv_url = f"http://127.0.0.1:{self.server.server_port}" if hasattr(self.server, "server_port") else ""
            srv_tok = getattr(self.server, "token", "") or ""
            privacy = hfcore.settings(data, hfcore.read_config()).get("PRIVACY", "local-only")
            res = adaptive_discovery.run_adaptive_search(
                data,
                action=str(body.get("action") or ""),
                source_ids=body.get("source_ids") or [],
                authorized=bool(body.get("authorized", False)),
                provider=body.get("provider"),
                privacy=privacy,
                server_url=srv_url,
                server_token=srv_tok,
                jobs=body.get("jobs"),
            )
            return self.send_json(200 if res.get("ok") else 400, res)
        if rest.startswith("engine/runs/") and method == "GET":
            run = daily_engine.get_run(data, rest[len("engine/runs/"):])
            return self.send_json(200, daily_engine.summarize_run(run)) if run else self.send_json(404, {"error": "No such run"})
        if rest == "mailbox/status" and method == "GET":
            inbox_dir = Path(data) / "mail-inbox"
            files = _discover_mailbox_sources(inbox_dir)
            prop_path = Path(data) / "proposals.csv"
            pending = 0
            if prop_path.exists():
                with open(prop_path, newline="", encoding="utf-8") as f:
                    pending = sum(1 for _ in csv.DictReader(f))
            return self.send_json(200, {
                "ok": True,
                "configured": len(files) > 0,
                "file_count": len(files),
                "pending_proposals": pending,
                "inbox_path": str(inbox_dir),
                "guidance": "" if files else "Export employer emails (.eml or .mbox) into your workspace mail-inbox/ folder to scan for interview invites, rejections, and confirmations.",
            })
        if rest == "mailbox/scan" and method == "POST":
            import email as _email_mod, email.policy as _email_pol, email.utils as _email_utils, re as _re
            from datetime import date as _date, timedelta as _timedelta
            inbox_dir = Path(data) / "mail-inbox"
            files = _discover_mailbox_sources(inbox_dir)
            if not files:
                return self.send_json(200, {
                    "ok": False,
                    "configured": False,
                    "scanned": 0,
                    "proposals": [],
                    "guidance": "No mailbox source or exported emails found in mail-inbox/. Export .eml or .mbox files there first.",
                })
            body_in = self.read_json() or {}
            days = int(body_in.get("days") or 30)
            since_dt = _date.today() - _timedelta(days=max(1, days))
            tracker_path = Path(data) / "tracker.csv"
            prop_path = Path(data) / "proposals.csv"
            rows = email_sweep.load_tracker(str(tracker_path)) if tracker_path.exists() else []
            targets = []
            for r in rows:
                if str(r.get("status") or "").strip().lower() != "applied":
                    continue
                co = str(r.get("company") or "").strip()
                c = email_sweep.core(co)
                if c:
                    targets.append((c, r, email_sweep.parse_date(r.get("date_applied"))))
            noise_re = _re.compile(r"(?:security-news|drupal\.org|mailing-list|unsubscribe|digest|newsletter)", _re.I)
            rank_map = {"rejected": 1, "interview": 2, "offer": 3}
            best = {}
            scanned = 0
            for fp in sorted(files):
                try:
                    if fp.suffix.lower() in (".eml", ".emlx"):
                        raw = fp.read_bytes()
                        if fp.suffix.lower() == ".emlx" and b"\n" in raw[:12]:
                            raw = raw.split(b"\n", 1)[1]
                        msgs_iter = [_email_mod.message_from_bytes(raw, policy=_email_pol.default)]
                    else:
                        msgs_iter = email_sweep.messages(str(fp))
                except OSError:
                    continue
                for msg in msgs_iter:
                    scanned += 1
                    try:
                        dt = _email_utils.parsedate_to_datetime(str(msg.get("Date") or "")).date()
                    except Exception:
                        continue
                    if dt < since_dt:
                        continue
                    subj = str(msg.get("Subject") or "")
                    sender = str(msg.get("From") or "")
                    if email_sweep.NOISE_SENDER.search(sender) or email_sweep.NOISE_SENDER.search(subj) or noise_re.search(sender):
                        continue
                    body = email_sweep.body_text(msg)
                    outcome, ev = email_sweep.classify(subj, body)
                    if not outcome or outcome == "applied":
                        continue
                    head = email_sweep.norm(sender + " " + subj + " " + body[:800])
                    hits = [t for t in targets if _re.search(r"\b%s\b" % _re.escape(t[0]), head) and (t[2] is None or dt >= t[2] - _timedelta(days=1))]
                    if not hits:
                        continue
                    hits.sort(key=lambda t: (1 if t[1].get("outcome") else 0, -(t[2].toordinal() if t[2] else 0)))
                    _, r, _ = hits[0]
                    if str(r.get("outcome") or "").strip().lower() == outcome:
                        continue
                    key = (r.get("company", ""), r.get("role", ""))
                    cand = (rank_map.get(outcome, 0), dt, {
                        "company": r.get("company", ""),
                        "role": r.get("role", ""),
                        "outcome": outcome,
                        "date": dt.isoformat(),
                        "evidence": ev,
                        "source": "email",
                    })
                    cur = best.get(key)
                    if not cur or (dt, cand[0]) > (cur[1], cur[0]):
                        best[key] = cand
            found_props = [v[2] for v in sorted(best.values(), key=lambda x: x[1], reverse=True)]
            with hfcore.locked_file(str(prop_path)):
                with open(prop_path, "w", newline="", encoding="utf-8") as f:
                    w = csv.DictWriter(f, fieldnames=["company", "role", "outcome", "date", "evidence", "source"])
                    w.writeheader()
                    w.writerows(found_props)
            hfcore.log(data, "inbox", "mailbox scan", f"scanned={scanned} proposals={len(found_props)}", "proposals.csv")
            return self.send_json(200, {"ok": True, "configured": True, "scanned": scanned, "proposals": found_props})
        if rest == "review" and method == "GET":
            return self.send_json(200, {"items": review_queue.list_items(data)})
        if rest == "agent-sessions" and method == "GET":
            return self.send_json(200, {"ok": True, "sessions": agent_sessions.list_sessions(data)})
        if rest == "agent-sessions/start" and method == "POST":
            body = self.read_json() or {}
            res = agent_sessions.start_session(
                data,
                str(body.get("task_kind") or "application_prep"),
                str(body.get("prompt") or ""),
                required_capabilities=tuple(body.get("required_capabilities") or ("workspace_rw",)),
                metadata=body.get("metadata") or {},
            )
            return self.send_json(200 if res.get("ok") else 409, res)
        if rest.startswith("agent-sessions/") and rest.endswith("/reply") and method == "POST":
            sid = rest.split("/")[1]
            body = self.read_json() or {}
            try:
                sess = agent_sessions.get_session(data, sid)
                if sess and sess.get("task_kind") == "full_application_prep":
                    res = agent_workflows.reply_full_application_prep(data, sid, str(body.get("reply") or ""))
                else:
                    res = agent_sessions.reply_session(data, sid, str(body.get("reply") or ""))
                return self.send_json(200 if res.get("ok") else 409, res)
            except LookupError as e:
                return self.send_json(404, {"ok": False, "error": str(e)})
            except ValueError as e:
                return self.send_json(409, {"ok": False, "error": str(e)})
        if rest.startswith("agent-sessions/") and rest.endswith("/cancel") and method == "POST":
            sid = rest.split("/")[1]
            try:
                sess = agent_sessions.cancel_session(data, sid)
                return self.send_json(200, {"ok": True, "session": sess})
            except LookupError as e:
                return self.send_json(404, {"ok": False, "error": str(e)})
        if rest.startswith("agent-sessions/") and method == "GET":
            sid = rest.split("/")[1]
            sess = agent_sessions.get_session(data, sid)
            return self.send_json(200, {"ok": True, "session": sess}) if sess else self.send_json(404, {"ok": False, "error": "Not found"})
        if rest == "browser-service/call" and method == "POST":
            body = self.read_json() or {}
            res = browser_service.call_tool(
                data,
                str(body.get("name") or ""),
                args=body.get("arguments") or {},
                provider=str(body.get("provider") or ""),
                allow_hireframe_browser=bool(body.get("allow_hireframe_browser", False)),
            )
            return self.send_json(200 if res.get("ok") else 409, res)
        if rest == "browser-service/matrix" and method == "GET":
            import mcp_registry
            return self.send_json(200, {"ok": True, "providers": mcp_registry.build_provider_matrix()})
        if rest == "browser/preference" and method == "GET":
            sp = Path(data) / "settings.json"
            cfg = json.loads(sp.read_text(encoding="utf-8")) if sp.exists() else {}
            mode = cfg.get("browser_mode") or "hireframe_browser"
            cdp_url = cfg.get("cdp_url") or "http://127.0.0.1:9222"
            return self.send_json(200, {
                "ok": True,
                "browser_mode": mode,
                "cdp_url": cdp_url,
                "cdp": browser_runtime.detect_cdp(cdp_url),
            })
        if rest == "browser/preference" and method in ("PUT", "POST"):
            body = self.read_json() or {}
            mode = str(body.get("browser_mode") or "hireframe_browser")
            if mode not in ("hireframe_browser", "my_browser"):
                return self.send_json(400, {"ok": False, "error": "Invalid browser_mode."})
            cdp_url = str(body.get("cdp_url") or "http://127.0.0.1:9222").strip()
            sp = Path(data) / "settings.json"
            with hfcore.locked_file(str(sp)):
                cfg = json.loads(sp.read_text(encoding="utf-8")) if sp.exists() else {}
                cfg["browser_mode"] = mode
                cfg["cdp_url"] = cdp_url
                sp.write_text(json.dumps(cfg, indent=2), encoding="utf-8")
            hfcore.log(data, "dashboard", "browser preference", f"mode={mode}", "settings.json")
            return self.send_json(200, {
                "ok": True,
                "browser_mode": mode,
                "cdp_url": cdp_url,
                "cdp": browser_runtime.detect_cdp(cdp_url),
            })
        if rest == "opportunities/prepare-full-application" and method == "POST":
            body = self.read_json() or {}
            job = {
                "company": str(body.get("company") or "").strip(),
                "role": str(body.get("role") or "").strip(),
                "url": str(body.get("url") or "").strip(),
                "text": str(body.get("text") or body.get("notes") or "").strip(),
            }
            cfg = hfcore.read_config()
            privacy = (cfg.get("PRIVACY") or "local-only").strip().lower()
            master_cv_path = body.get("master_cv_path")
            pref_provider = str(body.get("provider") or "").strip().lower()
            port = self.server.server_address[1]
            srv_url = f"http://127.0.0.1:{port}"
            srv_tok = getattr(self.server, "token", "") or ""
            if body.get("async"):
                if not job["url"]:
                    return self.send_json(409, {"ok": False, "phase": "blocked", "error": "Application URL is required."})
                master = Path(master_cv_path) if master_cv_path else agent_workflows._find_master_cv(data, job_text=job["text"])
                if not master or not master.is_file():
                    return self.send_json(409, {"ok": False, "phase": "blocked", "error": "Missing master CV (.docx in cv/)."})
                existing = agent_sessions.find_resumable_session(data, company=job["company"], role=job["role"], url=job["url"])
                threading.Thread(
                    target=agent_workflows.run_full_application_prep,
                    args=(data, job),
                    kwargs={"master_cv_path": master_cv_path, "privacy": privacy, "preferred_provider": pref_provider, "server_url": srv_url, "server_token": srv_tok},
                    daemon=True,
                ).start()
                return self.send_json(202, {"ok": True, "started": True, "resumed": bool(existing), "phase": "inspecting_tabs" if existing else "generating_cv", "company": job["company"], "role": job["role"]})
            res = agent_workflows.run_full_application_prep(data, job, master_cv_path=master_cv_path, privacy=privacy, preferred_provider=pref_provider, server_url=srv_url, server_token=srv_tok)
            return self.send_json(200 if res.get("ok") else 409, res)
        if rest == "opportunities/prepare-cv-agent" and method == "POST":
            body = self.read_json() or {}
            job = {
                "company": str(body.get("company") or "").strip(),
                "role": str(body.get("role") or "").strip(),
                "url": str(body.get("url") or "").strip(),
                "text": str(body.get("text") or body.get("notes") or "").strip(),
            }
            res = agent_workflows.run_cv_tailoring_session(data, job, master_cv_path=body.get("master_cv_path"))
            return self.send_json(200 if res.get("ok") else 409, res)
        if rest == "opportunities/prepare-application-agent" and method == "POST":
            body = self.read_json() or {}
            job = {
                "company": str(body.get("company") or "").strip(),
                "role": str(body.get("role") or "").strip(),
                "url": str(body.get("url") or "").strip(),
            }
            res = agent_workflows.run_application_prep_session(data, job, cv_path=str(body.get("cv_path") or "").strip())
            return self.send_json(200 if res.get("ok") else 409, res)
        if rest == "opportunities/prepare-cv" and method == "POST":
            body = self.read_json() or {}
            company = str(body.get("company") or "").strip()
            role = str(body.get("role") or "").strip()
            url = str(body.get("url") or "").strip()
            job_text = str(body.get("text") or body.get("notes") or "").strip()
            cv_dir = Path(data) / "cv"
            master_cv = None
            if (cv_dir / "master-cv.docx").is_file():
                master_cv = str(cv_dir / "master-cv.docx")
            elif cv_dir.is_dir():
                cands = sorted(cv_dir.glob("*master*.docx"))
                if cands:
                    master_cv = str(cands[0])
            missing = []
            if not master_cv:
                missing.append("master CV (.docx in cv/)")
            if not job_text:
                missing.append("job description text")
            if missing:
                return self.send_json(200, {"ok": False, "error": "Cannot tailor CV: missing " + " and ".join(missing) + "."})
            job = {"company": company, "role": role, "url": url, "text": job_text, "notes": job_text}
            cv_res = cv_generator.generate_tailored_cv(data, job, master_cv_path=master_cv, export_pdf=True)
            return self.send_json(200, cv_res)
        if rest == "opportunities/fill-form" and method == "POST":
            body = self.read_json() or {}
            url = str(body.get("url") or "").strip()
            if not url:
                return self.send_json(400, {"ok": False, "error": "Application URL is required."})
            company = str(body.get("company") or "").strip()
            role = str(body.get("role") or "").strip()
            cv_path = str(body.get("cv_path") or "").strip()
            job_text = str(body.get("text") or body.get("notes") or "").strip()
            job = {"company": company, "role": role, "url": url, "text": job_text, "notes": job_text}
            cv_by_job = {}
            cv_result = None
            if not cv_path:
                cv_dir = Path(data) / "cv"
                master_cv = None
                if (cv_dir / "master-cv.docx").is_file():
                    master_cv = str(cv_dir / "master-cv.docx")
                elif cv_dir.is_dir():
                    cands = sorted(cv_dir.glob("*master*.docx"))
                    if cands:
                        master_cv = str(cands[0])
                if master_cv and job_text:
                    try:
                        cv_result = cv_generator.generate_tailored_cv(data, job, master_cv_path=master_cv, export_pdf=True)
                        if cv_result.get("ok"):
                            cv_by_job[(hfcore.norm(company), hfcore.norm(role))] = cv_result
                    except Exception:
                        cv_result = None
                else:
                    missing = []
                    if not master_cv:
                        missing.append("master CV (.docx in cv/)")
                    if not job_text:
                        missing.append("job description text")
                    cv_result = {"ok": False, "error": "Tailored CV skipped: missing " + " and ".join(missing) + "."}
            else:
                cv_by_job[(hfcore.norm(company), hfcore.norm(role))] = {
                    "ok": True,
                    "pdf_path": cv_path if cv_path.endswith(".pdf") else "",
                    "docx_path": cv_path if cv_path.endswith(".docx") else "",
                    "docx_tailored": cv_path.endswith(".docx"),
                }
            sp = Path(data) / "settings.json"
            cfg = json.loads(sp.read_text(encoding="utf-8")) if sp.exists() else {}
            opts = {"headless": bool(body.get("headless", False))}
            if cfg.get("browser_mode") == "my_browser":
                opts["cdp_url"] = cfg.get("cdp_url") or "http://127.0.0.1:9222"
                opts["require_authenticated_browser"] = True
            res = daily_engine.prepare_forms_for_jobs(data, [job], cv_by_job, opts=opts)
            if res.get("skipped"):
                return self.send_json(200, {"ok": False, "skipped": res["skipped"], "item": None, "cv": cv_result})
            prep = (res.get("prepared") or [None])[0]
            if prep:
                review_queue.add_prepared(data, prep, run_id="manual")
            iid = review_queue.item_id(company, role, url)
            return self.send_json(200, {"ok": True, "item": prep, "review_item": review_queue.get(data, iid), "cv": cv_result})
        if rest.startswith("review/") and rest.endswith("/open-browser") and method == "POST":
            parts = rest.split("/")
            if len(parts) != 3:
                return self.send(404, "Unknown review action")
            iid = parts[1]
            it = review_queue.get(data, iid)
            if not it:
                return self.send_json(404, {"ok": False, "error": "Review item not found."})
            body = self.read_json() or {}
            sp = Path(data) / "settings.json"
            cfg = json.loads(sp.read_text(encoding="utf-8")) if sp.exists() else {}
            cdp_url = cfg.get("cdp_url") or "http://127.0.0.1:9222" if cfg.get("browser_mode") == "my_browser" else None
            st = browser_runtime.BROWSER.status(data)
            switched = False
            rehydrated = False
            rehydrated_fields = 0
            if st.get("running") and it.get("tab_index") is not None:
                try:
                    browser_runtime.BROWSER.switch_tab(data, int(it["tab_index"]))
                    switched = True
                except Exception:
                    switched = False
            if not switched:
                try:
                    browser_runtime.BROWSER.start(
                        data,
                        headless=bool(body.get("headless", False)),
                        url=it.get("url") or None,
                        agent_id="user",
                        cdp_url=cdp_url,
                        require_authenticated=bool(cdp_url),
                    )
                    if it.get("replay_fields") or it.get("cv"):
                        import form_mapper as _fm
                        import profile_store as _ps
                        import time as _time
                        insp = browser_runtime.BROWSER.inspect(data, actor="milo")
                        sess = insp.get("session") or {}
                        page_data = insp.get("inspection") or {}
                        if sess.get("status") == "waiting_user":
                            return self.send_json(200, {
                                "ok": True, "rehydrated": False, "rehydrated_fields": 0,
                                "restored_fields": [], "failed_fields": [], "manual_required": True,
                                "handoff": sess.get("attention_reason") or "Manual login or verification required.",
                                "item": it, "session": sess,
                            })
                        forms = daily_engine._real_forms(page_data)
                        if not forms:
                            _time.sleep(1.5)
                            insp = browser_runtime.BROWSER.inspect(data, actor="milo")
                            page_data = insp.get("inspection") or page_data
                            forms = daily_engine._real_forms(page_data)
                        prof = _ps.load_profile(data)
                        cv_rel = it.get("cv") or ""
                        restored_list, failed_list = [], []
                        for fm in forms:
                            for f in fm.get("fields") or []:
                                if not f.get("selector") or f.get("is_submit"):
                                    continue
                                m = _fm.map_field(f, prof, cv_path=cv_rel)
                                if m.get("action") == "skip":
                                    continue
                                fidx = int(f.get("frame_index") or 0)
                                label = f.get("label") or f.get("name") or f.get("selector")
                                try:
                                    if m["action"] == "upload_cv":
                                        up_res = browser_runtime.BROWSER.upload_file(data, f["selector"], Path(data) / m["value"], actor="milo", frame_index=fidx)
                                        if ((up_res or {}).get("result") or {}).get("verified") is False:
                                            raise browser_runtime.BrowserRuntimeError("Upload verification failed", error_code="upload_verify_failed")
                                    else:
                                        fl_res = browser_runtime.BROWSER.fill(data, f["selector"], m["value"], actor="milo", field_meta=f, frame_index=fidx)
                                        if ((fl_res or {}).get("result") or {}).get("verified") is False:
                                            raise browser_runtime.BrowserRuntimeError("Post-fill verification mismatch", error_code="fill_verify_failed")
                                    restored_list.append({"field": label, "selector": f["selector"], "frame_index": fidx, "source": m.get("source") or ""})
                                except browser_runtime.BrowserRuntimeError as e:
                                    failed_list.append({"field": label, "selector": f["selector"], "frame_index": fidx, "reason": str(e)})
                        rehydrated_fields = len(restored_list)
                        rehydrated = rehydrated_fields > 0
                        return self.send_json(200, {
                            "ok": True, "rehydrated": rehydrated, "rehydrated_fields": rehydrated_fields,
                            "restored_fields": restored_list, "failed_fields": failed_list,
                            "manual_required": len(failed_list) > 0, "item": it, "session": browser_runtime.BROWSER.status(data),
                        })
                except browser_runtime.BrowserRuntimeError as e:
                    return self.send_json(409, {"ok": False, "error": str(e), "error_code": e.error_code})
            return self.send_json(200, {"ok": True, "rehydrated": rehydrated, "rehydrated_fields": rehydrated_fields, "item": it, "session": browser_runtime.BROWSER.status(data)})
        if rest.startswith("review/") and method == "POST":
            parts = rest.split("/")
            if len(parts) != 3 or parts[2] not in ("approve", "request_changes", "dismiss", "mark_submitted"):
                return self.send(404, "Unknown review action")
            body = self.read_json() or {}
            try:
                it = review_queue.decide(data, parts[1], parts[2], actor=str(body.get("actor") or ""),
                                         confirm=body.get("confirm"), note=str(body.get("note") or ""))
            except review_queue.ApprovalRequired as e:
                return self.send_json(403, {"ok": False, "error": str(e)})
            except LookupError as e:
                return self.send_json(404, {"ok": False, "error": str(e)})
            except ValueError as e:
                return self.send_json(409, {"ok": False, "error": str(e)})
            return self.send_json(200, {"ok": True, "item": it})
        if rest == "schedule" and method == "GET":
            return self.send_json(200, os_scheduler.OSScheduler(data).status())
        if rest == "schedule" and method in ("POST", "PUT"):
            body = self.read_json()
            if body is None:
                return self.send(400, "Bad body")
            sch = os_scheduler.OSScheduler(data)
            try:
                if body.get("action") == "remove":
                    return self.send_json(200, sch.remove())
                cfg = hfcore.read_config()
                return self.send_json(200, sch.install(str(body.get("time") or cfg.get("time") or "08:30"),
                                                       str(body.get("frequency") or cfg.get("frequency") or "daily")))
            except os_scheduler.SchedulerError as e:
                return self.send_json(400, {"ok": False, "error": str(e)})
        if rest == "notifications/prefs" and method == "GET":
            return self.send_json(200, notifier.load_prefs(data))
        if rest == "notifications/prefs" and method in ("POST", "PUT"):
            body = self.read_json()
            if body is None or not isinstance(body, dict):
                return self.send(400, "Bad body")
            prefs = notifier.save_prefs(data, body)
            hfcore.log(data, "dashboard", "notification preferences updated", ", ".join("%s=%s" % (k, v) for k, v in sorted(prefs.items())), notifier.PREFS_FILE)
            return self.send_json(200, prefs)
        if rest == "notifications/pending" and method == "GET":
            notifier.touch_heartbeat(data)  # the desktop app is open and will show these
            return self.send_json(200, {"events": notifier.pending(data)})
        if rest == "notifications/ack" and method == "POST":
            body = self.read_json()
            if body is None or not isinstance(body, dict) or not body.get("id"):
                return self.send(400, "Bad body")
            notifier.acknowledge(data, str(body["id"]), delivered=bool(body.get("delivered", True)), error=str(body.get("error") or ""))
            return self.send_json(200, {"ok": True})
        return None

    def provider_setup_api(self, method, rest):
        """AI provider catalogue, guided setup, Free Starter and usage estimate. Returns None when `rest` is not ours."""
        data = self.data_dir
        if rest == "remote-ai/status" and method == "GET":
            card = remote_ai.card()
            card["jobs"] = {c["provider_id"]: remote_ai.job(c["provider_id"]) for c in card["cards"]}
            return self.send_json(200, card)
        if rest == "remote-ai/test" and method == "POST":
            body = self.read_json() or {}
            pid, model = str(body.get("provider_id") or ""), str(body.get("model") or "")
            if pid not in [p["id"] for p in remote_ai.opencode_providers()] or not model:
                return self.send_json(404, {"ok": False, "error": "That provider is not in your OpenCode config."})
            if body.get("confirm") is not True:
                return self.send_json(400, {"ok": False, "error": "Measuring sends one short request to the remote model. Confirm to continue."})
            hfcore.log(data, "dashboard", "remote model test started", "%s/%s" % (pid, model))
            return self.send_json(200, remote_ai.start_test(pid, model))
        if rest == "provider-setup/catalog" and method == "GET":
            return self.send_json(200, provider_setup.catalog_status())
        if method in ("POST", "PUT") and rest.startswith(("provider-setup/", "free-starter", "usage/quota")):
            body = self.read_json()
            if body is None or not isinstance(body, dict):
                return self.send(400, "Bad body")
            pid = str(body.get("provider") or "")
            if rest.startswith("provider-setup/") and rest != "provider-setup/remove" and pid not in provider_setup.CATALOG:
                return self.send_json(404, {"ok": False, "error": "Unknown provider."})
            if rest == "provider-setup/install":
                res = provider_setup.install(pid, body.get("consent") is True)
                if res.get("ok"):
                    hfcore.log(data, "dashboard", "provider install started", pid)
                return self.send_json(200 if res.get("ok") else 400, res)
            if rest == "provider-setup/uninstall":
                res = provider_setup.uninstall(pid, body.get("consent") is True)
                if res.get("ok"):
                    hfcore.log(data, "dashboard", "provider uninstalled", pid)
                return self.send_json(200 if res.get("ok") else 400, res)
            if rest == "provider-setup/auth":
                res = provider_setup.open_auth(pid)
                return self.send_json(200 if res.get("ok") else 400, res)
            if rest == "provider-setup/verify":
                return self.send_json(200, dict(provider_setup.verify(pid), state=provider_setup.provider_state(pid)))
            if rest == "provider-setup/configure":
                rec = provider_setup.configure(pid)
                return self.send_json(200, {"ok": True, "provider": rec, "state": provider_setup.provider_state(pid)})
            if rest == "provider-setup/remove":
                rid = str(body.get("id") or "")
                reg = providers.delete_provider(rid)
                hfcore.log(data, "dashboard", "provider removed from Hireframe", rid)
                return self.send_json(200, {"ok": True, "registry": reg, "note": "Only Hireframe's entry was removed. The program itself is still installed."})
            if rest == "free-starter/plan":
                return self.send_json(200, free_starter.plan(str(body.get("profile") or "free_starter"),
                                                             allow_cloud=body.get("allow_cloud"), revalidate=bool(body.get("revalidate", False))))
            if rest == "free-starter/apply":
                if body.get("confirm") is not True:
                    return self.send_json(400, {"ok": False, "error": "Applying Free Starter needs your confirmation."})
                cb = body.get("confirm_billing") if isinstance(body.get("confirm_billing"), dict) else {}
                return self.send_json(200, free_starter.apply(data, str(body.get("profile") or "free_starter"), allow_cloud=body.get("allow_cloud") is True, confirm_billing=cb))
            if rest == "usage/quota":
                try:
                    q = free_starter.set_quota(str(body.get("provider_id") or ""), body.get("amount"), str(body.get("unit") or ""), str(body.get("period") or ""))
                except (ValueError, TypeError) as e:
                    return self.send_json(400, {"ok": False, "error": str(e)})
                except LookupError as e:
                    return self.send_json(404, {"ok": False, "error": str(e)})
                return self.send_json(200, {"ok": True, "quota": q})
        if rest == "usage/plan" and method == "GET":
            return self.send_json(200, free_starter.estimate(data))
        return None

    def nora_api(self, method, rest):
        """The Home conversation: messages, CV and portfolio import, confirmations and the AI switch."""
        data = self.data_dir
        q = parse_qs(urlsplit(self.path).query)
        lang = "es" if (q.get("lang") or [""])[0] == "es" else "en"
        if method == "GET":
            if rest == "nora/home":
                return self.send_json(200, concierge.home(data, lang))
            if rest == "nora/ai":
                return self.send_json(200, ai_switch.status(data))
            return self.send(404, "Not found")
        if method != "POST":
            return self.send(405, "Method not allowed")
        try:
            if rest == "nora/cv":  # the file itself, not JSON: a designer's PDF is often over 5 MB
                try:
                    length = int(self.headers.get("Content-Length") or "-1")
                except ValueError:
                    length = -1
                if length < 0 or length > cv_import.MAX_FILE:
                    self.close_connection = True
                    return self.send_json(413, {"ok": False, "error": "That file is over 15 MB. Export a lighter version of your CV."})
                name = unquote(self.headers.get("X-File-Name") or "cv.pdf").replace("\\", "/").split("/")[-1][:120]
                draft = cv_import.stage(data, name, self.rfile.read(length))
                turns = concierge.append(data, concierge.turn("you", name, card={"type": "file", "name": name}), concierge.cv_turn(draft, lang))
                return self.send_json(200, {"ok": True, "turns": turns})
            body = self.read_json()
            if not isinstance(body, dict):
                return self.send(400, "Bad body")
            if rest == "nora/say":
                msg = str(body.get("message") or "").strip()
                if not msg:
                    return self.send_json(400, {"ok": False, "error": "Write something first."})
                return self.send_json(200, concierge.handle(data, msg[:60000], lang, auto_execute=body.get("auto_execute", True) is not False,
                                                             pick=body.get("pick") if isinstance(body.get("pick"), dict) else None))
            if rest == "nora/confirm-profile":
                t, res = concierge.confirm_profile(data, body.get("fields") if isinstance(body.get("fields"), dict) else {}, lang)
                self._update_settings_json(lambda s: s.__setitem__("onboarding_completed", True))
                concierge.append(data, t)
                return self.send_json(200, {"ok": True, "turns": [t], "feeds": res["sources"]["feeds"]})
            if rest == "nora/prefs":
                t = concierge.save_prefs(data, body.get("changes") if isinstance(body.get("changes"), dict) else {}, lang)
                concierge.append(data, t)
                return self.send_json(200, {"ok": True, "turns": [t]})
            if rest == "nora/portfolio":
                t = concierge.save_portfolio(data, str(body.get("url") or ""), body.get("projects") if isinstance(body.get("projects"), list) else [], lang)
                concierge.append(data, t)
                return self.send_json(200, {"ok": True, "turns": [t]})
            if rest == "nora/dismiss":
                kind = str(body.get("card") or "")
                if kind == "profile":
                    cv_import.discard(data)
                concierge.close_card(data, kind, "dismissed")
                return self.send_json(200, {"ok": True})
            if rest == "nora/new":
                concierge.reset(data)
                return self.send_json(200, {"ok": True})
            if rest == "nora/ai":
                res = ai_switch.choose(data, body.get("choice"), allow_cloud=body.get("allow_cloud") is True, allow_paid=body.get("allow_paid") is True)
                return self.send_json(200, res)
        except cv_import.ImportProblem as e:
            return self.send_json(422, {"ok": False, "error": str(e)})
        except hfcore.ConflictError as e:
            return self.send_json(409, {"ok": False, "error": str(e)})
        return self.send(404, "Not found")

    def _engine_start(self, fn):
        """Run the engine on a background thread; answer at once so the dashboard can poll progress."""
        data = self.data_dir
        if daily_engine.engine_status(data)["state"] == "running":
            return self.send_json(409, {"ok": False, "error": "A daily run is already active."})

        def work():
            try:
                fn()
            except Exception as e:  # noqa: BLE001 - surfaced through the run record / activity log
                hfcore.log(data, "engine", "daily engine could not start", str(e)[:200])

        threading.Thread(target=work, name="daily-engine", daemon=True).start()
        return self.send_json(202, {"ok": True, "started": True})

    def api(self, method, rest):
        head = method == "HEAD"
        if rest.startswith("nora/"):
            return self.nora_api(method, rest)
        if rest.startswith(("provider-setup/", "free-starter", "usage/plan", "usage/quota", "remote-ai/")):
            res = self.provider_setup_api(method, rest)
            if res is not None:
                return res
        if rest.startswith(("engine/", "review", "schedule", "notifications/", "opportunities/", "mailbox/", "browser/preference", "browser-service/", "agent-sessions")):
            res = self.engine_api(method, rest)
            if res is not None:
                return res
        if rest.startswith("chat/") or rest.startswith("sources/"):
            return self.chat_api(method, rest, urlsplit(self.path).query)
        sys_res = self.system_api(method, rest)
        if sys_res is not None:
            return sys_res
        if rest == "ping" and method in ("GET", "HEAD"):
            return self.send_json(200, {"ok": True, "name": self.data_dir.name}, head=head)
        if rest.startswith("file/"):
            name = unquote(rest[len("file/"):])
            if "/" in name or "\\" in name or not can_read(name):
                return self.send(403, "File not allowed", head=head)
            target = self.data_dir / name
            if method in ("GET", "HEAD"):
                if not target.is_file():
                    return self.send(404, "Not found", head=head)
                extra = {
                    "X-Mtime": str(mtime_ms(target)),
                    "X-File-Fingerprint": hfcore.file_fingerprint(target),
                }
                body = b"" if head else target.read_bytes()
                if head:
                    extra["X-Size"] = str(target.stat().st_size)
                return self.send(200, body, "text/plain; charset=utf-8", extra=extra, head=head)
            if method == "PUT":
                if not can_write(name):
                    return self.send(403, "Read only", head=False)
                try:
                    length = int(self.headers.get("Content-Length") or "-1")
                except ValueError:
                    length = -1
                if length < 0 or length > MAX_BODY:
                    return self.send(413, "Too large or no length")
                data = self.rfile.read(length)
                expected_fp = self.headers.get("X-Expected-Fingerprint")
                expected = self.headers.get("X-Expected-Mtime")
                try:
                    new_fp = hfcore.atomic_update_bytes(target, data, expected_fp=expected_fp, expected_mtime_ms=expected)
                except hfcore.ConflictError as e:
                    return self.send(409, str(e))
                return self.send(200, "", extra={
                    "X-Mtime": str(mtime_ms(target)),
                    "X-File-Fingerprint": new_fp,
                })
        return self.send(404, "Not found", head=head)


def free_port(start):
    for port in range(start, start + 11):
        with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as s:
            try:
                s.bind(("127.0.0.1", port))
                return port
            except OSError:
                continue
    return None


class _HireframeHTTPServer(ThreadingHTTPServer):
    request_queue_size = 128
    daemon_threads = True
    allow_reuse_address = True


def main():
    ap = argparse.ArgumentParser(description="Serve the hireframe dashboard with your folder connected.")
    ap.add_argument("--data", help="your private folder (default from config, then ~/Documents/hireframe-private)")
    ap.add_argument("--repo", help="hireframe repo root containing app/ and design/brand/assets/")
    ap.add_argument("--port", type=int, default=DEFAULT_PORT)
    ap.add_argument("--no-open", action="store_true", help="do not open the browser")
    ap.add_argument("--ensure-data", action="store_true", help="create the private folder if it does not exist")
    ap.add_argument("--ready-json", action="store_true", help="print a single HIREFRAME_READY JSON line on stdout")
    args = ap.parse_args()

    repo_raw = args.repo or os.environ.get("HIREFRAME_REPO")
    repo_root = Path(os.path.expanduser(repo_raw)).resolve() if repo_raw else REPO
    STATIC["/app/"] = repo_root / "app"
    STATIC["/design/"] = repo_root / "design"
    STATIC["/story/"] = repo_root / "story"

    data = resolve_data(args.data)
    if not data.is_dir():
        if args.ensure_data:
            data.mkdir(parents=True, exist_ok=True)
            # A desktop install lands here without the installer: create the same starter files.
            hireframe.setup_private(data, hfcore.read_config())
        else:
            print("Your folder does not exist: %s" % data)
            print("Run ./install.sh first, or pass --data with the folder that holds tracker.csv.")
            return 1
    try:
        if data == REPO or REPO in data.parents:
            print("Warning: your folder is inside the hireframe repo. Keep it outside so it never gets committed.")
    except RuntimeError:
        pass

    port = free_port(args.port)
    if port is None:
        print("No free port from %d to %d." % (args.port, args.port + 10))
        return 1

    Handler.data_dir = data
    Handler.token = secrets.token_urlsafe(24)
    Handler.port = port
    httpd = _HireframeHTTPServer(("127.0.0.1", port), Handler)

    url = "http://127.0.0.1:%d/app/?token=%s" % (port, Handler.token)
    if args.ready_json:
        print("HIREFRAME_READY " + json.dumps({"url": url, "port": port, "data": str(data)}), flush=True)
    print("hireframe is running on this computer only.", flush=True)
    print("Folder: %s" % data, flush=True)
    print("Open:   %s" % url, flush=True)
    print("Close this window or press Ctrl+C to stop.", flush=True)
    if not args.no_open:
        threading.Timer(0.4, lambda: webbrowser.open(url)).start()
    scheduler.DAEMON.start(data)
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        scheduler.DAEMON.stop()
        browser_runtime.BROWSER.stop_all()
        httpd.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
