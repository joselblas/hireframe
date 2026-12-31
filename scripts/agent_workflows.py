#!/usr/bin/env python3
"""Agent-execution workflows for CV tailoring (Phase C) and application preparation (Phase D).

Orchestrates capability-compatible CLI agents via agent_sessions + router,
reusing playbooks/cv-tailor.md and playbooks/apply.md, while enforcing
post-execution validation (master CV SHA-256 immutability, cv_factcheck,
validate_docx/validate_pdf, and never auto-submitting).
"""
import hashlib
import json
from datetime import date
from pathlib import Path

import agent_sessions
import cv_factcheck
import cv_generator
import hfcore
import review_queue
import workspace_discovery


def _find_master_cv(data_dir, job_text=""):
    data_dir = Path(data_dir)
    prof = hfcore.load_yaml(data_dir / "profile.yml") if (data_dir / "profile.yml").is_file() else {}
    if isinstance(prof, dict) and prof.get("master_cv"):
        mp = Path(str(prof["master_cv"])).expanduser()
        if not mp.is_absolute():
            mp = (data_dir / mp).resolve()
        if mp.is_file() and mp.suffix.lower() == ".docx":
            return mp
    cv_dir = data_dir / "cv"
    if (cv_dir / "master-cv.docx").is_file():
        return cv_dir / "master-cv.docx"
    cands = [
        c for c in workspace_discovery._scan_master_cvs(data_dir, workspace_root=data_dir.parent)
        if c.get("ext") == ".docx" and Path(c["path"]).is_file()
    ]
    if not cands:
        return None
    es = any(w in (job_text or "").lower() for w in ("requisitos", "experiencia", "español", "remoto", "candidatura"))
    want_lang = "es" if es else "en"
    for c in cands:
        if c.get("lang") == want_lang:
            return Path(c["path"])
    return Path(cands[0]["path"])


def run_cv_tailoring_session(
    data_dir,
    job,
    master_cv_path=None,
    runner=None,
    registry_override=None,
    privacy="local-only",
):
    data_dir = Path(data_dir)
    job = job or {}
    company = str(job.get("company") or "Company").strip()
    role = str(job.get("role") or "Role").strip()
    job_text = str(job.get("text") or job.get("notes") or "").strip()

    master = Path(master_cv_path) if master_cv_path else _find_master_cv(data_dir)
    if not master or not master.is_file():
        return {"ok": False, "error": "Missing master CV (.docx in cv/)."}
    if not job_text:
        return {"ok": False, "error": "Missing job description text."}

    master_sha = cv_generator.sha256_file(master)
    stamp = date.today().isoformat()
    base = "%s-%s-%s-tailored" % (cv_generator._slug(company), cv_generator._slug(role), stamp)
    out_docx = data_dir / "cv" / (base + ".docx")
    out_pdf = data_dir / "cv" / (base + ".pdf")

    prompt = (
        f"Follow playbooks/cv-tailor.md.\n"
        f"Workspace: {data_dir}\n"
        f"Master CV (READ-ONLY, NEVER MODIFY): {master}\n"
        f"Facts source of truth: {data_dir / 'career-context.md'}\n"
        f"Target: {role} at {company}\n"
        f"Job description:\n{job_text[:4000]}\n\n"
        f"Instructions:\n"
        f"1. Read the master CV and career-context.md.\n"
        f"2. Write a tailored DOCX to {out_docx} preserving the master layout and without inventing any facts.\n"
        f"3. Export the corresponding PDF to {out_pdf} silently in the background using {hfcore.REPO / 'scripts' / 'cv_generator.py'} (`convert_docx_to_pdf`). NEVER launch Microsoft Word, Apple Pages, or any GUI application.\n"
        f"4. Run `python3 scripts/cv_factcheck.py --facts career-context.md --cv {out_docx}` and fix any errors.\n"
        f"5. If verified information is missing, output `QUESTION: <your question>` and wait."
    )

    res = agent_sessions.start_session(
        data_dir,
        "cv_tailoring",
        prompt,
        required_capabilities=("workspace_rw", "file_generation"),
        metadata={"company": company, "role": role, "out_docx": str(out_docx.relative_to(data_dir)), "out_pdf": str(out_pdf.relative_to(data_dir))},
        runner=runner,
        registry_override=registry_override,
        privacy=privacy,
    )
    if cv_generator.sha256_file(master) != master_sha:
        raise RuntimeError("Master CV integrity check failed: master file was modified by agent.")
    if not res.get("ok"):
        return res

    sess = res["session"]
    if sess["status"] == "waiting_user":
        return {"ok": True, "status": "waiting_user", "pending_question": sess["pending_question"], "session": sess}

    docx_rel = str(out_docx.relative_to(data_dir)) if out_docx.is_file() else ""
    pdf_rel = str(out_pdf.relative_to(data_dir)) if out_pdf.is_file() else ""
    if docx_rel:
        bad_docx = cv_generator.validate_docx(out_docx)
        if bad_docx:
            return {"ok": False, "error": "Tailored DOCX validation failed: " + "; ".join(bad_docx), "session": sess}
    if pdf_rel:
        bad_pdf = cv_generator.validate_pdf(out_pdf)
        if bad_pdf:
            return {"ok": False, "error": "Tailored PDF validation failed: " + "; ".join(bad_pdf), "session": sess}

    prov_rel = cv_generator._write_provenance(data_dir, base, {
        "generated_at": stamp,
        "target": {"company": company, "role": role, "url": job.get("url") or "", "listing_text_sha256": hashlib.sha256(job_text.encode("utf-8")).hexdigest()},
        "generator": "agent_execution",
        "tailoring_method": "agent_execution",
        "provider_id": sess.get("provider_id"),
        "agent_id": sess.get("agent_id"),
        "provider_session_id": sess.get("provider_session_id"),
        "master": {"file": master.name, "sha256": master_sha, "modified": False},
        "outputs": {k: {"path": v, "sha256": cv_generator.sha256_file(data_dir / v)} for k, v in (("docx", docx_rel), ("pdf", pdf_rel)) if v},
    })
    return {
        "ok": True,
        "status": sess["status"],
        "docx_path": docx_rel,
        "pdf_path": pdf_rel,
        "provenance_path": prov_rel,
        "master_sha256": master_sha,
        "session": sess,
    }


