#!/usr/bin/env python3
"""Shared career-context.md section parser for Hireframe. Standard library only, Python 3.8+.

Recognizes Markdown (# and ##), bold (**Heading**), and plain-text section
headings in both English and Spanish, mapping aliases to canonical section keys
without modifying or reformatting career-context.md.
"""
import re

SECTION_ALIASES = {
    # basics
    "basics": "basics",
    "personal": "basics",
    "identity": "basics",
    "datos básicos": "basics",
    "datos basicos": "basics",
    "información básica": "basics",
    "informacion basica": "basics",
    "perfil": "basics",
    # profile summary
    "profile summary": "profile summary",
    "professional summary": "profile summary",
    "summary": "profile summary",
    "resumen": "profile summary",
    "resumen profesional": "profile summary",
    # employment history
    "employment": "employment history",
    "employment history": "employment history",
    "work experience": "employment history",
    "experiencia": "employment history",
    "experiencia laboral": "employment history",
    # skills
    "skills": "skills",
    "skills and tools": "skills",
    "habilidades": "skills",
    "competencias": "skills",
    "tools": "skills",
    "herramientas": "skills",
    # education
    "education": "education",
    "education summary": "education",
    "formación": "education",
    "formacion": "education",
    "educación": "education",
    "educacion": "education",
    # languages
    "languages": "languages",
    "idiomas": "languages",
    # case studies / portfolio
    "case studies": "case studies",
    "casos de estudio": "case studies",
    "portfolio and case studies": "case studies",
    "portfolio": "case studies",
    # work preferences
    "work preferences": "work preferences",
    "work preferences and constraints": "work preferences",
    "preferencias": "work preferences",
    "preferencias laborales": "work preferences",
    # gaps and sensitive items
    "gaps and sensitive items": "gaps and sensitive items",
    "brechas": "gaps and sensitive items",
    "temas sensibles": "gaps and sensitive items",
    # do not claim
    "do not claim": "do not claim",
    "no afirmar": "do not claim",
    "no incluir": "do not claim",
}


def _norm_heading(raw):
    s = re.sub(r"[*_`]+", "", str(raw or "")).strip()
    s = re.sub(r"\s+", " ", s)
    return s.lower(), s


def match_heading(line):
    """Return (canonical_key, raw_title, is_known) if `line` is a section heading, else None."""
    s = str(line or "").strip()
    if not s:
        return None

    m_h2 = re.match(r"^##\s+(.*)$", s)
    if m_h2:
        norm, clean = _norm_heading(m_h2.group(1))
        if norm in SECTION_ALIASES:
            return SECTION_ALIASES[norm], clean, True
        return norm, clean, False

    m_h1 = re.match(r"^#\s+(.*)$", s)
    if m_h1:
        norm, clean = _norm_heading(m_h1.group(1))
        if norm in SECTION_ALIASES:
            return SECTION_ALIASES[norm], clean, True
        return None

    m_bold = re.match(r"^\*\*([^*]+)\*\*$", s)
    if m_bold:
        norm, clean = _norm_heading(m_bold.group(1))
        if norm in SECTION_ALIASES:
            return SECTION_ALIASES[norm], clean, True
        return None

    if not s.startswith(("#", "-", "*")) and ":" not in s and len(s) <= 60:
        norm, clean = _norm_heading(s)
        if norm in SECTION_ALIASES:
            return SECTION_ALIASES[norm], clean, True

    return None


def parse_career_sections(text):
    """Parse career-context.md into canonical sections, merging multi-block aliases."""
    sections = {}
    cur = "_header"
    buf = []

    def _flush():
        chunk = "\n".join(buf).strip()
        if not chunk:
            return
        if cur in sections and sections[cur]:
            sections[cur] = sections[cur] + "\n\n" + chunk
        else:
            sections[cur] = chunk

    for line in str(text or "").splitlines():
        m = match_heading(line)
        if m:
            _flush()
            cur = m[0]
            buf = [line]
        else:
            buf.append(line)
    _flush()
    return sections
