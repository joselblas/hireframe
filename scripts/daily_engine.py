#!/usr/bin/env python3
"""Orchestrated 7-stage autonomous daily job search engine for Hireframe.
Standard library only, Python 3.8+.

Stages:
  1. preflight
  2. discover
  3. verify_filter
  4. fit_assessment
  5. cv_generation
  6. form_preparation
  7. record_and_notify

Checkpoints progress to $DATA_DIR/runs/daily-<id>.json so interrupted runs can
resume safely without duplicating tracker rows or CVs. Never clicks Submit.
"""
import contextlib
import io
import json
import os
import re
import time
import socket
import tempfile
import threading
import uuid
from datetime import date, datetime
from pathlib import Path

import automation
import browser_runtime
import cache_store
import cv_generator
import form_mapper
import hfcore
import hireframe
import perspective
import profile_store
import notifier
import review_queue
import router
import scout_feeds
import tracker_cli
import usage
import workspace_discovery

STAGES = (
    "preflight",
    "discover",
    "verify_filter",
    "fit_assessment",
    "cv_generation",
    "form_preparation",
    "record_and_notify",
)


class EngineBusy(RuntimeError):
    """Another daily engine run already holds this workspace."""


_RUN_LOCK = threading.Lock()
_ACTIVE_DATA_DIRS = set()


# Tracker statuses the engine may move to "shortlisted". Anything else was set by a
# person (applied, interview, offer, closed...) and is never overwritten.
_ENGINE_MAY_OVERWRITE = {"", "new", "found", "low-fit", "shortlisted", "ready to review"}


def _tracker_cmd(data_dir, action, company, role, _actor="daily-engine", **fields):
    """Call the canonical tracker CLI (add/update) in-process, capturing its JSON result.

    Keeps every tracker mutation behind tracker_cli's locking, backup, fingerprint
    and duplicate handling instead of writing tracker.csv directly.
    """
    argv = [action, "--data", str(data_dir), "--company", company, "--role", role, "--actor", _actor]
    for k, v in fields.items():
        if v is not None and str(v) != "":
            argv += ["--" + k.replace("_", "-"), str(v)]
    buf = io.StringIO()
    with contextlib.redirect_stdout(buf):
        tracker_cli.main(argv)
    try:
        return json.loads(buf.getvalue().strip() or "{}")
    except ValueError:
        return {"ok": False, "error": "tracker CLI produced no result"}


def _engine_lock(data_dir):
    """Cross-process lock file for one workspace's daily engine (reuses hfcore locking)."""
    return _runs_dir(data_dir) / "daily-engine"


def _now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _runs_dir(data_dir):
    return Path(data_dir) / "runs"


def _run_path(data_dir, run_id):
    return _runs_dir(data_dir) / ("daily-%s.json" % run_id)


def _atomic_write(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(data, indent=2, ensure_ascii=False, default=lambda o: "<callable>" if callable(o) else str(o)) + "\n").encode("utf-8")
    fd, tmp = tempfile.mkstemp(prefix=".hf-daily-", suffix=".tmp", dir=str(path.parent))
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


def _save_run(data_dir, run_obj):
    p = _run_path(data_dir, run_obj["id"])
    with hfcore.locked_file(p):
        run_obj["updated_at"] = _now()
        _atomic_write(p, run_obj)
        _atomic_write(_runs_dir(data_dir) / "latest.json", {"latest_id": run_obj["id"], "updated_at": run_obj["updated_at"]})
    return run_obj


def get_run(data_dir, run_id):
    p = _run_path(data_dir, run_id)
    if not p.is_file():
        return None
    try:
        return json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None


def list_runs(data_dir, limit=20):
    rd = _runs_dir(data_dir)
    if not rd.is_dir():
        return []
    out = []
    for p in rd.glob("daily-*.json"):
        try:
            out.append(json.loads(p.read_text(encoding="utf-8")))
        except (OSError, ValueError):
            continue
    out.sort(key=lambda r: (r.get("created_at") or "", r.get("id") or ""), reverse=True)
    return out[:limit]


def _new_run(run_id, trigger, options):
    return {
        "id": run_id or uuid.uuid4().hex[:10],
        "trigger": trigger,
        "status": "running",
        "created_at": _now(),
        "updated_at": _now(),
        "completed_at": "",
        "options": dict(options or {}),
        "stages": {s: {"status": "pending", "summary": "", "error": ""} for s in STAGES},
        "artifacts": {
            "preflight": {},
            "sources_checked": [],
            "candidates_raw": [],
            "verified_candidates": [],
            "qualified_jobs": [],
            "generated_cvs": [],
            "prepared_forms": [],
            "report_path": "",
            "rejected": [],
            "tracker_added": 0,
            "notification_sent": "",
        },
        "error": "",
        "warnings": [],
        "outcome": "",
        "pid": os.getpid(),
    }


def _stage_preflight(data_dir, run_obj, opts):
    auto = automation.load_automation(data_dir)
    if auto.get("paused"):
        raise RuntimeError("All agents are paused in Automation settings.")
    ws = workspace_discovery.discover_workspace(data_dir, workspace_root=opts.get("workspace_root"))
    if ws["tracker"]["exists"] and not ws["tracker"]["schema_ok"]:
        raise RuntimeError("tracker.csv schema is invalid; missing columns: %s" % ", ".join(ws["tracker"]["missing_columns"]))
    rec = router.recommend_configuration(data_dir)
    run_obj["artifacts"]["preflight"] = {
        "workspace_mode": ws["mode"],
        "readiness_score_pct": ws["readiness_score_pct"],
        "master_cvs": ws["master_cvs"],
        "automation_level": auto.get("level", 2),
        "privacy": rec.get("privacy", "local-only"),
        "browser_available": bool(ws["browser_runtime"].get("available")),
        "cdp_available": bool((ws["browser_runtime"].get("cdp") or {}).get("available")),
        "missing_resources": ws["missing_resources"],
    }
    return "Preflight OK (%s, readiness %d%%)" % (ws["mode"], ws["readiness_score_pct"])


