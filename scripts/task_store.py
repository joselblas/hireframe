#!/usr/bin/env python3
"""Persistent task store for Hireframe. Standard library only, Python 3.8+.

Stores workspace task records at $DATA_DIR/tasks.json using hfcore.locked_file
and atomic writes. Preserves active/attention tasks plus the newest 200 terminal
tasks without touching executions.jsonl or activity.csv.
"""
import hashlib
import json
import os
import tempfile
from datetime import datetime
from pathlib import Path

import cache_store
import hfcore

SCHEMA_VERSION = 1
MAX_TERMINAL_TASKS = 200

ACTIVE_STATUSES = ("queued", "running")
ATTENTION_STATUSES = ("paused_for_approval", "fact_check_failed", "interrupted")
TERMINAL_STATUSES = ("completed", "cancelled", "error")
VALID_STATUSES = ACTIVE_STATUSES + ATTENTION_STATUSES + TERMINAL_STATUSES

APPROVAL_STATES = ("pending", "approved", "rejected", "expired")
RESUMABLE_STATUSES = ("interrupted", "error", "fact_check_failed", "cancelled")

_SENSITIVE_SUBSTRINGS = ("key", "token", "secret", "password", "auth", "cookie")


class TaskStoreError(RuntimeError):
    """Raised when tasks.json is corrupted or unreadable."""


class TaskNotFoundError(LookupError):
    """Raised when a task ID does not exist."""


class TaskIneligibleError(ValueError):
    """Raised when a task is not eligible for the requested action."""


class TaskConflictError(RuntimeError):
    """Raised when a task state transition conflicts with current state."""


class TaskAccessError(PermissionError):
    """Raised when a draft path escapes the workspace cv/ directory."""


def _now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def tasks_path(data_dir):
    return Path(data_dir) / "tasks.json"


