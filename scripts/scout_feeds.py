#!/usr/bin/env python3
"""Collect listings from public job feeds, run the gates as fixed rules, score them.

    python3 scripts/scout_feeds.py                 # collect, gate, score, write
    python3 scripts/scout_feeds.py --dry-run       # print, write nothing

Reads from your private folder:
    sources.csv         which feeds to read (see templates/sources.example.csv)
    mail-inbox/         job alert emails, when sources.csv has a mail-alerts row (see alerts.py)
    profile.yml         your gates (roles, remote, regions, languages, never_apply)
    career-context.md   your facts, used only for scoring
    tracker.csv         so nothing is logged twice

Writes to your private folder:
    tracker.csv         one new row per new listing, passed or not (backup first)
    candidates.csv      today's listings that passed or are unclear, with scores

Gates are fixed rules, not model guesses: the same listing gets the same verdict
every run. The model (if you set one) only writes the fit score, the strongest
match and the biggest gap. Without a model it gives a rough keyword score, and
says so. The only network requests are to the public feeds you list. Nothing
about you is sent to them.
"""
import argparse
import html
import http.client
import json
import re
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from datetime import date
from pathlib import Path
from urllib.parse import urljoin

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hfcore  # noqa: E402
import llm  # noqa: E402
import source_finder  # noqa: E402
import web_intel  # noqa: E402

UA = {"User-Agent": "hireframe/1.0 (personal job search; +https://github.com/joselblas/hireframe)"}
FETCH_ERRORS = (urllib.error.URLError, http.client.HTTPException, OSError, ValueError, ET.ParseError)
_BAD_XML_CTRL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f]")
_BARE_AMP_RE = re.compile(r"&(?!amp;|lt;|gt;|quot;|apos;|#\d+;|#x[0-9a-fA-F]+;)")


def _parse_xml_tolerant(body):
    """Parse RSS/Atom XML, falling back to conservative sanitization on ParseError."""
    try:
        return ET.fromstring(body)
    except ET.ParseError:
        cleaned = _BAD_XML_CTRL_RE.sub("", body)
        cleaned = _BARE_AMP_RE.sub("&amp;", cleaned)
        return ET.fromstring(cleaned)
CAND_HEAD = ["date_found", "company", "role", "url", "location", "source", "gate_result", "score", "scorer", "match", "gap", "skills_missing", "text"]

SKILL_WORDS = [
    "figma", "design system", "design systems", "accessibility", "wcag", "prototyping", "user research",
    "usability testing", "interaction design", "visual design", "ux writing", "content design",
    "information architecture", "service design", "workshop", "a/b test", "experimentation", "analytics",
    "amplitude", "mixpanel", "hotjar", "framer", "webflow", "motion", "animation", "illustration",
    "html", "css", "javascript", "typescript", "react", "storybook", "tailwind", "swiftui", "jetpack compose",
    "design tokens", "b2b", "saas", "enterprise", "fintech", "healthtech", "medtech", "e-commerce", "marketplace",
    "mobile", "ios", "android", "data visualization", "dashboard", "ai", "llm", "machine learning",
    "conversational", "growth", "onboarding", "jira", "linear", "notion", "miro", "maze", "dovetail",
    "stakeholder", "mentoring", "leadership", "roadmap", "discovery", "jobs to be done", "okr",
]
OTHER_LANGS = {
    "german": "German", "deutsch": "German", "french": "French", "français": "French", "dutch": "Dutch",
    "italian": "Italian", "portuguese": "Portuguese", "polish": "Polish", "swedish": "Swedish", "danish": "Danish",
    "norwegian": "Norwegian", "finnish": "Finnish", "russian": "Russian", "ukrainian": "Ukrainian",
    "japanese": "Japanese", "mandarin": "Mandarin", "chinese": "Chinese", "korean": "Korean", "arabic": "Arabic",
    "hebrew": "Hebrew", "turkish": "Turkish", "czech": "Czech", "spanish": "Spanish", "english": "English",
}
NOT_ELIGIBLE = ["us only", "usa only", "united states only", "us-based", "u.s. only", "must be located in the us",
                "canada only", "latam only", "americas only", "apac only", "uk only", "must be based in the uk"]
HYBRID = ["hybrid", "on-site", "onsite", "in office", "in-office", "days a week in", "days per week in the office"]
REMOTE = ["remote", "anywhere", "work from home", "distributed", "remoto", "teletrabajo", "fully remote"]
WORLD = ["anywhere", "worldwide", "global", "remote (global)", "work from anywhere"]


# ---------- fetching ----------
def get(url, timeout=20):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=timeout) as r:
        return r.read().decode("utf-8", "ignore")


