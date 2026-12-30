#!/usr/bin/env python3
"""Hireframe 2.0 Recipe Catalogue, Guided Execution & Proposal Application.
Standard library only, Python 3.8+.
"""
import csv
import re
import sys
import uuid
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import automation  # noqa: E402
import cv_factcheck  # noqa: E402
import hfcore  # noqa: E402
import llm  # noqa: E402
import profile_store  # noqa: E402
import providers  # noqa: E402
import router  # noqa: E402
import tracker_cli  # noqa: E402

RECIPE_PHASES = [
    {"id": "discover", "title": {"en": "Discover", "es": "Descubrir"}},
    {"id": "prepare", "title": {"en": "Prepare", "es": "Preparar"}},
    {"id": "manage", "title": {"en": "Manage", "es": "Gestionar"}},
    {"id": "interview", "title": {"en": "Prepare for interviews", "es": "Preparar entrevistas"}},
    {"id": "improve", "title": {"en": "Improve", "es": "Mejorar"}},
]

RECIPES = [
    {
        "id": "discover_opportunities",
        "phase": "discover",
        "specialist": "scout",
        "execution_mode": "hybrid",
        "requires_review": True,
        "workflow_id": "daily_scout",
        "title": {"en": "Discover opportunities", "es": "Descubrir ofertas"},
        "summary": {
            "en": "Collect listings from your configured sources, run hard eligibility gates, and score fit.",
            "es": "Recoge ofertas de tus fuentes configuradas, aplica filtros obligatorios y puntúa el encaje.",
        },
        "when_to_use": {
            "en": "Run daily or whenever you add new sources to see fresh matching roles.",
            "es": "Úsalo a diario o cuando añadas nuevas fuentes para ver ofertas recientes.",
        },
        "inputs": [],
        "expected_output": {
            "en": "Updated candidates list and top shortlisted roles in Opportunities.",
            "es": "Lista actualizada de candidatas y mejores ofertas en Oportunidades.",
        },
    },
    {
        "id": "analyze_job",
        "phase": "discover",
        "specialist": "scout",
        "execution_mode": "hybrid",
        "requires_review": True,
        "workflow_id": "analyze_job",
        "title": {"en": "Analyse a job description", "es": "Analizar una oferta"},
        "summary": {
            "en": "Check hard requirements, language/location gates, and fit dimensions for a specific posting.",
            "es": "Comprueba requisitos obligatorios, idioma/ubicación y dimensiones de encaje de una oferta.",
        },
        "when_to_use": {
            "en": "When you find an interesting role or want to verify an aggregator listing.",
            "es": "Cuando encuentres un puesto interesante o quieras verificar una oferta.",
        },
        "inputs": [
            {"name": "company", "type": "text", "label": {"en": "Company", "es": "Empresa"}, "required": True},
            {"name": "role", "type": "text", "label": {"en": "Role", "es": "Puesto"}, "required": True},
            {"name": "url", "type": "url", "label": {"en": "Posting URL (optional)", "es": "URL de la oferta (opcional)"}, "required": False},
            {"name": "job_text", "type": "textarea", "label": {"en": "Job description text", "es": "Texto de la oferta"}, "required": True},
        ],
        "expected_output": {
            "en": "Gate verdict, fit score breakdown, strongest match, and key gaps.",
            "es": "Veredicto de filtros, desglose de encaje, punto fuerte y brechas clave.",
        },
    },
    {
        "id": "evaluate_fit",
        "phase": "discover",
        "specialist": "scout",
        "execution_mode": "hybrid",
        "requires_review": True,
        "workflow_id": "analyze_job",
        "title": {"en": "Evaluate job fit", "es": "Evaluar encaje del puesto"},
        "summary": {
            "en": "Compare a tracked opportunity against your career context and role-family preferences.",
            "es": "Compara una oferta registrada con tu historial y tus preferencias de rol.",
        },
        "when_to_use": {
            "en": "When you want to inspect or challenge a listing's fit score before investing time.",
            "es": "Cuando quieras revisar o cuestionar la puntuación de una oferta antes de preparar nada.",
        },
        "inputs": [
            {"name": "opportunity", "type": "opportunity", "label": {"en": "Opportunity", "es": "Oportunidad"}, "required": True},
            {"name": "job_text", "type": "textarea", "label": {"en": "Extra context or posting notes", "es": "Contexto extra o notas"}, "required": False},
        ],
        "expected_output": {
            "en": "Transparent separation between hard gates and inferred 5-dimension fit.",
            "es": "Separación clara entre requisitos obligatorios y encaje inferido en 5 dimensiones.",
        },
    },
    {
        "id": "prepare_application",
        "phase": "prepare",
        "specialist": "milo",
        "execution_mode": "hybrid",
        "requires_review": True,
        "workflow_id": "prepare_application",
        "title": {"en": "Prepare an application", "es": "Preparar candidatura"},
        "summary": {
            "en": "Draft a fact-checked tailored CV and application notes for one opportunity. Never submits automatically.",
            "es": "Prepara un borrador de CV adaptado y verificado para una oferta. Nunca envía automáticamente.",
        },
        "when_to_use": {
            "en": "Once an opportunity passes gates and you are ready to apply.",
            "es": "Cuando una oferta pasa los filtros y decides presentarte.",
        },
        "inputs": [
            {"name": "opportunity", "type": "opportunity", "label": {"en": "Opportunity", "es": "Oportunidad"}, "required": True},
            {"name": "job_text", "type": "textarea", "label": {"en": "Job description (optional)", "es": "Descripción del puesto (opcional)"}, "required": False},
        ],
        "expected_output": {
            "en": "Fact-checked CV draft queued in Activity for your explicit approval.",
            "es": "Borrador de CV verificado en Actividad esperando tu aprobación explícita.",
        },
    },
    {
        "id": "review_improve_cv",
        "phase": "prepare",
        "specialist": "milo",
        "execution_mode": "hybrid",
        "requires_review": True,
        "workflow_id": "cv_review",
        "title": {"en": "Review & improve CV", "es": "Revisar y mejorar el CV"},
        "summary": {
            "en": "Audit your career context for completeness, clarity, and evidence, proposing line-level edits.",
            "es": "Audita tu historial por completitud, claridad y evidencia, proponiendo cambios línea a línea.",
        },
        "when_to_use": {
            "en": "Before tailoring applications or when response rates suggest your CV positioning is unclear.",
            "es": "Antes de adaptar candidaturas o si las respuestas sugieren que el enfoque no queda claro.",
        },
        "inputs": [
            {"name": "opportunity", "type": "opportunity", "label": {"en": "Target role (optional)", "es": "Puesto objetivo (opcional)"}, "required": False},
            {"name": "focus", "type": "text", "label": {"en": "Section or focus (optional)", "es": "Sección o foco (opcional)"}, "required": False},
        ],
        "expected_output": {
            "en": "Mandatory, recommended, and optional improvements with accept/edit/reject controls.",
            "es": "Mejoras obligatorias, recomendadas y opcionales con control para aceptar, editar o rechazar.",
        },
    },
    {
        "id": "select_case_studies",
        "phase": "prepare",
        "specialist": "milo",
        "execution_mode": "hybrid",
        "requires_review": True,
        "workflow_id": "case_studies",
        "title": {"en": "Select portfolio case studies", "es": "Seleccionar casos del portafolio"},
        "summary": {
            "en": "Rank and pair your strongest confirmed case studies with a target opportunity.",
            "es": "Ordena y vincula tus casos de estudio confirmados con una oportunidad concreta.",
        },
        "when_to_use": {
            "en": "When choosing which portfolio work to lead with for an application or interview.",
            "es": "Al elegir qué proyecto del portafolio destacar en una candidatura o entrevista.",
        },
        "inputs": [
            {"name": "opportunity", "type": "opportunity", "label": {"en": "Opportunity", "es": "Oportunidad"}, "required": True},
        ],
        "expected_output": {
            "en": "Ordered case-study recommendations and a proposed portfolio_lead update.",
            "es": "Casos recomendados en orden y propuesta para actualizar portfolio_lead.",
        },
    },
    {
        "id": "record_update_from_text",
        "phase": "manage",
        "specialist": "iris",
        "execution_mode": "hybrid",
        "requires_review": True,
        "workflow_id": "inbox_parse",
        "title": {"en": "Record an application update", "es": "Registrar novedad desde texto"},
        "summary": {
            "en": "Paste an email or recruiter message to match an application and propose a structured tracker update.",
            "es": "Pega un correo o mensaje para identificar la candidatura y proponer una actualización.",
        },
        "when_to_use": {
            "en": "Whenever you receive a reply, rejection, interview invite, or status change.",
            "es": "Cuando recibas respuesta, rechazo, invitación a entrevista o cambio de estado.",
        },
        "inputs": [
            {"name": "text", "type": "textarea", "label": {"en": "Email or message text", "es": "Texto del correo o mensaje"}, "required": True},
        ],
        "expected_output": {
            "en": "Structured diff showing matched application, proposed status/outcome, and evidence quote.",
            "es": "Diferencia estructurada con la candidatura encontrada, estado propuesto y cita de evidencia.",
        },
    },
    {
        "id": "draft_followup",
        "phase": "manage",
        "specialist": "piper",
        "execution_mode": "hybrid",
        "requires_review": True,
        "workflow_id": "followup_draft",
        "title": {"en": "Draft a follow-up", "es": "Redactar seguimiento"},
        "summary": {
            "en": "Compose a short, plain follow-up note for a waiting application and log it after you send.",
            "es": "Redacta una nota breve de seguimiento para una candidatura en espera y regístrala tras enviarla.",
        },
        "when_to_use": {
            "en": "When an application has had no reply for 21+ days.",
            "es": "Cuando una candidatura lleva 21 o más días sin respuesta.",
        },
        "inputs": [
            {"name": "opportunity", "type": "opportunity", "label": {"en": "Application", "es": "Candidatura"}, "required": True},
            {"name": "tone", "type": "select", "label": {"en": "Tone", "es": "Tono"}, "options": ["check", "close"], "required": False},
        ],
        "expected_output": {
            "en": "Plain-language follow-up draft and a proposal to record the follow-up date.",
            "es": "Borrador sencillo de seguimiento y propuesta para registrar la fecha.",
        },
    },
    {
        "id": "review_pipeline",
        "phase": "manage",
        "specialist": "piper",
        "execution_mode": "deterministic",
        "requires_review": False,
        "workflow_id": "pipeline_review",
        "title": {"en": "Review the pipeline", "es": "Revisar el embudo"},
        "summary": {
            "en": "Compute exact stage counts, conversion rates with denominators, and overdue follow-ups.",
            "es": "Calcula conteos por fase, tasas de conversión con denominadores y seguimientos pendientes.",
        },
        "when_to_use": {
            "en": "For a weekly check-in or whenever you want an honest snapshot of your search.",
            "es": "Para tu revisión semanal o cuando quieras una foto honesta de tu búsqueda.",
        },
        "inputs": [],
        "expected_output": {
            "en": "Stage conversions, overdue follow-ups, and top bottleneck.",
            "es": "Conversiones por fase, seguimientos vencidos y cuello de botella principal.",
        },
    },
    {
        "id": "prepare_interview_brief",
        "phase": "interview",
        "specialist": "echo",
        "execution_mode": "hybrid",
        "requires_review": True,
        "workflow_id": "interview_brief",
        "title": {"en": "Prepare interview brief & talking points", "es": "Preparar guía de entrevista"},
        "summary": {
            "en": "Connect the opportunity, CV version used, portfolio case studies, and confirmed examples into a brief.",
            "es": "Conecta la oferta, el CV usado, los casos del portafolio y tus ejemplos confirmados en una guía.",
        },
        "when_to_use": {
            "en": "Before any recruiter screen, hiring manager call, or portfolio walkthrough.",
            "es": "Antes de una llamada inicial, entrevista técnica o presentación de portafolio.",
        },
        "inputs": [
            {"name": "opportunity", "type": "opportunity", "label": {"en": "Opportunity", "es": "Oportunidad"}, "required": True},
            {"name": "stage", "type": "text", "label": {"en": "Interview stage (e.g. Recruiter screen)", "es": "Fase (ej. Entrevista inicial)"}, "required": False},
        ],
        "expected_output": {
            "en": "Structured brief with company context, linked CV/case studies, and grounded talking points.",
            "es": "Guía estructurada con contexto, CV/casos vinculados y puntos clave verificados.",
        },
    },
    {
        "id": "practice_interview",
        "phase": "interview",
        "specialist": "echo",
        "execution_mode": "hybrid",
        "requires_review": False,
        "workflow_id": "interview_practice",
        "title": {"en": "Practise interview questions", "es": "Practicar preguntas de entrevista"},
        "summary": {
            "en": "Generate targeted questions for the role and map them to your confirmed experience.",
            "es": "Genera preguntas específicas para el puesto y conéctalas con tu experiencia confirmada.",
        },
        "when_to_use": {
            "en": "When rehearsing answers out loud before an upcoming conversation.",
            "es": "Para ensayar respuestas antes de una conversación próxima.",
        },
        "inputs": [
            {"name": "opportunity", "type": "opportunity", "label": {"en": "Opportunity", "es": "Oportunidad"}, "required": True},
            {"name": "stage", "type": "text", "label": {"en": "Stage or focus", "es": "Fase o foco"}, "required": False},
        ],
        "expected_output": {
            "en": "Role-specific questions with suggested evidence anchors from your record.",
            "es": "Preguntas específicas con anclas de evidencia de tu historial.",
        },
    },
    {
        "id": "debrief_interview",
        "phase": "interview",
        "specialist": "echo",
        "execution_mode": "hybrid",
        "requires_review": True,
        "workflow_id": "interview_debrief",
        "title": {"en": "Review an interview", "es": "Registrar repaso de entrevista"},
        "summary": {
            "en": "Capture what went well, open questions, and next steps into a structured tracker update.",
            "es": "Resume qué fue bien, dudas abiertas y próximos pasos en una actualización para el seguimiento.",
        },
        "when_to_use": {
            "en": "Right after an interview while details are fresh.",
            "es": "Justo después de una entrevista mientras los detalles están recientes.",
        },
        "inputs": [
            {"name": "opportunity", "type": "opportunity", "label": {"en": "Opportunity", "es": "Oportunidad"}, "required": True},
            {"name": "notes", "type": "textarea", "label": {"en": "Your interview notes", "es": "Tus notas de la entrevista"}, "required": True},
        ],
        "expected_output": {
            "en": "Structured debrief summary and proposed tracker note/status update.",
            "es": "Resumen del repaso y propuesta de nota/estado para el seguimiento.",
        },
    },
    {
        "id": "analyze_bottlenecks",
        "phase": "improve",
        "specialist": "piper",
        "execution_mode": "deterministic",
        "requires_review": False,
        "workflow_id": "bottlenecks",
        "title": {"en": "Analyse search performance & bottlenecks", "es": "Analizar rendimiento y cuellos de botella"},
        "summary": {
            "en": "Break down conversion by source, role family, and CV version with honest sample-size warnings.",
            "es": "Desglosa conversión por fuente, familia de rol y versión de CV con avisos de tamaño muestral.",
        },
        "when_to_use": {
            "en": "When deciding where to focus effort or which sources are paying off.",
            "es": "Para decidir dónde concentrar el esfuerzo o qué fuentes funcionan mejor.",
        },
        "inputs": [],
        "expected_output": {
            "en": "Conversion breakdown by source/CV and concrete bottleneck diagnosis.",
            "es": "Desglose de conversión por fuente/CV y diagnóstico del cuello de botella.",
        },
    },
    {
        "id": "reflect_search_strategy",
        "phase": "improve",
        "specialist": "echo",
        "execution_mode": "hybrid",
        "requires_review": False,
        "workflow_id": "strategy_reflect",
        "title": {"en": "Reflect on search strategy", "es": "Reflexionar sobre la estrategia"},
        "summary": {
            "en": "Step back from daily volume to examine what is working and what one adjustment to make next.",
            "es": "Toma distancia del ritmo diario para ver qué funciona y qué ajuste hacer a continuación.",
        },
        "when_to_use": {
            "en": "At the end of a week or after a string of rejections.",
            "es": "Al final de la semana o tras una racha de rechazos.",
        },
        "inputs": [
            {"name": "question", "type": "textarea", "label": {"en": "What is on your mind? (optional)", "es": "¿Qué tienes en mente? (opcional)"}, "required": False},
        ],
        "expected_output": {
            "en": "Grounded reflection prompts anchored in your real pipeline numbers.",
            "es": "Preguntas de reflexión ancladas en tus cifras reales del seguimiento.",
        },
    },
]