def _atomic_write(path, data_dict):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(data_dict, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    fd, tmp = tempfile.mkstemp(prefix=".hf-tasks-", suffix=".tmp", dir=str(path.parent))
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


def _read_unlocked(path):
    path = Path(path)
    if not path.exists():
        return {"version": SCHEMA_VERSION, "tasks": []}
    try:
        raw = path.read_text(encoding="utf-8")
        data = json.loads(raw)
    except (OSError, ValueError) as e:
        raise TaskStoreError("Corrupted tasks.json: %s" % e)
    if not isinstance(data, dict) or not isinstance(data.get("tasks"), list):
        raise TaskStoreError("Corrupted tasks.json: expected object with 'tasks' list.")
    return {"version": int(data.get("version") or SCHEMA_VERSION), "tasks": list(data["tasks"])}


def sanitize_params(params):
    """Keep only safe, compact, resumable parameters."""
    if not isinstance(params, dict):
        return {}
    out = {}
    for k in ("company", "role", "location", "url"):
        v = params.get(k)
        if v is not None and str(v).strip():
            out[k] = str(v).strip()[:300]
    if params.get("text"):
        out["text_preview"] = str(params["text"])[:500]
    elif params.get("text_preview"):
        out["text_preview"] = str(params["text_preview"])[:500]
    for k, v in params.items():
        kl = str(k).lower()
        if k in ("company", "role", "location", "url", "text", "text_preview"):
            continue
        if any(s in kl for s in _SENSITIVE_SUBSTRINGS):
            continue
        if isinstance(v, (str, int, float, bool)) and len(str(v)) <= 200:
            out[str(k)] = v
    return out


def make_target_key(workflow, params):
    if workflow == "daily_scout":
        return "daily_scout"
    p = params or {}
    company = str(p.get("company") or "").strip().lower()
    role = str(p.get("role") or "").strip().lower()
    url = cache_store.normalize_url(str(p.get("url") or ""))
    raw = "%s|%s|%s|%s" % (workflow, company, role, url)
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def make_target_label(workflow, params):
    if workflow == "daily_scout":
        return "Daily job discovery"
    p = params or {}
    if workflow == "browser_inspect":
        u = str(p.get("url") or "").strip()
        return "Browse — " + (u or "page")
    if workflow == "reception_plan":
        return "Reception — " + (str(p.get("label") or "").strip() or "plan")
    company = str(p.get("company") or "").strip()
    role = str(p.get("role") or "").strip()
    if role and company:
        return "%s — %s" % (role, company)
    return company or role or workflow


def _sort_key(task):
    return (task.get("updated_at") or task.get("started_at") or task.get("created_at") or "", task.get("id") or "")


def _prune_tasks(tasks):
    keep_always = [t for t in tasks if t.get("status") in ACTIVE_STATUSES or t.get("status") in ATTENTION_STATUSES]
    terminal = [t for t in tasks if t.get("status") not in ACTIVE_STATUSES and t.get("status") not in ATTENTION_STATUSES]
    terminal.sort(key=_sort_key, reverse=True)
    combined = keep_always + terminal[:MAX_TERMINAL_TASKS]
    combined.sort(key=_sort_key, reverse=True)
    return combined


def _valid_transition(old_status, new_status):
    if not new_status or new_status == old_status:
        return True
    if new_status not in VALID_STATUSES:
        return False
    if old_status in TERMINAL_STATUSES or old_status in ATTENTION_STATUSES:
        return False
    return True


def attention_count(tasks):
    retried_ids = {t.get("parent_task_id") for t in tasks if t.get("parent_task_id")}
    return sum(
        1 for t in tasks
        if t.get("status") in ATTENTION_STATUSES and t.get("id") not in retried_ids
    )


def load_tasks(data_dir):
    p = tasks_path(data_dir)
    try:
        with hfcore.locked_file(p):
            data = _read_unlocked(p)
        tasks = sorted(data["tasks"], key=_sort_key, reverse=True)
        return {"tasks": tasks, "corrupted": False, "error": ""}
    except TaskStoreError as e:
        return {"tasks": [], "corrupted": True, "error": str(e)}


def get_task(data_dir, task_id):
    res = load_tasks(data_dir)
    for t in res["tasks"]:
        if t.get("id") == task_id:
            return t
    return None


def create_task(data_dir, task_id, workflow, params=None, trigger_source=None, boot_id="", parent_task_id=""):
    p = tasks_path(data_dir)
    tkey = make_target_key(workflow, params)
    now = _now()
    rec = {
        "id": task_id,
        "workflow": workflow,
        "target_key": tkey,
        "target_label": make_target_label(workflow, params),
        "params": sanitize_params(params),
        "parent_task_id": parent_task_id or "",
        "trigger_source": trigger_source or "",
        "status": "running",
        "created_at": now,
        "started_at": now,
        "updated_at": now,
        "completed_at": "",
        "server_boot_id": boot_id or "",
        "provider_id": "",
        "provider_name": "",
        "integration_type": "",
        "model": "",
        "execution_id": "",
        "summary": "",
        "result": None,
        "error": "",
        "approval": None,
    }
    with hfcore.locked_file(p):
        data = _read_unlocked(p)
        for existing in data["tasks"]:
            if existing.get("status") in ACTIVE_STATUSES and existing.get("target_key") == tkey:
                raise RuntimeError("Task '%s' for this target is already running." % workflow)
        data["tasks"].append(rec)
        data["tasks"] = _prune_tasks(data["tasks"])
        _atomic_write(p, data)
    return dict(rec)


def update_task(data_dir, task_id, **fields):
    p = tasks_path(data_dir)
    with hfcore.locked_file(p):
        data = _read_unlocked(p)
        target = next((t for t in data["tasks"] if t.get("id") == task_id), None)
        if not target:
            return None
        new_status = fields.get("status")
        if new_status and not _valid_transition(target.get("status"), new_status):
            return dict(target)
        for k, v in fields.items():
            if v is not None or k in ("result", "approval"):
                target[k] = v
        target["updated_at"] = _now()
        data["tasks"] = _prune_tasks(data["tasks"])
        _atomic_write(p, data)
        return dict(target)


def reconcile_boot(data_dir, current_boot_id):
    p = tasks_path(data_dir)
    changed = 0
    with hfcore.locked_file(p):
        data = _read_unlocked(p)
        now = _now()
        for t in data["tasks"]:
            if t.get("status") in ACTIVE_STATUSES and t.get("server_boot_id") != current_boot_id:
                t["status"] = "interrupted"
                t["completed_at"] = now
                t["updated_at"] = now
                if not t.get("error"):
                    t["error"] = "Interrupted by application restart."
                if not t.get("summary"):
                    t["summary"] = "Interrupted before completion (app restarted)."
                changed += 1
        if changed:
            data["tasks"] = _prune_tasks(data["tasks"])
            _atomic_write(p, data)
    return changed


def resolve_safe_draft_path(data_dir, draft_rel):
    """Resolve a draft path strictly inside $DATA_DIR/cv/."""
    if not draft_rel or not isinstance(draft_rel, str):
        raise TaskAccessError("Missing draft file path.")
    rel = draft_rel.strip()
    if rel.startswith("/") or rel.startswith("\\") or ".." in Path(rel).parts:
        raise TaskAccessError("Draft path must be relative to workspace cv/ directory.")
    cv_root = (Path(data_dir) / "cv").resolve()
    candidate = (Path(data_dir) / rel).resolve()
    if candidate != cv_root and cv_root not in candidate.parents:
        raise TaskAccessError("Draft path escapes workspace cv/ directory.")
    return candidate


def check_draft_freshness(data_dir, task):
    """Verify draft file existence, SHA-256, and profile signature."""
    app = task.get("approval") or {}
    draft_rel = app.get("draft_file") or (task.get("result") or {}).get("draft_file") or ""
    if not draft_rel:
        return ("expired", "No draft file recorded for this task.")
    try:
        path = resolve_safe_draft_path(data_dir, draft_rel)
    except TaskAccessError as e:
        return ("expired", str(e))
    if not path.is_file():
        return ("expired", "Draft file is missing.")
    try:
        content = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError):
        return ("expired", "Draft file unreadable.")
    stored_sha = str(app.get("draft_sha256") or "").strip()
    stored_sig = str(app.get("profile_sig") or "").strip()
    if len(stored_sha) != 64 or not stored_sig:
        return ("expired", "Integrity verification unavailable (missing draft hash or profile signature).")
    cur_sha = hashlib.sha256(content.encode("utf-8")).hexdigest()
    if cur_sha != stored_sha:
        return ("expired", "Draft file was modified after preparation.")
    cur_sig = cache_store.profile_signature(data_dir)
    if cur_sig != stored_sig:
        return ("expired", "Career profile changed since draft was prepared.")
    return ("fresh", "")