def text_of(h):
    h = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", html.unescape(h or ""))
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", h)).strip()


def fetch_source(src):
    kind, target, name = src["type"].strip().lower(), src["target"].strip(), src.get("name") or src["target"]
    out = []
    if kind == "greenhouse":
        j = json.loads(get("https://boards-api.greenhouse.io/v1/boards/%s/jobs?content=true" % target))
        for x in j.get("jobs", []):
            out.append(dict(company=name, role=x.get("title", ""), url=x.get("absolute_url", ""),
                            location=(x.get("location") or {}).get("name", ""), text=text_of(x.get("content", "")), remote_flag=None))
    elif kind == "lever":
        j = json.loads(get("https://api.lever.co/v0/postings/%s?mode=json" % target))
        for x in j:
            c = x.get("categories") or {}
            out.append(dict(company=name, role=x.get("text", ""), url=x.get("hostedUrl", ""), location=c.get("location", ""),
                            text=x.get("descriptionPlain", "") + " " + " ".join(text_of(l.get("content", "")) for l in x.get("lists", [])),
                            remote_flag=(x.get("workplaceType") == "remote") if x.get("workplaceType") else None))
    elif kind == "ashby":
        j = json.loads(get("https://api.ashbyhq.com/posting-api/job-board/%s" % target))
        for x in j.get("jobs", []):
            wt = (x.get("workplaceType") or "").lower()
            out.append(dict(company=name, role=x.get("title", ""), url=x.get("jobUrl", ""), location=x.get("location", ""),
                            text=x.get("descriptionPlain", ""), remote_flag=True if x.get("isRemote") or wt == "remote" else (False if wt in ("onsite", "hybrid") else None)))
    elif kind == "remotive":
        j = json.loads(get("https://remotive.com/api/remote-jobs?" + (target if "=" in target else "category=" + target)))
        for x in j.get("jobs", []):
            out.append(dict(company=x.get("company_name", ""), role=x.get("title", ""), url=x.get("url", ""),
                            location=x.get("candidate_required_location", ""), text=text_of(x.get("description", "")), remote_flag=True))
    elif kind == "remoteok":
        j = json.loads(get("https://remoteok.com/api?tag=%s" % target))
        for x in j:
            if not isinstance(x, dict) or not x.get("position"):
                continue
            out.append(dict(company=x.get("company", ""), role=x.get("position", ""), url=x.get("url", ""),
                            location=x.get("location", ""), text=text_of(x.get("description", "")), remote_flag=True))
    elif kind == "jobicy":
        j = json.loads(get("https://jobicy.com/api/jobs?count=50&" + target))
        for x in j.get("jobs") or []:
            pay = " Salary: %s-%s %s." % (x.get("salaryMin"), x.get("salaryMax"), x.get("salaryCurrency") or "") if x.get("salaryMin") else ""
            out.append(dict(company=x.get("companyName", ""), role=html.unescape(x.get("jobTitle", "")), url=x.get("url", ""),
                            location=re.sub(r"\s+", " ", x.get("jobGeo", "")), text=text_of(x.get("jobDescription", "")) + pay, remote_flag=True))
    elif kind == "arbeitnow":
        j = json.loads(get("https://www.arbeitnow.com/api/job-board-api"))
        for x in j.get("data") or []:
            out.append(dict(company=x.get("company_name", ""), role=x.get("title", ""), url=x.get("url", ""),
                            location=x.get("location", ""), text=text_of(html.unescape(x.get("description", ""))), remote_flag=bool(x.get("remote"))))
    elif kind == "rss":
        body = get(target)
        head = body[:400].lstrip().lower()
        if head.startswith("<!doctype html") or head.startswith("<html") or ("<html" in head and "<rss" not in head and "<feed" not in head):
            raise ValueError("feed returned HTML instead of XML/RSS")
        root = _parse_xml_tolerant(body)
        for it in root.iter():
            if it.tag.split("}")[-1] not in ("item", "entry"):
                continue
            f = {c.tag.split("}")[-1]: (c.text or c.get("href") or "") for c in it}
            title = f.get("title", "")
            comp = name
            if ":" in title and name.lower().startswith(("we work remotely", "wwr", "rss")):
                comp, title = [s.strip() for s in title.split(":", 1)]
            comp = (f.get("companyName") or f.get("company") or "").strip() or comp
            place = f.get("region") or f.get("locationRestriction") or f.get("location") or ""
            if "tecnoempleo.com" in target:  # company and province only exist inside the description there
                labels = dict(re.findall(r"<b>\s*([^<:]+):?\s*</b>\s*:?\s*([^<]+)", html.unescape(f.get("description", ""))))
                comp = html.unescape(labels.get("Empresa", "")).strip() or comp
                place = html.unescape(labels.get("Provincia", "")).strip() or "Spain"
                place += "" if "spain" in place.lower() else ", Spain"
            out.append(dict(company=comp, role=title, url=f.get("link", ""), location=place,
                            text=text_of(f.get("description") or f.get("summary") or f.get("content", "")), remote_flag=None))
    elif kind == "mail-alerts":
        import alerts
        folder = Path(src.get("_data") or ".") / (target or "mail-inbox")
        out = alerts.as_feed_jobs(str(folder), days=14, details=10) if folder.exists() else []
    elif kind == "jsonld":
        body = get(target)
        out = web_intel.parse_jsonld_jobpostings(body, base_url=target, default_company=name)
    elif kind == "workable":
        raw = get("https://apply.workable.com/api/v1/widget/accounts/%s" % target)
        out = web_intel.parse_workable_jobs(raw, default_company=name)
    elif kind == "smartrecruiters":
        raw = get("https://api.smartrecruiters.com/v1/companies/%s/postings" % target)
        out = web_intel.parse_smartrecruiters_jobs(raw, default_company=name)
    elif kind == "recruitee":
        base = target if target.startswith("http") else ("https://%s.recruitee.com/api/offers/" % target)
        raw = get(base)
        out = web_intel.parse_recruitee_jobs(raw, default_company=name)
    else:
        raise ValueError("unknown source type %r" % kind)
    for o in out:
        o["source"] = name
    return out


