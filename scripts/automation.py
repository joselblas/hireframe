#!/usr/bin/env python3
"""Automation levels, granular permissions, and task orchestration.
Standard library only, Python 3.8+.

Non-negotiable approval rules:
The following actions are ALWAYS 'explicit_approval' regardless of automation level:
  submit_application, send_message, create_account, enter_password,
  make_payment, accept_legal_declarations, submit_unverified_info
"""
import hashlib
import json
import os
import tempfile
import threading
import time
import uuid
from datetime import datetime
from pathlib import Path

import cache_store
import cli_agent_runner
import context_engine
import cv_factcheck
import hfcore
import llm
import profile_store
import providers
import router
import scout_feeds
import task_store
import usage

AUTOMATION_LEVELS = {
    1: {"id": "manual", "name": "Manual", "description": "You control the entire process. Local deterministic tools only; AI execution is disabled."},
    2: {"id": "assisted", "name": "AI Assisted", "description": "AI helps with individual tasks on demand: job analysis, CV tailoring, and answer drafts."},
    3: {"id": "agentic", "name": "Agentic", "description": "Agents run multi-step workflows and prepare application drafts, pausing at missing info or approval checkpoints."},
    4: {"id": "maximum", "name": "Maximum automation", "description": "Maximum AI capability within your privacy and budget constraints: quality-first routing, complex escalation, and scheduled discovery."},
}

LEVEL_POLICIES = {
    1: {
        "allow_ai": False,
        "allow_cli": False,
        "routing_override": None,
        "escalate_complex": False,
        "context_enrichment": False,
        "auto_prepare": False,
        "scheduled_discovery": False,
    },
    2: {
        "allow_ai": True,
        "allow_cli": True,
        "routing_override": None,
        "escalate_complex": False,
        "context_enrichment": True,
        "auto_prepare": False,
        "scheduled_discovery": False,
    },
    3: {
        "allow_ai": True,
        "allow_cli": True,
        "routing_override": None,
        "escalate_complex": False,
        "context_enrichment": True,
        "auto_prepare": True,
        "scheduled_discovery": False,
    },
    4: {
        "allow_ai": True,
        "allow_cli": True,
        "routing_override": "quality_first",
        "escalate_complex": True,
        "context_enrichment": True,
        "auto_prepare": True,
        "scheduled_discovery": True,
    },
}


def get_level_policy(auto):
    lvl = int((auto or {}).get("level") or 2)
    pol = dict(LEVEL_POLICIES.get(lvl, LEVEL_POLICIES[2]))
    pol["level"] = lvl if lvl in LEVEL_POLICIES else 2
    return pol

CONFIGURABLE_ACTIONS = (
    "search_jobs",
    "analyze_jobs",
    "score_opportunities",
    "research_companies",
    "generate_cv_drafts",
    "prepare_cover_letters",
    "draft_answers",
    "fill_application_forms",
    "save_application_draft",
    "scheduled_discovery",
)

LOCKED_APPROVAL_ACTIONS = (
    "submit_application",
    "send_message",
    "create_account",
    "enter_password",
    "make_payment",
    "accept_legal_declarations",
    "submit_unverified_info",
)

DEFAULT_PERMISSIONS_BY_LEVEL = {
    1: {a: "ask" for a in CONFIGURABLE_ACTIONS},
    2: {
        "search_jobs": "ask",
        "analyze_jobs": "ask",
        "score_opportunities": "ask",
        "research_companies": "ask",
        "generate_cv_drafts": "ask",
        "prepare_cover_letters": "ask",
        "draft_answers": "ask",
        "fill_application_forms": "disabled",
        "save_application_draft": "ask",
        "scheduled_discovery": "disabled",
    },
    3: {
        "search_jobs": "automatic",
        "analyze_jobs": "automatic",
        "score_opportunities": "automatic",
        "research_companies": "automatic",
        "generate_cv_drafts": "automatic",
        "prepare_cover_letters": "automatic",
        "draft_answers": "automatic",
        "fill_application_forms": "ask",
        "save_application_draft": "automatic",
        "scheduled_discovery": "ask",
    },
    4: {a: "automatic" for a in CONFIGURABLE_ACTIONS},
}