def run_application_prep_session(
    data_dir,
    job,
    cv_path="",
    runner=None,
    registry_override=None,
    privacy="local-only",
):
    data_dir = Path(data_dir)
    job = job or {}
    company = str(job.get("company") or "").strip()
    role = str(job.get("role") or "").strip()
    url = str(job.get("url") or "").strip()
    if not url:
        return {"ok": False, "error": "Application URL is required."}

    prompt = (
        f"Follow playbooks/apply.md.\n"
        f"Workspace: {data_dir}\n"
        f"Target: {role} at {company}\n"
        f"Application URL: {url}\n"
        f"Tailored CV to attach: {cv_path or 'none'}\n"
        f"Facts source of truth: {data_dir / 'career-context.md'}\n\n"
        f"Rules:\n"
        f"1. Open the application URL in the configured browser, discover all form fields (including iframes, React inputs, radios, checkboxes, file inputs).\n"
        f"2. Fill only verified facts from career-context.md and attach {cv_path or 'the tailored CV'}.\n"
        f"3. Verify filled values and uploaded filename in the DOM.\n"
        f"4. NEVER click Submit. NEVER invent salary, availability, or motivation answers.\n"
        f"5. If you need user input, keep the form open and output `QUESTION: <your question>`."
    )

    return agent_sessions.start_session(
        data_dir,
        "application_prep",
        prompt,
        required_capabilities=("workspace_rw", "browser_access"),
        metadata={"company": company, "role": role, "url": url, "cv": cv_path},
        runner=runner,
        registry_override=registry_override,
        privacy=privacy,
    )


