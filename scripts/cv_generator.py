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


_SUMMARY_HEADINGS = {
    "summary", "professional summary", "profile", "about", "about me",
    "objective", "career objective", "resumen", "resumen profesional", "perfil",
}


def tailor_docx_structured(master_path, out_docx_path, replacements, summary_text):
    """Clone a .docx master verbatim and tailor either {{...}} placeholders or the Summary body paragraph.
    Returns (ok, method, reason)."""
    import shutil
    import subprocess
    import sys
    import xml.etree.ElementTree as ET

    master_path = Path(master_path)
    out_docx_path = Path(out_docx_path)
    with zipfile.ZipFile(master_path, "r") as z:
        master_xml = z.read("word/document.xml").decode("utf-8") if "word/document.xml" in z.namelist() else ""
    present = [k for k in replacements if k in master_xml]
    if present:
        clone_and_tailor_docx(master_path, out_docx_path, replacements)
        return True, "docx_placeholders", ""

    W_NS = "http://schemas.openxmlformats.org/wordprocessingml/2006/main"
    ET.register_namespace("w", W_NS)
    try:
        root = ET.fromstring(master_xml)
    except ET.ParseError as e:
        return False, "unrecognized_docx_structure", "Could not parse word/document.xml: %s" % e

    body = root.find("{%s}body" % W_NS)
    if body is None:
        return False, "unrecognized_docx_structure", "Master .docx has no w:body element."

    children = list(body)
    target_p = None
    for idx, el in enumerate(children):
        if el.tag != "{%s}p" % W_NS:
            continue
        txt = "".join(t.text or "" for t in el.iter("{%s}t" % W_NS)).strip().rstrip(":").lower()
        if txt in _SUMMARY_HEADINGS:
            for nxt in children[idx + 1:]:
                if nxt.tag == "{%s}p" % W_NS:
                    target_p = nxt
                    break
            break

    if target_p is None:
        return False, "unrecognized_docx_structure", (
            "Master .docx has no {{TARGET_ROLE}}/{{SUMMARY}} placeholders and no Summary/Profile heading."
        )

    ppr = target_p.find("{%s}pPr" % W_NS)
    first_r = target_p.find("{%s}r" % W_NS)
    rpr = first_r.find("{%s}rPr" % W_NS) if first_r is not None else None
    for child in list(target_p):
        if child is not ppr:
            target_p.remove(child)
    new_r = ET.Element("{%s}r" % W_NS)
    if rpr is not None:
        new_r.append(rpr)
    new_t = ET.Element("{%s}t" % W_NS)
    new_t.set("{http://www.w3.org/XML/1998/namespace}space", "preserve")
    new_t.text = summary_text
    new_r.append(new_t)
    target_p.append(new_r)

    new_xml = ET.tostring(root, encoding="utf-8", xml_declaration=True)
    out_docx_path.parent.mkdir(parents=True, exist_ok=True)
    tmp = out_docx_path.with_suffix(".docx.tmp")
    with zipfile.ZipFile(master_path, "r") as zin, zipfile.ZipFile(tmp, "w", compression=zipfile.ZIP_DEFLATED) as zout:
        for item in zin.infolist():
            data = new_xml if item.filename == "word/document.xml" else zin.read(item.filename)
            zout.writestr(item, data)
    os.replace(tmp, out_docx_path)
    return True, "docx_summary_section", ""


