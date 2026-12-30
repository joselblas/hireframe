#!/usr/bin/env python3
"""Adaptive multi-source job discovery for Hireframe.

Evaluates source capability/availability honestly, classifies search coverage,
proposes contextual next steps from profile.yml constraints, and ingests
opportunities from retry, alternative public sources, or authorized browser
searches through the exact same deduplication, eligibility-gate, and scoring
pipeline as daily discovery. Standard library only.
"""
from datetime import date
import json
from pathlib import Path
import re
from urllib.parse import parse_qs, quote_plus, urlencode, urlparse, urlunparse

import cache_store
import hfcore
import profile_store
import scout_feeds
import web_intel

PUBLIC_SOURCE_TYPES = {
    "rss", "greenhouse", "lever", "ashby", "remotive", "remoteok",
    "jsonld", "workable", "smartrecruiters", "recruitee", "mail-alerts", "jobicy", "arbeitnow",
}
BROWSER_SOURCE_TYPES = {"browser"}
BROWSER_DISCOVERY_TIMEOUTS = {
    "connect_tabs": 15,
    "navigate_search": 20,
    "extract_listings": 25,
    "total": 60,
}


def _source_id(src, idx):
    raw = "%s:%s:%d" % (src.get("type") or "", src.get("target") or "", idx)
    return "src-" + str(abs(hash(raw)) % 10**8)


def _contextual_linkedin_url(prof):
    roles = prof.get("target_roles") or prof.get("roles") or []
    kw = quote_plus(str(roles[0]) if roles else "product designer")
    remote_val = prof.get("work_mode") or (prof.get("remote_only") if prof.get("remote_only") is not None else prof.get("remote"))
    remote_q = "&f_WT=2" if (remote_val is True or str(remote_val or "").lower() in ("yes", "true", "only", "remote_only")) else ""
    return "https://www.linkedin.com/jobs/search/?keywords=%s%s&f_TPR=r604800" % (kw, remote_q)


def evaluate_sources(data_dir, last_run=None):
    """Return honest capability & availability picture for all configured/known sources."""
    data_dir = Path(data_dir)
    prof = profile_store.load_profile(data_dir)
    rows = hfcore.read_csv(data_dir / "sources.csv") if (data_dir / "sources.csv").exists() else []
    checked_map = {}
    if isinstance(last_run, dict):
        for s in (last_run.get("sources_checked") or []):
            key = (s.get("name") or "").strip().lower()
            if key:
                checked_map[key] = s

    sources = []
    has_linkedin_jobs = False
    for idx, r in enumerate(rows):
        stype = (r.get("type") or "").strip().lower()
        sname = (r.get("name") or r.get("target") or "source").strip()
        target = (r.get("target") or "").strip()
        en = str(r.get("enabled") or "yes").strip().lower()
        if "linkedin.com/jobs" in target.lower() or "linkedin jobs" in sname.lower():
            has_linkedin_jobs = True

        rep = checked_map.get(sname.lower())
        if stype in BROWSER_SOURCE_TYPES or en == "manual":
            availability = "requires_authorization"
            outcome = "requires_browser"
            reason = "Requires your authorized browser session"
        elif en in ("no", "0", "false", ""):
            availability = "available" if stype in PUBLIC_SOURCE_TYPES else "unsupported"
            outcome = "not_configured" if availability == "unsupported" else "standby"
            reason = "Disabled in sources.csv; available as fallback" if availability == "available" else "Unsupported source type"
        elif stype not in PUBLIC_SOURCE_TYPES:
            availability = "unsupported"
            outcome = "not_configured"
            reason = "Unsupported source type: %s" % (stype or "unknown")
        elif rep:
            st = rep.get("status") or "ok"
            fetched = int(rep.get("fetched") or rep.get("found_count") or 0)
            passed = int(rep.get("passed") or 0)
            if st == "failed":
                availability = "temporarily_unavailable"
                outcome = "source_unavailable"
                reason = rep.get("error") or "Source fetch failed"
            elif fetched > 0 and passed == 0:
                availability = "available"
                outcome = "filtered_out"
                reason = "%d fetched, 0 passed eligibility/fit filters" % fetched
            elif fetched == 0:
                availability = "available"
                outcome = "zero_results"
                reason = "Source returned 0 listings"
            else:
                availability = "available"
                outcome = "ok_with_matches"
                reason = "%d fetched, %d passed" % (fetched, passed)
        else:
            availability = "available"
            outcome = "not_searched_yet"
            reason = "Configured and ready"

        sources.append({
            "id": _source_id(r, idx),
            "name": sname,
            "type": stype,
            "target": target,
            "enabled": en,
            "availability": availability,
            "outcome": outcome,
            "reason": reason,
            "requires_browser": stype in BROWSER_SOURCE_TYPES or en == "manual",
            "requires_authorization": stype in BROWSER_SOURCE_TYPES or en == "manual",
            "fetched": int(rep.get("fetched") or rep.get("found_count") or 0) if rep else 0,
            "passed": int(rep.get("passed") or 0) if rep else 0,
            "gated": int(rep.get("gated") or 0) if rep else 0,
        })

    if not has_linkedin_jobs:
        sources.append({
            "id": "builtin-linkedin-jobs",
            "name": "LinkedIn Jobs",
            "type": "browser",
            "target": _contextual_linkedin_url(prof),
            "enabled": "manual",
            "availability": "requires_authorization",
            "outcome": "requires_browser",
            "reason": "Requires your authorized Chrome session; login/verification pauses for you",
            "requires_browser": True,
            "requires_authorization": True,
            "access_model": "authenticated_browser_session",
            "fetched": 0,
            "passed": 0,
            "gated": 0,
        })

    return {"sources": sources, "constraints": {
        "roles": prof.get("roles") or [],
        "remote": prof.get("remote") or "",
        "regions": prof.get("regions") or [],
        "languages": prof.get("languages") or [],
    }}


