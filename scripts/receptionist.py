#!/usr/bin/env python3
"""Receptionist coordinator agent (Nora) for Hireframe.
Standard library only, Python 3.8+.

Receives natural-language requests, checks real workspace context and live
capabilities, decomposes work into parallel or dependent steps across existing
specialists (Scout, Milo, Iris, Echo, Piper) and the Agent Browser, routes each
step cost-effectively via router.py, and coordinates execution via TaskManager
and recipes.py. Never invents capabilities or bypasses human approval gates.
"""
import json
import os
import re
import tempfile
import threading
import time
import uuid
from datetime import datetime
from pathlib import Path

import automation
import browser_runtime
import context_engine
import hfcore
import llm
import profile_store
import recipes
import router
import task_store
import usage

RECEPTION_IDENTITY = {
    "id": "reception",
    "name": "Nora",
    "actor": "reception",
    "role": {
        "en": "Receptionist & task coordinator",
        "es": "Recepcionista y coordinadora de tareas",
    },
}

SPECIALIST_CAPABILITIES = {
    "scout": {
        "name": "Scout",
        "actor": "scout",
        "role": {"en": "Opportunity discovery & fit", "es": "Descubrimiento de ofertas y encaje"},
        "workflows": ["daily_scout", "analyze_job"],
        "recipes": ["discover_opportunities", "analyze_job", "evaluate_fit"],
        "tools": ["scout_feeds", "browser_inspect", "tracker"],
        "limitations": {
            "en": "Cannot submit applications or bypass logins/CAPTCHAs.",
            "es": "No puede enviar candidaturas ni saltarse inicios de sesión o CAPTCHAs.",
        },
    },
    "milo": {
        "name": "Milo",
        "actor": "craft",
        "role": {"en": "CV, portfolio & case studies", "es": "CV, portafolio y casos de estudio"},
        "workflows": ["prepare_application"],
        "recipes": ["prepare_application", "review_improve_cv", "select_case_studies"],
        "tools": ["cv_factcheck", "context_engine", "workspace_docs"],
        "limitations": {
            "en": "Every application draft pauses for explicit approval; never invents facts.",
            "es": "Cada borrador se detiene para aprobación explícita; nunca inventa hechos.",
        },
    },
    "iris": {
        "name": "Iris",
        "actor": "inbox",
        "role": {"en": "Workspace organisation, comms & proposals", "es": "Organización, comunicación y propuestas"},
        "workflows": [],
        "recipes": ["record_update_from_text"],
        "tools": ["proposals", "tracker_cli"],
        "limitations": {
            "en": "Cannot send emails or messages; proposes tracker updates for review.",
            "es": "No envía correos ni mensajes; propone cambios en el registro para revisar.",
        },
    },
    "echo": {
        "name": "Echo",
        "actor": "perspective",
        "role": {"en": "Reflection, alternatives & interview prep", "es": "Reflexión, alternativas y preparación de entrevistas"},
        "workflows": [],
        "recipes": ["prepare_interview_brief", "practice_interview", "debrief_interview", "reflect_search_strategy"],
        "tools": ["perspective", "context_engine"],
        "limitations": {
            "en": "Does not calculate pipeline metrics or auto-edit your CV.",
            "es": "No calcula métricas del embudo ni edita tu CV automáticamente.",
        },
    },
    "piper": {
        "name": "Piper",
        "actor": "review",
        "role": {"en": "Pipeline metrics, follow-ups & reviews", "es": "Métricas del embudo, seguimientos y repasos"},
        "workflows": [],
        "recipes": ["review_pipeline", "analyze_bottlenecks", "draft_followup"],
        "tools": ["funnel", "alerts", "today"],
        "limitations": {
            "en": "Follow-up messages are drafts only; you send them manually.",
            "es": "Los seguimientos son solo borradores; tú los envías manualmente.",
        },
    },
}

MAX_SESSIONS = 30
_CANCEL_EVENTS = {}
_CANCEL_LOCK = threading.Lock()
_URL_RE = re.compile(r"https?://[^\s<>\"']+", re.I)
_SUBMIT_INTENT_RE = re.compile(r"\b(env[ií]a|enviar|submit|send\s+application|apply\s+automatically|postular\s+autom[aá]ticamente)\b", re.I)


def _now():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def _sessions_path(data_dir):
    return Path(data_dir) / "reception-sessions.json"


