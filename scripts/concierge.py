#!/usr/bin/env python3
"""Nora's front desk: the conversation around the work. Standard library only, Python 3.8+.

receptionist.py turns a request into a plan and runs it. This module handles everything a person
says to a colleague that is not a plan: hello, what can you do, how is it going, here is my CV,
my portfolio is this one, only remote please, use Claude, open settings. It needs no model.

`say` returns None when the message is a job for the planner. Every fact is proposed on a card and
saved only after the person presses the button. The thread is kept in chat.json in the private folder.
"""
import json
import re
import uuid
from datetime import date, datetime
from pathlib import Path

import ai_switch
import automation
import cv_import
import hfcore
import profile_store
import receptionist
import review_queue
import source_finder
import task_store

KEEP = 60


def _t(lang, en, es):
    return es if lang == "es" else en


def _p(s):
    return source_finder.plain(s)


# ---------------------------------------------------------------- thread
def _path(data_dir):
    return Path(data_dir) / "chat.json"


def thread(data_dir):
    try:
        d = json.loads(_path(data_dir).read_text(encoding="utf-8"))
        return [t for t in d.get("turns", []) if isinstance(t, dict)]
    except (OSError, ValueError, AttributeError):
        return []


def turn(who, text="", card=None, actions=None, plan_id=""):
    t = {"id": "t-" + uuid.uuid4().hex[:10], "at": datetime.now().strftime("%Y-%m-%d %H:%M"), "who": who, "text": text}
    if card:
        t["card"] = card
    if actions:
        t["actions"] = actions
    if plan_id:
        t["plan_id"] = plan_id
    return t


def append(data_dir, *turns):
    p = _path(data_dir)
    with hfcore.locked_file(p):
        cur = thread(data_dir)
        for t in turns:
            pid = t.get("plan_id")
            if pid:  # one plan is one answer: a repeat moves down, with the question that asked for it
                k = next((i for i, x in enumerate(cur) if x.get("plan_id") == pid), None)
                if k is not None:
                    asked = k > 0 and cur[k - 1].get("who") == "you" and len(cur) - 1 > k and cur[k - 1].get("text") == cur[-1].get("text")
                    del cur[k - 1 if asked else k:k + 1]
            if t.get("card"):  # only the latest card of a kind can still be answered
                for x in cur:
                    if (x.get("card") or {}).get("type") == t["card"]["type"] and not x["card"].get("done"):
                        x["card"]["done"] = "replaced"
            cur.append(t)
        hfcore.write_text_atomic(p, json.dumps({"turns": cur[-KEEP:]}, ensure_ascii=False, indent=1) + "\n")
    return list(turns)


def close_card(data_dir, kind, result):
    p = _path(data_dir)
    with hfcore.locked_file(p):
        cur = thread(data_dir)
        for t in cur:
            if (t.get("card") or {}).get("type") == kind and not t["card"].get("done"):
                t["card"]["done"] = result
        hfcore.write_text_atomic(p, json.dumps({"turns": cur}, ensure_ascii=False, indent=1) + "\n")


def reset(data_dir):
    """Start a new conversation. The old one moves to logs/, nothing is deleted."""
    p = _path(data_dir)
    with hfcore.locked_file(p):
        if p.exists():
            dst = Path(data_dir) / "logs" / ("chat-%s.json" % datetime.now().strftime("%Y-%m-%d-%H%M%S"))
            dst.parent.mkdir(parents=True, exist_ok=True)
            p.replace(dst)
    return []


# ---------------------------------------------------------------- what is going on
def _yes(v):
    return str(v or "").strip().lower() in ("1", "true", "yes")


def _worth(data_dir, top):
    """How many of today's best reach the score needed to prepare them, so the button never leads to a refusal."""
    lim = float((automation.load_automation(data_dir).get("constraints") or {}).get("min_score_threshold") or 3.5)
    n = 0
    for t in top:
        try:
            n += float(t.get("score") or 0) >= lim
        except (TypeError, ValueError):
            pass
    return n


def snapshot(data_dir):
    data_dir = Path(data_dir)
    rows = hfcore.read_csv(data_dir / "tracker.csv")
    applied = [r for r in rows if r.get("date_applied")]
    interviews = [r for r in rows if _yes(r.get("reached_interview")) or r.get("date_interview") or (r.get("outcome") or "").strip().lower() == "interview"]
    answered = [r for r in applied if r.get("date_responded") or _yes(r.get("reached_response")) or r.get("outcome")]
    today = date.today()
    quiet = []
    for r in applied:
        d = hfcore.parse_date(r.get("date_applied"))
        if d and not r.get("outcome") and (r.get("status") or "").lower() != "closed" and (today - d).days >= 14:
            quiet.append(r)
    try:
        tj = json.loads((data_dir / "today.json").read_text(encoding="utf-8")) or {}
    except (OSError, ValueError):
        tj = {}
    prof = profile_store.load_profile(data_dir)
    try:
        queue = review_queue.list_items(data_dir, "ready_for_review")
    except (OSError, ValueError, KeyError, TypeError):
        queue = []
    tasks = task_store.load_tasks(data_dir)["tasks"]
    retried = {t.get("parent_task_id") for t in tasks if t.get("parent_task_id")}
    return {
        "tracked": len(rows), "applied": len(applied), "answered": len(answered), "interviews": len(interviews), "quiet": quiet, "top": (tj.get("top") or [])[:5], "searched": tj.get("generated") or tj.get("date") or "",
        "worth": _worth(data_dir, tj.get("top") or []), "queue": queue, "running": [t for t in tasks if t.get("status") == "running"], "drafts": [t for t in tasks if t.get("status") == "paused_for_approval" and t.get("id") not in retried and (t.get("approval") or {}).get("state", "pending") == "pending"],
        "proposals": sum(1 for f in ("proposals.csv", "fit-proposals.csv") for r in hfcore.read_csv(data_dir / f) if (r.get("status") or "pending").strip().lower() == "pending"),
        "name": prof.get("name") or "", "roles": prof.get("target_roles") or [], "ready": bool(prof.get("name") and prof.get("target_roles")), "profile": prof,
    }


