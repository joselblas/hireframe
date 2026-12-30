#!/usr/bin/env python3
"""Nora's interpretation layer: turns a natural-language request (English or Spanish) into a
structured intent that the planner can execute. Standard library only, Python 3.8+.

How it works
  1. A capability registry lists what the app can really do right now (goals, owning agent,
     availability, approval needs). It is built from live state: automation level and
     permissions, the browser runtime, providers, the workspace files.
  2. The best configured model reads the request, the registry and a small workspace summary
     and returns JSON: goals, entities, missing information. The model is chosen by the Smart
     Router (privacy, routing policy, budgets, CLI-agent permission), never a hard-coded paid
     provider. No usable model means no model call: it never falls back silently to a paid one.
  3. Whatever came back is validated by code. Unknown goals and capabilities are dropped,
     counts are clamped, submit-like requests are flagged as approval-only. The model proposes;
     deterministic code decides what is allowed.
  4. When no model is usable, a bilingual concept scorer (stems of verbs, objects, qualifiers,
     numbers) produces the same structure. It is a fallback with lower recall, labelled as such
     in the result ("source": "fallback"); it is not a list of accepted sentences.
"""
import json
import re
import unicodedata
from pathlib import Path

import automation
import browser_runtime
import hfcore
import profile_store

# goal id -> description (used verbatim in the model prompt), owning agent, whether browser is needed
GOALS = {
    "prepare_applications": {
        "agent": "milo", "needs": ["tracker", "cv", "browser?"],
        "desc": "Pick the best opportunities already in the workspace (count optional), verify them, build a tailored CV for each, open the application pages and fill what the profile answers exactly, record the state. Stops before Submit.",
    },
    "discover_jobs": {"agent": "scout", "needs": ["feeds"], "desc": "Search the user's configured sources for new matching opportunities. Criteria such as remote or better pay narrow the result, never relax the user's requirements."},
    "compare_opportunities": {"agent": "scout", "needs": ["tracker"], "desc": "Compare opportunities side by side (score, location, pay, gaps) from the tracker."},
    "review_cv": {"agent": "milo", "needs": ["cv"], "desc": "Review or tailor the CV for a position."},
    "diagnose_pipeline": {"agent": "piper", "needs": ["tracker"], "desc": "Explain why the search is not producing interviews: funnel bottlenecks plus strategy reflection."},
    "attention_overview": {"agent": "piper", "needs": ["tracker"], "desc": "Everything waiting on the user today: shortlist, review queue, proposals, tasks, reminders."},
    "resume_last": {"agent": "reception", "needs": [], "desc": "Continue the unfinished work from the previous request."},
    "show_item": {"agent": "reception", "needs": ["previous_plan"], "desc": "Show the details of one item from the previous result (params: index 1-based, or ref focus)."},
    "skip_item": {"agent": "reception", "needs": ["previous_plan"], "desc": "Drop one item from this conversation's batch so later steps leave it out (params: index or ref focus). Does not touch the tracker."},
    "explain_ranking": {"agent": "reception", "needs": ["previous_plan"], "desc": "Explain why an item ranked where it did, from the stored ranking (params: index or ref focus)."},
    "check_today": {"agent": "piper", "needs": ["tracker"], "desc": "Today's shortlist and pending items."},
    "analyze_job": {"agent": "scout", "needs": ["job"], "desc": "Analyse one job posting and the user's fit. Needs a job (company/role/url/text)."},
    "interview_prep": {"agent": "echo", "needs": ["job"], "desc": "Prepare an interview brief."},
    "practice_interview": {"agent": "echo", "needs": ["job"], "desc": "Interview practice questions."},
    "pipeline_review": {"agent": "piper", "needs": ["tracker"], "desc": "Pipeline metrics and conversion."},
    "bottlenecks": {"agent": "piper", "needs": ["tracker"], "desc": "Funnel bottlenecks only."},
    "followup": {"agent": "piper", "needs": ["job"], "desc": "Draft a follow-up message (draft only, never sent)."},
    "strategy": {"agent": "echo", "needs": [], "desc": "Reflect on the search strategy."},
    "case_studies": {"agent": "milo", "needs": [], "desc": "Select the portfolio case studies that fit."},
    "record_update": {"agent": "iris", "needs": [], "desc": "Turn a pasted update into a proposed tracker change."},
    "browse_url": {"agent": "scout", "needs": ["url", "browser"], "desc": "Open and inspect a URL in the Agent Browser."},
    "similar_companies": {"agent": "scout", "needs": ["tracker"], "desc": "Find companies in the workspace similar to a given one."},
}