DREAM_LINK_RE = re.compile(r'(?is)<a\b[^>]*href=["\']([^"\']+)["\'][^>]*>(.*?)</a>')
DREAM_ROLE_SIGNALS = ("career", "job", "hiring", "opening", "position", "role", "design", "designer", "ux", "product", "join", "vacante", "empleo")


def fetch_dream_company(dream_row, errors=None):
    """Check careers_url and news_url for a dream company. Returns candidate job dicts."""
    company = (dream_row.get("company") or "").strip()
    why = (dream_row.get("why") or "").strip()
    if not company:
        return []
    out, seen_u = [], set()
    for kind_col in ("careers_url", "news_url"):
        base_url = (dream_row.get(kind_col) or "").strip()
        if not base_url:
            continue
        try:
            body = get(base_url)
            head = body[:400].lower()
            if "<rss" in head or "<feed" in head:
                root = _parse_xml_tolerant(body)
                for it in root.iter():
                    if it.tag.split("}")[-1] not in ("item", "entry"):
                        continue
                    f = {c.tag.split("}")[-1]: (c.text or c.get("href") or "") for c in it}
                    title = (f.get("title") or "").strip()
                    link = (f.get("link") or "").strip()
                    if not title or (link and link in seen_u):
                        continue
                    if link:
                        seen_u.add(link)
                    out.append(dict(
                        company=company, role=title, url=link, location=f.get("region", ""),
                        text=text_of(f.get("description") or f.get("summary") or f.get("content", "")),
                        remote_flag=None, source="dream:" + company, dream="1", dream_why=why,
                    ))
            else:
                for href, raw_txt in DREAM_LINK_RE.findall(body):
                    href = href.strip()
                    if not href or href.startswith(("#", "mailto:", "javascript:")):
                        continue
                    full = urljoin(base_url, href)
                    if full in seen_u:
                        continue
                    label = text_of(raw_txt)
                    hay = (label + " " + full).lower()
                    if not any(sig in hay for sig in DREAM_ROLE_SIGNALS):
                        continue
                    if not label or len(label) < 4:
                        continue
                    seen_u.add(full)
                    out.append(dict(
                        company=company, role=label[:140], url=full, location="",
                        text=label, remote_flag=None, source="dream:" + company, dream="1", dream_why=why,
                    ))
        except FETCH_ERRORS as e:
            if errors is not None:
                errors.append("dream %s (%s): %s" % (company, kind_col, str(e)[:80]))
            continue
    return out


# ---------- gates ----------
TITLE_EXCLUDE = ["engineer", "developer", "intern", "internship", "junior", "graphic designer", "interior"]


def words(v):
    if isinstance(v, (list, tuple)):
        return [str(x) for x in v if x]
    return [str(v)] if v else []