def _stage_discover(data_dir, run_obj, mock_sources=None, mock_candidates=None):
    data_dir = Path(data_dir)
    if mock_candidates is not None:
        raw_jobs = [dict(j) for j in mock_candidates]
        hfcore.write_csv(data_dir / "candidates.csv", raw_jobs, scout_feeds.CAND_HEAD)
        run_obj["artifacts"]["sources_checked"] = [
            {"name": "synthetic", "status": "ok", "found_count": len(raw_jobs), "error": "", "login_wall": False, "rate_limited": False}
        ]
        run_obj["artifacts"]["candidates_raw"] = raw_jobs
        return "Synthetic discovery: %d candidate(s)" % len(raw_jobs)
    if mock_sources is not None:
        sources_report = []
        raw_jobs = []
        for s in mock_sources:
            st = s.get("status") or "ok"
            jobs = list(s.get("jobs") or []) if st == "ok" else []
            sources_report.append({
                "name": s.get("name") or "mock",
                "status": st,
                "found_count": len(jobs),
                "error": s.get("error") or "",
                "login_wall": bool(s.get("login_wall", False)),
                "rate_limited": bool(s.get("rate_limited", False)),
            })
            raw_jobs.extend(jobs)
        hfcore.write_csv(data_dir / "candidates.csv", raw_jobs, scout_feeds.CAND_HEAD)
        run_obj["artifacts"]["sources_checked"] = sources_report
        run_obj["artifacts"]["candidates_raw"] = raw_jobs
        return "Mock discovery: %d source(s), %d candidate(s)" % (len(sources_report), len(raw_jobs))
    # Real path: reuse scout_feeds.run so discovery shares Web Intelligence provenance,
    # dedup, gates, scoring, usage accounting, tracker writes and candidates.csv with the
    # legacy daily run instead of maintaining a competing fetch pipeline.
    cfg = hfcore.settings(data_dir, hfcore.read_config())
    before = {(hfcore.norm(r.get("company") or ""), hfcore.norm(r.get("role") or "")) for r in hfcore.read_csv(data_dir / "tracker.csv")}
    res = scout_feeds.run(data_dir, cfg)
    # Listings scout stopped at a gate are already in the tracker; surface them (with the
    # quoted reason) in this run's rejected list so the report and dashboard show them.
    run_obj["artifacts"]["scout_gated"] = [
        {"company": r.get("company") or "", "role": r.get("role") or "", "url": r.get("url") or "", "source": r.get("source") or "",
         "reason": r.get("gate_result") or "", "stage": "discover", "tracker_status": "gated"}
        for r in hfcore.read_csv(data_dir / "tracker.csv")
        if (r.get("status") or "") == "gated" and (hfcore.norm(r.get("company") or ""), hfcore.norm(r.get("role") or "")) not in before
    ]
    if res.get("error"):
        run_obj["artifacts"]["sources_checked"] = []
        run_obj["artifacts"]["candidates_raw"] = []
        run_obj["artifacts"]["scout_errors"] = [res["error"]]
        return "Discovery skipped: %s" % res["error"]
    run_obj["artifacts"]["candidates_raw"] = list(res.get("candidates") or [])
    rep = res.get("discovery_report") or {}
    run_obj["artifacts"]["sources_checked"] = rep.get("sources", [])
    run_obj["artifacts"]["scout_errors"] = res.get("errors", [])
    run_obj["artifacts"]["discovery_report"] = rep
    return "Checked %d source(s), %d candidate(s)" % (len(run_obj["artifacts"]["sources_checked"]), len(run_obj["artifacts"]["candidates_raw"]))


def _stage_verify_filter(data_dir, run_obj):
    raw_jobs = run_obj["artifacts"].get("candidates_raw") or []
    prof = profile_store.load_profile(data_dir)
    never_apply = {hfcore.norm(x) for x in (prof.get("never_apply") or []) if x}
    batch_urls = set()
    batch_pairs = set()

    verified = []
    rejected = []
    skipped_dups = 0
    gated_out = 0

    def _reject(job, reason, stage="verify_filter"):
        rejected.append({
            "company": (job.get("company") or "").strip(), "role": (job.get("role") or "").strip(),
            "url": job.get("url") or "", "source": job.get("source") or "",
            "reason": reason, "stage": stage, "tracker_status": "gated",
        })

    for j in raw_jobs:
        co = (j.get("company") or "").strip()
        ro = (j.get("role") or "").strip()
        url_norm = cache_store.normalize_url(j.get("url") or "")
        pair = (hfcore.norm(co), hfcore.norm(ro))
        if hfcore.norm(co) in never_apply:
            gated_out += 1
            _reject(j, "company is on the never-apply list")
            continue
        if (url_norm and url_norm in batch_urls) or (pair[0] and pair in batch_pairs):
            skipped_dups += 1
            continue
        if url_norm:
            batch_urls.add(url_norm)
        if pair[0]:
            batch_pairs.add(pair)
        # Preserve the gate verdict scout already produced (with quoted evidence);
        # only gate when absent, e.g. synthetic/mock candidates. profile_store
        # flattens geography, so re-deriving the region gate here would be unreliable.
        gate_res = j.get("gate_result")
        if not gate_res:
            gate_res = scout_feeds.gate(j, prof)
        if str(gate_res).startswith("fail"):
            gated_out += 1
            _reject(j, str(gate_res))
            continue
        item = dict(j)
        item["gate_result"] = gate_res
        item["source_facts"] = {
            "url": j.get("url") or "",
            "location": j.get("location") or "",
            "source": j.get("source") or "",
            "gate_result": gate_res,
        }
        verified.append(item)
    run_obj["artifacts"]["verified_candidates"] = verified
    run_obj["artifacts"]["rejected"] = list(run_obj["artifacts"].get("scout_gated") or []) + rejected
    return "%d verified (%d duplicate(s) skipped, %d gated)" % (len(verified), skipped_dups, gated_out)


def _uncertainties(job):
    """What the posting did not settle. Shown next to the recommendation, never hidden."""
    out = []
    gate = str(job.get("gate_result") or "")
    if gate.startswith("unclear"):
        out.append(gate)
    if not (job.get("location") or "").strip():
        out.append("location not stated in the listing")
    if not (job.get("salary") or "").strip() and "salary" not in (job.get("text") or "").lower():
        out.append("salary not stated")
    return out


def _stage_fit_assessment(data_dir, run_obj):
    verified = run_obj["artifacts"].get("verified_candidates") or []
    auto = automation.load_automation(data_dir)
    cons = auto.get("constraints") or {}
    min_score = float(cons.get("min_score_threshold") or 3.5)
    max_apps = int(cons.get("max_daily_applications") or 5)

    qualified = []
    run_obj["artifacts"]["rejected"] = [r for r in run_obj["artifacts"].get("rejected") or [] if r.get("stage") != "fit_assessment"]
    for j in verified:
        # Scores were already produced (and usage-accounted) by scout_feeds during
        # discovery; reuse them instead of re-scoring through the model here.
        try:
            s = float(j.get("score") or 0)
        except (TypeError, ValueError):
            s = 0.0
        hooks = cv_generator.select_relevant_hooks(data_dir, j.get("role") or "", j.get("text") or "", limit=3)
        entry = dict(j)
        entry["score"] = s
        entry["assessment"] = {
            "scorer": j.get("scorer") or "rough",
            "match": j.get("match") or "",
            "gap": j.get("gap") or "",
            "skills_missing": j.get("skills_missing") or "",
            "hooks_matched": [h["id"] for h in hooks],
            "uncertainties": _uncertainties(j),
        }
        if s >= min_score:
            qualified.append(entry)
        else:
            run_obj["artifacts"].setdefault("rejected", []).append({
                "company": (j.get("company") or "").strip(), "role": (j.get("role") or "").strip(),
                "url": j.get("url") or "", "source": j.get("source") or "",
                "reason": "score %.1f below threshold %.1f" % (s, min_score), "stage": "fit_assessment",
                "tracker_status": "low-fit",
            })
    qualified.sort(key=lambda x: -float(x.get("score") or 0))
    for j in qualified[max_apps:]:
        run_obj["artifacts"].setdefault("rejected", []).append({
            "company": (j.get("company") or "").strip(), "role": (j.get("role") or "").strip(),
            "url": j.get("url") or "", "source": j.get("source") or "",
            "reason": "over the daily limit of %d (score %.1f)" % (max_apps, float(j.get("score") or 0)),
            "stage": "fit_assessment", "tracker_status": "new",
        })
    qualified = qualified[:max_apps]
    run_obj["artifacts"]["qualified_jobs"] = qualified
    return "%d qualified job(s) (threshold %.1f)" % (len(qualified), min_score)