def _n(lang, n, one_en, many_en, one_es, many_es):
    return "%d %s" % (n, _t(lang, one_en if n == 1 else many_en, one_es if n == 1 else many_es))


def needs_you(data_dir, lang, snap=None, ai=None):
    """At most three things only the person can do, most useful first. Each has one button."""
    s = snap or snapshot(data_dir)
    out = []

    def add(kind, title, detail, label, **action):
        out.append({"kind": kind, "title": title, "detail": detail, "action": dict(action, label=label)})
    if not s["ready"]:
        return []  # the conversation itself is asking for the CV
    if s["queue"]:
        q = s["queue"][0]
        more = len(s["queue"]) - 1
        add("submit", _t(lang, "Check and submit: %s", "Revisa y envía: %s") % (q.get("company") or q.get("role") or ""),
            (q.get("role") or "") + (_t(lang, ", and %d more ready", " y %d más listas") % more if more else ""), _t(lang, "Review", "Revisar"), href="#today")
    if s["drafts"]:
        d = s["drafts"][0]
        add("draft", _t(lang, "Read a draft before it goes further", "Lee un borrador antes de seguir"), d.get("target_label") or "", _t(lang, "Read it", "Leerlo"), act="office-review-draft", id=d.get("id"))
    if s["quiet"]:
        q = s["quiet"][0]
        add("followup", _t(lang, "Follow up with %s", "Escribe a %s") % (q.get("company") or ""), _t(lang, "No answer in two weeks", "Dos semanas sin respuesta") + (_t(lang, ", %d in total", ", %d en total") % len(s["quiet"]) if len(s["quiet"]) > 1 else ""),
            _t(lang, "See follow-ups", "Ver seguimientos"), href="#followups")
    if s["proposals"]:
        add("proposals", _n(lang, s["proposals"], "change to confirm", "changes to confirm", "cambio por confirmar", "cambios por confirmar"), _t(lang, "Found in your email or in a fit check", "Encontrados en tu correo o al revisar el encaje"), _t(lang, "Look", "Ver"), href="#inbox")
    if ai is not None and not ai.get("choice"):
        add("ai", _t(lang, "Choose an AI", "Elige una IA"), _t(lang, "Optional. Without one, CVs and answers use fixed rules.", "Opcional. Sin ella, los CV y las respuestas usan reglas fijas."), _t(lang, "Choose", "Elegir"), act="ai-open")
    return out[:3]


def status_reply(data_dir, lang, s=None):
    s = s or snapshot(data_dir)
    if not s["tracked"]:
        return turn("nora", _t(lang, "You have not started yet, so there is nothing to report. The first search takes a minute.", "Todavía no has empezado, así que no hay nada que contar. La primera búsqueda tarda un minuto."),
                    actions=[{"label": _t(lang, "Find jobs for me", "Busca ofertas para mí"), "say": _t(lang, "Find new jobs that fit me", "Busca ofertas nuevas que encajen conmigo")}] if s["ready"] else [{"label": _t(lang, "Add my CV", "Añadir mi CV"), "act": "home-attach"}])
    parts = [_t(lang, "%d jobs looked at, %d applied to.", "%d ofertas vistas, %d candidaturas enviadas.") % (s["tracked"], s["applied"])]
    if s["applied"]:
        parts.append(_t(lang, "%s, %s.", "%s, %s.") % (_n(lang, s["answered"], "answer", "answers", "respuesta", "respuestas"), _n(lang, s["interviews"], "interview", "interviews", "entrevista", "entrevistas")))
        if s["applied"] >= 10 and not s["interviews"]:
            parts.append(_t(lang, "Ten or more applications without an interview usually points to the CV or to the kind of job, so it is worth looking at why.", "Diez o más candidaturas sin entrevista suele apuntar al CV o al tipo de oferta. Merece la pena mirar por qué."))
    if s["queue"]:
        parts.append(_n(lang, len(s["queue"]), "application is ready for you to check.", "applications are ready for you to check.", "candidatura lista para que la revises.", "candidaturas listas para que las revises."))
    acts = []
    if s["queue"]:
        acts.append({"label": _t(lang, "Review them", "Revisarlas"), "href": "#today"})
    if s["applied"] >= 5 and not s["interviews"]:
        acts.append({"label": _t(lang, "Why no interviews?", "¿Por qué no hay entrevistas?"), "say": _t(lang, "Why am I not getting interviews?", "¿Por qué no consigo entrevistas?")})
    if s["quiet"]:
        acts.append({"label": _t(lang, "See who to follow up with", "Ver a quién escribir"), "href": "#followups"})
    acts.append({"label": _t(lang, "Full numbers", "Todos los números"), "href": "#overview"})
    return turn("nora", " ".join(parts), actions=acts[:3])


