#!/usr/bin/env python3
"""Remote AI: OpenCode running locally, with its model served by another machine over Tailscale.

Two different things, kept apart on purpose:
* the local agent: the OpenCode program on this computer. Hireframe runs it text-only, every tool denied, so the
  agent's tools never touch your files or commands.
* the remote inference: an OpenAI-compatible server (for example Lemonade) on another machine that only
  generates text.

This module reads what you already set up in OpenCode, checks Tailscale and the server, and measures the model.
It does not install or change Tailscale, does not copy or store API keys (a key is read into memory for the
duration of one request and dropped), and does not edit OpenCode's own config files.

Stdlib only, Python 3.8+.
"""
import json
import os
import re
import shutil
import socket
import subprocess
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import cli_agent_runner  # noqa: E402
import hfcore  # noqa: E402
import providers  # noqa: E402

# A measured profile decides what a remote model may be used for. Never "strong": CV tailoring and answers
# stay with models that have proven themselves.
SLOW_MS = 45000
COUNT_PROMPT = "Write the whole numbers from 1 to 30 separated by commas. Output only the numbers."


# ------------------------------------------------------------------ OpenCode's own config (read only)
def _config_dir():
    return Path(os.environ.get("OPENCODE_CONFIG_DIR") or (Path.home() / ".config" / "opencode"))


def _load_jsonc(path):
    try:
        text = Path(path).read_text(encoding="utf-8")
    except OSError:
        return {}
    try:
        return json.loads(text)
    except ValueError:
        stripped = re.sub(r"^\s*//.*$", "", text, flags=re.M)
        try:
            return json.loads(stripped)
        except ValueError:
            return {}


def opencode_config():
    """Merged view of the user's global OpenCode config files. Later files win. Never written."""
    merged = {}
    for name in ("opencode.json", "opencode.jsonc"):
        cfg = _load_jsonc(_config_dir() / name)
        for k, v in cfg.items():
            if isinstance(v, dict) and isinstance(merged.get(k), dict):
                merged[k].update(v)
            else:
                merged[k] = v
    return merged


def _resolve_env_ref(value):
    m = re.fullmatch(r"\{env:([A-Za-z0-9_]+)\}", str(value or "").strip())
    return os.environ.get(m.group(1), "") if m else str(value or "")


def opencode_providers():
    """Providers in the OpenCode config that point at an address. Names and addresses only: never the key."""
    cfg = opencode_config()
    out = []
    for section, opts_key in (("provider", "options"), ("providers", "settings")):
        for pid, p in (cfg.get(section) or {}).items():
            if not isinstance(p, dict):
                continue
            opts = p.get(opts_key) or p.get("options") or p.get("settings") or {}
            base = str(opts.get("baseURL") or opts.get("baseUrl") or "").strip()
            if not base:
                continue
            host = urllib.parse.urlparse(base).hostname or ""
            key_raw = opts.get("apiKey") or opts.get("api_key") or ""
            out.append({"id": pid, "name": p.get("name") or pid, "base_url": base, "host": host,
                        "models": sorted((p.get("models") or {}).keys()), "has_key": bool(_resolve_env_ref(key_raw)),
                        "tailnet": host.endswith(".ts.net") or bool(re.match(r"^100\.(6[4-9]|[7-9]\d|1[01]\d|12[0-7])\.", host))})
    return out


def opencode_default_model():
    m = opencode_config().get("model")
    if isinstance(m, dict):
        return "%s/%s" % (m.get("providerID", ""), m.get("model", "")) if m.get("providerID") else ""
    return str(m or "")


def _key_for(provider_id):
    """Read the key into memory for one request. Never logged, returned to callers or written anywhere."""
    cfg = opencode_config()
    for section, opts_key in (("provider", "options"), ("providers", "settings")):
        p = (cfg.get(section) or {}).get(provider_id)
        if isinstance(p, dict):
            opts = p.get(opts_key) or p.get("options") or p.get("settings") or {}
            return _resolve_env_ref(opts.get("apiKey") or opts.get("api_key") or "")
    return ""


