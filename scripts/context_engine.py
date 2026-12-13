#!/usr/bin/env python3
"""Task-specific context engineering and prompt management.
Standard library only, Python 3.8+.

Builds compact, structured, task-specific context from career-context.md and
profile.yml instead of sending entire user files by default. Never drops
verified user facts in required sections or 'Do not claim' constraints.
"""
import re
from pathlib import Path

import hfcore

PROMPT_VERSION = "2026-12-v1"

STABLE_SYSTEM_BASE = (
    "You are assisting with a personal job search in Hireframe. "
    "Factual accuracy rules: use ONLY the confirmed facts provided below. "
    "Never invent employment history, dates, numbers, skills, education, or citizenship. "
    "If required information is missing, state the gap honestly. "
    "Respect all 'Do not claim' constraints."
)

CONTEXT_PROFILES = {
    "job_analysis": {
        "required_sections": ["basics", "skills", "do not claim"],
        "optional_sections": ["profile summary", "languages"],
        "max_chars": 5500,
        "output_format": 'JSON: {"summary": "...", "strengths": ["..."], "gaps": ["..."], "questions_to_check": ["..."]}',
        "validation_rules": ["Never invent facts", "Quote or reference real gaps"],
    },
    "job_matching": {
        "required_sections": ["basics", "skills", "do not claim"],
        "optional_sections": ["profile summary", "languages"],
        "max_chars": 5000,
        "output_format": 'JSON: {"score": number, "match": "under 15 words", "gap": "under 15 words", "skills_missing": ["..."]}',
        "validation_rules": ["Scale 1 to 5", "Never invent skills"],
    },
    "company_research": {
        "required_sections": ["basics"],
        "optional_sections": ["profile summary"],
        "max_chars": 4000,
        "output_format": "Structured summary of company, product, stage, and role alignment.",
        "validation_rules": ["Distinguish verified facts from open questions"],
    },
    "cv_adaptation": {
        "required_sections": ["basics", "skills", "employment history", "do not claim"],
        "optional_sections": ["case studies", "education", "languages", "profile summary"],
        "max_chars": 9000,
        "output_format": "Concise tailored CV headline, 3-sentence summary, and short cover note.",
        "validation_rules": ["Every claim must trace to confirmed facts", "Never invent metrics"],
    },
    "cover_letter": {
        "required_sections": ["basics", "skills", "case studies", "do not claim"],
        "optional_sections": ["employment history", "gaps and sensitive items"],
        "max_chars": 7000,
        "output_format": "Plain, direct cover note under 150 words.",
        "validation_rules": ["No filler", "Respect sensitive items"],
    },
    "application_answers": {
        "required_sections": ["basics", "skills", "employment history", "case studies", "do not claim"],
        "optional_sections": ["education", "languages"],
        "max_chars": 8500,
        "output_format": "Draft screening answers; mark anything needing user confirmation with [check].",
        "validation_rules": ["Never invent experience", "Flag missing facts"],
    },
    "interview_prep": {
        "required_sections": ["basics", "employment history", "case studies", "do not claim"],
        "optional_sections": ["skills", "gaps and sensitive items"],
        "max_chars": 8500,
        "output_format": "STAR story prompts and likely stage questions.",
        "validation_rules": ["Ground stories in confirmed outcomes"],
    },
    "career_strategy": {
        "required_sections": ["basics", "skills", "employment history", "do not claim"],
        "optional_sections": ["case studies", "education", "languages", "profile summary"],
        "max_chars": 10000,
        "output_format": "Structured strategic recommendations.",
        "validation_rules": ["Base advice on actual history"],
    },
}


