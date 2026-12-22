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


def _find_master_cv(data_dir):
    cv_dir = Path(data_dir) / "cv"
    if (cv_dir / "master-cv.docx").is_file():
        return cv_dir / "master-cv.docx"
    if cv_dir.is_dir():
        cands = sorted(cv_dir.glob("*master*.docx"))
        if cands:
            return cands[0]
    return None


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
        f"3. Export the corresponding PDF to {out_pdf} if a layout-preserving converter is available.\n"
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


def run_full_application_prep(
    data_dir,
    job,
    master_cv_path=None,
    runner=None,
    registry_override=None,
    privacy="cloud-ok",
):
    """Unified native workflow: master CV (read-only) -> tailored DOCX + validated PDF ->
    open browser form -> fill profile + draft & enter answers -> attach PDF -> verify DOM.
    Never clicks Submit and never modifies tracker.csv."""
    data_dir = Path(data_dir)
    job = job or {}
    company = str(job.get("company") or "Company").strip()
    role = str(job.get("role") or "Role").strip()
    url = str(job.get("url") or "").strip()
    job_text = str(job.get("text") or job.get("notes") or "").strip()
    if not url:
        return {"ok": False, "phase": "blocked", "error": "Application URL is required."}

    master = Path(master_cv_path) if master_cv_path else _find_master_cv(data_dir)
    if not master or not master.is_file():
        return {"ok": False, "phase": "blocked", "error": "Missing master CV (.docx in cv/)."}

    master_sha = cv_generator.sha256_file(master)
    stamp = date.today().isoformat()
    slug = "%s-%s-%s" % (cv_generator._slug(company), cv_generator._slug(role), stamp)
    out_docx = data_dir / "cv" / (slug + "-tailored.docx")
    out_pdf = data_dir / "cv" / (slug + "-tailored.pdf")
    answers_file = data_dir / "cv" / ("answers-%s.md" % slug)

    prompt = (
        f"Prepare the complete job application for {role} at {company}.\n"
        f"Workspace: {data_dir}\n"
        f"Hireframe scripts: {hfcore.REPO / 'scripts'}\n"
        f"Master CV (READ-ONLY, NEVER MODIFY): {master}\n"
        f"Facts source of truth: {data_dir / 'career-context.md'}\n"
        f"Application URL: {url}\n"
        f"Job description:\n{job_text[:4000]}\n\n"
        f"Steps:\n"
        f"1. Read the master CV (via python3 zipfile) and career-context.md. Write a tailored DOCX to {out_docx} and convert it to a valid PDF at {out_pdf} using {hfcore.REPO / 'scripts' / 'cv_generator.py'} (`convert_docx_to_pdf`). Run `python3 {hfcore.REPO / 'scripts' / 'cv_factcheck.py'} --facts {data_dir / 'career-context.md'} --cv {out_docx}`.\n"
        f"2. Open {url} in the authorized browser, read all form fields and mandatory open-ended questions.\n"
        f"3. Draft complete, grounded English answers for all mandatory open-ended questions (no invented metrics or [TODO] placeholders), save them to {answers_file}, and type them directly into the form fields.\n"
        f"4. Fill all verified profile fields, attach {out_pdf} (NEVER attach a 0-byte or invalid PDF), and verify all values and the attached filename in the DOM.\n"
        f"5. NEVER click Submit. NEVER touch tracker.csv. Only output `QUESTION: ...` if personal undocumented data or a real decision is required."
    )

    res = agent_sessions.start_session(
        data_dir,
        "full_application_prep",
        prompt,
        required_capabilities=("workspace_rw", "file_generation", "browser_access", "interactive"),
        metadata={
            "company": company, "role": role, "url": url,
            "out_docx": str(out_docx.relative_to(data_dir)),
            "out_pdf": str(out_pdf.relative_to(data_dir)),
            "answers_file": str(answers_file.relative_to(data_dir)),
        },
        runner=runner,
        registry_override=registry_override,
        privacy=privacy,
    )
    if cv_generator.sha256_file(master) != master_sha:
        raise RuntimeError("Master CV integrity check failed: master file was modified by agent.")
    if not res.get("ok"):
        return {"ok": False, "phase": "blocked", "error": res.get("error") or "Agent session failed", "session": res.get("session")}

    sess = res["session"]
    if sess["status"] == "waiting_user":
        return {"ok": True, "phase": "waiting_user", "pending_question": sess["pending_question"], "session": sess}

    docx_rel = str(out_docx.relative_to(data_dir)) if out_docx.is_file() else ""
    pdf_rel = str(out_pdf.relative_to(data_dir)) if out_pdf.is_file() else ""
    ans_rel = str(answers_file.relative_to(data_dir)) if answers_file.is_file() else ""

    if not docx_rel or cv_generator.validate_docx(out_docx):
        agent_sessions.update_session(data_dir, sess["id"], status="failed", phase="blocked", blocked_reason="Tailored DOCX missing or invalid.")
        return {"ok": False, "phase": "blocked", "error": "Tailored DOCX missing or invalid.", "session": agent_sessions.get_session(data_dir, sess["id"])}
    if not pdf_rel or cv_generator.validate_pdf(out_pdf):
        agent_sessions.update_session(data_dir, sess["id"], status="failed", phase="blocked", blocked_reason="Tailored PDF missing or invalid (0 bytes or truncated).")
        return {"ok": False, "phase": "blocked", "error": "Tailored PDF missing or invalid (0 bytes or truncated).", "session": agent_sessions.get_session(data_dir, sess["id"])}

    prov_rel = cv_generator._write_provenance(data_dir, slug + "-tailored", {
        "generated_at": stamp,
        "target": {"company": company, "role": role, "url": url, "listing_text_sha256": hashlib.sha256(job_text.encode("utf-8")).hexdigest()},
        "generator": "agent_execution",
        "tailoring_method": "agent_execution",
        "provider_id": sess.get("provider_id"),
        "agent_id": sess.get("agent_id"),
        "provider_session_id": sess.get("provider_session_id"),
        "master": {"file": master.name, "sha256": master_sha, "modified": False},
        "outputs": {k: {"path": v, "sha256": cv_generator.sha256_file(data_dir / v)} for k, v in (("docx", docx_rel), ("pdf", pdf_rel)) if v},
    })
    updated = agent_sessions.update_session(
        data_dir, sess["id"], phase="ready_for_review",
        documents={"docx": docx_rel, "pdf": pdf_rel, "provenance": prov_rel},
        answers_file=ans_rel,
    )
    return {
        "ok": True,
        "phase": "ready_for_review",
        "docx_path": docx_rel,
        "pdf_path": pdf_rel,
        "answers_file": ans_rel,
        "provenance_path": prov_rel,
        "master_sha256": master_sha,
        "session": updated,
    }