def _stage_cv_generation(data_dir, run_obj, opts):
    auto = automation.load_automation(data_dir)
    if (auto.get("permissions") or {}).get("generate_cv_drafts", "ask") == "disabled":
        return "Skipped (generate_cv_drafts disabled)"
    qualified = run_obj["artifacts"].get("qualified_jobs") or []
    masters = (run_obj["artifacts"].get("preflight") or {}).get("master_cvs") or []
    docx_master = next((m["path"] for m in masters if m.get("ext") == ".docx"), None)
    generated = []
    for j in qualified:
        if opts.get("use_agent"):
            if not docx_master:
                res = {"ok": False, "generator": "agent_execution", "error": "Missing master CV (.docx in cv/) for agent tailoring."}
            else:
                import agent_workflows
                res = agent_workflows.run_cv_tailoring_session(
                    data_dir, j, master_cv_path=docx_master,
                    runner=opts.get("agent_runner"),
                    registry_override=opts.get("registry_override"),
                    privacy=opts.get("privacy") or hfcore.settings(data_dir, hfcore.read_config()).get("PRIVACY", "local-only"),
                )
            if not res.get("ok"):
                run_obj.setdefault("warnings", []).append("%s · %s: %s" % (j.get("company") or "", j.get("role") or "", res.get("error") or "Agent CV tailoring failed"))
        else:
            res = cv_generator.generate_tailored_cv(
                data_dir,
                j,
                master_cv_path=docx_master,
                export_pdf=bool(opts.get("export_pdf", False)),
            )
        if res.get("ok"):
            label = "%s — %s" % (j.get("company") or "", j.get("role") or "")
            cv_generator.mark_hooks_placed(data_dir, res.get("evidence_used") or [], label)
        generated.append({"company": j.get("company"), "role": j.get("role"), **res})
    run_obj["artifacts"]["generated_cvs"] = generated
    ok_cnt = sum(1 for g in generated if g.get("ok"))
    return "Generated %d/%d verified CV(s)" % (ok_cnt, len(qualified))


def _stage_form_preparation(data_dir, run_obj, opts):
    auto = automation.load_automation(data_dir)
    lvl = int(auto.get("level") or 2)
    prepare_forms = opts.get("prepare_forms")
    if prepare_forms is None:
        prepare_forms = lvl >= 3
    if not prepare_forms:
        return "Skipped (form preparation disabled for this run)"
    if (auto.get("permissions") or {}).get("fill_application_forms", "disabled") == "disabled":
        return "Skipped (fill_application_forms permission is disabled)"

    qualified = run_obj["artifacts"].get("qualified_jobs") or []
    if not qualified:
        return "No qualified jobs to prepare"

    cv_by_job = {(hfcore.norm(c.get("company") or ""), hfcore.norm(c.get("role") or "")): c
                 for c in run_obj["artifacts"].get("generated_cvs") or [] if c.get("ok")}
    res = prepare_forms_for_jobs(data_dir, qualified, cv_by_job, opts)
    if res.get("skipped"):
        return res["skipped"]
    run_obj["artifacts"]["prepared_forms"] = res["prepared"]
    if opts.get("use_agent"):
        import agent_workflows
        for it in res["prepared"]:
            if it.get("needs_you"):
                agent_workflows.run_application_prep_session(
                    data_dir,
                    {"company": it.get("company"), "role": it.get("role"), "url": it.get("url")},
                    cv_path=it.get("cv") or "",
                    runner=opts.get("agent_runner"),
                    registry_override=opts.get("registry_override"),
                    privacy=opts.get("privacy") or hfcore.settings(data_dir, hfcore.read_config()).get("PRIVACY", "local-only"),
                )
    return res["message"]


_APPLY_LINK_RE = re.compile(
    r"^\s*(?:easy\s+)?(?:apply|apply\s+(?:now|here|directly|externally|for\s+(?:this\s+)?(?:job|role|position)|on\s+\S+)|"
    r"solicitar|aplicar|inscribirme|postular(?:me)?)\b[^a-z]{0,3}$",
    re.I,
)
_OAUTH_APPLY_RE = re.compile(r"auth/linkedin|apply\s+with\s+linkedin|sign\s+in\s+with|\b(?:share|post\s+a\s+job|advertise)\b", re.I)
_APPLY_URL_RE = re.compile(r"/applications/new(?:\b|/|\?)|/apply(?:/|$|\?)", re.I)
_APPLY_TEXT_FALLBACK_RE = re.compile(r"\b(?:apply|aplicar|solicitar|postular)\b", re.I)
_SETTLE_SECONDS = 1.5  # pages that build their form with JavaScript need a moment before a second look


def _is_allowed_apply_href(href):
    if href.startswith("https://"):
        return True
    return bool(re.match(r"^http://(?:127\.0\.0\.1|localhost)(?::\d+)?(?:/|$)", href, re.I))


def _apply_link(page_data, visited=None):
    """A plain link to the real application page. Following a link is navigation, never a submit."""
    seen = visited or set()
    links = page_data.get("links") or []
    for ln in links:
        href = str(ln.get("href") or "").strip()
        text = str(ln.get("text") or "").strip()
        if not href or href in seen or not _is_allowed_apply_href(href):
            continue
        if _OAUTH_APPLY_RE.search(href) or _OAUTH_APPLY_RE.search(text):
            continue
        if _APPLY_LINK_RE.match(text):
            return href
    for ln in links:
        href = str(ln.get("href") or "").strip()
        text = str(ln.get("text") or "").strip()
        if not href or href in seen or not _is_allowed_apply_href(href):
            continue
        if _OAUTH_APPLY_RE.search(href) or _OAUTH_APPLY_RE.search(text):
            continue
        if _APPLY_URL_RE.search(href) and _APPLY_TEXT_FALLBACK_RE.search(text):
            return href
    return ""


def _form_stage(item):
    """What actually happened on this page, in one word. Opening a page is not preparing a form."""
    if item.get("status") == "manual_handoff":
        return item.get("stage") or "not_opened"
    if not item.get("form_fields_seen"):
        return "opened_no_form"
    if item["filled"] and not item["needs_you"]:
        return "filled"
    if item["filled"]:
        return "partially_filled"
    return "form_found"