# ---------------------------------------------------------------- understanding, without a model
NAV = [
    ("#settings", ("settings", "preferences", "ajustes", "configuracion", "preferencias")),
    ("#opportunities", ("jobs", "opportunities", "job list", "ofertas", "oportunidades", "lista de ofertas")),
    ("#craft", ("cv", "cvs", "my cv", "resume", "portfolio", "documents", "curriculum", "mi cv", "portafolio", "documentos")),
    ("#followups", ("follow ups", "followups", "follow up", "seguimientos", "seguimiento")),
    ("#tracker", ("tracker", "applications", "my applications", "registro", "candidaturas", "mis candidaturas", "tabla")),
    ("#dashboard", ("dashboard", "panel", "tablero")),
    ("#board", ("board", "kanban")),
    ("#activity", ("activity", "history", "log", "actividad", "historial")),
    ("#today", ("today", "shortlist", "hoy", "seleccion")),
    ("#prepare", ("interviews", "interview prep", "preparation", "entrevistas", "preparacion")),
    ("#overview", ("metrics", "numbers", "stats", "statistics", "metricas", "numeros", "estadisticas")),
    ("#office", ("office", "workspace", "team", "oficina", "equipo")),
    ("#steady", ("steady", "wellbeing", "bienestar")),
]
_NAV_VERB = r"(?:open|go to|show me|show|take me to|see|abre|abrir|ve a|ir a|vamos a|muestrame|ensename|llevame a|ver)"
_WORK_VERB = re.compile(r"\b(find|search|look for|compare|prepare|draft|write|adapt|tailor|analy[sz]e|review|busca\w*|encuentra|compara\w*|prepara\w*|escribe|redacta|adapta\w*|analiza\w*|revisa\w*|apply|postula\w*|solicita\w*)\b")
_CUR = {"k": 1000, "mil": 1000}


def _nav(p):
    m = re.match(r"^(?:please |por favor )?%s (?:the |my |your |mis |mi |los |las |la |el |tus |tu )?(.+?)(?: please| por favor| page| screen| pagina| pantalla)?$" % _NAV_VERB, p)
    if not m:
        return ""
    want = m.group(1).strip()
    return next((h for h, names in NAV if want in names), "")


def _role_and_place(msg):
    """"I'm a nurse in Valencia" -> (nurse, Valencia, Spain). The role is only used when it is a known kind of work."""
    m = re.search(r"(?:\bi am an?|\bi'm an?|\bi work as an?|\bsoy|\btrabajo (?:como|de)|\bi(?:'m| am) looking for (?:an? )?|\bi want (?:an?|to work as an?)|\bbusco (?:trabajo|empleo) (?:como|de)|\bquiero trabajar (?:como|de))\s+(.+)", msg, re.I)
    if not m:
        return "", ""
    rest = re.split(r"[.;!?\n]|\s+(?:looking|searching|and|with|who|but|y|con|que|pero|buscando|busco)\s+", m.group(1), maxsplit=1)[0]
    rest = re.sub(r"\s+(?:jobs?|work|role|roles|position|positions|trabajo|empleo)\b.*$", "", rest, flags=re.I)
    bits = re.split(r"\s+(?:in|from|based in|en|de(?= [A-ZÁÉÍÓÚÑ]))\s+", rest, maxsplit=1)
    role = re.sub(r"^(?:an?|un|una|the)\s+", "", bits[0].strip(" ,"), flags=re.I)
    place = bits[1].strip(" ,") if len(bits) > 1 else ""
    if not role or len(role.split()) > 6 or source_finder.family_of(role)["id"] == "general":
        return "", ""
    return role[:1].upper() + role[1:], place if source_finder.country_of(place) else ""


def _money(p):
    m = re.search(r"(?:above|over|more than|at least|from|minimum(?: of)?|min|mas de|por encima de|minimo(?: de)?|al menos|desde|a partir de)\s*(?:eur|usd|gbp)?\s*(\d{2,3}(?:[ .,]?\d{3})?)\s*(k|mil)?\b", p)
    if not m:
        return 0
    v = int(re.sub(r"\D", "", m.group(1)))
    v = v * 1000 if m.group(2) or v < 1000 else v
    return v if 8000 <= v <= 900000 else 0