def convert_docx_to_pdf(docx_path, out_pdf):
    """Convert a tailored .docx directly to PDF preserving layout. Never falls back to Markdown."""
    import shutil
    import subprocess
    import sys

    docx_path = Path(docx_path).resolve()
    out_pdf = Path(out_pdf).resolve()
    soffice = os.environ.get("HIREFRAME_SOFFICE_BIN") or shutil.which("soffice") or shutil.which("libreoffice")
    if soffice:
        try:
            subprocess.run(
                [soffice, "--headless", "--convert-to", "pdf", "--outdir", str(out_pdf.parent), str(docx_path)],
                check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30,
            )
            produced = out_pdf.parent / (docx_path.stem + ".pdf")
            if produced.is_file() and produced != out_pdf:
                os.replace(produced, out_pdf)
            if out_pdf.is_file() and not validate_pdf(out_pdf):
                return Path(soffice).name
        except Exception as e:
            raise CvGenerationError("DOCX-to-PDF conversion via %s failed: %s" % (soffice, e))

    if (
        sys.platform == "darwin"
        and os.environ.get("HIREFRAME_DISABLE_HEADLESS_PDF") != "1"
        and os.environ.get("HIREFRAME_DISABLE_OSASCRIPT_PDF") != "1"
    ):
        textutil = shutil.which("textutil") or ("/usr/bin/textutil" if os.path.isfile("/usr/bin/textutil") else None)
        chrome_candidates = [
            os.environ.get("HIREFRAME_CHROME_BIN") or "",
            "/Applications/Google Chrome.app/Contents/MacOS/Google Chrome",
            "/Applications/Chromium.app/Contents/MacOS/Chromium",
            shutil.which("google-chrome") or "",
            shutil.which("chromium") or "",
        ]
        chrome = next((c for c in chrome_candidates if c and os.path.isfile(c)), None)
        if textutil and chrome:
            with tempfile.TemporaryDirectory(prefix="hf-pdf-") as tmp_dir:
                tmp_html = Path(tmp_dir) / (docx_path.stem + ".html")
                try:
                    subprocess.run(
                        [textutil, "-convert", "html", str(docx_path), "-output", str(tmp_html)],
                        check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=25, stdin=subprocess.DEVNULL,
                    )
                    if tmp_html.is_file():
                        html_txt = tmp_html.read_text(encoding="utf-8", errors="replace")
                        page_css = "<style>@page{size:A4;margin:14mm 16mm}</style>"
                        if "</head>" in html_txt:
                            html_txt = html_txt.replace("</head>", page_css + "</head>", 1)
                        else:
                            html_txt = page_css + html_txt
                        tmp_html.write_text(html_txt, encoding="utf-8")
                        out_pdf.parent.mkdir(parents=True, exist_ok=True)
                        subprocess.run(
                            [chrome, "--headless=new", "--disable-gpu", "--no-pdf-header-footer", f"--print-to-pdf={out_pdf}", tmp_html.as_uri()],
                            check=True, stdout=subprocess.PIPE, stderr=subprocess.PIPE, timeout=30, stdin=subprocess.DEVNULL,
                        )
                        if out_pdf.is_file() and not validate_pdf(out_pdf):
                            return "textutil_chrome_headless"
                except Exception:
                    pass

    raise CvGenerationError(
        "No background DOCX-to-PDF converter succeeded (DOCX is preserved; install LibreOffice `soffice` or ensure Chrome headless is available)."
    )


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


def _fact_section(facts, *names):
    """Body of the first matching `## heading` in career-context.md, as the person confirmed it."""
    for n in names:
        m = re.search(r"^##\s+%s[^\n]*\n(.*?)(?=^##\s|\Z)" % re.escape(n), facts or "", re.M | re.S | re.I)
        body = re.sub(r"<!--.*?-->", "", m.group(1), flags=re.S).strip() if m else ""
        if body:
            return body
    return ""


def _history_md(body):
    """Layout only: the first line of each job in bold, its dates below, the rest as bullets. The words do not change."""
    if re.search(r"^\s*(?:[-*]|###|\||\*\*)", body, re.M):
        return body  # already has its own structure
    out = []
    for block in re.split(r"\n\s*\n", body):
        lines = [x.strip() for x in block.split("\n") if x.strip()]
        if len(lines) < 2:
            out += lines + [""]
            continue
        out.append("**%s**" % lines[0].replace("*", ""))
        for k, x in enumerate(lines[1:]):
            out.append(x if k == 0 and re.search(r"\b(?:19|20)\d{2}\b", x) else "- " + x)
        out.append("")
    return "\n".join(out).strip()


def _skills_for(prof, job):
    """The person's own skills, the ones this job names first."""
    text = (job.get("text") or "").lower()
    skills = [x for x in prof.get("skills") or [] if str(x).strip()]
    return ", ".join(sorted(skills, key=lambda x: str(x).lower() not in text)[:16])