def prepare_forms_for_jobs(data_dir, jobs, cv_by_job, opts=None):
    """Open each job's application page in the Agent Browser and fill only what the profile
    answers exactly. Never clicks Submit. Shared by the daily engine and by Nora.

    Returns {"prepared": [...], "message": str} or {"skipped": reason} when nothing could start."""
    opts = opts or {}
    qualified = jobs
    rt = browser_runtime.detect_runtime()
    if not rt.get("available") and not os.environ.get("HIREFRAME_BROWSER_WORKER"):
        return {"skipped": "Skipped (Playwright runtime unavailable)", "prepared": []}

    cdp_url = opts.get("cdp_url") or None
    req_auth = bool(opts.get("require_authenticated_browser", False))
    prof = profile_store.load_profile(data_dir)
    try:
        browser_runtime.BROWSER.start(
            data_dir,
            headless=bool(opts.get("headless", False)),
            agent_id="milo",
            cdp_url=cdp_url,
            require_authenticated=req_auth,
        )
    except browser_runtime.BrowserRuntimeError as e:
        return {"skipped": "Blocked (%s): %s" % (e.error_code, str(e)), "prepared": []}

    prepared = []
    browser_stopped_for_user = ""
    try:
        for idx, j in enumerate(qualified):
            url = j.get("url") or ""
            if not url:
                continue
            cv_e = cv_by_job.get((hfcore.norm(j.get("company") or ""), hfcore.norm(j.get("role") or "")), {})
            # Upload a finished document only: the PDF, else the tailored .docx. A Markdown draft is not an application CV.
            cv_rel = cv_e.get("pdf_path") or (cv_e.get("docx_path") if cv_e.get("docx_tailored") else "") or ""
            item = {
                "company": j.get("company"), "role": j.get("role"), "url": url, "final_url": url, "cv": cv_rel,
                "tab_index": None, "filled": [], "needs_you": [], "left_blank": [], "fields": [],
                "blocked_actions": ["submit_application"], "handoff": "", "status": "ready_for_user_review",
                "stage": "", "form_fields_seen": 0, "followed_link": "",
            }
            if browser_stopped_for_user:
                item["handoff"] = "Not attempted: the browser is waiting for you (%s). Open %s yourself." % (browser_stopped_for_user, url)
                item["status"] = "manual_handoff"
                item["stage"] = "not_attempted"
                prepared.append(item)
                continue
            try:
                tab_info = browser_runtime.BROWSER.new_tab(data_dir, url, actor="milo")
                item["tab_index"] = (tab_info.get("tab") or {}).get("tab_index", idx)
                insp = browser_runtime.BROWSER.inspect(data_dir, actor="milo")
            except browser_runtime.BrowserRuntimeError as e:
                item["handoff"] = "Could not open the page (%s). Open %s yourself." % (e.error_code, url)
                item["status"] = "manual_handoff"
                item["stage"] = "not_opened"
                prepared.append(item)
                continue
            sess = insp.get("session") or {}
            page_data = insp.get("inspection") or {}
            if sess.get("status") == "waiting_user":
                reason = sess.get("attention_reason") or "login or verification required"
                browser_stopped_for_user = reason
                item["handoff"] = "%s Nothing was filled. Complete it in the browser window, then fill this form yourself or run the preparation again." % reason
                item["status"] = "manual_handoff"
                item["stage"] = "needs_login"
                prepared.append(item)
                continue
            forms = _real_forms(page_data)
            visited = {url}
            if page_data.get("url"):
                item["final_url"] = page_data["url"]
                visited.add(page_data["url"])
            try:
                if not forms:  # the form may still be loading
                    time.sleep(_SETTLE_SECONDS)
                    page_data = browser_runtime.BROWSER.inspect(data_dir, actor="milo").get("inspection") or page_data
                    forms = _real_forms(page_data)
                for _hop in range(2):
                    if forms:
                        break
                    link = _apply_link(page_data, visited)
                    if not link:
                        break
                    visited.add(link)
                    browser_runtime.BROWSER.navigate(data_dir, link, actor="milo")
                    item["followed_link"] = link
                    item["final_url"] = link
                    time.sleep(_SETTLE_SECONDS)
                    insp2 = browser_runtime.BROWSER.inspect(data_dir, actor="milo")
                    if (insp2.get("session") or {}).get("status") == "waiting_user":
                        item["handoff"] = "%s Nothing was filled." % ((insp2.get("session") or {}).get("attention_reason") or "Login or verification required.")
                        item["status"], item["stage"] = "manual_handoff", "needs_login"
                        browser_stopped_for_user = (insp2.get("session") or {}).get("attention_reason") or "login required"
                        prepared.append(item)
                        break
                    page_data = insp2.get("inspection") or page_data
                    if page_data.get("url"):
                        item["final_url"] = page_data["url"]
                        visited.add(page_data["url"])
                    forms = _real_forms(page_data)
                if item["status"] == "manual_handoff" and item["stage"] == "needs_login":
                    continue
            except browser_runtime.BrowserRuntimeError as e:
                item["handoff"] = "The page opened but I could not continue (%s). Open %s yourself." % (e.error_code, item["final_url"])
                item["status"], item["stage"] = "manual_handoff", "opened_no_form"
                prepared.append(item)
                continue
            if not forms:
                item["handoff"] = ("The page opened, but I found no application form on it%s. Nothing was filled. Open %s and start the application yourself."
                                   % (" even after following its Apply link" if item["followed_link"] else "", item["final_url"]))
                item["status"], item["stage"] = "manual_handoff", "opened_no_form"
                prepared.append(item)
                continue
            for fm in forms:
                for f in fm.get("fields") or []:
                    if not f.get("selector"):
                        continue
                    if not f.get("is_submit"):
                        item["form_fields_seen"] += 1
                    m = form_mapper.map_field(f, prof, cv_path=cv_rel)
                    label = f.get("label") or f.get("name") or f.get("selector")
                    fidx = int(f.get("frame_index") or 0)
                    rec = {"label": label, "selector": f.get("selector"), "frame_index": fidx, "type": f.get("type"), "source": m["source"], "outcome": ""}
                    if m["action"] == "skip":
                        if m["kind"] == "submit":
                            continue
                        rec["outcome"] = "needs_you" if m["kind"] == "needs_you" else "left_blank"
                        rec["reason"] = m["reason"]
                        (item["needs_you"] if m["kind"] == "needs_you" else item["left_blank"]).append({"field": label, "reason": m["reason"]})
                        item["fields"].append(rec)
                        continue
                    try:
                        if m["action"] == "upload_cv":
                            up_res = browser_runtime.BROWSER.upload_file(data_dir, f["selector"], Path(data_dir) / m["value"], actor="milo", frame_index=fidx)
                            rdict = (up_res or {}).get("result") or {}
                            if rdict.get("verified") is False:
                                raise browser_runtime.BrowserRuntimeError("Upload verification failed", error_code="upload_verify_failed")
                            rec["action"] = "upload_cv"
                            rec["value"] = m["value"]
                        else:
                            fl_res = browser_runtime.BROWSER.fill(data_dir, f["selector"], m["value"], actor="milo", field_meta=f, frame_index=fidx)
                            rdict = (fl_res or {}).get("result") or {}
                            if rdict.get("verified") is False:
                                raise browser_runtime.BrowserRuntimeError("Post-fill verification mismatch", error_code="fill_verify_failed")
                            rec["action"] = "fill"
                            rec["value"] = m["value"]
                        rec["outcome"] = "filled"
                        item["filled"].append({"field": label, "source": m["source"]})
                    except browser_runtime.BrowserRuntimeError as e:
                        rec["outcome"] = "needs_you"
                        rec["reason"] = "could not fill (%s)" % e.error_code
                        item["needs_you"].append({"field": label, "reason": rec["reason"]})
                    item["fields"].append(rec)
            item["stage"] = _form_stage(item)
            prepared.append(item)
    finally:
        # The tabs must stay open for the person to review, so only stop a session we could not use.
        pass
    return {"prepared": prepared, "message": _forms_message(prepared)}