def preferences(msg, prof):
    """Changes to the search the person asked for: [{field, label, from, to}]. Nothing is saved here."""
    p = _p(msg)
    out = {}
    if re.search(r"\b(only|just|solo|solamente|unicamente)\b.{0,20}\b(remote|remoto|teletrabajo|from home|desde casa)\b|\b(remote|remoto) (only|solamente)\b|\b(fully|100) remote\b", p):
        out["work_mode"] = "remote_only"
    elif re.search(r"\b(hybrid|hibrido)\b", p) and re.search(r"\b(ok|fine|too|also|or|tambien|o|vale|acepto)\b", p):
        out["work_mode"] = "remote_or_hybrid"
    elif re.search(r"\b(on site|onsite|in person|presencial|office)\b.{0,16}\b(ok|fine|too|also|tambien|vale)\b|\bany (?:mode|format)\b|\b(tambien|also) (?:presencial|on site|onsite)\b", p):
        out["work_mode"] = "any"
    pay = _money(p)
    if pay:
        out["salary_expectation"] = "%s%s" % ("$" if "$" in msg else "£" if "£" in msg else "€", format(pay, ","))
    m = re.search(r"\b(?:never apply to|do(?:n't| not) apply to|never show me|hide|block|avoid|no me ensenes|nunca (?:me )?(?:apliques|postules) (?:a|en)|no quiero trabajar en|evita|bloquea|descarta siempre)\s+(.+)$", msg.strip(" .!"), re.I)
    if m and len(m.group(1)) <= 60:
        out["never_apply"] = (prof.get("never_apply") or []) + [m.group(1).strip()]
    place = re.search(r"\b(?:jobs?|work|roles?|trabajos?|empleos?|ofertas?|remote|remoto|only|solo)\b.*?\b(?:in|en)\s+([A-Za-zÁÉÍÓÚÑáéíóúñü ]{3,30})", msg)
    if place and out:
        c = source_finder.country_of(place.group(1))
        if c and c["label"] not in (prof.get("eligible_regions") or []):
            out["eligible_regions"] = [c["label"]] + [r for r in (prof.get("eligible_regions") or []) if r != c["label"]]
    fresh = not prof.get("fingerprints", {}).get("profile.yml")  # defaults are not choices the person made
    return {k: v for k, v in out.items() if v != prof.get(k) or fresh}


LABELS = {"work_mode": ("Way of working", "Modalidad"), "salary_expectation": ("Pay you want", "Sueldo que buscas"), "never_apply": ("Companies to avoid", "Empresas a evitar"), "eligible_regions": ("Where you can work", "Dónde puedes trabajar"),
          "target_roles": ("Job titles", "Puestos"), "location": ("Where you live", "Dónde vives")}
MODES = {"remote_only": ("Remote only", "Solo remoto"), "remote_or_hybrid": ("Remote or hybrid", "Remoto o híbrido"), "any": ("Remote, hybrid or on-site", "Remoto, híbrido o presencial")}


def _show(field, v, lang):
    if field == "work_mode":
        return MODES.get(v, (v, v))[lang == "es"]
    return ", ".join(v) if isinstance(v, list) else str(v or "")


def prefs_card(changes, prof, lang):
    return {"type": "prefs", "changes": [{"field": k, "label": LABELS[k][lang == "es"], "from": _show(k, prof.get(k), lang), "to": _show(k, v, lang), "value": v} for k, v in changes.items() if k in LABELS]}


def _looks_like_cv(msg):
    if len(msg) < 350 or msg.count("\n") < 6:
        return False
    return len({k for k in (cv_import.heading(x) for x in msg.split("\n")) if k}) >= 2


def profile_card(draft):
    return dict(draft, type="profile")


def cv_turn(draft, lang):
    f, miss = draft["fields"], draft["missing"]
    if draft.get("conflicts"):
        text = _t(lang, "I read your CV. Some details differ from what you told me before, so check those first.", "He leído tu CV. Algunos datos no coinciden con lo que me dijiste antes: mira esos primero.")
    elif miss:
        text = _t(lang, "I read your CV and copied what I found. A few things were not in it, so please fill them in.", "He leído tu CV y he copiado lo que he encontrado. Faltan un par de cosas: complétalas, por favor.")
    else:
        text = _t(lang, "I read your CV. This is what I will use for every application, so fix anything that is wrong.", "He leído tu CV. Esto es lo que usaré en cada candidatura, así que corrige lo que esté mal.")
    return turn("nora", text, card=profile_card(draft)) if f else None


def welcome(data_dir, lang, s):
    first = (s["name"].split() or [""])[0]
    if not s["ready"]:
        return turn("nora", _t(lang, "Hi, I'm Nora. Drop your CV here and my team will find jobs that fit, adapt your CV for each one and fill in the forms. You press submit, always.",
                               "Hola, soy Nora. Suelta aquí tu CV y mi equipo buscará ofertas que encajen, adaptará tu CV a cada una y rellenará los formularios. Enviar lo haces siempre tú."),
                    actions=[{"label": _t(lang, "Choose my CV", "Elegir mi CV"), "act": "home-attach", "primary": True}, {"label": _t(lang, "I don't have one", "No tengo uno"), "say": _t(lang, "I don't have a CV", "No tengo CV")}])
    if s["running"]:
        return turn("nora", _t(lang, "Welcome back%s. The team is working on something right now.", "Hola de nuevo%s. El equipo está trabajando en algo ahora mismo.") % (", " + first if first else ""))
    acts = [{"label": _t(lang, "Find new jobs", "Busca ofertas nuevas"), "say": _t(lang, "Find new jobs that fit me", "Busca ofertas nuevas que encajen conmigo"), "primary": not s["worth"]}]
    if s["worth"]:
        n = min(3, s["worth"])
        acts.insert(0, {"label": _t(lang, "Prepare my best %d" % n, "Prepara mis %d mejores" % n) if n > 1 else _t(lang, "Prepare my best match", "Prepara la mejor"), "say": _t(lang, "Prepare applications for my %d best matches" % n, "Prepara candidaturas para mis %d mejores ofertas" % n), "primary": True})
    acts.append({"label": _t(lang, "How is it going?", "¿Cómo va todo?"), "say": _t(lang, "How is my search going?", "¿Cómo va mi búsqueda?")})
    return turn("nora", _t(lang, "Hi%s. What shall we do?", "Hola%s. ¿Qué hacemos?") % (" " + first if first else ""), actions=acts)