def get_recipe(recipe_id):
    return next((r for r in RECIPES if r["id"] == recipe_id), None)


def list_recipes():
    return {
        "phases": RECIPE_PHASES,
        "recipes": RECIPES,
    }


def _read_tracker_rows(data_dir):
    p = Path(data_dir) / "tracker.csv"
    if not p.exists():
        return [], []
    with p.open(encoding="utf-8", errors="ignore", newline="") as f:
        r = csv.DictReader(f)
        return list(r.fieldnames or []), list(r)


def _read_text(path):
    p = Path(path)
    return p.read_text(encoding="utf-8", errors="ignore") if p.exists() else ""


def _parse_hooks(data_dir):
    p = Path(data_dir) / "hooks.csv"
    if not p.exists():
        return []
    with p.open(encoding="utf-8", errors="ignore", newline="") as f:
        return list(csv.DictReader(f))


def _try_ai(data_dir, prompt, system="", provider_id=None, workflow="job_analysis"):
    """Attempt AI enrichment; returns (text, meta) or (None, reason).

    When the routed provider fails, the next provider that already works is tried (free or included only).
    A provider the caller named explicitly is never replaced."""
    tried = {}
    text, meta = _try_ai_once(data_dir, prompt, system, provider_id, workflow, tried)
    if text is not None or provider_id or not tried.get("id"):
        return text, meta
    import ai_switch
    import automation
    cfg = hfcore.settings(data_dir, hfcore.read_config())
    auto = automation.load_automation(data_dir)
    for alt in ai_switch.alternatives(data_dir, tried["id"], (cfg.get("PRIVACY") or "local-only").strip().lower(), bool(auto.get("cli_agent_execution_enabled"))):
        t2, m2 = _try_ai_once(data_dir, prompt, system, alt["id"], workflow, {})
        if t2 is not None:
            m2 = dict(m2, fallback_from=tried.get("name") or tried["id"])
            hfcore.log(data_dir, "router", "AI fallback", "%s failed, %s answered" % (m2["fallback_from"], m2.get("provider") or alt["id"]))
            return t2, m2
    return text, meta


