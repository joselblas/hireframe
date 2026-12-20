#!/usr/bin/env python3
"""Persistent in-app routine scheduler for Hireframe.
Standard library only, Python 3.8+.

Executes explicitly enabled routines within configured permissions while the
Hireframe app/server is running. Prevents overlaps and duplicate runs,
tracks execution history, and supports safe retries of failed steps.
Never submits applications or runs unattended routines unless explicitly enabled.
"""
import json
import os
import tempfile
import threading
import time
import uuid
from datetime import datetime, timedelta
from pathlib import Path

import automation
import daily_engine
import hfcore
import hireframe
import recipes
import task_store

SCHEMA_VERSION = 1
MAX_HISTORY = 50
VALID_SCHEDULES = ("daily", "weekdays", "weekly", "manual")

_ACTIVE_LOCK = threading.Lock()
_ACTIVE_RUNS = set()  # (resolved_data_dir, routine_id)


def _now_dt(now=None):
    return now if isinstance(now, datetime) else datetime.now()


def _fmt_dt(dt):
    return dt.strftime("%Y-%m-%d %H:%M:%S")


def _sched_path(data_dir):
    return Path(data_dir) / "scheduler.json"


def _atomic_write(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    fd, tmp = tempfile.mkstemp(prefix=".hf-sched-", suffix=".tmp", dir=str(path.parent))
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


def _parse_hhmm(time_str):
    parts = str(time_str or "08:30").strip().split(":")
    try:
        h = max(0, min(23, int(parts[0])))
        m = max(0, min(59, int(parts[1]))) if len(parts) > 1 else 0
    except (ValueError, IndexError):
        h, m = 8, 30
    return h, m


def compute_next_run(schedule, time_str, now=None):
    sched = (schedule or "daily").lower()
    if sched == "manual":
        return ""
    cur = _now_dt(now)
    h, m = _parse_hhmm(time_str)
    cand = cur.replace(hour=h, minute=m, second=0, microsecond=0)
    if sched == "daily":
        if cand <= cur:
            cand += timedelta(days=1)
        return _fmt_dt(cand)
    if sched == "weekdays":
        if cand <= cur:
            cand += timedelta(days=1)
        while cand.weekday() >= 5:
            cand += timedelta(days=1)
        return _fmt_dt(cand)
    if sched == "weekly":
        # Monday = 0
        days_ahead = (0 - cand.weekday()) % 7
        cand = cand + timedelta(days=days_ahead)
        if cand <= cur:
            cand += timedelta(days=7)
        return _fmt_dt(cand)
    return ""


def _default_routines(now=None):
    return [
        {
            "id": "autonomous-daily",
            "name": {"en": "Autonomous daily workflow", "es": "Flujo diario autónomo"},
            "description": {
                "en": "Run the full 7-stage daily workflow (preflight, discover, verify, fit, CV generation, form prep, report).",
                "es": "Ejecuta el flujo diario de 7 etapas (verificación, búsqueda, filtros, encaje, CV, formularios e informe).",
            },
            "enabled": False,
            "schedule": "daily",
            "time": "08:00",
            "steps": ["autonomous_daily"],
            "allow_cli_agents": False,
            "allow_browser": True,
            "next_run_at": "",
            "last_run_at": "",
            "last_status": "never",
            "last_error": "",
        },
        {
            "id": "daily-discovery",
            "name": {"en": "Daily discovery", "es": "Búsqueda diaria"},
            "description": {
                "en": "Scan configured job feeds, apply gates, score listings, and update today.json.",
                "es": "Explora fuentes configuradas, aplica filtros, puntúa ofertas y actualiza today.json.",
            },
            "enabled": False,
            "schedule": "daily",
            "time": "08:30",
            "steps": ["daily_scout"],
            "allow_cli_agents": False,
            "allow_browser": False,
            "next_run_at": "",
            "last_run_at": "",
            "last_status": "never",
            "last_error": "",
        },
        {
            "id": "daily-prep",
            "name": {"en": "Daily discovery & draft prep", "es": "Búsqueda y preparación de borradores"},
            "description": {
                "en": "Discover roles and prepare CV drafts for top matches (always pauses before Submit).",
                "es": "Descubre ofertas y prepara borradores de CV para las mejores (siempre pausa antes de enviar).",
            },
            "enabled": False,
            "schedule": "daily",
            "time": "09:00",
            "steps": ["daily_scout", "prepare_top_drafts"],
            "allow_cli_agents": False,
            "allow_browser": True,
            "next_run_at": "",
            "last_run_at": "",
            "last_status": "never",
            "last_error": "",
        },
        {
            "id": "weekly-review",
            "name": {"en": "Weekly pipeline review", "es": "Repaso semanal del embudo"},
            "description": {
                "en": "Compute funnel metrics and bottleneck insights deterministically.",
                "es": "Calcula métricas del embudo y cuellos de botella de forma determinista.",
            },
            "enabled": False,
            "schedule": "weekly",
            "time": "09:30",
            "steps": ["review_pipeline", "analyze_bottlenecks"],
            "allow_cli_agents": False,
            "allow_browser": False,
            "next_run_at": "",
            "last_run_at": "",
            "last_status": "never",
            "last_error": "",
        },
    ]


def _read_unlocked(path, now=None):
    if not path.exists():
        return {"version": SCHEMA_VERSION, "routines": _default_routines(now=now), "history": []}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("routines"), list):
            return {
                "version": int(data.get("version") or SCHEMA_VERSION),
                "routines": list(data["routines"]),
                "history": list(data.get("history") or []),
            }
    except (OSError, ValueError):
        pass
    return {"version": SCHEMA_VERSION, "routines": _default_routines(now=now), "history": []}


