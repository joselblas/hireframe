#!/usr/bin/env python3
"""AI provider catalogue and guided setup: Discover > Install > Authenticate > Test > Configure > Ready.

Rules this module keeps:
* Nothing is installed without an explicit consent flag from the person, and only with the argument arrays
  listed here (shell=False). No sudo, no shell profile edits: tools go to ~/.hireframe/tools.
* Hireframe never asks for, receives or stores a password or token. Signing in happens in the provider's own
  official flow, in a terminal and browser the person controls.
* "Installed", "signed in", "usable by Hireframe" and "tested" are separate facts. Ready means a real,
  harmless text request succeeded through the same restricted runner the tasks use.
* Only what is written in CATALOG is claimed. Where Hireframe has no verified installer or no verified
  text-only mode, the entry says so instead of guessing.

Stdlib only, Python 3.8+.
"""
import json
import os
import platform
import shlex
import shutil
import stat
import subprocess
import sys
import threading
import time
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cli_agent_runner  # noqa: E402
import hfcore  # noqa: E402
import providers  # noqa: E402

STEPS = ("discover", "install", "authenticate", "test", "configure", "ready")
INSTALL_TIMEOUT_SEC = 900
LOG_KEEP = 25


def tools_dir():
    return Path(os.environ.get("HIREFRAME_TOOLS_DIR") or (Path.home() / ".hireframe" / "tools"))


def tools_bin():
    return tools_dir() / "bin"


# cost_model: free_tier | subscription | api_billing | local | unknown. It describes the provider, not what this person pays.
CATALOG = {
    "codex": {
        "template": "codex", "name": "Codex CLI", "vendor": "OpenAI",
        "does": "OpenAI's coding agent. Hireframe runs it text-only (read-only, no tools) for writing and reasoning.",
        "cost_model": "subscription",
        "cost_note": "Included with a ChatGPT plan that offers Codex, or billed per use if you sign in with an OpenAI API key. Check your plan for the current allowance.",
        "docs": "https://developers.openai.com/codex/cli",
        "install": [{"id": "npm", "label": "npm package @openai/codex", "type": "npm", "package": "@openai/codex"}],
        "auth": {"argv": ["login"], "how": "Opens a browser to sign in with your ChatGPT account (or choose an API key in the CLI)."},
    },
    "claude": {
        "template": "claude", "name": "Claude Code", "vendor": "Anthropic",
        "does": "Anthropic's coding agent. Hireframe runs it text-only (no tools) for writing and reasoning.",
        "cost_model": "subscription",
        "cost_note": "Needs a Claude subscription or Anthropic API billing. There is no free tier.",
        "docs": "https://docs.claude.com/en/docs/claude-code/setup",
        "install": [{"id": "npm", "label": "npm package @anthropic-ai/claude-code", "type": "npm", "package": "@anthropic-ai/claude-code"}],
        "auth": {"argv": [], "how": "Starts Claude Code, which asks you to sign in with your Claude account in the browser."},
    },
    "gemini_cli": {
        "template": "gemini_cli", "name": "Gemini CLI", "vendor": "Google",
        "does": "Google's command-line agent. Hireframe runs it text-only (plan mode, sandboxed).",
        "cost_model": "free_tier",
        "cost_note": "Has a free tier with daily limits when you sign in with a personal Google account. Limits and eligibility change: check the Gemini CLI documentation.",
        "docs": "https://github.com/google-gemini/gemini-cli",
        "install": [{"id": "npm", "label": "npm package @google/gemini-cli", "type": "npm", "package": "@google/gemini-cli"}],
        "auth": {"argv": [], "how": "Starts Gemini CLI. Choose 'Login with Google' and finish in the browser."},
    },
    "opencode": {
        "template": "opencode", "name": "OpenCode", "vendor": "OpenCode",
        "does": "Open-source coding agent that can use many model providers, including some free models.",
        "cost_model": "free_tier",
        "cost_note": "OpenCode has offered some free models; which ones, and for how long, changes. Other providers use your own account or key.",
        "docs": "https://opencode.ai/docs",
        "install": [{"id": "npm", "label": "npm package opencode-ai", "type": "npm", "package": "opencode-ai"}],
        "auth": {"argv": ["auth", "login"], "how": "Choose a provider in the terminal and sign in or paste a key there, not in Hireframe."},
    },
    "mistral_vibe": {
        "template": "mistral_vibe", "name": "Mistral Vibe", "vendor": "Mistral AI",
        "does": "Mistral's command-line coding agent.",
        "cost_model": "unknown",
        "cost_note": "Needs a Mistral account. Check Mistral's current plans for any included or free usage.",
        "docs": "https://docs.mistral.ai/",
        "install": [
            {"id": "uv", "label": "uv tool install mistral-vibe", "type": "uv", "package": "mistral-vibe"},
            {"id": "venv", "label": "pip install mistral-vibe into a private virtualenv", "type": "venv", "package": "mistral-vibe", "posix_only": True},
        ],
        "auth": {"argv": ["--setup"], "how": "Runs Vibe's own setup in the terminal, where you enter your Mistral key yourself."},
    },
    "antigravity": {
        "template": "antigravity", "name": "Antigravity CLI", "vendor": "Google",
        "does": "Command-line agent from Antigravity.",
        "cost_model": "unknown",
        "cost_note": "Check the Antigravity plan you use.",
        "docs": "https://antigravity.google/",
        "install": [],
        "install_manual": "Hireframe has no verified installer for Antigravity. Install it from the official Antigravity site, then come back and press Check again.",
        "auth": {"argv": [], "how": "Sign in inside Antigravity's own flow."},
    },
    "goose": {
        "template": "goose", "name": "Goose", "vendor": "Block", "listed": "if_installed",
        "does": "Open-source agent. Detected only.",
        "cost_model": "unknown", "cost_note": "Depends on the model provider you configure in Goose.",
        "docs": "https://block.github.io/goose/", "install": [], "install_manual": "Install it from the official Goose documentation.",
        "auth": {"argv": [], "how": "Configured inside Goose."},
    },
    "aider": {
        "template": "aider", "name": "Aider", "vendor": "Aider", "listed": "if_installed",
        "does": "Open-source pair-programming agent. Detected only.",
        "cost_model": "unknown", "cost_note": "Depends on the model provider you configure in Aider.",
        "docs": "https://aider.chat/docs/install.html", "install": [], "install_manual": "Install it from the official Aider documentation.",
        "auth": {"argv": [], "how": "Configured inside Aider."},
    },
}