def build_adaptive_plan(data_dir, last_run=None):
    """Evaluate search coverage and propose contextual next actions."""
    ev = evaluate_sources(data_dir, last_run=last_run)
    sources = ev["sources"]
    shortlist = (last_run or {}).get("shortlist") or []
    rejected = (last_run or {}).get("rejected") or []
    fetched_total = sum(s["fetched"] for s in sources)
    unavailable = [s for s in sources if s["outcome"] == "source_unavailable"]
    standby_public = [s for s in sources if s["outcome"] == "standby" and s["availability"] == "available"]
    browser_sources = [s for s in sources if s["requires_browser"]]

    if shortlist:
        coverage = "sufficient"
        summary = "%d opportunity(ies) shortlisted and ready to prepare." % len(shortlist)
        summary_es = "%d oferta(s) preseleccionada(s) y lista(s) para preparar." % len(shortlist)
    elif fetched_total > 0 and rejected:
        coverage = "filtered_only"
        summary = "Your current sources returned %d listing(s), but none passed your eligibility/fit filters. You can review excluded listings or expand to other sources." % fetched_total
        summary_es = "Tus fuentes actuales devolvieron %d oferta(s), pero ninguna superó tus filtros. Puedes revisar las excluidas o ampliar la búsqueda." % fetched_total
    elif unavailable or standby_public or browser_sources:
        coverage = "incomplete"
        summary = "No new opportunities were found in your current sources. Would you like me to search LinkedIn Jobs using your existing browser session?"
        summary_es = "No se encontraron nuevas ofertas en tus fuentes actuales. ¿Quieres que busque en LinkedIn Jobs usando tu sesión de navegador actual?"
    else:
        coverage = "empty"
        summary = "No configured sources returned opportunities."
        summary_es = "Ninguna fuente configurada devolvió ofertas."

    actions = []
    if unavailable:
        actions.append({
            "action": "retry_unavailable",
            "label": "Retry unavailable source",
            "label_es": "Reintentar fuente no disponible",
            "source_ids": [s["id"] for s in unavailable],
            "requires_authorization": False,
        })
    if standby_public:
        actions.append({
            "action": "expand_public_sources",
            "label": "Search another source",
            "label_es": "Buscar en otra fuente",
            "source_ids": [s["id"] for s in standby_public],
            "requires_authorization": False,
        })
    for bs in browser_sources[:2]:
        actions.append({
            "action": "search_with_browser",
            "label": "Search %s with browser" % bs["name"],
            "label_es": "Buscar en %s con navegador" % bs["name"],
            "source_ids": [bs["id"]],
            "target": bs["target"],
            "requires_authorization": True,
        })
    if rejected:
        actions.append({
            "action": "review_excluded",
            "label": "Review excluded opportunities (%d)" % len(rejected),
            "label_es": "Revisar ofertas excluidas (%d)" % len(rejected),
            "requires_authorization": False,
        })

    return {
        "coverage": coverage,
        "summary": summary,
        "summary_es": summary_es,
        "sources": sources,
        "actions": actions,
        "constraints": ev["constraints"],
    }


