#!/usr/bin/env python3
"""Work with any chat, free ones included, by copy and paste.

hireframe writes a text you paste into ChatGPT, Gemini, Claude or any other chat.
The chat answers in a fixed format. You paste the answer back (in the dashboard or
with `hireframe chat import`), check it, and hireframe saves the files.

Two packs:
- onboarding: your CV becomes confirmed facts (career-context.md), your gates
  (profile.yml) and a first list of places to look (sources.csv).
- job: for one listing, a headline and summary for your CV, up to three of your
  hooks, and draft answers. The fact check runs on what comes back.

Nothing is sent anywhere by this module. You choose what to paste and where.
Standard library only.
"""
import csv
import io
import re
import subprocess
import sys
import tempfile
from datetime import date, datetime
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hfcore  # noqa: E402

REPO = Path(__file__).resolve().parent.parent
MARK = re.compile(r"^\s*[*_`#>\s]*={3,}\s*([A-Za-z0-9_.\-]+)\s*={3,}[*_`\s]*$")
SOURCE_HEAD = ["enabled", "type", "name", "target", "notes"]
ONBOARD_FILES = ("career-context.md", "profile.yml", "sources.csv")
JOB_BLOCKS = ("headline", "summary", "hooks", "answers.md")


def _tpl(name):
    try:
        return (REPO / "templates" / name).read_text(encoding="utf-8").strip()
    except OSError:
        return ""


def _read(path, limit=None):
    try:
        t = Path(path).read_text(encoding="utf-8")
    except OSError:
        return ""
    return t[:limit] if limit else t


# ---------------- prompts ----------------
ONBOARD_EN = """You are helping me set up hireframe, a careful job search tool that runs on my own computer.
Your job: turn my CV and my answers into three small text files. Rules you must follow:
- Use only what I tell you or what is in my CV. Never invent a fact, a number, a date, a skill or a language.
- When something is missing, ask me. A blank is safe. A guess is not.
- Ask one question at a time, in {lang}. Keep questions short.
- Never write anything that sounds better than the truth.

Steps:
1. Ask me to paste or attach my CV. Read it.
2. Go through it section by section (roles with dates, what I did, tools, education, languages). Show what you understood in a few lines and ask me to confirm or fix it.
3. Ask about my search: the job titles I want, remote or hybrid or office, where I live, the countries or regions where I can work without sponsorship, my languages and level, and any company I will never work for.
4. Suggest 10 to 20 places to look for my kind of work in my region: company career pages on Greenhouse, Lever or Ashby (give the company slug from the URL), and job feeds (RSS). If you can search the web, check each one exists. If you cannot, say so next to it.
5. When I say "done", answer with ONLY the three files below, each between marker lines exactly like this, with nothing before or after:

=== career-context.md ===
(the file)
=== profile.yml ===
(the file)
=== sources.csv ===
(the file)
=== end ===

Formats to follow (examples, replace everything with my real data):

--- career-context.md example ---
{cc}

--- profile.yml example ---
{prof}

--- sources.csv example (keep this header line; enabled is yes, no or manual; type is greenhouse, lever, ashby, rss, remotive, remoteok or browser) ---
{src}

Start now with step 1."""

ONBOARD_ES = """Me vas a ayudar a configurar hireframe, una herramienta de búsqueda de empleo cuidadosa que funciona en mi ordenador.
Tu tarea: convertir mi CV y mis respuestas en tres archivos de texto pequeños. Reglas que debes cumplir:
- Usa solo lo que yo te diga o lo que esté en mi CV. Nunca inventes un dato, una cifra, una fecha, una habilidad ni un idioma.
- Si falta algo, pregúntame. Un hueco es seguro. Una suposición no.
- Haz una sola pregunta cada vez, en {lang}. Preguntas cortas.
- Nunca escribas algo que suene mejor que la verdad.

Pasos:
1. Pídeme que pegue o adjunte mi CV. Léelo.
2. Repásalo sección por sección (puestos con fechas, qué hice, herramientas, formación, idiomas). Enséñame en pocas líneas lo que has entendido y pídeme que lo confirme o lo corrija.
3. Pregúntame por mi búsqueda: los puestos que quiero, remoto, híbrido u oficina, dónde vivo, los países o regiones donde puedo trabajar sin patrocinio, mis idiomas y nivel, y las empresas en las que nunca trabajaría.
4. Propón de 10 a 20 sitios donde buscar mi tipo de trabajo en mi región: páginas de empleo de empresas en Greenhouse, Lever o Ashby (con el identificador de la empresa que sale en la URL) y fuentes RSS de ofertas. Si puedes buscar en internet, comprueba que existen. Si no puedes, dilo al lado de cada una.
5. Cuando te diga "listo", responde SOLO con los tres archivos de abajo, cada uno entre líneas de marca exactamente así, sin nada antes ni después:

=== career-context.md ===
(el archivo)
=== profile.yml ===
(el archivo)
=== sources.csv ===
(el archivo)
=== end ===

Formatos a seguir (son ejemplos, cambia todo por mis datos reales; deja los nombres de los campos en inglés):

--- ejemplo de career-context.md ---
{cc}

--- ejemplo de profile.yml ---
{prof}

--- ejemplo de sources.csv (mantén la línea de cabecera; enabled es yes, no o manual; type es greenhouse, lever, ashby, rss, remotive, remoteok o browser) ---
{src}

Empieza ya con el paso 1."""

