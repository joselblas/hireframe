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
import nora_interpreter
import nora_workflows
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
TASK_WAIT_SEC = 900.0
_FOLLOWUP_GOALS = ("show_item", "skip_item", "explain_ranking")
_NEW_GOALS = ("prepare_applications", "compare_opportunities", "diagnose_pipeline", "attention_overview", "resume_last") + _FOLLOWUP_GOALS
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


_NOT_A_NAME = {"remote", "remoto", "jobs", "job", "work", "apply", "career", "careers", "design", "product", "data", "next", "open", "match", "best", "fit"}


def _named_row(text, rows):
    """The tracker row a message is about. Whole words only: "Ro" is a company, but it is not in "Product"."""
    text, best, rank = text or "", None, None
    low = text.lower()
    for r in rows:
        co = (r.get("company") or "").strip()
        if not co or co.lower() not in low:
            continue
        exact = re.search(r"(?<!\w)%s(?!\w)" % re.escape(co), text)
        loose = len(co) > 3 and co.lower() not in _NOT_A_NAME and re.search(r"(?<!\w)%s(?!\w)" % re.escape(co.lower()), low)
        if not (exact or loose):
            continue
        ro = (r.get("role") or "").strip().lower()
        k = (len(ro) if ro and ro in low else 0, len(co))
        if rank is None or k > rank:
            best, rank = r, k
    return best


def _match_company_role(text, rows, context):
    ctx = context or {}
    company = str(ctx.get("company") or "").strip()
    role = str(ctx.get("role") or "").strip()
    url = str(ctx.get("url") or "").strip()
    m_url = _URL_RE.search(text or "")
    if m_url:
        url = m_url.group(0).rstrip(".,);]")
    if not company:
        r = _named_row(text, rows)
        if r:
            company = (r.get("company") or "").strip()
            role = role or (r.get("role") or "").strip()
            url = url or (r.get("url") or "").strip()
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


