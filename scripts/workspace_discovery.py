#!/usr/bin/env python3
"""Read-only workspace discovery and readiness inspection for Hireframe.
Standard library only, Python 3.8+.

Inspects an existing or new workspace without creating, renaming, migrating, or
modifying any files on disk.
"""
import csv
import json
import re
from datetime import datetime
from pathlib import Path

import browser_runtime
import hfcore
import profile_store
import providers
import workspace_state

REQUIRED_TRACKER_COLS = ("company", "role", "status", "url", "date_found")
MASTER_CV_RE = re.compile(r"(cv.*master|master.*cv|cv[-_ ]builder)", re.I)
MASTER_CV_EXTS = {".docx", ".md", ".pdf"}


def _detect_cv_lang(name):
    low = (name or "").lower()
    if re.search(r"[-_ ](es|esp|spanish)\b", low):
        return "ES"
    if re.search(r"[-_ ](en|eng|english)\b", low):
        return "EN"
    return "unknown"


def _fmt_mtime(stat_res):
    return datetime.fromtimestamp(stat_res.st_mtime).strftime("%Y-%m-%d %H:%M:%S")


def _inspect_tracker(data_dir):
    tp = data_dir / "tracker.csv"
    if not tp.is_file():
        return {"exists": False, "readable": False, "rows": 0, "columns": [], "missing_columns": list(REQUIRED_TRACKER_COLS), "schema_ok": False}
    try:
        with open(tp, newline="", encoding="utf-8-sig") as f:
            reader = csv.reader(f)
            cols = next(reader, [])
        rows = hfcore.read_csv(tp)
        col_set = {c.strip().lower() for c in cols if c}
        missing = [c for c in REQUIRED_TRACKER_COLS if c not in col_set]
        return {
            "exists": True,
            "readable": True,
            "rows": len(rows),
            "columns": cols,
            "missing_columns": missing,
            "schema_ok": len(cols) > 0 and len(missing) == 0,
        }
    except (OSError, UnicodeDecodeError):
        return {"exists": True, "readable": False, "rows": 0, "columns": [], "missing_columns": list(REQUIRED_TRACKER_COLS), "schema_ok": False}


def _inspect_hooks(data_dir):
    hp = data_dir / "hooks.csv"
    if not hp.is_file():
        return {"exists": False, "count": 0, "placed_count": 0}
    rows = hfcore.read_csv(hp)
    placed = sum(1 for r in rows if (r.get("placed_in") or "").strip())
    return {"exists": True, "count": len(rows), "placed_count": placed}


def _inspect_sources(data_dir):
    sp = data_dir / "sources.csv"
    if not sp.is_file():
        return {"exists": False, "total": 0, "active": 0}
    rows = hfcore.read_csv(sp)
    active = 0
    for r in rows:
        vals = [str(v or "").strip().lower() for v in r.values()]
        en = (r.get("enabled") or r.get("active") or (vals[0] if vals else "")).strip().lower()
        if en in ("yes", "true", "1", "on", "y"):
            active += 1
    return {"exists": True, "total": len(rows), "active": active}


def _scan_master_cvs(data_dir, workspace_root=None):
    found = []
    seen = set()

    def scan_dir(d, scope, base):
        if not d.is_dir():
            return
        try:
            for item in sorted(d.iterdir()):
                if not item.is_file() or item.name.startswith("."):
                    continue
                if item.suffix.lower() not in MASTER_CV_EXTS:
                    continue
                if not MASTER_CV_RE.search(item.name):
                    continue
                rp = str(item.resolve())
                if rp in seen:
                    continue
                seen.add(rp)
                st = item.stat()
                try:
                    rel = item.relative_to(base).as_posix()
                except ValueError:
                    rel = item.name
                found.append({
                    "name": item.name,
                    "rel_path": rel,
                    "path": str(item),
                    "ext": item.suffix.lower(),
                    "lang": _detect_cv_lang(item.name),
                    "size": st.st_size,
                    "updated_at": _fmt_mtime(st),
                    "source_scope": scope,
                })
        except OSError:
            pass

    scan_dir(data_dir, "data_dir", data_dir)
    scan_dir(data_dir / "cv", "data_dir", data_dir)
    if workspace_root:
        wr = Path(workspace_root)
        if wr.is_dir() and wr.resolve() != data_dir.resolve():
            scan_dir(wr, "workspace_root", wr)
    return found