def ingest_discovered_jobs(data_dir, jobs, source_name, source_type, min_score=3.5):
    """Normalize, deduplicate, gate, score, and persist jobs into tracker.csv + candidates.csv."""
    data_dir = Path(data_dir)
    prof = profile_store.load_profile(data_dir)
    never_apply = {hfcore.norm(x) for x in profile_store.merge_never_apply(prof.get("never_apply"), []) if x}
    ctx_p = data_dir / "career-context.md"
    facts_low = ctx_p.read_text(encoding="utf-8", errors="ignore").lower() if ctx_p.exists() else ""

    tracker_p = data_dir / "tracker.csv"
    existing = hfcore.read_csv(tracker_p) if tracker_p.exists() else []
    seen_pairs = {(hfcore.norm(r.get("company")), hfcore.norm(r.get("role"))) for r in existing}
    seen_urls = {cache_store.normalize_url(r.get("url") or "") for r in existing if r.get("url")}

    new_rows, shortlist, rejected, needs_url = [], [], [], []
    dups, gated, passed, normalized = 0, 0, 0, 0
    today_s = date.today().isoformat()

    for raw in (jobs or []):
        co = (raw.get("company") or "").strip()
        ro = (raw.get("role") or "").strip()
        url = _canonicalize_job_url(raw.get("url") or "")
        url_norm = cache_store.normalize_url(url) if url else ""
        pair = (hfcore.norm(co), hfcore.norm(ro))
        if (url_norm and url_norm in seen_urls) or (pair[0] and pair in seen_pairs):
            dups += 1
            continue
        if url_norm:
            seen_urls.add(url_norm)
        if pair[0]:
            seen_pairs.add(pair)
        normalized += 1

        job = {
            "company": co, "role": ro, "url": url,
            "location": (raw.get("location") or "").strip(),
            "text": (raw.get("text") or "").strip(),
            "source": raw.get("source") or source_name,
            "remote_flag": raw.get("remote_flag"),
        }
        if hfcore.norm(co) in never_apply:
            gate_res = "fail: company is on the never-apply list"
        else:
            gate_res = scout_feeds.gate(job, prof)

        if str(gate_res).startswith("fail"):
            gated += 1
            status = "gated"
            score = 0.0
            rejected.append({
                "company": co, "role": ro, "url": url, "source": job["source"],
                "reason": str(gate_res), "stage": "verify_filter", "tracker_status": "gated",
            })
        else:
            passed += 1
            score, m, gap, miss = scout_feeds.rough_score(job, facts_low)
            if score >= min_score and not url:
                status = "needs_url"
                needs_url.append({
                    "company": co, "role": ro, "url": "", "source": job["source"],
                    "score": score, "gate_result": gate_res, "location": job["location"],
                    "readiness": "needs_url",
                    "reason": "Missing original job URL — recover URL before Prepare & fill",
                })
            elif score >= min_score:
                status = "new"
                shortlist.append({
                    "company": co, "role": ro, "url": url, "source": job["source"],
                    "score": score, "gate_result": gate_res, "location": job["location"],
                    "readiness": "ready_for_preparation",
                })
            else:
                status = "low-fit"
                rejected.append({
                    "company": co, "role": ro, "url": url, "source": job["source"],
                    "reason": "score %.1f below threshold %.1f" % (score, min_score),
                    "stage": "fit_assessment", "tracker_status": "low-fit",
                })

        new_rows.append({
            "id": "adp-" + str(abs(hash((co, ro, url))) % 10**8),
            "company": co, "role": ro, "url": url, "status": status,
            "date_seen": today_s, "score": str(score), "notes": job["source"],
        })

    if new_rows:
        with hfcore.locked_file(tracker_p):
            latest = hfcore.read_csv(tracker_p) if tracker_p.exists() else []
            head = hfcore.tracker_head(tracker_p) if tracker_p.exists() else ["id", "company", "role", "url", "status", "date_seen", "score", "notes"]
            if tracker_p.exists():
                hfcore.backup_tracker(data_dir, "adaptive")
            hfcore.write_csv(tracker_p, latest + new_rows, head)

    report = {
        "name": source_name, "type": source_type, "status": "ok",
        "fetched": len(jobs or []), "normalized": normalized, "duplicates": dups,
        "gated": gated, "passed": passed, "needs_url": len(needs_url), "new": len(new_rows),
    }
    return {"shortlist": shortlist, "rejected": rejected, "needs_url": needs_url, "new_rows": new_rows, "report": report}