def _build_steps(intents, target, message, caps, privacy, provider_id=None, data_dir=None, ctx=None):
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

    def add_step(agent_id, kind, wf_or_rec, title_en, title_es, route_task_name, params=None, depends_on=None, status="pending", reason="", soft_depends_on=None):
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
            "agent_name": "Nora" if agent_id == "reception" else SPECIALIST_CAPABILITIES.get(agent_id, {}).get("name", agent_id.title()),
            "kind": kind,
            "workflow_or_recipe": wf_or_rec,
            "title": {"en": title_en, "es": title_es},
            "params": p,
            "depends_on": list(depends_on or []),
            "soft_depends_on": list(soft_depends_on or []),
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

    ctx = ctx or {}
    discover_sid = None
    registry = ctx.get("registry") or {}

    def _unavailable(agent, gid, title_en, title_es, reason):
        warnings.append("%s: %s" % (title_en, reason))
        return add_step(agent, "unavailable", gid, title_en, title_es, "deterministic_query", status="unavailable", reason=reason)

    for intent, _meta in intents:
        gp = dict((_meta or {}).get("params") or {}) if isinstance(_meta, dict) and "params" in _meta else {}
        if intent not in _NEW_GOALS and not (intent == "discover_jobs" and ctx.get("new_planner")):
            continue
        cap = registry.get(intent)
        if cap is not None and not cap.get("available"):
            _unavailable(cap.get("agent") or "scout", intent, "%s unavailable" % intent.replace("_", " ").capitalize(),
                         "%s no disponible" % intent.replace("_", " ").capitalize(), cap.get("reason") or "Capability unavailable")
            continue
        if intent == "discover_jobs":
            discover_sid = add_step("scout", "task", "daily_scout", "Search your sources for new matching opportunities", "Buscar en tus fuentes ofertas nuevas que encajen",
                                    "daily_scout", params={"query": message[:160], "remote": bool(gp.get("remote")), "better_pay": bool(gp.get("better_pay"))})
            if gp.get("remote") or gp.get("better_pay"):
                warnings.append("Discovery runs your configured sources and your own gates. Remote / pay preferences narrow the ranking afterwards; they never relax your requirements.")
            continue
        if intent == "prepare_applications":
            pp = {k: gp[k] for k in ("count", "remote", "better_pay", "source", "pending", "pick", "url", "company", "role") if gp.get(k)}
            if not pp.get("url") and target.get("url"):
                pp["url"] = target["url"]
            if gp.get("source") in ("previous_plan", "previous_selection"):
                prev = ctx.get("previous_selection") or []
                if prev:
                    pp["previous_selection"] = prev
                else:
                    pp["source"] = "workspace"
                    warnings.append("No earlier application batch found; selecting from your tracker instead.")
            deps = [discover_sid] if discover_sid else []
            s_rank = add_step("scout", "workflow", "rank_opportunities", "Rank the real opportunities in your tracker against your requirements",
                              "Ordenar las ofertas reales de tu registro según tus requisitos", "deterministic_query", params=pp, depends_on=deps)
            s_ver = add_step("scout", "workflow", "verify_details", "Verify the postings are still open and note what they leave unclear",
                             "Verificar que las ofertas siguen abiertas y anotar lo que no queda claro", "deterministic_query", depends_on=[s_rank])
            s_cv = add_step("milo", "workflow", "generate_cvs", "Build a fact-checked CV for each selected role", "Preparar un CV verificado para cada oferta elegida",
                            "cv_adaptation", depends_on=[s_ver])
            degraded = (registry.get("prepare_applications") or {}).get("degraded") or []
            if rt.get("available") and perms.get("fill_application_forms", "disabled") != "disabled":
                s_form = add_step("milo", "workflow", "prepare_forms", "Open the application pages and fill only what your profile answers exactly (stops before Submit)",
                                  "Abrir las candidaturas y rellenar solo lo que tu perfil responde exactamente (se detiene antes de enviar)", "browser_inspect", depends_on=[s_cv])
            else:
                s_form = add_step("milo", "unavailable", "prepare_forms", "Fill application forms in the Agent Browser", "Rellenar formularios en el Navegador",
                                  "browser_inspect", status="unavailable", reason="; ".join(degraded) or "Agent Browser not available")
                for d in degraded:
                    warnings.append(d)
            s_rec = add_step("iris", "workflow", "record_state", "Record the real preparation state in your tracker and review queue",
                             "Registrar el estado real de preparación en tu registro y cola de revisión", "deterministic_query", depends_on=[s_cv], soft_depends_on=[s_form] if s_form else [])
            add_step("reception", "workflow", "present_review", "Present each application with its evidence and open questions",
                     "Presentar cada candidatura con su evidencia y dudas pendientes", "deterministic_query", params={"requested": gp.get("count") or 0}, depends_on=[s_rec])
            continue
        if intent == "compare_opportunities":
            pp = {k: gp[k] for k in ("count", "remote", "better_pay") if gp.get(k)}
            pp.setdefault("count", 5)
            pp["compare"] = True
            if gp.get("source") in ("previous_plan", "previous_selection") and ctx.get("previous_selection"):
                pp["source"] = gp["source"]
                pp["previous_selection"] = ctx["previous_selection"]
            s_rank = add_step("scout", "workflow", "rank_opportunities", "Select the opportunities to compare from your tracker", "Elegir las ofertas a comparar de tu registro",
                              "deterministic_query", params=pp, depends_on=[discover_sid] if discover_sid else [])
            add_step("scout", "workflow", "compare", "Compare them side by side (score, place, pay, gaps, unknowns)", "Compararlas (puntuación, lugar, sueldo, carencias, incógnitas)",
                     "deterministic_query", depends_on=[s_rank])
            continue
        if intent in _FOLLOWUP_GOALS:
            wf = {"show_item": "session_show", "skip_item": "session_skip", "explain_ranking": "session_explain"}[intent]
            ti = {"show_item": ("Show the details of that item", "Mostrar los detalles de ese elemento"),
                  "skip_item": ("Leave that item out of this batch", "Dejar ese elemento fuera de este lote"),
                  "explain_ranking": ("Explain its ranking from the stored result", "Explicar su posición a partir del resultado guardado")}[intent]
            add_step("reception", "workflow", wf, ti[0], ti[1], "deterministic_query",
                     params={k: gp[k] for k in ("source_plan_id", "company", "role") if gp.get(k)})
            continue
        if intent == "diagnose_pipeline":
            add_step("piper", "recipe", "analyze_bottlenecks", "Find where applications stall in your funnel", "Encontrar dónde se atascan tus candidaturas", "deterministic_query")
            add_step("echo", "recipe", "reflect_search_strategy", "Reflect on what to change in the search", "Reflexionar sobre qué cambiar en la búsqueda", "career_strategy",
                     params={"question": message[:200]})
            continue
        if intent == "attention_overview":
            add_step("piper", "workflow", "attention_overview", "Collect everything waiting on you today", "Reunir todo lo que espera tu atención hoy", "deterministic_query")
            continue
        if intent == "resume_last":
            add_step("piper", "workflow", "attention_overview", "Collect what is still open from your earlier requests", "Reunir lo que sigue abierto de tus peticiones anteriores", "deterministic_query")
            continue

    for intent, _meta in intents:
        if intent in _NEW_GOALS or (intent == "discover_jobs" and ctx.get("new_planner")):
            continue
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
            add_step("piper", "recipe", "draft_followup", "Draft follow-up message", "Redactar mensaje de seguimiento", "deterministic_query", params={"opportunity": target})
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


_ES_MARKERS = {"el", "la", "las", "los", "de", "del", "que", "qué", "mis", "mi", "para", "por", "una", "un", "con", "y", "las", "tres", "dos", "cuatro", "cinco",
               "busca", "prepara", "revisa", "analiza", "ofertas", "candidaturas", "mejores", "estoy", "tengo", "puedas", "avanza", "continúa", "continua", "ayer", "hoy"}


def detect_lang(message, default="en"):
    """Language of the request itself, so a Spanish request gets a Spanish answer even in an English UI."""
    low = str(message or "").lower()
    words = set(re.findall(r"[a-záéíóúñü]+", low))
    es = len(words & _ES_MARKERS) + (2 if re.search(r"[¿¡ñáéíóú]", low) else 0)
    en = len(words & {"the", "my", "and", "to", "for", "me", "i", "am", "why", "not", "find", "apply", "prepare", "best", "top", "jobs", "where", "we", "left", "off", "that", "this", "of", "in"})
    if es >= 2 and es > en:
        return "es"
    if en >= 2 and en > es:
        return "en"
    return default if default in ("en", "es") else "en"


def _recent_plans(data_dir, limit=5):
    return list_plans(data_dir, limit=limit)


def _session_plan(history, context=None):
    """The plan this conversation is about: the one the UI says we are refining, else the latest with a batch."""
    pid = str((context or {}).get("parent_plan_id") or "")
    if pid:
        for p in history:
            if p.get("id") == pid and p.get("selection"):
                return p
    for p in history:
        if p.get("selection"):
            return p
    return None


