#!/usr/bin/env python3
"""Multi-provider AI registry, capability discovery, and safe routing.
Standard library only, Python 3.8+.

Separates:
1. Local inference providers (Ollama, LM Studio, llama.cpp, local OpenAI-compatible)
2. External API providers (OpenAI, Anthropic, Google Gemini, custom OpenAI-compatible)
3. Installed CLI agents (Claude Code, Codex, Gemini CLI, OpenCode, Goose, Aider)

Registry is stored at ~/.config/hireframe/providers.json without any raw secrets.
"""
import json
import re
import os
import platform
import shutil
import subprocess
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime
from pathlib import Path

import cli_agent_runner
import hfcore
import llm
import secrets_store

WORKFLOWS = (
    "job_scoring",
    "job_analysis",
    "cv_tailoring",
    "company_research",
    "application_prep",
    "daily_scout",
)

CAPABILITIES = (
    "text_generation",
    "structured_output",
    "reasoning",
    "embeddings",
    "web_research",
    "file_processing",
    "browser_navigation",
    "browser_interaction",
)

PROVIDER_TEMPLATES = {
    "ollama": {
        "name": "Ollama",
        "type": "local",
        "provider": "ollama",
        "url": "http://127.0.0.1:11434/v1",
        "is_local": True,
        "is_paid": False,
        "capabilities": ["text_generation", "structured_output", "reasoning", "embeddings"],
        "secret_name": "",
    },
    "lmstudio": {
        "name": "LM Studio",
        "type": "local",
        "provider": "lmstudio",
        "url": "http://127.0.0.1:1234/v1",
        "is_local": True,
        "is_paid": False,
        "capabilities": ["text_generation", "structured_output", "reasoning", "embeddings"],
        "secret_name": "",
    },
    "llamacpp": {
        "name": "llama.cpp",
        "type": "local",
        "provider": "llamacpp",
        "url": "http://127.0.0.1:8080/v1",
        "is_local": True,
        "is_paid": False,
        "capabilities": ["text_generation", "structured_output", "reasoning"],
        "secret_name": "",
    },
    "local_openai": {
        "name": "Local OpenAI-compatible",
        "type": "local",
        "provider": "local_openai",
        "url": "http://127.0.0.1:8000/v1",
        "is_local": True,
        "is_paid": False,
        "capabilities": ["text_generation", "structured_output", "reasoning"],
        "secret_name": "",
    },
    "openai": {
        "name": "OpenAI",
        "type": "api",
        "provider": "openai",
        "url": "https://api.openai.com/v1",
        "is_local": False,
        "is_paid": True,
        "capabilities": ["text_generation", "structured_output", "reasoning", "embeddings"],
        "secret_name": "OPENAI_API_KEY",
    },
    "anthropic": {
        "name": "Anthropic",
        "type": "api",
        "provider": "anthropic",
        "url": "https://api.anthropic.com/v1",
        "is_local": False,
        "is_paid": True,
        "capabilities": ["text_generation", "structured_output", "reasoning"],
        "secret_name": "ANTHROPIC_API_KEY",
    },
    "gemini": {
        "name": "Google Gemini",
        "type": "api",
        "provider": "gemini",
        "url": "https://generativelanguage.googleapis.com/v1beta",
        "is_local": False,
        "is_paid": True,
        "capabilities": ["text_generation", "structured_output", "reasoning", "embeddings"],
        "secret_name": "GEMINI_API_KEY",
    },
    "mistral": {
        "name": "Mistral API",
        "type": "api",
        "provider": "mistral",
        "url": "https://api.mistral.ai/v1",
        "is_local": False,
        "is_paid": True,
        "capabilities": ["text_generation", "structured_output", "reasoning"],
        "secret_name": "MISTRAL_API_KEY",
    },
    "custom_api": {
        "name": "Custom External API",
        "type": "api",
        "provider": "custom_api",
        "url": "",
        "is_local": False,
        "is_paid": True,
        "capabilities": ["text_generation", "structured_output", "reasoning"],
        "secret_name": "CUSTOM_API_KEY",
    },
    "claude": {
        "name": "Claude Code",
        "type": "cli_agent",
        "provider": "claude",
        "executable": "claude",
        "is_local": False,
        "is_paid": True,
        "capabilities": ["text_generation", "reasoning", "file_processing", "web_research", "browser_navigation", "browser_interaction"],
        "auth_note": "Uses your Claude Code CLI login / subscription.",
    },
    "codex": {
        "name": "Codex CLI",
        "type": "cli_agent",
        "provider": "codex",
        "executable": "codex",
        "is_local": False,
        "is_paid": True,
        "capabilities": ["text_generation", "reasoning", "file_processing", "web_research"],
        "auth_note": "Uses your OpenAI Codex CLI login / API key.",
    },
    "gemini_cli": {
        "name": "Gemini CLI",
        "type": "cli_agent",
        "provider": "gemini",
        "executable": "gemini",
        "is_local": False,
        "is_paid": False,
        "capabilities": ["text_generation", "reasoning", "file_processing", "web_research"],
        "auth_note": "Uses your Google account login (free tier available with daily limits).",
    },
    "opencode": {
        "name": "OpenCode",
        "type": "cli_agent",
        "provider": "opencode",
        "executable": "opencode",
        "is_local": False,
        "is_paid": False,
        "capabilities": ["text_generation", "reasoning", "file_processing"],
        "auth_note": "Configured in OpenCode; can point to local Ollama/LM Studio.",
    },
    "goose": {
        "name": "Goose",
        "type": "cli_agent",
        "provider": "goose",
        "executable": "goose",
        "is_local": False,
        "is_paid": False,
        "capabilities": ["text_generation", "reasoning", "file_processing"],
        "auth_note": "Configured in Goose; can point to local Ollama/LM Studio.",
    },
    "aider": {
        "name": "Aider",
        "type": "cli_agent",
        "provider": "aider",
        "executable": "aider",
        "is_local": False,
        "is_paid": False,
        "capabilities": ["text_generation", "reasoning", "file_processing"],
        "auth_note": "Configured in Aider; can point to local Ollama/LM Studio.",
    },
    "antigravity": {
        "name": "Antigravity CLI",
        "type": "cli_agent",
        "provider": "antigravity",
        "executable": "agy",
        "is_local": False,
        "is_paid": False,
        "capabilities": ["text_generation", "reasoning", "file_processing"],
        "auth_note": "Configured in Antigravity.",
    },
    "mistral_vibe": {
        "name": "Mistral Vibe CLI",
        "type": "cli_agent",
        "provider": "mistral_vibe",
        "executable": "vibe",
        "is_local": False,
        "is_paid": True,
        "capabilities": ["text_generation", "reasoning", "file_processing"],
        "auth_note": "Uses your Mistral Vibe CLI login / MISTRAL_API_KEY.",
    },
}