def _parse_marker_json(text, prefix):
    for line in reversed((text or "").splitlines()):
        s = line.strip()
        if s.startswith(prefix):
            raw = s[len(prefix):].strip()
            try:
                d = json.loads(raw)
                return d if isinstance(d, dict) else None
            except Exception:
                return None
    return None


_TRACKING_PARAMS = {"trk", "refid", "trackingid", "currentjobid"}


def _canonicalize_job_url(url):
    u = str(url or "").strip()
    if not u:
        return ""
    p = urlparse(u)
    if p.scheme not in ("http", "https") or not p.netloc:
        return ""
    if "linkedin.com" in p.netloc.lower():
        m = re.search(r"/jobs/view/(\d+)", p.path)
        if not m:
            qs = parse_qs(p.query)
            jid = (qs.get("currentJobId") or [""])[0]
            if jid.isdigit():
                return f"https://www.linkedin.com/jobs/view/{jid}/"
        if m:
            return f"https://www.linkedin.com/jobs/view/{m.group(1)}/"
    if p.query:
        kept = [(k, v) for k, v in parse_qs(p.query, keep_blank_values=True).items() if not k.lower().startswith("utm_") and k.lower() not in _TRACKING_PARAMS]
        new_q = urlencode(kept, doseq=True)
        return urlunparse((p.scheme, p.netloc, p.path, p.params, new_q, ""))
    return urlunparse((p.scheme, p.netloc, p.path, p.params, "", ""))


def _normalize_browser_jobs(jobs, source_name):
    out = []
    for j in (jobs or []):
        if not isinstance(j, dict):
            continue
        wm = str(j.get("work_mode") or j.get("remote") or "").strip().lower()
        rf = True if "remote" in wm else (False if wm in ("onsite", "on-site", "hybrid") else j.get("remote_flag"))
        url = _canonicalize_job_url(j.get("url") or "")
        if not url and "linkedin" in source_name.lower():
            jid = str(j.get("job_id") or "").strip()
            if jid.isdigit():
                url = f"https://www.linkedin.com/jobs/view/{jid}/"
        out.append({
            "company": (j.get("company") or "").strip(),
            "role": (j.get("role") or j.get("title") or "").strip(),
            "url": url,
            "location": (j.get("location") or "").strip(),
            "text": (j.get("text") or j.get("description") or "").strip(),
            "source": source_name,
            "remote_flag": rf,
        })
    return [j for j in out if j["company"] and j["role"]]


