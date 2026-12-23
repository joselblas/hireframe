#!/usr/bin/env python3
"""Persistent interactive agent sessions for Hireframe.

Supports starting an agent_execution session, pausing on user questions
(`waiting_user`), receiving user replies from Recruitment Office, resuming
with provider session context, and cancelling safely.
"""
import json
import os
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path

import cli_agent_runner
import hfcore
import router


def _now():
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _path(data_dir):
    return str(Path(data_dir) / "agent_sessions.json")


def _load(data_dir):
    p = Path(_path(data_dir))
    if not p.is_file():
        return {"sessions": []}
    try:
        d = json.loads(p.read_text(encoding="utf-8"))
        return d if isinstance(d, dict) and isinstance(d.get("sessions"), list) else {"sessions": []}
    except Exception:
        return {"sessions": []}


def _save(data_dir, d):
    hfcore.write_text_atomic(_path(data_dir), json.dumps(d, indent=2, ensure_ascii=False))


def list_sessions(data_dir, status=None):
    items = _load(data_dir)["sessions"]
    return [i for i in items if not status or i.get("status") == status]


def get_session(data_dir, sid):
    return next((i for i in _load(data_dir)["sessions"] if i.get("id") == sid), None)


_QUESTION_RE = re.compile(r"(?:^|\n)\s*(?:QUESTION|NEEDS_USER|PREGUNTA)\s*:\s*(.+)", re.I)


def _extract_question(text):
    m = _QUESTION_RE.search(text or "")
    return m.group(1).strip() if m else ""


def _extract_human_verification(text):
    for line in str(text or "").splitlines():
        s = line.strip()
        if s.upper().startswith("HUMAN_VERIFICATION_REQUIRED:"):
            raw = s.split(":", 1)[1].strip()
            if raw.startswith("{"):
                try:
                    obj = json.loads(raw)
                    if isinstance(obj, dict):
                        return obj
                except Exception:
                    pass
            return {"reason": raw or "Manual human verification required in browser."}
    return None


SESSION_PHASES = (
    "generating_cv", "validating_docs", "drafting_answers", "connecting_browser",
    "inspecting_tabs", "locating_application_form", "human_verification_required",
    "waiting_browser", "filling_form", "verifying", "waiting_user",
    "ready_for_review", "blocked",
)


def find_resumable_session(data_dir, company="", role="", url=""):
    """Return the most recent non-cancelled, non-running session for the same opportunity."""
    u = str(url or "").strip()
    c = str(company or "").strip().lower()
    r = str(role or "").strip().lower()
    for s in reversed(_load(data_dir)["sessions"]):
        if s.get("status") in ("cancelled", "running"):
            continue
        m = s.get("metadata") or {}
        bc = s.get("browser_context") or {}
        match_url = bool(u and (m.get("url") == u or bc.get("form_url") == u or bc.get("attention_url") == u))
        match_cr = bool(c and r and str(m.get("company") or "").strip().lower() == c and str(m.get("role") or "").strip().lower() == r)
        if not (match_url or match_cr):
            continue
        if s.get("provider_session_id") or bc.get("form_tab_id") is not None or (s.get("documents") or {}).get("pdf"):
            return s
    return None


def _default_runner(agent_id, prompt, workdir, repo_dir, resume_id="", model=None, enable_chrome=False, allowed_tools=None, extra_dirs=None, mcp_argv=None, timeout=240):
    return cli_agent_runner.run_agent_prompt(
        agent_id,
        prompt,
        mode="agent_execution",
        timeout=timeout or 240,
        model=model,
        workdir=workdir,
        repo_dir=repo_dir,
        resume_id=resume_id,
        enable_chrome=enable_chrome,
        allowed_tools=allowed_tools,
        extra_dirs=extra_dirs,
        mcp_argv=mcp_argv,
    )