def _resolve_template(entry):
    if not isinstance(entry, dict):
        return None
    tkey = (entry.get("template") or "").strip().lower()
    if tkey and tkey in PROVIDER_TEMPLATES:
        return PROVIDER_TEMPLATES[tkey]
    prov = (entry.get("provider") or "").strip().lower()
    ptype = (entry.get("type") or "").strip().lower()
    if prov == "gemini" and ptype == "cli_agent":
        return PROVIDER_TEMPLATES["gemini_cli"]
    if prov in PROVIDER_TEMPLATES and (not ptype or PROVIDER_TEMPLATES[prov].get("type") == ptype):
        return PROVIDER_TEMPLATES[prov]
    return None


def is_trusted_local(entry):
    """Return True only for known local-inference templates pointing to loopback URLs."""
    if not isinstance(entry, dict):
        return False
    tpl = _resolve_template(entry)
    if not tpl or tpl.get("type") == "cli_agent" or not tpl.get("is_local", False):
        return False
    raw_url = entry.get("url")
    eff_url = (raw_url if raw_url is not None else tpl.get("url", "")).strip()
    if not eff_url:
        return False
    parsed = urllib.parse.urlsplit(eff_url)
    return parsed.scheme.lower() in ("http", "https") and llm.is_local(eff_url)


def _registry_path():
    return hfcore.CONFIG_DIR / "providers.json"