def load_scheduler(data_dir):
    p = _sched_path(data_dir)
    with hfcore.locked_file(p):
        data = _read_unlocked(p)
        if not p.exists():
            _atomic_write(p, data)
    return data


def save_routine(data_dir, payload):
    if not isinstance(payload, dict) or not payload.get("id"):
        raise ValueError("Routine 'id' is required.")
    rid = str(payload["id"]).strip()
    p = _sched_path(data_dir)
    with hfcore.locked_file(p):
        data = _read_unlocked(p)
        r = next((x for x in data["routines"] if x.get("id") == rid), None)
        if not r:
            raise LookupError("Unknown routine: %s" % rid)
        if "enabled" in payload:
            r["enabled"] = bool(payload["enabled"])
        if payload.get("schedule") in VALID_SCHEDULES:
            r["schedule"] = payload["schedule"]
        if payload.get("time"):
            h, m = _parse_hhmm(payload["time"])
            r["time"] = "%02d:%02d" % (h, m)
        if "allow_cli_agents" in payload:
            r["allow_cli_agents"] = bool(payload["allow_cli_agents"])
        if "allow_browser" in payload:
            r["allow_browser"] = bool(payload["allow_browser"])
        if r.get("enabled") and r.get("schedule") != "manual":
            r["next_run_at"] = compute_next_run(r["schedule"], r["time"])
        else:
            r["next_run_at"] = ""
        _atomic_write(p, data)
    hfcore.log(data_dir, "scheduler", "routine updated", "%s enabled=%s schedule=%s %s" % (rid, r["enabled"], r["schedule"], r["time"]), "scheduler.json")
    return dict(r)