COST_TEXT = {
    "free_tier": "Free tier available (with limits)",
    "subscription": "Needs a subscription or API billing",
    "api_billing": "Billed per use",
    "local": "Runs on this computer, no usage cost",
    "unknown": "Cost depends on your account",
}


# ------------------------------------------------------------------ environment
def environment():
    sysname = platform.system()
    return {"os": {"Darwin": "macOS", "Windows": "Windows", "Linux": "Linux"}.get(sysname, sysname), "system": sysname,
            "arch": platform.machine() or "unknown",
            "npm": bool(_which("npm")), "node": bool(_which("node")), "uv": bool(_which("uv")), "python3": bool(_which("python3") or _which("python")),
            "tools_dir": str(tools_dir())}


def _which(name):
    path = cli_agent_runner._augmented_path(os.environ.get("PATH", ""))
    extra = str(tools_bin())
    return shutil.which(name, path=extra + os.pathsep + path)


def resolve(provider_id):
    tpl = providers.PROVIDER_TEMPLATES.get(provider_id) or {}
    exe = tpl.get("executable") or provider_id
    return exe, cli_agent_runner._resolve_executable(exe)


def supported_by_hireframe(provider_id):
    tpl = providers.PROVIDER_TEMPLATES.get(provider_id) or {}
    _, contract = cli_agent_runner.get_agent_contract(tpl.get("provider") or provider_id)
    return bool(contract and contract.get("supported") and contract.get("restrictions_enforceable")), (contract or {}).get("unsupported_reason", "")