# ------------------------------------------------------------------ Tailscale (read only)
def _tailscale_binary():
    cands = [shutil.which("tailscale"), "/usr/local/bin/tailscale", "/opt/homebrew/bin/tailscale",
             "/Applications/Tailscale.app/Contents/MacOS/Tailscale", r"C:\Program Files\Tailscale\tailscale.exe"]
    return next((c for c in cands if c and os.path.isfile(c) and os.access(c, os.X_OK)), "")


def tailscale_status(runner=None):
    """Installed, connected and who is on the tailnet. Hireframe never installs, starts or changes Tailscale."""
    exe = _tailscale_binary()
    if not exe:
        return {"installed": False, "state": "not_installed", "peers": {}, "detail": "Tailscale is not installed. Install it from tailscale.com if you want to reach a remote model."}
    try:
        r = (runner or subprocess.run)([exe, "status", "--json"], capture_output=True, text=True, timeout=10, stdin=subprocess.DEVNULL)
        j = json.loads(r.stdout or "{}")
    except (OSError, subprocess.SubprocessError, ValueError) as e:
        return {"installed": True, "state": "unknown", "peers": {}, "detail": "Tailscale did not answer: %s" % str(e)[:100]}
    backend = str(j.get("BackendState") or "")
    state = {"Running": "connected", "Stopped": "stopped", "NeedsLogin": "needs_login", "NeedsMachineAuth": "needs_login"}.get(backend, "unknown")
    peers = {}
    for p in (j.get("Peer") or {}).values():
        dns = str(p.get("DNSName") or "").rstrip(".").lower()
        if dns:
            peers[dns] = {"online": bool(p.get("Online")), "os": p.get("OS") or "", "hostname": p.get("HostName") or ""}
    detail = {"connected": "Tailscale is connected.", "stopped": "Tailscale is installed but turned off. Turn it on from its menu bar icon.",
              "needs_login": "Tailscale needs you to sign in. Open the Tailscale app.", "unknown": "Tailscale reported state %r." % backend}[state]
    return {"installed": True, "state": state, "self": (j.get("Self") or {}).get("HostName", ""), "peers": peers, "detail": detail}


# ------------------------------------------------------------------ the server
def probe(base_url, api_key="", timeout=8):
    """Reach an OpenAI-compatible server and list its models. Says which step failed: DNS, network, auth or server."""
    u = urllib.parse.urlparse(base_url)
    host, port = u.hostname or "", u.port or (443 if u.scheme == "https" else 80)
    t0 = time.monotonic()
    try:
        socket.getaddrinfo(host, port)
    except socket.gaierror:
        return {"ok": False, "stage": "dns", "message": "The name %s could not be resolved. If it is a Tailscale name, Tailscale is probably off." % host, "models": []}
    try:
        socket.create_connection((host, port), timeout=timeout).close()
    except (OSError, socket.timeout):
        return {"ok": False, "stage": "network", "message": "%s did not accept a connection on port %s. The machine may be off or the service stopped." % (host, port), "models": []}
    req = urllib.request.Request(base_url.rstrip("/") + "/models", headers={"Authorization": "Bearer " + api_key} if api_key else {})
    try:
        with urllib.request.urlopen(req, timeout=timeout) as r:
            j = json.loads(r.read().decode("utf-8", errors="replace"))
        ids = [m.get("id") for m in (j.get("data") or []) if isinstance(m, dict) and m.get("id")]
        return {"ok": True, "stage": "ok", "message": "The server answered.", "models": ids, "latency_ms": int((time.monotonic() - t0) * 1000)}
    except urllib.error.HTTPError as e:
        if e.code in (401, 403):
            return {"ok": False, "stage": "auth" if api_key else "auth_needed", "status": e.code,
                    "message": ("The server rejected the API key." if api_key else "The server is reachable and asks for an API key."), "models": [], "latency_ms": int((time.monotonic() - t0) * 1000)}
        return {"ok": False, "stage": "server", "status": e.code, "message": "The server answered with an error (%d)." % e.code, "models": []}
    except (OSError, ValueError, socket.timeout) as e:
        return {"ok": False, "stage": "server", "message": "The server did not return a model list: %s" % str(e)[:100], "models": []}


def _peer(ts, host):
    return (ts.get("peers") or {}).get((host or "").lower())