def start_session(
    data_dir,
    task_kind,
    prompt,
    required_capabilities=("workspace_rw",),
    metadata=None,
    runner=None,
    registry_override=None,
    privacy="local-only",
    extra_dirs=None,
    preferred_provider="",
    mcp_server_url="",
    mcp_token="",
    timeout=None,
):
    pref = str(preferred_provider or "").strip().lower()
    mcp_argv = []
    if pref == "codex" and runner is None:
        import mcp_registry, providers
        reg = registry_override or providers.load_registry()
        codex_prov = next((p for p in (reg.get("providers") or []) if (p.get("provider") or "").lower() == "codex" and p.get("enabled")), None)
        if not codex_prov:
            return {"ok": False, "error": "Codex CLI is not enabled in provider registry.", "session": None}
        routed = {
            "mode": "cli_agent",
            "provider": codex_prov,
            "capabilities": cli_agent_runner.get_agent_capabilities("codex", mcp_browser_enabled=True),
        }
        mcp_argv, _, _ = mcp_registry.build_per_run_mcp_config(
            "codex", data_dir, server_url=mcp_server_url, token=mcp_token, allow_hireframe_browser=True
        )
    else:
        routed = router.route_task(
            task_kind,
            privacy=privacy,
            allow_cli_agents=True,
            trigger_source="user",
            data_dir=data_dir,
            registry_override=registry_override,
            required_capabilities=required_capabilities,
        )
    if routed.get("mode") != "cli_agent" or not routed.get("provider"):
        return {"ok": False, "error": routed.get("reason") or "No compatible agent available.", "session": None}

    prov = routed["provider"]
    agent_id = prov.get("cli_agent") or prov.get("provider") or prov.get("id")
    caps = routed.get("capabilities") or cli_agent_runner.get_agent_capabilities(agent_id)
    req_caps = tuple(required_capabilities or ("workspace_rw",))
    enable_chrome = (agent_id == "claude") and ("browser_access" in req_caps) and bool(caps.get("browser_access"))
    browser_mode_label = "user_chrome_extension" if enable_chrome else ("hireframe_managed_browser" if mcp_argv else "none")
    allowed_tools = ["Read", "Write", "Edit", "Glob", "Grep", "Bash"]
    if enable_chrome:
        allowed_tools.extend(["ToolSearch", "mcp__claude-in-chrome__*"])
    extra_dirs_list = [str(d) for d in (extra_dirs or []) if str(d or "").strip()]

    sid = "as-" + uuid.uuid4().hex[:10]
    sess = {
        "id": sid,
        "task_kind": task_kind,
        "provider_id": prov.get("id"),
        "agent_id": agent_id,
        "capabilities": caps,
        "enable_chrome": enable_chrome,
        "allowed_tools": allowed_tools,
        "extra_dirs": extra_dirs_list,
        "mcp_argv": list(mcp_argv or []),
        "browser_context": {
            "mode": browser_mode_label,
            "listing_tab_id": None,
            "form_tab_id": None,
            "form_url": "",
            "attention_tab_id": None,
            "attention_url": "",
            "resumed_count": 0,
        },
        "provider_session_id": "",
        "status": "running",
        "phase": "generating_cv" if "cv" in task_kind or task_kind == "full_application_prep" else "waiting_browser",
        "pending_question": "",
        "blocked_reason": "",
        "documents": {},
        "answers_file": "",
        "cost_usd": 0.0,
        "last_output": "",
        "error": "",
        "metadata": dict(metadata or {}),
        "messages": [{"at": _now(), "role": "user", "text": prompt}],
        "events": [{"at": _now(), "event": "started", "provider": prov.get("id")}],
        "created_at": _now(),
        "updated_at": _now(),
    }
    with hfcore.locked_file(_path(data_dir)):
        d = _load(data_dir)
        d["sessions"].append(sess)
        _save(data_dir, d)

    run_fn = runner or _default_runner
    if runner is None:
        res = run_fn(agent_id, prompt, str(data_dir), str(hfcore.REPO), resume_id="", model=prov.get("model"), enable_chrome=enable_chrome, allowed_tools=allowed_tools, extra_dirs=extra_dirs_list, mcp_argv=mcp_argv, timeout=timeout)
    else:
        res = run_fn(agent_id, prompt, str(data_dir), str(hfcore.REPO), resume_id="", model=prov.get("model"))
    return _apply_turn_result(data_dir, sid, res)


def update_session(data_dir, sid, **fields):
    with hfcore.locked_file(_path(data_dir)):
        d = _load(data_dir)
        sess = next((i for i in d["sessions"] if i.get("id") == sid), None)
        if not sess:
            return None
        for k, v in fields.items():
            sess[k] = v
        sess["updated_at"] = _now()
        _save(data_dir, d)
        return sess