def _try_ai_once(data_dir, prompt, system="", provider_id=None, workflow="job_analysis", tried=None):
    if provider_id == "deterministic":
        return None, "Deterministic local mode."
    cfg = hfcore.settings(data_dir, hfcore.read_config())
    privacy = (cfg.get("PRIVACY") or "local-only").strip().lower()

    import automation
    import cli_agent_runner
    import usage
    auto = automation.load_automation(data_dir)
    lpol = automation.get_level_policy(auto)
    if not lpol["allow_ai"]:
        return None, "Level 1 (Manual): AI execution disabled by usage level."

    prov = None
    decision = {}
    if provider_id:
        reg = providers.load_registry()
        prov = next((p for p in reg.get("providers", []) if p.get("id") == provider_id), None)
        if not prov:
            return None, "Selected provider not found."
        if privacy == "local-only" and not providers.is_trusted_local(prov):
            return None, "Blocked by PRIVACY=local-only."
    else:
        cur_pol = router.get_policy()
        eff_pol = lpol["routing_override"] if (lpol["routing_override"] and cur_pol != "user_selected") else cur_pol
        allow_cli = bool(lpol["allow_cli"] and auto.get("cli_agent_execution_enabled", False))
        decision = router.route_task(
            workflow,
            privacy=privacy,
            escalate=bool(lpol["escalate_complex"]),
            policy=eff_pol,
            allow_cli_agents=allow_cli,
            trigger_source="user",
        )
        if decision.get("mode") in ("model", "cli_agent") and decision.get("provider"):
            prov = decision["provider"]
        elif decision.get("mode") == "error":
            return None, decision.get("reason") or "Routing blocked."

    if not prov:
        return None, decision.get("reason") or "Running in deterministic local mode."
    if tried is not None:
        tried.update(id=prov.get("id"), name=prov.get("name"))

    if prov.get("type") == "cli_agent":
        if not auto.get("cli_agent_execution_enabled", False):
            return None, "CLI agent execution is disabled in Automation settings."
        full_prompt = (system + "\n\n" + prompt).strip() if system else prompt
        cres = cli_agent_runner.run_agent_prompt(
            prov.get("provider") or "",
            full_prompt,
            mode="text_only",
            model=prov.get("model") or None,
        )
        if not cres.get("ok"):
            providers.record_execution_outcome(prov.get("id"), False, cres.get("error") or "CLI agent execution failed.")
            return None, cres.get("error") or "CLI agent execution failed."
        providers.record_execution_outcome(prov.get("id"), True)
        cu = cres.get("usage") or {}
        usage.record_execution(data_dir, {
            "task": "Recipe: " + workflow,
            "workflow": workflow,
            "provider_id": prov.get("id", ""),
            "provider_name": prov.get("name", prov.get("provider", "")),
            "integration_type": "cli_agent",
            "model": prov.get("model", ""),
            "status": "ok",
            "duration_ms": cres.get("duration_ms", 0),
            "input_tokens": cu.get("input_tokens"),
            "output_tokens": cu.get("output_tokens"),
            "cached_tokens": cu.get("cached_tokens"),
            "reported_cost_usd": cu.get("reported_cost_usd"),
            "usage_source": cu.get("usage_source", cres.get("usage_source", "unavailable")),
            "routing_policy": decision.get("policy", ""),
            "summary": "Recipe %s via CLI agent" % workflow,
        })
        return cres["output"], {"provider": prov.get("name"), "model": prov.get("model"), "usage": cu}

    try:
        txt, u = llm.ask_with_usage(prompt, system=system, cfg=cfg, max_tokens=700, provider_obj=prov)
        usage.record_execution(data_dir, {
            "task": "Recipe: " + workflow,
            "workflow": workflow,
            "provider_id": prov.get("id", ""),
            "provider_name": prov.get("name", prov.get("provider", "")),
            "integration_type": prov.get("type", "local"),
            "model": prov.get("model", ""),
            "status": "ok",
            "duration_ms": u.get("duration_ms", 0),
            "input_tokens": u.get("input_tokens"),
            "output_tokens": u.get("output_tokens"),
            "cached_tokens": u.get("cached_tokens"),
            "usage_source": u.get("usage_source", "unavailable"),
            "routing_policy": decision.get("policy", ""),
            "summary": "Recipe %s via %s" % (workflow, prov.get("name", "model")),
        })
        providers.record_execution_outcome(prov.get("id"), True)
        return txt, {"provider": prov.get("name"), "model": prov.get("model"), "usage": u}
    except Exception as e:
        providers.record_execution_outcome(prov.get("id"), False, str(e))
        return None, str(e)