_SEARCH_FIELD_RE = re.compile(r"\b(?:search|buscar|filter|filtrar)\b", re.I)
_EMAIL_FIELD_RE = re.compile(r"\b(?:e-?mail|correo)\b", re.I)
_NEWSLETTER_HINT_RE = re.compile(r"\b(?:newsletter|subscribe|subscrib|alert|notify|sign\s*up|join)\b", re.I)


def _real_forms(page_data):
    """Forms that have at least one field to fill (a bare search box, newsletter box, or empty shell is not an application form)."""
    has_apply = bool(_apply_link(page_data))
    out = []
    for fm in page_data.get("forms") or []:
        fields = [f for f in fm.get("fields") or [] if not f.get("is_submit")]
        if not fields:
            continue
        if len(fields) == 1:
            f0 = fields[0]
            ftype = (f0.get("type") or "").lower()
            ftext = " ".join(str(f0.get(k) or "") for k in ("label", "name", "placeholder"))
            if ftype == "search" or _SEARCH_FIELD_RE.search(ftext):
                continue
            if ftype == "email" or _EMAIL_FIELD_RE.search(ftext):
                fm_meta = " ".join(str(fm.get(k) or "") for k in ("id", "action", "submit_text"))
                if has_apply or _NEWSLETTER_HINT_RE.search(fm_meta):
                    continue
        out.append(fm)
    return out


def _forms_message(prepared):
    n = len(prepared)
    stages = [p.get("stage") for p in prepared]
    opened = sum(1 for p in prepared if p.get("stage") not in ("not_opened", "not_attempted"))
    with_form = sum(1 for st in stages if st in ("form_found", "partially_filled", "filled"))
    filled = sum(len(p.get("filled") or []) for p in prepared)
    parts = ["Opened %d of %d application page(s)" % (opened, n),
             "found a form on %d" % with_form,
             "filled %d field(s)" % filled]
    manual = n - with_form
    if manual:
        parts.append("%d need you to continue by hand" % manual)
    return ", ".join(parts) + ". Nothing was submitted."