def inspect(runner=None, prober=None):
    """Everything the Remote AI card needs, from what exists now."""
    ts = tailscale_status(runner)
    cfgs = opencode_providers()
    default = opencode_default_model()
    items = []
    for p in cfgs:
        key = _key_for(p["id"])
        peer = _peer(ts, p["host"])
        if p["tailnet"] and ts["state"] != "connected":
            cause, conn = ("tailscale_off" if ts["installed"] else "tailscale_missing"), "disconnected"
            res = {"ok": False, "stage": "tailscale", "message": ts["detail"], "models": []}
        else:
            res = (prober or probe)(p["base_url"], key)
            conn = "connected" if res["ok"] else ("needs_attention" if res["stage"] in ("auth", "auth_needed", "server") else "disconnected")
            cause = res["stage"]
        key = ""  # dropped
        wanted = [m for m in p["models"]]
        present = [m for m in wanted if m in res.get("models", [])]
        items.append({**p, "connection": conn, "cause": cause, "message": res["message"], "latency_ms": res.get("latency_ms"),
                      "server_models": res.get("models", []), "configured_models_available": present,
                      "peer_online": (peer or {}).get("online"), "peer_os": (peer or {}).get("os", ""),
                      "is_default": bool(default) and default.startswith(p["id"] + "/")})
    return {"tailscale": ts, "providers": items, "opencode_default_model": default}


# ------------------------------------------------------------------ measuring the model
def tier_of(profile):
    """What a remote model may be trusted with, from what was measured. Never strong."""
    if not profile or not profile.get("ok"):
        return "unavailable"
    slow = (profile.get("latency_ms") or 0) > SLOW_MS
    if slow or profile.get("retries") or not profile.get("complete"):
        return "light"
    return "standard"


def measure(model, run=None):
    """One real request that checks completeness, latency, retries and truncation. Tools are denied by the runner."""
    t0 = time.monotonic()
    res = (run or cli_agent_runner.run_agent_prompt)("opencode", COUNT_PROMPT, timeout=240, model=model or None)
    nums = re.findall(r"\d+", res.get("output") or "")
    complete = nums[:30] == [str(i) for i in range(1, 31)] if res.get("ok") else False
    meta = res.get("meta") or {}
    prof = {"at": datetime.now().strftime("%Y-%m-%d %H:%M"), "ok": bool(res.get("ok")), "model": model or "", "latency_ms": res.get("duration_ms") or int((time.monotonic() - t0) * 1000),
            "retries": meta.get("retries", 0), "finish_reason": meta.get("finish_reason", ""), "complete": complete, "truncated": bool(res.get("truncated")) or res.get("error_code") == "model_truncated",
            "error_code": res.get("error_code", ""), "error": res.get("error", ""), "output_tokens": (res.get("usage") or {}).get("output_tokens")}
    prof["tier"] = tier_of(prof)
    return prof


def use(provider_id, model, profile=None):
    """Point Hireframe's one OpenCode record at this model. The user's OpenCode config is not touched."""
    full = "%s/%s" % (provider_id, model) if "/" not in model else model
    rec = providers.upsert_provider({"template": "opencode", "type": "cli_agent", "provider": "opencode", "enabled": True, "model": full})
    if profile is not None:
        with hfcore.locked_file(providers._registry_path()):
            reg = providers._load_registry_unlocked()
            r = next((x for x in reg["providers"] if x["id"] == rec["id"]), None)
            if r is not None:
                r["remote_profile"] = profile
                providers._write_atomic(providers._registry_path(), reg)
    return rec


