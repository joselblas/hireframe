#!/usr/bin/env python3
"""Workflows Nora runs for multi-step goals. Standard library only, Python 3.8+.

Each function does one stage of a goal and hands the item list to the next stage. They reuse the
existing implementations: tracker rows and scores written by Scout, liveness.py, cv_generator,
daily_engine.prepare_forms_for_jobs (Agent Browser + form_mapper), review_queue and tracker_cli.

Rules that hold in every function here
  - Nothing is invented: only tracker rows that exist are ever selected. If fewer than requested
    qualify, the real number is reported; thresholds are never lowered to reach the count.
  - Nothing is submitted. Applications end in the review queue; approval is a human action.
  - A tracker status the person set (applied, interview, offer...) is never overwritten.
"""
import re
from datetime import date
from pathlib import Path

import automation
import browser_runtime
import cv_generator
import daily_engine
import hfcore
import profile_store
import review_queue
import workspace_discovery

# Replaceable in tests so no network is touched.
def _liveness_check(url):
    import liveness
    return liveness.check(url)


LIVENESS_CHECK = _liveness_check

_OPEN_STATUSES = {"", "new", "found", "shortlisted", "ready to review"}
_MAX_DEFAULT = 3


def _num(v):
    try:
        return float(str(v).replace(",", ".").strip())
    except (TypeError, ValueError):
        return None


def _key(company, role):
    return (hfcore.norm(company or ""), hfcore.norm(role or ""))


def _salary_figure(text):
    """Largest number in a salary string (k handled). None when nothing stated: pay is never guessed."""
    best = None
    for m in re.finditer(r"(\d[\d.,]*)\s*(k)?", str(text or ""), re.I):
        raw = m.group(1).replace(",", "").replace(".", "") if len(m.group(1)) > 4 else m.group(1).replace(",", "")
        v = _num(raw)
        if v is None:
            continue
        if m.group(2):
            v *= 1000
        best = v if best is None or v > best else best
    return best