HELP_EN = "I run a small team. Scout searches job sites and checks each listing against what you want. Milo adapts your CV and drafts answers from your real experience. Piper keeps track of follow-ups, Echo helps you prepare interviews and Iris keeps the records tidy.\n\nJust tell me what you want in your own words. You can also paste a job link, or drop a new CV."
HELP_ES = "Llevo un equipo pequeño. Scout busca en webs de empleo y comprueba cada oferta con lo que quieres. Milo adapta tu CV y redacta respuestas a partir de tu experiencia real. Piper lleva los seguimientos, Echo te ayuda con las entrevistas e Iris mantiene todo ordenado.\n\nDime lo que quieres con tus palabras. También puedes pegar el enlace de una oferta o soltar un CV nuevo."
PRIV_EN = "Your CV, answers and history are files in a folder on this computer. Hireframe has no account and no server.\n\nOne thing to know: if you choose an online AI such as Claude or Gemini, the parts it needs for a task are sent to that company. With a local AI, or none, that text stays here."
PRIV_ES = "Tu CV, tus respuestas y tu historial son archivos en una carpeta de este ordenador. Hireframe no tiene cuentas ni servidor.\n\nUna cosa importante: si eliges una IA en línea, como Claude o Gemini, lo que necesite para cada tarea se envía a esa empresa. Con una IA local, o sin IA, ese texto no sale de aquí."
SUB_EN = "No. I fill in the form and stop. You read it and press submit yourself. I also never send messages, sign in or create accounts for you."
SUB_ES = "No. Relleno el formulario y me paro. Tú lo lees y pulsas enviar. Tampoco mando mensajes, inicio sesión ni creo cuentas por ti."