def _stage_record_and_notify(data_dir, run_obj, opts):
    data_dir = Path(data_dir)
    qualified = run_obj["artifacts"].get("qualified_jobs") or []
    cvs = run_obj["artifacts"].get("generated_cvs") or []
    forms = run_obj["artifacts"].get("prepared_forms") or []
    sources = run_obj["artifacts"].get("sources_checked") or []

    # Update the canonical tracker through tracker_cli (locking, backup, fingerprint,
    # duplicate handling). Never write tracker.csv rows directly here.
    added = 0
    updated = 0
    protected = 0
    tracker_rows = hfcore.read_csv(data_dir / "tracker.csv")
    row_status = {(hfcore.norm(r.get("company") or ""), hfcore.norm(r.get("role") or "")): (r.get("status") or "").strip().lower()
                  for r in tracker_rows}
    for idx, j in enumerate(qualified):
        company = (j.get("company") or "").strip()
        role = (j.get("role") or "").strip()
        if not company or not role:
            continue
        cur = row_status.get((hfcore.norm(company), hfcore.norm(role)))
        if cur is not None and cur not in _ENGINE_MAY_OVERWRITE:
            # The person already moved this listing on (applied, interview, closed...).
            protected += 1
            continue
        cv_e = cvs[idx] if idx < len(cvs) else {}
        cv_rel = cv_e.get("docx_path") or cv_e.get("md_path") or ""
        assessment = j.get("assessment") or {}
        fields = {
            "status": "shortlisted",
            "score": str(j.get("score") or ""),
            "gate_result": j.get("gate_result") or "pass",
            "notes": assessment.get("match") or "",
            "cv_version": cv_rel,
            "url": j.get("url") or "",
        }
        res = _tracker_cmd(data_dir, "update", company, role, **fields)
        if res.get("ok"):
            updated += 1
        else:
            res2 = _tracker_cmd(data_dir, "add", company, role,
                                source=j.get("source") or "daily-engine",
                                date_found=date.today().isoformat(), **fields)
            if res2.get("ok"):
                added += 1

    # Rejected / unshortlisted listings must not vanish: make sure each one has a row
    # (with its reason) in the canonical tracker. Rows scout already wrote are left alone.
    rej_logged = 0
    existing = hfcore.read_csv(data_dir / "tracker.csv")
    known_urls = {cache_store.normalize_url(r.get("url") or "") for r in existing if r.get("url")}
    known_pairs = {(hfcore.norm(r.get("company") or ""), hfcore.norm(r.get("role") or "")) for r in existing}
    for r in run_obj["artifacts"].get("rejected") or []:
        co, ro = r.get("company") or "", r.get("role") or ""
        if not co or not ro:
            continue
        if (hfcore.norm(co), hfcore.norm(ro)) in known_pairs or (r.get("url") and cache_store.normalize_url(r["url"]) in known_urls):
            continue
        res = _tracker_cmd(data_dir, "add", co, ro, status=r.get("tracker_status") or "gated",
                           source=r.get("source") or "daily-engine", url=r.get("url") or "",
                           date_found=date.today().isoformat(), gate_result=r.get("reason") or "",
                           notes="rejected at %s: %s" % (r.get("stage"), r.get("reason")))
        if res.get("ok"):
            rej_logged += 1
            known_pairs.add((hfcore.norm(co), hfcore.norm(ro)))
    run_obj["artifacts"]["rejected_logged"] = rej_logged

    # shortlist.csv is a derived output; write it directly with CV paths.
    sl_rows = []
    for idx, j in enumerate(qualified):
        cv_e = cvs[idx] if idx < len(cvs) else {}
        assessment = j.get("assessment") or {}
        sl_rows.append({
            "company": j.get("company") or "", "role": j.get("role") or "", "url": j.get("url") or "",
            "score": j.get("score") or "", "gate_result": j.get("gate_result") or "",
            "match": assessment.get("match") or "", "gap": assessment.get("gap") or "",
            "scorer": assessment.get("scorer") or "", "cv": cv_e.get("docx_path") or cv_e.get("md_path") or "",
            "status": "ready to review", "skills_missing": assessment.get("skills_missing") or "",
        })
    hfcore.write_csv(data_dir / "shortlist.csv", sl_rows,
                     ["company", "role", "url", "score", "gate_result", "match", "gap", "scorer", "cv", "status", "skills_missing"])

    # today.json drives the dashboard; keep it compatible with the legacy daily run.
    cfg = hfcore.settings(data_dir, hfcore.read_config())
    rows = hfcore.read_csv(data_dir / "tracker.csv")
    rem = hireframe.reminders(rows, cfg, data_dir)
    sit = perspective.situation(rows)
    persp = perspective.pick(cfg.get("PHILOSOPHY", "auto"), sit, cfg.get("LANG", "en"),
                             [x for x in (cfg.get("AVOID") or "").split(",") if x], ctx=perspective.dream_context(rows))
    top = []
    for idx, j in enumerate(qualified):
        cv_e = cvs[idx] if idx < len(cvs) else {}
        assessment = j.get("assessment") or {}
        top.append({
            "company": j.get("company") or "", "role": j.get("role") or "", "url": j.get("url") or "",
            "date_found": date.today().isoformat(), "is_new_today": True,
            "score": j.get("score") or "", "gate_result": j.get("gate_result") or "",
            "match": assessment.get("match") or "", "gap": assessment.get("gap") or "",
            "scorer": assessment.get("scorer") or "", "cv": cv_e.get("docx_path") or cv_e.get("md_path") or "",
            "status": "ready to review", "skills_missing": assessment.get("skills_missing") or "",
        })
    today = {
        "date": date.today().isoformat(), "generated": datetime.now().strftime("%Y-%m-%d %H:%M"),
        "mode": "engine", "shortlist_by": "engine", "scorer": "engine", "agent": cfg.get("AGENT"),
        "model": "%s %s" % (cfg.get("MODEL_PROVIDER"), cfg.get("MODEL") or ""), "privacy": cfg.get("PRIVACY"),
        "setup_needed": False, "new_listings": len(qualified),
        "source_errors": run_obj["artifacts"].get("scout_errors", []),
        "discovery_report": run_obj["artifacts"].get("discovery_report"),
        "top": top, "reminders": rem, "skills_to_check": hireframe.skills_to_check(data_dir),
        "perspective": persp,
    }
    hfcore.write_text_atomic(data_dir / "today.json", json.dumps(today, indent=2, ensure_ascii=False) + "\n")

    usg = usage.summarize_usage(data_dir)
    rep_dir = data_dir / "reports"
    rep_dir.mkdir(parents=True, exist_ok=True)
    rep_rel = "reports/daily-report-%s-%s.md" % (date.today().isoformat(), run_obj["id"])
    blocked_sources = [s["name"] for s in sources if s.get("status") != "ok"]
    lines = [
        "# Hireframe Daily Report — %s" % date.today().isoformat(),
        "",
        "- **Qualified opportunities:** %d" % len(qualified),
        "- **CVs generated:** %d" % sum(1 for c in cvs if c.get("ok")),
        "- **Applications prepared for review:** %d" % len(forms),
        "- **Tracker rows updated/added:** %d/%d" % (updated, added),
        "- **Blocked/failed sources:** %s" % (", ".join(blocked_sources) if blocked_sources else "None"),
        "- **Total runs recorded:** %d" % (usg.get("efficiency") or {}).get("total_runs", 0),
        "",
    ]
    for f in forms:
        lines.append("- **%s (%s):** %s" % (
            f.get("company"), f.get("role"),
            f.get("handoff") or ("tab %s, %d field(s) filled, %d need you. Submit is yours." % (
                f.get("tab_index"), len(f.get("filled") or []), len(f.get("needs_you") or [])))))
    if run_obj["artifacts"].get("rejected"):
        lines += ["", "## Not shortlisted", ""]
        for r in run_obj["artifacts"]["rejected"][:50]:
            lines.append("- %s, %s: %s" % (r.get("company"), r.get("role"), r.get("reason")))
    if run_obj.get("warnings") or run_obj["artifacts"].get("scout_errors"):
        lines += ["", "## Needs attention", ""] + ["- %s" % w for w in _collect_warnings(run_obj)]
    hfcore.write_text_atomic(data_dir / rep_rel, "\n".join(lines) + "\n")

    for f in forms:
        review_queue.add_prepared(data_dir, f, run_id=run_obj["id"])
    run_obj["artifacts"]["report_path"] = rep_rel
    run_obj["artifacts"]["tracker_protected"] = protected
    run_obj["artifacts"]["tracker_added"] = added
    run_obj["artifacts"]["tracker_updated"] = updated
    hfcore.log(data_dir, "reception", "daily engine completed",
               "updated=%d added=%d cvs=%d forms=%d" % (updated, added, len(cvs), len(forms)), rep_rel)
    return "Recorded %d tracker row(s) (%d updated, %d added) and wrote %s" % (updated + added, updated, added, rep_rel)


def _collect_warnings(run_obj):
    """Partial-success reporting: things that did not fail the run but need attention."""
    a = run_obj["artifacts"]
    out = []
    for src in a.get("sources_checked") or []:
        if src.get("status") not in (None, "ok"):
            why = "login wall" if src.get("login_wall") else ("rate limited" if src.get("rate_limited") else (src.get("error") or src.get("status")))
            out.append("source %s: %s" % (src.get("name"), why))
    for e in a.get("scout_errors") or []:
        out.append("discovery: %s" % e)
    for g in a.get("generated_cvs") or []:
        if not g.get("ok"):
            out.append("CV for %s / %s not generated: %s" % (g.get("company"), g.get("role"), g.get("error") or "; ".join(g.get("fact_errors") or []) or "failed"))
    fp = (run_obj["stages"].get("form_preparation") or {}).get("summary") or ""
    if fp.startswith("Blocked"):
        out.append("form preparation: " + fp)
    for f in a.get("prepared_forms") or []:
        if f.get("status") == "manual_handoff":
            out.append("%s: manual handoff. %s" % (f.get("company"), f.get("handoff")))
        elif f.get("needs_you"):
            out.append("%s: %d field(s) need you" % (f.get("company"), len(f["needs_you"])))
    return out