def _previous_selection(history, context=None):
    p = _session_plan(history, context)
    if not p:
        return []
    skipped = (p.get("session") or {}).get("skipped") or []
    return [x for x in nora_workflows.previous_items_from_plan(p)
            if not any(nora_workflows._same(x, k) for k in skipped)]


def _resolve_followups(goals, history, context, lang):
    """Bind 'the second one', 'that company', 'this one' to the real entity of the ongoing conversation.
    Returns (goals, question). A reference that cannot be bound is asked about, never guessed."""
    src = _session_plan(history, context)
    if not src:
        return goals, ("There is no earlier result to refer to yet. Ask me to prepare applications or compare opportunities first."
                       if lang != "es" else "Todavía no hay un resultado anterior al que referirse. Pídeme antes preparar candidaturas o comparar ofertas.")
    ranked = nora_workflows.ranked_items(src)
    focus = (src.get("session") or {}).get("focus")
    out = []
    for g, p in goals:
        if g not in _FOLLOWUP_GOALS:
            out.append((g, p))
            continue
        idx = p.get("index")
        item = None
        if idx:
            item = ranked[idx - 1] if 0 < idx <= len(ranked) else (ranked[-1] if idx == -1 and ranked else None)
            if item is None:
                return goals, ("There are only %d in this batch." % len(ranked) if lang != "es" else "Solo hay %d en este lote." % len(ranked))
        elif focus:
            item = next((x for x in ranked if nora_workflows._same(x, focus)), None)
        if item is None and g == "explain_ranking" and ranked:
            item = ranked[0]
        if item is None:
            names = "; ".join("%d. %s, %s" % (i + 1, x["company"], x["role"]) for i, x in enumerate(ranked))
            return goals, (("Which one do you mean? %s" if lang != "es" else "¿A cuál te refieres? %s") % names)
        q = dict(p)
        q.update({"source_plan_id": src["id"], "company": item["company"], "role": item["role"]})
        out.append((g, q))
    return out, ""


def _unfinished(history):
    for p in history:
        if p.get("status") in ("partial_error", "waiting_user", "cancelled", "error", "blocked", "interrupted") and (p.get("intent") or {}).get("goals"):
            return p
    return None


_GOAL_ORDER = {"discover_jobs": 0, "analyze_job": 1}

_UNDERSTAND = {
    "prepare_applications": ("prepare applications for %(what)s, stopping before Submit", "preparar las candidaturas de %(what)s, deteniéndome antes de enviar"),
    "discover_jobs": ("search your sources for new opportunities%(crit)s", "buscar ofertas nuevas en tus fuentes%(crit)s"),
    "compare_opportunities": ("compare %(what)s side by side", "comparar %(what)s lado a lado"),
    "diagnose_pipeline": ("work out why the search is not producing interviews", "averiguar por qué la búsqueda no está dando entrevistas"),
    "show_item": ("show you that item from the earlier result", "mostrarte ese elemento del resultado anterior"),
    "skip_item": ("leave that one out of this batch", "dejar ese fuera de este lote"),
    "explain_ranking": ("explain why it ranked where it did", "explicar por qué quedó en esa posición"),
    "attention_overview": ("collect everything that needs your attention", "reunir todo lo que necesita tu atención"),
    "resume_last": ("pick up what is still open from your earlier requests", "retomar lo que sigue abierto de tus peticiones anteriores"),
    "review_cv": ("review and adapt your CV", "revisar y adaptar tu CV"),
    "check_today": ("check today's shortlist", "revisar la lista de hoy"),
    "analyze_job": ("analyse the job and your fit", "analizar la oferta y tu encaje"),
    "prepare_application": ("prepare an application draft for that job", "preparar un borrador de candidatura para esa oferta"),
    "interview_prep": ("prepare an interview brief", "preparar una guía de entrevista"),
    "practice_interview": ("practise interview questions", "practicar preguntas de entrevista"),
    "pipeline_review": ("review your pipeline", "revisar tu embudo"),
    "bottlenecks": ("find the bottlenecks in your funnel", "encontrar los cuellos de botella de tu embudo"),
    "followup": ("draft a follow-up message", "redactar un mensaje de seguimiento"),
    "strategy": ("reflect on your search strategy", "reflexionar sobre tu estrategia de búsqueda"),
    "case_studies": ("pick the best portfolio case studies", "elegir los mejores casos de estudio"),
    "record_update": ("turn your note into a proposed tracker change", "convertir tu nota en un cambio propuesto del registro"),
    "browse_url": ("open and inspect that page", "abrir e inspeccionar esa página"),
    "similar_companies": ("find similar companies in your workspace", "buscar empresas similares en tu espacio"),
}


def _understanding(goals, lang, model_outcome=""):
    if model_outcome:
        return model_outcome
    parts = []
    for gid, params in goals:
        t = _UNDERSTAND.get(gid)
        if not t:
            continue
        n = params.get("count")
        if lang == "es":
            what = ("las %d mejores ofertas de tu registro" % n) if n else "las mejores ofertas de tu registro"
            crit = " (" + ", ".join(x for x in ("solo remotas" if params.get("remote") else "", "mejor pagadas" if params.get("better_pay") else "") if x) + ")" if (params.get("remote") or params.get("better_pay")) else ""
        else:
            what = ("the %d strongest opportunities in your tracker" % n) if n else "the strongest opportunities in your tracker"
            crit = " (" + ", ".join(x for x in ("remote only" if params.get("remote") else "", "better paid" if params.get("better_pay") else "") if x) + ")" if (params.get("remote") or params.get("better_pay")) else ""
        parts.append(t[1 if lang == "es" else 0] % {"what": what, "crit": crit})
    if not parts:
        return ""
    return ("Entiendo que quieres: " if lang == "es" else "I understand you want me to: ") + ("; luego " if lang == "es" else "; then ").join(parts) + "."