def say(data_dir, message, lang="en"):
    """Answer a message here, or return None when it is work for the planner."""
    msg = str(message or "").strip()
    lang = receptionist.detect_lang(msg, lang)
    p = _p(msg.replace("'", " ").replace("’", " "))
    words = p.split()

    if _looks_like_cv(msg):
        try:
            return cv_turn(cv_import.stage(data_dir, "", text=msg), lang)
        except cv_import.ImportProblem:
            return None

    if len(words) <= 4 and re.match(r"^(hi|hello|hey|hola|buenas|buenos dias|buenas tardes|good (?:morning|afternoon|evening)|hey nora|hola nora|hi nora|hello nora)$", p):
        return welcome(data_dir, lang, snapshot(data_dir))
    if len(words) <= 5 and re.match(r"^(thanks?|thank you|thx|gracias|muchas gracias|perfect|perfecto|great|genial|ok|okay|vale)( nora| so much| a lot)?$", p):
        return turn("nora", _t(lang, "Any time. Tell me when you want something else.", "De nada. Dime cuando quieras algo más."))
    if len(words) <= 10 and re.search(r"^(help|ayuda|help me|ayudame)$|what (can|do) you do|how (does|do) (this|it|you) work|que (puedes|sabes) hacer|como (funciona|funcionas)|para que sirves|who are you|quien eres", p):
        s = snapshot(data_dir)
        return turn("nora", _t(lang, HELP_EN, HELP_ES), actions=welcome(data_dir, lang, s).get("actions"))
    if len(words) <= 16 and re.search(r"\b(is|are|esta|estan|donde)\b.*\b(my|mis|mi) (data|information|cv|files|datos|informacion|archivos)\b.*\b(private|safe|secure|stored|go|kept|privad\w+|segur\w+|guard\w+)|\bprivacy\b$|^privacidad$|where (is|does) my (data|cv)|donde (estan|se guardan|van) mis datos", p):
        return turn("nora", _t(lang, PRIV_EN, PRIV_ES), actions=[{"label": _t(lang, "See which AI I use", "Ver qué IA uso"), "act": "ai-open"}])
    if len(words) <= 16 and re.search(r"\b(do|will|can|would) you (automatically )?(submit|send|apply)\b.*|\b(envias|enviaras|mandas|presentas|aplicas) (tu|por mi|automatic\w+|las? candidaturas?|sol[oa])\b", p) and not re.search(r"\b(top|best|mejores|please|por favor)\b", p):
        return turn("nora", _t(lang, SUB_EN, SUB_ES))
    if re.search(r"\b(how is|how s|how are|how goes)\b.*\b(search|going|applications|job hunt)\b|\bhow am i doing\b|\b(what s|whats|what is) (new|the status|my status)\b|^status$|\bany news\b|\bcomo (va|van|voy)\b|\bhay novedades\b|^novedades$|\bque hay de nuevo\b|^resumen$|^estado$", p) and len(words) <= 12:
        return status_reply(data_dir, lang)

    if re.search(r"\bneeds? (my attention|me)\b|\bwaiting for me\b|\bnecesita\w* (mi atencion|de mi)\b|\bpendiente de mi\b|\bque tengo pendiente\b", p) and not _WORK_VERB.search(p):
        items = needs_you(data_dir, lang)
        if not items:
            return turn("nora", _t(lang, "Nothing right now. I will show it here when something does.", "Nada por ahora. Cuando haya algo, te lo enseño aquí."))
        return turn("nora", " ".join("%s%s." % (i["title"], " (%s)" % i["detail"] if i["detail"] else "") for i in items), actions=[i["action"] for i in items])
    if re.search(r"\bfollow(ing)? ?up\b|\bseguimiento\b", p) and re.search(r"\b(who|whom|quien|quienes|should i|deberia)\b", p):
        s = snapshot(data_dir)
        if not s["quiet"]:
            return turn("nora", _t(lang, "Nobody yet. I suggest it when two weeks go by without an answer.", "A nadie todavía. Te aviso cuando pasen dos semanas sin respuesta."))
        names = ", ".join(q.get("company") or "" for q in s["quiet"][:5])
        return turn("nora", _t(lang, "No answer in two weeks or more: %s.", "Dos semanas o más sin respuesta: %s.") % names, actions=[{"label": _t(lang, "Write the messages", "Escribir los mensajes"), "href": "#followups", "primary": True}])
    if re.search(r"\b(interviews|entrevistas)\b", p) and re.search(r"\b(why|por que)\b", p):
        s = snapshot(data_dir)
        if s["applied"] < 5:
            return turn("nora", _t(lang, "I can see %s in your tracker. With fewer than five I would only be guessing at the reason.", "Veo %s en tu registro. Con menos de cinco solo podría adivinar el motivo.")
                        % _n(lang, s["applied"], "application sent", "applications sent", "candidatura enviada", "candidaturas enviadas"), actions=welcome(data_dir, lang, s).get("actions"))

    href = _nav(p)
    if href:
        return turn("nora", _t(lang, "Here it is.", "Aquí lo tienes."), actions=[{"label": _t(lang, "Open", "Abrir"), "href": href, "go": True}])

    if len(words) <= 14 and (re.search(r"\b(switch|change|use|try|usa|usar|cambia|cambiar|pon|prueba)\b.*\b(ai|ia|model|modelo|claude|codex|chatgpt|gemini|ollama|opencode|mistral|lm studio|llama|provider|proveedor|local)\b", p)
                             or re.search(r"\b(which|what|que|cual)\b.*\b(ai|ia|model|modelo)\b", p) or re.search(r"^(no ai|without ai|sin ia)$", p)) and not re.search(r"\bcv\b|\bcarta\b|\bletter\b", p):
        pid = ai_switch.match_name(p) if re.search(r"\b(switch|change|use|try|usa|usar|cambia|cambiar|pon|prueba)\b", p) else ""
        if pid.startswith("missing:"):
            return turn("nora", _t(lang, "I could not find that one on this computer. These are your options.", "No lo encuentro en este ordenador. Estas son tus opciones."), card={"type": "ai"})
        return turn("nora", _t(lang, "Pick the one you want. You can change it whenever you like.", "Elige la que quieras. Puedes cambiarla cuando te apetezca."), card={"type": "ai", "suggest": pid})

    m = re.search(r"(https?://[^\s<>\"']+|(?<![@\w])(?:[a-z0-9-]+\.)+[a-z]{2,10}(?:/[^\s]*)?)", msg, re.I)
    if m and re.search(r"\b(portfolio|portafolio|website|web site|my site|mi web|my web|mi sitio|mi pagina)\b", p):
        return portfolio_turn(data_dir, m.group(1).rstrip(".,)"), lang)

    if re.search(r"\b(do not|don t|dont|no) (have|tengo) (a |an |un |mi |my )?(cv|resume|curriculum)\b", p):
        blank = {"filename": "", "read_with": "", "fields": {"name": "", "email": "", "phone": "", "current_role": "", "location": "", "target_roles": [], "skills": [], "languages": []}, "missing": ["name", "current_role", "location"], "years_from": "",
                 "conflicts": {}, "experience": "", "education": "", "is_word": False, "had_profile": False}
        prof = profile_store.load_profile(data_dir)
        for k in blank["fields"]:
            blank["fields"][k] = prof.get(k) or blank["fields"][k]
        return turn("nora", _t(lang, "No problem. These basics are enough to start searching. I will ask about your experience before I write a CV.", "No pasa nada. Con estos datos ya puedo buscar. Antes de escribir un CV te preguntaré por tu experiencia."), card=profile_card(blank))

    if _WORK_VERB.search(p) and not re.search(r"\b(never|don t|do not|nunca|no me)\b", p):
        return None

    prof = profile_store.load_profile(data_dir)
    role, place = _role_and_place(msg)
    if role and len(words) <= 30:
        if prof.get("name") and prof.get("target_roles"):
            ch = {"target_roles": [role]} if [role] != prof["target_roles"] else {}
            if place and _p(place) != _p(prof.get("location")):
                ch["location"] = place
            ch.update(preferences(msg, prof))
            if ch:
                return turn("nora", _t(lang, "Shall I search for this from now on?", "¿Busco esto a partir de ahora?"), card=prefs_card(ch, prof, lang))
        else:
            f = {"name": prof.get("name") or "", "email": prof.get("email") or "", "phone": prof.get("phone") or "", "current_role": role, "location": place, "target_roles": [role], "skills": prof.get("skills") or [], "languages": prof.get("languages") or []}
            f.update({k: v for k, v in preferences(msg, prof).items() if k in ("work_mode", "salary_expectation")})
            return turn("nora", _t(lang, "Good, I can start with that. Add your name so your CVs carry it, or drop your CV and I will fill in the rest.", "Bien, con eso puedo empezar. Añade tu nombre para que salga en tus CV, o suelta tu CV y completo yo el resto."),
                        card=profile_card({"filename": "", "read_with": "", "fields": f, "missing": [k for k in ("name", "location") if not f[k]], "years_from": "", "conflicts": {}, "experience": "", "education": "", "is_word": False, "had_profile": False}))
    ch = preferences(msg, prof) if len(words) <= 24 else {}
    if ch:
        return turn("nora", _t(lang, "I will use this in every search. Is it right?", "Lo usaré en todas las búsquedas. ¿Es correcto?"), card=prefs_card(ch, prof, lang))
    return None