JOB_EN = """Help me apply to one job. Use only the facts and hooks below. Never invent a fact, number, date, tool, skill or language. If the job asks for something I do not have, say it plainly in the answers, do not hide it.

MY FACTS (the only source of truth):
{facts}

MY HOOKS (true details already confirmed; use at most three that fit this job, by id):
{hooks}

THE JOB: {role} at {company} ({location})
Link: {url}
{desc}

Write, in {lang}:
- headline: one line for the top of my CV, under 15 words.
- summary: my CV summary for this job, under 90 words, plain and specific.
- hooks: the ids of the hooks you used, comma separated (or "none").
- answers.md: a short cover note (under 120 words), then draft answers to the questions this kind of application usually asks (why this company, a project I led end to end). Mark anything I must check with [check].

Answer with ONLY these blocks, between marker lines exactly like this:

=== headline ===
=== summary ===
=== hooks ===
=== answers.md ===
=== end ==="""

JOB_ES = """Ayúdame a presentarme a una oferta. Usa solo los datos y ganchos de abajo. Nunca inventes un dato, cifra, fecha, herramienta, habilidad ni idioma. Si la oferta pide algo que no tengo, dilo claro en las respuestas, no lo escondas.

MIS DATOS (la única fuente de verdad):
{facts}

MIS GANCHOS (detalles reales ya confirmados; usa como mucho tres que encajen con esta oferta, por su id):
{hooks}

LA OFERTA: {role} en {company} ({location})
Enlace: {url}
{desc}

Escribe, en {lang}:
- headline: una línea para lo alto de mi CV, de menos de 15 palabras.
- summary: el resumen de mi CV para esta oferta, de menos de 90 palabras, claro y concreto.
- hooks: los id de los ganchos que has usado, separados por comas (o "none").
- answers.md: una carta corta (menos de 120 palabras) y borradores de respuesta a las preguntas que suele tener este tipo de candidatura (por qué esta empresa, un proyecto que lideré de principio a fin). Marca con [revisar] lo que yo deba comprobar.

Responde SOLO con estos bloques, entre líneas de marca exactamente así (los nombres de los bloques en inglés):

=== headline ===
=== summary ===
=== hooks ===
=== answers.md ===
=== end ==="""

NO_DESC = {
    "en": "(The job description is not in my files. If you can open links, read it there. If not, ask me to paste it before you answer.)",
    "es": "(La descripción de la oferta no está en mis archivos. Si puedes abrir enlaces, léela ahí. Si no, pídeme que la pegue antes de responder.)",
}


def lang_of(data):
    cfg = hfcore.read_config()
    return "es" if (hfcore.settings(data, cfg).get("LANG") or cfg.get("LANG")) == "es" else "en"


def onboarding_prompt(data=None, lang="en"):
    tmpl = ONBOARD_ES if lang == "es" else ONBOARD_EN
    return tmpl.format(lang="español" if lang == "es" else "English",
                       cc=_tpl("career-context.example.md"), prof=_tpl("profile.example.yml"), src=_tpl("sources.example.csv"))


def confirmed_hooks(data):
    rows = hfcore.read_csv(Path(data) / "hooks.csv")
    ok = [r for r in rows if (r.get("status") or "").strip() in ("drafted", "placed")]
    return ok


def find_job(data, url=None, index=None):
    """A listing from today's shortlist, shortlist.csv or candidates.csv, with its description when stored."""
    data = Path(data)
    pools = []
    try:
        import json
        pools.append((json.loads((data / "today.json").read_text(encoding="utf-8")) or {}).get("top") or [])
    except (OSError, ValueError):
        pass
    pools.append(hfcore.read_csv(data / "shortlist.csv"))
    cands = hfcore.read_csv(data / "candidates.csv")
    pools.append(cands)
    job = None
    for pool in pools:
        if index is not None and pool and 0 <= index < len(pool):
            job = dict(pool[index])
            break
        if url:
            job = next((dict(j) for j in pool if (j.get("url") or "") == url), None)
            if job:
                break
    if job and not job.get("text"):
        c = next((c for c in cands if c.get("url") and c.get("url") == job.get("url")), None)
        if c and c.get("text"):
            job["text"] = c["text"]
    return job