def gate(job, prof):
    """Return 'pass', 'unclear: why' or 'fail: why'. Quote the evidence."""
    company, title = hfcore.norm(job["company"]), hfcore.norm(job["role"])
    loc, body = (job.get("location") or "").lower(), (job.get("text") or "").lower()
    for c in words(prof.get("never_apply")):
        if hfcore.norm(c) and hfcore.norm(c) == company:
            return "fail: never apply list"
    scout = prof.get("scout") or {}
    roles = words(prof.get("target_roles"))
    inc = [hfcore.norm(x) for x in words(scout.get("title_include"))]
    by_role = not inc and bool(roles)
    if not inc:
        for r in roles:
            n = hfcore.norm(r)
            inc.append(n)
            inc.extend(w for w in n.split() if w in ("designer", "ux", "ui", "product", "design"))
    # Defaults never exclude a word the person is looking for, and design exclusions only apply to design searches.
    exc = [hfcore.norm(x) for x in words(scout.get("title_exclude")) or source_finder.excluded_words(roles, TITLE_EXCLUDE)]
    if any(e and re.search(r"(?<![a-z])%s" % re.escape(e) if e in ("intern", "interior") else re.escape(e), title) for e in exc if not (e == "intern" and "internal" in title)):
        return "fail: title outside your targets"
    if inc and not any(i and i in title for i in inc) and not (by_role and source_finder.title_matches(job["role"], roles)):
        return "fail: title outside your targets"

    mode = str(prof.get("work_mode") or "remote_only")
    remote = job.get("remote_flag")
    has_remote = remote is True or any(w in loc for w in REMOTE) or ("remote" in title)
    hyb = next((w for w in HYBRID if w in loc), None) or next((w for w in HYBRID if re.search(r"\b%s\b" % re.escape(w), body[:4000])), None)
    if mode == "remote_only":
        if remote is False:
            return "fail: not remote (feed says on-site or hybrid)"
        if hyb and not has_remote:
            return "fail: hybrid or office (%r)" % hyb
        if not has_remote and remote is None and not any(w in body[:3000] for w in REMOTE):
            return "unclear: no remote wording found"

    geo = prof.get("geography") or {}
    eligible = [str(x).lower() for x in words(geo.get("eligible_regions"))]
    blob = loc + " " + body[:6000]
    hit_bad = next((w for w in NOT_ELIGIBLE if w in blob), None)
    hit_ok = next((e for e in eligible if e and re.search(r"\b%s\b" % re.escape(e), blob)), None)
    home = source_finder.country_of(geo.get("based_in"), " ".join(eligible))
    covers = bool(home and home["europe"] and re.search(r"\b(europe|emea|eu)\b", loc))  # wide enough to include a European country
    if hit_bad and not hit_ok:
        return "fail: region (%r)" % hit_bad
    if not hit_ok and not covers and eligible and home and not any(w in loc for w in WORLD):
        other = source_finder.country_of(loc)
        if other and other["geo"] != home["geo"]:
            return "fail: region (location: %s)" % (job.get("location") or "")[:40]
    if not hit_ok and not any(w in loc for w in WORLD):
        if geo.get("need_explicit_country_list", True):
            return "unclear: your region is not named (location: %s)" % (job.get("location") or "none given")

    mine = {hfcore.norm(l.get("lang") if isinstance(l, dict) else l) for l in (prof.get("languages") or [])}
    for m in re.finditer(r"(fluent|fluency|native|proficien\w*|c1|c2|business[- ]level|excellent)\W+(?:\w+\W+){0,4}?(%s)\b" % "|".join(OTHER_LANGS), body):
        lang = OTHER_LANGS[m.group(2)]
        if not mine:
            return "unclear: asks for %s and your languages are not set" % lang
        if hfcore.norm(lang) not in mine and not any(hfcore.norm(lang) in x for x in mine):
            return "fail: language (%r)" % m.group(0)[:60]
    return "pass"


# ---------- scoring ----------
SCORE_SYSTEM = (
    "You rate how well one job listing fits one person, using only the facts given. "
    "Never invent facts about the person. Scale 1 to 5: 5 = most must-haves met with evidence, "
    "4 = strong with one gap, 3 = plausible with clear gaps, 2 = weak, 1 = wrong field. "
    "Answer only with JSON: {\"score\": number, \"match\": \"strongest match, under 15 words\", "
    "\"gap\": \"biggest gap, under 15 words\", \"skills_missing\": [\"skills the listing asks for that are not in the facts\"]}"
)


SAME = {"accessibility": ["wcag", "a11y", "accesib"], "wcag": ["accessibility"], "design systems": ["design system"],
        "design system": ["design systems"], "a/b test": ["a/b", "ab test", "experiment"], "user research": ["research", "interviews"],
        "usability testing": ["usability"], "ai": ["llm", "machine learning", "claude", "gpt"]}