def _match_tracker_row(rows, text, company_hint="", role_hint=""):
    low = (text or "").lower()
    best_idx, best_score, best_row = -1, 0, None
    for idx, row in enumerate(rows):
        co = (row.get("company") or "").strip()
        ro = (row.get("role") or "").strip()
        sc = 0
        if company_hint and co.lower() == company_hint.strip().lower():
            sc += 5
        elif co and len(co) > 2 and co.lower() in low:
            sc += 4
        if role_hint and ro.lower() == role_hint.strip().lower():
            sc += 4
        elif ro and len(ro) > 3:
            words = [w for w in re.split(r"\W+", ro.lower()) if len(w) > 3]
            hits = sum(1 for w in words if w in low)
            if hits:
                sc += min(3, hits)
        if sc > best_score:
            best_score = sc
            best_idx = idx
            best_row = row
    return best_idx, best_row, best_score


def _run_record_update(data_dir, params, provider_id=None):
    text = str((params or {}).get("text") or "").strip()
    if not text:
        return {"ok": False, "error": "Please paste an email or message to analyse."}
    _, rows = _read_tracker_rows(data_dir)
    low = text.lower()

    # Deterministic signal extraction
    proposed_outcome = ""
    proposed_status = ""
    rationale = []
    evidence = ""

    patterns = [
        ("rejected", "rejected", r"(unfortunately|regret to inform|not moving forward|other candidates|decided not to proceed|no seguiremos|hemos decidido no continuar|descartad)"),
        ("interview", "interview", r"(invite you to|schedule an interview|next stage|hiring manager|technical interview|entrevista|agendar una llamada)"),
        ("offer", "offer", r"(pleased to offer|formal offer|offer letter|oferta formal|propuesta económica)"),
        ("screen", "screen", r"(introductory call|recruiter screen|15-minute|30-minute chat|charla inicial)"),
    ]
    for st, out, pat in patterns:
        m = re.search(pat, low)
        if m:
            proposed_status = st
            proposed_outcome = out
            start = max(0, m.start() - 40)
            end = min(len(text), m.end() + 60)
            evidence = text[start:end].strip().replace("\n", " ")
            rationale.append(f"Matched signal phrase for '{out}'.")
            break

    if not proposed_outcome:
        proposed_status = "applied"
        proposed_outcome = "heard-back"
        evidence = text[:120].strip().replace("\n", " ")
        rationale.append("No rejection/interview keyword matched; classified as general reply (heard-back).")

    # Extract date if present (YYYY-MM-DD) else today
    dm = re.search(r"\b(20\d{2}-\d{2}-\d{2})\b", text)
    outcome_date = dm.group(1) if dm else date.today().isoformat()

    idx, row, score = _match_tracker_row(rows, text)
    proposals = []
    if row and score >= 3:
        before = {
            "status": row.get("status", ""),
            "outcome": row.get("outcome", ""),
            "date_outcome": row.get("date_outcome", ""),
            "notes": row.get("notes", ""),
        }
        note_addition = f"[{outcome_date}] Update: {proposed_outcome}. Evidence: \"{evidence[:120]}\""
        new_notes = (before["notes"] + " | " + note_addition).strip(" |")
        after = {
            "status": proposed_status,
            "outcome": proposed_outcome,
            "date_outcome": outcome_date,
            "notes": new_notes,
        }
        proposals.append({
            "id": "prop-" + uuid.uuid4().hex[:8],
            "kind": "tracker_update",
            "title": f"{row.get('company')} — {row.get('role')}",
            "company": row.get("company", ""),
            "role": row.get("role", ""),
            "row_index": idx,
            "before": before,
            "after": after,
            "confidence": "high" if score >= 5 else "medium",
            "evidence": evidence,
            "rationale": " ".join(rationale),
        })
    else:
        rationale.append("Could not confidently match an existing row in tracker.csv; review before adding.")

    ai_note, ai_meta = _try_ai(
        data_dir,
        f"Summarise the application status change in 2 plain sentences from this message:\n\n{text[:1500]}",
        system="You are Iris, an honest recruitment inbox assistant. Never invent facts.",
        provider_id=provider_id,
        workflow="job_analysis",
    )

    return {
        "ok": True,
        "recipe_id": "record_update_from_text",
        "execution_mode": "hybrid" if ai_note else "deterministic",
        "ai_meta": ai_meta,
        "summary": ai_note or ("Matched 1 application in tracker.csv." if proposals else "No confident tracker match found."),
        "proposals": proposals,
    }