def _execute_from_stage(data_dir, run_obj, mock_sources=None, mock_candidates=None, stop_after_stage=None):
    opts = run_obj.get("options") or {}
    run_obj["pid"] = os.getpid()
    for st_name in STAGES:
        if run_obj["stages"][st_name]["status"] == "completed":
            continue
        run_obj["stages"][st_name]["status"] = "running"
        run_obj["stages"][st_name]["started_at"] = _now()
        _save_run(data_dir, run_obj)
        try:
            if st_name == "preflight":
                summary = _stage_preflight(data_dir, run_obj, opts)
            elif st_name == "discover":
                summary = _stage_discover(data_dir, run_obj, mock_sources=mock_sources, mock_candidates=mock_candidates)
            elif st_name == "verify_filter":
                summary = _stage_verify_filter(data_dir, run_obj)
            elif st_name == "fit_assessment":
                summary = _stage_fit_assessment(data_dir, run_obj)
            elif st_name == "cv_generation":
                summary = _stage_cv_generation(data_dir, run_obj, opts)
            elif st_name == "form_preparation":
                summary = _stage_form_preparation(data_dir, run_obj, opts)
            elif st_name == "record_and_notify":
                summary = _stage_record_and_notify(data_dir, run_obj, opts)
            else:
                summary = "Done"
            run_obj["stages"][st_name]["status"] = "completed"
            run_obj["stages"][st_name]["summary"] = summary
            run_obj["stages"][st_name]["finished_at"] = _now()
            _save_run(data_dir, run_obj)
            if stop_after_stage == st_name:
                run_obj["status"] = "interrupted"
                run_obj["error"] = "Interrupted after stage %s" % st_name
                return _save_run(data_dir, run_obj)
        except Exception as e:
            run_obj["stages"][st_name]["status"] = "failed"
            run_obj["stages"][st_name]["error"] = str(e)[:240]
            run_obj["status"] = "failed"
            run_obj["error"] = str(e)[:240]
            run_obj["outcome"] = "failed"
            browser_runtime.BROWSER.stop_all()
            _notify_end(data_dir, run_obj, opts)
            return _save_run(data_dir, run_obj)

    run_obj["status"] = "completed"
    run_obj["completed_at"] = _now()
    run_obj["warnings"] = _collect_warnings(run_obj)
    run_obj["outcome"] = "completed_with_warnings" if run_obj["warnings"] else "completed"
    _notify_end(data_dir, run_obj, opts)
    return _save_run(data_dir, run_obj)


def _notify_end(data_dir, run_obj, opts):
    """The only place a run tells the person anything: once, when it ends, through notifier (preferences, dedupe, privacy)."""
    if opts.get("send_notification", True):
        run_obj["artifacts"]["notification_sent"] = notifier.notify_run(data_dir, run_obj)


@contextlib.contextmanager
def _exclusive(data_dir):
    """Hold the workspace's engine slot (thread guard + cross-process lock) or raise
    EngineBusy at once. Never waits, so a scheduled run cannot pile up behind a manual one."""
    data_dir = Path(data_dir)
    key = str(data_dir.resolve())
    with _RUN_LOCK:
        if key in _ACTIVE_DATA_DIRS:
            raise EngineBusy("A daily engine run is already active for this workspace.")
        _ACTIVE_DATA_DIRS.add(key)
    try:
        with hfcore.try_locked_file(_engine_lock(data_dir)) as got:
            if not got:
                raise EngineBusy("A daily engine run is already active for this workspace (another process).")
            yield
    finally:
        with _RUN_LOCK:
            _ACTIVE_DATA_DIRS.discard(key)


def run_daily(data_dir, trigger="user", options=None, mock_sources=None, mock_candidates=None, stop_after_stage=None, run_id=None):
    data_dir = Path(data_dir)
    with _exclusive(data_dir):
        _recover_stale_unlocked(data_dir)
        run_obj = _new_run(run_id, trigger, options)
        _save_run(data_dir, run_obj)
        return _execute_from_stage(
            data_dir, run_obj, mock_sources=mock_sources, mock_candidates=mock_candidates, stop_after_stage=stop_after_stage,
        )


def resume_run(data_dir, run_id, mock_sources=None, mock_candidates=None):
    data_dir = Path(data_dir)
    run_obj = get_run(data_dir, run_id)
    if not run_obj:
        raise LookupError("Daily run not found: %s" % run_id)
    if run_obj.get("status") == "completed":
        raise ValueError("Daily run %s is already completed; nothing to resume." % run_id)
    with _exclusive(data_dir):
        run_obj["status"] = "running"
        run_obj["error"] = ""
        run_obj["outcome"] = ""
        run_obj.setdefault("resumed", []).append(_now())
        _save_run(data_dir, run_obj)
        return _execute_from_stage(data_dir, run_obj, mock_sources=mock_sources, mock_candidates=mock_candidates)


# ---------------------------------------------------------------- recovery and status
def _recover_stale_unlocked(data_dir):
    """Call only while holding the engine slot: any run still marked running/stage running
    belongs to a process that died. Mark it interrupted so it can be resumed."""
    fixed = []
    for r in list_runs(data_dir, limit=50):
        if r.get("status") != "running":
            continue
        r["status"] = "interrupted"
        r["error"] = "Process ended before the run finished (crash, power loss or kill)."
        r["outcome"] = "interrupted"
        for st in r["stages"].values():
            if st.get("status") == "running":
                st["status"] = "pending"
        _save_run(data_dir, r)
        fixed.append(r["id"])
    return fixed


def recover_stale(data_dir):
    """Public: repair crashed runs when nobody is running; no-op when a run is live."""
    try:
        with _exclusive(data_dir):
            return _recover_stale_unlocked(data_dir)
    except EngineBusy:
        return []


def latest_resumable(data_dir, today_only=False):
    for r in list_runs(data_dir, limit=50):
        if r.get("status") in ("interrupted", "failed"):
            if today_only and not (r.get("created_at") or "").startswith(date.today().isoformat()):
                continue
            return r
        if r.get("status") == "completed":
            # Newer completed run supersedes older interrupted ones.
            return None
    return None


def _funnel(run_obj):
    a = run_obj.get("artifacts") or {}
    cvs = [c for c in (a.get("generated_cvs") or []) if c.get("ok")]
    return {
        "discovered": len(a.get("candidates_raw") or []) + len(a.get("scout_gated") or []),
        "evaluated": len(a.get("verified_candidates") or []),
        "shortlisted": len(a.get("qualified_jobs") or []),
        "prepared": len(cvs),
        "ready_for_review": len([f for f in (a.get("prepared_forms") or []) if f.get("status") == "ready_for_user_review"]),
        "manual_handoff": len([f for f in (a.get("prepared_forms") or []) if f.get("status") == "manual_handoff"]),
        "rejected": len(a.get("rejected") or []),
        # The engine never reviews or submits. These are owned by the person.
        "reviewed": 0,
        "submitted": 0,
    }


