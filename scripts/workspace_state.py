#!/usr/bin/env python3
"""Canonical Workspace State for Hireframe. Standard library only, Python 3.8+.

Derives a single, read-only snapshot from authoritative files on disk without
creating a duplicate persistence layer, and never exposes raw secrets or
unnecessary full filesystem paths.
"""
import json
from datetime import date
from pathlib import Path

import automation
import hfcore
import hireframe
import profile_store
import providers
import usage


def _waiting_followups_count(rows, today=None):
    today = today or date.today()
    n = 0
    for r in rows:
        d_app = hfcore.parse_date(r.get("date_applied"))
        out = (r.get("outcome") or "").strip().lower()
        st = (r.get("status") or "").strip().lower()
        if d_app and not out and st != "closed" and (today - d_app).days >= 21:
            n += 1
    return n


def get_workspace_state(data_dir):
    data_dir = Path(data_dir)

    # 1. Tracker & proposals
    rows = hfcore.read_csv(data_dir / "tracker.csv")
    applied_count = sum(1 for r in rows if r.get("date_applied") or (r.get("status") or "").lower() == "applied")
    shortlisted_count = sum(1 for r in rows if (r.get("status") or "").lower() == "shortlisted" and not r.get("date_applied"))
    waiting_fu = _waiting_followups_count(rows)
    proposals = hfcore.read_csv(data_dir / "proposals.csv")
    fit_proposals = hfcore.read_csv(data_dir / "fit-proposals.csv")
    pending_props = sum(
        1 for r in (proposals + fit_proposals)
        if (r.get("status") or "").strip().lower() in ("", "pending")
    )

    # 2. Profile & onboarding
    prof = profile_store.load_profile(data_dir)
    has_name = bool(prof.get("name"))
    has_targets = bool(prof.get("target_roles"))
    prof_sources = [f for f in ("profile.yml", "career-context.md") if (data_dir / f).exists()]
    if has_name and has_targets:
        prof_status = "configured"
    elif prof_sources or prof.get("experience_summary") or prof.get("skills"):
        prof_status = "incomplete"
    else:
        prof_status = "not_configured"

    sjson = {}
    sp = data_dir / "settings.json"
    if sp.exists():
        try:
            sjson = json.loads(sp.read_text(encoding="utf-8")) or {}
        except (OSError, ValueError):
            pass
    completed_flag = bool(sjson.get("onboarding_completed", False))
    eff_cfg = hfcore.settings(data_dir, hfcore.read_config())
    phil_effective = eff_cfg.get("PHILOSOPHY", "auto")
    phil_source = "workspace" if sjson.get("philosophy") else "global_default"
    inferred_existing = bool(rows or pending_props or prof_sources)

    missing_fields = []
    if not has_name:
        missing_fields.append("name")
    if not has_targets:
        missing_fields.append("target_roles")
    if not prof.get("eligible_regions"):
        missing_fields.append("eligible_regions")

    if completed_flag or prof_status == "configured":
        ob_status = "configured"
    elif inferred_existing:
        ob_status = "incomplete"
    else:
        ob_status = "not_configured"

    # 3. Daily discovery
    today_path = data_dir / "today.json"
    today_data = None
    if today_path.exists():
        try:
            today_data = json.loads(today_path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            pass
    daily_status = "available" if today_data else "not_configured"
    last_run = (today_data or {}).get("generated") or (today_data or {}).get("date") or None
    top_count = len((today_data or {}).get("top") or []) if today_data else 0

    # 4. Vault & hooks
    has_vault = (data_dir / "career-vault.md").exists()
    has_hooks = (data_dir / "hooks.csv").exists()
    vh_status = "available" if (has_vault and has_hooks) else ("incomplete" if (has_vault or has_hooks) else "not_configured")

    # 5. AI providers & discovery
    reg = providers.list_providers()
    provs = reg.get("providers") or []
    enabled_provs = [p for p in provs if p.get("enabled", True)]
    disc = providers.discover_environment()
    det_local = len(disc.get("local_models") or {})
    det_cli = sum(1 for a in (disc.get("cli_agents") or []) if a.get("installed"))
    conflicts = providers.detect_config_conflicts() if hasattr(providers, "detect_config_conflicts") else []
    if enabled_provs:
        ai_status = "configured"
    elif provs:
        ai_status = "incomplete"
    else:
        ai_status = "not_configured"

    # 6. Automation
    auto = automation.load_automation(data_dir)
    auto_explicit = bool(auto.get("explicitly_configured", False))
    auto_status = "configured" if auto_explicit else "not_configured"

    # 7. Telemetry
    execs = usage.list_executions(data_dir, limit=1)
    tel_status = "available" if execs else "not_configured"

    # 8. Pending actions & experience state
    pending_actions = []
    if pending_props > 0:
        pending_actions.append({"kind": "proposals", "count": pending_props, "route": "#inbox"})
    if waiting_fu > 0:
        pending_actions.append({"kind": "followups", "count": waiting_fu, "route": "#followups"})
    if shortlisted_count > 0:
        pending_actions.append({"kind": "shortlisted", "count": shortlisted_count, "route": "#tracker"})

    if not inferred_existing and not completed_flag and not enabled_provs:
        exp_state = "first_time_user"
    elif conflicts or pending_actions:
        exp_state = "needs_attention"
    elif ob_status == "incomplete":
        exp_state = "incomplete_setup"
    elif inferred_existing and not completed_flag:
        exp_state = "returning_user"
    else:
        exp_state = "ready"

    return {
        "folder_name": data_dir.name,
        "workspace_version": sjson.get("workspace_version"),
        "philosophy": {
            "effective": phil_effective,
            "source": phil_source,
        },
        "experience_state": exp_state,
        "onboarding": {
            "status": ob_status,
            "completed_flag": completed_flag,
            "inferred_from_existing_data": inferred_existing,
            "missing_fields": missing_fields,
        },
        "data_sources": {
            "tracker": {
                "status": "available" if rows else "not_configured",
                "rows": len(rows),
                "applied": applied_count,
                "waiting_followups": waiting_fu,
                "shortlisted": shortlisted_count,
            },
            "proposals": {
                "status": "available" if pending_props else "not_configured",
                "pending": pending_props,
            },
            "profile": {
                "status": prof_status,
                "sources": prof_sources,
                "has_name": has_name,
                "has_target_roles": has_targets,
            },
            "daily_discovery": {
                "status": daily_status,
                "last_run": last_run,
                "shortlist_count": top_count,
            },
            "vault_and_hooks": {
                "status": vh_status,
            },
        },
        "ai": {
            "status": ai_status,
            "configured_count": len(provs),
            "enabled_count": len(enabled_provs),
            "detected_local_count": det_local,
            "detected_cli_count": det_cli,
            "config_conflicts": conflicts,
        },
        "automation": {
            "status": auto_status,
            "explicitly_configured": auto_explicit,
            "level": auto.get("level", 2),
            "paused": bool(auto.get("paused", False)),
            "scheduler": hireframe.schedule_status(data_dir),
        },
        "telemetry": {
            "status": tel_status,
        },
        "pending_actions": pending_actions,
    }