def in_facts(w, facts_low):
    if re.search(r"\b%s\b" % re.escape(w), facts_low):
        return True
    return any(x in facts_low for x in SAME.get(w, []))


def own_skills(facts, roles):
    """The person's confirmed skills, used instead of the built-in design vocabulary for any other kind of work."""
    fams = source_finder.families_for(roles)
    if not fams or any(f["id"] == "design" for f in fams):
        return None
    import profile_store
    return [s.lower() for s in profile_store._extract_basics(facts)["skills"] if 1 < len(s) <= 40]


def rough_score(job, facts_low, own=None):
    body = (job["role"] + " " + job.get("text", "")).lower()
    if own is not None:
        have = [w for w in own if re.search(r"(?<!\w)%s(?!\w)" % re.escape(w), body)]
        gap = "" if have else "none of your listed skills are named in the text"
        return round(min(4.0, 2.5 + 0.4 * len(have)), 1), ", ".join(have[:4]), gap, []
    asked = [w for w in SKILL_WORDS if re.search(r"\b%s\b" % re.escape(w), body)]
    if "design systems" in asked and "design system" in asked:
        asked.remove("design system")
    if not asked:
        return 2.5, "", "listing text too short to compare", []
    have = [w for w in asked if in_facts(w, facts_low)]
    miss = [w for w in asked if not in_facts(w, facts_low)]
    s = 1.5 + 3.0 * len(have) / len(asked)
    return round(min(4.0, s), 1), ", ".join(have[:4]), ("missing: " + ", ".join(miss[:3])) if miss else "", miss


def score(job, facts, cfg, use_model, data_dir=None, meta_out=None, own=None):
    rs, rm, rg, rmiss = rough_score(job, facts.lower(), own)
    if use_model and facts:
        if rs < 2.2 and not job.get("dream"):
            return rs, "rough-prefilter", rm, rg, rmiss
        try:
            import automation
            import cache_store
            import context_engine
            import router
            import usage
            lpol = {"allow_ai": True, "routing_override": None, "escalate_complex": False}
            if data_dir:
                auto = automation.load_automation(data_dir)
                lpol = automation.get_level_policy(auto)
                if not lpol["allow_ai"]:
                    return rs, "rough", rm, rg, rmiss
            privacy = (cfg.get("PRIVACY") or "local-only").strip().lower()
            cur_pol = router.get_policy()
            eff_pol = lpol["routing_override"] if (lpol["routing_override"] and cur_pol != "user_selected") else cur_pol
            routed = router.route_task(
                "job_scoring",
                privacy=privacy,
                escalate=bool(lpol.get("escalate_complex")),
                policy=eff_pol,
                trigger_source="scheduled",
            )
            prov_obj = routed.get("provider")
            if prov_obj and data_dir:
                ok_budget, _ = usage.check_budget(data_dir, prov_obj)
                if not ok_budget:
                    prov_obj = None
            cs = cache_store.CacheStore(data_dir) if data_dir else None
            sig = cache_store.profile_signature(data_dir) if data_dir else ""
            cache_key_payload = {
                "role": job.get("role", ""),
                "company": job.get("company", ""),
                "url": cache_store.normalize_url(job.get("url", "")),
                "text": (job.get("text") or "")[:3000],
            }
            if cs:
                hit = cs.get("job_scoring", cache_key_payload, config_sig=sig)
                if isinstance(hit, dict) and "score" in hit:
                    if isinstance(meta_out, dict):
                        meta_out.update({"provider_name": hit.get("provider", "cache"), "model": hit.get("model", ""), "usage_source": "cache"})
                    usage.record_execution(data_dir, {
                        "task": "Score job (cached): %s (%s)" % (job.get("role", ""), job.get("company", "")),
                        "workflow": "job_scoring",
                        "provider_name": hit.get("provider", "cache"),
                        "integration_type": "none",
                        "model": hit.get("model", ""),
                        "status": "ok",
                        "cache_hit": True,
                        "routing_policy": routed.get("policy", ""),
                        "prompt_version": context_engine.PROMPT_VERSION,
                        "summary": "Cache hit for %s at %s" % (job.get("role", ""), job.get("company", "")),
                    })
                    return hit["score"], "model-cached", hit["match"], hit["gap"], hit["skills_missing"]
            if prov_obj:
                if data_dir:
                    ctx = context_engine.build_context("job_matching", data_dir, job=job)
                    sys_p, usr_p, cmet = ctx["system"], ctx["user"], ctx["metrics"]
                else:
                    sys_p = SCORE_SYSTEM
                    usr_p = "FACTS:\n%s\n\nLISTING: %s at %s (%s)\n%s" % (
                        facts[:6000], job["role"], job["company"], job.get("location", ""), (job.get("text") or "")[:3000]
                    )
                    cmet = {}
                text, u = llm.ask_with_usage(usr_p, sys_p, cfg, max_tokens=400, json_mode=True, provider_obj=prov_obj)
                st, en = text.find("{"), text.rfind("}")
                j = json.loads(text[st:en + 1]) if st >= 0 and en > st else {}
                s = float(j.get("score", 0))
                if 1 <= s <= 5:
                    out_s = round(s, 1)
                    out_m = str(j.get("match", ""))[:120]
                    out_g = str(j.get("gap", ""))[:120]
                    out_miss = [str(x).lower() for x in j.get("skills_missing", [])][:8]
                    if isinstance(meta_out, dict):
                        meta_out.update({
                            "provider_name": prov_obj.get("name") or cfg.get("MODEL_PROVIDER") or "model",
                            "model": u.get("model") or cfg.get("MODEL") or "",
                            "usage_source": u.get("usage_source", "unavailable"),
                        })
                    if cs:
                        cs.put("job_scoring", cache_key_payload, {
                            "score": out_s, "match": out_m, "gap": out_g, "skills_missing": out_miss,
                            "provider": prov_obj.get("name", ""), "model": u.get("model", ""),
                        }, config_sig=sig, provider=prov_obj.get("name", ""), model=u.get("model", ""))
                    if data_dir:
                        usage.record_execution(data_dir, {
                            "task": "Score job: %s (%s)" % (job.get("role", ""), job.get("company", "")),
                            "workflow": "job_scoring",
                            "provider_id": prov_obj.get("id", ""),
                            "provider_name": prov_obj.get("name") or cfg.get("MODEL_PROVIDER") or "model",
                            "integration_type": prov_obj.get("type") or "local",
                            "model": u.get("model") or cfg.get("MODEL") or "",
                            "status": "ok",
                            "duration_ms": u.get("duration_ms", 0),
                            "retries": u.get("retries", 0),
                            "input_tokens": u.get("input_tokens"),
                            "output_tokens": u.get("output_tokens"),
                            "cached_tokens": u.get("cached_tokens"),
                            "usage_source": u.get("usage_source", "unavailable"),
                            "context_chars_raw": cmet.get("raw_chars"),
                            "context_chars_sent": cmet.get("sent_chars"),
                            "prompt_version": context_engine.PROMPT_VERSION,
                            "routing_policy": routed.get("policy", ""),
                            "summary": "Scored %s at %s" % (job.get("role", ""), job.get("company", "")),
                        })
                    return out_s, "model", out_m, out_g, out_miss
        except (llm.ModelError, ValueError, TypeError, ImportError):
            pass
    return rs, "rough", rm, rg, rmiss