def _finalize_full_prep_turn(
    data_dir, sess, master, master_sha, out_docx, out_pdf, answers_file,
    company, role, url, job_text, stamp, slug, resumed=False,
):
    if sess.get("phase") == "human_verification_required" or (sess.get("status") == "waiting_user" and sess.get("phase") == "human_verification_required"):
        return {
            "ok": True,
            "phase": "human_verification_required",
            "pending_question": sess.get("pending_question") or sess.get("blocked_reason") or "",
            "browser_context": sess.get("browser_context") or {},
            "resumed": resumed,
            "session": sess,
        }
    if sess["status"] == "waiting_user":
        return {"ok": True, "phase": "waiting_user", "pending_question": sess["pending_question"], "resumed": resumed, "session": sess}

    last_out = str(sess.get("last_output") or "")
    for line in last_out.splitlines():
        if line.strip().upper().startswith("CHROME_BLOCKED:"):
            reason = line.split(":", 1)[1].strip() or "Claude in Chrome is not connected."
            agent_sessions.update_session(data_dir, sess["id"], status="failed", phase="blocked", blocked_reason=reason)
            return {"ok": False, "phase": "blocked", "error": reason, "resumed": resumed, "session": agent_sessions.get_session(data_dir, sess["id"])}

    docx_rel = str(out_docx.relative_to(data_dir)) if out_docx.is_file() else ""
    pdf_rel = str(out_pdf.relative_to(data_dir)) if out_pdf.is_file() else ""
    ans_rel = str(answers_file.relative_to(data_dir)) if answers_file.is_file() else ""

    if not docx_rel or cv_generator.validate_docx(out_docx):
        agent_sessions.update_session(data_dir, sess["id"], status="failed", phase="blocked", blocked_reason="Tailored DOCX missing or invalid.")
        return {"ok": False, "phase": "blocked", "error": "Tailored DOCX missing or invalid.", "resumed": resumed, "session": agent_sessions.get_session(data_dir, sess["id"])}
    if not pdf_rel or cv_generator.validate_pdf(out_pdf):
        reason = "Tailored DOCX is saved, but PDF conversion could not finish in the background."
        agent_sessions.update_session(
            data_dir, sess["id"], status="failed", phase="blocked", blocked_reason=reason,
            documents={"docx": docx_rel, "pdf": "", "pdf_valid": False},
        )
        return {"ok": False, "phase": "blocked", "error": reason, "docx_path": docx_rel, "resumed": resumed, "session": agent_sessions.get_session(data_dir, sess["id"])}

    verification = {}
    for line in last_out.splitlines():
        if "VERIFIED_FORM_FILL:" in line:
            try:
                verification = json.loads(line.split("VERIFIED_FORM_FILL:", 1)[1].strip())
            except Exception:
                verification = {}
    if verification.get("browser_connected") is False:
        reason = "Browser was not connected during form filling."
        agent_sessions.update_session(data_dir, sess["id"], status="failed", phase="blocked", blocked_reason=reason)
        return {"ok": False, "phase": "blocked", "error": reason, "resumed": resumed, "session": agent_sessions.get_session(data_dir, sess["id"])}

    bc = dict(sess.get("browser_context") or {})
    if verification.get("listing_tab_id") is not None:
        bc["listing_tab_id"] = verification.get("listing_tab_id")
    if verification.get("form_tab_id") is not None:
        bc["form_tab_id"] = verification.get("form_tab_id")
    if verification.get("form_url"):
        bc["form_url"] = str(verification.get("form_url"))

    prov_rel = cv_generator._write_provenance(data_dir, slug + "-tailored", {
        "generated_at": stamp,
        "target": {"company": company, "role": role, "url": bc.get("form_url") or url, "listing_text_sha256": hashlib.sha256(job_text.encode("utf-8")).hexdigest()},
        "generator": "agent_execution",
        "tailoring_method": "agent_execution",
        "provider_id": sess.get("provider_id"),
        "agent_id": sess.get("agent_id"),
        "provider_session_id": sess.get("provider_session_id"),
        "master": {"file": master.name, "sha256": master_sha, "modified": False},
        "outputs": {k: {"path": v, "sha256": cv_generator.sha256_file(data_dir / v)} for k, v in (("docx", docx_rel), ("pdf", pdf_rel)) if v},
    })
    filled_list = list(verification.get("fields_filled") or []) + list(verification.get("answers_filled") or [])
    rev_item = review_queue.add_prepared(data_dir, {
        "company": company,
        "role": role,
        "url": bc.get("form_url") or url,
        "cv": pdf_rel,
        "cv_docx": docx_rel,
        "answers_file": ans_rel,
        "provenance": prov_rel,
        "pdf_valid": True,
        "verified": bool(verification.get("browser_connected")),
        "browser_mode": bc.get("mode") or "",
        "form_tab_id": bc.get("form_tab_id"),
        "stage": "filled",
        "form_fields_seen": max(len(filled_list), 1),
        "filled": [{"field": f, "source": "agent_verified"} for f in filled_list],
        "needs_you": [],
        "left_blank": [],
        "session_id": sess["id"],
        "provider_id": sess.get("provider_id"),
        "agent_id": sess.get("agent_id"),
    }, run_id=sess["id"])
    rev_id = (rev_item or {}).get("id", "")
    if not rev_id or not review_queue.get(data_dir, rev_id):
        reason = "Review queue persistence failed; deliverables not confirmed."
        agent_sessions.update_session(data_dir, sess["id"], status="failed", phase="blocked", blocked_reason=reason)
        return {"ok": False, "phase": "blocked", "error": reason, "resumed": resumed, "session": agent_sessions.get_session(data_dir, sess["id"])}
    updated = agent_sessions.update_session(
        data_dir, sess["id"], phase="ready_for_review",
        documents={"docx": docx_rel, "pdf": pdf_rel, "provenance": prov_rel},
        answers_file=ans_rel,
        verification=verification,
        browser_context=bc,
        review_id=(rev_item or {}).get("id", ""),
    )
    return {
        "ok": True,
        "phase": "ready_for_review",
        "resumed": resumed,
        "docx_path": docx_rel,
        "pdf_path": pdf_rel,
        "answers_file": ans_rel,
        "provenance_path": prov_rel,
        "master_sha256": master_sha,
        "verification": verification,
        "browser_context": bc,
        "review_id": (rev_item or {}).get("id", ""),
        "session": updated,
    }