MAX_COUNT = 10

_NUMBER_WORDS = {
    "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
    "un": 1, "uno": 1, "una": 1, "dos": 2, "tres": 3, "cuatro": 4, "cinco": 5, "seis": 6, "siete": 7, "ocho": 8,
    "nueve": 9, "diez": 10,
}

# Concept stems, matched as token prefixes after accent stripping. Language-neutral concepts, not sentences.
_C = {
    "apply": ("apply", "applic", "aplic", "postul", "candidat", "solicit"),
    "form": ("form", "formulari", "rellen", "fill"),
    "prepare": ("prepar", "draft", "borrador", "get ready", "arma", "arregla"),
    "find": ("find", "search", "look", "busc", "encuentr", "descubr", "discover", "localiz"),
    "job": ("job", "opportunit", "oportunid", "role", "oferta", "vacan", "posit", "puesto", "trabajo", "empleo", "match", "encaj", "listing", "compani", "empresa"),
    "rank": ("top", "best", "mejor", "strong", "fuerte", "better", "mayor", "ideal", "realmente", "really", "genuin"),
    "compare": ("compar", "versus", "contrast"),
    "cv": ("cv", "resume", "curricul", "portfolio", "portafol"),
    "adapt": ("adapt", "tailor", "ajust", "personaliz", "customi"),
    "why": ("why", "porque", "por que", "pq"),
    "interview": ("interview", "entrevist"),
    "negative": ("not getting", "no estoy consiguiendo", "no consigo", "never hear", "sin respuesta", "no responses", "ghost", "rejected", "rechaz", "not hearing", "no me llaman", "no me responden"),
    "continue": ("continu", "resume", "sigue", "seguir", "retoma", "reanuda", "carry on", "keep going", "left off", "dejamos", "dejamos"),
    "yesterday": ("yesterday", "ayer", "before", "anterior", "previous", "earlier", "last time", "ultima vez"),
    "attention": ("attention", "atencion", "pending", "pendient", "waiting", "todo list", "needs my", "necesita"),
    "advance": ("advance", "avanza", "everything", "todo lo que", "all you can", "adelanta", "finish", "termina", "complete", "acaba"),
    "today": ("today", "hoy"),
    "pay": ("salar", "salari", "paid", "pagad", "sueldo", "pay", "compens", "retribu", "money", "dinero"),
    "remote": ("remote", "remoto", "teletrabaj", "wfh"),
    "analyze": ("analy", "analiz", "evalu", "assess", "fit", "review this", "revisa esta"),
    "followup": ("follow up", "follow-up", "seguimiento", "followup"),
    "strategy": ("strateg", "estrategia", "reflect", "reflexi", "consejo", "advice"),
    "practice": ("practic", "simula", "mock"),
    "ref": ("those", "these", "esas", "esos", "estas", "estos", "same", "mismas", "mismos", "that one", "ese", "esa"),
    "similar": ("similar", "parecid", "like this"),
    "record": ("registra", "record", "actualiza", "update my tracker", "anota"),
    "case": ("case stud", "casos de estudio"),
    "pipeline": ("pipeline", "embudo", "metric", "funnel"),
    "skip": ("skip", "descart", "omit", "salta", "drop", "quita", "exclud", "olvida", "forget"),
    "show": ("show", "muestr", "ensen", "detail", "detalle", "let me see", "dejame ver"),
    "ranking": ("rank", "clasific", "ordenast", "ordenaste", "puesto", "position", "priorit"),
    "other": ("other", "otra", "otro", "rest", "resto", "remaining", "restante"),
    "submit": ("submit", "send application", "enviar", "envia", "envía", "mandar", "automatically", "automaticamente"),
}

_URL_RE = re.compile(r"https?://[^\s<>\"']+", re.I)


def _plain(text):
    t = unicodedata.normalize("NFKD", str(text or "").lower())
    return "".join(c for c in t if not unicodedata.combining(c))