def _write_atomic(path, data_dict):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(data_dict, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    fd, tmp = tempfile.mkstemp(prefix=".hf-prov-", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _default_registry():
    return {
        "version": 1,
        "default_provider_id": "",
        "default_agent_id": "",
        "workflow_routing": {w: "default" for w in WORKFLOWS},
        "providers": [],
    }


def _migrate_from_config(reg):
    cfg = hfcore.read_config()
    mp = (cfg.get("MODEL_PROVIDER") or "none").lower()
    if mp != "none" and mp in PROVIDER_TEMPLATES:
        tpl = PROVIDER_TEMPLATES[mp]
        pid = mp + "-default"
        reg["providers"].append({
            "id": pid,
            "name": tpl["name"],
            "type": tpl["type"],
            "provider": tpl["provider"],
            "model": cfg.get("MODEL") or "",
            "url": cfg.get("MODEL_URL") or tpl.get("url", ""),
            "executable": "",
            "secret_name": tpl.get("secret_name", ""),
            "is_local": tpl["is_local"],
            "is_paid": tpl["is_paid"],
            "capabilities": list(tpl["capabilities"]),
            "enabled": True,
            "last_tested": "",
            "last_status": "unknown",
            "last_error": "",
        })
        reg["default_provider_id"] = pid
    ag = (cfg.get("AGENT") or "none").lower()
    if ag != "none":
        tkey = "gemini_cli" if ag == "gemini" else ag
        if tkey in PROVIDER_TEMPLATES:
            tpl = PROVIDER_TEMPLATES[tkey]
            aid = "agent-" + ag
            reg["providers"].append({
                "id": aid,
                "name": tpl["name"],
                "type": "cli_agent",
                "provider": tpl["provider"],
                "model": "",
                "url": "",
                "executable": tpl.get("executable", ag),
                "secret_name": "",
                "is_local": tpl["is_local"],
                "is_paid": tpl["is_paid"],
                "capabilities": list(tpl["capabilities"]),
                "enabled": True,
                "last_tested": "",
                "last_status": "unknown",
                "last_error": "",
                "auth_note": tpl.get("auth_note", ""),
            })
            reg["default_agent_id"] = aid
    return reg



# ---------------------------------------------------------------- installation identity
HISTORY_KEEP = 30


def _norm(v):
    return str(v or "").strip().lower()


def _exe_path(entry):
    """Where this CLI lives right now (resolved live), or the last known path."""
    exe = entry.get("executable") or ""
    live = cli_agent_runner._resolve_executable(exe) if exe else None
    return live or (entry.get("install_path") or "")


def installation_identity(entry):
    """Stable identity of one installation or configured account.

    CLI agents: provider plus the executable path. API and local: provider, endpoint, key name and model,
    so two accounts or two models stay distinguishable. Repeated discovery and tests map to the same record."""
    ptype = _norm(entry.get("type"))
    prov = _norm(entry.get("provider") or entry.get("template"))
    if ptype == "cli_agent":
        return "cli:%s:%s" % (prov, _exe_path(entry))
    return "%s:%s:%s:%s:%s" % (ptype or "local", prov, _norm(entry.get("url")).rstrip("/"), _norm(entry.get("secret_name")), _norm(entry.get("model")))


def push_history(p, kind, status, error="", at=None):
    """Diagnostic history kept apart from the current state. A repeat of the last entry is counted, not listed again."""
    at = at or datetime.now().strftime("%Y-%m-%d %H:%M")
    hist = p.setdefault("history", [])
    err = str(error or "")[:240]
    if hist and hist[-1].get("kind") == kind and hist[-1].get("status") == status and hist[-1].get("error") == err:
        hist[-1]["count"] = int(hist[-1].get("count") or 1) + 1
        hist[-1]["last_at"] = at
    else:
        hist.append({"at": at, "last_at": at, "kind": kind, "status": status, "error": err, "count": 1})
    del hist[:-HISTORY_KEEP]


def _find_existing(reg, entry):
    """The one record this entry describes, or None. Never matches across providers or accounts."""
    pid = (entry.get("id") or "").strip()
    if pid:
        return next((x for x in reg["providers"] if x["id"] == pid), None)
    ident = installation_identity(entry)
    same = [x for x in reg["providers"] if installation_identity(x) == ident]
    if same:
        return same[0]
    if _norm(entry.get("type")) == "cli_agent":
        prov = _norm(entry.get("provider"))
        cands = [x for x in reg["providers"] if x.get("type") == "cli_agent" and _norm(x.get("provider")) == prov]
        # A record whose installation vanished, or that never knew its path, is the same agent re-found.
        for x in cands:
            path = x.get("install_path") or ""
            if not path or not os.path.exists(path):
                return x
    return None


def _unique_id(reg, base):
    taken = {x["id"] for x in reg["providers"]}
    if base not in taken:
        return base
    n = 2
    while "%s-%d" % (base, n) in taken:
        n += 1
    return "%s-%d" % (base, n)


def _score(reg, p):
    refs = {reg.get("default_provider_id"), reg.get("default_agent_id")} | set((reg.get("workflow_routing") or {}).values())
    return (
        p["id"] in refs,
        bool(p.get("enabled", True)),
        p.get("last_status") == "ok",
        bool(p.get("last_tested")),
        not str(p["id"]).rsplit("-", 1)[-1].isdigit(),
        str(p.get("last_tested") or ""),
    )


def _merge_group(reg, group):
    """Fold duplicate records into the best one. Keeps its id, model, endpoint and key name; the most recent
    test decides the current state; every member's last result moves into the history. Nothing is lost."""
    best = max(group, key=lambda x: _score(reg, x))
    latest = max(group, key=lambda x: str(x.get("last_tested") or ""))
    merged = dict(best)
    for g in group:
        for k, v in g.items():
            if k not in merged or merged[k] in ("", None, [], {}):
                merged[k] = v
    merged["enabled"] = bool(best.get("enabled", True))
    for k in ("last_tested", "last_status", "last_error"):
        merged[k] = latest.get(k, "")
    if "auth_verified" in latest:
        merged["auth_verified"] = latest["auth_verified"]
    hist = []
    for g in group:
        hist.extend(g.get("history") or [])
        if g.get("last_tested"):
            hist.append({"at": g["last_tested"], "last_at": g["last_tested"], "kind": "migrated", "status": g.get("last_status") or "unknown",
                         "error": str(g.get("last_error") or "")[:240], "count": 1, "from": g["id"]})
    hist.sort(key=lambda h: str(h.get("at") or ""))
    merged["history"] = hist[-HISTORY_KEEP:]
    merged["merged_from"] = sorted(set((best.get("merged_from") or []) + [g["id"] for g in group if g["id"] != best["id"]]))
    return merged


def dedupe_registry(reg):
    """Collapse duplicate installation records. Returns (registry, changed). Never touches secrets: only
    registry records are merged, and the surviving record keeps the key name it already had."""
    groups = {}
    order = []
    cli_by_provider = {}
    for p in reg.get("providers", []):
        if p.get("type") == "cli_agent":
            prov = _norm(p.get("provider"))
            path = p.get("install_path") or ""
            if path and os.path.exists(path):
                key = "cli:%s:%s" % (prov, path)
            else:
                key = "cli:%s:*" % prov   # legacy or vanished installs: one per agent
            cli_by_provider.setdefault(prov, []).append(key)
        else:
            key = installation_identity(p)
        if key not in groups:
            groups[key] = []
            order.append(key)
        groups[key].append(p)
    if all(len(g) == 1 for g in groups.values()):
        return reg, False
    remap = {}
    out = []
    for key in order:
        g = groups[key]
        if len(g) == 1:
            out.append(g[0])
            continue
        m = _merge_group(reg, g)
        for x in g:
            remap[x["id"]] = m["id"]
        out.append(m)
    reg["providers"] = out
    for k in ("default_provider_id", "default_agent_id"):
        if reg.get(k) in remap:
            reg[k] = remap[reg[k]]
    wr = reg.get("workflow_routing") or {}
    for w, v in list(wr.items()):
        if v in remap:
            wr[w] = remap[v]
    return reg, True


def _backup_once(path):
    bak = Path(str(path) + ".pre-dedupe.bak")
    try:
        if Path(path).exists() and not bak.exists():
            shutil.copy2(str(path), str(bak))
    except OSError:
        pass


def _load_registry_unlocked():
    p = _registry_path()
    if p.exists():
        try:
            reg = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(reg, dict) and "providers" in reg:
                reg.setdefault("workflow_routing", {w: "default" for w in WORKFLOWS})
                reg, changed = dedupe_registry(reg)
                if changed:
                    _backup_once(p)
                    _write_atomic(p, reg)
                return reg
        except (OSError, ValueError):
            pass
    reg = _migrate_from_config(_default_registry())
    _write_atomic(p, reg)
    return reg


def load_registry():
    with hfcore.locked_file(_registry_path()):
        return _load_registry_unlocked()


def _sync_to_config(reg):
    with hfcore.locked_file(hfcore.CONFIG):
        cfg = hfcore.read_config()
        dp = next((x for x in reg["providers"] if x["id"] == reg.get("default_provider_id") and x.get("enabled", True)), None)
        if dp:
            cfg["MODEL_PROVIDER"] = dp.get("provider", "none")
            cfg["MODEL"] = dp.get("model", "")
            cfg["MODEL_URL"] = dp.get("url", "")
        else:
            cfg["MODEL_PROVIDER"] = "none"
            cfg["MODEL"] = ""
            cfg["MODEL_URL"] = ""
        da = next((x for x in reg["providers"] if x["id"] == reg.get("default_agent_id") and x.get("enabled", True)), None)
        cfg["AGENT"] = da.get("provider", "none") if da else "none"
        hfcore.write_config(cfg)


def save_registry(reg, sync_config=True):
    with hfcore.locked_file(_registry_path()):
        _write_atomic(_registry_path(), reg)
    if sync_config:
        _sync_to_config(reg)
    return reg


def _is_auth_error(msg):
    low = str(msg or "").lower()
    return any(tok in low for tok in ("401", "403", "unauthorized", "unauthenticated", "invalid api key", "missing or unsupported credentials", "not logged in", "auth"))


def compute_provider_status(p, privacy="local-only", local_rt=None, configured=True):
    """Single canonical provider-neutral status contract shared across all settings/API views."""
    out = dict(p or {})
    sname = out.get("secret_name") or ""
    sec_st = out.get("secret_status") or (secrets_store.secret_status(sname) if sname else {"configured": False, "source": "none", "hint": ""})
    ptype = (out.get("type") or "").strip().lower()
    prov_key = (out.get("provider") or out.get("template") or "").strip().lower()
    tested = bool(out.get("last_tested"))
    tested_ok = tested and out.get("last_status") == "ok"
    enabled = bool(out.get("enabled", True))
    reason = ""
    supported = True
    installed = True
    authenticated = None
    available_flag = True

    if ptype == "cli_agent":
        _, contract = cli_agent_runner.get_agent_contract(prov_key)
        tpl = PROVIDER_TEMPLATES.get(prov_key) or next((t for t in PROVIDER_TEMPLATES.values() if t.get("provider") == prov_key), {})
        exe = out.get("executable") or (contract or {}).get("executable") or tpl.get("executable") or prov_key
        installed = bool(cli_agent_runner._resolve_executable(exe)) if exe else False
        supported = bool(contract and contract.get("supported") and contract.get("restrictions_enforceable"))
        if out.get("auth_verified") is False:
            authenticated = False
        elif out.get("auth_verified") is True:
            authenticated = True
        else:
            authenticated = None
        if not installed:
            reason = "Executable not installed."
        elif not supported:
            reason = (contract or {}).get("unsupported_reason") or "CLI contract not verified."
        elif authenticated is False:
            reason = out.get("last_error") or "Authentication failed."
        elif privacy == "local-only" and not is_trusted_local(out):
            reason = "Blocked by PRIVACY=local-only."
        available_flag = bool(configured and installed and supported and enabled and (authenticated is not False))
    elif ptype in ("local", "local_llm"):
        rt_key = {"lm_studio": "lmstudio", "llama_cpp": "llamacpp"}.get(prov_key, prov_key)
        rt = (local_rt or {}).get(rt_key)
        if rt is not None:
            installed = bool(rt.get("installed") or rt.get("reachable"))
            reachable = bool(rt.get("reachable"))
            models = list(rt.get("models") or [])
            configured_model = (out.get("model") or "").strip()
            has_model = (configured_model in models) if (configured_model and models) else bool(models)
            authenticated = reachable
            if not installed:
                reason = "Local runtime not installed."
            elif not reachable:
                reason = "Local server is not running."
            elif not models:
                reason = "Server running with 0 models installed."
            elif configured_model and not has_model:
                reason = "Configured model '%s' is not installed." % configured_model
            available_flag = bool(configured and enabled and installed and reachable and has_model)
        else:
            installed = True
            authenticated = True
            available_flag = bool(configured and enabled)
    else:
        installed = True
        if sname:
            authenticated = bool(sec_st.get("configured"))
            if authenticated and out.get("auth_verified") is False:
                authenticated = False
        elif out.get("auth_verified") is not None:
            authenticated = bool(out.get("auth_verified"))
        if sname and not sec_st.get("configured"):
            reason = "API key (%s) not configured." % sname
        elif authenticated is False:
            reason = out.get("last_error") or "Authentication failed."
        elif privacy == "local-only" and not is_trusted_local(out):
            reason = "Blocked by PRIVACY=local-only."
        available_flag = bool(configured and installed and enabled and (authenticated is not False))

    allowed_by_privacy = (privacy != "local-only") or is_trusted_local(out)
    available = bool(available_flag and allowed_by_privacy)
    working = bool(tested_ok and available and (authenticated is not False))
    return {
        "installed": installed,
        "detected": installed,
        "configured": bool(configured),
        "supported": supported,
        "authenticated": authenticated,
        "available": available,
        "tested": tested,
        "working": working,
        "reason": reason,
    }


def _public_provider(p, privacy="local-only", local_rt=None):
    out = dict(p)
    sname = out.get("secret_name") or ""
    sec_st = secrets_store.secret_status(sname) if sname else {"configured": False, "source": "none", "hint": ""}
    out["secret_status"] = sec_st
    out["history"] = list(out.get("history") or [])[-10:]
    if out.get("type") == "cli_agent":
        out["install_path_live"] = _exe_path(out)
    st = compute_provider_status(out, privacy=privacy, local_rt=local_rt, configured=True)
    out["installed"] = st["installed"]
    out["status_honest"] = st
    return out


def detect_config_conflicts():
    """Compare ~/.config/hireframe/config against providers.json without overwriting either."""
    conflicts = []
    p = _registry_path()
    if not p.exists():
        return conflicts
    cfg = hfcore.read_config()
    reg = load_registry()
    provs = {x["id"]: x for x in reg.get("providers", [])}

    cfg_mp = (cfg.get("MODEL_PROVIDER") or "none").lower()
    dp = provs.get(reg.get("default_provider_id") or "")
    reg_mp = (dp.get("provider") or "none").lower() if dp else "none"
    if cfg_mp != "none" and reg_mp != "none" and cfg_mp != reg_mp:
        conflicts.append({
            "field": "MODEL_PROVIDER",
            "config_value": cfg_mp,
            "registry_value": reg_mp,
            "message": "CLI config (%s) differs from Settings default provider (%s)." % (cfg_mp, reg_mp),
        })

    cfg_ag = (cfg.get("AGENT") or "none").lower()
    da = provs.get(reg.get("default_agent_id") or "")
    reg_ag = (da.get("provider") or "none").lower() if da else "none"
    if cfg_ag != "none" and reg_ag != "none" and cfg_ag != reg_ag:
        conflicts.append({
            "field": "AGENT",
            "config_value": cfg_ag,
            "registry_value": reg_ag,
            "message": "CLI config agent (%s) differs from Settings default agent (%s)." % (cfg_ag, reg_ag),
        })
    return conflicts


def list_providers(privacy=None, check_local=False):
    reg = load_registry()
    if privacy is None:
        privacy = (hfcore.read_config().get("PRIVACY") or "local-only").strip().lower()
    local_rt = llm.local_runtime_status() if check_local else None
    return {
        "default_provider_id": reg.get("default_provider_id", ""),
        "default_agent_id": reg.get("default_agent_id", ""),
        "workflow_routing": reg.get("workflow_routing", {}),
        "providers": [_public_provider(p, privacy=privacy, local_rt=local_rt) for p in reg.get("providers", [])],
        "config_conflicts": detect_config_conflicts(),
    }


def upsert_provider(entry, sync_config=True):
    with hfcore.locked_file(_registry_path()):
        reg = _load_registry_unlocked()
        tpl = _resolve_template(entry) or {}
        ptype = tpl.get("type") or entry.get("type") or "local"
        eff_provider = (tpl.get("provider") or entry.get("provider") or "local_openai").strip()
        existing_probe = _find_existing(reg, dict(entry, type=ptype, provider=eff_provider,
                                                  executable=entry.get("executable") or tpl.get("executable", ""),
                                                  url=entry.get("url") if entry.get("url") is not None else tpl.get("url", ""),
                                                  secret_name=entry.get("secret_name") if entry.get("secret_name") is not None else tpl.get("secret_name", "")))
        pid = (entry.get("id") or "").strip() or (existing_probe["id"] if existing_probe else "")
        if not pid:
            pid = _unique_id(reg, (eff_provider or "provider").lower())
        eff_url = (entry.get("url") if entry.get("url") is not None else tpl.get("url", "")).strip()
        is_local = is_trusted_local({"template": entry.get("template"), "provider": eff_provider, "type": ptype, "url": eff_url})
        is_paid = bool(tpl["is_paid"]) if "is_paid" in tpl else (bool(entry["is_paid"]) if "is_paid" in entry else (ptype == "api"))
        obj = {
            "id": pid,
            "name": (entry.get("name") or tpl.get("name") or pid).strip(),
            "type": ptype,
            "provider": eff_provider,
            "model": (entry.get("model") or "").strip(),
            "url": eff_url,
            "executable": (entry.get("executable") if entry.get("executable") is not None else tpl.get("executable", "")).strip(),
            "secret_name": (entry.get("secret_name") if entry.get("secret_name") is not None else tpl.get("secret_name", "")).strip(),
            "is_local": is_local,
            "is_paid": is_paid,
            "capabilities": list(entry.get("capabilities") or tpl.get("capabilities") or ["text_generation"]),
            "enabled": bool(entry.get("enabled", True)),
            "last_tested": entry.get("last_tested", ""),
            "last_status": entry.get("last_status", "unknown"),
            "last_error": entry.get("last_error", ""),
            "auth_note": entry.get("auth_note") or tpl.get("auth_note", ""),
        }
        if ptype == "cli_agent":
            obj["install_path"] = _exe_path(obj)
        idx = next((i for i, x in enumerate(reg["providers"]) if x["id"] == pid), None)
        if idx is not None:
            prev = reg["providers"][idx]
            for k in ("last_tested", "last_status", "last_error"):
                if not obj[k] and prev.get(k):
                    obj[k] = prev[k]
            merged = dict(prev)          # keep what this call does not own: history, auth state, billing, notes
            merged.update(obj)
            if not obj.get("install_path") and prev.get("install_path"):
                merged["install_path"] = prev["install_path"]
            obj = merged
            reg["providers"][idx] = obj
        else:
            reg["providers"].append(obj)
        if entry.get("make_default"):
            if ptype == "cli_agent":
                reg["default_agent_id"] = pid
            else:
                reg["default_provider_id"] = pid
        _write_atomic(_registry_path(), reg)
    if sync_config:
        _sync_to_config(reg)
    return _public_provider(obj)


def delete_provider(pid, sync_config=True):
    with hfcore.locked_file(_registry_path()):
        reg = _load_registry_unlocked()
        reg["providers"] = [p for p in reg["providers"] if p["id"] != pid]
        if reg.get("default_provider_id") == pid:
            reg["default_provider_id"] = ""
        if reg.get("default_agent_id") == pid:
            reg["default_agent_id"] = ""
        for w, v in list(reg.get("workflow_routing", {}).items()):
            if v == pid:
                reg["workflow_routing"][w] = "default"
        _write_atomic(_registry_path(), reg)
    if sync_config:
        _sync_to_config(reg)
    return list_providers()


def set_default(pid, sync_config=True):
    with hfcore.locked_file(_registry_path()):
        reg = _load_registry_unlocked()
        p = next((x for x in reg["providers"] if x["id"] == pid), None)
        if not p:
            raise ValueError("Provider not found: " + pid)
        if p.get("type") == "cli_agent":
            reg["default_agent_id"] = pid
        else:
            reg["default_provider_id"] = pid
        _write_atomic(_registry_path(), reg)
    if sync_config:
        _sync_to_config(reg)
    return list_providers()


def set_workflow_routing(routing):
    with hfcore.locked_file(_registry_path()):
        reg = _load_registry_unlocked()
        wr = reg.setdefault("workflow_routing", {})
        for w in WORKFLOWS:
            if w in routing:
                wr[w] = str(routing[w] or "default")
        _write_atomic(_registry_path(), reg)
    return list_providers()


def discover_environment():
    local = llm.local_models()
    local_rt = llm.local_runtime_status()
    cli_agents = []
    for tkey in ("claude", "codex", "gemini_cli", "antigravity", "mistral_vibe", "opencode", "goose", "aider"):
        tpl = PROVIDER_TEMPLATES[tkey]
        exe = tpl["executable"]
        path = cli_agent_runner._resolve_executable(exe)
        _, contract = cli_agent_runner.get_agent_contract(tpl["provider"])
        cli_agents.append({
            "template": tkey,
            "name": tpl["name"],
            "provider": tpl["provider"],
            "executable": exe,
            "installed": bool(path),
            "supported": bool(contract and contract.get("supported") and contract.get("restrictions_enforceable")),
            "unsupported_reason": (contract or {}).get("unsupported_reason", ""),
            "path": path or "",
            "is_local": tpl["is_local"],
            "is_paid": tpl["is_paid"],
            "capabilities": tpl["capabilities"],
            "auth_note": tpl.get("auth_note", ""),
        })
    return {
        "local_models": local,
        "local_runtimes": local_rt,
        "ollama_installed": local_rt["ollama"]["installed"],
        "lmstudio_installed": local_rt["lmstudio"]["installed"],
        "cli_agents": cli_agents,
        "secret_storage": secrets_store.storage_info(),
        "api_keys": {
            "OPENAI_API_KEY": secrets_store.secret_status("OPENAI_API_KEY"),
            "ANTHROPIC_API_KEY": secrets_store.secret_status("ANTHROPIC_API_KEY"),
            "GEMINI_API_KEY": secrets_store.secret_status("GEMINI_API_KEY"),
            "MISTRAL_API_KEY": secrets_store.secret_status("MISTRAL_API_KEY"),
            "CUSTOM_API_KEY": secrets_store.secret_status("CUSTOM_API_KEY"),
        },
        "os": platform.system(),
    }


def test_provider(pid):
    reg = load_registry()
    p = next((x for x in reg["providers"] if x["id"] == pid), None)
    if not p:
        raise ValueError("Provider not found: " + pid)
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    status = "error"
    err = ""
    models = []
    text_tested = False
    probe = None
    try:
        if p["type"] == "cli_agent":
            exe = p.get("executable") or p.get("provider")
            resolved = cli_agent_runner._resolve_executable(exe)
            if not resolved:
                raise RuntimeError("Executable '%s' not found on PATH." % exe)
            env = dict(os.environ)
            if os.name != "nt":
                env["PATH"] = cli_agent_runner._augmented_path(env.get("PATH", ""))
            r = subprocess.run([resolved, "--version"], capture_output=True, text=True, timeout=5, env=env)
            if r.returncode != 0:
                err_txt = (r.stderr or r.stdout or "").strip()
                last_line = err_txt.splitlines()[-1] if err_txt else ("Exited with code %d." % r.returncode)
                raise RuntimeError(last_line[:240])
            ver = (r.stdout or r.stderr or "").strip().splitlines()[0] if (r.stdout or r.stderr) else "installed"
            status = "ok"
            models = [ver[:80]]
            # Installed is not the same as signed in and working. A supported agent proves itself with one real,
            # harmless text request; an unsupported one is reported as installed only.
            _, contract = cli_agent_runner.get_agent_contract(p.get("provider") or "")
            if contract and contract.get("supported") and contract.get("restrictions_enforceable"):
                _, _ct = cli_agent_runner.get_agent_contract(p.get("provider"))
                res = cli_agent_runner.run_agent_prompt(p.get("provider"), "Reply with the single word: ok", timeout=(_ct or {}).get("test_timeout", 90), model=p.get("model") or None)
                probe = {"at": datetime.now().strftime("%Y-%m-%d %H:%M"), "ok": bool(res.get("ok")), "duration_ms": res.get("duration_ms"),
                         "error_code": res.get("error_code", ""), "retries": (res.get("meta") or {}).get("retries", 0),
                         "finish_reason": (res.get("meta") or {}).get("finish_reason", ""), "truncated": bool(res.get("truncated")),
                         "output_tokens": (res.get("usage") or {}).get("output_tokens"), "model": p.get("model") or ""}
                if not res.get("ok"):
                    raise RuntimeError(res.get("error") or res.get("error_code") or "The agent did not answer.")
                if not re.search(r"\bok\b", res.get("output") or "", re.I):
                    probe["ok"] = False
                    raise RuntimeError("It answered, but not with the word it was asked for, so it is not following simple instructions: %r" % (res.get("output") or "")[:80])
                text_tested = True
        elif p["type"] == "local":
            privacy = (hfcore.read_config().get("PRIVACY") or "local-only").lower()
            if privacy == "local-only" and not is_trusted_local(p):
                raise RuntimeError("PRIVACY=local-only blocks testing non-local endpoint.")
            url = (p.get("url") or "").rstrip("/")
            if not url:
                raise RuntimeError("No URL configured.")
            if p.get("provider") == "ollama":
                tags_url = url.replace("/v1", "") + "/api/tags"
                with urllib.request.urlopen(tags_url, timeout=3) as r:
                    j = json.loads(r.read().decode("utf-8"))
                models = [m.get("name") for m in j.get("models", []) if m.get("name")]
            else:
                with urllib.request.urlopen(url + "/models", timeout=3) as r:
                    j = json.loads(r.read().decode("utf-8"))
                models = [m.get("id") for m in j.get("data", []) if m.get("id")]
            if not models:
                raise RuntimeError("Local server reachable, but 0 models are installed.")
            status = "ok"
        else:
            privacy = (hfcore.read_config().get("PRIVACY") or "local-only").lower()
            if privacy == "local-only" and not is_trusted_local(p):
                raise RuntimeError("PRIVACY=local-only blocks testing non-local endpoint.")
            sname = p.get("secret_name") or ""
            key = secrets_store.get_secret(sname) if sname else ""
            if sname and not key:
                raise RuntimeError("API key (%s) is not configured." % sname)
            if not p.get("model"):
                raise RuntimeError("No model name configured.")
            cfg = {"MODEL_PROVIDER": p["provider"], "MODEL": p["model"], "MODEL_URL": p.get("url", ""), "PRIVACY": privacy}
            txt, _ = llm.ask_with_usage("Reply with one word: ok", cfg=cfg, max_tokens=8, timeout=15, provider_obj=p)
            if txt is not None:
                status = "ok"
    except Exception as e:
        status = "error"
        err = str(e)[:240]
    with hfcore.locked_file(_registry_path()):
        reg2 = _load_registry_unlocked()
        p2 = next((x for x in reg2["providers"] if x["id"] == pid), None) or p
        p2["last_tested"] = now
        p2["last_status"] = status
        p2["last_error"] = err
        push_history(p2, "test", status, err, now)
        p2["tested_text_generation"] = bool(text_tested and status == "ok")
        if probe:
            p2["probes"] = (list(p2.get("probes") or []) + [probe])[-10:]
        if p2.get("type") == "cli_agent":
            p2["install_path"] = _exe_path(p2)
        if status == "ok" and (p2.get("type") in ("api", "local", "local_llm") or text_tested):
            p2["auth_verified"] = True
        elif status == "error" and _is_auth_error(err):
            p2["auth_verified"] = False
        _write_atomic(_registry_path(), reg2)
    return {"ok": status == "ok", "status": status, "error": err, "models": models, "provider": _public_provider(p2)}


def record_execution_outcome(pid, ok, error="", auth_verified=None):
    """Persist real task/recipe execution outcome onto the provider registry record."""
    if not pid:
        return None
    now = datetime.now().strftime("%Y-%m-%d %H:%M")
    status = "ok" if ok else "error"
    err = "" if ok else str(error or "")[:240]
    with hfcore.locked_file(_registry_path()):
        reg = _load_registry_unlocked()
        p = next((x for x in reg.get("providers", []) if x.get("id") == pid), None)
        if not p:
            return None
        p["last_tested"] = now
        p["last_status"] = status
        p["last_error"] = err
        push_history(p, "run", status, err, now)
        if auth_verified is not None:
            p["auth_verified"] = bool(auth_verified)
        elif ok:
            p["auth_verified"] = True
        elif _is_auth_error(err):
            p["auth_verified"] = False
        _write_atomic(_registry_path(), reg)
    return p


def select_provider(workflow, required_capabilities=None, privacy="local-only"):
    """Select an enabled provider for a workflow.

    Never silently falls back to a paid external provider.
    If privacy == 'local-only', strictly refuses non-local providers.
    """
    reg = load_registry()
    req_caps = set(required_capabilities or [])
    by_id = {p["id"]: p for p in reg.get("providers", [])}
    routed_id = (reg.get("workflow_routing") or {}).get(workflow, "default")

    candidates = []
    if routed_id and routed_id != "default" and routed_id in by_id:
        candidates.append(by_id[routed_id])
    elif reg.get("default_provider_id") and reg["default_provider_id"] in by_id:
        candidates.append(by_id[reg["default_provider_id"]])

    # Only consider free/local providers as automatic fallback (never paid external APIs)
    for p in reg.get("providers", []):
        if p not in candidates and not p.get("is_paid", False) and is_trusted_local(p):
            candidates.append(p)

    for p in candidates:
        if not p.get("enabled", True):
            continue
        if p.get("type") == "cli_agent":
            continue
        if privacy == "local-only" and not is_trusted_local(p):
            continue
        if req_caps and not req_caps.issubset(set(p.get("capabilities") or [])):
            continue
        return p, "selected"

    return None, "no compatible provider available under current privacy/routing settings"