def _has_heading(md, *words):
    return any(re.search(r"\b(?:%s)\b" % "|".join(words), h, re.I) for h in re.findall(r"^#{1,3}\s+(.+)$", md or "", re.M))


def _compose_cv(prof, job, hooks, facts, body=""):
    """A whole CV. `body` is the tailored opening a model wrote; everything else is copied from confirmed facts."""
    contact = " · ".join(str(x) for x in (prof.get("email"), prof.get("phone"), prof.get("location") or prof.get("based_in"), prof.get("portfolio"), prof.get("linkedin")) if x)
    made_for = "<!-- Tailored for %s at %s. This line is not printed. -->" % tuple(str(job.get(k) or "").replace("--", " ") for k in ("role", "company"))
    parts = [made_for, "# %s" % (prof.get("name") or ""), contact, ""]
    if body.strip():
        parts += [body.strip(), ""]
    else:
        parts += ["## %s" % (prof.get("headline") or prof.get("current_role") or job.get("role") or "Profile")]
        parts += [str(prof["experience_summary"])] if prof.get("experience_summary") else []
        parts.append("")
    skills = _skills_for(prof, job)
    if skills and not _has_heading(body, "skills"):
        parts += ["## Skills", skills, ""]
    marks = ["- %s" % h["label"] for h in hooks if h.get("label") and h["label"] not in body]
    if marks:
        parts += ["## Selected results"] + marks + [""]
    exp = _fact_section(facts, "employment history", "experience", "work history")
    if exp and not _has_heading(body, "experience", "employment", "history"):
        parts += ["## Experience", _history_md(exp), ""]
    edu = _fact_section(facts, "education") or str(prof.get("education_summary") or "")
    if edu and not _has_heading(body, "education"):
        parts += ["## Education", edu, ""]
    langs = ", ".join("%s (%s)" % (x["lang"], x["level"]) if x.get("level") else x["lang"] for x in prof.get("languages") or [] if x.get("lang"))
    if langs and not _has_heading(body, "languages"):
        parts += ["## Languages", langs, ""]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(parts)).strip() + "\n"


def _split_model_text(md):
    """(opening of the CV, cover note). Models are asked for both at once; a cover note does not belong in a CV."""
    md = re.sub(r"^```\w*\s*$", "", md or "", flags=re.M).strip()
    m = re.search(r"^(?:#{1,3}\s*|\*\*)[^\n]*\bcover\b[^\n]*$", md, re.M | re.I)
    cv, note = (md[:m.start()], md[m.end():]) if m else (md, "")
    cv = re.sub(r"\A#\s+[^\n]*\n?", "", cv.strip())  # the title is always the person's name
    cv = re.sub(r"^\*\*(?:Target|Contact):\*\*[^\n]*\n?", "", cv, flags=re.M)
    return cv.strip(), note.strip()


def _summary_text(md, prof):
    """Only the summary, for the summary paragraph of a Word CV."""
    m = re.search(r"^#{1,3}\s+[^\n]*(?:summary|profile|resumen|perfil)[^\n]*\n(.*?)(?=^#|\Z)", md, re.M | re.S | re.I)
    body = _plain(m.group(1)) if m else ""
    return (body or str(prof.get("experience_summary") or "") or _plain(md))[:1200]


# ---------------------------------------------------------------- output validation
def validate_md(text):
    problems = []
    if not text or len(text.strip()) < 80:
        problems.append("markdown CV is empty or too short")
    if not re.search(r"^#\s+\S", text or "", re.M):
        problems.append("markdown CV has no title heading")
    return problems