def portfolio_turn(data_dir, url, lang):
    try:
        r = cv_import.read_portfolio(url)
    except cv_import.ImportProblem as e:
        return turn("nora", str(e))
    prof = profile_store.load_profile(data_dir)
    card = {"type": "portfolio", "url": r["url"], "title": r["title"], "description": r["description"], "projects": r["projects"], "same": _p(prof.get("portfolio")) == _p(r["url"])}
    if r["needs_browser"]:
        text = _t(lang, "I opened it, but the site loads its content with JavaScript and there was almost nothing to read. I can still save the address for your applications.", "La he abierto, pero carga el contenido con JavaScript y casi no había texto. Aun así puedo guardar la dirección para tus candidaturas.")
    elif r["projects"]:
        text = _t(lang, "I found %d pages that look like projects. Keep the ones you want me to use in applications.", "He encontrado %d páginas que parecen proyectos. Deja marcadas las que quieras usar en tus candidaturas.") % len(r["projects"])
    else:
        text = _t(lang, "I read the page but found no project links on it. I can save the address for your applications.", "He leído la página, pero no hay enlaces a proyectos. Puedo guardar la dirección para tus candidaturas.")
    return turn("nora", text, card=card)


# ---------------------------------------------------------------- saving what was confirmed
def confirm_profile(data_dir, fields, lang="en"):
    first = not (Path(data_dir) / "automation.json").exists()
    res = cv_import.confirm(data_dir, fields)
    if first:  # filling a form always stops before Submit, so a new workspace can do it when asked
        automation.save_automation(data_dir, {"permissions": {"fill_application_forms": "ask"}})
    close_card(data_dir, "profile", "saved")
    src = res["sources"]
    fams = ", ".join(src["families"][lang if lang in ("en", "es") else "en"]).lower()
    parts = [_t(lang, "Saved. ", "Guardado. ")]
    if src["feeds"]:
        parts.append(_t(lang, "Scout will read %d job feeds for %s%s.", "Scout leerá %d fuentes de empleo de %s%s.") % (src["feeds"], fams, _t(lang, ", open to people in %s", ", abiertas a personas en %s") % src["country"] if src["country"] else ""))
        parts.append(_t(lang, " Most of what can be read automatically is remote work. For jobs near you, these searches are ready to open:", " Casi todo lo que se puede leer automáticamente es trabajo en remoto. Para ofertas cerca de ti, tienes estas búsquedas listas:"))
    else:
        parts.append(_t(lang, "I do not have automatic feeds for that kind of work, so I will not pretend to search. These searches are ready to open, and you can paste me any job link you like:",
                        "No tengo fuentes automáticas para ese tipo de trabajo, así que no voy a fingir que busco. Tienes estas búsquedas listas, y puedes pegarme el enlace de cualquier oferta:"))
    t = turn("nora", "".join(parts), actions=[{"label": s["name"], "href": s["url"], "ext": True} for s in res["search_links"][:4]])
    return t, res


def save_prefs(data_dir, changes, lang="en"):
    """`changes` is {field: value} from the card. Only known fields are accepted."""
    pay = {k: v for k, v in (changes or {}).items() if k in LABELS}
    if not pay:
        raise cv_import.ImportProblem("Nothing to save.")
    if "location" in pay:
        pay["based_in"] = pay["location"]
    prof = profile_store.save_profile(data_dir, pay)
    if "target_roles" in pay or "location" in pay:
        source_finder.ensure_sources(data_dir, prof)
    close_card(data_dir, "prefs", "saved")
    return turn("nora", _t(lang, "Done. It applies from the next search.", "Hecho. Se aplica desde la próxima búsqueda."),
                actions=[{"label": _t(lang, "Search now", "Buscar ahora"), "say": _t(lang, "Find new jobs that fit me", "Busca ofertas nuevas que encajen conmigo"), "primary": True}])