def _run_review_cv(data_dir, params, provider_id=None):
    facts = _read_text(Path(data_dir) / "career-context.md")
    if not facts.strip():
        return {
            "ok": False,
            "error": "career-context.md is empty or missing in your workspace.",
        }
    lines = [ln.strip() for ln in facts.splitlines() if ln.strip()]
    findings = {"mandatory": [], "recommended": [], "optional": []}
    proposals = []

    has_email_or_link = any(k in facts.lower() for k in ("http", "portfolio", "linkedin", "@"))
    if not has_email_or_link:
        findings["mandatory"].append("Add at least one portfolio URL or contact reference to career-context.md.")

    bullets = [ln for ln in lines if ln.startswith(("-", "*"))]
    unquantified = [b for b in bullets if not re.search(r"\d", b)]
    if not bullets:
        findings["mandatory"].append("Structure key achievements as concise bullet points so they can be tailored per role.")
    elif len(unquantified) > len(bullets) * 0.6:
        findings["recommended"].append(
            f"{len(unquantified)} of {len(bullets)} bullet points contain no measurable outcome or scope figure."
        )
        for b in unquantified[:3]:
            proposals.append({
                "id": "cv-" + uuid.uuid4().hex[:8],
                "kind": "cv_improvement",
                "priority": "recommended",
                "section": "Experience bullet",
                "original": b,
                "proposed": b + " [Add confirmed scope/outcome metric]",
                "why": "Concrete scope or outcome helps hiring managers assess impact without guessing.",
                "factcheck_ok": True,
            })

    if len(facts) < 600:
        findings["recommended"].append("career-context.md is short (<600 chars); add confirmed projects, tools, and domain scope.")
    else:
        findings["optional"].append("Consider grouping older roles concisely so recent leadership/craft evidence leads.")

    ai_text, ai_meta = _try_ai(
        data_dir,
        "Review these confirmed career facts for clarity and missing evidence. Suggest up to 3 concise improvements without inventing any numbers, dates, or roles.\n\n" + facts[:2500],
        system="You are Milo, a factual CV editor. Never fabricate achievements, metrics, or dates.",
        provider_id=provider_id,
        workflow="cv_tailoring",
    )
    if ai_text:
        fc = cv_factcheck.check(ai_text, facts)
        if not fc.get("ok"):
            findings["recommended"].append("AI review flagged unconfirmed claims by fact-check; review carefully.")

    return {
        "ok": True,
        "recipe_id": "review_improve_cv",
        "execution_mode": "hybrid" if ai_text else "deterministic",
        "ai_meta": ai_meta,
        "summary": ai_text or f"Checked {len(bullets)} confirmed bullet points in career-context.md.",
        "findings": findings,
        "proposals": proposals,
    }