def rank_opportunities(data_dir, params):
    """Select the strongest real opportunities under the user's own constraints."""
    data_dir = Path(data_dir)
    auto = automation.load_automation(data_dir)
    cons = auto.get("constraints") or {}
    min_score = float(cons.get("min_score_threshold") or 3.5)
    max_apps = int(cons.get("max_daily_applications") or 5)
    prof = profile_store.load_profile(data_dir)
    never = {hfcore.norm(x) for x in (prof.get("never_apply") or []) if x}
    rows = hfcore.read_csv(data_dir / "tracker.csv")

    # One job the person picked on a card, or a direct URL they pasted in chat.
    pick = params.get("pick") if isinstance(params.get("pick"), dict) else None
    direct_url = (params.get("url") or "").strip()
    if direct_url and not pick:
        matched = None
        for src_list in (params.get("previous_selection") or [], rows):
            for r in src_list:
                co = (r.get("company") or "").strip()
                ro = (r.get("role") or "").strip()
                ru = (r.get("url") or "").strip()
                if ru == direct_url or (params.get("company") and hfcore.norm(params.get("company")) in hfcore.norm(co + " " + ro)):
                    matched = r
                    break
            if matched:
                break
        if matched:
            co = (matched.get("company") or params.get("company") or "Company").strip()
            ro = (matched.get("role") or params.get("role") or "Application").strip()
            it = {
                "company": co, "role": ro, "url": direct_url, "listing_url": (matched.get("url") or "").strip(),
                "score": _num(matched.get("score")), "gate_result": matched.get("gate_result") or "",
                "location": matched.get("location") or "", "salary": matched.get("salary") or "",
                "match": matched.get("match") or "", "gap": matched.get("gap") or "",
                "status_before": (matched.get("status") or "").strip().lower(),
                "reasons": ["you provided this link"], "uncertainties": [],
            }
        else:
            from urllib.parse import urlparse
            host = (urlparse(direct_url).hostname or "Company").replace("www.", "")
            it = {
                "company": (params.get("company") or host).strip(), "role": (params.get("role") or "Application").strip(),
                "url": direct_url, "score": None, "gate_result": "", "location": "", "salary": "",
                "match": "", "gap": "", "status_before": "", "reasons": ["you provided this link"], "uncertainties": [],
            }
        return {
            "ok": True, "requested": 1, "eligible": 1, "selection": [it], "items": [it], "shortfall": 0,
            "constraints": {"min_score": min_score, "max_daily_applications": max_apps, "remote_only": False, "sorted_by_pay": False},
            "excluded": {}, "count_note": "", "summary": "Using the link you provided.", "near": [],
        }

    count = 1 if pick else params.get("count")
    count_note = ""
    if not count and params.get("source") in ("previous_plan", "previous_selection") and params.get("previous_selection"):
        count = len(params["previous_selection"])
        count_note = "Continuing with the %d item(s) left from the earlier batch." % count
    if not count:
        count = min(_MAX_DEFAULT, max_apps) if not params.get("pending") else max_apps
        count_note = "No number given: using %d (your daily limit is %d)." % (count, max_apps)
    count = max(1, int(count))

    restrict = None
    if params.get("source") in ("previous_plan", "previous_selection") and params.get("previous_selection"):
        restrict = {_key(x.get("company"), x.get("role")) for x in params["previous_selection"]}

    if pick:
        restrict = {_key(pick.get("company"), pick.get("role"))}

    excluded = {"already_moved_on": 0, "below_score": 0, "gate_failed": 0, "never_apply": 0, "no_url": 0, "no_score": 0, "filtered": 0}
    eligible, below = [], []
    for r in rows:
        co, ro = (r.get("company") or "").strip(), (r.get("role") or "").strip()
        if not co or not ro:
            continue
        if restrict is not None and _key(co, ro) not in restrict:
            continue
        st = (r.get("status") or "").strip().lower()
        if st not in _OPEN_STATUSES:
            excluded["already_moved_on"] += 1
            continue
        if hfcore.norm(co) in never:
            excluded["never_apply"] += 1
            continue
        gate = str(r.get("gate_result") or "")
        if gate.lower().startswith("fail"):
            excluded["gate_failed"] += 1
            continue
        sc = _num(r.get("score"))
        if sc is None and not pick:
            excluded["no_score"] += 1
            continue
        low = not pick and sc < min_score
        if low:
            excluded["below_score"] += 1
        if not (r.get("url") or "").strip():
            excluded["no_url"] += 1
            continue
        hay = " ".join(str(r.get(k) or "") for k in ("location", "remote", "notes", "role", "match")).lower()
        if params.get("remote") and "remote" not in hay and "remoto" not in hay:
            excluded["filtered"] += 1
            continue
        (below if low else eligible).append((sc or 0.0, r.get("date_found") or "", r))

    eligible.sort(key=lambda t: t[1], reverse=True)  # newest first; the stable sorts below keep it as tie-break
    if params.get("better_pay"):
        # Pay is only compared where the listing states it. Unstated pay sorts last, never guessed.
        eligible.sort(key=lambda t: (-(_salary_figure(t[2].get("salary")) or 0), -t[0]))
    else:
        eligible.sort(key=lambda t: -t[0])
    below.sort(key=lambda t: -t[0])
    under = bool(params.get("compare") and not eligible and below)  # reading is harmless: compare the closest and say so
    chosen = (below if under else eligible)[:count]
    items = []
    for sc, _d, r in chosen:
        co, ro = r.get("company").strip(), r.get("role").strip()
        unc = daily_engine._uncertainties({"gate_result": r.get("gate_result"), "location": r.get("location"), "salary": r.get("salary"), "text": r.get("notes")})
        reasons = ["you chose it"] if pick else ["score %.1f is %s your threshold %.1f" % (sc, "below" if under else "at or above", min_score)]
        if r.get("gate_result"):
            reasons.append("gate: %s" % r["gate_result"])
        if r.get("match"):
            reasons.append("match: %s" % r["match"])
        elif r.get("notes"):
            reasons.append("notes: %s" % str(r["notes"])[:160])
        items.append({
            "company": co, "role": ro, "url": (r.get("url") or "").strip(), "score": sc, "gate_result": r.get("gate_result") or "",
            "location": r.get("location") or "", "salary": r.get("salary") or "", "match": r.get("match") or "", "gap": r.get("gap") or "",
            "status_before": (r.get("status") or "").strip().lower(), "reasons": reasons, "uncertainties": unc,
        })
    short = max(0, count - len(items))
    summary = "Selected %d of %d requested opportunit%s from your tracker (%d eligible)." % (
        len(items), count, "y" if count == 1 else "ies", len(eligible))
    if pick:
        summary = "Using the job you chose." if items else "That job can no longer be prepared: it is closed, excluded by your own rules, or you already moved it on."
    elif under:
        summary = "Nothing reaches your minimum of %.1f, so these are the closest %d." % (min_score, len(items))
    elif short:
        summary += " Only %d meet your requirements (minimum score %.1f, your gates and never-apply list); none were added or relaxed to reach %d." % (len(items), min_score, count)
    return {
        "ok": True, "requested": count, "eligible": len(eligible), "selection": items, "items": items, "shortfall": short,
        "constraints": {"min_score": min_score, "max_daily_applications": max_apps, "remote_only": bool(params.get("remote")),
                        "sorted_by_pay": bool(params.get("better_pay"))},
        "excluded": excluded, "count_note": count_note, "summary": summary,
        "near": [{"company": r.get("company"), "role": r.get("role"), "url": r.get("url") or "", "location": r.get("location") or "", "score": sc, "match": r.get("match") or ""}
                 for sc, _d, r in below[:3]] if not items and not pick else [],
    }