def run_full_application_prep(
    data_dir,
    job,
    master_cv_path=None,
    runner=None,
    registry_override=None,
    privacy="cloud-ok",
    force_new=False,
    preferred_provider="",
    server_url="",
    server_token="",
):
    """Unified native workflow: master CV (read-only) -> tailored DOCX + validated PDF ->
    persistent browser tab discovery -> fill profile + draft & enter answers -> attach PDF -> verify DOM.
    Reuses an existing resumable session for the same opportunity instead of opening duplicate tabs.
    Never clicks Submit and never modifies tracker.csv."""
    data_dir = Path(data_dir)
    job = job or {}
    company = str(job.get("company") or "Company").strip()
    role = str(job.get("role") or "Role").strip()
    url = str(job.get("url") or "").strip()
    job_text = str(job.get("text") or job.get("notes") or "").strip()
    if not url:
        return {"ok": False, "phase": "blocked", "error": "Application URL is required."}

    master = Path(master_cv_path) if master_cv_path else _find_master_cv(data_dir, job_text=job_text)
    if not master or not master.is_file():
        return {"ok": False, "phase": "blocked", "error": "Missing master CV (.docx in cv/)."}

    master_sha = cv_generator.sha256_file(master)
    extra_dirs = [str(master.parent)] if master.parent.resolve() != data_dir.resolve() else []
    stamp = date.today().isoformat()
    slug = "%s-%s-%s" % (cv_generator._slug(company), cv_generator._slug(role), stamp)
    out_docx = data_dir / "cv" / (slug + "-tailored.docx")
    out_pdf = data_dir / "cv" / (slug + "-tailored.pdf")
    answers_file = data_dir / "cv" / ("answers-%s.md" % slug)

    existing = None if force_new else agent_sessions.find_resumable_session(data_dir, company=company, role=role, url=url)
    prov_lower = str(preferred_provider or "").strip().lower()
    is_claude = (prov_lower == "claude") or (not prov_lower and existing and existing.get("agent_id") == "claude")
    use_mcp_browser = not is_claude
    if existing:
        bc = existing.get("browser_context") or {}
        tab_hint = bc.get("form_tab_id") or bc.get("attention_tab_id") or bc.get("listing_tab_id")
        form_hint = bc.get("form_url") or bc.get("attention_url") or url
        tab_tool = "`browser_list_tabs` / `browser_select_tab`" if use_mcp_browser else "`mcp__claude-in-chrome__tabs_context_mcp`"
        resume_prompt = (
            f"Resume the existing application preparation for {role} at {company}.\n"
            f"Persisted browser context: tab_id={tab_hint}, form_url={form_hint}.\n"
            f"1. Reuse {out_docx} and {out_pdf} if already valid on disk; otherwise generate them silently in the background via {hfcore.REPO / 'scripts' / 'cv_generator.py'} (`convert_docx_to_pdf`).\n"
            f"2. Call {tab_tool} FIRST. Reuse the existing open tab (tab_id={tab_hint} or URL matching {form_hint}) — NEVER open a duplicate tab if one is already open.\n"
            f"3. Continue locating/filling/verifying the form on that tab and attach {out_pdf}. If Cloudflare/CAPTCHA/login blocks you, STOP immediately and output `HUMAN_VERIFICATION_REQUIRED: {{\"tab_id\": <tabId>, \"url\": \"<url>\", \"reason\": \"<what user must complete>\"}}`.\n"
            f"4. NEVER click Submit. End with `VERIFIED_FORM_FILL: {{\"browser_connected\": true, \"listing_tab_id\": <id_or_null>, \"form_tab_id\": <id>, \"form_url\": \"<url>\", \"fields_filled\": [\"...\"], \"answers_filled\": [\"...\"], \"cv_uploaded\": \"<filename>\", \"submit_clicked\": false}}`"
        )
        res = agent_sessions.reply_session(data_dir, existing["id"], resume_prompt, runner=runner, allow_resume_failed=True)
        if cv_generator.sha256_file(master) != master_sha:
            raise RuntimeError("Master CV integrity check failed: master file was modified by agent.")
        if not res.get("ok"):
            return {"ok": False, "phase": "blocked", "resumed": True, "error": res.get("error") or "Agent session resume failed", "session": res.get("session")}
        return _finalize_full_prep_turn(
            data_dir, res["session"], master, master_sha, out_docx, out_pdf, answers_file,
            company, role, url, job_text, stamp, slug, resumed=True,
        )

    browser_step = (
        f"2. Use ONLY the `hireframe_browser` MCP tools: call `browser_status` (if `connected: false`, proceed to `browser_navigate`), `browser_list_tabs`, and `browser_navigate` to `{url}`. If `{url}` is a job listing, call `browser_click` on the Apply link/button, call `browser_select_tab` with `new_tab_id` if a new tab opened, and call `browser_snapshot` to inspect the form.\n"
        if use_mcp_browser else
        f"2. Load Claude in Chrome tools via ToolSearch if needed, then call `mcp__claude-in-chrome__tabs_context_mcp` FIRST to enumerate already-open tabs. Reuse an existing tab matching {url} or the application form instead of opening a duplicate tab. If {url} is a job listing, inspect Apply links/buttons, follow the Apply action, call `tabs_context_mcp` again to detect whether the form opened in the same tab, a new tab, a popup, or an external ATS, switch to the resulting `form_tab_id`, and verify an actual application form is present before filling.\n"
    )
    fill_step = (
        f"3. Draft complete, grounded English answers for all mandatory open-ended questions using confirmed hooks from {data_dir / 'hooks.csv'} (only status=placed / grade=R, never invent facts; write in plain, short, authentic sentences with no filler or em dashes), save them to {answers_file}, and enter them using `browser_fill`.\n"
        f"4. Fill all verified profile fields (`browser_fill` / `browser_select_option`), attach {out_pdf} via `browser_upload_file`, and verify all values and uploaded filename via `browser_snapshot`.\n"
        if use_mcp_browser else
        f"3. Draft complete, grounded English answers for all mandatory open-ended questions using confirmed hooks from {data_dir / 'hooks.csv'} (only status=placed / grade=R, never invent metrics or [TODO] placeholders; write in plain, short, authentic sentences with no filler or em dashes), save them to {answers_file}, and enter them directly into the form fields (`form_input`).\n"
        f"4. Fill all verified profile fields (`form_input`), attach {out_pdf} via `file_upload` (NEVER attach a 0-byte or invalid PDF), and verify every filled field value and the uploaded filename in the DOM (`javascript_tool` or `read_page`).\n"
    )
    prompt = (
        f"Prepare the complete job application for {role} at {company}.\n"
        f"Workspace: {data_dir}\n"
        f"Hireframe scripts: {hfcore.REPO / 'scripts'}\n"
        f"Master CV (READ-ONLY, NEVER MODIFY): {master}\n"
        f"Facts source of truth: {data_dir / 'career-context.md'}\n"
        f"Application/Listing URL: {url}\n"
        f"Job description:\n{job_text[:4000]}\n\n"
        f"Steps:\n"
        f"1. Read the master CV (via python3 zipfile) and career-context.md. Write a tailored DOCX to {out_docx} and convert it to a valid PDF at {out_pdf} silently in the background using {hfcore.REPO / 'scripts' / 'cv_generator.py'} (`convert_docx_to_pdf`). NEVER launch Microsoft Word, Apple Pages, or any GUI application. Run `python3 {hfcore.REPO / 'scripts' / 'cv_factcheck.py'} --facts {data_dir / 'career-context.md'} --cv {out_docx}`.\n"
        + browser_step
        + f"   - If Chrome/browser is not connected, output `CHROME_BLOCKED: <reason>` and STOP.\n"
        f"   - If Cloudflare ('Verify you are human'), CAPTCHA, or login blocks access, STOP immediately (no retry loops, no bypass, no switching browsers) and output `HUMAN_VERIFICATION_REQUIRED: {{\"tab_id\": <tabId>, \"url\": \"<url>\", \"reason\": \"<what user must complete>\"}}`.\n"
        + fill_step
        + f"5. NEVER click Submit. NEVER touch tracker.csv. Check career-context.md, profile.yml, and the master CV thoroughly before asking; only output `QUESTION: ...` if genuinely missing undocumented data or a real decision is required.\n"
        f"6. End with a single-line JSON summary: `VERIFIED_FORM_FILL: {{\"browser_connected\": true, \"listing_tab_id\": <id_or_null>, \"form_tab_id\": <id>, \"form_url\": \"<url>\", \"fields_filled\": [\"...\"], \"answers_filled\": [\"...\"], \"cv_uploaded\": \"<filename>\", \"submit_clicked\": false}}`"
    )

    res = agent_sessions.start_session(
        data_dir,
        "full_application_prep",
        prompt,
        required_capabilities=("workspace_rw", "file_generation", "browser_access", "interactive"),
        metadata={
            "company": company, "role": role, "url": url,
            "job_text": job_text[:4000],
            "master_cv_path": str(master),
            "master_sha256": master_sha,
            "stamp": stamp,
            "slug": slug,
            "out_docx": str(out_docx.relative_to(data_dir)),
            "out_pdf": str(out_pdf.relative_to(data_dir)),
            "answers_file": str(answers_file.relative_to(data_dir)),
        },
        runner=runner,
        registry_override=registry_override,
        privacy=privacy,
        extra_dirs=extra_dirs,
        preferred_provider=preferred_provider,
        mcp_server_url=server_url,
        mcp_token=server_token,
    )
    if cv_generator.sha256_file(master) != master_sha:
        raise RuntimeError("Master CV integrity check failed: master file was modified by agent.")
    if not res.get("ok"):
        return {"ok": False, "phase": "blocked", "error": res.get("error") or "Agent session failed", "session": res.get("session")}

    return _finalize_full_prep_turn(
        data_dir, res["session"], master, master_sha, out_docx, out_pdf, answers_file,
        company, role, url, job_text, stamp, slug, resumed=False,
    )