def _apply_turn_result(data_dir, sid, res):
    out = str((res or {}).get("output") or "")
    q = _extract_question(out)
    hv = _extract_human_verification(out)
    psid = str((res or {}).get("provider_session_id") or "")
    with hfcore.locked_file(_path(data_dir)):
        d = _load(data_dir)
        sess = next((i for i in d["sessions"] if i.get("id") == sid), None)
        if not sess:
            return {"ok": False, "error": "Session not found", "session": None}
        if psid:
            sess["provider_session_id"] = psid
        if (res or {}).get("cost_usd") is not None:
            sess["cost_usd"] = round(float(sess.get("cost_usd") or 0.0) + float(res["cost_usd"]), 6)
        sess["last_output"] = out
        sess["updated_at"] = _now()
        if not (res or {}).get("ok"):
            sess["status"] = "failed"
            sess["phase"] = "blocked"
            sess["error"] = str((res or {}).get("error") or "Agent execution failed")
            sess["blocked_reason"] = sess["error"]
            sess["events"].append({"at": _now(), "event": "failed", "detail": sess["error"]})
        else:
            sess["messages"].append({"at": _now(), "role": "assistant", "text": out})
            if hv:
                reason = str(hv.get("reason") or "Manual human verification required in browser.")
                bc = dict(sess.get("browser_context") or {})
                if hv.get("tab_id") is not None:
                    bc["attention_tab_id"] = hv.get("tab_id")
                    if bc.get("form_tab_id") is None:
                        bc["form_tab_id"] = hv.get("tab_id")
                if hv.get("url"):
                    bc["attention_url"] = str(hv.get("url"))
                    if not bc.get("form_url"):
                        bc["form_url"] = str(hv.get("url"))
                sess["browser_context"] = bc
                sess["status"] = "waiting_user"
                sess["phase"] = "human_verification_required"
                sess["pending_question"] = reason
                sess["blocked_reason"] = reason
                sess["events"].append({"at": _now(), "event": "human_verification_required", "reason": reason})
            elif q:
                sess["status"] = "waiting_user"
                sess["phase"] = "waiting_user"
                sess["pending_question"] = q
                sess["events"].append({"at": _now(), "event": "waiting_user", "question": q})
            else:
                sess["status"] = "completed"
                sess["phase"] = "verifying_deliverables" if sess.get("task_kind") == "full_application_prep" else "ready_for_review"
                sess["pending_question"] = ""
                sess["blocked_reason"] = ""
                sess["events"].append({"at": _now(), "event": "completed"})
        _save(data_dir, d)
    hfcore.log(data_dir, "agent", "session " + sess["status"], f"{sid} ({sess['task_kind']})", "agent_sessions.json")
    return {"ok": sess["status"] != "failed", "session": sess}


def reply_session(data_dir, sid, user_reply, runner=None, allow_resume_failed=False, timeout=None):
    with hfcore.locked_file(_path(data_dir)):
        d = _load(data_dir)
        sess = next((i for i in d["sessions"] if i.get("id") == sid), None)
        if not sess:
            raise LookupError("Agent session not found.")
        if sess["status"] == "cancelled":
            raise ValueError("Cannot reply to a cancelled session.")
        if sess["status"] == "failed" and not allow_resume_failed and sess.get("phase") not in ("human_verification_required", "blocked"):
            raise ValueError("Cannot reply to a failed session.")
        sess["status"] = "running"
        sess["pending_question"] = ""
        sess["blocked_reason"] = ""
        bc = dict(sess.get("browser_context") or {})
        bc["resumed_count"] = int(bc.get("resumed_count") or 0) + 1
        sess["browser_context"] = bc
        sess["messages"].append({"at": _now(), "role": "user", "text": user_reply})
        sess["events"].append({"at": _now(), "event": "user_reply"})
        sess["updated_at"] = _now()
        _save(data_dir, d)

    caps = sess.get("capabilities") or {}
    resume_id = sess.get("provider_session_id") or "" if caps.get("session_resume") else ""
    prompt = user_reply if resume_id else "\n".join(f"{m['role']}: {m['text']}" for m in sess["messages"])
    run_fn = runner or _default_runner
    if runner is None:
        res = run_fn(
            sess["agent_id"],
            prompt,
            str(data_dir),
            str(hfcore.REPO),
            resume_id=resume_id,
            model=None,
            enable_chrome=bool(sess.get("enable_chrome")),
            allowed_tools=sess.get("allowed_tools"),
            extra_dirs=sess.get("extra_dirs"),
            mcp_argv=sess.get("mcp_argv"),
            timeout=timeout,
        )
    else:
        res = run_fn(sess["agent_id"], prompt, str(data_dir), str(hfcore.REPO), resume_id=resume_id, model=None)
    return _apply_turn_result(data_dir, sid, res)


def cancel_session(data_dir, sid):
    with hfcore.locked_file(_path(data_dir)):
        d = _load(data_dir)
        sess = next((i for i in d["sessions"] if i.get("id") == sid), None)
        if not sess:
            raise LookupError("Agent session not found.")
        sess["status"] = "cancelled"
        sess["pending_question"] = ""
        sess["updated_at"] = _now()
        sess["events"].append({"at": _now(), "event": "cancelled"})
        _save(data_dir, d)
    hfcore.log(data_dir, "user", "session cancelled", sid, "agent_sessions.json")
    return sess