def run_browser_discovery_workflow(
    data_dir,
    src,
    provider="",
    privacy="cloud-ok",
    runner=None,
    registry_override=None,
    server_url="",
    server_token="",
    timeout=None,
):
    """Execute real browser-based job discovery via agent_sessions + Hireframe Browser MCP / Claude in Chrome."""
    data_dir = Path(data_dir)
    import agent_sessions
    import daily_engine

    prof = profile_store.load_profile(data_dir)
    roles = ", ".join(str(r) for r in (prof.get("roles") or [])) or "Product Designer"
    regions = ", ".join(str(r) for r in (prof.get("regions") or [])) or "Remote / EU"
    langs = ", ".join(str(l) for l in (prof.get("languages") or [])) or "English"
    target_url = src.get("target") or _contextual_linkedin_url(prof)
    src_name = src.get("name") or "LinkedIn Jobs"

    existing = agent_sessions.find_resumable_session(data_dir, url=target_url)
    is_codex = (str(provider or "").strip().lower() == "codex") or (existing and existing.get("agent_id") == "codex")
    browser_mode = "hireframe_managed_browser" if is_codex else "user_chrome_extension"

    eff_timeout = int(timeout or BROWSER_DISCOVERY_TIMEOUTS["total"])
    if existing:
        bc = existing.get("browser_context") or {}
        tab_hint = bc.get("attention_tab_id") or bc.get("listing_tab_id")
        tab_tool = "`browser_list_tabs` / `browser_select_tab`" if is_codex else "`mcp__claude-in-chrome__tabs_context_mcp`"
        prompt = (
            f"Resume browser job discovery on {src_name} ({target_url}).\n"
            f"1. Call {tab_tool} FIRST and reuse tab_id={tab_hint} if present.\n"
            f"2. Read accessible job listings matching roles ({roles}), regions ({regions}), languages ({langs}).\n"
            f"3. NEVER bypass login/CAPTCHA/Cloudflare, NEVER scrape private data, NEVER click Apply or Submit.\n"
            f"4. If login/CAPTCHA/Cloudflare still blocks you, output `HUMAN_VERIFICATION_REQUIRED: {{\"tab_id\": <id>, \"url\": \"<url>\", \"reason\": \"<reason>\"}}`.\n"
            f"5. Otherwise output `DISCOVERED_LISTINGS: {{\"browser_connected\": true, \"browser_opened\": true, \"search_executed\": true, \"tab_id\": <id>, \"search_url\": \"<url>\", \"listings_observed\": <int>, \"jobs\": [{{\"company\": \"...\", \"role\": \"...\", \"location\": \"...\", \"work_mode\": \"...\", \"url\": \"...\", \"text\": \"...\"}}]}}`"
        )
        res = agent_sessions.reply_session(data_dir, existing["id"], prompt, runner=runner, allow_resume_failed=True, timeout=eff_timeout)
    else:
        browser_tools = (
            "Use ONLY `hireframe_browser` MCP tools: `browser_status`, `browser_list_tabs`, `browser_navigate`, `browser_snapshot`."
            if is_codex else
            "Load Claude in Chrome tools via ToolSearch if needed, then call `mcp__claude-in-chrome__tabs_context_mcp` FIRST on the user's existing Chrome (never launch a separate browser)."
        )
        prompt = (
            f"Perform an authorized browser job search on {src_name}.\n"
            f"Search URL: {target_url}\n"
            f"Candidate constraints: roles={roles}; regions={regions}; languages={langs}.\n"
            f"1. {browser_tools} Reuse an existing {src_name} tab if open, otherwise navigate to {target_url}.\n"
            f"2. NEVER bypass login, CAPTCHA, or Cloudflare. NEVER scrape private data or click Apply/Submit.\n"
            f"3. If login or human verification blocks access, STOP immediately and output `HUMAN_VERIFICATION_REQUIRED: {{\"tab_id\": <id>, \"url\": \"<url>\", \"reason\": \"<what user must complete>\"}}`.\n"
            f"4. If Chrome is not connected, output `CHROME_BLOCKED: <reason>`.\n"
            f"5. Read accessible job cards/listings. For LinkedIn Jobs cards, extract the canonical `/jobs/view/<job-id>/` URL from `a[href*=\"/jobs/view/\"]` or `data-occludable-job-id` (or click the card to read its `/jobs/view/<id>/` URL if needed). NEVER invent a URL from title or company. Output a single-line JSON:\n"
            f"`DISCOVERED_LISTINGS: {{\"browser_connected\": true, \"browser_opened\": true, \"search_executed\": true, \"tab_id\": <id>, \"search_url\": \"<url>\", \"listings_observed\": <int>, \"jobs\": [{{\"company\": \"...\", \"role\": \"...\", \"location\": \"...\", \"work_mode\": \"...\", \"url\": \"...\", \"text\": \"...\"}}]}}`"
        )
        res = agent_sessions.start_session(
            data_dir,
            "browser_discovery",
            prompt,
            required_capabilities=("browser_access", "interactive"),
            metadata={"source": src_name, "url": target_url},
            runner=runner,
            registry_override=registry_override,
            privacy=privacy,
            preferred_provider=provider,
            mcp_server_url=server_url,
            mcp_token=server_token,
            timeout=eff_timeout,
        )

    sess = res.get("session") or {}
    out_text = (res.get("output") or sess.get("last_output") or "").strip()
    err_text = str(res.get("error") or sess.get("error") or "").strip()
    err_code = str(res.get("error_code") or "").strip().lower()
    hv = _parse_marker_json(out_text, "HUMAN_VERIFICATION_REQUIRED:")
    is_timeout = err_code == "timeout" or "timed out" in err_text.lower() or "timeout" in err_text.lower()
    is_disconnected = "CHROME_BLOCKED:" in out_text or any(k in err_text.lower() for k in ("mcp", "disconnected", "not connected", "chrome"))

    if is_timeout:
        partial_parsed = _parse_marker_json(out_text, "DISCOVERED_LISTINGS:") or {}
        partial_jobs = _normalize_browser_jobs(partial_parsed.get("jobs") or [], src_name)
        partial_ing = ingest_discovered_jobs(data_dir, partial_jobs, src_name, "browser") if partial_jobs else {"shortlist": [], "rejected": [], "needs_url": [], "report": {"normalized": 0, "duplicates": 0}}
        if partial_jobs:
            daily_engine.merge_adaptive_results(data_dir, partial_ing, partial_ing["report"])
        reason = err_text or ("Browser discovery timed out after %ss." % eff_timeout)
        if sess.get("id"):
            agent_sessions.update_session(data_dir, sess["id"], status="failed", phase="blocked", blocked_reason=reason)
        return {
            "ok": False,
            "status": "timeout",
            "browser_connected": bool(partial_parsed.get("browser_connected", False)),
            "browser_opened": bool(partial_parsed.get("browser_opened", False)),
            "search_executed": False,
            "listings_observed": int(partial_parsed.get("listings_observed") or len(partial_jobs)),
            "listings_extracted": len(partial_jobs),
            "normalized": partial_ing["report"]["normalized"],
            "accepted": len(partial_ing["shortlist"]),
            "needs_url": len(partial_ing["needs_url"]),
            "rejected": len(partial_ing["rejected"]),
            "duplicates": partial_ing["report"]["duplicates"],
            "reason": reason,
            "timeouts": BROWSER_DISCOVERY_TIMEOUTS,
            "tab_id": partial_parsed.get("tab_id"),
            "url": target_url,
            "source": src_name,
            "provider_id": sess.get("provider_id") or provider,
            "browser_mode": browser_mode,
            "session_id": sess.get("id") or "",
            "shortlist": partial_ing["shortlist"],
        }

    if hv or is_disconnected or not res.get("ok"):
        reason = (hv or {}).get("reason") or (out_text.split("CHROME_BLOCKED:", 1)[1].strip() if "CHROME_BLOCKED:" in out_text else (err_text or "Browser verification or connection required"))
        tab_id = (hv or {}).get("tab_id")
        if hv:
            r_low = reason.lower()
            status_val = "authentication_required" if any(k in r_low for k in ("login", "sign in", "auth", "iniciar sesión")) else "human_verification_required"
        elif is_disconnected:
            status_val = "browser_disconnected"
        else:
            status_val = "provider_error"
        if sess.get("id"):
            bc = dict(sess.get("browser_context") or {})
            if tab_id is not None:
                bc["attention_tab_id"] = tab_id
            agent_sessions.update_session(data_dir, sess["id"], status="waiting_user" if hv else "failed", phase="human_verification_required" if hv else "blocked", blocked_reason=reason, browser_context=bc)
        return {
            "ok": True if hv else False,
            "status": status_val,
            "browser_connected": bool(hv),
            "browser_opened": bool(hv),
            "search_executed": False,
            "listings_observed": 0,
            "listings_extracted": 0,
            "accepted": 0,
            "rejected": 0,
            "duplicates": 0,
            "reason": reason,
            "timeouts": BROWSER_DISCOVERY_TIMEOUTS,
            "tab_id": tab_id,
            "url": (hv or {}).get("url") or target_url,
            "source": src_name,
            "provider_id": sess.get("provider_id") or provider,
            "browser_mode": browser_mode,
            "session_id": sess.get("id") or "",
        }

    parsed = _parse_marker_json(out_text, "DISCOVERED_LISTINGS:") or {}
    browser_opened = bool(parsed.get("browser_opened", False))
    search_executed = bool(parsed.get("search_executed", False))
    browser_connected = bool(parsed.get("browser_connected", browser_opened))
    if not browser_opened or not search_executed:
        reason = "Browser search did not execute or returned no structured listings."
        if sess.get("id"):
            agent_sessions.update_session(data_dir, sess["id"], status="failed", phase="blocked", blocked_reason=reason)
        return {
            "ok": False,
            "status": "search_not_executed",
            "browser_connected": browser_connected,
            "browser_opened": browser_opened,
            "search_executed": search_executed,
            "listings_observed": 0,
            "listings_extracted": 0,
            "accepted": 0,
            "rejected": 0,
            "duplicates": 0,
            "reason": reason,
            "tab_id": parsed.get("tab_id"),
            "url": parsed.get("search_url") or target_url,
            "source": src_name,
            "provider_id": sess.get("provider_id") or provider,
            "browser_mode": browser_mode,
            "session_id": sess.get("id") or "",
        }
    raw_jobs = _normalize_browser_jobs(parsed.get("jobs") or [], src_name)
    observed_cnt = int(parsed.get("listings_observed") or len(raw_jobs))
    ing = ingest_discovered_jobs(data_dir, raw_jobs, src_name, "browser")
    daily_engine.merge_adaptive_results(data_dir, ing, ing["report"])
    if sess.get("id"):
        agent_sessions.update_session(data_dir, sess["id"], status="completed", phase="completed")
    return {
        "ok": True,
        "status": "no_results" if observed_cnt == 0 else "completed",
        "browser_connected": browser_connected,
        "browser_opened": browser_opened,
        "search_executed": search_executed,
        "listings_observed": observed_cnt,
        "listings_extracted": len(raw_jobs),
        "normalized": ing["report"]["normalized"],
        "accepted": len(ing["shortlist"]),
        "needs_url": len(ing["needs_url"]),
        "rejected": len(ing["rejected"]),
        "duplicates": ing["report"]["duplicates"],
        "timeouts": BROWSER_DISCOVERY_TIMEOUTS,
        "tab_id": parsed.get("tab_id"),
        "url": parsed.get("search_url") or target_url,
        "source": src_name,
        "provider_id": sess.get("provider_id") or provider,
        "browser_mode": browser_mode,
        "session_id": sess.get("id") or "",
        "shortlist": ing["shortlist"],
        "adaptive": build_adaptive_plan(data_dir, daily_engine.engine_status(data_dir).get("last_run")),
    }