def _capability_question(registry, lang):
    avail = [c for c in registry.values() if c["available"]]
    names = {
        "en": {"prepare_applications": "prepare applications for your best matches", "discover_jobs": "search for new jobs", "compare_opportunities": "compare opportunities",
               "diagnose_pipeline": "work out why interviews are not coming", "review_cv": "review or adapt your CV", "attention_overview": "list what needs your attention",
               "analyze_job": "analyse a specific job", "interview_prep": "prepare an interview"},
        "es": {"prepare_applications": "preparar candidaturas de tus mejores ofertas", "discover_jobs": "buscar ofertas nuevas", "compare_opportunities": "comparar ofertas",
               "diagnose_pipeline": "averiguar por qué no llegan entrevistas", "review_cv": "revisar o adaptar tu CV", "attention_overview": "listar lo que necesita tu atención",
               "analyze_job": "analizar una oferta concreta", "interview_prep": "preparar una entrevista"},
    }[lang]
    opts = [names[c["id"]] for c in avail if c["id"] in names][:6]
    if lang == "es":
        return "No tengo claro qué resultado buscas. Dime el objetivo con tus palabras (por ejemplo: %s)." % "; ".join(opts)
    return "I am not sure which outcome you want. Tell me the goal in your own words (for example: %s)." % "; ".join(opts)


_NEEDS_JOB = ("analyze_job", "interview_prep", "practice_interview", "followup")


def _missing_questions(goals, target, intent, lang):
    qs = []
    have_job = bool(target.get("company") or target.get("role") or target.get("url") or target.get("text"))
    for gid, params in goals:
        if gid in _NEEDS_JOB and not have_job:
            qs.append(("Which job? Paste the link or text, or name a company from your tracker." if lang != "es"
                       else "¿Qué oferta? Pega el enlace o el texto, o nombra una empresa de tu registro."))
        if gid == "review_cv" and params.get("tailor") and not have_job:
            qs.append(("Which position should I adapt your CV to? Paste the link or text, or name a company from your tracker." if lang != "es"
                       else "¿A qué puesto adapto tu CV? Pega el enlace o el texto, o nombra una empresa de tu registro."))
    for m in intent.get("missing") or []:
        qs.append(m["question"])
    seen, out = set(), []
    for q in qs:
        if q not in seen:
            seen.add(q)
            out.append(q)
    return out