def reply_full_application_prep(data_dir, sid, user_reply, runner=None):
    """Resume a full_application_prep session and enforce all deliverable/review_queue invariants."""
    data_dir = Path(data_dir)
    res = agent_sessions.reply_session(data_dir, sid, user_reply, runner=runner, allow_resume_failed=True)
    sess = res.get("session") or {}
    if not res.get("ok"):
        return {"ok": False, "phase": "blocked", "error": res.get("error") or "Agent session reply failed", "resumed": True, "session": sess}
    meta = sess.get("metadata") or {}
    company = str(meta.get("company") or "Company")
    role = str(meta.get("role") or "Role")
    url = str(meta.get("url") or "")
    job_text = str(meta.get("job_text") or "")
    stamp = str(meta.get("stamp") or date.today().isoformat())
    slug = str(meta.get("slug") or ("%s-%s-%s" % (cv_generator._slug(company), cv_generator._slug(role), stamp)))
    master = Path(meta["master_cv_path"]) if meta.get("master_cv_path") else _find_master_cv(data_dir, job_text=job_text)
    if not master or not master.is_file():
        reason = "Missing master CV (.docx) during session finalization."
        agent_sessions.update_session(data_dir, sid, status="failed", phase="blocked", blocked_reason=reason)
        return {"ok": False, "phase": "blocked", "error": reason, "resumed": True, "session": agent_sessions.get_session(data_dir, sid)}
    master_sha = str(meta.get("master_sha256") or cv_generator.sha256_file(master))
    if cv_generator.sha256_file(master) != master_sha:
        raise RuntimeError("Master CV integrity check failed: master file was modified by agent.")
    out_docx = data_dir / (meta.get("out_docx") or ("cv/%s-tailored.docx" % slug))
    out_pdf = data_dir / (meta.get("out_pdf") or ("cv/%s-tailored.pdf" % slug))
    answers_file = data_dir / (meta.get("answers_file") or ("cv/answers-%s.md" % slug))
    return _finalize_full_prep_turn(
        data_dir, sess, master, master_sha, out_docx, out_pdf, answers_file,
        company, role, url, job_text, stamp, slug, resumed=True,
    )


