#!/usr/bin/env python3
"""Fact-checked tailored CV generator for Hireframe.
Standard library only, Python 3.8+.

Uses confirmed facts from career-context.md, profile.yml, and hooks.csv,
and clones .docx master CVs without ever modifying the original master.
"""
import hashlib
import os
import re
import tempfile
import zipfile
from datetime import date
from pathlib import Path
from xml.sax.saxutils import escape as xml_escape

import browser_runtime
import context_engine
import cv_factcheck
import hfcore
import llm
import profile_store
import router


def _slug(s):
    return re.sub(r"[^a-z0-9]+", "-", (s or "").lower()).strip("-") or "role"


def sha256_file(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        while True:
            chunk = f.read(65536)
            if not chunk:
                break
            h.update(chunk)
    return h.hexdigest()


def select_relevant_hooks(data_dir, role, job_text, limit=5):
    """Select confirmed hooks from hooks.csv ranked by keyword overlap."""
    hp = Path(data_dir) / "hooks.csv"
    if not hp.is_file():
        return []
    rows = hfcore.read_csv(hp)
    tokens = {
        w for w in re.findall(r"[a-z0-9]{3,}", ("%s %s" % (role or "", job_text or "")).lower())
    }
    scored = []
    for idx, r in enumerate(rows):
        txt = " ".join(str(v or "") for v in r.values()).strip()
        if not txt:
            continue
        r_tokens = set(re.findall(r"[a-z0-9]{3,}", txt.lower()))
        overlap = len(tokens & r_tokens) if tokens else 0
        hid = (r.get("id") or r.get("hook_id") or r.get("title") or ("hook-%d" % idx)).strip()
        label = (r.get("title") or r.get("hook") or r.get("claim") or r.get("evidence") or hid).strip()
        scored.append((overlap, idx, {"id": hid, "label": label, "row": r, "overlap": overlap}))
    scored.sort(key=lambda x: (-x[0], x[1]))
    return [x[2] for x in scored[:limit]]


def clone_and_tailor_docx(master_path, out_docx_path, replacements):
    """Clone a .docx master verbatim and safely replace placeholder tokens in word/document.xml."""
    master_path = Path(master_path)
    out_docx_path = Path(out_docx_path)
    out_docx_path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".hf-docx-", suffix=".docx", dir=str(out_docx_path.parent))
    os.close(fd)
    try:
        with zipfile.ZipFile(master_path, "r") as zin, zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_DEFLATED) as zout:
            for item in zin.infolist():
                data = zin.read(item.filename)
                if item.filename == "word/document.xml":
                    xml_str = data.decode("utf-8")
                    for k, v in (replacements or {}).items():
                        xml_str = xml_str.replace(str(k), xml_escape(str(v or "")))
                    data = xml_str.encode("utf-8")
                zout.writestr(item, data)
        with zipfile.ZipFile(tmp, "r") as zchk:
            if zchk.testzip() is not None:
                return False
        os.replace(tmp, out_docx_path)
        return True
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _deterministic_cv_md(prof, job, hooks):
    name = prof.get("name") or "Candidate"
    email = prof.get("email") or ""
    loc = prof.get("location") or prof.get("based_in") or ""
    headline = prof.get("headline") or prof.get("current_role") or (job.get("role") or "Role")
    skills = ", ".join((prof.get("skills") or [])[:12])
    exp = prof.get("experience_summary") or ""
    hook_lines = "\n".join("- %s" % h["label"] for h in hooks if h.get("label"))
    parts = [
        "# %s — %s" % (name, job.get("role") or headline),
        "",
        "**Target:** %s at %s" % (job.get("role") or "", job.get("company") or ""),
        ("**Contact:** %s" % " · ".join(x for x in (email, loc) if x)) if (email or loc) else "",
        "",
        "## Headline",
        str(headline),
        "",
        "## Confirmed Experience & Summary",
        str(exp) if exp else "See confirmed career-context.md.",
        "",
        ("<h2>Skills</h2>\n" if False else "## Skills\n") + skills if skills else "",
        "",
        "## Relevant Evidence",
        hook_lines if hook_lines else "- (No matching hooks selected)",
    ]
    return "\n".join(p for p in parts if p is not None).strip() + "\n"