def plan_request(data_dir, message, context=None, lang=None, provider_id=None, ask=None):
    """Interpret a natural-language request and produce an executable plan.

    The meaning comes from nora_interpreter (a configured model through the Smart Router, or the
    offline concept interpreter). This function validates it, resolves references to earlier
    work, checks the live capabilities, and builds the steps. Nothing here runs the steps."""
    data_dir = Path(data_dir)
    msg = str(message or "").strip()
    cfg = hfcore.settings(data_dir, hfcore.read_config())
    use_lang = detect_lang(msg, lang or cfg.get("LANG", "en"))
    privacy = cfg.get("PRIVACY", "local-only")

    history = _recent_plans(data_dir, limit=5)
    now = datetime.now()
    for p in history:  # the same request sent twice (double click, reload) is one plan
        if str(p.get("request") or "").strip().lower() == msg.lower() and not (context or {}).get("force_new"):
            try:
                age = (now - datetime.strptime(p.get("created_at"), "%Y-%m-%d %H:%M:%S")).total_seconds()
            except (TypeError, ValueError):
                age = 1e9
            if p.get("status") in ("running", "proposed", "ready", "waiting_user", "clarification_needed") and age < 120:
                return p

    caps = get_live_capabilities(data_dir)
    snap = _workspace_snapshot(data_dir)
    target = _match_company_role(msg, snap["tracker_rows"], context)
    pick = (context or {}).get("pick") if isinstance((context or {}).get("pick"), dict) else None
    if pick:  # a button on a job card already says exactly what is wanted
        target = {"company": "", "role": "", "url": "", "text": ""}
        intent = {"source": "card", "provider": "", "goals": [{"goal": "prepare_applications", "params": {"pick": {k: str(pick.get(k) or "")[:400] for k in ("company", "role", "url")}}}]}
    else:
        intent = nora_interpreter.interpret(data_dir, msg, snapshot=snap, history=history, lang=use_lang, ask=ask, context=context)
    if intent.get("language") in ("en", "es") and intent["source"] == "model" and not lang:
        use_lang = intent["language"]
    registry = nora_interpreter.capability_registry(data_dir)
    goals = [(g["goal"], dict(g.get("params") or {})) for g in intent.get("goals") or []]

    if not goals:  # older rule-based clause matching still covers single-job requests (analyse, follow-up, URL...)
        clauses = [c.strip() for c in re.split(r"\s*(?:;|\by\b|\band\b|\bluego\b|\bthen\b)\s*", msg) if c.strip()]
        seen_int = set()
        for cl in (clauses if len(clauses) > 1 else [msg]):
            it, _m = _classify_clause(cl, target, caps)
            if it and it not in seen_int:
                seen_int.add(it)
                goals.append((it, {}))
        if goals:
            intent["interpreter_note"] = (intent.get("interpreter_note") or "") + " Matched by the older single-job rules."

    # From the chat, naming a job you already track means the same as pressing Prepare on it: CV and form.
    if (context or {}).get("front_desk") and not pick and target.get("company"):
        row = _named_row(msg, snap["tracker_rows"])
        if row and (row.get("url") or "").strip():
            chosen = {k: str(row.get(k) or "")[:400] for k in ("company", "role", "url")}
            goals = [(g, {"pick": chosen}) if g == "prepare_applications" and not p.get("count") and not p.get("pending") else (g, p) for g, p in goals]
    # A named job (company or link) without a direct URL means one application draft; a direct URL keeps prepare_applications so forms are filled.
    named = bool(target.get("company") or target.get("url"))
    has_direct_url = bool(target.get("url") or any((p or {}).get("url") for _g, p in goals if _g == "prepare_applications"))
    if has_direct_url:
        goals = [(g, dict(p, url=p.get("url") or target.get("url") or "")) if g == "prepare_applications" else (g, p) for g, p in goals]
    else:
        goals = [("prepare_application", p) if (g == "prepare_applications" and named and not p.get("count") and not p.get("pending") and not p.get("pick")) else (g, p) for g, p in goals]
    unfinished = None
    if any(g == "resume_last" for g, _ in goals):
        unfinished = _unfinished(history)
        if unfinished:
            goals = [(g["goal"], dict(g.get("params") or {})) for g in unfinished["intent"]["goals"] if g.get("goal") != "resume_last"] or [("attention_overview", {})]
            for i, (g, p) in enumerate(goals):
                if g == "prepare_applications" and unfinished.get("selection"):
                    goals[i] = (g, dict(p, source="previous_plan"))
        else:
            goals = [("attention_overview", {})]
    goals.sort(key=lambda gp: _GOAL_ORDER.get(gp[0], 5))
    intent["goals"] = [{"goal": g, "params": p} for g, p in goals]
    understanding = _understanding(goals, use_lang, intent.get("outcome") if intent.get("source") == "model" else "")

    base = {
        "id": "rec-" + uuid.uuid4().hex[:10], "created_at": _now(), "updated_at": _now(), "lang": use_lang, "request": msg,
        "target": target, "intent": {k: intent.get(k) for k in ("source", "provider", "interpreter_note", "outcome", "goals", "entities", "missing", "asks_to_submit")},
        "understanding": understanding, "parent_id": str((context or {}).get("parent_plan_id") or ""),
        "selection": [], "decisions_needed": [], "consolidated_summary": "",
    }

    followup_q = ""
    if any(g in _FOLLOWUP_GOALS for g, _ in goals):
        goals, followup_q = _resolve_followups(goals, history, context, use_lang)
        intent["goals"] = [{"goal": g, "params": p} for g, p in goals]
    elif any(p.get("remaining") for g, p in goals) and not _previous_selection(history, context):
        followup_q = ("There is no earlier batch to continue. Ask me to prepare applications first." if use_lang != "es"
                      else "No hay un lote anterior que continuar. Pídeme antes preparar candidaturas.")
    questions = ([followup_q] if followup_q else []) + _missing_questions(goals, target, intent, use_lang)
    if not goals or questions:
        clar = " ".join(questions) if questions else _capability_question(registry, use_lang)
        base.update({"status": "clarification_needed", "clarification_needed": True, "clarification_question": clar,
                     "requires_plan_confirmation": False, "warnings": [], "steps": []})
        hfcore.log(data_dir, "reception", "clarification asked", msg[:120], "reception-sessions.json")
        return _save_plan(data_dir, base)

    ctx = {"history": history, "registry": registry, "new_planner": True, "previous_selection": _previous_selection(history, context)}
    intents = [(g, {"params": p}) for g, p in goals]
    steps, warnings = _build_steps(intents, target, msg, caps, privacy, provider_id=provider_id, data_dir=data_dir, ctx=ctx)
    if intent.get("asks_to_submit") or _SUBMIT_INTENT_RE.search(msg):
        warnings.insert(0, "Hireframe never submits applications or sends messages. Nora prepares everything and stops for your review; you press Submit.")
    if not steps:
        clar = _capability_question(registry, use_lang)
        base.update({"status": "clarification_needed", "clarification_needed": True, "clarification_question": clar,
                     "requires_plan_confirmation": False, "warnings": warnings, "steps": []})
        return _save_plan(data_dir, base)
    runnable = [s for s in steps if s["status"] != "unavailable"]
    base.update({
        "status": "ready" if runnable else "blocked", "clarification_needed": False, "clarification_question": "",
        "requires_plan_confirmation": False, "warnings": warnings, "steps": steps,
    })
    if not runnable:
        base["consolidated_summary"] = "; ".join(s.get("reason") or "" for s in steps if s.get("reason"))
    hfcore.log(data_dir, "reception", "plan created", "%s (%d steps, interpreter=%s)" % (msg[:120], len(steps), intent.get("source")), "reception-sessions.json")
    return _save_plan(data_dir, base)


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

    if kind == "workflow":
        upstream = {x["id"]: x.get("result") for x in plan.get("steps", []) if isinstance(x.get("result"), dict)}
        res, last_err = None, ""
        for attempt in (1, 2):  # one retry: a transient failure in one stage must not sink the plan
            if cancel_ev.is_set():
                return {"status": "cancelled", "error": "Cancelled by user"}
            try:
                res = nora_workflows.run(data_dir, wf, params, upstream, direct=step.get("depends_on"), soft=step.get("soft_depends_on"))
                break
            except Exception as e:
                last_err = "%s: %s" % (type(e).__name__, str(e)[:200])
                res = None
        if res is None:
            return {"status": "error", "error": "%s (retried once)" % last_err}
        if res.get("blocked"):
            return {"status": "blocked", "result": res, "error": res["blocked"]}
        if not res.get("ok"):
            return {"status": "error", "result": res, "error": res.get("error") or "Workflow failed."}
        if wf == "present_review" and (res.get("pending_review") or res.get("needs_you")):
            return {"status": "waiting_approval", "result": res}
        return {"status": "completed", "result": res}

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

        def _link(pl):  # visible at once, so the office shows who is working and Cancel reaches the task
            for s in pl["steps"]:
                if s["id"] == step["id"]:
                    s["task_id"] = tid
        _mutate_plan(data_dir, plan["id"], _link)
        if not has_dependents:
            # This runs on the plan's own thread, so wait for the real end: a search takes longer than a few
            # seconds, and a plan that stopped watching would say "working" forever.
            deadline = time.monotonic() + TASK_WAIT_SEC
            cur = task
            while time.monotonic() < deadline and not cancel_ev.is_set():
                cur = task_store.get_task(data_dir, tid) or cur
                if cur.get("status") not in task_store.ACTIVE_STATUSES:
                    break
                time.sleep(0.2)
            if cancel_ev.is_set():
                return {"status": "cancelled", "task_id": tid, "error": "Cancelled by user"}
            st = cur.get("status")
            if st == "paused_for_approval":
                return {"status": "waiting_approval", "task_id": tid, "result": cur.get("result")}
            if st in ("error", "fact_check_failed", "cancelled", "interrupted"):
                return {"status": st, "task_id": tid, "result": cur.get("result"), "error": cur.get("error") or cur.get("summary") or st}
            if st == "completed":
                return {"status": "completed", "task_id": tid, "result": cur.get("result")}
            return {"status": "running", "task_id": tid, "result": {"message": "Task running in background."}}

        # Has downstream dependents: wait up to 30s
        deadline = time.monotonic() + 120.0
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
    any_running = any_error = any_cancelled = any_blocked = False
    completed = 0
    for st in plan.get("steps") or []:
        if not st.get("enabled", True):
            continue
        sst = st.get("status")
        res = st.get("result") if isinstance(st.get("result"), dict) else {}
        if isinstance(res.get("selection"), list) and not plan.get("selection"):
            plan["selection"] = [{"company": x.get("company"), "role": x.get("role"), "url": x.get("url"), "score": x.get("score")} for x in res["selection"]]
        if sst == "running":
            any_running = True
        elif sst in ("error", "fact_check_failed", "interrupted"):
            any_error = True
        elif sst in ("blocked",):
            any_blocked = True
        elif sst == "cancelled":
            any_cancelled = True
        elif sst == "waiting_approval":
            reviews = [r for r in (res.get("review") or []) if r.get("state") == "ready_for_review"]
            for r in (res.get("review") or []):
                if r.get("state") == "needs_you":
                    decisions.append({
                        "step_id": st["id"], "agent_id": st["agent_id"], "type": "continue_by_hand", "review_id": r.get("review_id") or "",
                        "company": r.get("company"), "role": r.get("role"), "url": r.get("form_url") or r.get("url"),
                        "open_questions": r.get("open_questions") or [],
                        "message": "%s, %s: %s" % (r.get("company"), r.get("role"), (r.get("open_questions") or ["needs you to continue."])[-1]),
                    })
            if reviews:
                for r in reviews:
                    decisions.append({
                        "step_id": st["id"], "agent_id": st["agent_id"], "type": "review_application", "review_id": r.get("review_id") or "",
                        "company": r.get("company"), "role": r.get("role"), "url": r.get("form_url") or r.get("url"),
                        "open_questions": r.get("open_questions") or [],
                        "message": "%s, %s: review the prepared application. Nothing was submitted." % (r.get("company"), r.get("role")),
                    })
            elif not any(d["step_id"] == st["id"] for d in decisions):
                decisions.append({
                    "step_id": st["id"], "task_id": st.get("task_id") or "", "agent_id": st["agent_id"], "type": "approval",
                    "message": ("El borrador está listo. Léelo y cambia lo que quieras." if plan.get("lang") == "es" else "The draft is ready. Read it and change what you need."),
                })
        elif sst == "waiting_user":
            decisions.append({"step_id": st["id"], "agent_id": st["agent_id"], "type": "browser_attention",
                              "message": st.get("error") or "Complete manual step in Agent Browser."})
        if sst in ("completed", "waiting_approval"):
            completed += 1
        if res.get("summary"):
            parts.append("%s: %s" % (st["agent_name"], res["summary"]))
        elif st.get("error"):
            parts.append("%s: %s" % (st["agent_name"], st["error"]))
        elif sst == "completed":
            parts.append("%s: completed" % st["agent_name"])
        elif sst == "running":
            parts.append("%s: running in background" % st["agent_name"])

    nothing = any(isinstance(x.get("result"), dict) and x["result"].get("requested") and not x["result"].get("selection")
                  for x in plan.get("steps") or [] if x.get("workflow_or_recipe") == "rank_opportunities" and x.get("status") == "completed")
    if any_cancelled:
        plan["status"] = "cancelled"
    elif any_running:
        plan["status"] = "running"
    elif nothing and not decisions:
        plan["status"] = "blocked"  # the request could not be fulfilled; "completed" would be a false claim
        parts.insert(0, "Nora: nothing was prepared because no opportunity currently meets your requirements.")
    elif decisions:
        plan["status"] = "waiting_user"
    elif any_error or any_blocked:
        plan["status"] = "partial_error" if completed else ("blocked" if any_blocked and not any_error else "error")
    else:
        plan["status"] = "completed"
    plan["decisions_needed"] = decisions
    done_line = ("Nada se ha enviado." if plan.get("lang") == "es" else "Nothing has been sent.") if decisions else ("Hecho." if plan.get("lang") == "es" else "Done.")
    plan["consolidated_summary"] = " | ".join(parts) if parts else done_line
    plan["headline"] = _headline(plan, decisions)
    return plan