def _select_batch_jobs(data_dir, count=3):
    """Select up to `count` unapplied, eligible jobs from shortlist.csv or candidates.csv."""
    import csv as _csv
    data_dir = Path(data_dir)
    applied_keys = set()
    tracker_path = data_dir / "tracker.csv"
    if tracker_path.is_file():
        with open(tracker_path, newline="", encoding="utf-8", errors="replace") as f:
            for row in _csv.DictReader(f):
                st = str(row.get("status") or "").strip().lower()
                if st in ("applied", "rejected", "closed", "skipped"):
                    c = str(row.get("company") or "").strip().lower()
                    r = str(row.get("role") or "").strip().lower()
                    if c and r:
                        applied_keys.add((c, r))
    picked = []
    seen = set()
    for fname in ("shortlist.csv", "candidates.csv"):
        p = data_dir / fname
        if not p.is_file():
            continue
        with open(p, newline="", encoding="utf-8", errors="replace") as f:
            for row in _csv.DictReader(f):
                c = str(row.get("company") or "").strip()
                r = str(row.get("role") or "").strip()
                u = str(row.get("url") or "").strip()
                if not c or not r or not u:
                    continue
                key = (c.lower(), r.lower())
                if key in applied_keys or key in seen:
                    continue
                seen.add(key)
                picked.append({
                    "company": c,
                    "role": r,
                    "url": u,
                    "text": str(row.get("text") or row.get("match") or ""),
                })
                if len(picked) >= int(count):
                    return picked
    return picked