def validate_docx(path, expect_tokens=(), forbid_tokens=("{{", "}}")):
    """A .docx must be a valid zip with well-formed word/document.xml, contain the text we
    substituted, and carry no unreplaced placeholder."""
    import xml.dom.minidom
    problems = []
    try:
        with zipfile.ZipFile(path) as z:
            if z.testzip() is not None:
                return ["docx zip is corrupt"]
            names = set(z.namelist())
            if "word/document.xml" not in names or "[Content_Types].xml" not in names:
                return ["docx is missing word/document.xml or [Content_Types].xml"]
            raw = z.read("word/document.xml").decode("utf-8")
    except (OSError, zipfile.BadZipFile, UnicodeDecodeError) as e:
        return ["docx cannot be read: %s" % e]
    try:
        xml.dom.minidom.parseString(raw.encode("utf-8"))
    except Exception as e:  # noqa: BLE001 - any parse failure means an unreadable document
        return ["docx document.xml is not well-formed: %s" % str(e)[:80]]
    text = re.sub(r"<[^>]+>", "", raw)
    for t in expect_tokens:
        if t and xml_escape(str(t)) not in text and str(t) not in text:
            problems.append("docx does not contain expected text %r" % str(t)[:40])
    for t in forbid_tokens:
        if t in text:
            problems.append("docx still contains placeholder text %r" % t)
    return problems


def validate_pdf(path):
    try:
        raw = Path(path).read_bytes()
    except OSError as e:
        return ["pdf cannot be read: %s" % e]
    problems = []
    if not raw.startswith(b"%PDF-"):
        problems.append("pdf has no %PDF header")
    if len(raw) < 1500:
        problems.append("pdf is implausibly small (%d bytes)" % len(raw))
    if b"%%EOF" not in raw[-1024:]:
        problems.append("pdf is truncated (no %%EOF)")
    return problems


def _plain(md):
    t = re.sub(r"[*_`#]+", "", re.sub(r"<!--.*?-->", "", md or "", flags=re.S))
    return re.sub(r"\s+", " ", t).strip()


def _md_to_html(md, title):
    from html import escape
    out, in_list = [], False
    for line in re.sub(r"<!--.*?-->", "", md or "", flags=re.S).splitlines():
        if line.startswith("- "):
            if not in_list:
                out.append("<ul>")
                in_list = True
            out.append("<li>%s</li>" % escape(line[2:]))
            continue
        if in_list:
            out.append("</ul>")
            in_list = False
        m = re.match(r"(#{1,3})\s+(.*)", line)
        if m:
            out.append("<h%d>%s</h%d>" % (len(m.group(1)), escape(m.group(2)), len(m.group(1))))
        elif line.strip():
            out.append("<p>%s</p>" % re.sub(r"\*\*(.+?)\*\*", r"<b>\1</b>", escape(line)))
    if in_list:
        out.append("</ul>")
    return ("<!doctype html><meta charset=utf-8><title>%s</title><style>body{font:11pt/1.4 -apple-system,Helvetica,Arial,sans-serif;"
            "margin:18mm}h1{font-size:18pt}h2{font-size:13pt;border-bottom:1px solid #999;margin-top:14pt}ul{padding-left:16pt}</style>%s"
            % (escape(title), "\n".join(out)))


def _render_pdf(data_dir, md_text, out_pdf, title):
    """Render this CV (never whatever page is open) to PDF. Raises with a reason, never falls back."""
    rt = browser_runtime.detect_runtime()
    if not rt.get("available") and not os.environ.get("HIREFRAME_BROWSER_WORKER"):
        raise CvGenerationError("PDF export needs the browser runtime, which is unavailable: %s" % (rt.get("reason") or "not installed"))
    started_here = False
    try:
        if not browser_runtime.BROWSER.status(data_dir).get("active"):
            browser_runtime.BROWSER.start(data_dir, headless=True, agent_id="milo")
            started_here = True
        browser_runtime.BROWSER.render_html_pdf(data_dir, _md_to_html(md_text, title), out_pdf)
    except browser_runtime.BrowserRuntimeError as e:
        raise CvGenerationError("PDF export failed (%s): %s" % (e.error_code, e))
    finally:
        if started_here:
            browser_runtime.BROWSER.stop(data_dir)


class CvGenerationError(RuntimeError):
    pass