def read_task_draft(data_dir, task_id):
    """Read a task's draft content safely from $DATA_DIR/cv/ with live freshness."""
    t = get_task(data_dir, task_id)
    if not t:
        raise TaskNotFoundError("Task not found: %s" % task_id)
    app = t.get("approval") or {}
    draft_rel = app.get("draft_file") or (t.get("result") or {}).get("draft_file") or ""
    path = resolve_safe_draft_path(data_dir, draft_rel)
    if not path.is_file():
        raise TaskNotFoundError("Draft file not found: %s" % draft_rel)
    try:
        content = path.read_text(encoding="utf-8")[:65536]
    except (OSError, UnicodeDecodeError):
        raise TaskStoreError("Draft file could not be read as UTF-8 text.")
    freshness, reason = check_draft_freshness(data_dir, t)
    return {
        "ok": True,
        "task_id": task_id,
        "target_label": t.get("target_label") or t.get("workflow"),
        "draft_file": draft_rel,
        "content": content,
        "freshness": freshness,
        "freshness_reason": reason,
        "approval": app,
        "status": t.get("status"),
    }


def approve_task(data_dir, task_id, note=""):
    """Approve a pending draft if fresh; marks expired if stale."""
    p = tasks_path(data_dir)
    clean_note = str(note or "").strip()[:300]
    with hfcore.locked_file(p):
        data = _read_unlocked(p)
        target = next((t for t in data["tasks"] if t.get("id") == task_id), None)
        if not target:
            raise TaskNotFoundError("Task not found: %s" % task_id)
        app = target.get("approval")
        if isinstance(app, dict) and app.get("state") in ("approved", "rejected"):
            raise TaskConflictError("Approval already decided (%s)." % app.get("state"))
        if target.get("status") != "paused_for_approval" or not isinstance(app, dict) or not app.get("required"):
            raise TaskIneligibleError("Task is not awaiting approval.")
        if app.get("state") != "pending":
            raise TaskConflictError("Approval already decided (%s)." % app.get("state"))
        now = _now()
        freshness, reason = check_draft_freshness(data_dir, target)
        if freshness != "fresh":
            app["state"] = "expired"
            app["decided_at"] = now
            app["reason"] = reason
            target["summary"] = "Draft expired: %s" % reason
            target["updated_at"] = now
            data["tasks"] = _prune_tasks(data["tasks"])
            _atomic_write(p, data)
            hfcore.log(data_dir, "user", "draft expired", "%s: %s" % (target.get("target_label") or task_id, reason), app.get("draft_file") or "")
            return dict(target), "expired", reason
        app["state"] = "approved"
        app["decided_at"] = now
        if clean_note:
            app["note"] = clean_note
        target["status"] = "completed"
        target["completed_at"] = now
        target["updated_at"] = now
        target["summary"] = "Draft approved for manual submission"
        data["tasks"] = _prune_tasks(data["tasks"])
        _atomic_write(p, data)
    hfcore.log(data_dir, "user", "approve draft", "%s (manual submit only)" % (target.get("target_label") or task_id), app.get("draft_file") or "")
    return dict(target), "approved", ""