def run_auto_apply_batch(
    data_dir,
    count=3,
    jobs=None,
    user_prompt="",
    preferred_provider="",
    runner=None,
    registry_override=None,
    privacy="cloud-ok",
    server_url="",
    server_token="",
):
    """Run full_application_prep for up to `count` opportunities using any provider (including antigravity).
    Never clicks Submit."""
    data_dir = Path(data_dir)
    selected = list(jobs) if jobs is not None else _select_batch_jobs(data_dir, count=count)
    if not selected:
        return {
            "ok": False,
            "provider": preferred_provider or "auto",
            "count_requested": int(count),
            "count_prepared": 0,
            "results": [],
            "submit_clicked": False,
            "error": "No eligible unapplied jobs found in shortlist.csv or candidates.csv.",
        }
    results = []
    for job in selected[: int(count)]:
        j = dict(job)
        if user_prompt:
            j["text"] = (str(j.get("text") or "") + "\n\nUser instruction: " + str(user_prompt)).strip()
        res = run_full_application_prep(
            data_dir,
            j,
            runner=runner,
            registry_override=registry_override,
            privacy=privacy,
            preferred_provider=preferred_provider,
            server_url=server_url,
            server_token=server_token,
        )
        results.append({
            "company": j.get("company"),
            "role": j.get("role"),
            "url": j.get("url"),
            "ok": bool(res.get("ok")),
            "phase": res.get("phase"),
            "error": res.get("error"),
            "out_pdf": res.get("out_pdf"),
        })
    prepared = sum(1 for r in results if r["ok"])
    return {
        "ok": prepared > 0,
        "provider": preferred_provider or "auto",
        "count_requested": int(count),
        "count_prepared": prepared,
        "results": results,
        "submit_clicked": False,
    }