def job_prompt(data, job, lang="en"):
    data = Path(data)
    facts = _read(data / "career-context.md", 14000) or "(no career-context.md yet: run the onboarding first)"
    hooks = confirmed_hooks(data)
    htxt = "\n".join("%s: %s (fits: %s)" % (h.get("id"), h.get("hook"), h.get("role_fit", "")) for h in hooks) or "(none yet)"
    desc = (job.get("text") or "").strip()
    desc = ("Description:\n" if lang == "en" else "Descripción:\n") + desc[:7000] if desc else NO_DESC[lang]
    tmpl = JOB_ES if lang == "es" else JOB_EN
    return tmpl.format(facts=facts, hooks=htxt, role=job.get("role", ""), company=job.get("company", ""),
                       location=job.get("location", "") or "-", url=job.get("url", ""), desc=desc,
                       lang="español" if lang == "es" else "English")


# ---------------- parsing ----------------
def parse_blocks(text):
    """Split a chat answer into {name: content}. Accepts the marker lines with or without markdown around them,
    and strips a code fence inside a block."""
    blocks, name, buf = {}, None, []
    for line in (text or "").replace("\r\n", "\n").split("\n"):
        m = MARK.match(line)
        if m:
            if name and name.lower() != "end":
                blocks[name] = _clean(buf)
            name, buf = m.group(1), []
            if name.lower() == "end":
                name = None
            continue
        if name:
            buf.append(line)
    if name and name.lower() != "end":
        blocks[name] = _clean(buf)
    return blocks


def _clean(lines):
    t = "\n".join(lines).strip()
    m = re.match(r"^```[^\n]*\n(.*?)\n?```$", t, re.S)
    return (m.group(1) if m else t).strip()


def check_onboarding(blocks):
    """Problems a person should see before saving. Empty list means it looks complete."""
    probs = []
    for f in ONBOARD_FILES:
        if not (blocks.get(f) or "").strip():
            probs.append("missing: %s" % f)
    if blocks.get("profile.yml"):
        try:
            y = hfcore._mini_yaml(blocks["profile.yml"])
            if not isinstance(y, dict) or not y.get("target_roles"):
                probs.append("profile.yml has no target_roles")
        except Exception as e:  # noqa: BLE001
            probs.append("profile.yml could not be read: %s" % str(e)[:80])
    if blocks.get("sources.csv"):
        rows = list(csv.DictReader(io.StringIO(blocks["sources.csv"])))
        if not rows or not set(SOURCE_HEAD[:4]) <= set((rows[0] or {}).keys()):
            probs.append("sources.csv needs the header enabled,type,name,target,notes")
    return probs


# ---------------- saving ----------------
def _backup(path, tag):
    if path.exists():
        b = path.with_name("%s.before-%s-%s%s" % (path.stem, tag, datetime.now().strftime("%Y-%m-%d-%H%M"), path.suffix))
        b.write_bytes(path.read_bytes())
        return b.name
    return None


def merge_sources(data, new_rows, tag="chat"):
    """Append rows whose (type, target) are not in sources.csv yet. Returns how many were added."""
    p = Path(data) / "sources.csv"
    old = hfcore.read_csv(p)
    have = {((r.get("type") or "").strip().lower(), (r.get("target") or "").strip().lower()) for r in old}
    add = []
    for r in new_rows:
        k = ((r.get("type") or "").strip().lower(), (r.get("target") or "").strip().lower())
        if not k[0] or not k[1] or k in have:
            continue
        have.add(k)
        add.append({h: (r.get(h) or "").strip() for h in SOURCE_HEAD})
    if add:
        _backup(p, tag)
        hfcore.write_csv(p, old + add, SOURCE_HEAD)
    return len(add)


def save_onboarding(data, blocks):
    data = Path(data)
    out = {"written": [], "backups": [], "sources_added": 0, "problems": check_onboarding(blocks)}
    with hfcore.locked_files([data / "career-context.md", data / "profile.yml"]):
        for f in ("career-context.md", "profile.yml"):
            txt = (blocks.get(f) or "").strip()
            if not txt:
                continue
            b = _backup(data / f, "chat")
            if b:
                out["backups"].append(b)
            hfcore.write_text_atomic(data / f, txt + "\n")
            out["written"].append(f)
    if blocks.get("sources.csv"):
        rows = list(csv.DictReader(io.StringIO(blocks["sources.csv"])))
        out["sources_added"] = merge_sources(data, rows)
    hfcore.log(data, "chat", "onboarding saved", "%s; %d sources added" % (", ".join(out["written"]) or "nothing", out["sources_added"]), "career-context.md")
    return out