def reject_task(data_dir, task_id, note=""):
    """Reject a pending or expired draft with an optional note."""
    p = tasks_path(data_dir)
    clean_note = str(note or "").strip()[:300]
    with hfcore.locked_file(p):
        data = _read_unlocked(p)
        target = next((t for t in data["tasks"] if t.get("id") == task_id), None)
        if not target:
            raise TaskNotFoundError("Task not found: %s" % task_id)
        app = target.get("approval")
        if isinstance(app, dict) and app.get("state") in ("approved", "rejected"):
            raise TaskConflictError("Approval already decided (%s)." % app.get("state"))
        if target.get("status") != "paused_for_approval" or not isinstance(app, dict) or not app.get("required"):
            raise TaskIneligibleError("Task is not awaiting approval.")
        if app.get("state") not in ("pending", "expired"):
            raise TaskConflictError("Approval already decided (%s)." % app.get("state"))
        now = _now()
        app["state"] = "rejected"
        app["decided_at"] = now
        if clean_note:
            app["note"] = clean_note
        target["status"] = "cancelled"
        target["completed_at"] = now
        target["updated_at"] = now
        target["summary"] = "Draft rejected" + (": %s" % clean_note if clean_note else "")
        data["tasks"] = _prune_tasks(data["tasks"])
        _atomic_write(p, data)
    hfcore.log(data_dir, "user", "reject draft", "%s%s" % (target.get("target_label") or task_id, (" — " + clean_note) if clean_note else ""), app.get("draft_file") or "")
    return dict(target)


def create_retry_task(data_dir, parent_task_id, new_task_id, trigger_source=None, boot_id=""):
    """Create a new user-triggered child task from an eligible failed/interrupted task."""
    if trigger_source != "user":
        raise TaskIneligibleError("Retry requires an explicit user trigger.")
    p = tasks_path(data_dir)
    now = _now()
    with hfcore.locked_file(p):
        data = _read_unlocked(p)
        orig = next((t for t in data["tasks"] if t.get("id") == parent_task_id), None)
        if not orig:
            raise TaskNotFoundError("Task not found: %s" % parent_task_id)
        if (orig.get("approval") or {}).get("state") == "rejected":
            raise TaskIneligibleError("Rejected drafts cannot be retried.")
        if orig.get("status") not in RESUMABLE_STATUSES:
            raise TaskIneligibleError("Task status '%s' cannot be retried." % orig.get("status"))
        tkey = orig.get("target_key") or make_target_key(orig.get("workflow"), orig.get("params"))
        for existing in data["tasks"]:
            if existing.get("status") in ACTIVE_STATUSES:
                if existing.get("parent_task_id") == parent_task_id or existing.get("target_key") == tkey:
                    raise TaskConflictError("A retry or active run for this target is already in progress.")
        child = {
            "id": new_task_id,
            "workflow": orig.get("workflow"),
            "target_key": tkey,
            "target_label": orig.get("target_label") or orig.get("workflow"),
            "params": sanitize_params(orig.get("params") or {}),
            "parent_task_id": parent_task_id,
            "trigger_source": "user",
            "status": "running",
            "created_at": now,
            "started_at": now,
            "updated_at": now,
            "completed_at": "",
            "server_boot_id": boot_id or "",
            "provider_id": "",
            "provider_name": "",
            "integration_type": "",
            "model": "",
            "execution_id": "",
            "summary": "",
            "result": None,
            "error": "",
            "approval": None,
        }
        data["tasks"].append(child)
        data["tasks"] = _prune_tasks(data["tasks"])
        _atomic_write(p, data)
    hfcore.log(data_dir, "user", "retry task", "%s (from %s)" % (child["target_label"], parent_task_id), "")
    return dict(child), dict(orig)