def _has(plain, tokens, concept):
    for stem in _C[concept]:
        st = _plain(stem)
        if " " in st or "-" in st:
            if st in plain:
                return True
        elif any(t.startswith(st) for t in tokens):
            return True
    return False


_ORDINALS = {"first": 1, "second": 2, "third": 3, "fourth": 4, "fifth": 5, "last": -1,
             "primer": 1, "segund": 2, "tercer": 3, "cuart": 4, "quint": 5, "ultim": -1}


def extract_ordinal(text):
    """1-based position named in the request ('second', 'tercera'), -1 for 'last', None when absent."""
    for w in re.findall(r"[a-z]+", _plain(text)):
        for stem, n in _ORDINALS.items():
            if w.startswith(stem):
                return n
    return None


def extract_count(text):
    """A requested number: digits ('3 top'), or a number word in English/Spanish. None when absent."""
    plain = _plain(text)
    m = re.search(r"\b(\d{1,2})\b", plain)
    if m and 1 <= int(m.group(1)) <= 99:
        return min(int(m.group(1)), MAX_COUNT)
    for w in re.findall(r"[a-z]+", plain):
        if w in _NUMBER_WORDS and w not in ("un", "una", "uno"):
            return _NUMBER_WORDS[w]
    return None


# ---------------------------------------------------------------- capability registry
def capability_registry(data_dir):
    """What the app can actually do right now. `available` is False with a reason when it cannot."""
    data_dir = Path(data_dir)
    auto = automation.load_automation(data_dir)
    perms = auto.get("permissions") or {}
    rt = browser_runtime.detect_runtime()
    paused = bool(auto.get("paused"))
    prof_ok = profile_store.is_profile_configured(data_dir)
    out = {}
    for gid, g in GOALS.items():
        avail, reason = True, ""
        if paused:
            avail, reason = False, "All agents are paused in Automation settings."
        elif gid == "browse_url" and not rt.get("available"):
            avail, reason = False, "Agent Browser runtime unavailable: %s" % (rt.get("reason") or "not installed")
        elif gid == "discover_jobs" and perms.get("search_jobs") == "disabled":
            avail, reason = False, "Job search is disabled in Automation permissions."
        elif gid == "prepare_applications" and not prof_ok:
            avail, reason = False, "The profile is not configured yet."
        out[gid] = {"id": gid, "agent": g["agent"], "desc": g["desc"], "needs": list(g["needs"]), "available": avail, "reason": reason}
    pa = out["prepare_applications"]
    pa["degraded"] = []
    if pa["available"]:
        if not rt.get("available"):
            pa["degraded"].append("Browser unavailable (%s): CVs and review items are prepared; you open the pages yourself." % (rt.get("reason") or "runtime not installed"))
        if perms.get("fill_application_forms", "disabled") == "disabled":
            pa["degraded"].append("Form filling is disabled in Automation permissions: CVs and review items only.")
        if perms.get("generate_cv_drafts") == "disabled":
            pa["degraded"].append("CV generation is disabled in Automation permissions.")
    return out


# ---------------------------------------------------------------- model path
def _snapshot_for_prompt(snapshot, history):
    s = {
        "tracker_rows": snapshot.get("tracker_count", 0),
        "shortlist_today": snapshot.get("top_count", 0),
        "pending_proposals": snapshot.get("pending_proposals", 0),
        "tasks_needing_attention": snapshot.get("attention_tasks", 0),
        "profile_configured": snapshot.get("profile_configured", False),
    }
    prev = []
    for p in (history or [])[:3]:
        prev.append({"request": str(p.get("request") or "")[:140], "status": p.get("status"),
                     "goals": [g.get("goal") for g in ((p.get("intent") or {}).get("goals") or [])],
                     "selected": [("%s / %s" % (x.get("company"), x.get("role"))) for x in (p.get("selection") or [])][:5]})
    s["previous_requests"] = prev
    return s