def estimate_tokens(text):
    s = str(text or "")
    return max(1, (len(s) + 3) // 4) if s else 0


def parse_career_sections(text):
    """Parse career-context.md by ## headings, preserving provenance."""
    sections = {}
    cur = "_header"
    buf = []
    for line in str(text or "").splitlines():
        m = re.match(r"^##\s+(.*)$", line.strip())
        if m:
            sections[cur] = "\n".join(buf).strip()
            cur = m.group(1).strip().lower()
            buf = [line]
        else:
            buf.append(line)
    if buf:
        sections[cur] = "\n".join(buf).strip()
    return sections


def clean_job_text(text, max_chars=2800):
    """Deduplicate repeated lines and trim excess boilerplate when over budget."""
    raw = str(text or "").strip()
    if not raw:
        return ""
    seen = set()
    lines = []
    for ln in raw.splitlines():
        s = re.sub(r"\s+", " ", ln).strip()
        if not s:
            continue
        low = s.lower()
        if low in seen:
            continue
        seen.add(low)
        lines.append(s)
    cleaned = "\n".join(lines)
    if len(cleaned) <= max_chars:
        return cleaned
    return cleaned[:max_chars].rsplit(" ", 1)[0] + " ..."


def build_context(profile_name, data_dir, job=None, extra=None):
    """Build compact, task-specific system + user prompts with size metrics."""
    prof_cfg = CONTEXT_PROFILES.get(profile_name) or CONTEXT_PROFILES["job_analysis"]
    data_dir = Path(data_dir)

    cc_path = data_dir / "career-context.md"
    raw_cc = cc_path.read_text(encoding="utf-8") if cc_path.exists() else ""
    raw_job_text = str((job or {}).get("text") or "")
    raw_chars = len(raw_cc) + len(raw_job_text)

    sections = parse_career_sections(raw_cc)
    included = []
    parts = []

    # Always include required sections first (never drop 'do not claim')
    for sec in prof_cfg["required_sections"]:
        if sec in sections and sections[sec]:
            parts.append(sections[sec])
            included.append(sec)

    budget = prof_cfg["max_chars"]
    cur_len = sum(len(p) for p in parts)

    # Add optional sections if within budget
    for sec in prof_cfg["optional_sections"]:
        if sec in sections and sections[sec]:
            chunk = sections[sec]
            if cur_len + len(chunk) + 200 <= budget:
                parts.append(chunk)
                included.append(sec)
                cur_len += len(chunk)

    # Add compact target roles from profile.yml
    yml = hfcore.load_yaml(data_dir / "profile.yml") or {}
    targets = yml.get("target_roles") or []
    if targets:
        tline = "Target roles: " + ", ".join(str(x) for x in targets[:6])
        parts.append(tline)
        cur_len += len(tline)

    if job:
        rem_budget = max(800, budget - cur_len)
        j_clean = clean_job_text(raw_job_text, max_chars=min(2800, rem_budget))
        parts.append(
            "JOB: %s at %s (%s)\n%s"
            % (job.get("role") or "", job.get("company") or "", job.get("location") or "", j_clean)
        )

    if extra:
        parts.append(str(extra))

    system = (
        "%s\nTask profile: %s (prompt %s).\nOutput format: %s\nRules: %s."
        % (
            STABLE_SYSTEM_BASE,
            profile_name,
            PROMPT_VERSION,
            prof_cfg["output_format"],
            "; ".join(prof_cfg["validation_rules"]),
        )
    )
    user = "\n\n".join(parts)
    sent_chars = len(system) + len(user)
    red = round(max(0.0, (1.0 - (sent_chars / float(raw_chars))) * 100.0), 1) if raw_chars > 0 else 0.0

    return {
        "system": system,
        "user": user,
        "metrics": {
            "raw_chars": raw_chars,
            "sent_chars": sent_chars,
            "est_tokens_raw": estimate_tokens(raw_cc) + estimate_tokens(raw_job_text),
            "est_tokens_sent": estimate_tokens(system) + estimate_tokens(user),
            "reduction_pct": red,
            "profile": profile_name,
            "prompt_version": PROMPT_VERSION,
            "sections_included": included,
        },
    }