def _fail(errors, **extra):
    base = {"ok": False, "fact_check_ok": True, "fact_errors": [], "fact_warnings": [], "md_path": "", "docx_path": "",
            "pdf_path": "", "pdf_generated": False, "evidence_used": [], "error": "; ".join(errors), "errors": list(errors),
            "docx_tailored": False, "provenance_path": ""}
    base.update(extra)
    return base


def generate_tailored_cv(data_dir, job, master_cv_path=None, export_pdf=False):
    """Generate a fact-checked, validated, traceable tailored CV without modifying the master.

    Returns ok False with an explicit `error` when required facts are missing, the fact check
    fails, a requested PDF cannot be produced, or any output fails validation. Nothing is
    substituted silently."""
    data_dir = Path(data_dir)
    job = job or {}
    company = job.get("company") or "Company"
    role = job.get("role") or "Role"
    job_text = job.get("text") or ""

    cc_path = data_dir / "career-context.md"
    facts = cc_path.read_text(encoding="utf-8") if cc_path.is_file() else ""
    if not facts.strip():
        return _fail(["career-context.md is missing or empty: there are no confirmed facts to build a CV from. Run onboarding."])
    prof = profile_store.load_profile(data_dir)
    if not (prof.get("name") or "").strip():
        return _fail(["career-context.md has no name; refusing to produce a CV with a placeholder name."])
    hooks = select_relevant_hooks(data_dir, role, job_text, limit=5)

    cfg = hfcore.settings(data_dir, hfcore.read_config())
    privacy = cfg.get("PRIVACY", "local-only")
    routed = router.route_task("cv_adaptation", privacy=privacy, data_dir=data_dir)
    prov = routed.get("provider")

    md_text, generator, fallback_reason = "", "deterministic", ""
    if routed.get("mode") == "model" and prov:
        try:
            ctx = context_engine.build_context(
                "cv_adaptation",
                data_dir,
                job={"company": company, "role": role, "location": job.get("location") or "", "text": job_text},
                extra="Relevant evidence hooks:\n" + "\n".join("- " + h["label"] for h in hooks),
            )
            md_text, _u = llm.ask_with_usage(ctx["user"], system=ctx["system"], cfg=cfg, max_tokens=700, provider_obj=prov)
            generator = "model"
        except Exception as e:  # noqa: BLE001 - recorded in provenance, then deterministic text from the same facts
            md_text, fallback_reason = "", "model call failed: %s" % str(e)[:120]
    opening, note = _split_model_text(md_text)
    if not opening:
        generator = "deterministic"
    summary = _summary_text(opening, prof) if opening else str(prof.get("experience_summary") or "")
    md_text = _compose_cv(prof, job, hooks, facts, opening)

    job_meta = "%s %s" % (role, company)
    job_allow = set(re.findall(r"\b(?:19|20)\d{2}\b|\d[\d.,]*\s?(?:%|\+|k|K|m|M)?", job_meta))
    job_allow |= {w for w in re.findall(r"\b[A-Z][a-zA-Z0-9&\-]{2,}(?:[ \t]+[A-Z][a-zA-Z0-9&\-]{2,})*\b", job_meta)}
    fc = cv_factcheck.check(md_text + ("\n" + note if note else ""), facts, allow=job_allow)
    if not fc.get("ok"):
        return _fail(["fact check failed: " + "; ".join(fc.get("errors") or [])[:300]], fact_check_ok=False,
                     fact_errors=list(fc.get("errors") or []), fact_warnings=list(fc.get("warnings") or []))
    problems = validate_md(md_text)
    if problems:
        return _fail(problems)

    cv_dir = data_dir / "cv"
    cv_dir.mkdir(parents=True, exist_ok=True)
    stamp = date.today().isoformat()
    base = "%s-%s-%s-tailored" % (_slug(company), _slug(role), stamp)
    warnings = list(fc.get("warnings") or [])
    md_path = cv_dir / (base + ".md")
    hfcore.write_text_atomic(md_path, md_text)
    if note:
        hfcore.write_text_atomic(cv_dir / (base.replace("-tailored", "") + "-note.md"), note + "\n")

    docx_rel, master_sha, docx_tailored, tailoring_method, pdf_converter = "", "", False, "markdown_only", ""
    if master_cv_path:
        mp = Path(master_cv_path)
        if not mp.is_file() or mp.suffix.lower() != ".docx":
            return _fail(["Master CV file not found or not a .docx: %s" % master_cv_path])
        master_sha = sha256_file(mp)
        repl = {"{{TARGET_ROLE}}": role, "{{COMPANY}}": company, "{{HEADLINE}}": prof.get("headline") or role,
                "{{SUMMARY}}": summary or _plain(md_text)[:1200]}
        out_docx = cv_dir / (base + ".docx")
        ok_docx, tailoring_method, reason = tailor_docx_structured(mp, out_docx, repl, summary or _plain(md_text)[:1200])
        if sha256_file(mp) != master_sha:
            raise RuntimeError("Master CV integrity check failed: master file was modified.")
        if not ok_docx:
            return _fail([reason], md_path=str(md_path.relative_to(data_dir)), master_sha256=master_sha, fact_warnings=warnings)
        bad = validate_docx(out_docx)
        if bad:
            out_docx.unlink()
            return _fail(["docx validation failed: " + "; ".join(bad)])
        docx_rel, docx_tailored = str(out_docx.relative_to(data_dir)), True

    pdf_rel, pdf_generated = "", False
    if export_pdf:
        out_pdf = cv_dir / (base + ".pdf")
        try:
            if master_cv_path and docx_tailored:
                pdf_converter = convert_docx_to_pdf(cv_dir / (base + ".docx"), out_pdf)
            else:
                _render_pdf(data_dir, md_text, out_pdf, "%s - %s" % (prof.get("name") or "", role))
                pdf_converter = "playwright_markdown"
            bad = validate_pdf(out_pdf)
            if bad:
                out_pdf.unlink()
                raise CvGenerationError("PDF validation failed: " + "; ".join(bad))
            pdf_rel, pdf_generated = str(out_pdf.relative_to(data_dir)), True
        except CvGenerationError as e:
            return _fail([str(e)], md_path=str(md_path.relative_to(data_dir)), docx_path=docx_rel, docx_tailored=docx_tailored,
                         fact_warnings=warnings, evidence_used=[h["id"] for h in hooks], master_sha256=master_sha)

    prov_rel = _write_provenance(data_dir, base, {
        "generated_at": date.today().isoformat(), "target": {"company": company, "role": role, "url": job.get("url") or "",
                                                              "listing_text_sha256": hashlib.sha256(job_text.encode("utf-8")).hexdigest()},
        "generator": generator, "tailoring_method": tailoring_method, "pdf_converter": pdf_converter, "fallback_reason": fallback_reason,
        "sources": {n: sha256_file(data_dir / n) for n in ("career-context.md", "profile.yml", "hooks.csv") if (data_dir / n).is_file()},
        "master": {"file": Path(master_cv_path).name if master_cv_path else "", "sha256": master_sha, "modified": False},
        "evidence_used": [{"id": h["id"], "label": h["label"]} for h in hooks],
        "fact_check": {"ok": True, "warnings": warnings},
        "outputs": {k: {"path": v, "sha256": sha256_file(data_dir / v)} for k, v in
                    (("md", str(md_path.relative_to(data_dir))), ("docx", docx_rel), ("pdf", pdf_rel)) if v},
    })
    return {
        "ok": True,
        "fact_check_ok": True,
        "fact_errors": [],
        "fact_warnings": warnings,
        "md_path": str(md_path.relative_to(data_dir)),
        "docx_path": docx_rel,
        "docx_tailored": docx_tailored,
        "pdf_path": pdf_rel,
        "pdf_generated": pdf_generated,
        "provenance_path": prov_rel,
        "evidence_used": [h["id"] for h in hooks],
        "master_sha256": master_sha,
        "error": "",
        "errors": [],
    }


def _write_provenance(data_dir, base, doc):
    import json
    p = Path(data_dir) / "cv" / (base + ".provenance.json")
    hfcore.write_text_atomic(p, json.dumps(doc, indent=2, ensure_ascii=False) + "\n")
    return str(p.relative_to(data_dir))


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
