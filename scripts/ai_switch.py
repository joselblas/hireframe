#!/usr/bin/env python3
"""One switch for the AI behind Hireframe. Standard library only, Python 3.8+.

The Smart Router, Free Starter and per-task routing stay as they are. This is the short way in:
Automatic (what you already have, free or included), one named provider for everything, or no AI.
It also picks the next working provider when one fails in the middle of a task.

Two things always need a yes from the person: sending text to a company's servers, and paid APIs.
"""
import json
import threading
import time
from datetime import datetime
from pathlib import Path

import automation
import free_starter
import hfcore
import llm
import provider_setup
import providers

TASKS = tuple(sorted({t for ts in free_starter.BUCKETS.values() for t in ts} | set(providers.WORKFLOWS)))
LOCAL = (("ollama", "ollama", "Ollama"), ("lmstudio", "lmstudio", "LM Studio"), ("llamacpp", "llamacpp", "llama.cpp"))
CACHE_SEC = 45
_cache = {"at": 0.0, "cards": None}
_job = {"running": False, "choice": "", "error": ""}
_lock = threading.Lock()


def _privacy():
    return (hfcore.read_config().get("PRIVACY") or "local-only").strip().lower()


def invalidate():
    _cache["cards"] = None


def _cards():
    """Everything that could answer, with the one thing missing in each. Slow checks are cached briefly."""
    if _cache["cards"] is not None and time.monotonic() - _cache["at"] < CACHE_SEC:
        return _cache["cards"]
    reg = providers.load_registry()
    out = []
    rt = llm.local_runtime_status()
    for key, tpl, name in LOCAL:
        r = rt.get(key) or {}
        if not (r.get("installed") or r.get("reachable")):
            continue
        rec = next((p for p in reg["providers"] if p.get("type") in ("local", "local_llm") and (p.get("provider") or "").replace("_", "") == key), None)
        ok = bool(r.get("reachable") and r.get("models"))
        out.append({"id": (rec or {}).get("id") or "local:" + tpl, "setup_id": "", "name": name, "kind": "local", "where": "this_computer", "ready": ok, "next": "" if ok else ("start" if not r.get("reachable") else "model"),
                    "detail": ", ".join(r.get("models") or [])[:80], "models": (r.get("models") or [])[:12]})
    for st in provider_setup.catalog_status()["providers"]:
        if not st["supported"]:
            continue
        kind = {"subscription": "included", "free_tier": "free"}.get(st["cost_model"], "account")
        if st["billing"] == "api":
            kind = "paid"
        out.append({"id": st["record_id"] or "setup:" + st["id"], "setup_id": st["id"], "name": st["name"], "kind": kind, "where": st["vendor"], "ready": bool(st["ready"]),
                    "next": {"none": "", "install_manual": "install", "wait": "wait"}.get(st["next_action"], st["next_action"]) if not st["ready"] else "", "detail": st["status_line"], "models": []})
    for p in reg["providers"]:
        if p.get("type") == "api":
            pub = providers.compute_provider_status(p, privacy="cloud-ok")
            out.append({"id": p["id"], "setup_id": "", "name": p.get("name") or p["id"], "kind": "paid", "where": p.get("name") or "", "ready": bool(pub["available"]), "next": "" if pub["available"] else "key", "detail": pub["reason"], "models": []})
    rank = {"local": 0, "included": 1, "free": 1, "account": 2, "paid": 3}
    out.sort(key=lambda c: (not c["ready"], c["next"] == "install", rank.get(c["kind"], 2)))
    _cache.update(at=time.monotonic(), cards=out)
    return out


def current(data_dir, reg=None):
    """What is in charge now: {choice, name}. choice is auto, none, custom or a provider id."""
    reg = reg or providers.load_registry()
    if automation.get_level_policy(automation.load_automation(data_dir))["allow_ai"] is False:
        return {"choice": "none", "name": ""}
    rp = reg.get("routing_profile") or {}
    if rp.get("id") == "single":
        p = next((x for x in reg["providers"] if x["id"] in (rp.get("providers") or [])), None)
        if p:
            return {"choice": p["id"], "name": p.get("name") or p["id"], "ok": p.get("last_status") != "error"}
    if str(rp.get("id") or "").startswith("free_starter") and rp.get("providers"):
        names = [p.get("name") or p["id"] for p in reg["providers"] if p["id"] in rp["providers"]]
        return {"choice": "auto", "name": ", ".join(names[:3])}
    enabled = [p for p in reg["providers"] if p.get("enabled", True)]
    if not enabled:
        return {"choice": "", "name": ""}
    routes = [v for v in (reg.get("workflow_routing") or {}).values() if v and v != "default"]
    p = next((x for x in enabled if x["id"] in routes + [reg.get("default_provider_id"), reg.get("default_agent_id")]), enabled[0])
    return {"choice": "custom", "name": p.get("name") or p["id"]}