def save_portfolio(data_dir, url, projects, lang="en"):
    prof = profile_store.load_profile(data_dir)
    if _p(prof.get("portfolio")) != _p(url):
        profile_store.save_profile(data_dir, {"portfolio": str(url)[:300]})
    keep = [p for p in projects or [] if isinstance(p, dict) and str(p.get("title") or "").strip()]
    added, kept = [], []
    if keep:
        added, kept = cv_import._append_sections(data_dir, [("Case studies", "\n".join("- %s: %s" % (re.sub(r"\s+", " ", str(p["title"]))[:140], str(p.get("url") or "")[:300]) for p in keep[:20]))])
    hfcore.log(data_dir, "craft", "portfolio saved", "%s, %d project(s) confirmed" % (url, len(keep) if added else 0), "career-context.md")
    close_card(data_dir, "portfolio", "saved")
    if kept:
        return turn("nora", _t(lang, "Saved the address. You already have a list of case studies, so I left it as it was. You can edit it in CV and portfolio.", "Dirección guardada. Ya tenías una lista de casos de estudio, así que no la he tocado. Puedes editarla en CV y portafolio."),
                    actions=[{"label": _t(lang, "Open CV and portfolio", "Abrir CV y portafolio"), "href": "#craft"}])
    return turn("nora", _t(lang, "Saved. Milo will pick from these when a job asks for examples.", "Guardado. Milo elegirá entre estos cuando una oferta pida ejemplos.") if added else _t(lang, "Saved the address.", "Dirección guardada."))


def _short(msg):
    return msg if len(msg) <= 600 else msg[:180].rstrip() + "..."


def handle(data_dir, message, lang="en", auto_execute=True, pick=None):
    """One message in, the turns it produced out. Work goes to the planner; everything else is answered here."""
    msg = str(message or "").strip()
    mine = turn("you", _short(msg))
    reply = None if pick else say(data_dir, msg, lang)
    use = receptionist.detect_lang(msg, lang)
    if reply is None and not pick and not re.search(r"https?://", msg):
        s = snapshot(data_dir)
        if not s["ready"] and not s["tracked"]:
            reply = turn("nora", _t(use, "I can do that once I know you. Drop your CV here, or tell me in one line what you do and where, for example: I'm a nurse in Valencia.",
                                    "Puedo hacerlo en cuanto te conozca. Suelta aquí tu CV, o dime en una línea qué haces y dónde, por ejemplo: soy enfermera en Valencia."),
                         actions=[{"label": _t(use, "Choose my CV", "Elegir mi CV"), "act": "home-attach", "primary": True}])
    if reply is not None:
        append(data_dir, mine, reply)
        return {"ok": True, "turns": [mine, reply]}
    last = next((t["plan_id"] for t in reversed(thread(data_dir)) if t.get("plan_id")), "")
    plan = receptionist.plan_request(data_dir, msg, context=dict({"front_desk": True}, **dict({"parent_plan_id": last} if last else {}, **({"pick": pick} if pick else {}))), lang=use)
    error = ""
    if plan.get("status") == "ready" and any(s.get("workflow_or_recipe") == "daily_scout" for s in plan.get("steps") or []):
        rows = hfcore.read_csv(Path(data_dir) / "sources.csv")
        if not rows or source_finder._template_untouched(rows):  # a role but no feeds yet; a list the person edited is left alone
            source_finder.ensure_sources(data_dir)
    if plan.get("status") == "ready":
        if not auto_execute:
            plan = receptionist.mark_proposed(data_dir, plan["id"]) or plan
        else:
            single = len(plan.get("steps") or []) == 1 and plan["steps"][0].get("kind") == "deterministic_query"
            try:
                plan = receptionist.execute_plan(data_dir, plan["id"], sync=single)
            except RuntimeError as e:  # agents paused
                error = str(e)
    t = turn("nora", error, plan_id=plan["id"])
    append(data_dir, mine, t)
    return {"ok": not error, "turns": [mine, t], "plan": plan}


def _light(plan):
    """The plan without the full text of every job ad, which Home never shows."""
    out = json.loads(json.dumps(plan))
    for st in out.get("steps") or []:
        for c in (st.get("result") or {}).get("candidates") or [] if isinstance(st.get("result"), dict) else []:
            c.pop("text", None)
    return out


def home(data_dir, lang="en"):
    """Everything the Home screen needs in one call."""
    s = snapshot(data_dir)
    ai = ai_switch.status(data_dir, quick=True)
    turns = thread(data_dir)
    plans = {p["id"]: p for p in receptionist.list_plans(data_dir, limit=30)}
    return {
        "turns": turns or [dict(welcome(data_dir, lang, s), id="welcome")], "plans": {t["plan_id"]: _light(plans[t["plan_id"]]) for t in turns if t.get("plan_id") in plans}, "needs_you": needs_you(data_dir, lang, s, ai["current"]),
        "ai": ai, "ready": s["ready"], "name": s["name"],
        "counts": {"tracked": s["tracked"], "applied": s["applied"], "interviews": s["interviews"], "queue": len(s["queue"])},
    }