def build_prompt(message, registry, snapshot, history, lang):
    cat = "\n".join("- %s (%s)%s: %s" % (c["id"], c["agent"], "" if c["available"] else " [UNAVAILABLE: %s]" % c["reason"], c["desc"])
                    for c in registry.values())
    system = ("You are the intent interpreter for Nora, the front desk of a job-search assistant. "
              "Read the request in any language and decide what outcome the user wants. Choose goals only from the catalogue. "
              "Never invent opportunities. Never plan to submit an application or send a message: those are the user's actions. "
              "Do not ask for information that the workspace summary shows is available. Reply with JSON only.")
    user = (
        "Goal catalogue:\n%s\n\nWorkspace summary:\n%s\n\nRequest (language hint %s):\n%s\n\n"
        'Return JSON: {"language":"en|es","outcome":"one sentence in the request language",'
        '"goals":[{"goal":"<catalogue id>","params":{"count":null,"remote":false,"better_pay":false,"company":"","role":"","url":"",'
        '"source":"workspace|previous_plan|previous_selection"}}],'
        '"missing":[{"field":"<what>","question":"<one specific question in the request language>"}],'
        '"asks_to_submit":false}\n'
        "Use missing only when the request cannot proceed without it and the workspace lacks it."
    ) % (cat, json.dumps(snapshot, ensure_ascii=False), lang, str(message)[:1200])
    return system, user


def validate_intent(raw, registry, message=""):
    """Code decides what is allowed. Returns a clean intent dict or None when nothing usable remains."""
    if not isinstance(raw, dict):
        return None
    goals = []
    for g in raw.get("goals") or []:
        gid = g.get("goal") if isinstance(g, dict) else None
        if gid not in GOALS:
            continue
        params = g.get("params") if isinstance(g.get("params"), dict) else {}
        clean = {}
        c = params.get("count")
        try:
            c = int(c) if c not in (None, "", False) else None
        except (TypeError, ValueError):
            c = None
        if c is not None:
            clean["count"] = max(1, min(c, MAX_COUNT))
        for k in ("remote", "better_pay", "tailor", "pending", "remaining"):
            if params.get(k):
                clean[k] = True
        for k in ("company", "role", "url"):
            v = str(params.get(k) or "").strip()
            if v:
                clean[k] = v[:300]
        try:
            if params.get("index") not in (None, "", False):
                clean["index"] = int(params["index"])
        except (TypeError, ValueError):
            pass
        if params.get("ref") == "focus":
            clean["ref"] = "focus"
        if params.get("source") in ("workspace", "previous_plan", "previous_selection"):
            clean["source"] = params["source"]
        if not any(x["goal"] == gid and x["params"] == clean for x in goals):
            goals.append({"goal": gid, "params": clean})
    missing = []
    for m in raw.get("missing") or []:
        if isinstance(m, dict) and str(m.get("question") or "").strip():
            missing.append({"field": str(m.get("field") or "")[:60], "question": str(m["question"]).strip()[:300]})
    submit = bool(raw.get("asks_to_submit")) or _submit_requested(message)
    if not goals and not missing:
        return None
    return {
        "language": raw.get("language") if raw.get("language") in ("en", "es") else "",
        "outcome": str(raw.get("outcome") or "")[:300],
        "goals": goals, "missing": missing, "asks_to_submit": submit,
    }


def _submit_requested(message):
    plain = _plain(message)
    tokens = re.findall(r"[a-z0-9]+", plain)
    return _has(plain, tokens, "submit")


def _ask_provider(data_dir, system, user, cfg, prov, mode):
    """One request to one provider. Returns (text, name, "") or (None, name, reason)."""
    import cli_agent_runner
    import llm
    import usage
    if mode == "model":
        try:
            raw, u = llm.ask_with_usage(user, system=system, cfg=cfg, max_tokens=700, timeout=30, json_mode=True, provider_obj=prov)
        except Exception as e:  # provider down, key missing, privacy block
            return None, prov.get("name") or "", "Model unavailable: %s" % str(e)[:140]
        usage.record_execution(data_dir, {
            "task": "Reception interpretation", "workflow": "receptionist_routing", "provider_id": prov.get("id") or "",
            "provider_name": prov.get("name") or "", "integration_type": prov.get("type") or "local",
            "model": prov.get("model") or "", "status": "ok", "duration_ms": u.get("duration_ms") or 0,
            "input_tokens": u.get("input_tokens"), "output_tokens": u.get("output_tokens"),
            "cached_tokens": u.get("cached_tokens"), "usage_source": u.get("usage_source", "unavailable"),
            "summary": "Interpreted a reception request",
        })
        return raw, prov.get("name") or "", ""
    res = cli_agent_runner.run_agent_prompt(prov["provider"], system + "\n\n" + user, mode="text_only", model=prov.get("model") or None)
    if res.get("ok"):
        return res.get("output") or "", prov.get("name") or "", ""
    return None, prov.get("name") or "", "CLI agent failed: %s" % str(res.get("error") or "")[:140]


