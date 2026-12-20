#!/usr/bin/env python3
"""One notification path for Hireframe: event based, deduplicated, preference aware, private.

A daily run (scheduled or manual) calls `notify_run` once, when it ends. At most one
notification is produced per run and kind, chosen by priority:

  failure > action required > daily summary (which carries the new-match count)

Delivery:
  * The desktop app polls `pending` and shows each event with its native notification
    (tauri-plugin-notification, attributed to Hireframe). It marks the event delivered.
  * When the app is not running, only what really needs you (failure, action required) is
    shown by the operating system as a banner. Never a dialog. The user can widen or switch
    this off with the `background_banners` preference.
  * Everything else waits in the outbox and is shown when the app is next opened.

Nothing here can break a run: every public function swallows its own errors.
Text carries counts only. Company names, roles, CV and form content never appear.

Stdlib only.
"""
import json
import os
import shutil
import subprocess
import sys
import time
from datetime import datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hfcore  # noqa: E402

PREFS_FILE = "notification-prefs.json"
OUTBOX_FILE = "notifications.json"
HEARTBEAT_FILE = ".notifier-heartbeat"
APP_ACTIVE_SECONDS = 90          # the app polls every 30 s while open
PENDING_MAX_AGE_HOURS = 24       # an unseen event older than this is dropped
OUTBOX_KEEP = 60

DEFAULT_PREFS = {
    "enabled": True,
    "run_completed": True,
    "new_opportunity": True,
    "failure": True,
    "action_required": True,
    "background_banners": "important",   # important (failure, action required) | all | off
}
BANNER_CHOICES = ("important", "all", "off")
_BOOLS = ("enabled", "run_completed", "new_opportunity", "failure", "action_required")
_IMPORTANT = ("failure", "action_required")