def _run_select_case_studies(data_dir, params, provider_id=None):
    opp = (params or {}).get("opportunity") or {}
    company = str(opp.get("company") or (params or {}).get("company") or "")
    role = str(opp.get("role") or (params or {}).get("role") or "")
    notes = str(opp.get("notes") or "")
    target_tokens = {w for w in re.split(r"\W+", (role + " " + notes).lower()) if len(w) > 3}

    hooks = _parse_hooks(data_dir)
    ranked = []
    for h in hooks:
        blob = " ".join(str(v or "") for v in h.values()).lower()
        overlap = [t for t in target_tokens if t in blob]
        ranked.append({
            "title": h.get("title") or h.get("hook") or h.get("project") or "Case study",
            "claim": h.get("claim") or h.get("evidence") or h.get("outcome") or "",
            "score": len(overlap),
            "matched_terms": overlap[:6],
        })
    ranked.sort(key=lambda x: x["score"], reverse=True)
    top = ranked[:5]
    proposals = []
    if top and company:
        lead = top[0]["title"]
        proposals.append({
            "id": "pf-" + uuid.uuid4().hex[:8],
            "kind": "tracker_portfolio",
            "title": f"Set portfolio lead for {company}",
            "company": company,
            "role": role,
            "before": {"portfolio_lead": opp.get("portfolio_lead", "")},
            "after": {"portfolio_lead": lead},
            "rationale": f"Highest keyword overlap ({top[0]['score']} terms) with {role or company}.",
        })

    return {
        "ok": True,
        "recipe_id": "select_case_studies",
        "execution_mode": "deterministic",
        "summary": f"Ranked {len(top)} case studies from hooks.csv for {company or 'target role'}." if hooks else "No hooks.csv entries found yet; add confirmed stories in Proof.",
        "case_studies": top,
        "proposals": proposals,
    }


