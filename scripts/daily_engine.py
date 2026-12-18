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
import tempfile
import threading
import uuid
from datetime import date, datetime
from pathlib import Path

import automation
import browser_runtime
import cache_store
import cv_generator
import hfcore
import hireframe
import perspective
import profile_store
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

_RUN_LOCK = threading.Lock()
_ACTIVE_DATA_DIRS = set()


def _tracker_cmd(data_dir, action, company, role, **fields):
    """Call the canonical tracker CLI (add/update) in-process, capturing its JSON result.

    Keeps every tracker mutation behind tracker_cli's locking, backup, fingerprint
    and duplicate handling instead of writing tracker.csv directly.
    """
    argv = [action, "--data", str(data_dir), "--company", company, "--role", role, "--actor", "daily-engine"]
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
    raw = (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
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
            "tracker_added": 0,
            "notification_sent": False,
        },
        "error": "",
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
    res = scout_feeds.run(data_dir, cfg)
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
    skipped_dups = 0
    gated_out = 0
    for j in raw_jobs:
        co = (j.get("company") or "").strip()
        ro = (j.get("role") or "").strip()
        url_norm = cache_store.normalize_url(j.get("url") or "")
        pair = (hfcore.norm(co), hfcore.norm(ro))
        if hfcore.norm(co) in never_apply:
            gated_out += 1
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
    return "%d verified (%d duplicate(s) skipped, %d gated)" % (len(verified), skipped_dups, gated_out)


def _stage_fit_assessment(data_dir, run_obj):
    verified = run_obj["artifacts"].get("verified_candidates") or []
    auto = automation.load_automation(data_dir)
    cons = auto.get("constraints") or {}
    min_score = float(cons.get("min_score_threshold") or 3.5)
    max_apps = int(cons.get("max_daily_applications") or 5)

    qualified = []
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
        }
        if s >= min_score:
            qualified.append(entry)
    qualified.sort(key=lambda x: -float(x.get("score") or 0))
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

    rt = browser_runtime.detect_runtime()
    if not rt.get("available") and not os.environ.get("HIREFRAME_BROWSER_WORKER"):
        return "Skipped (Playwright runtime unavailable)"

    cdp_url = opts.get("cdp_url") or None
    req_auth = bool(opts.get("require_authenticated_browser", False))
    prof = profile_store.load_profile(data_dir)
    cvs = run_obj["artifacts"].get("generated_cvs") or []

    try:
        browser_runtime.BROWSER.start(
            data_dir,
            headless=bool(opts.get("headless", False)),
            agent_id="milo",
            cdp_url=cdp_url,
            require_authenticated=req_auth,
        )
    except browser_runtime.BrowserRuntimeError as e:
        return "Blocked (%s): %s" % (e.error_code, str(e))

    prepared = []
    for idx, j in enumerate(qualified):
        url = j.get("url") or ""
        if not url:
            continue
        tab_info = browser_runtime.BROWSER.new_tab(data_dir, url, actor="milo")
        insp = browser_runtime.BROWSER.inspect(data_dir, actor="milo")
        sess = insp.get("session") or {}
        page_data = insp.get("inspection") or {}
        filled = []
        needs_user = []
        blocked_actions = ["submit_application"]

        if sess.get("status") == "waiting_user":
            needs_user.append(sess.get("attention_reason") or "Login or verification required")
        else:
            cv_entry = cvs[idx] if idx < len(cvs) else {}
            cv_rel = cv_entry.get("docx_path") or cv_entry.get("md_path") or ""
            for fm in page_data.get("forms") or []:
                for f in fm.get("fields") or []:
                    sel = f.get("selector") or ""
                    if not sel or f.get("is_submit"):
                        continue
                    if browser_runtime.is_sensitive_field(sel, f) or browser_runtime.is_judgement_field(sel, f):
                        needs_user.append(f.get("label") or f.get("name") or sel)
                        continue
                    ftype = (f.get("type") or "").lower()
                    if ftype == "file" and cv_rel:
                        try:
                            browser_runtime.BROWSER.upload_file(data_dir, sel, Path(data_dir) / cv_rel, actor="milo")
                            filled.append("cv_upload")
                        except browser_runtime.BrowserRuntimeError as e:
                            needs_user.append("CV upload (%s)" % e)
                        continue
                    lbl = ("%s %s" % (f.get("name") or "", f.get("label") or "")).lower()
                    val = ""
                    if "email" in lbl:
                        val = prof.get("email") or ""
                    elif "name" in lbl:
                        val = prof.get("name") or ""
                    elif "location" in lbl or "city" in lbl:
                        val = prof.get("location") or prof.get("based_in") or ""
                    elif "linkedin" in lbl:
                        val = prof.get("linkedin") or ""
                    elif "portfolio" in lbl or "website" in lbl:
                        val = prof.get("portfolio") or ""
                    if val:
                        try:
                            browser_runtime.BROWSER.fill(data_dir, sel, val, actor="milo", field_meta=f)
                            filled.append(f.get("name") or sel)
                        except browser_runtime.BrowserRuntimeError as e:
                            needs_user.append(str(e))
                    elif f.get("required"):
                        needs_user.append(f.get("label") or f.get("name") or sel)

        prepared.append({
            "company": j.get("company"),
            "role": j.get("role"),
            "url": url,
            "tab_index": (tab_info.get("tab") or {}).get("tab_index", idx),
            "filled_fields": filled,
            "fields_needing_user": needs_user,
            "blocked_actions": blocked_actions,
            "status": "ready_for_user_review",
        })
    run_obj["artifacts"]["prepared_forms"] = prepared
    return "Prepared %d application tab(s) (stopped before Submit)" % len(prepared)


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
    for idx, j in enumerate(qualified):
        company = (j.get("company") or "").strip()
        role = (j.get("role") or "").strip()
        if not company or not role:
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
        lines.append("- **%s (%s):** tab %s · waiting user on: %s" % (
            f.get("company"), f.get("role"), f.get("tab_index"), ", ".join(f.get("fields_needing_user") or []) or "manual Submit"
        ))
    hfcore.write_text_atomic(data_dir / rep_rel, "\n".join(lines) + "\n")

    notified = False
    if opts.get("send_notification", True):
        msg = "%d opportunities, %d CVs, %d forms ready for review." % (
            len(qualified), sum(1 for c in cvs if c.get("ok")), len(forms)
        )
        hireframe.notify(cfg, "Hireframe Daily Run", msg)
        notified = True

    run_obj["artifacts"]["report_path"] = rep_rel
    run_obj["artifacts"]["tracker_added"] = added
    run_obj["artifacts"]["tracker_updated"] = updated
    run_obj["artifacts"]["notification_sent"] = notified
    hfcore.log(data_dir, "reception", "daily engine completed",
               "updated=%d added=%d cvs=%d forms=%d" % (updated, added, len(cvs), len(forms)), rep_rel)
    return "Recorded %d tracker row(s) (%d updated, %d added) and wrote %s" % (updated + added, updated, added, rep_rel)


