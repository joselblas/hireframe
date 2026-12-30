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

import career_parser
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


def _clean_key(k):
    s = str(k or "").strip()
    if s.startswith(("- ", "* ")):
        s = s[2:].strip()
    s = re.sub(r"[*_`]+", "", s).strip()
    return s.lower()


# Every spelling _extract_basics reads into a managed field, so a rewrite does not leave the old line behind.
_BASICS_ALIASES = {
    "name", "nombre", "headline", "titular", "current role", "puesto actual", "years of experience", "años de experiencia",
    "location", "ubicación", "ubicacion", "contact email", "email", "correo", "phone", "teléfono", "telefono", "mobile",
    "first name", "nombre de pila", "last name", "apellidos", "portfolio", "portafolio", "website", "linkedin",
    "availability / notice period", "availability", "disponibilidad", "preaviso",
}


def _extract_basics(text):
    out = {
        "name": "",
        "headline": "",
        "current_role": "",
        "years_experience": "",
        "location": "",
        "email": "",
        "phone": "",
        "first_name": "",
        "last_name": "",
        "portfolio": "",
        "linkedin": "",
        "availability": "",
        "skills": [],
        "experience_summary": "",
        "education_summary": "",
        "extraction_meta": {
            "experience_from_legacy": False,
            "education_from_legacy": False,
            "unrecognized_sections": [],
        },
    }
    if not text:
        return out
    sec = ""
    key_map = {
        "name": "name", "nombre": "name",
        "headline": "headline", "titular": "headline",
        "current role": "current_role", "puesto actual": "current_role",
        "years of experience": "years_experience", "años de experiencia": "years_experience",
        "location": "location", "ubicación": "location", "ubicacion": "location",
        "contact email": "email", "email": "email", "correo": "email",
        "phone": "phone", "teléfono": "phone", "telefono": "phone", "mobile": "phone",
        "first name": "first_name", "nombre de pila": "first_name",
        "last name": "last_name", "apellidos": "last_name",
        "portfolio": "portfolio", "portafolio": "portfolio", "website": "portfolio",
        "linkedin": "linkedin",
        "availability / notice period": "availability", "availability": "availability",
        "disponibilidad": "availability", "preaviso": "availability",
    }
    basics_secs = {"", "basics", "personal", "identity", "datos básicos", "datos basicos", "información básica", "perfil"}
    skills_secs = {"skills", "skills and tools", "habilidades", "competencias", "tools", "herramientas"}
    exp_secs = {"profile summary", "professional summary", "summary", "resumen", "resumen profesional"}
    legacy_exp_secs = {"employment", "employment history", "experiencia", "experiencia laboral"}
    edu_secs = {"education summary", "education", "formación", "formacion", "educación", "educacion"}
    extra_known = {
        "languages", "idiomas", "case studies", "casos de estudio",
        "portfolio and case studies", "portfolio", "work preferences",
        "work preferences and constraints", "do not claim", "no afirmar",
        "gaps and sensitive items",
    }
    known_secs = basics_secs | skills_secs | exp_secs | legacy_exp_secs | edu_secs | extra_known

    legacy_exp_lines = []
    legacy_edu_lines = []

    for raw in text.splitlines():
        line = raw.strip()
        m_head = career_parser.match_heading(line)
        if m_head:
            canon, raw_title, is_known = m_head
            sec = canon
            if not is_known and raw_title not in out["extraction_meta"]["unrecognized_sections"]:
                out["extraction_meta"]["unrecognized_sections"].append(raw_title)
            continue
        if sec in basics_secs and ":" in line and not line.startswith(("#", "http://", "https://")):
            k, v = line.split(":", 1)
            ck = _clean_key(k)
            val = re.sub(r"^[*_`]+\s*", "", v.strip()).strip()
            mapped = key_map.get(ck)
            if mapped and (sec == "basics" or not out[mapped]):
                out[mapped] = val
            elif ck in ("education", "formación", "formacion") and not out["education_summary"]:
                out["education_summary"] = val
        elif sec in skills_secs and line:
            item = line[2:].strip() if line.startswith(("- ", "* ")) else line
            out["skills"].extend(_parse_list(item))
        elif sec in exp_secs and line and not line.startswith("#"):
            out["experience_summary"] = (out["experience_summary"] + "\n" + line).strip()
        elif sec in legacy_exp_secs and line:
            legacy_exp_lines.append(re.sub(r"^#{3,6}\s+", "", line))
        elif sec in edu_secs and line and not line.startswith("#"):
            if sec == "education summary":
                out["education_summary"] = (out["education_summary"] + "\n" + line).strip()
            else:
                legacy_edu_lines.append(line)

    if not out["experience_summary"] and legacy_exp_lines:
        out["experience_summary"] = "\n".join(legacy_exp_lines[:6])
        out["extraction_meta"]["experience_from_legacy"] = True
    if not out["education_summary"] and legacy_edu_lines:
        out["education_summary"] = "\n".join(legacy_edu_lines[:4])
        out["extraction_meta"]["education_from_legacy"] = True
    return out