def verify_details(data_dir, items):
    """Scout re-checks each posting is still open and states what the listing does not settle."""
    out = []
    closed = 0
    for it in items:
        it = dict(it)
        try:
            state, why = LIVENESS_CHECK(it["url"])
        except Exception as e:  # network trouble is not a verdict
            state, why = "UNKNOWN", "check failed: %s" % str(e)[:80]
        it["liveness"] = {"state": state, "evidence": why}
        if state == "CLOSED":
            it["excluded"] = "Posting appears closed (%s)." % why
            closed += 1
        elif state == "UNKNOWN":
            it["uncertainties"] = list(it.get("uncertainties") or []) + ["could not confirm the posting is open: %s" % why]
        out.append(it)
    usable = sum(1 for i in out if not i.get("excluded"))
    return {"ok": True, "items": out, "summary": "Checked %d posting(s): %d open or unconfirmed, %d closed." % (len(out), usable, closed)}


def generate_cvs(data_dir, items):
    data_dir = Path(data_dir)
    auto = automation.load_automation(data_dir)
    if (auto.get("permissions") or {}).get("generate_cv_drafts", "ask") == "disabled":
        return {"ok": False, "blocked": "CV generation is disabled in Automation permissions.", "items": items, "summary": "CV generation disabled."}
    ws = workspace_discovery.discover_workspace(data_dir)
    docx_master = next((m["path"] for m in (ws.get("master_cvs") or []) if m.get("ext") == ".docx"), None)
    export_pdf = bool(browser_runtime.detect_runtime().get("available"))
    out, ok_n = [], 0
    for it in items:
        it = dict(it)
        if it.get("excluded"):
            out.append(it)
            continue
        job = {"company": it["company"], "role": it["role"], "url": it["url"], "text": " ".join(x for x in (it.get("match"), it.get("gap")) if x)}
        res = cv_generator.generate_tailored_cv(data_dir, job, master_cv_path=docx_master, export_pdf=export_pdf)
        if not res.get("ok") and export_pdf and "PDF" in str(res.get("error") or "") and res.get("md_path"):
            # Nobody asked for the PDF by name: a browser that will not start must not cost them the CV.
            res = cv_generator.generate_tailored_cv(data_dir, job, master_cv_path=docx_master, export_pdf=False)
            if res.get("ok"):
                it["uncertainties"] = list(it.get("uncertainties") or []) + ["no PDF was made, because the browser did not start"]
        it["cv"] = {k: res.get(k) for k in ("ok", "error", "fact_errors", "md_path", "docx_path", "pdf_path", "docx_tailored", "provenance_path", "evidence_used")}
        if res.get("ok"):
            ok_n += 1
            cv_generator.mark_hooks_placed(data_dir, res.get("evidence_used") or [], "%s — %s" % (it["company"], it["role"]))
        out.append(it)
    total = sum(1 for i in out if not i.get("excluded"))
    return {"ok": True, "items": out, "summary": "Built %d of %d verified CV(s); each is fact-checked and has a provenance file." % (ok_n, total)}