def card(runner=None, prober=None, reg=None):
    """The OpenCode + Tailscale card: local agent, remote inference, model, connection, status and last measurements."""
    info = inspect(runner, prober)
    reg = reg or providers.load_registry()
    rec = next((p for p in reg["providers"] if p.get("provider") == "opencode" and p.get("type") == "cli_agent"), None)
    path = cli_agent_runner._resolve_executable("opencode")
    cards = []
    for p in info["providers"]:
        model_full = (rec or {}).get("model") or ""
        profile = (rec or {}).get("remote_profile") if model_full.startswith(p["id"] + "/") else None
        tier = tier_of(profile) if profile else "untested"
        if p["connection"] != "connected":
            status = "Disconnected" if p["connection"] == "disconnected" else "Needs attention"
        elif tier in ("unavailable",):
            status = "Needs attention"
        else:
            status = "Connected"
        cards.append({
            "name": "OpenCode + " + ("Tailscale" if p["tailnet"] else "remote model"),
            "provider_id": p["id"], "local_agent": {"name": "OpenCode", "where": "this computer", "path": path or "", "tools": "run here, all denied for Hireframe tasks"},
            "remote_inference": {"name": p["name"], "host": p["host"], "base_url": p["base_url"], "role": "generates text only; has no access to your files or tools"},
            "models": p["models"], "model": model_full.split("/", 1)[1] if model_full.startswith(p["id"] + "/") else (p["models"][0] if p["models"] else ""),
            "model_available": bool(p["configured_models_available"]), "in_use": bool(rec and model_full.startswith(p["id"] + "/") and rec.get("enabled", True)),
            "connection": p["connection"], "cause": p["cause"], "message": p["message"], "tailscale": info["tailscale"]["detail"], "status": status,
            "latency_ms_probe": p.get("latency_ms"), "profile": profile, "tier": tier,
            "tier_text": {"standard": "Measured stable: may handle routine analysis.", "light": "Slow or incomplete when measured: only simple, low-stakes tasks.",
                          "unavailable": "The last test failed.", "untested": "Not measured yet. Run the test."}[tier],
            "key_known": p["has_key"],
        })
    return {"tailscale": info["tailscale"], "cards": cards, "opencode_default_model": info["opencode_default_model"], "opencode_installed": bool(path)}


# ------------------------------------------------------------------ connect and measure, in the background
import threading  # noqa: E402

_JOBS = {}
_JOBS_LOCK = threading.Lock()


def _record_result(rec_id, prof):
    """Store the measurement and the test outcome on the one OpenCode record."""
    with hfcore.locked_file(providers._registry_path()):
        reg = providers._load_registry_unlocked()
        r = next((x for x in reg["providers"] if x["id"] == rec_id), None)
        if r is None:
            return
        now = datetime.now().strftime("%Y-%m-%d %H:%M")
        err = "" if prof["ok"] else (prof.get("error") or prof.get("error_code") or "No answer.")[:240]
        r["remote_profile"] = prof
        r["last_tested"], r["last_status"], r["last_error"] = now, ("ok" if prof["ok"] else "error"), err
        r["tested_text_generation"] = bool(prof["ok"])
        r["probes"] = (list(r.get("probes") or []) + [{"at": now, "ok": prof["ok"], "duration_ms": prof["latency_ms"], "error_code": prof["error_code"], "retries": prof["retries"],
                                                      "finish_reason": prof["finish_reason"], "truncated": prof["truncated"], "output_tokens": prof["output_tokens"], "model": prof["model"]}])[-10:]
        if prof["ok"]:
            r["auth_verified"] = True
        elif prof["error_code"] == "auth_failed":
            r["auth_verified"] = False
        providers.push_history(r, "remote test", "ok" if prof["ok"] else "error", err, now)
        providers._write_atomic(providers._registry_path(), reg)


def start_test(provider_id, model, run=None):
    """Use this remote model in Hireframe's OpenCode record and measure it. Runs in the background; poll job()."""
    with _JOBS_LOCK:
        j = _JOBS.get(provider_id)
        if j and j.get("status") == "running":
            return {"ok": True, "started": False, "job": dict(j)}
        _JOBS[provider_id] = {"status": "running", "started": datetime.now().isoformat(timespec="seconds"), "model": model}

    def work():
        try:
            rec = use(provider_id, model)
            full = rec.get("model") or ("%s/%s" % (provider_id, model))
            prof = measure(full, run=run)
            prof["host"] = next((p["host"] for p in opencode_providers() if p["id"] == provider_id), "")
            _record_result(rec["id"], prof)
            with _JOBS_LOCK:
                _JOBS[provider_id] = {"status": "done", "profile": prof, "finished": datetime.now().isoformat(timespec="seconds")}
        except Exception as e:  # noqa: BLE001 - shown to the person
            with _JOBS_LOCK:
                _JOBS[provider_id] = {"status": "failed", "error": str(e)[:200]}

    threading.Thread(target=work, name="remote-test-" + provider_id, daemon=True).start()
    return {"ok": True, "started": True}


def job(provider_id):
    with _JOBS_LOCK:
        return dict(_JOBS.get(provider_id) or {"status": "idle"})