def default_ask(data_dir, system, user, cfg, privacy):
    """Route through the Smart Router. Returns (text, provider_name, info) or (None, "", reason).
    Honours automation level (no AI at level 1), privacy, routing policy and budgets; CLI agents only
    when the user enabled them. Never selects a paid provider by itself."""
    import router
    auto = automation.load_automation(data_dir)
    lpol = automation.get_level_policy(auto)
    if not lpol["allow_ai"]:
        return None, "", "Level 1 (Manual): no AI interpretation."
    allow_cli = bool(lpol["allow_cli"] and auto.get("cli_agent_execution_enabled", False))
    r = router.route_task("reception_interpretation", privacy=privacy, allow_cli_agents=allow_cli,
                          trigger_source="user", data_dir=data_dir)
    prov = r.get("provider")
    if r.get("mode") in ("model", "cli_agent") and prov:
        text, name, why = _ask_provider(data_dir, system, user, cfg, prov, r["mode"])
        if text is None:  # move to the next AI that already works, so a failure does not end the conversation
            import ai_switch
            for alt in ai_switch.alternatives(data_dir, prov.get("id"), privacy, allow_cli):
                t2, n2, _w = _ask_provider(data_dir, system, user, cfg, alt, "cli_agent" if alt.get("type") == "cli_agent" else "model")
                if t2 is not None:
                    return t2, n2, "%s did not answer, so %s did." % (name or "The first AI", n2)
        return text, name, why
    return None, "", r.get("fallback_reason") or r.get("reason") or "No model available."


def interpret(data_dir, message, snapshot=None, history=None, lang="en", ask=None, context=None):
    """Return an intent dict. `ask(system, user)` may be injected (tests, alternative transports);
    it returns the raw model text. Never raises for model trouble: it degrades to the fallback."""
    data_dir = Path(data_dir)
    cfg = hfcore.settings(data_dir, hfcore.read_config())
    privacy = cfg.get("PRIVACY", "local-only")
    registry = capability_registry(data_dir)
    snapshot = snapshot or {}
    system, user = build_prompt(message, registry, _snapshot_for_prompt(snapshot, history), history, lang)
    note = ""
    provider = ""
    raw_text = None
    try:
        if ask is not None:
            raw_text, provider = ask(system, user), "injected"
        else:
            raw_text, provider, note = default_ask(data_dir, system, user, cfg, privacy)
    except Exception as e:
        raw_text, note = None, "Interpretation call failed: %s" % str(e)[:140]
    intent = None
    if raw_text:
        s, e = raw_text.find("{"), raw_text.rfind("}")
        if s >= 0 and e > s:
            try:
                intent = validate_intent(json.loads(raw_text[s:e + 1]), registry, message)
            except ValueError:
                intent = None
        if intent is None:
            note = note or "The model's answer was not usable; used the offline interpreter."
    if intent is not None:
        intent["source"] = "model"
        intent["provider"] = provider
        intent["interpreter_note"] = note
    else:
        intent = fallback_interpret(message, history=history, lang=lang, context=context)
        intent["source"] = "fallback"
        intent["provider"] = ""
        intent["interpreter_note"] = note or "No model configured for interpretation; used the offline interpreter."
    intent = _merge_entities(intent, message, context)
    return intent


def _merge_entities(intent, message, context):
    ent = {"url": "", "company": "", "role": "", "count": None}
    m = _URL_RE.search(message or "")
    if m:
        ent["url"] = m.group(0).rstrip(".,);]")
    for k in ("company", "role", "url"):
        v = str((context or {}).get(k) or "").strip()
        if v and not ent[k]:
            ent[k] = v
    ent["count"] = extract_count(message)
    for g in intent["goals"]:
        for k in ("company", "role", "url"):
            if g["params"].get(k) and not ent[k]:
                ent[k] = g["params"][k]
    intent["entities"] = ent
    return intent