def _atomic_write(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(data, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    fd, tmp = tempfile.mkstemp(prefix=".hf-rec-", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "wb") as f:
            f.write(raw)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _read_sessions_unlocked(path):
    if not path.exists():
        return {"version": 1, "plans": []}
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        if isinstance(data, dict) and isinstance(data.get("plans"), list):
            return {"version": 1, "plans": list(data["plans"])}
    except (OSError, ValueError):
        pass
    return {"version": 1, "plans": []}


def list_plans(data_dir, limit=20):
    p = _sessions_path(data_dir)
    with hfcore.locked_file(p):
        data = _read_sessions_unlocked(p)
    plans = sorted(data["plans"], key=lambda x: (x.get("updated_at") or x.get("created_at") or "", x.get("id") or ""), reverse=True)
    return plans[:limit]


def get_plan(data_dir, plan_id):
    for pl in list_plans(data_dir, limit=MAX_SESSIONS):
        if pl.get("id") == plan_id:
            return pl
    return None


def _save_plan(data_dir, plan):
    p = _sessions_path(data_dir)
    with hfcore.locked_file(p):
        data = _read_sessions_unlocked(p)
        plans = [x for x in data["plans"] if x.get("id") != plan.get("id")]
        plans.insert(0, plan)
        plans = plans[:MAX_SESSIONS]
        _atomic_write(p, {"version": 1, "plans": plans})
    return plan


def _mutate_plan(data_dir, plan_id, fn):
    p = _sessions_path(data_dir)
    with hfcore.locked_file(p):
        data = _read_sessions_unlocked(p)
        target = next((x for x in data["plans"] if x.get("id") == plan_id), None)
        if not target:
            return None
        fn(target)
        target["updated_at"] = _now()
        _atomic_write(p, data)
        return dict(target)


def get_live_capabilities(data_dir):
    data_dir = Path(data_dir)
    cfg = hfcore.settings(data_dir, hfcore.read_config())
    auto = automation.load_automation(data_dir)
    rt = browser_runtime.detect_runtime()
    return {
        "coordinator": RECEPTION_IDENTITY,
        "specialists": SPECIALIST_CAPABILITIES,
        "browser_runtime": rt,
        "browser_session": browser_runtime.BROWSER.status(data_dir),
        "privacy": cfg.get("PRIVACY", "local-only"),
        "automation_level": auto.get("level", 2),
        "paused": bool(auto.get("paused", False)),
        "permissions": auto.get("permissions") or {},
        "locked_actions": list(automation.LOCKED_APPROVAL_ACTIONS),
        "routing_summary": router.recommend_configuration(data_dir),
    }


def _workspace_snapshot(data_dir):
    data_dir = Path(data_dir)
    rows = hfcore.read_csv(data_dir / "tracker.csv")
    today_obj = {}
    tp = data_dir / "today.json"
    if tp.exists():
        try:
            today_obj = json.loads(tp.read_text(encoding="utf-8")) or {}
        except (OSError, ValueError):
            today_obj = {}
    props = hfcore.read_csv(data_dir / "proposals.csv")
    pending_props = sum(1 for r in props if (r.get("status") or "").strip().lower() == "pending")
    tasks_res = task_store.load_tasks(data_dir)
    return {
        "tracker_rows": rows,
        "tracker_count": len(rows),
        "today": today_obj,
        "top_count": len(today_obj.get("top") or []),
        "pending_proposals": pending_props,
        "attention_tasks": task_store.attention_count(tasks_res.get("tasks") or []),
        "profile_configured": profile_store.is_profile_configured(data_dir),
    }


def _match_company_role(text, rows, context):
    ctx = context or {}
    company = str(ctx.get("company") or "").strip()
    role = str(ctx.get("role") or "").strip()
    url = str(ctx.get("url") or "").strip()
    m_url = _URL_RE.search(text or "")
    if m_url:
        url = m_url.group(0).rstrip(".,);]")
    low = (text or "").lower()
    if not company:
        for r in rows:
            rc = (r.get("company") or "").strip()
            if rc and rc.lower() in low:
                company = rc
                if not role:
                    role = (r.get("role") or "").strip()
                if not url:
                    url = (r.get("url") or "").strip()
                break
    return {"company": company, "role": role, "url": url, "text": str(ctx.get("text") or "").strip()}


def _classify_clause(clause, target, caps):
    c = clause.strip()
    low = c.lower()
    rt = caps["browser_runtime"]
    perms = caps["permissions"]
    has_url = bool(target.get("url"))

    if any(k in low for k in ("hoy", "today", "nuevas ofertas", "new opportunities", "qué oportunidades", "what opportunities", "check today", "comprueba")):
        if any(k in low for k in ("busca", "search", "discover", "encuentra", "find", "remote", "remoto")):
            return ("discover_jobs", {"label": {"en": "Run job discovery (Scout)", "es": "Ejecutar búsqueda de ofertas (Scout)"}})
        return ("check_today", {"label": {"en": "Check today's shortlist & updates (Piper)", "es": "Revisar oportunidades y avisos de hoy (Piper)"}})

    if any(k in low for k in ("empresas similares", "similar companies", "parecidas")):
        return ("similar_companies", {"label": {"en": "Find similar companies in workspace (Scout)", "es": "Buscar empresas similares en el espacio (Scout)"}})

    if any(k in low for k in ("busca", "search", "discover", "find jobs", "encuentra trabajo", "trabajos de", "ofertas de")):
        return ("discover_jobs", {"label": {"en": "Discover matching opportunities (Scout)", "es": "Descubrir ofertas compatibles (Scout)"}})

    if any(k in low for k in ("formulario", "formularios", "form", "forms", "rellena", "fill")):
        return ("prepare_forms", {"label": {"en": "Prepare application forms (Browser + Milo)", "es": "Preparar formularios de candidatura (Navegador + Milo)"}})

    if any(k in low for k in ("prepara", "prepare", "candidatura", "application", "cover letter", "carta de presentación")):
        return ("prepare_application", {"label": {"en": "Prepare application draft (Milo)", "es": "Preparar borrador de candidatura (Milo)"}})

    if any(k in low for k in ("analiza", "analyze", "encaje", "fit", "evalúa", "evaluate", "revisa esta oferta", "check this job")):
        return ("analyze_job", {"label": {"en": "Analyze job & fit (Scout)", "es": "Analizar oferta y encaje (Scout)"}})

    if any(k in low for k in ("cv", "currículum", "curriculum", "resume", "revisa mi cv", "review my cv", "improve cv")):
        return ("review_cv", {"label": {"en": "Review & tailor CV (Milo)", "es": "Revisar y adaptar CV (Milo)"}})

    if any(k in low for k in ("portafolio", "portfolio", "casos de estudio", "case studies", "case study")):
        return ("case_studies", {"label": {"en": "Select portfolio case studies (Milo)", "es": "Seleccionar casos de estudio (Milo)"}})

    if any(k in low for k in ("entrevista", "interview", "prep brief", "practicar")):
        if any(k in low for k in ("practica", "practice", "simula")):
            return ("practice_interview", {"label": {"en": "Practice interview questions (Echo)", "es": "Practicar preguntas de entrevista (Echo)"}})
        return ("interview_prep", {"label": {"en": "Prepare interview brief (Echo)", "es": "Preparar guía de entrevista (Echo)"}})

    if any(k in low for k in ("cuello de botella", "bottleneck", "bottlenecks", "por qué no", "why no responses")):
        return ("bottlenecks", {"label": {"en": "Analyze pipeline bottlenecks (Piper)", "es": "Analizar cuellos de botella (Piper)"}})

    if any(k in low for k in ("embudo", "pipeline", "resumen semanal", "weekly review", "métricas", "metrics")):
        return ("pipeline_review", {"label": {"en": "Review pipeline metrics (Piper)", "es": "Revisar métricas del embudo (Piper)"}})

    if any(k in low for k in ("seguimiento", "follow up", "follow-up", "followup")):
        return ("followup", {"label": {"en": "Draft follow-up message (Piper)", "es": "Redactar mensaje de seguimiento (Piper)"}})

    if any(k in low for k in ("estrategia", "strategy", "consejo", "reflexión", "reflect")):
        return ("strategy", {"label": {"en": "Reflect on search strategy (Echo)", "es": "Reflexionar sobre estrategia (Echo)"}})

    if any(k in low for k in ("registra", "record", "actualiza", "update tracker", "nota")):
        return ("record_update", {"label": {"en": "Record update into proposals (Iris)", "es": "Registrar novedad como propuesta (Iris)"}})

    if has_url or any(k in low for k in ("abre", "open", "navega", "browse", "visita", "visit")):
        if has_url:
            return ("browse_url", {"label": {"en": "Open & inspect page in Agent Browser (Scout)", "es": "Abrir e inspeccionar página en Navegador (Scout)"}})
        if not rt.get("available"):
            return ("unavailable_browser", {"label": {"en": "Browser unavailable", "es": "Navegador no disponible"}})
    return (None, None)


def _route_info(task_name, privacy, auto_level, provider_id=None, data_dir=None):
    if task_name in ("deterministic_query", "browser_inspect", "receptionist_routing"):
        return {
            "execution_mode": "deterministic",
            "provider_name": "none",
            "model": "",
            "access_kind": "deterministic",
            "routing_reason": "Deterministic local execution",
            "fallback_reason": "",
        }
    if provider_id and provider_id != "auto":
        return {
            "execution_mode": "user_selected",
            "provider_name": str(provider_id),
            "model": "",
            "access_kind": "user_selected",
            "routing_reason": "Explicitly selected by user",
            "fallback_reason": "",
        }
    if int(auto_level or 2) <= 1:
        return {
            "execution_mode": "deterministic",
            "provider_name": "none",
            "model": "",
            "access_kind": "deterministic",
            "routing_reason": "Level 1 (Manual): deterministic rules only",
            "fallback_reason": "",
        }
    r = router.route_task(task_name, privacy=privacy, escalate=(int(auto_level or 2) >= 4), data_dir=data_dir)
    prov = r.get("provider") or {}
    return {
        "execution_mode": r.get("mode") or "deterministic",
        "provider_name": prov.get("name") or "none",
        "model": prov.get("model") or "",
        "access_kind": r.get("access_kind") or "deterministic",
        "routing_reason": r.get("reason") or "",
        "fallback_reason": r.get("fallback_reason") or "",
    }


def _build_steps(intents, target, message, caps, privacy, provider_id=None, data_dir=None):
    rt = caps["browser_runtime"]
    perms = caps["permissions"]
    lvl = caps["automation_level"]
    steps = []
    warnings = []
    seen = set()

    if _SUBMIT_INTENT_RE.search(message or ""):
        warnings.append(
            "Hireframe never submits applications or sends external messages automatically. "
            "This plan prepares drafts only and stops for your explicit approval."
        )

    def add_step(agent_id, kind, wf_or_rec, title_en, title_es, route_task_name, params=None, depends_on=None, status="pending", reason=""):
        p = dict(params or {})
        dedup_key = (kind, wf_or_rec, p.get("company", ""), p.get("role", ""), p.get("url", ""))
        if dedup_key in seen:
            return None
        seen.add(dedup_key)
        sid = "step-%d" % (len(steps) + 1)
        rinfo = _route_info(route_task_name, privacy, lvl, provider_id=provider_id, data_dir=data_dir)
        steps.append({
            "id": sid,
            "agent_id": agent_id,
            "agent_name": SPECIALIST_CAPABILITIES.get(agent_id, {}).get("name", agent_id.title()),
            "kind": kind,
            "workflow_or_recipe": wf_or_rec,
            "title": {"en": title_en, "es": title_es},
            "params": p,
            "depends_on": list(depends_on or []),
            "parallel_group": 1 if not depends_on else 2,
            "execution_mode": rinfo["execution_mode"],
            "provider_name": rinfo["provider_name"],
            "model": rinfo["model"],
            "access_kind": rinfo["access_kind"],
            "routing_reason": rinfo["routing_reason"],
            "fallback_reason": rinfo["fallback_reason"],
            "status": status,
            "reason": reason,
            "enabled": status != "unavailable",
            "task_id": "",
            "result": None,
            "error": "",
        })
        return sid

    browse_sid = None
    analyze_sid = None

    for intent, _meta in intents:
        if intent == "check_today":
            add_step("piper", "deterministic_query", "today_summary", "Check today's shortlist & pending items", "Revisar lista de hoy y pendientes", "deterministic_query")
        elif intent == "discover_jobs":
            add_step("scout", "task", "daily_scout", "Run job discovery & gate filtering", "Ejecutar búsqueda de ofertas y filtros", "daily_scout", params={"query": message[:160]})
        elif intent == "similar_companies":
            add_step("scout", "deterministic_query", "similar_companies", "Find similar companies in workspace", "Buscar empresas similares en el espacio", "deterministic_query", params=target)
        elif intent == "browse_url":
            if rt.get("available"):
                browse_sid = add_step("scout", "browser", "inspect", "Open & inspect URL in Agent Browser", "Abrir e inspeccionar URL en Navegador", "browser_inspect", params={"url": target.get("url")})
            else:
                warnings.append("Agent Browser runtime is not available: %s" % rt.get("reason", ""))
                add_step("scout", "unavailable", "browser_inspect", "Agent Browser unavailable", "Navegador de agente no disponible", "browser_inspect", status="unavailable", reason=rt.get("reason", ""))
        elif intent == "analyze_job":
            deps = []
            if target.get("url") and not target.get("text") and rt.get("available"):
                if not browse_sid:
                    browse_sid = add_step("scout", "browser", "inspect", "Inspect job posting in Agent Browser", "Inspeccionar oferta en Navegador", "browser_inspect", params={"url": target.get("url")})
                if browse_sid:
                    deps.append(browse_sid)
            analyze_sid = add_step("scout", "task", "analyze_job", "Analyze job requirements & fit", "Analizar requisitos y encaje de la oferta", "job_analysis", params=target, depends_on=deps)
        elif intent == "prepare_application":
            deps = [s for s in (analyze_sid or browse_sid,) if s]
            add_step("milo", "task", "prepare_application", "Prepare tailored application draft (pauses before Submit)", "Preparar borrador de candidatura (pausa antes de enviar)", "cv_adaptation", params=target, depends_on=deps)
        elif intent == "review_cv":
            add_step("milo", "recipe", "review_improve_cv", "Review & suggest CV improvements", "Revisar y sugerir mejoras del CV", "cv_adaptation", params={"role": target.get("role") or message[:120]})
        elif intent == "case_studies":
            add_step("milo", "recipe", "select_case_studies", "Select best portfolio case studies", "Seleccionar mejores casos de estudio", "cv_adaptation", params={"role": target.get("role") or message[:120]})
        elif intent == "prepare_forms":
            fill_perm = perms.get("fill_application_forms", "disabled")
            if not rt.get("available"):
                warnings.append("Agent Browser runtime is unavailable, so live web forms cannot be opened.")
                add_step("milo", "unavailable", "fill_forms", "Browser form preparation unavailable", "Preparación de formularios no disponible", "browser_inspect", status="unavailable", reason=rt.get("reason", ""))
            elif fill_perm == "disabled":
                warnings.append("Form filling ('fill_application_forms') is disabled in Automation settings. Preparing draft answers instead.")
                add_step("milo", "task", "prepare_application", "Prepare application draft & answers (form fill disabled)", "Preparar borrador y respuestas (relleno desactivado)", "cv_adaptation", params=target)
            else:
                add_step("milo", "browser", "inspect", "Inspect form fields in Agent Browser (stops before Submit)", "Inspeccionar campos del formulario (se detiene antes de enviar)", "browser_inspect", params={"url": target.get("url")})
        elif intent == "pipeline_review":
            add_step("piper", "recipe", "review_pipeline", "Review pipeline metrics & conversion", "Revisar métricas y conversión del embudo", "deterministic_query")
        elif intent == "bottlenecks":
            add_step("piper", "recipe", "analyze_bottlenecks", "Analyze pipeline bottlenecks", "Analizar cuellos de botella del embudo", "deterministic_query")
        elif intent == "followup":
            add_step("piper", "recipe", "draft_followup", "Draft follow-up message", "Redactar mensaje de seguimiento", "deterministic_query", params=target)
        elif intent == "interview_prep":
            add_step("echo", "recipe", "prepare_interview_brief", "Prepare interview brief", "Preparar guía de entrevista", "career_strategy", params=target)
        elif intent == "practice_interview":
            add_step("echo", "recipe", "practice_interview", "Generate interview practice questions", "Generar preguntas de práctica", "career_strategy", params=target)
        elif intent == "strategy":
            add_step("echo", "recipe", "reflect_search_strategy", "Reflect on search strategy", "Reflexionar sobre estrategia de búsqueda", "career_strategy", params={"question": message[:200]})
        elif intent == "record_update":
            add_step("iris", "recipe", "record_update_from_text", "Parse update & propose tracker change", "Interpretar novedad y proponer cambio", "job_analysis", params={"text": message[:1000]})

    # Assign parallel groups cleanly by wave
    for st in steps:
        st["parallel_group"] = 2 if st["depends_on"] else 1

    return steps, warnings


def _try_light_llm_intent(data_dir, message, cfg, privacy):
    """Optional cheap local/light model fallback only when deterministic parsing finds nothing."""
    r = router.route_task("job_classification", privacy=privacy, escalate=False)
    prov = r.get("provider")
    if r.get("mode") != "model" or not prov:
        return None
    prompt = (
        "Classify the user's job-search request into one or more of these intents: "
        "check_today, discover_jobs, analyze_job, prepare_application, review_cv, "
        "case_studies, pipeline_review, bottlenecks, followup, interview_prep, strategy, record_update.\n"
        'Return JSON only: {"intents": ["..."], "clarification": ""}\n'
        "Request: " + message[:400]
    )
    try:
        raw, u = llm.ask_with_usage(prompt, system="Return compact JSON only.", cfg=cfg, max_tokens=120, timeout=15, json_mode=True, provider_obj=prov)
        usage.record_execution(data_dir, {
            "task": "Reception intent classification",
            "workflow": "receptionist_routing",
            "provider_id": prov.get("id") or "",
            "provider_name": prov.get("name") or "",
            "integration_type": prov.get("type") or "local",
            "model": prov.get("model") or "",
            "status": "ok",
            "duration_ms": u.get("duration_ms") or 0,
            "input_tokens": u.get("input_tokens"),
            "output_tokens": u.get("output_tokens"),
            "cached_tokens": u.get("cached_tokens"),
            "usage_source": u.get("usage_source", "unavailable"),
            "summary": "Classified ambiguous reception request",
        })
        s, e = raw.find("{"), raw.rfind("}")
        if s >= 0 and e > s:
            obj = json.loads(raw[s:e + 1])
            return [x for x in (obj.get("intents") or []) if isinstance(x, str)]
    except Exception:
        return None
    return None


def plan_request(data_dir, message, context=None, lang=None, provider_id=None):
    """Analyze a natural-language request and produce an executable ReceptionPlan."""
    data_dir = Path(data_dir)
    msg = str(message or "").strip()
    cfg = hfcore.settings(data_dir, hfcore.read_config())
    use_lang = lang or cfg.get("LANG", "en")
    privacy = cfg.get("PRIVACY", "local-only")
    caps = get_live_capabilities(data_dir)
    snap = _workspace_snapshot(data_dir)
    target = _match_company_role(msg, snap["tracker_rows"], context)

    # Split compound clauses only if multiple clauses produce distinct intents
    clauses = [c.strip() for c in re.split(r"\s*(?:;|\by\b|\band\b|\bluego\b|\bthen\b)\s*", msg) if c.strip()]
    intents = []
    seen_int = set()
    for cl in (clauses if len(clauses) > 1 else [msg]):
        it, meta = _classify_clause(cl, target, caps)
        if it and it not in seen_int:
            seen_int.add(it)
            intents.append((it, meta))

    if not intents:
        it, meta = _classify_clause(msg, target, caps)
        if it:
            intents.append((it, meta))

    if not intents and caps["automation_level"] >= 2:
        llm_intents = _try_light_llm_intent(data_dir, msg, cfg, privacy)
        if llm_intents:
            for it in llm_intents[:3]:
                intents.append((it, {}))

    if not intents:
        clar = (
            "No he podido identificar una acción concreta. Puedes pedirme, por ejemplo: "
            "'Comprueba qué oportunidades nuevas hay hoy', 'Analiza esta oferta', "
            "'Prepara una candidatura para <empresa>', 'Revisa mi CV' o 'Revisa el embudo'."
            if use_lang == "es"
            else "I could not match a specific action yet. Try asking for: "
            "'Check what new opportunities are available today', 'Analyze this job', "
            "'Prepare an application for <company>', 'Review my CV', or 'Review my pipeline'."
        )
        plan = {
            "id": "rec-" + uuid.uuid4().hex[:10],
            "created_at": _now(),
            "updated_at": _now(),
            "lang": use_lang,
            "request": msg,
            "target": target,
            "status": "clarification_needed",
            "clarification_needed": True,
            "clarification_question": clar,
            "requires_plan_confirmation": False,
            "warnings": [],
            "steps": [],
            "consolidated_summary": clar,
            "decisions_needed": [],
        }
        return _save_plan(data_dir, plan)

    steps, warnings = _build_steps(intents, target, msg, caps, privacy, provider_id=provider_id, data_dir=data_dir)
    has_fill = any(s["kind"] == "browser" and s["workflow_or_recipe"] == "fill" for s in steps)
    requires_confirm = (len(steps) > 1) or has_fill or bool(warnings)
    plan = {
        "id": "rec-" + uuid.uuid4().hex[:10],
        "created_at": _now(),
        "updated_at": _now(),
        "lang": use_lang,
        "request": msg,
        "target": target,
        "status": "proposed" if requires_confirm else "ready",
        "clarification_needed": False,
        "clarification_question": "",
        "requires_plan_confirmation": requires_confirm,
        "warnings": warnings,
        "steps": steps,
        "consolidated_summary": "",
        "decisions_needed": [],
    }
    hfcore.log(data_dir, "reception", "plan created", "%s (%d steps)" % (msg[:120], len(steps)), "reception-sessions.json")
    return _save_plan(data_dir, plan)


def _run_deterministic_query(data_dir, kind, params):
    snap = _workspace_snapshot(data_dir)
    if kind == "today_summary":
        top = (snap["today"].get("top") or [])[:5]
        return {
            "ok": True,
            "top_count": len(top),
            "top": [{"company": x.get("company"), "role": x.get("role"), "score": x.get("score"), "url": x.get("url")} for x in top],
            "tracker_count": snap["tracker_count"],
            "pending_proposals": snap["pending_proposals"],
            "attention_tasks": snap["attention_tasks"],
            "summary": "Today shortlist: %d top role(s), %d tracked, %d pending proposals, %d tasks needing attention." % (
                len(top), snap["tracker_count"], snap["pending_proposals"], snap["attention_tasks"]
            ),
        }
    if kind == "similar_companies":
        rows = snap["tracker_rows"]
        target_co = (params.get("company") or "").strip().lower()
        target_role = (params.get("role") or "").strip().lower()
        matches = []
        for r in rows:
            co = (r.get("company") or "").strip()
            ro = (r.get("role") or "").strip()
            if not co or co.lower() == target_co:
                continue
            if target_role and any(w in ro.lower() for w in target_role.split() if len(w) > 3):
                matches.append({"company": co, "role": ro, "score": r.get("score"), "status": r.get("status")})
            elif not target_role:
                matches.append({"company": co, "role": ro, "score": r.get("score"), "status": r.get("status")})
        matches = matches[:8]
        return {
            "ok": True,
            "companies": matches,
            "summary": "Found %d related company record(s) in your tracker." % len(matches),
        }
    return {"ok": False, "error": "Unknown deterministic query: %s" % kind}


def _execute_single_step(data_dir, plan, step, has_dependents, cancel_ev):
    if cancel_ev.is_set():
        return {"status": "cancelled", "error": "Cancelled by user"}
    kind = step["kind"]
    wf = step["workflow_or_recipe"]
    params = dict(step.get("params") or {})

    # Pull extracted text from upstream browser step if available
    if step.get("depends_on"):
        for dep_id in step["depends_on"]:
            dep_step = next((s for s in plan.get("steps", []) if s["id"] == dep_id), None)
            if dep_step and isinstance(dep_step.get("result"), dict):
                insp = dep_step["result"].get("inspection") or dep_step["result"]
                if insp.get("text_excerpt") and not params.get("text"):
                    params["text"] = insp["text_excerpt"][:4000]
                if insp.get("title") and not params.get("role"):
                    params["role"] = insp["title"][:120]

    if kind == "unavailable":
        return {"status": "error", "error": step.get("reason") or "Capability unavailable"}

    if kind == "deterministic_query":
        res = _run_deterministic_query(data_dir, wf, params)
        usage.record_execution(data_dir, {
            "task": "Reception: %s" % wf,
            "workflow": "receptionist_routing",
            "provider_name": "none",
            "integration_type": "none",
            "status": "ok" if res.get("ok") else "error",
            "usage_source": "none",
            "summary": res.get("summary") or wf,
        })
        return {"status": "completed" if res.get("ok") else "error", "result": res, "error": res.get("error", "")}

    if kind == "browser":
        url = params.get("url")
        if url:
            browser_runtime.BROWSER.start(data_dir, headless=False, url=url, agent_id=step["agent_id"])
        else:
            st = browser_runtime.BROWSER.status(data_dir)
            if not st.get("active"):
                return {"status": "error", "error": "No active browser session or URL provided."}
        out = browser_runtime.BROWSER.inspect(data_dir, actor=step["agent_id"])
        sess = out.get("session") or {}
        if sess.get("status") == "waiting_user":
            return {"status": "waiting_user", "result": out, "error": sess.get("attention_reason") or "User attention required in browser."}
        return {"status": "completed", "result": out}

    if kind == "recipe":
        res = recipes.run_recipe(data_dir, wf, params=params)
        if not res.get("ok"):
            return {"status": "error", "error": res.get("error") or "Recipe failed."}
        return {"status": "completed", "result": res}

    if kind == "task":
        try:
            task = automation.TASKS.start_task(data_dir, wf, params=params, trigger_source="user", parent_task_id=plan["id"])
        except RuntimeError as e:
            return {"status": "error", "error": str(e)}
        tid = task["id"]
        if not has_dependents:
            # Poll briefly (up to 4s) in case task finishes fast (e.g., deterministic/mocked)
            deadline = time.monotonic() + 4.0
            cur = task
            while time.monotonic() < deadline and not cancel_ev.is_set():
                cur = task_store.get_task(data_dir, tid) or cur
                if cur.get("status") not in task_store.ACTIVE_STATUSES:
                    break
                time.sleep(0.2)
            st = cur.get("status")
            if st == "paused_for_approval":
                return {"status": "waiting_approval", "task_id": tid, "result": cur.get("result")}
            if st in ("error", "fact_check_failed", "cancelled", "interrupted"):
                return {"status": st, "task_id": tid, "result": cur.get("result"), "error": cur.get("error") or cur.get("summary") or st}
            if st == "completed":
                return {"status": "completed", "task_id": tid, "result": cur.get("result")}
            return {"status": "running", "task_id": tid, "result": {"message": "Task running in background."}}

        # Has downstream dependents: wait up to 30s
        deadline = time.monotonic() + 30.0
        cur = task
        while time.monotonic() < deadline and not cancel_ev.is_set():
            cur = task_store.get_task(data_dir, tid) or cur
            if cur.get("status") not in task_store.ACTIVE_STATUSES:
                break
            time.sleep(0.25)
        st = cur.get("status")
        if st == "completed":
            return {"status": "completed", "task_id": tid, "result": cur.get("result")}
        if st == "paused_for_approval":
            return {"status": "waiting_approval", "task_id": tid, "result": cur.get("result")}
        return {"status": "error" if st != "cancelled" else "cancelled", "task_id": tid, "error": cur.get("error") or "Task did not finish in time."}

    return {"status": "error", "error": "Unsupported step kind: %s" % kind}


def _consolidate_plan(plan):
    decisions = []
    parts = []
    any_running = False
    any_error = False
    any_cancelled = False
    for st in plan.get("steps") or []:
        if not st.get("enabled", True):
            continue
        sst = st.get("status")
        if sst == "running":
            any_running = True
        elif sst in ("error", "fact_check_failed", "interrupted"):
            any_error = True
        elif sst == "cancelled":
            any_cancelled = True
        elif sst == "waiting_approval":
            decisions.append({
                "step_id": st["id"],
                "task_id": st.get("task_id") or "",
                "agent_id": st["agent_id"],
                "type": "approval",
                "message": "Review and approve draft before manual submission.",
            })
        elif sst == "waiting_user":
            decisions.append({
                "step_id": st["id"],
                "agent_id": st["agent_id"],
                "type": "browser_attention",
                "message": st.get("error") or "Complete manual step in Agent Browser.",
            })
        res = st.get("result") or {}
        if isinstance(res, dict) and res.get("summary"):
            parts.append("%s: %s" % (st["agent_name"], res["summary"]))
        elif st.get("error"):
            parts.append("%s: %s" % (st["agent_name"], st["error"]))
        elif sst == "completed":
            parts.append("%s: completed" % st["agent_name"])
        elif sst == "running":
            parts.append("%s: running in background" % st["agent_name"])

    if any_cancelled:
        plan["status"] = "cancelled"
    elif decisions:
        plan["status"] = "waiting_user"
    elif any_running:
        plan["status"] = "running"
    elif any_error:
        plan["status"] = "partial_error"
    else:
        plan["status"] = "completed"
    plan["decisions_needed"] = decisions
    plan["consolidated_summary"] = " | ".join(parts) if parts else "Plan finished."
    return plan


def _run_plan_worker(data_dir, plan_id, cancel_ev):
    try:
        plan = get_plan(data_dir, plan_id)
        if not plan:
            return
        all_deps = set()
        for s in plan.get("steps") or []:
            for d in s.get("depends_on") or []:
                all_deps.add(d)

        while not cancel_ev.is_set():
            plan = get_plan(data_dir, plan_id)
            if not plan:
                return
            steps = plan.get("steps") or []
            done_ids = {s["id"] for s in steps if s.get("status") in ("completed", "waiting_approval")}
            ready = [
                s for s in steps
                if s.get("enabled", True)
                and s.get("status") == "pending"
                and all(d in done_ids for d in (s.get("depends_on") or []))
            ]
            if not ready:
                break

            # Mark ready steps as running
            ready_ids = {s["id"] for s in ready}
            def _mark_run(pl):
                for s in pl["steps"]:
                    if s["id"] in ready_ids:
                        s["status"] = "running"
            plan = _mutate_plan(data_dir, plan_id, _mark_run)

            outcomes = {}
            out_lock = threading.Lock()

            def _worker(step_obj):
                out = _execute_single_step(data_dir, plan, step_obj, step_obj["id"] in all_deps, cancel_ev)
                with out_lock:
                    outcomes[step_obj["id"]] = out

            if len(ready) == 1:
                _worker(ready[0])
            else:
                threads = [threading.Thread(target=_worker, args=(s,), daemon=True) for s in ready]
                for th in threads:
                    th.start()
                for th in threads:
                    th.join()

            def _apply_outcomes(pl):
                for s in pl["steps"]:
                    if s["id"] in outcomes:
                        o = outcomes[s["id"]]
                        s["status"] = o.get("status") or "completed"
                        if o.get("task_id"):
                            s["task_id"] = o["task_id"]
                        if "result" in o:
                            s["result"] = o["result"]
                        if o.get("error"):
                            s["error"] = o["error"]
            _mutate_plan(data_dir, plan_id, _apply_outcomes)

        def _finalize(pl):
            if cancel_ev.is_set():
                for s in pl["steps"]:
                    if s.get("status") in ("pending", "running"):
                        s["status"] = "cancelled"
            _consolidate_plan(pl)
        final = _mutate_plan(data_dir, plan_id, _finalize)
        if final:
            hfcore.log(data_dir, "reception", "plan finished", "%s: %s" % (plan_id, final.get("status")), "reception-sessions.json")
    except Exception as e:
        def _err(pl):
            pl["status"] = "error"
            pl["consolidated_summary"] = str(e)[:240]
        _mutate_plan(data_dir, plan_id, _err)


def execute_plan(data_dir, plan_id, enabled_step_ids=None, sync=False):
    data_dir = Path(data_dir)
    auto = automation.load_automation(data_dir)
    if auto.get("paused"):
        raise RuntimeError("All agents are currently paused. Resume agents in Automation settings first.")
    plan = get_plan(data_dir, plan_id)
    if not plan:
        raise LookupError("Reception plan not found: %s" % plan_id)

    cancel_ev = threading.Event()
    with _CANCEL_LOCK:
        _CANCEL_EVENTS[plan_id] = cancel_ev

    enabled_set = set(enabled_step_ids) if isinstance(enabled_step_ids, list) else None

    def _prep(pl):
        pl["status"] = "running"
        for s in pl["steps"]:
            if s.get("status") == "unavailable":
                s["enabled"] = False
                continue
            if enabled_set is not None:
                s["enabled"] = s["id"] in enabled_set
            if not s.get("enabled", True):
                s["status"] = "skipped"

    _mutate_plan(data_dir, plan_id, _prep)
    if sync:
        _run_plan_worker(data_dir, plan_id, cancel_ev)
        return get_plan(data_dir, plan_id)
    t = threading.Thread(target=_run_plan_worker, args=(data_dir, plan_id, cancel_ev), daemon=True)
    t.start()
    return get_plan(data_dir, plan_id)


def cancel_plan(data_dir, plan_id):
    data_dir = Path(data_dir)
    with _CANCEL_LOCK:
        ev = _CANCEL_EVENTS.get(plan_id)
        if ev:
            ev.set()
    plan = get_plan(data_dir, plan_id)
    if not plan:
        return None
    for s in plan.get("steps") or []:
        if s.get("task_id"):
            try:
                automation.TASKS.cancel_task(s["task_id"], data_dir=data_dir)
            except Exception:
                pass
    try:
        bst = browser_runtime.BROWSER.status(data_dir)
        if bst.get("active"):
            browser_runtime.BROWSER.pause(data_dir)
    except Exception:
        pass

    def _cancel(pl):
        for s in pl["steps"]:
            if s.get("status") in ("pending", "running"):
                s["status"] = "cancelled"
        _consolidate_plan(pl)
        pl["status"] = "cancelled"

    out = _mutate_plan(data_dir, plan_id, _cancel)
    hfcore.log(data_dir, "reception", "plan cancelled", plan_id, "reception-sessions.json")
    return out