def slug(s):
    s = re.sub(r"[^A-Za-z0-9]+", "", (s or "").title())
    return s[:40] or "Company"


def factcheck(data, text):
    """Run cv_factcheck on text against career-context.md plus the confirmed hooks. Returns (ok, lines)."""
    data = Path(data)
    facts = _read(data / "career-context.md") + "\n" + "\n".join(h.get("hook", "") for h in confirmed_hooks(data))
    with tempfile.TemporaryDirectory() as d:
        fp, cp = Path(d) / "facts.md", Path(d) / "cv.md"
        fp.write_text(facts, encoding="utf-8")
        cp.write_text(text, encoding="utf-8")
        r = subprocess.run([sys.executable, str(REPO / "scripts" / "cv_factcheck.py"), "--facts", str(fp), "--cv", str(cp)],
                           capture_output=True, text=True)
    lines = [l for l in (r.stdout or "").splitlines() if l.startswith(("ERROR", "REVIEW"))]
    return r.returncode == 0, lines


def save_job(data, job, blocks):
    data = Path(data)
    day = date.today().isoformat()
    name = slug(job.get("company"))
    (data / "cv").mkdir(exist_ok=True)
    cv_name = "CV-%s-%s.md" % (name, day)
    ans_name = "answers-%s-%s.md" % (name, day)
    used = [h.strip() for h in re.split(r"[,\s]+", blocks.get("hooks") or "") if re.fullmatch(r"h\d+", h.strip() or "")]
    cv_txt = "# %s, %s\n\n%s\n\n## Headline\n%s\n\n## Summary\n%s\n\nHooks used: %s\n" % (
        job.get("company", ""), job.get("role", ""), job.get("url", ""), blocks.get("headline", "").strip(),
        blocks.get("summary", "").strip(), ", ".join(used) or "none")
    (data / "cv" / cv_name).write_text(cv_txt, encoding="utf-8")
    (data / "cv" / ans_name).write_text((blocks.get("answers.md") or "").strip() + "\n", encoding="utf-8")
    ok, lines = factcheck(data, blocks.get("headline", "") + "\n" + blocks.get("summary", "") + "\n" + (blocks.get("answers.md") or ""))
    if used:
        hp = data / "hooks.csv"
        with hfcore.locked_file(hp):
            rows = hfcore.read_csv(hp)
            if rows:
                head = list(rows[0].keys())
                for r in rows:
                    if r.get("id") in used:
                        r["placed_in"] = "; ".join(x for x in [r.get("placed_in", ""), cv_name] if x)
                        r["status"] = "placed"
                _backup(hp, "chat")
                hfcore.write_csv(hp, rows, head)
    hfcore.log(data, "chat", "CV text and answers saved", "%s, %s; hooks %s; fact check %s" % (
        job.get("company"), job.get("role"), ", ".join(used) or "none", "ok" if ok else "flagged"), "cv/" + cv_name)
    return {"cv": "cv/" + cv_name, "answers": "cv/" + ans_name, "hooks": used, "factcheck_ok": ok, "factcheck": lines}


# ---------------- sources from a link ----------------
def source_from_url(name, url):
    """Guess the feed type from a link someone pastes. Anything unknown becomes a manual browser source."""
    u = (url or "").strip()
    pats = [("greenhouse", r"greenhouse\.io/(?:embed/job_board\?for=)?([A-Za-z0-9_-]+)"),
            ("lever", r"jobs\.lever\.co/([A-Za-z0-9_-]+)"),
            ("ashby", r"jobs\.ashbyhq\.com/([A-Za-z0-9_.%-]+)")]
    for kind, rx in pats:
        m = re.search(rx, u)
        if m:
            return {"enabled": "yes", "type": kind, "name": name or m.group(1), "target": m.group(1), "notes": "added from the dashboard"}
    if re.search(r"(\.rss|\.xml|/feed/?|/rss/?)(\?|$)", u):
        return {"enabled": "yes", "type": "rss", "name": name or u, "target": u, "notes": "added from the dashboard"}
    return {"enabled": "manual", "type": "browser", "name": name or u, "target": u,
            "notes": "added from the dashboard; needs an agent with a browser, or set up an email alert there (docs/job-alerts.md)"}