def min_of(rank):
    return float((rank.get("constraints") or {}).get("min_score") or 0)


def _search_headline(res, es):
    """What a search found, in one or two sentences. Counts come from the run's own report."""
    if "no sources" in (res.get("errors") or []):
        return ("No tengo fuentes automáticas para tu tipo de trabajo, así que no he buscado nada. Puedes pegarme el enlace de cualquier oferta, o abrir las búsquedas preparadas en Ofertas."
                if es else "I have no automatic sources for your kind of work, so nothing was searched. You can paste me any job link, or open the ready-made searches in Jobs.")
    tot = (res.get("discovery_report") or {}).get("totals") or {}
    srcs = (res.get("discovery_report") or {}).get("sources") or []
    seen, bad = tot.get("fetched") or 0, tot.get("sources_failed") or 0
    ok = sum(1 for x in srcs if x.get("status") == "ok" and (x.get("type") != "mail-alerts" or x.get("fetched"))) if srcs else tot.get("sources_ok") or 0
    cands = sorted(res.get("candidates") or [], key=lambda c: -float(c.get("score") or 0))
    fail = (" %d fuente(s) no respondieron." % bad if es else " %d source%s did not answer." % (bad, "" if bad == 1 else "s")) if bad else ""
    if not seen and bad and not ok:
        return ("Ninguna fuente ha respondido. Comprueba tu conexión e inténtalo otra vez." if es else "None of the sources answered. Check your connection and try again.")
    if cands:
        best = ", ".join("%s (%s)" % (c.get("role"), c.get("company")) for c in cands[:2])
        n = len(cands)
        if es:
            return "He mirado %d ofertas en %d fuentes. %s Lo mejor por ahora: %s." % (seen, ok, ("Una nueva pasa tus filtros." if n == 1 else "%d nuevas pasan tus filtros." % n) + fail, best)
        return "I looked at %d listings in %d sources. %s Best so far: %s." % (seen, ok, ("One new one passes your filters." if n == 1 else "%d new ones pass your filters." % n) + fail, best)
    new = res.get("new") or 0
    if seen and not new:
        return ("He mirado %d ofertas en %d fuentes y ya las conocías todas." if es else "I looked at %d listings in %d sources and you had already seen them all.") % (seen, ok) + fail
    return (("He mirado %d ofertas en %d fuentes y ninguna encaja con lo que buscas. Prueba con otro nombre de puesto, o pégame el enlace de una oferta que te guste." if es else
             "I looked at %d listings in %d sources and none fit what you asked for. Try another job title, or paste me a listing you like.") % (seen, ok)) + fail