def prepare_forms(data_dir, items):
    data_dir = Path(data_dir)
    auto = automation.load_automation(data_dir)
    live = [i for i in items if not i.get("excluded") and i.get("url")]
    if (auto.get("permissions") or {}).get("fill_application_forms", "disabled") == "disabled":
        return {"ok": False, "blocked": "Form filling is disabled in Automation permissions. CVs and review items are ready; open the pages yourself.",
                "items": items, "summary": "Form filling disabled; nothing was opened."}
    if not live:
        return {"ok": True, "items": items, "summary": "No application page to open."}
    cv_by_job = {}
    for i in live:
        c = i.get("cv") or {}
        if c.get("ok"):
            cv_by_job[_key(i["company"], i["role"])] = c
    res = daily_engine.prepare_forms_for_jobs(data_dir, [{"company": i["company"], "role": i["role"], "url": i["url"]} for i in live], cv_by_job, {})
    if res.get("skipped"):
        return {"ok": False, "blocked": res["skipped"], "items": items,
                "summary": "%s. CVs and review items are ready; open the pages yourself." % res["skipped"]}
    by = {_key(p.get("company"), p.get("role")): p for p in res["prepared"]}
    out = []
    for it in items:
        it = dict(it)
        p = by.get(_key(it["company"], it["role"]))
        if p:
            it["form"] = {k: v for k, v in p.items() if k != "fields"}  # field values stay out of the session file
        out.append(it)
    return {"ok": True, "items": out, "summary": res["message"]}


def record_state(data_dir, items):
    """Iris: write the real preparation state to the tracker (through tracker_cli) and the review queue."""
    data_dir = Path(data_dir)
    rows = hfcore.read_csv(data_dir / "tracker.csv")
    cur = {_key(r.get("company"), r.get("role")): (r.get("status") or "").strip().lower() for r in rows}
    out, upd, prot = [], 0, 0
    for it in items:
        it = dict(it)
        if it.get("excluded"):
            out.append(it)
            continue
        cv = it.get("cv") or {}
        form = it.get("form") or {}
        prepared = bool(cv.get("ok")) or bool(form)
        if not prepared:
            out.append(it)
            continue
        status_now = cur.get(_key(it["company"], it["role"]))
        if status_now is not None and status_now not in daily_engine._ENGINE_MAY_OVERWRITE:
            prot += 1
            it["tracker"] = "unchanged (status '%s' was set by you)" % status_now
        else:
            cv_rel = cv.get("pdf_path") or cv.get("docx_path") or cv.get("md_path") or ""
            open_q = len(form.get("needs_you") or [])
            stage = form.get("stage") or ""
            if stage in _FORM_READY:
                note = "Nora filled %d field(s); %d need your answer (not submitted)." % (len(form.get("filled") or []), open_q)
            else:
                note = "CV ready. Application form not filled (%s). (not submitted)." % (_STAGE_TEXT.get(stage) or "page not opened")
            res = daily_engine._tracker_cmd(data_dir, "update", it["company"], it["role"], _actor="reception",
                                            status="ready to review", cv_version=cv_rel, notes=note)
            if res.get("ok"):
                upd += 1
                it["tracker"] = "ready to review"
            else:
                it["tracker"] = "update failed: %s" % (res.get("error") or "unknown")
        form_url = form.get("final_url") or form.get("followed_link") or ""
        entry = dict(form) if form else {
            "company": it["company"], "role": it["role"], "url": it["url"], "filled": [], "needs_you": [], "left_blank": [],
            "handoff": "Page not opened by Nora. Open %s yourself." % it["url"], "status": "manual_handoff"}
        if form_url:
            entry["url"] = form_url
            if it["url"] and it["url"] != form_url:
                entry["listing_url"] = it["url"]
        entry["cv"] = entry.get("cv") or cv.get("pdf_path") or (cv.get("docx_path") if cv.get("docx_tailored") else "") or ""
        q = review_queue.add_prepared(data_dir, entry, run_id="nora")
        it["review_id"] = (q or {}).get("id") or review_queue.item_id(it["company"], it["role"], it["url"])
        out.append(it)
    hfcore.log(data_dir, "reception", "applications prepared for review", "%d tracker row(s) updated, %d protected" % (upd, prot))
    return {"ok": True, "items": out, "summary": "Recorded %d tracker row(s); %d left untouched because you already moved them on." % (upd, prot)}