def summarize_run(run_obj):
    if not run_obj:
        return None
    stages = run_obj.get("stages") or {}
    done = [n for n in STAGES if (stages.get(n) or {}).get("status") == "completed"]
    cur = next((n for n in STAGES if (stages.get(n) or {}).get("status") in ("running", "failed")), "")
    a = run_obj.get("artifacts") or {}
    return {
        "id": run_obj.get("id"), "trigger": run_obj.get("trigger"), "status": run_obj.get("status"),
        "outcome": run_obj.get("outcome") or run_obj.get("status"),
        "created_at": run_obj.get("created_at"), "updated_at": run_obj.get("updated_at"),
        "completed_at": run_obj.get("completed_at"), "error": run_obj.get("error") or "",
        "warnings": run_obj.get("warnings") or [],
        "progress": {"done": len(done), "total": len(STAGES), "current": cur, "stages": {
            n: {"status": (stages.get(n) or {}).get("status"), "summary": (stages.get(n) or {}).get("summary") or "",
                "error": (stages.get(n) or {}).get("error") or ""} for n in STAGES}},
        "funnel": _funnel(run_obj),
        "sources": a.get("sources_checked") or [],
        "sources_checked": a.get("sources_checked") or [],
        "shortlist": [{"company": j.get("company"), "role": j.get("role"), "score": j.get("score"), "url": j.get("url"),
                       "source": j.get("source"), "gate_result": j.get("gate_result"),
                       "evidence": (j.get("assessment") or {}).get("match") or ""} for j in (a.get("qualified_jobs") or [])],
        "rejected": a.get("rejected") or [],
        "needs_url": a.get("needs_url") or [],
        "cvs": [{"company": c.get("company"), "role": c.get("role"), "ok": bool(c.get("ok")),
                 "path": c.get("docx_path") or c.get("md_path") or "", "pdf": c.get("pdf_path") or "",
                 "error": c.get("error") or "; ".join(c.get("fact_errors") or [])} for c in (a.get("generated_cvs") or [])],
        "prepared_forms": a.get("prepared_forms") or [],
        "report_path": a.get("report_path") or "",
        "resumable": run_obj.get("status") in ("interrupted", "failed"),
        "resumed": run_obj.get("resumed") or [],
    }


def merge_adaptive_results(data_dir, ingested, source_report):
    """Merge adaptive discovery results into the latest run so Dashboard reflects them immediately."""
    data_dir = Path(data_dir)
    runs = list_runs(data_dir, limit=1)
    if not runs:
        return None
    run_obj = runs[0]
    a = run_obj.setdefault("artifacts", {})
    checked = [s for s in (a.get("sources_checked") or []) if (s.get("name") or "").lower() != (source_report.get("name") or "").lower()]
    checked.append(source_report)
    a["sources_checked"] = checked
    q = list(a.get("qualified_jobs") or [])
    q.extend(ingested.get("shortlist") or [])
    a["qualified_jobs"] = q
    rej = list(a.get("rejected") or [])
    rej.extend(ingested.get("rejected") or [])
    a["rejected"] = rej
    nu = list(a.get("needs_url") or [])
    nu.extend(ingested.get("needs_url") or [])
    a["needs_url"] = nu
    _save_run(data_dir, run_obj)
    return run_obj


def engine_status(data_dir, next_run=None, history=10):
    """Everything the dashboard and `hireframe daily --status` need, in one honest payload."""
    data_dir = Path(data_dir)
    recover_stale(data_dir)
    runs = list_runs(data_dir, limit=max(history, 20))
    busy = False
    try:
        with _exclusive(data_dir):
            pass
    except EngineBusy:
        busy = True
    live = next((r for r in runs if r.get("status") == "running"), None) if busy else None
    last = next((r for r in runs if r.get("status") in ("completed", "failed", "interrupted")), None)
    resumable = latest_resumable(data_dir)
    state = "running" if busy else ("needs_attention" if resumable else "idle")
    last_sum = summarize_run(last)
    try:
        import adaptive_discovery
        adaptive = adaptive_discovery.build_adaptive_plan(data_dir, last_sum)
    except Exception:
        adaptive = {"coverage": "empty", "summary": "", "summary_es": "", "sources": [], "actions": []}
    return {
        "state": state,
        "current": summarize_run(live),
        "last_run": last_sum,
        "adaptive": adaptive,
        "resumable_run_id": resumable["id"] if resumable else "",
        "next_run": next_run or "",
        "history": [{"id": r["id"], "trigger": r.get("trigger"), "status": r.get("status"), "outcome": r.get("outcome") or r.get("status"),
                     "created_at": r.get("created_at"), "completed_at": r.get("completed_at"),
                     "funnel": _funnel(r), "error": r.get("error") or ""} for r in runs[:history]],
        "boundaries": {
            "autonomous": ["discover", "filter", "score", "prepare CVs", "organise tracker", "prepare forms"],
            "needs_your_approval": ["submit any application", "accept legal declarations", "answer judgement questions",
                                    "send messages", "create accounts"],
        },
    }


# ---------------------------------------------------------------- scheduled entry point
def network_available(timeout=3.0):
    forced = os.environ.get("HIREFRAME_ASSUME_ONLINE")  # test hook: "1" online, "0" offline
    if forced in ("0", "1"):
        return forced == "1"
    for host in (("1.1.1.1", 53), ("8.8.8.8", 53)):
        try:
            with socket.create_connection(host, timeout=timeout):
                return True
        except OSError:
            continue
    return False


def _event(data_dir, kind, detail):
    p = _runs_dir(data_dir) / "schedule-events.jsonl"
    p.parent.mkdir(parents=True, exist_ok=True)
    with hfcore.locked_file(p):
        with open(p, "a", encoding="utf-8") as f:
            f.write(json.dumps({"at": _now(), "event": kind, "detail": detail}, ensure_ascii=False) + "\n")
    hfcore.log(data_dir, "scheduler", "scheduled daily run: " + kind, detail[:200])


def run_scheduled(data_dir, options=None, online_check=None):
    """What the OS scheduler calls. Same engine as a manual run, plus the rules a
    unattended job needs: no overlap, no repeat after a good run today, resume
    today's interrupted run, and wait for the network instead of failing."""
    data_dir = Path(data_dir)
    online_check = online_check or network_available
    today = date.today().isoformat()
    for r in list_runs(data_dir, limit=20):
        if r.get("status") == "completed" and (r.get("created_at") or "").startswith(today):
            _event(data_dir, "skipped", "run %s already completed today" % r["id"])
            return {"status": "skipped", "reason": "already_done_today", "run_id": r["id"]}
    recover_stale(data_dir)
    if not online_check():
        _event(data_dir, "deferred", "no network connection; will run at the next trigger")
        return {"status": "deferred", "reason": "offline"}
    try:
        res_run = latest_resumable(data_dir, today_only=True)
        if res_run:
            _event(data_dir, "resuming", res_run["id"])
            res = resume_run(data_dir, res_run["id"])
        else:
            res = run_daily(data_dir, trigger="scheduled", options=options)
    except EngineBusy as e:
        _event(data_dir, "skipped", "overlap: " + str(e))
        return {"status": "skipped", "reason": "already_running"}
    _event(data_dir, res.get("outcome") or res.get("status"), "run %s" % res.get("id"))
    return res