def status(data_dir, quick=False):
    cur = current(data_dir)
    out = {"current": cur, "privacy": _privacy(), "applying": _job["running"], "error": _job["error"],
           "has_custom": isinstance(providers.load_registry().get("custom_routing"), dict)}
    if not quick:
        out["options"] = _cards()
    return out


def _setting(data_dir, key, value=None):
    """Read, or write when a value is given, one key of settings.json."""
    p = Path(data_dir) / "settings.json"
    with hfcore.locked_file(p):
        try:
            s = json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
        except (OSError, ValueError):
            s = {}
        if value is not None:
            s[key] = value
            hfcore.write_text_atomic(p, json.dumps(s, indent=2, ensure_ascii=False) + "\n")
        return s.get(key)


def _restore_level(data_dir):
    """Turning the AI back on returns to the automation level that was set before it was turned off."""
    if not automation.get_level_policy(automation.load_automation(data_dir))["allow_ai"]:
        prev = _setting(data_dir, "level_before_ai_off")
        automation.save_automation(data_dir, {"level": prev if prev in (2, 3, 4) else 2})


ROUTING_KEYS = ("workflow_routing", "routing_policy", "default_provider_id", "default_agent_id", "routing_profile")


def _keep_custom(data_dir):
    """Someone who tuned routing by hand can go back to it: remember it before the switch replaces it."""
    if current(data_dir)["choice"] != "custom":
        return
    with hfcore.locked_file(providers._registry_path()):
        reg = providers._load_registry_unlocked()
        reg["custom_routing"] = {k: reg.get(k) for k in ROUTING_KEYS}
        providers._write_atomic(providers._registry_path(), reg)


def _record_for_card(card):
    """Make sure a detected provider has a registry record, and return its id."""
    if card["id"].startswith("local:"):
        rec = providers.upsert_provider({"template": card["id"].split(":", 1)[1], "model": (card["models"] or [""])[0]})
        return rec["id"]
    if card["id"].startswith("setup:"):
        return provider_setup.configure(card["setup_id"])["id"]
    return card["id"]