_FORM_READY = ("form_found", "partially_filled", "filled")
_STAGE_TEXT = {
    "not_opened": "the page could not be opened", "not_attempted": "the browser was waiting for you",
    "needs_login": "it needs you to sign in or pass a check", "opened_no_form": "no application form was found on the page",
}


def present_review(data_dir, items, requested=0):
    """Nora: the reviewable result, with evidence and what still needs the person."""
    review, pending, needs_hand = [], 0, 0
    for it in items:
        if it.get("excluded"):
            review.append({"company": it["company"], "role": it["role"], "url": it["url"], "state": "excluded", "why": it["excluded"]})
            continue
        cv, form = it.get("cv") or {}, it.get("form") or {}
        questions = ["%s: %s" % (n.get("field"), n.get("reason")) for n in (form.get("needs_you") or [])]
        if cv and not cv.get("ok"):
            questions.append("CV not built: %s" % (cv.get("error") or "; ".join(cv.get("fact_errors") or []) or "failed"))
        if form.get("handoff"):
            questions.append(form["handoff"])
        stage = form.get("stage") or ""
        if cv.get("ok") and stage in _FORM_READY:
            state = "ready_for_review"
        elif cv.get("ok") or form:
            state = "needs_you"
        else:
            state = "not_prepared"
        pending += state == "ready_for_review"
        needs_hand += state == "needs_you"
        form_url = form.get("final_url") or form.get("followed_link") or ""
        review.append({
            "company": it["company"], "role": it["role"], "url": it["url"], "form_url": form_url, "state": state, "score": it.get("score"),
            "why_selected": it.get("reasons") or [], "liveness": it.get("liveness") or {}, "uncertainties": it.get("uncertainties") or [],
            "cv": {"path": cv.get("pdf_path") or cv.get("docx_path") or cv.get("md_path") or "", "provenance": cv.get("provenance_path") or "", "ok": bool(cv.get("ok"))},
            "form": {"filled": len(form.get("filled") or []), "needs_you": len(form.get("needs_you") or []), "left_blank": len(form.get("left_blank") or []),
                     "tab_index": form.get("tab_index"), "status": form.get("status") or "", "stage": stage},
            "open_questions": questions, "tracker": it.get("tracker") or "", "review_id": it.get("review_id") or "",
            "submit": "Not submitted. Submitting is your action.",
        })
    n = len(items)
    if n == 0:
        summary = "Nothing was prepared."
    else:
        summary = "%d of %d selected are ready for your review" % (pending, n)
        if needs_hand:
            summary += "; %d need you to continue by hand" % needs_hand
        summary += ". Nothing has been submitted."
    if requested and n < requested:
        summary += " You asked for %d; only %d qualified." % (requested, n)
    return {"ok": True, "review": review, "summary": summary, "pending_review": pending, "needs_you": needs_hand}


def compare(data_dir, items):
    rows = []
    for it in items:
        rows.append({"company": it["company"], "role": it["role"], "score": it.get("score"), "location": it.get("location") or "not stated",
                     "salary": it.get("salary") or "not stated", "gate": it.get("gate_result") or "", "strengths": it.get("match") or "",
                     "gaps": it.get("gap") or "", "unknowns": it.get("uncertainties") or [], "url": it.get("url") or ""})
    best = rows[0] if rows else None
    return {"ok": True, "comparison": rows, "summary": ("Compared %d opportunit%s; highest score: %s, %s (%s)." % (
        len(rows), "y" if len(rows) == 1 else "ies", best["company"], best["role"], best["score"]) if best else "Nothing to compare: no opportunity in the tracker meets your requirements.")}