def run_adaptive_search(
    data_dir,
    action,
    source_ids=None,
    authorized=False,
    provider=None,
    fetcher=None,
    browser_runner=None,
    privacy="cloud-ok",
    runner=None,
    registry_override=None,
    server_url="",
    server_token="",
    jobs=None,
    timeout=None,
):
    """Execute an adaptive discovery action and merge results into the pipeline."""
    data_dir = Path(data_dir)
    import daily_engine
    st = daily_engine.engine_status(data_dir)
    last_run = st.get("last_run")
    ev = evaluate_sources(data_dir, last_run=last_run)
    sources = ev["sources"]
    fetch_fn = fetcher or scout_feeds.fetch_source
    target_ids = set(source_ids or [])

    if action == "ingest_assisted_listings":
        norm_jobs = _normalize_browser_jobs(jobs or [], "Assisted Browser Search")
        ing = ingest_discovered_jobs(data_dir, norm_jobs, "Assisted Browser Search", "browser")
        daily_engine.merge_adaptive_results(data_dir, ing, ing["report"])
        return {
            "ok": True,
            "status": "completed",
            "listings_observed": len(norm_jobs),
            "listings_extracted": len(norm_jobs),
            "accepted": len(ing["shortlist"]),
            "rejected": len(ing["rejected"]),
            "duplicates": ing["report"]["duplicates"],
            "shortlist": ing["shortlist"],
            "adaptive": build_adaptive_plan(data_dir, daily_engine.engine_status(data_dir).get("last_run")),
        }

    if action == "search_with_browser":
        if not authorized:
            return {"ok": False, "status": "authorization_required", "error": "Explicit user authorization is required for browser search."}
        selected = [s for s in sources if s["requires_browser"] and (not target_ids or s["id"] in target_ids)]
        if not selected:
            return {"ok": False, "status": "no_browser_source", "error": "No matching browser source found."}
        src = selected[0]
        if browser_runner:
            bres = browser_runner(src, provider=provider)
            if bres.get("needs_user_intervention"):
                return {
                    "ok": True,
                    "status": "needs_user_intervention",
                    "reason": bres.get("reason") or "Login or human verification required",
                    "tab_id": bres.get("tab_id"),
                    "url": bres.get("url") or src["target"],
                    "source": src["name"],
                }
            ing = ingest_discovered_jobs(data_dir, bres.get("jobs") or [], src["name"], "browser")
            daily_engine.merge_adaptive_results(data_dir, ing, ing["report"])
            return {"ok": True, "status": "completed", "ingested": ing, "adaptive": build_adaptive_plan(data_dir, daily_engine.engine_status(data_dir).get("last_run"))}
        return run_browser_discovery_workflow(
            data_dir, src, provider=provider or "", privacy=privacy, runner=runner,
            registry_override=registry_override, server_url=server_url, server_token=server_token, timeout=timeout,
        )

    if action == "retry_unavailable":
        candidates = [s for s in sources if s["outcome"] == "source_unavailable" and (not target_ids or s["id"] in target_ids)]
    elif action == "expand_public_sources":
        candidates = [s for s in sources if not s["requires_browser"] and s["availability"] == "available" and (s["outcome"] == "standby" or (target_ids and s["id"] in target_ids))]
    else:
        return {"ok": False, "status": "unknown_action", "error": "Unknown adaptive action: %s" % action}

    all_shortlist, all_rejected, reports = [], [], []
    for s in candidates:
        try:
            jobs = fetch_fn({"type": s["type"], "target": s["target"], "name": s["name"], "_data": str(data_dir)})
            ing = ingest_discovered_jobs(data_dir, jobs, s["name"], s["type"])
            daily_engine.merge_adaptive_results(data_dir, ing, ing["report"])
            all_shortlist.extend(ing["shortlist"])
            all_rejected.extend(ing["rejected"])
            reports.append(ing["report"])
        except Exception as e:
            rep = {"name": s["name"], "type": s["type"], "status": "failed", "fetched": 0, "duplicates": 0, "gated": 0, "passed": 0, "new": 0, "error": str(e)[:160]}
            daily_engine.merge_adaptive_results(data_dir, {"shortlist": [], "rejected": []}, rep)
            reports.append(rep)

    return {
        "ok": True,
        "status": "completed",
        "reports": reports,
        "shortlist": all_shortlist,
        "rejected": all_rejected,
        "adaptive": build_adaptive_plan(data_dir, daily_engine.engine_status(data_dir).get("last_run")),
    }