# ------------------------------------------------------------------ install plan
def install_plan(provider_id, env=None):
    """What Hireframe would run on this machine, or why it cannot. Never executes anything."""
    env = env or environment()
    c = CATALOG.get(provider_id)
    if not c:
        return {"available": False, "reason": "Unknown provider.", "methods": []}
    last_reason = ""
    for m in c.get("install") or []:
        if m.get("posix_only") and env["system"] == "Windows":
            continue
        steps, why = None, ""
        if m["type"] == "npm":
            if not env["npm"]:
                why = "Needs Node.js with npm. Install Node.js from nodejs.org, then press Check again."
            else:
                steps = [["npm", "install", "-g", "--prefix", str(tools_dir()), m["package"]]]
        elif m["type"] == "uv":
            if not env["uv"]:
                why = "uv is not installed."
            else:
                steps = [["uv", "tool", "install", m["package"]]]
        elif m["type"] == "venv":
            if not env["python3"]:
                why = "Python 3 was not found."
            else:
                venv = tools_dir() / "venvs" / provider_id
                py = _which("python3") or _which("python")
                steps = [[py, "-m", "venv", str(venv)], [str(venv / "bin" / "pip"), "install", m["package"]]]
        if steps:
            return {"available": True, "method": m["id"], "label": m["label"], "steps": steps,
                    "preview": " && ".join(" ".join(shlex.quote(a) for a in st) for st in steps),
                    "writes_to": str(tools_dir()) if m["type"] in ("npm", "venv") else "uv's own tool directory",
                    "elevated": False, "docs": c.get("docs", "")}
        last_reason = why or last_reason
    reason = last_reason or c.get("install_manual") or "No verified installer."
    return {"available": False, "reason": reason, "manual": c.get("install_manual", ""), "docs": c.get("docs", "")}


# ------------------------------------------------------------------ persistent, resumable state
def _state_path():
    return hfcore.CONFIG_DIR / "provider-setup.json"


def _read_state():
    try:
        raw = json.loads(_state_path().read_text(encoding="utf-8"))
        return raw if isinstance(raw, dict) else {}
    except (OSError, ValueError):
        return {}


def _update_state(provider_id, **fields):
    path = _state_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with hfcore.locked_file(path):
        st = _read_state()
        cur = st.setdefault(provider_id, {})
        cur.update(fields)
        cur["updated"] = datetime.now().isoformat(timespec="seconds")
        hfcore.write_text_atomic(path, json.dumps(st, indent=1) + "\n")
        return dict(cur)


def _append_log(provider_id, line):
    with hfcore.locked_file(_state_path()):
        st = _read_state()
        cur = st.setdefault(provider_id, {})
        log = cur.setdefault("log", [])
        log.append(str(line)[:300])
        del log[:-LOG_KEEP]
        hfcore.write_text_atomic(_state_path(), json.dumps(st, indent=1) + "\n")


_RUNNING = {}
_RUNNING_LOCK = threading.Lock()


def install(provider_id, consent, runner=None):
    """Start the install on a background thread. Needs consent=True, spelled out by the caller."""
    if consent is not True:
        return {"ok": False, "error": "Installing software needs your explicit consent."}
    plan = install_plan(provider_id)
    if not plan["available"]:
        return {"ok": False, "error": plan["reason"], "manual": plan.get("manual", "")}
    with _RUNNING_LOCK:
        t = _RUNNING.get(provider_id)
        if t and t.is_alive():
            return {"ok": True, "started": False, "message": "Already installing."}
        _update_state(provider_id, install={"status": "running", "method": plan["method"], "started": datetime.now().isoformat(timespec="seconds"), "error": ""}, log=[])
        t = threading.Thread(target=_do_install, args=(provider_id, plan, runner), name="provider-install-%s" % provider_id, daemon=True)
        _RUNNING[provider_id] = t
        t.start()
    return {"ok": True, "started": True, "plan": {k: plan[k] for k in ("method", "label", "preview", "writes_to")}}


def _do_install(provider_id, plan, runner=None):
    run = runner or _run_step
    env = dict(os.environ)
    env["PATH"] = cli_agent_runner._augmented_path(env.get("PATH", ""))
    try:
        tools_dir().mkdir(parents=True, exist_ok=True)
        for argv in plan["steps"]:
            _append_log(provider_id, "$ " + " ".join(argv))
            rc, out = run(argv, env)
            for ln in (out or "").strip().splitlines()[-6:]:
                _append_log(provider_id, ln)
            if rc != 0:
                raise RuntimeError(_friendly_install_error(out))
        if plan["method"] == "venv":
            _link_venv_tool(provider_id)
        exe, path = resolve(provider_id)
        if not path:
            raise RuntimeError("The installer finished but '%s' was not found afterwards. Check the log, or install it from the official page." % exe)
        _update_state(provider_id, install={"status": "done", "method": plan["method"], "finished": datetime.now().isoformat(timespec="seconds"), "error": "", "path": path})
    except Exception as e:  # noqa: BLE001 - reported to the person, never raised into the app
        _update_state(provider_id, install={"status": "failed", "method": plan.get("method"), "finished": datetime.now().isoformat(timespec="seconds"), "error": str(e)[:300]})