def _execute_from_stage(data_dir, run_obj, mock_sources=None, mock_candidates=None, stop_after_stage=None):
    opts = run_obj.get("options") or {}
    for st_name in STAGES:
        if run_obj["stages"][st_name]["status"] == "completed":
            continue
        run_obj["stages"][st_name]["status"] = "running"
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
            return _save_run(data_dir, run_obj)

    run_obj["status"] = "completed"
    run_obj["completed_at"] = _now()
    return _save_run(data_dir, run_obj)


def run_daily(data_dir, trigger="user", options=None, mock_sources=None, mock_candidates=None, stop_after_stage=None, run_id=None):
    data_dir = Path(data_dir)
    key = str(data_dir.resolve())
    with _RUN_LOCK:
        if key in _ACTIVE_DATA_DIRS:
            raise RuntimeError("A daily engine run is already active for this workspace.")
        _ACTIVE_DATA_DIRS.add(key)
    try:
        # Cross-process serialization: a second process on the same workspace blocks
        # here until the first finishes, so two runs never execute at once.
        with hfcore.locked_file(_engine_lock(data_dir)):
            run_obj = _new_run(run_id, trigger, options)
            _save_run(data_dir, run_obj)
            return _execute_from_stage(
                data_dir,
                run_obj,
                mock_sources=mock_sources,
                mock_candidates=mock_candidates,
                stop_after_stage=stop_after_stage,
            )
    finally:
        with _RUN_LOCK:
            _ACTIVE_DATA_DIRS.discard(key)


def resume_run(data_dir, run_id, mock_sources=None, mock_candidates=None):
    data_dir = Path(data_dir)
    run_obj = get_run(data_dir, run_id)
    if not run_obj:
        raise LookupError("Daily run not found: %s" % run_id)
    key = str(data_dir.resolve())
    with _RUN_LOCK:
        if key in _ACTIVE_DATA_DIRS:
            raise RuntimeError("A daily engine run is already active for this workspace.")
        _ACTIVE_DATA_DIRS.add(key)
    try:
        with hfcore.locked_file(_engine_lock(data_dir)):
            run_obj["status"] = "running"
            run_obj["error"] = ""
            _save_run(data_dir, run_obj)
            return _execute_from_stage(data_dir, run_obj, mock_sources=mock_sources, mock_candidates=mock_candidates)
    finally:
        with _RUN_LOCK:
            _ACTIVE_DATA_DIRS.discard(key)
