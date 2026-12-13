#!/usr/bin/env python3
"""Structured profile persistence for hireframe. Standard library only, Python 3.8+.

Combines <DATA_DIR>/profile.yml (hard gates & search preferences) and
<DATA_DIR>/career-context.md (basics & confirmed background) without overwriting
detailed sections like Employment history, Case studies, or Do not claim.
"""
import os
import re
import tempfile
from datetime import date
from pathlib import Path

import hfcore


def _write_atomic(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".hf-prof-", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        if path.exists():
            os.chmod(tmp, os.stat(path).st_mode & 0o777)
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _backup(path, tag="profile"):
    p = Path(path)
    if not p.exists():
        return
    dst = p.parent / ("%s.before-%s-%s%s" % (p.stem, tag, date.today().isoformat(), p.suffix))
    if not dst.exists():
        dst.write_bytes(p.read_bytes())


def _yaml_scalar(v):
    if v is True:
        return "true"
    if v is False:
        return "false"
    if v is None:
        return "null"
    if isinstance(v, (int, float)):
        return str(v)
    s = str(v)
    if not s or any(ch in s for ch in (":", "#", "[", "]", "{", "}", "\n")) or s[0] in ("-", "?", "*", "!", "&", "%", "@", "`", "'", '"') or s.lower() in ("true", "false", "yes", "no", "null", "~"):
        return '"' + s.replace("\\", "\\\\").replace('"', '\\"') + '"'
    return s


def _dump_yaml(obj, indent=0):
    lines = []
    pad = "  " * indent
    for k, v in obj.items():
        if isinstance(v, dict):
            lines.append("%s%s:" % (pad, k))
            lines.append(_dump_yaml(v, indent + 1))
        elif isinstance(v, list):
            if not v:
                lines.append("%s%s: []" % (pad, k))
            elif all(isinstance(x, dict) for x in v):
                lines.append("%s%s:" % (pad, k))
                for item in v:
                    pairs = ", ".join("%s: %s" % (ik, _yaml_scalar(iv)) for ik, iv in item.items())
                    lines.append("%s  - { %s }" % (pad, pairs))
            else:
                lines.append("%s%s:" % (pad, k))
                for item in v:
                    lines.append("%s  - %s" % (pad, _yaml_scalar(item)))
        else:
            lines.append("%s%s: %s" % (pad, k, _yaml_scalar(v)))
    return "\n".join(lines)


def _parse_list(val):
    if isinstance(val, list):
        return [str(x).strip() for x in val if str(x).strip()]
    if isinstance(val, str):
        return [x.strip() for x in re.split(r"[,;\n]+", val) if x.strip()]
    return []


def _read_career_context(data_dir):
    p = Path(data_dir) / "career-context.md"
    if not p.exists():
        return ""
    try:
        return p.read_text(encoding="utf-8")
    except OSError:
        return ""


def _extract_basics(text):
    out = {
        "name": "",
        "headline": "",
        "current_role": "",
        "years_experience": "",
        "location": "",
        "email": "",
        "portfolio": "",
        "linkedin": "",
        "availability": "",
        "skills": [],
        "experience_summary": "",
        "education_summary": "",
    }
    if not text:
        return out
    sec = ""
    key_map = {
        "name": "name",
        "headline": "headline",
        "current role": "current_role",
        "years of experience": "years_experience",
        "location": "location",
        "contact email": "email",
        "email": "email",
        "portfolio": "portfolio",
        "linkedin": "linkedin",
        "availability / notice period": "availability",
        "availability": "availability",
    }
    for raw in text.splitlines():
        line = raw.strip()
        m_sec = re.match(r"^##\s+(.*)$", line)
        if m_sec:
            sec = m_sec.group(1).strip().lower()
            continue
        if sec == "basics" and ":" in line:
            k, v = line.split(":", 1)
            mapped = key_map.get(k.strip().lower())
            if mapped:
                out[mapped] = v.strip()
        elif sec == "skills" and line.startswith("- "):
            out["skills"].extend(_parse_list(line[2:]))
        elif sec == "profile summary" and line and not line.startswith("#"):
            out["experience_summary"] = (out["experience_summary"] + "\n" + line).strip()
        elif sec == "education summary" and line and not line.startswith("#"):
            out["education_summary"] = (out["education_summary"] + "\n" + line).strip()
    return out


def _update_career_context(existing, payload):
    if not existing.strip():
        existing = (
            "# Career context (source of truth)\n\n"
            "Every CV, cover note and screening answer is built from this file only.\n"
            "If it is not here, the agent asks you. It never invents.\n"
        )
    basics_lines = [
        "## Basics",
        "Name: %s" % (payload.get("name") or ""),
        "Headline: %s" % (payload.get("headline") or ""),
        "Current role: %s" % (payload.get("current_role") or ""),
        "Years of experience: %s" % (payload.get("years_experience") or ""),
        "Location: %s" % (payload.get("location") or ""),
        "Contact email: %s" % (payload.get("email") or ""),
        "Portfolio: %s" % (payload.get("portfolio") or ""),
        "LinkedIn: %s" % (payload.get("linkedin") or ""),
        "Availability / notice period: %s" % (payload.get("availability") or ""),
    ]
    basics_block = "\n".join(basics_lines)

    # Replace ## Basics section if present, else append
    sec_re = re.compile(r"(?ms)^## Basics\b.*?(?=^## |\Z)")
    if sec_re.search(existing):
        text = sec_re.sub(basics_block + "\n\n", existing, count=1)
    else:
        text = existing.rstrip() + "\n\n" + basics_block + "\n"

    # Update ## Languages if provided
    langs = payload.get("languages") or []
    if langs:
        lang_lines = ["## Languages"]
        for l in langs:
            if isinstance(l, dict) and l.get("lang"):
                lang_lines.append("- %s, %s" % (l["lang"], l.get("level") or "professional"))
        lang_block = "\n".join(lang_lines)
        l_re = re.compile(r"(?ms)^## Languages\b.*?(?=^## |\Z)")
        if l_re.search(text):
            text = l_re.sub(lang_block + "\n\n", text, count=1)
        else:
            text = text.rstrip() + "\n\n" + lang_block + "\n"

    # Update ## Skills if provided
    skills = _parse_list(payload.get("skills"))
    if "skills" in payload:
        sk_block = "## Skills\n" + ("\n".join("- " + s for s in skills) if skills else "- ")
        s_re = re.compile(r"(?ms)^## Skills\b.*?(?=^## |\Z)")
        if s_re.search(text):
            text = s_re.sub(sk_block + "\n\n", text, count=1)
        else:
            text = text.rstrip() + "\n\n" + sk_block + "\n"

    # Update optional summaries
    for key, heading in (("experience_summary", "Profile summary"), ("education_summary", "Education summary")):
        if key in payload:
            val = (payload.get(key) or "").strip()
            h_re = re.compile(r"(?ms)^## %s\b.*?(?=^## |\Z)" % re.escape(heading))
            if val:
                blk = "## %s\n%s" % (heading, val)
                if h_re.search(text):
                    text = h_re.sub(blk + "\n\n", text, count=1)
                else:
                    text = text.rstrip() + "\n\n" + blk + "\n"
            elif h_re.search(text):
                text = h_re.sub("", text, count=1)

    return text.rstrip() + "\n"


def load_profile(data_dir):
    data_dir = Path(data_dir)
    prof = hfcore.load_yaml(data_dir / "profile.yml") or {}
    cc_text = _read_career_context(data_dir)
    basics = _extract_basics(cc_text)
    geo = prof.get("geography") if isinstance(prof.get("geography"), dict) else {}
    langs = []
    for l in (prof.get("languages") or []):
        if isinstance(l, dict):
            langs.append({"lang": str(l.get("lang") or ""), "level": str(l.get("level") or "professional")})
        elif isinstance(l, str) and l.strip():
            langs.append({"lang": l.strip(), "level": "professional"})

    return {
        "name": basics["name"],
        "headline": basics["headline"],
        "current_role": basics["current_role"],
        "years_experience": basics["years_experience"],
        "location": basics["location"] or str(geo.get("based_in") or ""),
        "email": basics["email"],
        "portfolio": basics["portfolio"],
        "linkedin": basics["linkedin"],
        "availability": basics["availability"],
        "skills": basics["skills"],
        "experience_summary": basics["experience_summary"],
        "education_summary": basics["education_summary"],
        "target_roles": _parse_list(prof.get("target_roles")),
        "preferred_industries": _parse_list(prof.get("preferred_industries")),
        "work_mode": str(prof.get("work_mode") or "remote_only"),
        "based_in": str(geo.get("based_in") or basics["location"] or ""),
        "eligible_regions": _parse_list(geo.get("eligible_regions")),
        "need_explicit_country_list": bool(geo.get("need_explicit_country_list", True)),
        "work_authorization": str(prof.get("work_authorization") or ""),
        "salary_expectation": str(prof.get("salary_expectation") or ""),
        "languages": langs,
        "seniority_band": _parse_list(prof.get("seniority_band")),
        "apply_threshold": float(prof.get("apply_threshold") or 4.0),
        "never_apply": _parse_list(prof.get("never_apply")),
    }


def save_profile(data_dir, payload):
    data_dir = Path(data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)
    prof_path = data_dir / "profile.yml"
    cc_path = data_dir / "career-context.md"

    existing_prof = hfcore.load_yaml(prof_path) or {}
    existing_prof["target_roles"] = _parse_list(payload.get("target_roles"))
    existing_prof["preferred_industries"] = _parse_list(payload.get("preferred_industries"))
    existing_prof["work_mode"] = str(payload.get("work_mode") or "remote_only")
    existing_prof["geography"] = {
        "based_in": str(payload.get("based_in") or payload.get("location") or ""),
        "eligible_regions": _parse_list(payload.get("eligible_regions")),
        "need_explicit_country_list": bool(payload.get("need_explicit_country_list", True)),
    }
    langs = []
    for l in (payload.get("languages") or []):
        if isinstance(l, dict) and str(l.get("lang") or "").strip():
            langs.append({"lang": str(l["lang"]).strip(), "level": str(l.get("level") or "professional").strip()})
    existing_prof["languages"] = langs
    existing_prof["work_authorization"] = str(payload.get("work_authorization") or "")
    existing_prof["salary_expectation"] = str(payload.get("salary_expectation") or "")
    existing_prof["seniority_band"] = _parse_list(payload.get("seniority_band"))
    try:
        existing_prof["apply_threshold"] = float(payload.get("apply_threshold") or 4.0)
    except (TypeError, ValueError):
        existing_prof["apply_threshold"] = 4.0
    existing_prof["never_apply"] = _parse_list(payload.get("never_apply"))
    if "perspective" not in existing_prof:
        existing_prof["perspective"] = {"mode": "ask", "like": [], "avoid": []}
    if "rules" not in existing_prof:
        existing_prof["rules"] = {"submit": "manual", "send_messages": "manual"}

    _backup(prof_path, "profile")
    yaml_text = "# Hireframe profile & hard gates. Edit here or in Settings.\n" + _dump_yaml(existing_prof) + "\n"
    _write_atomic(prof_path, yaml_text)

    _backup(cc_path, "profile")
    cc_text = _update_career_context(_read_career_context(data_dir), payload)
    _write_atomic(cc_path, cc_text)

    hfcore.log(data_dir, "dashboard", "profile updated", "target_roles=%d" % len(existing_prof["target_roles"]), "profile.yml")
    return load_profile(data_dir)


def is_profile_configured(data_dir):
    data_dir = Path(data_dir)
    if not (data_dir / "profile.yml").exists():
        return False
    p = load_profile(data_dir)
    return bool(p.get("target_roles") or p.get("name") or p.get("current_role"))