def _run_step(argv, env):
    try:
        r = subprocess.run(argv, capture_output=True, text=True, timeout=INSTALL_TIMEOUT_SEC, env=env, shell=False)
        return r.returncode, (r.stdout or "") + (r.stderr or "")
    except subprocess.TimeoutExpired:
        return 1, "The installer took longer than %d minutes and was stopped." % (INSTALL_TIMEOUT_SEC // 60)
    except OSError as e:
        return 1, str(e)


def _friendly_install_error(out):
    low = (out or "").lower()
    if "eacces" in low or "permission denied" in low:
        return "The installer was refused permission. Hireframe installs into %s and never uses sudo; check that folder's permissions." % tools_dir()
    if "enotfound" in low or "network" in low or "could not resolve" in low:
        return "No network connection to the package registry. Check your connection and try again."
    last = [ln for ln in (out or "").strip().splitlines() if ln.strip()]
    return (last[-1] if last else "The installer failed.")[:240]


def _link_venv_tool(provider_id):
    exe, _ = resolve(provider_id)
    target = tools_dir() / "venvs" / provider_id / "bin" / exe
    if target.exists():
        tools_bin().mkdir(parents=True, exist_ok=True)
        link = tools_bin() / exe
        try:
            if link.is_symlink() or link.exists():
                link.unlink()
            link.symlink_to(target)
        except OSError:
            pass


# ------------------------------------------------------------------ authentication (official flow, in the person's terminal)
def auth_command(provider_id):
    c = CATALOG.get(provider_id)
    if not c:
        return None
    exe, path = resolve(provider_id)
    if not path:
        return None
    argv = [path] + list(c["auth"].get("argv") or [])
    return {"argv": argv, "command": " ".join(shlex.quote(a) for a in argv), "how": c["auth"].get("how", "")}


def open_auth(provider_id, opener=None):
    """Open the provider's own sign-in in a terminal window. Hireframe never sees what is typed there."""
    cmd = auth_command(provider_id)
    if not cmd:
        return {"ok": False, "error": "Install it first.", "opened": False}
    name = CATALOG[provider_id]["name"]
    sysname = platform.system()
    opened, detail = False, ""
    try:
        if sysname == "Darwin":
            launcher = tools_dir() / ("sign-in-%s.command" % provider_id)
            tools_dir().mkdir(parents=True, exist_ok=True)
            launcher.write_text("#!/bin/bash\nclear\necho 'Signing in to %s. When it says you are signed in, close this window and go back to Hireframe.'\necho\n%s\n" % (name, cmd["command"]), encoding="utf-8")
            launcher.chmod(launcher.stat().st_mode | stat.S_IXUSR)
            (opener or subprocess.run)(["open", str(launcher)], capture_output=True, timeout=10)
            opened = True
        elif sysname == "Windows":
            (opener or subprocess.run)(["cmd", "/c", "start", "", "cmd", "/k"] + cmd["argv"], capture_output=True, timeout=10)
            opened = True
        else:
            term = next((t for t in ("x-terminal-emulator", "gnome-terminal", "konsole", "xterm") if shutil.which(t)), "")
            if term:
                flag = "--" if term == "gnome-terminal" else "-e"
                (opener or subprocess.run)([term, flag] + cmd["argv"], capture_output=True, timeout=10)
                opened = True
    except (OSError, subprocess.SubprocessError) as e:
        detail = str(e)[:160]
    _update_state(provider_id, auth={"status": "started" if opened else "manual", "at": datetime.now().isoformat(timespec="seconds")})
    return {"ok": True, "opened": opened, "command": cmd["command"], "how": cmd["how"],
            "message": ("A terminal window opened with %s's own sign-in." % name) if opened else
                       ("Could not open a terminal here. Run this command in your own terminal: %s" % cmd["command"]) + ((" (%s)" % detail) if detail else "")}


# ------------------------------------------------------------------ configure, verify
def configure(provider_id):
    """Create or update the one canonical record for this installation. Idempotent."""
    c = CATALOG.get(provider_id)
    if not c:
        raise ValueError("Unknown provider: " + provider_id)
    tpl = providers.PROVIDER_TEMPLATES[c["template"]]
    return providers.upsert_provider({"template": c["template"], "type": "cli_agent", "provider": tpl["provider"], "enabled": True})


def verify(provider_id):
    """Test with a real, harmless text request through the same restricted runner the tasks use."""
    exe, path = resolve(provider_id)
    if not path:
        return {"ok": False, "stage": "install", "error": "'%s' is not installed yet." % exe}
    rec = configure(provider_id)
    ok_supported, why = supported_by_hireframe(provider_id)
    res = providers.test_provider(rec["id"])
    _update_state(provider_id, test={"at": datetime.now().isoformat(timespec="seconds"), "ok": bool(res.get("ok") and ok_supported), "error": res.get("error", "")})
    if not ok_supported:
        return {"ok": False, "stage": "configure", "installed": True, "error": why or "Hireframe has no verified text-only mode for this agent.", "provider": res.get("provider")}
    if not res.get("ok"):
        auth_problem = providers._is_auth_error(res.get("error"))
        return {"ok": False, "stage": "authenticate" if auth_problem else "test", "error": res.get("error") or "The test request failed.",
                "hint": "Sign in with the button above, then test again." if auth_problem else "", "provider": res.get("provider")}
    return {"ok": True, "stage": "ready", "provider": res.get("provider")}


# ------------------------------------------------------------------ the picture the Settings screen needs
def _record_for(reg, provider_id):
    tpl = providers.PROVIDER_TEMPLATES.get(provider_id) or {}
    prov = (tpl.get("provider") or provider_id).lower()
    return next((p for p in reg.get("providers", []) if p.get("type") == "cli_agent" and (p.get("provider") or "").lower() == prov), None)


def provider_state(provider_id, reg=None, privacy=None):
    """Live state of one catalogue entry, computed now rather than read from an old discovery."""
    c = CATALOG[provider_id]
    reg = reg or providers.load_registry()
    exe, path = resolve(provider_id)
    supported, why = supported_by_hireframe(provider_id)
    rec = _record_for(reg, provider_id)
    saved = _read_state().get(provider_id, {})
    installed = bool(path)
    authenticated = None if not rec else rec.get("auth_verified")
    tested = bool(rec and rec.get("tested_text_generation") and rec.get("last_status") == "ok")
    configured = bool(rec and rec.get("enabled", True))
    steps = {
        "discover": True,
        "install": installed,
        "authenticate": bool(authenticated) if supported else False,
        "test": tested,
        "configure": configured and installed,
    }
    steps["ready"] = bool(supported and all(steps[k] for k in ("install", "authenticate", "test", "configure")))
    next_step = next((k for k in STEPS if not steps[k]), "ready")
    if not supported and installed:
        next_step = "configure"
    inst = saved.get("install") or {}
    return {
        "id": provider_id, "name": c["name"], "vendor": c.get("vendor", ""), "does": c["does"],
        "cost_model": c["cost_model"], "cost_text": COST_TEXT.get(c["cost_model"], ""), "cost_note": c["cost_note"], "docs": c.get("docs", ""),
        "installed": installed, "path": path or "", "executable": exe,
        "supported": supported, "unsupported_reason": why,
        "can_use": ["text generation", "reasoning"] if supported else [],
        "cannot_use": [] if supported else [why or "No verified text-only mode."],
        "authenticated": authenticated, "tested": tested, "configured": configured, "record_id": (rec or {}).get("id", ""),
        "enabled": bool(rec and rec.get("enabled", True)), "last_status": (rec or {}).get("last_status", ""), "last_error": (rec or {}).get("last_error", ""),
        "last_tested": (rec or {}).get("last_tested", ""), "history": list((rec or {}).get("history") or [])[-8:],
        "steps": steps, "next_step": next_step, "ready": steps["ready"],
        "install_state": inst.get("status", ""), "install_error": inst.get("error", ""), "install_log": (saved.get("log") or [])[-6:],
        "install_plan": install_plan(provider_id), "auth": auth_command(provider_id) and {"how": c["auth"].get("how", ""), "command": auth_command(provider_id)["command"]},
        "listed": c.get("listed", "always"),
    }


def catalog_status(privacy=None):
    reg = providers.load_registry()
    env = environment()
    items = [provider_state(pid, reg=reg, privacy=privacy) for pid in CATALOG]
    items = [i for i in items if i["listed"] == "always" or i["installed"]]
    return {"environment": env, "providers": items, "tools_dir": env["tools_dir"]}