def attention_overview(data_dir):
    data_dir = Path(data_dir)
    import receptionist
    snap = receptionist._workspace_snapshot(data_dir)
    ready = review_queue.list_items(data_dir, status="ready_for_review")
    changes = review_queue.list_items(data_dir, status="changes_requested")
    reminders = (snap["today"].get("reminders") or [])[:8]
    top = (snap["today"].get("top") or [])[:5]
    return {
        "ok": True, "review_queue": [{"id": i.get("id"), "company": i.get("company"), "role": i.get("role")} for i in ready],
        "changes_requested": [{"id": i.get("id"), "company": i.get("company"), "role": i.get("role")} for i in changes],
        "reminders": reminders, "today_top": [{"company": t.get("company"), "role": t.get("role"), "score": t.get("score")} for t in top],
        "pending_proposals": snap["pending_proposals"], "attention_tasks": snap["attention_tasks"],
        "summary": "Needs you: %d application(s) awaiting review, %d with changes requested, %d proposal(s), %d task(s), %d reminder(s)." % (
            len(ready), len(changes), snap["pending_proposals"], snap["attention_tasks"], len(reminders)),
    }


# ---------------------------------------------------------------- conversation follow-ups
def _plan_result(plan, wf):
    for st in plan.get("steps") or []:
        if st.get("workflow_or_recipe") == wf and isinstance(st.get("result"), dict):
            return st["result"]
    return {}


def ranked_items(plan):
    """The batch in the order it was ranked, from the stored rank result (never recomputed)."""
    return list(_plan_result(plan, "rank_opportunities").get("selection") or plan.get("selection") or [])


def _same(a, b):
    return _key(a.get("company"), a.get("role")) == _key(b.get("company"), b.get("role"))


def _set_session(data_dir, plan_id, **fields):
    import receptionist

    def _m(pl):
        pl.setdefault("session", {}).update(fields)
    return receptionist._mutate_plan(data_dir, plan_id, _m)


def session_show(data_dir, params):
    import receptionist
    plan = receptionist.get_plan(data_dir, params.get("source_plan_id") or "")
    if not plan:
        return {"ok": False, "error": "The earlier result is no longer available."}
    target = {"company": params.get("company"), "role": params.get("role")}
    ranked = ranked_items(plan)
    pos = next((i + 1 for i, x in enumerate(ranked) if _same(x, target)), None)
    rev = next((r for r in _plan_result(plan, "present_review").get("review") or [] if _same(r, target)), {})
    base = next((x for x in ranked if _same(x, target)), {})
    _set_session(data_dir, plan["id"], focus=target)
    detail = {"company": target["company"], "role": target["role"], "rank": pos, "url": base.get("url") or rev.get("url"), "score": base.get("score"),
              "why_selected": base.get("reasons") or [], "uncertainties": base.get("uncertainties") or rev.get("uncertainties") or [],
              "liveness": rev.get("liveness") or {}, "cv": rev.get("cv") or {}, "form": rev.get("form") or {},
              "open_questions": rev.get("open_questions") or [], "review_id": rev.get("review_id") or "", "tracker": rev.get("tracker") or "",
              "skipped": any(_same(target, k) for k in (plan.get("session") or {}).get("skipped") or [])}
    return {"ok": True, "detail": detail, "summary": "#%s: %s, %s (score %s). %d open question(s). Not submitted." % (
        pos, target["company"], target["role"], base.get("score"), len(detail["open_questions"]))}


def session_skip(data_dir, params):
    import receptionist
    plan = receptionist.get_plan(data_dir, params.get("source_plan_id") or "")
    if not plan:
        return {"ok": False, "error": "The earlier result is no longer available."}
    target = {"company": params.get("company"), "role": params.get("role")}
    skipped = list((plan.get("session") or {}).get("skipped") or [])
    if not any(_same(target, k) for k in skipped):
        skipped.append(target)
    _set_session(data_dir, plan["id"], skipped=skipped, focus=None)
    left = [x for x in ranked_items(plan) if not any(_same(x, k) for k in skipped)]
    hfcore.log(data_dir, "reception", "item skipped in conversation", "%s, %s" % (target["company"], target["role"]))
    return {"ok": True, "skipped": target, "remaining": [{"company": x["company"], "role": x["role"]} for x in left],
            "summary": "Skipped %s for this conversation; %d remain. Nothing was changed in your tracker, and its review item stays in the queue until you dismiss it." % (target["company"], len(left))}