def generate_tailored_cv(data_dir, job, master_cv_path=None, export_pdf=False):
    """Generate a fact-checked tailored CV (.md and optional .docx/.pdf) without modifying the master."""
    data_dir = Path(data_dir)
    company = (job or {}).get("company") or "Company"
    role = (job or {}).get("role") or "Role"
    job_text = (job or {}).get("text") or ""

    cc_path = data_dir / "career-context.md"
    facts = cc_path.read_text(encoding="utf-8") if cc_path.is_file() else ""
    prof = profile_store.load_profile(data_dir)
    hooks = select_relevant_hooks(data_dir, role, job_text, limit=5)

    cfg = hfcore.settings(data_dir, hfcore.read_config())
    privacy = cfg.get("PRIVACY", "local-only")
    routed = router.route_task("cv_adaptation", privacy=privacy, data_dir=data_dir)
    prov = routed.get("provider")

    md_text = ""
    if routed.get("mode") == "model" and prov:
        try:
            ctx = context_engine.build_context(
                "cv_adaptation",
                data_dir,
                job={"company": company, "role": role, "location": (job or {}).get("location") or "", "text": job_text},
                extra="Relevant evidence hooks:\n" + "\n".join("- " + h["label"] for h in hooks),
            )
            md_text, _u = llm.ask_with_usage(ctx["user"], system=ctx["system"], cfg=cfg, max_tokens=700, provider_obj=prov)
        except Exception:
            md_text = ""

    if not md_text or not md_text.strip():
        md_text = _deterministic_cv_md(prof, job or {}, hooks)

    fc = cv_factcheck.check(md_text, facts)
    if not fc.get("ok"):
        return {
            "ok": False,
            "fact_check_ok": False,
            "fact_errors": list(fc.get("errors") or []),
            "fact_warnings": list(fc.get("warnings") or []),
            "md_path": "",
            "docx_path": "",
            "pdf_path": "",
            "pdf_generated": False,
            "evidence_used": [],
        }

    cv_dir = data_dir / "cv"
    cv_dir.mkdir(parents=True, exist_ok=True)
    stamp = date.today().isoformat()
    base = "%s-%s-%s-tailored" % (_slug(company), _slug(role), stamp)

    md_path = cv_dir / (base + ".md")
    hfcore.write_text_atomic(md_path, md_text)

    docx_rel = ""
    master_sha = ""
    if master_cv_path:
        mp = Path(master_cv_path)
        if mp.is_file() and mp.suffix.lower() == ".docx":
            master_sha = sha256_file(mp)
            out_docx = cv_dir / (base + ".docx")
            ok_docx = clone_and_tailor_docx(
                mp,
                out_docx,
                {
                    "{{TARGET_ROLE}}": role,
                    "{{COMPANY}}": company,
                    "{{HEADLINE}}": prof.get("headline") or role,
                    "{{SUMMARY}}": md_text[:1200],
                },
            )
            if sha256_file(mp) != master_sha:
                raise RuntimeError("Master CV integrity check failed: master file was modified.")
            if ok_docx:
                docx_rel = str(out_docx.relative_to(data_dir))

    pdf_rel = ""
    pdf_generated = False
    if export_pdf and browser_runtime.detect_runtime().get("available"):
        out_pdf = cv_dir / (base + ".pdf")
        try:
            browser_runtime.BROWSER.export_pdf(data_dir, out_pdf)
            if out_pdf.is_file():
                pdf_rel = str(out_pdf.relative_to(data_dir))
                pdf_generated = True
        except Exception:
            pdf_generated = False

    return {
        "ok": True,
        "fact_check_ok": True,
        "fact_errors": [],
        "fact_warnings": list(fc.get("warnings") or []),
        "md_path": str(md_path.relative_to(data_dir)),
        "docx_path": docx_rel,
        "pdf_path": pdf_rel,
        "pdf_generated": pdf_generated,
        "evidence_used": [h["id"] for h in hooks],
        "master_sha256": master_sha,
    }


def mark_hooks_placed(data_dir, hook_ids, target_label):
    """Mark verified hooks as placed in hooks.csv inside a locked transaction."""
    if not hook_ids:
        return 0
    hp = Path(data_dir) / "hooks.csv"
    if not hp.is_file():
        return 0
    id_set = {str(x).strip() for x in hook_ids if str(x).strip()}
    updated = 0
    with hfcore.locked_file(hp):
        rows = hfcore.read_csv(hp)
        if not rows:
            return 0
        head = list(rows[0].keys())
        if "placed_in" not in head:
            head.append("placed_in")
        for r in rows:
            hid = (r.get("id") or r.get("hook_id") or r.get("title") or "").strip()
            if hid in id_set:
                cur = (r.get("placed_in") or "").strip()
                if target_label not in cur:
                    r["placed_in"] = (cur + "; " + target_label).strip("; ")
                    updated += 1
        if updated:
            hfcore.write_csv(hp, rows, head)
    return updated