# ---------- main ----------
def run(data, cfg, dry=False, max_score=40):
    import time
    data = Path(data)
    t_run0 = time.monotonic()
    started_at = web_intel._utc_now_iso()
    prof = hfcore.load_yaml(data / "profile.yml")
    facts = ""
    try:
        facts = (data / "career-context.md").read_text(encoding="utf-8")
    except OSError:
        pass
    all_sources = hfcore.read_csv(data / "sources.csv")
    dreams = [d for d in hfcore.read_csv(data / "dreams.csv") if (d.get("company") or "").strip()]
    enabled_sources = [s for s in all_sources if str(s.get("enabled", "yes")).strip().lower() not in ("no", "0", "false", "", "manual")]
    watched_dreams = [d for d in dreams if str(d.get("watch_feed") or "").strip().lower() in ("1", "true", "yes")]
    if not enabled_sources and not watched_dreams:
        return {"error": "no sources", "new": 0, "candidates": []}
    own = own_skills(facts, words(prof.get("target_roles")))

    tracker_p = data / "tracker.csv"
    rows = hfcore.read_csv(tracker_p)
    intel_records = web_intel.load_records(data)
    use_model = True
    try:
        import automation
        auto = automation.load_automation(data)
        lpol = automation.get_level_policy(auto)
        if not lpol["allow_ai"]:
            use_model = False
    except Exception:
        use_model = (cfg.get("MODEL_PROVIDER") or "none") != "none"
    if use_model:
        try:
            llm.check_privacy(cfg)
        except llm.ModelError as e:
            hfcore.log(data, "scout", "model refused", str(e))
            use_model = False

    today = date.today().isoformat()
    new_rows, cands, errors, intel_items, source_reports = [], [], [], [], []
    seen_batch_keys = set()
    seen_batch_urls = set()

    def _process_jobs(jobs, src_name, src_type, is_dream_watch=False):
        st = {
            "name": src_name,
            "type": src_type,
            "status": "ok",
            "fetched": len(jobs),
            "duplicates": 0,
            "possible_duplicates": 0,
            "gated": 0,
            "gated_reasons": {},
            "passed": 0,
            "new": 0,
            "error": "",
            "duration_ms": 0,
        }
        for job in jobs:
            if not (job.get("role") or "").strip():
                continue
            rec = web_intel.reconcile_listing(intel_records, rows, job)
            nu = rec["normalized_url"]
            comp_n = hfcore.norm(job.get("company") or "")
            key = (comp_n, hfcore.norm(job.get("role") or ""))
            if rec["confirmed_duplicate"] or key in seen_batch_keys or (nu and (nu, comp_n) in seen_batch_urls):
                st["duplicates"] += 1
                if rec["matched_record_id"]:
                    intel_items.append({"job": job, "source_type": src_type, "matched_record_id": rec["matched_record_id"]})
                continue
            seen_batch_keys.add(key)
            if nu:
                seen_batch_urls.add((nu, comp_n))
            if rec["possible_duplicate_of"]:
                st["possible_duplicates"] += 1
            g = gate(job, prof)
            row = {
                "date_found": today, "company": job["company"], "role": job["role"], "source": job["source"],
                "gate_result": g, "status": "gated" if g.startswith("fail") else "new", "url": job["url"],
                "notes": "dream watch suggestion" if is_dream_watch else "auto scout",
            }
            ai_meta = {}
            if g.startswith("fail"):
                st["gated"] += 1
                st["gated_reasons"][g] = st["gated_reasons"].get(g, 0) + 1
            else:
                st["passed"] += 1
                if len(cands) < max_score:
                    s_meta = {}
                    s, who, m, gap, miss = score(job, facts, cfg, use_model, data_dir=data, meta_out=s_meta, own=own)
                    row["score"] = s
                    row["notes"] = ("%s; score %s; %s" % ("dream watch suggestion" if is_dream_watch else "auto scout", who, gap)).strip("; ")
                    ai_meta = {
                        "scorer": who,
                        "provider_name": s_meta.get("provider_name", "none" if who.startswith("rough") else ""),
                        "model": s_meta.get("model", ""),
                        "fit_score": s,
                        "match": m,
                        "gap": gap,
                        "skills_missing": miss,
                        "usage_source": s_meta.get("usage_source", "none"),
                    }
                    cands.append({
                        "date_found": today, "company": job["company"], "role": job["role"], "url": job["url"],
                        "location": job.get("location", ""), "source": job["source"], "gate_result": g, "score": s,
                        "scorer": who, "match": m, "gap": gap, "skills_missing": "; ".join(miss),
                        "text": (job.get("text") or "")[:5000],
                    })
            st["new"] += 1
            new_rows.append(row)
            intel_items.append({
                "job": job,
                "source_type": src_type,
                "gate_result": g,
                "possible_duplicate_of": rec["possible_duplicate_of"],
                "ai_assessment": ai_meta,
            })
        return st

    for src in all_sources:
        en = str(src.get("enabled", "yes")).strip().lower()
        sname = src.get("name") or src.get("target") or "source"
        stype = (src.get("type") or "").strip().lower()
        if en == "manual":
            source_reports.append({
                "name": sname, "type": stype, "status": "skipped_manual",
                "fetched": 0, "duplicates": 0, "possible_duplicates": 0, "gated": 0,
                "gated_reasons": {}, "passed": 0, "new": 0, "error": "Manual browser source", "duration_ms": 0,
            })
            continue
        if en in ("no", "0", "false", ""):
            continue
        src_copy = dict(src)
        src_copy["_data"] = str(data)
        t0 = time.monotonic()
        try:
            jobs = fetch_source(src_copy)
            rep = _process_jobs(jobs, sname, stype, is_dream_watch=False)
            rep["duration_ms"] = int((time.monotonic() - t0) * 1000)
            source_reports.append(rep)
        except FETCH_ERRORS as e:
            msg = "%s: %s" % (sname, str(e)[:120])
            errors.append(msg)
            source_reports.append({
                "name": sname, "type": stype, "status": "failed",
                "fetched": 0, "duplicates": 0, "possible_duplicates": 0, "gated": 0,
                "gated_reasons": {}, "passed": 0, "new": 0, "error": str(e)[:160],
                "duration_ms": int((time.monotonic() - t0) * 1000),
            })

    for d in watched_dreams:
        t0 = time.monotonic()
        cname = d.get("company") or "dream"
        try:
            djobs = fetch_dream_company(d, errors=errors)
            rep = _process_jobs(djobs, "dream:" + cname, "dream_watch", is_dream_watch=True)
            rep["duration_ms"] = int((time.monotonic() - t0) * 1000)
            source_reports.append(rep)
        except FETCH_ERRORS as e:
            errors.append("dream %s: %s" % (cname, str(e)[:120]))
            source_reports.append({
                "name": "dream:" + cname, "type": "dream_watch", "status": "failed",
                "fetched": 0, "duplicates": 0, "possible_duplicates": 0, "gated": 0,
                "gated_reasons": {}, "passed": 0, "new": 0, "error": str(e)[:160],
                "duration_ms": int((time.monotonic() - t0) * 1000),
            })

    ok_cnt = sum(1 for r in source_reports if r["status"] == "ok")
    fail_cnt = sum(1 for r in source_reports if r["status"] == "failed")
    man_cnt = sum(1 for r in source_reports if r["status"] == "skipped_manual")
    overall_status = "failed" if (fail_cnt > 0 and ok_cnt == 0) else ("partial" if fail_cnt > 0 else "ok")
    discovery_report = {
        "run_id": "run-" + str(int(time.time())),
        "started_at": started_at,
        "completed_at": web_intel._utc_now_iso(),
        "duration_ms": int((time.monotonic() - t_run0) * 1000),
        "status": overall_status,
        "sources": source_reports,
        "totals": {
            "sources_total": len(source_reports),
            "sources_ok": ok_cnt,
            "sources_failed": fail_cnt,
            "sources_skipped_manual": man_cnt,
            "fetched": sum(r["fetched"] for r in source_reports),
            "duplicates": sum(r["duplicates"] for r in source_reports),
            "possible_duplicates": sum(r["possible_duplicates"] for r in source_reports),
            "gated": sum(r["gated"] for r in source_reports),
            "passed": sum(r["passed"] for r in source_reports),
            "new": len(new_rows),
        },
    }

    if not dry:
        if new_rows:
            with hfcore.locked_file(tracker_p):
                latest_rows = hfcore.read_csv(tracker_p)
                latest_seen = {(hfcore.norm(r.get("company")), hfcore.norm(r.get("role"))) for r in latest_rows}
                latest_urls = {web_intel.cache_store.normalize_url(r.get("url") or "") for r in latest_rows if r.get("url")}
                truly_new = [
                    r for r in new_rows
                    if (hfcore.norm(r.get("company")), hfcore.norm(r.get("role"))) not in latest_seen
                    and not (r.get("url") and web_intel.cache_store.normalize_url(r.get("url") or "") in latest_urls)
                ]
                if truly_new:
                    hfcore.backup_tracker(data, "scout")
                    head = hfcore.tracker_head(tracker_p)
                    hfcore.write_csv(tracker_p, latest_rows + truly_new, head)
            with hfcore.locked_file(data / "candidates.csv"):
                hfcore.write_csv(data / "candidates.csv", cands, CAND_HEAD)
            hfcore.log(data, "scout", "listings logged", "%d new, %d passed or unclear, %d stopped at a gate" % (
                len(new_rows), len(cands), sum(1 for r in new_rows if r["status"] == "gated")), "tracker.csv")
        if intel_items:
            web_intel.upsert_records_batch(data, intel_items)
        web_intel.append_run(data, discovery_report)
    for e in errors:
        hfcore.log(data, "scout", "source failed", e, "sources.csv")
    return {"new": len(new_rows), "candidates": cands, "errors": errors, "scorer": "model" if use_model else "rough", "discovery_report": discovery_report}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--data")
    ap.add_argument("--dry-run", action="store_true")
    a = ap.parse_args()
    cfg = hfcore.read_config()
    data = hfcore.data_dir(a.data, cfg)
    res = run(data, cfg, a.dry_run)
    if res.get("error"):
        print("No sources yet. Copy templates/sources.example.csv to %s/sources.csv, or run onboarding." % data)
        return 1
    print("New listings: %d. Passed or unclear: %d. Scorer: %s." % (res["new"], len(res["candidates"]), res["scorer"]))
    for c in sorted(res["candidates"], key=lambda c: -float(c["score"] or 0))[:10]:
        print("  %.1f  %s, %s  [%s]" % (float(c["score"]), c["company"], c["role"], c["gate_result"]))
    for e in res["errors"]:
        print("  source failed:", e)
    return 0


if __name__ == "__main__":
    sys.exit(main())