def _update_career_context(existing, payload):
    if not existing.strip():
        existing = (
            "# Career context (source of truth)\n\n"
            "Every CV, cover note and screening answer is built from this file only.\n"
            "If it is not here, the agent asks you. It never invents.\n"
        )
    cur = _extract_basics(existing)
    cleared = set(payload.get("explicitly_cleared") or [])

    def pick(key):
        if key not in payload:
            return cur.get(key, "")
        val = str(payload.get(key) or "").strip()
        if not val and key not in cleared and cur.get(key):
            return cur[key]
        return val

    basics_lines = [
        "## Basics",
        "Name: %s" % pick("name"),
        "Headline: %s" % pick("headline"),
        "Current role: %s" % pick("current_role"),
        "Years of experience: %s" % pick("years_experience"),
        "Location: %s" % pick("location"),
        "Contact email: %s" % pick("email"),
        "Portfolio: %s" % pick("portfolio"),
        "LinkedIn: %s" % pick("linkedin"),
        "Availability / notice period: %s" % pick("availability"),
    ]
    # Phone and names are written only when known, and any other line the person keeps in Basics stays there.
    for key, label in (("phone", "Phone"), ("first_name", "First name"), ("last_name", "Last name")):
        if pick(key):
            basics_lines.append("%s: %s" % (label, pick(key)))
    old = re.search(r"(?ms)^## Basics\b[^\n]*\n(.*?)(?=^## |\Z)", existing)
    known = {_clean_key(x.split(":", 1)[0]) for x in basics_lines[1:]} | _BASICS_ALIASES
    for line in (old.group(1).splitlines() if old else []):
        if line.strip() and not (":" in line and _clean_key(line.split(":", 1)[0]) in known):
            basics_lines.append(line.rstrip())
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


def merge_never_apply(existing, extra):
    """Merge never_apply lists case-insensitively while preserving existing entries."""
    out, seen = [], set()
    for item in (_parse_list(existing) + _parse_list(extra)):
        clean = str(item or "").strip()
        key = clean.lower()
        if clean and key not in seen:
            seen.add(key)
            out.append(clean)
    return out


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
        "first_name": basics.get("first_name") or str(prof.get("first_name") or ""),
        "last_name": basics.get("last_name") or str(prof.get("last_name") or ""),
        "phone": basics.get("phone") or str(prof.get("phone") or ""),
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
        "never_apply": merge_never_apply(prof.get("never_apply"), (prof.get("gates") or {}).get("never_apply") if isinstance(prof.get("gates"), dict) else []),
        "extraction_meta": basics["extraction_meta"],
        "fingerprints": {
            "profile.yml": hfcore.file_fingerprint(data_dir / "profile.yml"),
            "career-context.md": hfcore.file_fingerprint(data_dir / "career-context.md"),
        },
    }