# ------------------------------------------------------------------ preferences
def load_prefs(data_dir):
    prefs = dict(DEFAULT_PREFS)
    try:
        raw = json.loads((Path(data_dir) / PREFS_FILE).read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            for k in _BOOLS:
                if isinstance(raw.get(k), bool):
                    prefs[k] = raw[k]
            if raw.get("background_banners") in BANNER_CHOICES:
                prefs["background_banners"] = raw["background_banners"]
    except (OSError, ValueError):
        pass
    return prefs


def save_prefs(data_dir, payload):
    """Merge known keys into the saved preferences. Unknown keys and wrong types are ignored."""
    data_dir = Path(data_dir)
    prefs = load_prefs(data_dir)
    for k in _BOOLS:
        if isinstance(payload.get(k), bool):
            prefs[k] = payload[k]
    if payload.get("background_banners") in BANNER_CHOICES:
        prefs["background_banners"] = payload["background_banners"]
    path = data_dir / PREFS_FILE
    with hfcore.locked_file(path):
        hfcore.write_text_atomic(path, json.dumps(prefs, indent=2) + "\n")
    return prefs


# ------------------------------------------------------------------ outbox
def _outbox_path(data_dir):
    return Path(data_dir) / OUTBOX_FILE


def _read_outbox(data_dir):
    try:
        raw = json.loads(_outbox_path(data_dir).read_text(encoding="utf-8"))
        return raw if isinstance(raw, list) else []
    except (OSError, ValueError):
        return []


def _now():
    return datetime.now().isoformat(timespec="seconds")


def _mutate(data_dir, fn):
    path = _outbox_path(data_dir)
    with hfcore.locked_file(path):
        items = _read_outbox(data_dir)
        out = fn(items)
        items = (out if out is not None else items)[-OUTBOX_KEEP:]
        hfcore.write_text_atomic(path, json.dumps(items, indent=1) + "\n")
        return items


def touch_heartbeat(data_dir):
    """The desktop app is open and polling. Called by the server on each poll."""
    try:
        p = Path(data_dir) / HEARTBEAT_FILE
        p.write_text(str(int(time.time())), encoding="utf-8")
    except OSError:
        pass


def app_active(data_dir):
    try:
        return time.time() - (Path(data_dir) / HEARTBEAT_FILE).stat().st_mtime < APP_ACTIVE_SECONDS
    except OSError:
        return False


def pending(data_dir):
    """Events the app still has to show: not delivered, not too old."""
    cutoff = datetime.now() - timedelta(hours=PENDING_MAX_AGE_HOURS)
    out = []
    for e in _read_outbox(data_dir):
        if e.get("status") != "pending":
            continue
        try:
            if datetime.fromisoformat(e.get("created")) < cutoff:
                continue
        except (TypeError, ValueError):
            continue
        out.append({k: e.get(k) for k in ("id", "kind", "title", "body", "created")})
    return out


def acknowledge(data_dir, event_id, delivered=True, error=""):
    def _m(items):
        for e in items:
            if e.get("id") == event_id and e.get("status") == "pending":
                e["status"] = "delivered" if delivered else "failed"
                e["channel"] = "app"
                e["resolved"] = _now()
                if error:
                    e["error"] = str(error)[:160]
        return items
    _mutate(data_dir, _m)


# ------------------------------------------------------------------ composing
def _plural(n, one, many):
    return "%d %s" % (n, one if n == 1 else many)


def compose(run_obj):
    """Return {kind: (title, body)} for what happened in this run. Counts only; no names."""
    arts = run_obj.get("artifacts") or {}
    out = {}
    if run_obj.get("outcome") == "failed" or run_obj.get("status") == "failed":
        stage = next((n for n, s in (run_obj.get("stages") or {}).items() if s.get("status") == "failed"), "")
        where = " at the %s step" % stage.replace("_", " ") if stage else ""
        out["failure"] = ("Hireframe: daily run failed",
                          "The run stopped%s. See the engine panel on Today, or the latest run in logs/." % where)
        return out
    forms = arts.get("prepared_forms") or []
    stuck = sum(1 for f in forms if f.get("stage") == "needs_login")
    if stuck:
        out["action_required"] = ("Hireframe: action needed",
                                  "%s need%s you to sign in or pass a check. Open Hireframe to continue."
                                  % (_plural(stuck, "application page", "application pages"), "s" if stuck == 1 else ""))
    qualified = len(arts.get("qualified_jobs") or [])
    added = arts.get("tracker_added")
    new = min(qualified, added) if isinstance(added, int) else 0
    cvs = sum(1 for c in (arts.get("generated_cvs") or []) if c.get("ok"))
    ready = sum(1 for f in forms if f.get("status") == "ready_for_user_review")
    if new:
        out["new_opportunity"] = ("Hireframe: new opportunities",
                                  "%s match your criteria. Open Hireframe to review." % _plural(new, "new opportunity", "new opportunities"))
    parts = ["%s match your criteria" % _plural(new, "new opportunity", "new opportunities")] if new else []
    if cvs:
        parts.append(_plural(cvs, "CV", "CVs"))
    if ready:
        parts.append("%s ready for review" % _plural(ready, "application", "applications"))
    out["run_completed"] = ("Hireframe: daily search finished",
                            ("Today: " + ", ".join(parts) + ".") if parts else "No new matches today.")
    return out


def choose(events, prefs):
    """One event per run: the most important one the person asked to hear about."""
    if not prefs.get("enabled"):
        return None
    if "failure" in events:
        return "failure" if prefs.get("failure") else None
    if "action_required" in events and prefs.get("action_required"):
        return "action_required"
    if prefs.get("run_completed") and "run_completed" in events:
        return "run_completed"
    if prefs.get("new_opportunity") and "new_opportunity" in events:
        return "new_opportunity"
    return None


# ------------------------------------------------------------------ delivery
def _applescript_quote(s):
    return str(s).replace("\\", "\\\\").replace('"', '\\"').replace("\n", " ")


def system_banner(title, body):
    """A passive operating system banner. Never a dialog. Returns True when the OS accepted it."""
    if os.environ.get("HIREFRAME_NO_SYSTEM_BANNER"):
        return False
    try:
        if sys.platform == "darwin":
            r = subprocess.run(["osascript", "-e", 'display notification "%s" with title "%s"' % (_applescript_quote(body), _applescript_quote(title))],
                               timeout=10, capture_output=True)
            return r.returncode == 0
        if sys.platform.startswith("linux") and shutil.which("notify-send"):
            return subprocess.run(["notify-send", "--urgency=low", title, body], timeout=10, capture_output=True).returncode == 0
    except (OSError, subprocess.SubprocessError):
        pass
    return False


def _banner_allowed(prefs, kind):
    mode = prefs.get("background_banners")
    return mode == "all" or (mode == "important" and kind in _IMPORTANT)


def _record(data_dir, kind, event_id, title, body, run_id, prefs, banner):
    """Store the event once and decide who delivers it. Returns the stored entry, or None for a duplicate."""
    entry = {"id": event_id, "kind": kind, "run_id": run_id, "title": title, "body": body, "created": _now(), "status": "pending"}
    box = {"dup": False}

    def _m(items):
        if any(e.get("id") == event_id for e in items):
            box["dup"] = True
            return items
        items.append(entry)
        return items
    _mutate(data_dir, _m)
    if box["dup"]:
        return None
    if not app_active(data_dir) and _banner_allowed(prefs, kind):
        ok = banner(title, body)
        entry_state = "delivered" if ok else "failed"

        def _r(items):
            for e in items:
                if e.get("id") == event_id:
                    e["status"] = entry_state
                    e["channel"] = "system"
                    e["resolved"] = _now()
            return items
        _mutate(data_dir, _r)
        entry["status"], entry["channel"] = entry_state, "system"
    return entry


def notify_run(data_dir, run_obj, banner=None):
    """Called once when a daily run ends. Returns the event kind that was sent, or "" when none."""
    try:
        data_dir = Path(data_dir)
        prefs = load_prefs(data_dir)
        kind = choose(compose(run_obj), prefs)
        if not kind:
            return ""
        title, body = compose(run_obj)[kind]
        entry = _record(data_dir, kind, "%s:%s" % (run_obj.get("id") or "run", kind), title, body, run_obj.get("id"), prefs, banner or system_banner)
        if entry is None:
            return ""
        hfcore.log(data_dir, "notifier", "notification %s" % entry["status"], "%s (%s)" % (kind, entry.get("channel") or "app queue"))
        return kind
    except Exception as e:  # noqa: BLE001 - a notification problem must never fail a run
        try:
            hfcore.log(Path(data_dir), "notifier", "notification skipped", "%s: %s" % (type(e).__name__, str(e)[:120]))
        except Exception:  # noqa: BLE001
            pass
        return ""


def notify_simple(data_dir, event_id, kind, title, body, banner=None):
    """For the older non-engine commands (reminders, legacy daily). Same preferences, same dedupe,
    and at most one notification of this kind per day across every component (a leftover legacy
    schedule plus the engine must not both announce the same morning)."""
    try:
        data_dir = Path(data_dir)
        prefs = load_prefs(data_dir)
        if not prefs.get("enabled") or not prefs.get(kind, False):
            return False
        today = datetime.now().date().isoformat()
        if any(e.get("kind") == kind and str(e.get("created", ""))[:10] == today for e in _read_outbox(data_dir)):
            return False
        return _record(data_dir, kind, event_id, title, body, event_id, prefs, banner or system_banner) is not None
    except Exception:  # noqa: BLE001
        return False