def _run_pipeline_analytics(data_dir, recipe_id):
    _, rows = _read_tracker_rows(data_dir)
    total = len(rows)
    applied_rows = [r for r in rows if hfcore.is_applied_record(r)]
    inbound_rows = [r for r in rows if hfcore.is_inbound_opportunity(r)]
    applied = len(applied_rows)
    inbound = len(inbound_rows)
    heard_rows = [r for r in rows if hfcore.reached_response(r) and (hfcore.is_applied_record(r) or hfcore.is_inbound_opportunity(r))]
    heard_applied = [r for r in applied_rows if hfcore.reached_response(r)]
    heard = len(heard_rows)
    inter_rows = [r for r in rows if hfcore.reached_interview(r) and (hfcore.is_applied_record(r) or hfcore.is_inbound_opportunity(r))]
    inter = len(inter_rows)
    offers = sum(1 for r in rows if hfcore.reached_offer(r) and (hfcore.is_applied_record(r) or hfcore.is_inbound_opportunity(r)))

    today_dt = date.today()
    overdue = []
    for r in applied_rows:
        st = (r.get("status") or "").lower()
        out = (r.get("outcome") or "").lower()
        if st in ("applied", "screen") and out in ("", "no-response"):
            da = (r.get("date_applied") or "").strip()
            try:
                d = datetime.strptime(da[:10], "%Y-%m-%d").date()
                age = (today_dt - d).days
                if age >= 21:
                    overdue.append({"company": r.get("company"), "role": r.get("role"), "days": age})
            except ValueError:
                pass

    app_to_resp = round(100.0 * len(heard_applied) / applied, 1) if applied else None
    resp_to_int = round(100.0 * inter / heard, 1) if heard else None

    bottleneck = "Insufficient applied data."
    if applied > 0:
        if app_to_resp is not None and app_to_resp < 15:
            bottleneck = f"Application to response ({len(heard_applied)}/{applied} = {app_to_resp}%) is the primary bottleneck."
        elif resp_to_int is not None and resp_to_int < 25:
            bottleneck = f"Response to interview ({inter}/{heard} = {resp_to_int}%) is the primary bottleneck."
        else:
            bottleneck = "Pipeline conversions are balanced relative to current sample size."

    return {
        "ok": True,
        "recipe_id": recipe_id,
        "execution_mode": "deterministic",
        "summary": bottleneck,
        "metrics": {
            "total_logged": total,
            "applied": applied,
            "inbound": inbound,
            "heard_back": heard,
            "heard_from_applied": len(heard_applied),
            "interviews": inter,
            "offers": offers,
            "app_to_response_pct": app_to_resp,
            "response_to_interview_pct": resp_to_int,
            "overdue_followups_21d": len(overdue),
        },
        "proposals": [],
    }


def _run_interview_recipe(data_dir, recipe_id, params, provider_id=None):
    opp = (params or {}).get("opportunity") or {}
    company = str(opp.get("company") or "Target company")
    role = str(opp.get("role") or "Target role")
    cv_ver = str(opp.get("cv_version") or "Not tagged")
    pf_lead = str(opp.get("portfolio_lead") or "Not tagged")
    stage = str((params or {}).get("stage") or "General interview")
    notes = str((params or {}).get("notes") or "")

    facts = _read_text(Path(data_dir) / "career-context.md")
    hooks = _parse_hooks(data_dir)

    if recipe_id == "debrief_interview":
        if not notes.strip():
            return {"ok": False, "error": "Please enter your interview notes to structure a debrief."}
        today_str = date.today().isoformat()
        prop = {
            "id": "deb-" + uuid.uuid4().hex[:8],
            "kind": "tracker_update",
            "title": f"Interview debrief — {company}",
            "company": company,
            "role": role,
            "before": {"notes": opp.get("notes", "")},
            "after": {"notes": ((opp.get("notes", "") + f" | [{today_str}] Debrief: {notes.strip()[:240]}").strip(" |"))},
            "rationale": "Preserves your interview notes on the canonical tracker row.",
        }
        return {
            "ok": True,
            "recipe_id": recipe_id,
            "execution_mode": "deterministic",
            "summary": f"Prepared structured debrief note for {company} ({role}).",
            "proposals": [prop],
        }

    prompt = (
        f"Prepare { 'practice questions' if recipe_id == 'practice_interview' else 'a concise interview brief' } "
        f"for {role} at {company} (stage: {stage}). CV used: {cv_ver}. Portfolio lead: {pf_lead}.\n"
        f"Confirmed career facts:\n{facts[:1800]}"
    )
    ai_text, ai_meta = _try_ai(
        data_dir,
        prompt,
        system="You are Echo, an interview preparation coach. Ground every talking point strictly in confirmed facts.",
        provider_id=provider_id,
        workflow="job_analysis",
    )

    talking_points = [
        f"Role & Company: {role} at {company} ({stage})",
        f"CV version linked: {cv_ver}",
        f"Portfolio lead linked: {pf_lead}",
    ]
    if hooks:
        talking_points.append("Confirmed proof points available: " + ", ".join((h.get("title") or h.get("hook") or "Story") for h in hooks[:3]))

    return {
        "ok": True,
        "recipe_id": recipe_id,
        "execution_mode": "hybrid" if ai_text else "deterministic",
        "ai_meta": ai_meta,
        "summary": ai_text or f"Grounded brief assembled for {company} · {role}.",
        "talking_points": talking_points,
        "proposals": [],
    }


def _run_draft_followup(data_dir, params):
    opp = (params or {}).get("opportunity") or {}
    company = str(opp.get("company") or "").strip()
    role = str(opp.get("role") or "").strip()
    applied = str(opp.get("date_applied") or "").strip()
    tone = str((params or {}).get("tone") or "check")
    if not company:
        return {"ok": False, "error": "Select an application to draft a follow-up."}

    if tone == "close":
        draft = (
            f"Hello,\n\nI applied for the {role} role at {company}" + (f" on {applied}" if applied else "") +
            " and wanted to check if the role is still open. If it has been filled, no problem, and thank you for considering me."
        )
    else:
        draft = (
            f"Hello,\n\nI applied for the {role} role at {company}" + (f" on {applied}" if applied else "") +
            " and wanted to check where things stand. I remain interested and happy to share any additional details."
        )

    today_str = date.today().isoformat()
    prop = {
        "id": "fu-" + uuid.uuid4().hex[:8],
        "kind": "tracker_update",
        "title": f"Record follow-up sent — {company}",
        "company": company,
        "role": role,
        "before": {"notes": opp.get("notes", "")},
        "after": {"notes": ((opp.get("notes", "") + f" | [{today_str}] Follow-up sent").strip(" |"))},
        "rationale": "Records the follow-up date on the tracker row after you send the message.",
    }
    return {
        "ok": True,
        "recipe_id": "draft_followup",
        "execution_mode": "deterministic",
        "summary": draft,
        "proposals": [prop],
    }