def _execute_step(data_dir, routine, step, trigger, auto):
    perms = auto.get("permissions") or {}
    if step in ("daily_scout", "prepare_top_drafts") and routine.get("id") != "autonomous-daily":
        # One daily workflow: when the canonical engine routine is on, the older
        # discovery steps must not run a second, competing search.
        eng = next((x for x in load_scheduler(data_dir)["routines"] if x.get("id") == "autonomous-daily"), None)
        if eng and eng.get("enabled"):
            return {"step": step, "status": "skipped", "error": "superseded by the autonomous-daily routine"}
    if step == "autonomous_daily":
        opts = {"prepare_forms": bool(routine.get("allow_browser"))}
        try:
            # Same canonical engine as `hireframe daily --engine`. Unattended triggers go through
            # run_scheduled so the in-app timer and the OS scheduler can never double-run a day.
            res = daily_engine.run_scheduled(data_dir, options=opts) if trigger == "scheduled" else daily_engine.run_daily(data_dir, trigger=trigger, options=opts)
        except daily_engine.EngineBusy as e:
            return {"step": step, "status": "skipped", "error": str(e)}
        if res.get("status") in ("skipped", "deferred"):
            return {"step": step, "status": "skipped", "error": res.get("reason") or res["status"], "run_id": res.get("run_id", "")}
        if res.get("status") != "completed":
            return {"step": step, "status": "error", "error": res.get("error") or res.get("status"), "run_id": res.get("id")}
        return {"step": step, "status": "completed", "run_id": res.get("id"), "outcome": res.get("outcome"),
                "summary": res["stages"]["record_and_notify"].get("summary", "")}

    if step == "daily_scout":
        perm = perms.get("search_jobs", "ask")
        if perm == "disabled":
            return {"step": step, "status": "skipped", "error": "search_jobs permission is disabled"}
        if trigger == "scheduled" and perm != "automatic":
            return {"step": step, "status": "skipped_needs_approval", "error": "search_jobs requires 'automatic' permission for scheduled runs"}
        task = automation.TASKS.start_task(data_dir, "daily_scout", params={"routine_id": routine["id"]}, trigger_source=trigger)
        return {"step": step, "status": "started", "task_id": task["id"]}

    if step == "prepare_top_drafts":
        perm = perms.get("generate_cv_drafts", "ask")
        if perm == "disabled":
            return {"step": step, "status": "skipped", "error": "generate_cv_drafts permission is disabled"}
        if trigger == "scheduled" and perm != "automatic":
            return {"step": step, "status": "skipped_needs_approval", "error": "generate_cv_drafts requires 'automatic' permission for scheduled runs"}
        tp = Path(data_dir) / "today.json"
        if not tp.exists():
            return {"step": step, "status": "skipped", "error": "today.json not found"}
        try:
            today_obj = json.loads(tp.read_text(encoding="utf-8")) or {}
        except (OSError, ValueError):
            return {"step": step, "status": "error", "error": "today.json unreadable"}
        top = list(today_obj.get("top") or [])
        cons = auto.get("constraints") or {}
        min_score = float(cons.get("min_score_threshold") or 3.5)
        max_apps = int(cons.get("max_daily_applications") or 5)

        existing_tasks = task_store.load_tasks(data_dir).get("tasks") or []
        active_or_pending_keys = {
            t.get("target_key")
            for t in existing_tasks
            if t.get("workflow") == "prepare_application"
            and t.get("status") in ("queued", "running", "paused_for_approval", "completed")
        }

        started_ids = []
        skipped_dups = 0
        for item in top:
            if len(started_ids) >= max_apps:
                break
            try:
                sc = float(item.get("score") or 0)
            except (TypeError, ValueError):
                sc = 0.0
            if sc < min_score:
                continue
            params = {
                "company": item.get("company") or "",
                "role": item.get("role") or "",
                "url": item.get("url") or "",
                "text": item.get("match") or "",
            }
            tkey = task_store.make_target_key("prepare_application", params)
            if tkey in active_or_pending_keys:
                skipped_dups += 1
                continue
            try:
                task = automation.TASKS.start_task(data_dir, "prepare_application", params=params, trigger_source=trigger)
                started_ids.append(task["id"])
                active_or_pending_keys.add(tkey)
            except RuntimeError:
                skipped_dups += 1
        return {"step": step, "status": "started" if started_ids else "completed", "task_ids": started_ids, "skipped_duplicates": skipped_dups}

    if step in ("review_pipeline", "analyze_bottlenecks"):
        res = recipes.run_recipe(data_dir, step)
        if not res.get("ok"):
            return {"step": step, "status": "error", "error": res.get("error") or "Recipe failed"}
        return {"step": step, "status": "completed", "summary": res.get("summary") or ""}

    return {"step": step, "status": "error", "error": "Unknown routine step: %s" % step}