_FORM_WHY = {"opened_no_form": ("no application form on the page", "no hay formulario en la página"), "needs_login": ("the site asks you to sign in", "la web pide que inicies sesión"),
             "not_opened": ("the page did not open", "la página no se abrió")}


def _form_why(rows, es):
    """The one reason all of them share, or nothing: a mixed list is explained job by job."""
    stages = {str((r.get("form") or {}).get("stage") or "") for r in rows}
    w = _FORM_WHY.get(stages.pop()) if len(stages) == 1 else None
    return ": " + w[1 if es else 0] if w else ""


def _why(r):
    q = str((r.get("open_questions") or [""])[-1]).rstrip(".")
    return "%s (%s)" % (r["company"], q) if q else str(r["company"])


def _headline(plan, decisions):
    """One plain sentence for the person: what was achieved and whether they are needed. Built only from confirmed results."""
    es = plan.get("lang") == "es"
    pres = None
    for st in plan.get("steps") or []:
        if st.get("workflow_or_recipe") == "present_review" and isinstance(st.get("result"), dict) and st.get("status") in ("completed", "waiting_approval"):
            pres = st["result"]
    if not pres:
        found = [st["result"] for st in plan.get("steps") or [] if st.get("workflow_or_recipe") == "daily_scout" and st.get("status") == "completed" and isinstance(st.get("result"), dict)]
        others = [st for st in plan.get("steps") or [] if st.get("workflow_or_recipe") != "daily_scout" and st.get("enabled", True)]
        if found and not others:
            return _search_headline(found[0], es)
        rank = next((st["result"] for st in plan.get("steps") or [] if st.get("workflow_or_recipe") == "rank_opportunities" and isinstance(st.get("result"), dict)), {})
        comp = next((st["result"].get("comparison") for st in plan.get("steps") or [] if st.get("workflow_or_recipe") == "compare" and isinstance(st.get("result"), dict)), None)
        if comp:
            low = min_of(rank) if float(comp[0].get("score") or 0) < min_of(rank) else 0
            best = "%s, %s" % (comp[0]["role"], comp[0]["company"])
            if es:
                return ("Ninguna llega a tu mínimo de %.1f. Estas son las más cercanas." % low) if low else "La que mejor encaja es %s." % best
            return ("None reach your minimum of %.1f. These are the closest." % low) if low else "The best fit is %s." % best
        if comp is not None:
            return "No hay ofertas abiertas que comparar. Haz antes una búsqueda." if es else "There are no open jobs to compare yet. Run a search first."
        return ""
    rows = [r for r in (pres.get("review") or []) if r.get("state") != "excluded"]
    n = len(rows)
    if n == 0:
        rank = next((st["result"] for st in plan.get("steps") or [] if st.get("workflow_or_recipe") == "rank_opportunities" and isinstance(st.get("result"), dict)), {})
        gone = [r for r in (pres.get("review") or []) if r.get("state") == "excluded"]
        if gone:
            return "La oferta parece cerrada, así que no he preparado nada." if es else "That posting looks closed, so I haven't prepared anything."
        if rank.get("near"):
            return ("No he preparado nada: ninguna oferta llega a tu mínimo de %.1f. Estas son las más cercanas; puedes preparar la que quieras." if es else
                    "I haven't prepared anything: no job reaches your minimum score of %.1f. These are the closest, and you can prepare any of them anyway.") % min_of(rank)
        return "No he preparado nada: ninguna oferta cumple tus requisitos ahora mismo." if es else "I haven't prepared anything: no opportunity meets your requirements right now."
    cvs = sum(1 for r in rows if (r.get("cv") or {}).get("ok"))
    if not cvs and all(r.get("state") == "not_prepared" for r in rows):
        why = "; ".join(q for r in rows for q in (r.get("open_questions") or []) if q.startswith("CV not built"))[:220].replace("CV not built: ", "")
        return ("No he podido crear el CV: %s" % (why or "revisa los detalles.")) if es else ("I could not build the CV: %s" % (why or "see the details."))
    ready = sum(1 for r in rows if r.get("state") == "ready_for_review")
    if n == 1 and cvs == 1 and not ready:
        why = _form_why(rows, es)
        if es:
            return "El CV para %s está listo. El formulario no lo he podido rellenar%s, así que abre la página y adjunta el CV." % (rows[0]["company"], why)
        return "Your CV for %s is ready. I could not fill in the form%s, so open the page and attach the CV yourself." % (rows[0]["company"], why)
    hand = [r for r in rows if r.get("state") == "needs_you"]
    if cvs and not ready and len(hand) == cvs:
        why = _form_why(hand, es)
        if es:
            return "Tus %d CV están listos. No he podido rellenar los formularios%s, así que abre cada página y adjunta el CV. No se ha enviado nada." % (cvs, why)
        return "Your %d CVs are ready. I could not fill in the forms%s, so open each page and attach the CV yourself. Nothing has been submitted." % (cvs, why)
    open_fields = sum((r.get("form") or {}).get("needs_you") or 0 for r in rows)
    if es:
        out = "He preparado %d CV y %d candidatura(s) para que las revises." % (cvs, ready)
        if hand:
            out += " %d necesita(n) que continúes tú: %s." % (len(hand), "; ".join(_why(r) for r in hand[:3]))
        if open_fields:
            out += " Faltan %d campo(s) por tu respuesta." % open_fields
        return out + " No se ha enviado nada."
    out = "I've prepared %d CV%s and %d application%s for your review." % (cvs, "" if cvs == 1 else "s", ready, "" if ready == 1 else "s")
    if hand:
        out += " %d need%s you to continue: %s." % (len(hand), "s" if len(hand) == 1 else "", "; ".join(_why(r) for r in hand[:3]))
    if open_fields:
        out += " %d field%s still need%s your answer." % (open_fields, "" if open_fields == 1 else "s", "s" if open_fields == 1 else "")
    return out + " Nothing has been submitted."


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
            settled_ids = {s["id"] for s in steps if s.get("status") not in ("pending", "running")}
            ready = [
                s for s in steps
                if s.get("enabled", True)
                and s.get("status") == "pending"
                and all(d in done_ids for d in (s.get("depends_on") or []))
                and all(d in settled_ids for d in (s.get("soft_depends_on") or []))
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
            by_id = {x["id"]: x for x in pl["steps"]}
            if cancel_ev.is_set():
                for s in pl["steps"]:
                    if s.get("status") in ("pending", "running"):
                        s["status"] = "cancelled"
            else:
                # Steps whose prerequisite did not finish never ran: say so instead of leaving them "pending".
                for s in pl["steps"]:
                    if s.get("enabled", True) and s.get("status") == "pending":
                        bad = [d for d in (s.get("depends_on") or []) if by_id.get(d, {}).get("status") not in ("completed", "waiting_approval")]
                        s["status"] = "blocked"
                        s["error"] = "Not run: %s ended as %s." % (", ".join(bad) or "a prerequisite",
                                                                   ", ".join(by_id[d].get("status", "?") for d in bad if d in by_id) or "unfinished")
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


def mark_proposed(data_dir, plan_id):
    """The person asked to review the plan first: keep it editable and do not start it."""
    def _m(pl):
        if pl.get("status") == "ready":
            pl["status"] = "proposed"
    return _mutate_plan(Path(data_dir), plan_id, _m)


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