def choose(data_dir, choice, allow_cloud=False, allow_paid=False, sync=False):
    """Apply a choice. Returns {ok}, {needs: cloud|paid} or {ok: False, error}."""
    choice = str(choice or "").strip()
    if _job["running"]:
        return {"ok": False, "error": "Still setting up the last choice."}
    if choice == "none":
        lvl = automation.load_automation(data_dir)["level"]
        if lvl != 1:
            _setting(data_dir, "level_before_ai_off", lvl)
        automation.save_automation(data_dir, {"level": 1})
        hfcore.log(data_dir, "dashboard", "AI turned off", "Hireframe uses its own rules only")
        return {"ok": True, "current": current(data_dir)}
    if choice == "custom":
        with hfcore.locked_file(providers._registry_path()):
            reg = providers._load_registry_unlocked()
            saved = reg.get("custom_routing")
            if not isinstance(saved, dict):
                return {"ok": False, "error": "There is no custom routing to go back to."}
            for k in ROUTING_KEYS:
                if saved.get(k) is None:
                    reg.pop(k, None)
                else:
                    reg[k] = saved[k]
            providers.save_registry(reg, sync_config=True)
        _restore_level(data_dir)
        invalidate()
        hfcore.log(data_dir, "dashboard", "AI changed", "back to your own routing")
        return {"ok": True, "current": current(data_dir)}
    if choice == "auto":
        cards = _cards()
        cloud = [c for c in cards if c["ready"] and c["kind"] in ("included", "free")]
        if cloud and _privacy() != "cloud-ok" and not allow_cloud and not any(c["ready"] and c["kind"] == "local" for c in cards):
            return {"ok": False, "needs": "cloud", "who": ", ".join(c["name"] for c in cloud)}

        def work():
            try:
                _keep_custom(data_dir)
                for c in cards:
                    if c["ready"] and c["id"].startswith("local:"):
                        _record_for_card(c)
                _restore_level(data_dir)
                pl = free_starter.apply(data_dir, "free_starter", allow_cloud=allow_cloud)
                _job["error"] = "" if pl.get("eligible") else "No free or included AI answered. Hireframe keeps working with its own rules."
            except Exception as e:  # noqa: BLE001 - shown to the person in the switch
                _job["error"] = str(e)[:200]
            finally:
                invalidate()
                _job["running"] = False
        with _lock:
            _job.update(running=True, choice=choice, error="")
        if sync:
            work()
        else:
            threading.Thread(target=work, name="ai-switch", daemon=True).start()
        return {"ok": True, "applying": _job["running"], "current": current(data_dir)}

    card = next((c for c in _cards() if choice in (c["id"], c["setup_id"]) and choice), None)
    if not card:
        return {"ok": False, "error": "That AI is not on this computer."}
    if not card["ready"]:
        return {"ok": False, "error": card["detail"] or "It is not ready yet.", "next": card["next"], "setup_id": card["setup_id"]}
    if card["kind"] == "paid" and not allow_paid:
        return {"ok": False, "needs": "paid", "who": card["name"]}
    if card["kind"] != "local" and _privacy() != "cloud-ok":
        if not allow_cloud:
            return {"ok": False, "needs": "cloud", "who": card["name"]}
        cfg = hfcore.read_config()
        cfg["PRIVACY"] = "cloud-ok"
        hfcore.write_config(cfg)
        hfcore.log(data_dir, "dashboard", "privacy updated", "cloud-ok (AI switch, confirmed by you)")
    _keep_custom(data_dir)
    pid = _record_for_card(card)
    _restore_level(data_dir)
    with hfcore.locked_file(providers._registry_path()):
        reg = providers._load_registry_unlocked()
        rec = next(p for p in reg["providers"] if p["id"] == pid)
        cli = rec.get("type") == "cli_agent"
        wr = reg.setdefault("workflow_routing", {})
        for t in TASKS:
            wr[t] = pid if cli else "default"
        if cli:
            reg["default_agent_id"] = pid
            reg["routing_policy"] = "local_first"
        else:
            reg["default_provider_id"] = pid
            reg["routing_policy"] = "user_selected"
        reg["routing_profile"] = {"id": "single", "applied_at": datetime.now().isoformat(timespec="seconds"), "providers": [pid]}
        providers.save_registry(reg, sync_config=True)
    if cli:
        automation.save_automation(data_dir, {"cli_agent_execution_enabled": True})
    invalidate()
    hfcore.log(data_dir, "dashboard", "AI changed", card["name"])
    return {"ok": True, "current": current(data_dir)}


def match_name(text):
    """Provider id for a name said in a sentence, or ''."""
    low = " %s " % " ".join(str(text or "").lower().replace("-", " ").split())
    names = {"claude": "claude", "anthropic": "claude", "codex": "codex", "chatgpt": "codex", "openai": "codex", "gpt": "codex", "gemini": "gemini_cli", "google": "gemini_cli", "antigravity": "antigravity", "agy": "antigravity", "opencode": "opencode",
             "mistral": "mistral_vibe", "vibe": "mistral_vibe", "ollama": "ollama", "lm studio": "lmstudio", "llama.cpp": "llamacpp", "llama": "ollama"}
    for k, v in names.items():
        if " %s " % k in low or " %s." % k in low or " %s?" % k in low:
            card = next((c for c in _cards() if c["setup_id"] == v or c["id"] == "local:" + v or (c["kind"] == "local" and c["name"].lower().replace(" ", "") == v)), None)
            return card["id"] if card else "missing:" + v
    return ""


def alternatives(data_dir, failed_id, privacy, allow_cli):
    """Next providers to try after a failure: already tested, free or included, allowed by privacy. Never a paid API."""
    out = []
    for p in providers.load_registry()["providers"]:
        if p["id"] == failed_id or not p.get("enabled", True) or p.get("last_status") != "ok" or p.get("type") == "api":
            continue
        local = providers.is_trusted_local(p)
        if (privacy == "local-only" and not local) or p.get("billing_mode") == "api":
            continue
        if p.get("type") == "cli_agent":
            if not allow_cli or not provider_setup.supported_by_hireframe(free_starter._template_key(p) or "")[0]:
                continue
        out.append(p)
    out.sort(key=lambda p: 0 if providers.is_trusted_local(p) else 1)
    return out[:2]