# ---------------------------------------------------------------- offline path
def fallback_interpret(message, history=None, lang="en", context=None):
    plain = _plain(message)
    tokens = re.findall(r"[a-z0-9]+", plain)
    has = lambda c: _has(plain, tokens, c)  # noqa: E731
    count = extract_count(message)
    goals = []
    ordinal = extract_ordinal(message)
    has_ref_word = has("ref") or any(t in ("this", "that", "esta", "este", "ese", "esa", "it") for t in tokens)

    def add(gid, **params):
        p = {k: v for k, v in params.items() if v not in (None, False, "")}
        if not any(g["goal"] == gid for g in goals):
            goals.append({"goal": gid, "params": p})

    wants_apply = has("apply") or has("prepare")
    jobobj = has("job") or has("rank") or count is not None
    ref = has("ref")
    src = "previous_selection" if ref else ""

    ref_params = {"index": ordinal} if ordinal else ({"ref": "focus"} if has_ref_word else {})
    if has("skip") and (ordinal or has_ref_word):
        add("skip_item", **ref_params)
    elif has("show") and (ordinal or has_ref_word) and not has("find"):
        add("show_item", **ref_params)
    elif has("why") and has("ranking") and not has("interview") and not has("negative"):
        add("explain_ranking", **({"ref": "focus"} if has_ref_word else ref_params))
    elif has("continue") and has("other"):
        add("prepare_applications", source="previous_plan", remaining=True)
    if goals:
        return {"language": lang, "outcome": "", "goals": goals, "missing": [], "asks_to_submit": _submit_requested(message)}

    if (has("why") or has("negative")) and (has("interview") or has("negative") or has("rank")):
        add("diagnose_pipeline")
    elif has("interview") and has("practice"):
        add("practice_interview")
    elif has("interview") and not has("negative"):
        add("interview_prep")

    if has("continue") and (has("yesterday") or has("apply") or has("prepare")) and (wants_apply or has("yesterday")):
        add("prepare_applications", source="previous_plan")
    elif has("continue") and not has("attention"):
        add("resume_last")

    if has("attention") or (has("advance") and not wants_apply):
        add("attention_overview")
        if has("advance") or has("prepare"):
            add("prepare_applications", source="workspace", pending=True)

    if wants_apply and jobobj and not has("cv") or (wants_apply and has("rank")):
        add("prepare_applications", count=count, source=src or "workspace", remote=has("remote"), better_pay=has("pay"))
    elif (has("apply") or (has("form") and (_URL_RE.search(message) or has("prepare") or has("ref")))) and not has("cv"):
        add("prepare_applications", count=count, source=src or "workspace")

    if has("compare"):
        add("compare_opportunities", count=count, source=src, remote=has("remote"), better_pay=has("pay"))

    if has("find") and (has("job") or has("pay") or has("remote") or has("rank")) and not has("similar"):
        add("discover_jobs", count=count, remote=has("remote"), better_pay=has("pay"))

    if has("cv") and not any(g["goal"] == "prepare_applications" for g in goals):
        add("review_cv", role=(context or {}).get("role") or "", tailor=has("adapt") or has("apply") or has("prepare"))
    if has("case"):
        add("case_studies")
    if has("followup"):
        add("followup")
    if has("strategy") and not goals:
        add("strategy")
    if has("pipeline") and not any(g["goal"] in ("diagnose_pipeline",) for g in goals):
        add("pipeline_review")
    if has("similar"):
        add("similar_companies")
    if has("today") and not goals:
        add("check_today")
    if has("record") and not goals:
        add("record_update")
    # "Find jobs that fit me" describes the search. It is not a request to analyse one job, unless a link is given.
    describes = any(g["goal"] in ("discover_jobs", "prepare_applications", "compare_opportunities") for g in goals) and not _URL_RE.search(message)
    explicit = any(t.startswith(("analy", "analiz", "evalu", "assess")) for t in tokens)
    if has("analyze") and not (describes and not explicit) and not any(g["goal"] in ("diagnose_pipeline", "review_cv", "pipeline_review") for g in goals):
        add("analyze_job")
    return {"language": lang, "outcome": "", "goals": goals, "missing": [], "asks_to_submit": _submit_requested(message)}