def session_explain(data_dir, params):
    import receptionist
    plan = receptionist.get_plan(data_dir, params.get("source_plan_id") or "")
    if not plan:
        return {"ok": False, "error": "The earlier result is no longer available."}
    rk = _plan_result(plan, "rank_opportunities")
    ranked = ranked_items(plan)
    target = {"company": params.get("company"), "role": params.get("role")}
    pos = next((i + 1 for i, x in enumerate(ranked) if _same(x, target)), None)
    if not pos:
        return {"ok": False, "error": "That item is not in the ranked batch."}
    me = ranked[pos - 1]
    cons = rk.get("constraints") or {}
    lines = ["Ranking rule: highest score first, newest listing breaks ties%s." % ("; listings that state higher pay first" if cons.get("sorted_by_pay") else ""),
             "%s, %s is #%d with score %s (your minimum is %s)." % (me["company"], me["role"], pos, me.get("score"), cons.get("min_score"))]
    if pos > 1:
        top = ranked[0]
        lines.append("It is not first because %s, %s scored %s." % (top["company"], top["role"], top.get("score")))
    elif len(ranked) > 1:
        lines.append("Next is %s, %s with %s." % (ranked[1]["company"], ranked[1]["role"], ranked[1].get("score")))
    lines += ["Evidence: " + r for r in me.get("reasons") or []]
    if me.get("uncertainties"):
        lines.append("Not settled by the listing: " + "; ".join(me["uncertainties"]))
    ex = rk.get("excluded") or {}
    lines.append("Left out before ranking: " + ", ".join("%d %s" % (v, k.replace("_", " ")) for k, v in ex.items() if v) if any(ex.values()) else "Nothing was left out before ranking.")
    _set_session(data_dir, plan["id"], focus=target)
    return {"ok": True, "rank": pos, "explanation": lines, "summary": lines[1] + (" " + lines[2] if len(lines) > 2 else "")}


def previous_items_from_plan(plan):
    """Selection recorded by an earlier plan (company/role/url only; re-validated against the tracker)."""
    return [{"company": x.get("company"), "role": x.get("role"), "url": x.get("url")} for x in (plan.get("selection") or [])]


def run(data_dir, wf, params, upstream, direct=None, soft=None):
    """Dispatch. `upstream` maps earlier step ids to their results; `direct` lists the ids this step depends on."""
    items = []
    # A soft prerequisite (e.g. form preparation, which may be unavailable) carries a superset of the
    # items when it did run, so it is read last and wins; when it did not run, the hard one is used.
    for sid in list(direct if direct is not None else (upstream or {}).keys()) + list(soft or []):
        res = (upstream or {}).get(sid)
        if isinstance(res, dict) and isinstance(res.get("items"), list):
            items = res["items"]
    requested = 0
    for res in (upstream or {}).values():
        if isinstance(res, dict) and res.get("requested"):
            requested = res["requested"]
    if wf == "rank_opportunities":
        return rank_opportunities(data_dir, params)
    if wf == "verify_details":
        return verify_details(data_dir, items)
    if wf == "generate_cvs":
        return generate_cvs(data_dir, items)
    if wf == "prepare_forms":
        return prepare_forms(data_dir, items)
    if wf == "record_state":
        return record_state(data_dir, items)
    if wf == "present_review":
        return present_review(data_dir, items, requested=requested or int(params.get("requested") or 0))
    if wf == "compare":
        return compare(data_dir, items)
    if wf == "attention_overview":
        return attention_overview(data_dir)
    if wf == "session_show":
        return session_show(data_dir, params)
    if wf == "session_skip":
        return session_skip(data_dir, params)
    if wf == "session_explain":
        return session_explain(data_dir, params)
    return {"ok": False, "error": "Unknown workflow: %s" % wf}