def _read_scheduler_readonly(data_dir):
    sp = data_dir / "scheduler.json"
    if not sp.is_file():
        return {"configured": False, "enabled_count": 0, "routines": []}
    try:
        data = json.loads(sp.read_text(encoding="utf-8")) or {}
        routines = list(data.get("routines") or [])
        return {
            "configured": True,
            "enabled_count": sum(1 for r in routines if r.get("enabled")),
            "routines": routines,
        }
    except (OSError, ValueError):
        return {"configured": False, "enabled_count": 0, "routines": []}


def discover_workspace(data_dir, workspace_root=None):
    """Inspect a workspace read-only and report readiness, resources, and gaps."""
    data_dir = Path(data_dir)
    tracker = _inspect_tracker(data_dir)
    hooks = _inspect_hooks(data_dir)
    sources = _inspect_sources(data_dir)
    master_cvs = _scan_master_cvs(data_dir, workspace_root=workspace_root)

    cc_exists = (data_dir / "career-context.md").is_file()
    prof_exists = (data_dir / "profile.yml").is_file()
    prof = profile_store.load_profile(data_dir)
    missing_profile_fields = [k for k in ("name", "target_roles", "eligible_regions") if not prof.get(k)]

    ws_state = workspace_state.get_workspace_state(data_dir)
    reg = providers.list_providers()
    provs = reg.get("providers") or []
    enabled_provs = [p for p in provs if p.get("enabled", True)]
    br_rt = browser_runtime.detect_runtime()
    sched = _read_scheduler_readonly(data_dir)

    missing_resources = []
    if not tracker["exists"]:
        missing_resources.append("tracker.csv")
    elif not tracker["schema_ok"]:
        missing_resources.append("tracker.csv schema (%s)" % ", ".join(tracker["missing_columns"]))
    if not cc_exists:
        missing_resources.append("career-context.md")
    if not prof_exists:
        missing_resources.append("profile.yml")
    if not sources["exists"] or sources["active"] == 0:
        missing_resources.append("active job sources (sources.csv)")
    if not master_cvs:
        missing_resources.append("master CV document")

    has_any_core = tracker["exists"] or cc_exists or prof_exists or hooks["exists"] or bool(master_cvs)
    if tracker["schema_ok"] and cc_exists and prof_exists and not missing_profile_fields:
        mode = "existing_ready"
    elif has_any_core:
        mode = "existing_partial"
    else:
        mode = "new_empty"

    rec_ob = "confirm_and_continue" if mode in ("existing_ready", "existing_partial") else "full_guided"

    score = 0
    if tracker["schema_ok"]:
        score += 20
    if cc_exists:
        score += 20
    if prof_exists and not missing_profile_fields:
        score += 15
    elif prof_exists:
        score += 8
    if hooks["exists"] and hooks["count"] > 0:
        score += 10
    if master_cvs:
        score += 15
    if sources["active"] > 0:
        score += 10
    if enabled_provs or br_rt.get("available"):
        score += 10

    return {
        "ok": True,
        "mode": mode,
        "recommended_onboarding_mode": rec_ob,
        "readiness_score_pct": min(100, score),
        "tracker": tracker,
        "hooks": hooks,
        "sources": sources,
        "career_context_exists": cc_exists,
        "profile_exists": prof_exists,
        "missing_profile_fields": missing_profile_fields,
        "master_cvs": master_cvs,
        "providers_count": len(provs),
        "enabled_providers_count": len(enabled_provs),
        "browser_runtime": br_rt,
        "scheduler": sched,
        "missing_resources": missing_resources,
        "workspace_state": ws_state,
    }