def _append_history(data_dir, routine_id, entry, next_run_at=None):
    p = _sched_path(data_dir)
    with hfcore.locked_file(p):
        data = _read_unlocked(p)
        r = next((x for x in data["routines"] if x.get("id") == routine_id), None)
        if r:
            r["last_run_at"] = entry.get("completed_at") or entry.get("started_at") or ""
            r["last_status"] = entry.get("status") or ""
            r["last_error"] = entry.get("error") or ""
            if next_run_at is not None:
                r["next_run_at"] = next_run_at
        data["history"].insert(0, entry)
        data["history"] = data["history"][:MAX_HISTORY]
        _atomic_write(p, data)


def run_routine(data_dir, routine_id, trigger="user", now=None, only_steps=None):
    data_dir = Path(data_dir)
    cur_dt = _now_dt(now)
    key = (str(data_dir.resolve()), str(routine_id))
    data = load_scheduler(data_dir)
    routine = next((x for x in data["routines"] if x.get("id") == routine_id), None)
    if not routine:
        raise LookupError("Unknown routine: %s" % routine_id)

    idem_key = "%s:%s" % (routine_id, cur_dt.strftime("%Y-%m-%d"))
    next_run = compute_next_run(routine.get("schedule"), routine.get("time"), now=cur_dt) if routine.get("enabled") else ""

    with _ACTIVE_LOCK:
        if key in _ACTIVE_RUNS:
            entry = {
                "id": "run-" + uuid.uuid4().hex[:10],
                "routine_id": routine_id,
                "trigger": trigger,
                "started_at": _fmt_dt(cur_dt),
                "completed_at": _fmt_dt(cur_dt),
                "status": "skipped_overlap",
                "steps": [],
                "error": "Routine is already running.",
                "idempotency_key": idem_key,
            }
            _append_history(data_dir, routine_id, entry)
            return entry
        _ACTIVE_RUNS.add(key)

    try:
        if trigger == "scheduled":
            already_ran = any(
                h.get("idempotency_key") == idem_key and h.get("status") in ("completed", "started", "partial")
                for h in data.get("history") or []
            )
            if already_ran:
                entry = {
                    "id": "run-" + uuid.uuid4().hex[:10],
                    "routine_id": routine_id,
                    "trigger": trigger,
                    "started_at": _fmt_dt(cur_dt),
                    "completed_at": _fmt_dt(cur_dt),
                    "status": "skipped_duplicate",
                    "steps": [],
                    "error": "Already executed today.",
                    "idempotency_key": idem_key,
                }
                _append_history(data_dir, routine_id, entry, next_run_at=next_run)
                return entry

        auto = automation.load_automation(data_dir)
        if auto.get("paused"):
            entry = {
                "id": "run-" + uuid.uuid4().hex[:10],
                "routine_id": routine_id,
                "trigger": trigger,
                "started_at": _fmt_dt(cur_dt),
                "completed_at": _fmt_dt(cur_dt),
                "status": "skipped_paused",
                "steps": [],
                "error": "All agents are paused in Automation settings.",
                "idempotency_key": idem_key,
            }
            _append_history(data_dir, routine_id, entry, next_run_at=next_run)
            return entry

        steps_to_run = list(only_steps) if only_steps else list(routine.get("steps") or [])
        step_results = []
        any_err = False
        any_ok = False
        any_attn = False
        for st_name in steps_to_run:
            try:
                sr = _execute_step(data_dir, routine, st_name, trigger, auto)
            except Exception as e:
                sr = {"step": st_name, "status": "error", "error": str(e)[:240]}
            step_results.append(sr)
            if sr["status"] in ("completed", "started"):
                any_ok = True
            elif sr["status"] == "skipped_needs_approval":
                any_attn = True
            elif sr["status"] == "error":
                any_err = True

        if any_err and any_ok:
            overall = "partial"
        elif any_err:
            overall = "error"
        elif any_attn and not any_ok:
            overall = "skipped_needs_approval"
        elif any_ok:
            overall = "completed"
        else:
            overall = "skipped"

        errs = [s.get("error") for s in step_results if s.get("error")]
        entry = {
            "id": "run-" + uuid.uuid4().hex[:10],
            "routine_id": routine_id,
            "trigger": trigger,
            "started_at": _fmt_dt(cur_dt),
            "completed_at": _fmt_dt(_now_dt()),
            "status": overall,
            "steps": step_results,
            "error": "; ".join(errs)[:300],
            "idempotency_key": idem_key,
        }
        _append_history(data_dir, routine_id, entry, next_run_at=next_run)
        hfcore.log(data_dir, "scheduler", "routine %s" % overall, "%s (%s)" % (routine_id, trigger), "scheduler.json")
        return entry
    finally:
        with _ACTIVE_LOCK:
            _ACTIVE_RUNS.discard(key)