def run_recipe(data_dir, recipe_id, params=None, provider_id=None):
    recipe = get_recipe(recipe_id)
    if not recipe:
        return {"ok": False, "error": f"Unknown recipe: {recipe_id}"}
    params = params or {}

    # Task-backed workflows (long-running / CLI-capable)
    if recipe_id in ("discover_opportunities", "analyze_job", "evaluate_fit", "prepare_application"):
        wf = recipe["workflow_id"]
        opp = params.get("opportunity") or {}
        task_params = {
            "company": params.get("company") or opp.get("company") or "",
            "role": params.get("role") or opp.get("role") or "",
            "url": params.get("url") or opp.get("url") or "",
            "text": params.get("text") or params.get("job_text") or "",
            "job_text": params.get("job_text") or params.get("text") or "",
            "provider_id": provider_id or "",
        }
        try:
            task = automation.TASKS.start_task(data_dir, wf, task_params, trigger_source="user")
            return {"ok": True, "recipe_id": recipe_id, "mode": "task", "task": task}
        except RuntimeError as e:
            return {"ok": False, "error": str(e)}

    if recipe_id == "record_update_from_text":
        return _run_record_update(data_dir, params, provider_id=provider_id)
    if recipe_id == "review_improve_cv":
        return _run_review_cv(data_dir, params, provider_id=provider_id)
    if recipe_id == "select_case_studies":
        return _run_select_case_studies(data_dir, params, provider_id=provider_id)
    if recipe_id in ("review_pipeline", "analyze_bottlenecks"):
        return _run_pipeline_analytics(data_dir, recipe_id)
    if recipe_id in ("prepare_interview_brief", "practice_interview", "debrief_interview"):
        return _run_interview_recipe(data_dir, recipe_id, params, provider_id=provider_id)
    if recipe_id == "draft_followup":
        return _run_draft_followup(data_dir, params)
    if recipe_id == "reflect_search_strategy":
        pipe = _run_pipeline_analytics(data_dir, recipe_id)
        m = pipe["metrics"]
        q = str(params.get("question") or "").strip()
        summary = (
            f"Current snapshot: {m['applied']} applied, {m['heard_back']} responses, {m['interviews']} interviews. "
            + pipe["summary"]
            + (" Focus question: " + q if q else " Question: Which single change in role focus or CV framing would test your strongest hypothesis this week?")
        )
        return {"ok": True, "recipe_id": recipe_id, "execution_mode": "deterministic", "summary": summary, "metrics": m, "proposals": []}

    return {"ok": False, "error": f"No handler for recipe: {recipe_id}"}


def apply_recipe_proposals(data_dir, recipe_id, approved_items):
    """Apply user-confirmed/edited proposals safely using locked tracker_cli/hfcore."""
    data_dir = Path(data_dir)
    if not isinstance(approved_items, list):
        return {"ok": False, "error": "approved_items must be a list."}

    applied = []
    for item in approved_items:
        kind = item.get("kind")
        if kind in ("tracker_update", "tracker_portfolio"):
            company = str(item.get("company") or "").strip()
            role = str(item.get("role") or "").strip()
            after = item.get("after") or {}
            if not company or not isinstance(after, dict):
                continue
            tracker_path = data_dir / "tracker.csv"
            with hfcore.locked_file(tracker_path):
                head, rows = _read_tracker_rows(data_dir)
                target = None
                for r in rows:
                    if (r.get("company") or "").strip().lower() == company.lower():
                        if not role or (r.get("role") or "").strip().lower() == role.lower():
                            target = r
                            break
                if target is None:
                    continue
                for k, v in after.items():
                    if v is not None:
                        if k not in head:
                            head.append(k)
                        target[k] = str(v)
                hfcore.latch_milestones(target, event_date=after.get("date_outcome"))
                for col in hfcore.MILESTONE_COLS:
                    if target.get(col) and col not in head:
                        head.append(col)
                hfcore.backup_tracker(data_dir, "recipe")
                tmp = tracker_path.with_suffix(".csv.tmp")
                with tmp.open("w", encoding="utf-8", newline="") as f:
                    w = csv.DictWriter(f, fieldnames=head)
                    w.writeheader()
                    w.writerows(rows)
                tmp.replace(tracker_path)
            hfcore.log(data_dir, "recipe", f"applied {recipe_id}", f"{company} ({role})")
            applied.append({"company": company, "role": role, "kind": kind})
        elif kind == "cv_improvement":
            note_file = data_dir / "reports" / "cv-proposals-accepted.md"
            note_file.parent.mkdir(parents=True, exist_ok=True)
            entry = f"\n- [{date.today().isoformat()}] ({item.get('section', 'CV')}): {item.get('proposed', '')}\n"
            with hfcore.locked_file(note_file):
                existing = _read_text(note_file)
                note_file.write_text(existing + entry, encoding="utf-8")
            hfcore.log(data_dir, "craft", "accepted cv proposal", str(item.get("section") or "CV"))
            applied.append({"section": item.get("section"), "kind": kind})

    return {"ok": True, "applied_count": len(applied), "applied": applied}
