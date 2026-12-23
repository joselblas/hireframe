#!/usr/bin/env python3
"""Human review queue for prepared applications.

The engine prepares; a person decides. Items enter as `ready_for_review`. Only an explicit
call with actor="user" and confirm=True can approve, request changes, dismiss or record that
the person submitted. Nothing here submits anything: `submitted` is the person telling
Hireframe they did it, which updates the canonical tracker. Standard library only.
"""
import hashlib
import json
from datetime import date, datetime
from pathlib import Path

import browser_runtime
import hfcore

STATUSES = ("ready_for_review", "changes_requested", "approved", "submitted", "dismissed")
_TRANSITIONS = {
    "ready_for_review": {"approve": "approved", "request_changes": "changes_requested", "dismiss": "dismissed"},
    "changes_requested": {"approve": "approved", "dismiss": "dismissed"},
    "approved": {"request_changes": "changes_requested", "dismiss": "dismissed", "mark_submitted": "submitted"},
    "submitted": {},
    "dismissed": {},
}


class ApprovalRequired(PermissionError):
    pass


def _path(data_dir):
    return Path(data_dir) / "review-queue.json"


def _now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _load(data_dir):
    try:
        d = json.loads(_path(data_dir).read_text(encoding="utf-8"))
        return d if isinstance(d, dict) and isinstance(d.get("items"), list) else {"items": []}
    except (OSError, ValueError):
        return {"items": []}


def _save(data_dir, d):
    hfcore.write_text_atomic(_path(data_dir), json.dumps(d, indent=2, ensure_ascii=False) + "\n")


def item_id(company, role, url):
    return "rv-" + hashlib.sha1(("%s|%s|%s" % (hfcore.norm(company), hfcore.norm(role), url)).encode("utf-8")).hexdigest()[:10]


def list_items(data_dir, status=None):
    items = _load(data_dir)["items"]
    return [i for i in items if not status or i.get("status") == status]


def get(data_dir, iid):
    return next((i for i in _load(data_dir)["items"] if i.get("id") == iid), None)


def compute_readiness(prepared):
    """Honest application readiness: never claim ready_to_review_and_send unless form was reached,
    safely answerable fields were filled, and no manual handoff is blocking."""
    stage = prepared.get("stage") or ""
    handoff = prepared.get("handoff") or ""
    filled = prepared.get("filled") or []
    needs_you = prepared.get("needs_you") or []
    seen = int(prepared.get("form_fields_seen") or 0)
    if handoff or stage in ("needs_login", "not_opened", "not_attempted", "opened_no_form"):
        return "manual_step_required"
    if seen > 0 and filled and not needs_you:
        return "ready_to_review_and_send"
    if seen > 0 and filled and needs_you:
        return "partially_completed"
    if seen > 0:
        return "form_found_needs_input"
    if prepared.get("cv"):
        return "cv_ready_form_not_opened"
    return "manual_step_required"


def add_prepared(data_dir, prepared, run_id=""):
    """Idempotent: the same listing prepared again refreshes an item still waiting for review,
    and never reopens one the person already decided on."""
    iid = item_id(prepared.get("company"), prepared.get("role"), prepared.get("url"))
    with hfcore.locked_file(_path(data_dir)):
        d = _load(data_dir)
        cur = next((i for i in d["items"] if i["id"] == iid), None)
        replay = [
            {
                "selector": f.get("selector"),
                "frame_index": int(f.get("frame_index") or 0),
                "action": f.get("action") or ("upload_cv" if f.get("type") == "file" else "fill"),
                "value": f.get("value") or "",
                "label": f.get("label") or "",
                "source": f.get("source") or "",
            }
            for f in (prepared.get("fields") or [])
            if f.get("outcome") == "filled" and f.get("selector") and not browser_runtime.is_sensitive_field(f.get("selector") or "", f)
        ]
        entry = {
            "id": iid, "status": "ready_for_review", "run_id": run_id, "company": prepared.get("company") or "",
            "role": prepared.get("role") or "", "url": prepared.get("url") or "", "cv": prepared.get("cv") or "",
            "filled": prepared.get("filled") or [], "needs_you": prepared.get("needs_you") or [],
            "left_blank": prepared.get("left_blank") or [], "blocked_actions": ["submit_application"],
            "handoff": prepared.get("handoff") or "", "stage": prepared.get("stage") or "",
            "readiness": compute_readiness(prepared),
            "form_fields_seen": int(prepared.get("form_fields_seen") or 0),
            "tab_index": prepared.get("tab_index"),
            "cv_docx": prepared.get("cv_docx") or "",
            "answers_file": prepared.get("answers_file") or "",
            "provenance": prepared.get("provenance") or "",
            "pdf_valid": bool(prepared.get("pdf_valid", False)),
            "verified": bool(prepared.get("verified", False)),
            "browser_mode": prepared.get("browser_mode") or "",
            "form_tab_id": prepared.get("form_tab_id"),
            "session_id": prepared.get("session_id") or "",
            "provider_id": prepared.get("provider_id") or "",
            "agent_id": prepared.get("agent_id") or "",
            "replay_fields": replay,
            "prepared_at": _now(), "history": [],
        }
        if cur is None:
            entry["history"].append({"at": _now(), "event": "prepared", "actor": "engine"})
            d["items"].append(entry)
        elif cur["status"] in ("ready_for_review", "changes_requested"):
            entry["history"] = cur.get("history", []) + [{"at": _now(), "event": "re-prepared", "actor": "engine"}]
            entry["status"] = "ready_for_review"
            d["items"][d["items"].index(cur)] = entry
        else:
            return cur
        _save(data_dir, d)
        return entry


def decide(data_dir, iid, decision, actor="", confirm=False, note=""):
    """approve | request_changes | dismiss | mark_submitted. Human only."""
    if actor != "user" or confirm is not True:
        raise ApprovalRequired("Only you can decide on a prepared application, with an explicit confirmation.")
    with hfcore.locked_file(_path(data_dir)):
        d = _load(data_dir)
        it = next((i for i in d["items"] if i["id"] == iid), None)
        if not it:
            raise LookupError("No such review item: %s" % iid)
        nxt = _TRANSITIONS.get(it["status"], {}).get(decision)
        if not nxt:
            raise ValueError("Cannot %s an item that is %s." % (decision, it["status"]))
        it["status"] = nxt
        it.setdefault("history", []).append({"at": _now(), "event": decision, "actor": "user", "note": note[:300]})
        _save(data_dir, d)
    hfcore.log(data_dir, "user", "application review: " + decision, "%s, %s" % (it["company"], it["role"]), "review-queue.json")
    if nxt == "submitted":
        _record_submitted(data_dir, it)
    return it


def _record_submitted(data_dir, it):
    import contextlib
    import io

    import tracker_cli
    argv = ["update", "--data", str(data_dir), "--company", it["company"], "--role", it["role"], "--actor", "user",
            "--status", "applied", "--date-applied", date.today().isoformat()]
    with contextlib.redirect_stdout(io.StringIO()):
        tracker_cli.main(argv)


def require_approved(data_dir, iid):
    """Gate for any step that would act outside Hireframe for this application."""
    it = get(data_dir, iid)
    if not it or it.get("status") != "approved":
        raise ApprovalRequired("Application %s has not been approved by you." % iid)
    return it