def save_profile(data_dir, payload):
    data_dir = Path(data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)
    prof_path = data_dir / "profile.yml"
    cc_path = data_dir / "career-context.md"

    with hfcore.locked_files([prof_path, cc_path]):
        exp_fps = payload.get("expected_fingerprints")
        if isinstance(exp_fps, dict):
            hfcore.check_fingerprint(prof_path, exp_fps.get("profile.yml"))
            hfcore.check_fingerprint(cc_path, exp_fps.get("career-context.md"))

        existing_prof = hfcore.load_yaml(prof_path) or {}
        if "target_roles" in payload:
            existing_prof["target_roles"] = _parse_list(payload.get("target_roles"))
        if "preferred_industries" in payload:
            existing_prof["preferred_industries"] = _parse_list(payload.get("preferred_industries"))
        if "work_mode" in payload:
            existing_prof["work_mode"] = str(payload.get("work_mode") or "remote_only")
        if any(k in payload for k in ("based_in", "location", "eligible_regions", "need_explicit_country_list")):
            cur_geo = existing_prof.get("geography") if isinstance(existing_prof.get("geography"), dict) else {}
            existing_prof["geography"] = {
                "based_in": str(payload.get("based_in") if "based_in" in payload else (payload.get("location") if "location" in payload else cur_geo.get("based_in", "")) or ""),
                "eligible_regions": _parse_list(payload.get("eligible_regions")) if "eligible_regions" in payload else _parse_list(cur_geo.get("eligible_regions")),
                "need_explicit_country_list": bool(payload.get("need_explicit_country_list")) if "need_explicit_country_list" in payload else bool(cur_geo.get("need_explicit_country_list", True)),
            }
        if "languages" in payload:
            langs = []
            for l in (payload.get("languages") or []):
                if isinstance(l, dict) and str(l.get("lang") or "").strip():
                    langs.append({"lang": str(l["lang"]).strip(), "level": str(l.get("level") or "professional").strip()})
            existing_prof["languages"] = langs
        if "work_authorization" in payload:
            existing_prof["work_authorization"] = str(payload.get("work_authorization") or "")
        if "salary_expectation" in payload:
            existing_prof["salary_expectation"] = str(payload.get("salary_expectation") or "")
        if "seniority_band" in payload:
            existing_prof["seniority_band"] = _parse_list(payload.get("seniority_band"))
        if "apply_threshold" in payload:
            try:
                existing_prof["apply_threshold"] = float(payload.get("apply_threshold") or 4.0)
            except (TypeError, ValueError):
                existing_prof["apply_threshold"] = 4.0
        if "never_apply" in payload:
            existing_prof["never_apply"] = _parse_list(payload.get("never_apply"))
        if "perspective" not in existing_prof:
            existing_prof["perspective"] = {"mode": "ask", "like": [], "avoid": []}
        if "rules" not in existing_prof:
            existing_prof["rules"] = {"submit": "manual", "send_messages": "manual"}

        _backup(prof_path, "profile")
        yaml_text = "# Hireframe profile & hard gates. Edit here or in Settings.\n" + _dump_yaml(existing_prof) + "\n"
        _write_atomic(prof_path, yaml_text)

        _backup(cc_path, "profile")
        old_cc = _read_career_context(data_dir)
        cc_text = _update_career_context(old_cc, payload)
        # Verify existing non-managed ## headings are retained
        managed = {"basics", "languages", "skills", "profile summary", "education summary"}
        for m in re.finditer(r"(?m)^##\s+(.+)$", old_cc):
            h = m.group(1).strip()
            if h.lower() not in managed and ("## " + h) not in cc_text:
                raise RuntimeError("Write safety check failed: section '## %s' would be lost." % h)
        _write_atomic(cc_path, cc_text)

        hfcore.log(data_dir, "dashboard", "profile updated", "target_roles=%d" % len(existing_prof.get("target_roles") or []), "profile.yml")
        return load_profile(data_dir)


def is_profile_configured(data_dir):
    data_dir = Path(data_dir)
    if not (data_dir / "profile.yml").exists():
        return False
    p = load_profile(data_dir)
    return bool(p.get("target_roles") or p.get("name") or p.get("current_role") or p.get("experience_summary") or p.get("skills"))