def _write_atomic(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".hf-auto-", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _default_automation():
    perms = dict(DEFAULT_PERMISSIONS_BY_LEVEL[2])
    for a in LOCKED_APPROVAL_ACTIONS:
        perms[a] = "explicit_approval"
    return {
        "level": 2,
        "paused": False,
        "cli_agent_execution_enabled": False,
        "scheduled_cli_agent_execution_enabled": False,
        "permissions": perms,
        "constraints": {
            "search_frequency": "daily",
            "daily_time": "08:30",
            "min_score_threshold": 3.5,
            "max_daily_applications": 5,
        },
    }


def load_automation(data_dir):
    p = Path(data_dir) / "automation.json"
    base = _default_automation()
    base["explicitly_configured"] = p.exists()
    ws_daily_time = None
    if p.exists():
        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
            if isinstance(raw, dict):
                lvl = int(raw.get("level", base["level"]))
                base["level"] = lvl if lvl in AUTOMATION_LEVELS else 2
                base["paused"] = bool(raw.get("paused", False))
                base["cli_agent_execution_enabled"] = bool(raw.get("cli_agent_execution_enabled", False))
                base["scheduled_cli_agent_execution_enabled"] = bool(raw.get("scheduled_cli_agent_execution_enabled", False))
                if isinstance(raw.get("permissions"), dict):
                    for k in CONFIGURABLE_ACTIONS:
                        v = raw["permissions"].get(k)
                        if v in ("automatic", "ask", "disabled"):
                            base["permissions"][k] = v
                if isinstance(raw.get("constraints"), dict):
                    base["constraints"].update(raw["constraints"])
                    if raw["constraints"].get("daily_time"):
                        ws_daily_time = str(raw["constraints"]["daily_time"])[:5]
        except (OSError, ValueError, TypeError):
            pass
    cfg = hfcore.read_config()
    if ws_daily_time:
        base["schedule_time_source"] = "workspace"
        base["effective_daily_time"] = ws_daily_time
    elif cfg.get("DAILY_TIME"):
        base["schedule_time_source"] = "inherited_global"
        base["effective_daily_time"] = str(cfg["DAILY_TIME"])[:5]
        base["constraints"]["daily_time"] = base["effective_daily_time"]
    else:
        base["schedule_time_source"] = "default"
        base["effective_daily_time"] = "08:30"
    for a in LOCKED_APPROVAL_ACTIONS:
        base["permissions"][a] = "explicit_approval"
    base["level_policy"] = get_level_policy(base)
    return base


def save_automation(data_dir, payload):
    ap = Path(data_dir) / "automation.json"
    with hfcore.locked_file(ap):
        existing_ws_daily_time = None
        if ap.exists():
            try:
                raw_disk = json.loads(ap.read_text(encoding="utf-8"))
                if isinstance(raw_disk, dict) and isinstance(raw_disk.get("constraints"), dict):
                    if raw_disk["constraints"].get("daily_time"):
                        existing_ws_daily_time = str(raw_disk["constraints"]["daily_time"])[:5]
            except (OSError, ValueError, TypeError):
                pass

        cur = load_automation(data_dir)
        if "level" in payload:
            try:
                lvl = int(payload["level"])
                if lvl in AUTOMATION_LEVELS:
                    cur["level"] = lvl
                    if payload.get("apply_level_defaults"):
                        for k, v in DEFAULT_PERMISSIONS_BY_LEVEL[lvl].items():
                            cur["permissions"][k] = v
            except (TypeError, ValueError):
                pass
        if "paused" in payload:
            cur["paused"] = bool(payload["paused"])
        if "cli_agent_execution_enabled" in payload:
            cur["cli_agent_execution_enabled"] = bool(payload["cli_agent_execution_enabled"])
        if "scheduled_cli_agent_execution_enabled" in payload:
            cur["scheduled_cli_agent_execution_enabled"] = bool(payload["scheduled_cli_agent_execution_enabled"])
        if isinstance(payload.get("permissions"), dict):
            for k in CONFIGURABLE_ACTIONS:
                if k in payload["permissions"]:
                    v = payload["permissions"][k]
                    if v in ("automatic", "ask", "disabled"):
                        cur["permissions"][k] = v
        # Enforce non-negotiable approval rules regardless of input
        for a in LOCKED_APPROVAL_ACTIONS:
            cur["permissions"][a] = "explicit_approval"
        explicit_daily_time = None
        if isinstance(payload.get("constraints"), dict):
            c = payload["constraints"]
            if c.get("search_frequency") in ("daily", "weekdays", "manual"):
                cur["constraints"]["search_frequency"] = c["search_frequency"]
            if c.get("daily_time"):
                explicit_daily_time = str(c["daily_time"])[:5]
                cur["constraints"]["daily_time"] = explicit_daily_time
            if "min_score_threshold" in c:
                try:
                    cur["constraints"]["min_score_threshold"] = max(1.0, min(5.0, float(c["min_score_threshold"])))
                except (TypeError, ValueError):
                    pass
            if "max_daily_applications" in c:
                try:
                    cur["constraints"]["max_daily_applications"] = max(1, min(50, int(c["max_daily_applications"])))
                except (TypeError, ValueError):
                    pass

        to_persist = {k: v for k, v in cur.items() if k not in ("schedule_time_source", "effective_daily_time", "explicitly_configured", "level_policy")}
        to_persist["constraints"] = dict(cur["constraints"])
        if explicit_daily_time:
            to_persist["constraints"]["daily_time"] = explicit_daily_time
        elif existing_ws_daily_time:
            to_persist["constraints"]["daily_time"] = existing_ws_daily_time
        else:
            to_persist["constraints"].pop("daily_time", None)

        _write_atomic(ap, json.dumps(to_persist, indent=2) + "\n")
        hfcore.log(data_dir, "dashboard", "automation updated", "level=%d paused=%s" % (cur["level"], cur["paused"]), "automation.json")
        return load_automation(data_dir)


def _slug(s):
    import re
    return re.sub(r"[^a-z0-9]+", "-", (s or "").lower()).strip("-") or "job"


class TaskManager:
    """Thread-safe persistent background task runner for hireframe workflows."""

    def __init__(self):
        self._lock = threading.Lock()
        self._tasks = {}
        self._cancels = {}
        self._data_dirs = {}
        self._boot_id = "boot-" + uuid.uuid4().hex[:10]
        self._reconciled = set()

    def _ensure_reconciled(self, data_dir):
        if not data_dir:
            return
        key = str(Path(data_dir).resolve())
        with self._lock:
            if key in self._reconciled:
                return
            self._reconciled.add(key)
        try:
            task_store.reconcile_boot(data_dir, self._boot_id)
        except task_store.TaskStoreError:
            pass

    def list_tasks(self, data_dir=None):
        if data_dir is not None:
            self._ensure_reconciled(data_dir)
            res = task_store.load_tasks(data_dir)
            if not res["corrupted"]:
                return res["tasks"][:50]
        with self._lock:
            return sorted(self._tasks.values(), key=lambda t: t["started_at"], reverse=True)[:50]

    def get_task(self, data_dir, task_id):
        self._ensure_reconciled(data_dir)
        return task_store.get_task(data_dir, task_id)

    def active_count(self):
        with self._lock:
            return sum(1 for t in self._tasks.values() if t["status"] == "running")

    def cancel_task(self, task_id, data_dir=None):
        with self._lock:
            ev = self._cancels.get(task_id)
            if ev:
                ev.set()
            dd = data_dir or self._data_dirs.get(task_id)
            t = self._tasks.get(task_id)
            if t and t["status"] == "running":
                t["status"] = "cancelled"
                t["completed_at"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
                if dd:
                    try:
                        task_store.update_task(dd, task_id, status="cancelled", completed_at=t["completed_at"], summary="Cancelled by user")
                    except task_store.TaskStoreError:
                        pass
                return True
        if dd:
            try:
                cur = task_store.get_task(dd, task_id)
                if cur and cur.get("status") in task_store.ACTIVE_STATUSES:
                    task_store.update_task(dd, task_id, status="cancelled", completed_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"), summary="Cancelled by user")
                    return True
            except task_store.TaskStoreError:
                pass
        return False

    def _update(self, task_id, data_dir=None, **kw):
        with self._lock:
            dd = data_dir or self._data_dirs.get(task_id)
            if task_id in self._tasks:
                self._tasks[task_id].update(kw)
        if dd:
            try:
                task_store.update_task(dd, task_id, **kw)
            except task_store.TaskStoreError:
                pass

    def start_task(self, data_dir, workflow, params=None, trigger_source=None, parent_task_id=""):
        data_dir = Path(data_dir)
        self._ensure_reconciled(data_dir)
        auto = load_automation(data_dir)
        if auto.get("paused"):
            raise RuntimeError("All agents are currently paused. Resume agents in Automation settings first.")
        tid = "task-" + uuid.uuid4().hex[:10]
        cancel_ev = threading.Event()
        rec = task_store.create_task(
            data_dir,
            tid,
            workflow,
            params=params or {},
            trigger_source=trigger_source,
            boot_id=self._boot_id,
            parent_task_id=parent_task_id,
        )
        with self._lock:
            self._tasks[tid] = dict(rec)
            self._cancels[tid] = cancel_ev
            self._data_dirs[tid] = data_dir

        t = threading.Thread(target=self._run, args=(tid, data_dir, workflow, params or {}, cancel_ev, trigger_source), daemon=True)
        t.start()
        return dict(rec)

    def resume_task(self, data_dir, task_id, trigger_source=None):
        data_dir = Path(data_dir)
        self._ensure_reconciled(data_dir)
        auto = load_automation(data_dir)
        if auto.get("paused"):
            raise task_store.TaskConflictError("All agents are currently paused. Resume agents in Automation settings first.")
        tid = "task-" + uuid.uuid4().hex[:10]
        cancel_ev = threading.Event()
        child, orig = task_store.create_retry_task(
            data_dir,
            task_id,
            tid,
            trigger_source=trigger_source,
            boot_id=self._boot_id,
        )
        with self._lock:
            self._tasks[tid] = dict(child)
            self._cancels[tid] = cancel_ev
            self._data_dirs[tid] = data_dir

        params = dict(orig.get("params") or {})
        if "text_preview" in params and "text" not in params:
            params["text"] = params["text_preview"]
        t = threading.Thread(target=self._run, args=(tid, data_dir, child["workflow"], params, cancel_ev, "user"), daemon=True)
        t.start()
        return dict(child)

    def _run(self, tid, data_dir, workflow, params, cancel_ev, trigger_source=None):
        t0 = time.monotonic()
        cfg = hfcore.settings(data_dir, hfcore.read_config())
        privacy = cfg.get("PRIVACY") or "local-only"
        auto = load_automation(data_dir)
        lvl = int(auto.get("level") or 2)
        lpol = get_level_policy(auto)
        wf_action = {
            "daily_scout": "search_jobs",
            "analyze_job": "analyze_jobs",
            "prepare_application": "generate_cv_drafts",
        }.get(workflow)
        perm_val = (auto.get("permissions") or {}).get(wf_action, "ask") if wf_action else "ask"
        allow_cli = bool(lpol["allow_cli"] and auto.get("cli_agent_execution_enabled", False))
        req_pid = str(params.get("provider_id") or "").strip()

        if req_pid == "deterministic":
            routed = {
                "mode": "deterministic",
                "provider": None,
                "reason": "Selected local deterministic rules (no AI call)",
                "policy": "deterministic",
                "escalated": False,
            }
        elif not lpol["allow_ai"]:
            if req_pid and req_pid != "auto":
                routed = {
                    "mode": "error",
                    "provider": None,
                    "reason": "Level 1 (Manual) disables AI providers. Switch to Level 2 (AI Assisted) or higher, or choose Local deterministic rules.",
                    "policy": "manual",
                    "escalated": False,
                }
            else:
                routed = {
                    "mode": "deterministic",
                    "provider": None,
                    "reason": "Level 1 (Manual): AI execution disabled by usage level",
                    "policy": "manual",
                    "escalated": False,
                }
        elif req_pid and req_pid != "auto":
            reg = providers.load_registry()
            req_prov = next((p for p in reg.get("providers", []) if p.get("id") == req_pid), None)
            if not req_prov or not req_prov.get("enabled", True):
                routed = {
                    "mode": "error",
                    "provider": req_prov,
                    "reason": "Requested provider '%s' is not configured or is disabled." % req_pid,
                    "policy": "user_selected",
                    "escalated": False,
                }
            elif req_prov.get("type") == "cli_agent":
                cli_trig_ok = (trigger_source == "user") or (
                    trigger_source == "scheduled" and bool(auto.get("scheduled_cli_agent_execution_enabled", False))
                )
                if not (allow_cli and cli_trig_ok):
                    routed = {
                        "mode": "error",
                        "provider": req_prov,
                        "reason": "CLI agent execution is disabled in Automation settings or by Usage Level.",
                        "policy": "user_selected",
                        "escalated": False,
                    }
                else:
                    st, code, msg = router._evaluate_cli_agent(req_prov, privacy)
                    if st == "ok":
                        routed = {
                            "mode": "cli_agent",
                            "provider": req_prov,
                            "reason": "Selected provider: %s" % req_prov.get("name", req_pid),
                            "policy": "user_selected",
                            "escalated": False,
                        }
                    else:
                        routed = {
                            "mode": "error",
                            "provider": req_prov,
                            "error_code": code,
                            "reason": msg,
                            "policy": "user_selected",
                            "escalated": False,
                        }
            else:
                if privacy == "local-only" and not providers.is_trusted_local(req_prov):
                    routed = {
                        "mode": "error",
                        "provider": req_prov,
                        "reason": "Provider '%s' is external and blocked by PRIVACY=local-only." % req_prov.get("name", req_pid),
                        "policy": "user_selected",
                        "escalated": False,
                    }
                else:
                    routed = {
                        "mode": "model",
                        "provider": req_prov,
                        "reason": "Selected provider: %s" % req_prov.get("name", req_pid),
                        "policy": "user_selected",
                        "escalated": False,
                    }
        else:
            cur_pol = router.get_policy()
            eff_pol = lpol["routing_override"] if (lpol["routing_override"] and cur_pol != "user_selected") else cur_pol
            routed = router.route_task(
                workflow,
                privacy=privacy,
                escalate=bool(lpol["escalate_complex"]),
                policy=eff_pol,
                allow_cli_agents=allow_cli,
                trigger_source=trigger_source,
                cli_scheduled_allowed=bool(auto.get("scheduled_cli_agent_execution_enabled", False)),
                data_dir=data_dir,
            )
        prov = routed.get("provider")
        pname = prov["name"] if prov else "none"
        ptype = prov["type"] if prov else "none"
        pmodel = prov.get("model", "") if prov else ""
        pid = prov["id"] if prov else ""
        self._update(
            tid,
            data_dir=data_dir,
            provider_id=pid,
            provider_name=pname,
            integration_type=ptype,
            model=pmodel,
            routing_policy=routed.get("policy", ""),
            routing_reason=routed.get("reason", ""),
            fallback_reason=routed.get("fallback_reason", ""),
            access_kind=routed.get("access_kind", "deterministic"),
            escalated=bool(routed.get("escalated")),
        )

        try:
            if wf_action and perm_val == "disabled":
                raise RuntimeError("Action '%s' is disabled in Automation permissions." % wf_action.replace("_", " "))
            if wf_action and trigger_source == "scheduled" and perm_val == "ask":
                raise RuntimeError("Action '%s' requires confirmation ('ask'); set to 'automatic' for unattended scheduled runs." % wf_action.replace("_", " "))
            if routed.get("mode") == "error":
                raise RuntimeError(routed.get("reason") or "CLI agent routing failed.")
            if cancel_ev.is_set():
                return
            ok_budget, bmsg = usage.check_budget(data_dir, prov)
            if not ok_budget:
                raise RuntimeError(bmsg)

            if workflow == "daily_scout":
                import hireframe
                res = scout_feeds.run(data_dir, cfg)
                if res.get("error"):
                    res = {"new": 0, "candidates": [], "errors": [res["error"]], "scorer": "-"}
                hireframe.daily(type("Args", (), {"data": str(data_dir), "quick": True, "lite": True})())
                dur = int((time.monotonic() - t0) * 1000)
                self._update(tid, status="completed", completed_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"), result=res)
                usage.record_execution(data_dir, {
                    "task_id": tid,
                    "task": "Daily job discovery",
                    "workflow": workflow,
                    "provider_id": pid,
                    "provider_name": pname,
                    "integration_type": ptype,
                    "model": pmodel,
                    "status": "ok",
                    "duration_ms": dur,
                    "files_affected": ["tracker.csv", "candidates.csv", "today.json"],
                    "summary": "Found %d new listings, %d passed/unclear" % (res.get("new", 0), len(res.get("candidates", []))),
                })
                return

            if workflow == "analyze_job":
                company = params.get("company") or ""
                role = params.get("role") or ""
                text = params.get("text") or params.get("job_text") or ""
                if routed.get("mode") == "cli_agent" and prov:
                    ctx = context_engine.build_context("job_analysis", data_dir, job={"company": company, "role": role, "text": text})
                    cmet = ctx["metrics"]
                    cres = cli_agent_runner.run_agent_prompt(prov["provider"], ctx["system"] + "\n\n" + ctx["user"], mode="text_only", cancel_event=cancel_ev, model=pmodel)
                    if not cres["ok"]:
                        if cres["error_code"] == "cancelled":
                            self._update(tid, status="cancelled", completed_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"), error=cres["error"])
                            usage.record_execution(data_dir, {
                                "task": "Analyze job (cancelled): %s (%s)" % (role, company),
                                "workflow": workflow, "provider_id": pid, "provider_name": pname,
                                "integration_type": "cli_agent", "model": pmodel, "status": "cancelled",
                                "duration_ms": cres.get("duration_ms", 0), "usage_source": "unavailable",
                                "summary": "Cancelled by user",
                            })
                            return
                        raise RuntimeError(cres["error"] or "CLI agent execution failed.")
                    raw = cres["output"]
                    providers.record_execution_outcome(pid, True)
                    cu = cres.get("usage") or {}
                    try:
                        s, e = raw.find("{"), raw.rfind("}")
                        parsed = json.loads(raw[s:e + 1]) if s >= 0 and e > s else {"summary": raw}
                    except ValueError:
                        parsed = {"summary": raw}
                    self._update(
                        tid,
                        status="completed",
                        completed_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                        result=parsed,
                        usage={
                            "duration_ms": cres.get("duration_ms", 0),
                            "input_tokens": cu.get("input_tokens"),
                            "output_tokens": cu.get("output_tokens"),
                            "cached_tokens": cu.get("cached_tokens"),
                            "reported_cost_usd": cu.get("reported_cost_usd"),
                            "usage_source": cu.get("usage_source", cres.get("usage_source", "unavailable")),
                        },
                    )
                    usage.record_execution(data_dir, {
                        "task_id": tid,
                        "task": "Analyze job: %s (%s)" % (role, company),
                        "workflow": workflow, "provider_id": pid, "provider_name": pname,
                        "integration_type": "cli_agent", "model": pmodel, "status": "ok",
                        "duration_ms": cres.get("duration_ms", 0),
                        "input_tokens": cu.get("input_tokens"),
                        "output_tokens": cu.get("output_tokens"),
                        "cached_tokens": cu.get("cached_tokens"),
                        "reported_cost_usd": cu.get("reported_cost_usd"),
                        "usage_source": cu.get("usage_source", cres.get("usage_source", "unavailable")),
                        "cache_hit": False,
                        "context_chars_raw": cmet.get("raw_chars"), "context_chars_sent": cmet.get("sent_chars"),
                        "routing_policy": routed.get("policy", ""), "prompt_version": context_engine.PROMPT_VERSION,
                        "escalated": bool(routed.get("escalated")),
                        "summary": "Analyzed %s at %s via CLI agent" % (role, company),
                    })
                    return
                facts = (data_dir / "career-context.md").read_text(encoding="utf-8") if (data_dir / "career-context.md").exists() else ""
                cs = cache_store.CacheStore(data_dir)
                sig = cache_store.profile_signature(data_dir)
                ckey = {"company": company, "role": role, "text": text[:3000]}
                cached = cs.get("job_analysis", ckey, config_sig=sig)
                if isinstance(cached, dict):
                    self._update(tid, status="completed", completed_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"), result=cached)
                    usage.record_execution(data_dir, {
                        "task": "Analyze job (cached): %s (%s)" % (role, company),
                        "workflow": workflow,
                        "provider_name": "cache",
                        "integration_type": "none",
                        "status": "ok",
                        "cache_hit": True,
                        "routing_policy": routed.get("policy", ""),
                        "prompt_version": context_engine.PROMPT_VERSION,
                        "summary": "Cache hit for %s at %s" % (role, company),
                    })
                    return
                if prov:
                    ctx = context_engine.build_context("job_analysis", data_dir, job={"company": company, "role": role, "text": text})
                    cmet = ctx["metrics"]
                    raw, u = llm.ask_with_usage(ctx["user"], system=ctx["system"], cfg=cfg, max_tokens=600, json_mode=True, provider_obj=prov)
                    providers.record_execution_outcome(pid, True)
                    try:
                        s, e = raw.find("{"), raw.rfind("}")
                        parsed = json.loads(raw[s:e + 1]) if s >= 0 and e > s else {"summary": raw}
                    except ValueError:
                        parsed = {"summary": raw}
                    cs.put("job_analysis", ckey, parsed, config_sig=sig, provider=pname, model=pmodel)
                    self._update(
                        tid,
                        status="completed",
                        completed_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                        result=parsed,
                        usage={
                            "duration_ms": u.get("duration_ms", 0),
                            "input_tokens": u.get("input_tokens"),
                            "output_tokens": u.get("output_tokens"),
                            "cached_tokens": u.get("cached_tokens"),
                            "usage_source": u.get("usage_source", "unavailable"),
                        },
                    )
                    usage.record_execution(data_dir, {
                        "task_id": tid,
                        "task": "Analyze job: %s (%s)" % (role, company),
                        "workflow": workflow,
                        "provider_id": pid,
                        "provider_name": pname,
                        "integration_type": ptype,
                        "model": pmodel,
                        "status": "ok",
                        "duration_ms": u.get("duration_ms", 0),
                        "retries": u.get("retries", 0),
                        "input_tokens": u.get("input_tokens"),
                        "output_tokens": u.get("output_tokens"),
                        "cached_tokens": u.get("cached_tokens"),
                        "usage_source": u.get("usage_source", "unavailable"),
                        "context_chars_raw": cmet.get("raw_chars"),
                        "context_chars_sent": cmet.get("sent_chars"),
                        "routing_policy": routed.get("policy", ""),
                        "prompt_version": context_engine.PROMPT_VERSION,
                        "summary": "Analyzed %s at %s" % (role, company),
                    })
                else:
                    s, who, match, gap, miss = scout_feeds.score({"company": company, "role": role, "text": text}, facts, cfg, False)
                    res = {"summary": "Rough keyword analysis (%s)." % routed.get("reason", "no AI"), "score": s, "match": match, "gaps": miss}
                    self._update(
                        tid,
                        status="completed",
                        completed_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                        result=res,
                        usage={"duration_ms": int((time.monotonic() - t0) * 1000), "usage_source": "none"},
                    )
                    usage.record_execution(data_dir, {
                        "task_id": tid,
                        "task": "Analyze job: %s (%s)" % (role, company),
                        "workflow": workflow,
                        "provider_name": "none",
                        "integration_type": "none",
                        "status": "ok",
                        "duration_ms": int((time.monotonic() - t0) * 1000),
                        "summary": "Rough keyword analysis (no AI provider)",
                    })
                return

            if workflow == "prepare_application":
                company = params.get("company") or "Company"
                role = params.get("role") or "Role"
                text = params.get("text") or params.get("job_text") or ""
                facts = (data_dir / "career-context.md").read_text(encoding="utf-8") if (data_dir / "career-context.md").exists() else ""
                prof = profile_store.load_profile(data_dir)
                missing_fields = [k for k in ("name", "email", "location") if not prof.get(k)]
                cv_dir = data_dir / "cv"
                cv_dir.mkdir(parents=True, exist_ok=True)
                slug = _slug(company + "-" + role)
                draft_path = cv_dir / ("%s-draft.md" % slug)
                u = {}
                cmet = {}
                cache_hit = False
                if routed.get("mode") == "cli_agent" and prov:
                    ctx = context_engine.build_context(
                        "cv_adaptation",
                        data_dir,
                        job={"company": company, "role": role, "location": params.get("location") or "", "text": text},
                    )
                    cmet = ctx["metrics"]
                    cres = cli_agent_runner.run_agent_prompt(prov["provider"], ctx["system"] + "\n\n" + ctx["user"], mode="text_only", cancel_event=cancel_ev, model=pmodel)
                    if not cres["ok"]:
                        if cres["error_code"] == "cancelled":
                            self._update(tid, status="cancelled", completed_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"), error=cres["error"])
                            usage.record_execution(data_dir, {
                                "task": "Prepare application (cancelled): %s (%s)" % (role, company),
                                "workflow": workflow, "provider_id": pid, "provider_name": pname,
                                "integration_type": "cli_agent", "model": pmodel, "status": "cancelled",
                                "duration_ms": cres.get("duration_ms", 0), "usage_source": "unavailable",
                                "summary": "Cancelled by user",
                            })
                            return
                        raise RuntimeError(cres["error"] or "CLI agent execution failed.")
                    draft_txt = cres["output"]
                    providers.record_execution_outcome(pid, True)
                    cu = cres.get("usage") or {}
                    u = {
                        "duration_ms": cres.get("duration_ms", 0),
                        "input_tokens": cu.get("input_tokens"),
                        "output_tokens": cu.get("output_tokens"),
                        "cached_tokens": cu.get("cached_tokens"),
                        "reported_cost_usd": cu.get("reported_cost_usd"),
                        "usage_source": cu.get("usage_source", cres.get("usage_source", "unavailable")),
                    }
                elif prov:
                    cs = cache_store.CacheStore(data_dir)
                    sig = cache_store.profile_signature(data_dir)
                    ckey = {
                        "company": company,
                        "role": role,
                        "location": (params.get("location") or "").strip().lower(),
                        "url": cache_store.normalize_url(params.get("url") or ""),
                        "text_sha256": hashlib.sha256(text.encode("utf-8")).hexdigest(),
                        "provider": pname,
                        "model": pmodel,
                    }
                    cached = cs.get("cv_adaptation", ckey, config_sig=sig)
                    if isinstance(cached, dict) and cached.get("draft_txt"):
                        draft_txt = cached["draft_txt"]
                        cmet = cached.get("metrics") or {}
                        cache_hit = True
                    else:
                        ctx = context_engine.build_context(
                            "cv_adaptation",
                            data_dir,
                            job={"company": company, "role": role, "location": params.get("location") or "", "text": text},
                        )
                        cmet = ctx["metrics"]
                        draft_txt, u = llm.ask_with_usage(ctx["user"], system=ctx["system"], cfg=cfg, max_tokens=700, provider_obj=prov)
                        if not draft_txt or not str(draft_txt).strip():
                            raise RuntimeError("Empty draft returned by provider.")
                        providers.record_execution_outcome(pid, True)
                else:
                    draft_txt = "# Application draft: %s — %s\n\nName: %s\nEmail: %s\nLocation: %s\nHeadline: %s\n\n(No AI provider configured; edit this draft manually from career-context.md.)\n" % (
                        company, role, prof.get("name") or "[missing]", prof.get("email") or "[missing]", prof.get("location") or "[missing]", prof.get("headline") or ""
                    )
                _write_atomic(draft_path, draft_txt)
                fc = cv_factcheck.check(draft_txt, facts)
                fact_ok = bool(fc.get("ok"))
                if routed.get("mode") != "cli_agent" and prov and not cache_hit and fact_ok:
                    cs.put("cv_adaptation", ckey, {"draft_txt": draft_txt, "metrics": cmet}, config_sig=sig, provider=pname, model=pmodel)
                fact_errors = list(fc.get("errors") or [])
                fact_warnings = list(fc.get("warnings") or [])
                task_status = "paused_for_approval" if fact_ok else "fact_check_failed"
                res = {
                    "checkpoint": "explicit_approval_required" if fact_ok else "fact_check_failed",
                    "action_blocked": "submit_application",
                    "draft_file": str(draft_path.relative_to(data_dir)),
                    "missing_fields": missing_fields,
                    "fact_check_ok": fact_ok,
                    "fact_errors": fact_errors,
                    "fact_warnings": fact_warnings,
                    "cache_hit": cache_hit,
                    "preview": draft_txt[:1200],
                    "message": (
                        "Draft saved. Review everything and submit manually in your browser."
                        if fact_ok
                        else "Draft contains unsupported numbers or dates. Resolve fact-check errors before review/approval."
                    ),
                }
                approval_meta = {
                    "required": True,
                    "action_blocked": "submit_application",
                    "state": "pending",
                    "draft_file": str(draft_path.relative_to(data_dir)),
                    "draft_sha256": hashlib.sha256(draft_txt.encode("utf-8")).hexdigest(),
                    "profile_sig": cache_store.profile_signature(data_dir),
                } if fact_ok else None
                summary_txt = (
                    "Draft ready; paused before submit for explicit user approval"
                    if fact_ok
                    else "Fact-check failed; blocked from approval"
                )
                self._update(
                    tid,
                    status=task_status,
                    completed_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
                    result=res,
                    approval=approval_meta,
                    summary=summary_txt,
                    usage={
                        "duration_ms": u.get("duration_ms") or int((time.monotonic() - t0) * 1000),
                        "input_tokens": u.get("input_tokens"),
                        "output_tokens": u.get("output_tokens"),
                        "cached_tokens": u.get("cached_tokens"),
                        "usage_source": u.get("usage_source", "unavailable"),
                    },
                )
                usage.record_execution(data_dir, {
                    "task_id": tid,
                    "task": "Prepare application%s: %s (%s)" % (" (cached)" if cache_hit else "", role, company),
                    "workflow": workflow,
                    "provider_id": pid,
                    "provider_name": "cache" if cache_hit else pname,
                    "integration_type": "none" if cache_hit else ptype,
                    "model": pmodel,
                    "status": task_status,
                    "cache_hit": cache_hit,
                    "duration_ms": u.get("duration_ms") or int((time.monotonic() - t0) * 1000),
                    "retries": u.get("retries", 0),
                    "input_tokens": u.get("input_tokens"),
                    "output_tokens": u.get("output_tokens"),
                    "cached_tokens": u.get("cached_tokens"),
                    "usage_source": u.get("usage_source", "unavailable"),
                    "context_chars_raw": cmet.get("raw_chars"),
                    "context_chars_sent": cmet.get("sent_chars"),
                    "routing_policy": routed.get("policy", ""),
                    "prompt_version": context_engine.PROMPT_VERSION,
                    "files_affected": [str(draft_path.relative_to(data_dir))],
                    "summary": "Draft ready; paused before submit for explicit user approval" if fact_ok else "Fact-check failed; blocked from approval",
                })
                return

            raise ValueError("Unknown workflow: " + workflow)
        except Exception as e:
            dur = int((time.monotonic() - t0) * 1000)
            if pid:
                providers.record_execution_outcome(pid, False, str(e))
            usage.record_execution(data_dir, {
                "task_id": tid,
                "task": workflow,
                "workflow": workflow,
                "provider_id": pid,
                "provider_name": pname,
                "integration_type": ptype,
                "model": pmodel,
                "status": "error",
                "duration_ms": dur,
                "error": str(e)[:240],
                "summary": "Failed: " + str(e)[:120],
            })
            self._update(tid, status="error", completed_at=datetime.now().strftime("%Y-%m-%d %H:%M:%S"), error=str(e))


TASKS = TaskManager()