def retry_run(data_dir, run_id):
    data = load_scheduler(data_dir)
    hist = next((h for h in data.get("history") or [] if h.get("id") == run_id), None)
    if not hist:
        raise LookupError("Scheduler run not found: %s" % run_id)
    failed_steps = [s.get("step") for s in (hist.get("steps") or []) if s.get("status") == "error"]
    if not failed_steps:
        failed_steps = None
    return run_routine(data_dir, hist.get("routine_id"), trigger="user", only_steps=failed_steps)


def tick(data_dir, now=None):
    cur = _now_dt(now)
    cur_str = _fmt_dt(cur)
    data = load_scheduler(data_dir)
    ran = []
    for r in data.get("routines") or []:
        if not r.get("enabled"):
            continue
        nxt = r.get("next_run_at") or ""
        if nxt and nxt <= cur_str:
            ran.append(run_routine(data_dir, r["id"], trigger="scheduled", now=cur))
    return ran


class SchedulerDaemon:
    """In-app background tick thread while Hireframe server is running."""

    def __init__(self):
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread = None
        self._data_dir = None

    def is_running(self):
        with self._lock:
            return bool(self._thread and self._thread.is_alive() and not self._stop.is_set())

    def start(self, data_dir, interval_s=30.0):
        with self._lock:
            if self._thread and self._thread.is_alive():
                return
            self._data_dir = Path(data_dir)
            self._stop.clear()

            def _loop():
                while not self._stop.wait(interval_s):
                    try:
                        tick(self._data_dir)
                    except Exception:
                        pass

            self._thread = threading.Thread(target=_loop, daemon=True)
            self._thread.start()

    def stop(self):
        with self._lock:
            self._stop.set()


DAEMON = SchedulerDaemon()


def get_status(data_dir):
    data = load_scheduler(data_dir)
    auto = automation.load_automation(data_dir)
    return {
        "in_app_scheduler": "running" if DAEMON.is_running() else "stopped",
        "timezone": time.tzname[0] if time.tzname else "UTC",
        "in_app_note": (
            "Runs enabled routines automatically while Hireframe is open. "
            "When Hireframe is closed, unattended runs require the OS scheduler."
        ),
        "os_scheduler": hireframe.schedule_status(data_dir),
        "paused": bool(auto.get("paused", False)),
        "routines": data.get("routines") or [],
        "history": (data.get("history") or [])[:40],
    }
