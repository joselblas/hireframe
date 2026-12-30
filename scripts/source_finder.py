#!/usr/bin/env python3
"""Pick job sources that match the person's work. Standard library only, Python 3.8+.

Hireframe used to start everyone with design feeds. This module maps a target role to a kind
of work ("family") in English or Spanish, and each family to public feeds that were checked to
answer without a key. It also builds ready-made searches for the big boards that need the
person's own browser (LinkedIn, Indeed, InfoJobs...).

It also tells the title gate which words mean the same job in both languages, so someone who
writes "enfermera" is not shown an empty list because the feed says "nurse".

Nothing here contacts a site. It only decides what sources.csv should contain.
"""
import re
import unicodedata
from pathlib import Path
from urllib.parse import quote, quote_plus

import hfcore

REPO = Path(__file__).resolve().parent.parent


def plain(s):
    s = unicodedata.normalize("NFD", str(s or "").lower())
    return re.sub(r"\s+", " ", re.sub(r"[^a-z0-9+#/ ]+", " ", "".join(c for c in s if unicodedata.category(c) != "Mn"))).strip()


# match: word stems that say "this role belongs here", most specific family first.
# titles: words that mean the same job in a listing title, whichever language it is written in.
# remotive / remoteok / wwr / jobicy: ids those sites use for the category.
FAMILIES = [
    {"id": "design", "label": ("Design", "Diseño"),
     "match": ("product design", "ux", "ui ", "designer", "disenador", "interaction design", "diseno", "art director", "director de arte", "illustrat", "ilustrad"),
     "remotive": "design", "remoteok": "design", "wwr": ["remote-design-jobs"], "jobicy": ["design-multimedia"]},
    {"id": "healthcare", "label": ("Healthcare", "Sanidad"),
     "match": ("nurse", "enfermer", "doctor", "medic", "physician", "clinical", "clinic", "pharmac", "farmac", "physio", "fisioterap", "therapist", "terapeut", "psycholog", "psicolog", "caregiver", "cuidador", "dentist", "odontolog", "health"),
     "titles": (("nurse", "nursing", "enfermera", "enfermero", "rn"), ("pharmacist", "farmaceutica", "farmaceutico"), ("physiotherapist", "physical therapist", "fisioterapeuta"),
                ("psychologist", "psicologa", "psicologo"), ("doctor", "physician", "medico", "medica")),
     "remotive": "medical", "remoteok": "medical", "wwr": [], "jobicy": ["healthcare"]},
    {"id": "data", "label": ("Data and AI", "Datos e IA"),
     "match": ("data scien", "data anal", "data engineer", "analytics", "machine learning", "ml engineer", "business intelligence", "analista de datos", "cientific", "ingeniero de datos", "ingeniera de datos", "ai engineer"),
     "titles": (("data analyst", "analista de datos"), ("data scientist", "cientifico de datos", "cientifica de datos"), ("data engineer", "ingeniero de datos", "ingeniera de datos")),
     "remotive": "data", "remoteok": "data", "wwr": ["remote-programming-jobs"], "jobicy": ["data-science"], "eu": True, "it": True},
    {"id": "qa", "label": ("Quality assurance", "Calidad de software"),
     "match": ("qa ", "tester", "quality assurance", "test engineer", "sdet"),
     "remotive": "qa", "remoteok": "testing", "wwr": ["remote-programming-jobs"], "jobicy": ["qa-testing"], "eu": True, "it": True},
    {"id": "devops", "label": ("DevOps and infrastructure", "DevOps e infraestructura"),
     "match": ("devops", "sre", "site reliability", "sysadmin", "systems admin", "cloud engineer", "platform engineer", "administrador de sistemas", "security engineer", "cybersecur", "ciberseguridad"),
     "remotive": "devops", "remoteok": "devops", "wwr": ["remote-devops-sysadmin-jobs"], "jobicy": ["admin", "cybersecurity"], "eu": True, "it": True},
    {"id": "engineering", "label": ("Software development", "Desarrollo de software"),
     "match": ("software", "developer", "desarrollador", "programador", "programmer", "frontend", "front end", "backend", "back end", "full stack", "fullstack", "web dev", "mobile engineer", "ios ", "android", "engineer", "ingenier"),
     "titles": (("developer", "engineer", "desarrollador", "desarrolladora", "programador", "programadora", "programmer"),),
     "remotive": "software-development", "remoteok": "dev", "wwr": ["remote-programming-jobs", "remote-full-stack-programming-jobs"], "jobicy": ["engineering", "web-app-design"], "eu": True, "it": True},
    {"id": "product", "label": ("Product management", "Gestión de producto"),
     "match": ("product manager", "product owner", "head of product", "product lead", "jefe de producto", "jefa de producto", "director de producto"),
     "titles": (("product manager", "jefe de producto", "jefa de producto"),),
     "remotive": "product", "remoteok": "product manager", "wwr": ["remote-product-jobs"], "jobicy": ["management"], "eu": True},
    {"id": "support", "label": ("Customer support", "Atención al cliente"),
     "match": ("customer support", "customer service", "customer success", "customer care", "help desk", "helpdesk", "technical support", "atencion al cliente", "soporte", "teleoperador"),
     "titles": (("customer support", "customer service", "customer care", "atencion al cliente"), ("customer success", "customer experience"), ("technical support", "help desk", "soporte tecnico")),
     "remotive": "customer-service", "remoteok": "customer support", "wwr": ["remote-customer-support-jobs"], "jobicy": ["supporting", "technical-support"], "eu": True},
    {"id": "marketing", "label": ("Marketing", "Marketing"),
     "match": ("marketing", "seo", "growth", "social media", "community manager", "brand", "content manager", "redes sociales", "paid media", "publicidad"),
     "remotive": "marketing", "remoteok": "marketing", "wwr": ["remote-sales-and-marketing-jobs"], "jobicy": ["marketing", "seo"], "eu": True},
    {"id": "sales", "label": ("Sales", "Ventas"),
     "match": ("sales", "account executive", "account manager", "business development", "ventas", "comercial", "vendedor", "sdr", "bdr"),
     "titles": (("sales", "ventas", "comercial", "account executive"),),
     "remotive": "sales", "remoteok": "sales", "wwr": ["remote-sales-and-marketing-jobs"], "jobicy": ["seller"], "eu": True},
    {"id": "finance", "label": ("Finance and accounting", "Finanzas y contabilidad"),
     "match": ("financ", "account", "contab", "controller", "auditor", "bookkeep", "payroll", "nominas", "tax", "treasury", "tesorer"),
     "titles": (("accountant", "contable", "accounting"), ("financial analyst", "analista financiero", "analista financiera")),
     "remotive": "finance", "remoteok": "finance", "wwr": ["remote-management-and-finance-jobs"], "jobicy": ["accounting-finance"], "eu": True},
    {"id": "hr", "label": ("People and recruiting", "Recursos humanos"),
     "match": ("human resources", "recruit", "talent", "people ops", "people partner", "hr ", "recursos humanos", "rrhh", "seleccion"),
     "titles": (("recruiter", "talent acquisition", "tecnico de seleccion", "tecnica de seleccion"), ("human resources", "recursos humanos", "people operations", "hr")),
     "remotive": "human-resources", "remoteok": "hr", "wwr": ["all-other-remote-jobs"], "jobicy": ["hr"], "eu": True},
    {"id": "legal", "label": ("Legal", "Legal"),
     "match": ("legal", "lawyer", "attorney", "paralegal", "abogad", "compliance", "counsel", "jurid"),
     "titles": (("lawyer", "attorney", "counsel", "abogado", "abogada"),),
     "remotive": "legal", "remoteok": "legal", "wwr": ["all-other-remote-jobs"], "jobicy": ["legal"], "eu": True},
    {"id": "education", "label": ("Education", "Educación"),
     "match": ("teacher", "tutor", "professor", "profesor", "maestr", "docente", "educat", "instructor", "trainer", "formador", "learning design", "instructional"),
     "titles": (("teacher", "profesor", "profesora", "maestro", "maestra", "docente", "tutor"), ("trainer", "formador", "formadora", "instructor")),
     "remotive": "education", "remoteok": "education", "wwr": ["all-other-remote-jobs"], "jobicy": ["education"]},
    {"id": "writing", "label": ("Writing and translation", "Redacción y traducción"),
     "match": ("writer", "copywrit", "editor", "journalist", "translator", "redactor", "periodista", "traductor", "localization"),
     "titles": (("writer", "redactor", "redactora", "copywriter"), ("translator", "traductor", "traductora"), ("journalist", "periodista")),
     "remotive": "writing", "remoteok": "copywriting", "wwr": ["all-other-remote-jobs"], "jobicy": ["copywriting"]},
    {"id": "operations", "label": ("Operations and projects", "Operaciones y proyectos"),
     "match": ("operations", "project manager", "program manager", "scrum", "supply chain", "logistic", "operaciones", "jefe de proyecto", "jefa de proyecto", "gestor de proyecto", "gestora de proyecto", "procurement", "compras"),
     "titles": (("project manager", "jefe de proyecto", "jefa de proyecto", "gestor de proyectos", "gestora de proyectos"), ("operations", "operaciones"), ("logistics", "logistica", "supply chain")),
     "remotive": "project-management", "remoteok": "operations", "wwr": ["remote-management-and-finance-jobs"], "jobicy": ["project-management", "business"], "eu": True},
    {"id": "admin", "label": ("Administration", "Administración"),
     "match": ("administrative", "administrativ", "assistant", "asistente", "secretar", "receptionist", "recepcionista", "office manager", "auxiliar", "data entry", "virtual assist"),
     "titles": (("administrative assistant", "administrativo", "administrativa", "auxiliar administrativo", "auxiliar administrativa", "office assistant"), ("receptionist", "recepcionista"), ("virtual assistant", "asistente virtual")),
     "remotive": "operations", "remoteok": "admin", "wwr": ["all-other-remote-jobs"], "jobicy": ["admin-support"]},
]
GENERAL = {"id": "general", "label": ("General", "General"), "match": (), "remotive": "all-others", "remoteok": "", "wwr": ["all-other-remote-jobs"], "jobicy": []}

SENIORITY = {"senior", "sr", "junior", "jr", "lead", "staff", "principal", "head", "mid", "entry", "level", "of", "de", "del", "la", "el", "and", "y", "the", "in", "en", "i", "ii", "iii",
             "semi", "chief", "intern", "trainee", "becario", "becaria", "remote", "remoto", "freelance", "registered", "certified"}
# Words that say little on their own. They count only when nothing better is left in the role.
WEAK = {"specialist", "especialista", "representative", "representante", "associate", "manager", "coordinator", "coordinador", "coordinadora", "consultant", "consultor", "consultora",
        "officer", "expert", "experto", "experta", "technician", "tecnico", "tecnica", "agent", "agente", "executive", "director", "directora", "analyst", "analista", "assistant"}

# country -> jobicy geo slug, Indeed host, extra local boards (search URL with {q} and {l})
COUNTRIES = [
    ({"spain", "espana", "madrid", "barcelona", "valencia", "sevilla", "seville", "malaga", "bilbao", "zaragoza"}, "spain", "es.indeed.com", "Spain",
     [("InfoJobs", "https://www.infojobs.net/ofertas-trabajo?keyword={q}")]),
    ({"united kingdom", "uk", "england", "scotland", "wales", "london", "manchester"}, "uk", "uk.indeed.com", "United Kingdom", [("Reed", "https://www.reed.co.uk/jobs?keywords={q}")]),
    ({"germany", "deutschland", "alemania", "berlin", "munich", "hamburg"}, "germany", "de.indeed.com", "Germany", []),
    ({"france", "francia", "paris", "lyon"}, "france", "fr.indeed.com", "France", []),
    ({"italy", "italia", "milan", "rome", "roma"}, "italy", "it.indeed.com", "Italy", []),
    ({"portugal", "lisbon", "lisboa", "porto"}, "portugal", "pt.indeed.com", "Portugal", []),
    ({"netherlands", "holland", "amsterdam", "paises bajos"}, "netherlands", "nl.indeed.com", "Netherlands", []),
    ({"ireland", "irlanda", "dublin"}, "ireland", "ie.indeed.com", "Ireland", []),
    ({"belgium", "belgica", "brussels"}, "belgium", "be.indeed.com", "Belgium", []),
    ({"poland", "polonia", "warsaw", "krakow"}, "poland", "pl.indeed.com", "Poland", []),
    ({"sweden", "suecia", "stockholm"}, "sweden", "se.indeed.com", "Sweden", []),
    ({"switzerland", "suiza", "zurich", "geneva"}, "switzerland", "ch.indeed.com", "Switzerland", []),
    ({"austria", "vienna"}, "austria", "at.indeed.com", "Austria", []),
    ({"mexico", "ciudad de mexico", "guadalajara", "monterrey"}, "mexico", "mx.indeed.com", "Mexico", []),
    ({"argentina", "buenos aires"}, "argentina", "ar.indeed.com", "Argentina", []),
    ({"brazil", "brasil", "sao paulo"}, "brazil", "br.indeed.com", "Brazil", []),
    ({"canada", "toronto", "vancouver", "montreal"}, "canada", "ca.indeed.com", "Canada", []),
    ({"australia", "sydney", "melbourne"}, "australia", "au.indeed.com", "Australia", []),
    ({"united states", "usa", "us", "estados unidos", "new york", "san francisco", "texas", "california"}, "usa", "www.indeed.com", "United States", []),
]
EUROPE = {"spain", "uk", "germany", "france", "italy", "portugal", "netherlands", "ireland", "belgium", "poland", "sweden", "switzerland", "austria"}


def family_of(role):
    """Family dict for one role. Falls back to GENERAL, never guesses a wrong trade."""
    p = " " + plain(role) + " "
    if not p.strip():
        return GENERAL
    for f in FAMILIES:
        for m in f["match"]:
            if (" " + m) in p:
                return f
    return GENERAL


def families_for(roles):
    out = []
    for r in roles or []:
        f = family_of(r)
        if f["id"] not in [x["id"] for x in out]:
            out.append(f)
    return out


def country_of(*texts):
    p = " " + plain(" ".join(str(t or "") for t in texts)) + " "
    for names, geo, indeed, label, boards in COUNTRIES:
        if any(" %s " % n in p for n in names):
            return {"geo": geo, "indeed": indeed, "label": label, "boards": boards, "europe": geo in EUROPE}
    return None


# ---------------------------------------------------------------- title matching
def core_words(role):
    ws = [w for w in plain(role).replace("/", " ").split() if w not in SENIORITY]
    strong = [w for w in ws if w not in WEAK]
    return strong if len(strong) >= 2 or (strong and strong[0] not in ("product", "project", "account", "business", "data", "customer")) else ws


def _word_in(word, title):
    return re.search(r"(?<![a-z0-9])%s(?:s|es)?(?![a-z0-9])" % re.escape(word), title) is not None


def title_matches(title, roles):
    """True when a listing title is the same kind of job as one of the target roles."""
    t = plain(title).replace("/", " ")
    for role in roles or []:
        p = plain(role)
        if not p:
            continue
        if _word_in(p, t):
            return True
        words = core_words(role)
        if not words:
            continue
        groups = [g for g in family_of(role).get("titles", ())]
        # Each core word must be in the title, itself or as a word the family treats as equal.
        def ok(w):
            if _word_in(w, t):
                return True
            return any(w in g and any(_word_in(x, t) for x in g if " " not in x) for g in groups)
        if all(ok(w) for w in words):
            return True
        for g in groups:  # whole-phrase synonyms: "atencion al cliente" and "customer support"
            if any(_word_in(x, p) for x in g) and any(_word_in(x, t) for x in g) and len([w for w in words if not any(w in x.split() for x in g)]) == 0:
                return True
    return False


def excluded_words(roles, base):
    """Default title exclusions minus the words the person is actually looking for."""
    wanted = plain(" ".join(roles or []))
    fams = families_for(roles)
    if fams and all(f["id"] == "design" for f in fams):
        return [e for e in base if not _word_in(plain(e), wanted)]
    keep = {"intern", "internship", "junior"}
    if any(w in wanted.split() for w in ("junior", "jr", "trainee", "becario", "becaria", "intern", "entry")):
        keep = set()
    return [e for e in base if e in keep]


# ---------------------------------------------------------------- sources
def _row(en, kind, name, target, notes):
    return {"enabled": en, "type": kind, "name": name, "target": target, "notes": notes}


def recommend(profile):
    """Rows for sources.csv plus a plain summary. `profile` uses profile_store.load_profile keys."""
    roles = [r for r in (profile.get("target_roles") or []) if str(r).strip()]
    fams = families_for(roles) or []
    place = country_of(profile.get("based_in"), profile.get("location"), " ".join(profile.get("eligible_regions") or []))
    mode = str(profile.get("work_mode") or "remote_only")
    rows, seen = [], set()

    def add(r):
        k = (r["type"], r["target"].lower())
        if r["target"] and k not in seen:
            seen.add(k)
            rows.append(r)

    for f in fams:
        lab = f["label"][0]
        for ind in f["jobicy"][:2]:
            geo = "&geo=%s" % place["geo"] if place else ""
            add(_row("yes", "jobicy", "Jobicy (%s%s)" % (lab, ", " + place["label"] if place else ""), "industry=%s%s" % (ind, geo),
                     "Public API, remote jobs open to your country. Link back to Jobicy if you share a listing."))
        if f["remotive"]:
            add(_row("yes", "remotive", "Remotive (%s)" % lab, "category=" + f["remotive"], "Public API. Remote roles only. Many are limited to some countries."))
        if f["remoteok"]:
            add(_row("yes", "remoteok", "Remote OK (%s)" % lab, quote(f["remoteok"]), "Public API. Link back to Remote OK if you share a listing."))
        for slug in f["wwr"]:
            add(_row("yes", "rss", "We Work Remotely (%s)" % slug.replace("remote-", "").replace("-jobs", "").replace("-", " "),
                     "https://weworkremotely.com/categories/%s.rss" % slug, "RSS feed. Title is Company: Role."))
        if f.get("eu") and place and place["europe"] and mode != "remote_only":
            add(_row("yes", "arbeitnow", "Arbeitnow (Europe)", "latest", "Public API. On-site and hybrid jobs in Europe, mostly Germany."))
        if f.get("it") and place and place["geo"] == "spain":
            add(_row("yes", "rss", "Tecnoempleo (Spain, tech)", "https://www.tecnoempleo.com/alertas-empleo-rss.php", "RSS feed. Tech jobs in Spain."))
    add(_row("yes", "mail-alerts", "Job alert emails", "mail-inbox", "Alerts from LinkedIn, Indeed or InfoJobs saved in mail-inbox/. See docs/job-alerts.md"))
    for s in search_links(profile):
        add(_row("manual", "browser", s["name"], s["url"], "Opens in your own browser with your search ready. You sign in; the agent never types a password."))
    return {"rows": rows, "families": [f["id"] for f in fams], "family_labels": {"en": [f["label"][0] for f in fams], "es": [f["label"][1] for f in fams]},
            "country": place["label"] if place else "", "feeds": sum(1 for r in rows if r["enabled"] == "yes" and r["type"] != "mail-alerts")}


def search_links(profile, limit=2):
    """Searches for the boards that have no public feed, already filled in for this person."""
    roles = [str(r).strip() for r in (profile.get("target_roles") or []) if str(r).strip()][:limit]
    based = str(profile.get("based_in") or profile.get("location") or "").strip()
    place = country_of(based, " ".join(profile.get("eligible_regions") or []))
    remote = str(profile.get("work_mode") or "remote_only") == "remote_only"
    where = based or (place["label"] if place else "")
    out = []
    for i, r in enumerate(roles):
        tail = "" if len(roles) == 1 else ": " + r
        li = "https://www.linkedin.com/jobs/search/?keywords=%s&f_TPR=r604800" % quote(r)
        if where:
            li += "&location=" + quote(where)
        out.append({"name": "LinkedIn Jobs" + tail, "url": li + ("&f_WT=2" if remote else "")})
        host = place["indeed"] if place else "www.indeed.com"
        out.append({"name": "Indeed" + tail, "url": "https://%s/jobs?q=%s&fromage=7&sort=date" % (host, quote_plus(r)) + ("&l=" + quote_plus(where.split(",")[0]) if where and not remote else "")})
        for name, tpl in (place["boards"] if place else []):
            out.append({"name": name + tail, "url": tpl.format(q=quote_plus(r), l=quote_plus(where))})
    return out


def _template_untouched(rows):
    tpl = hfcore.read_csv(REPO / "templates" / "sources.example.csv")
    sig = lambda rs: [tuple((r.get(k) or "").strip() for k in ("enabled", "type", "target")) for r in rs]  # noqa: E731
    return bool(rows) and sig(rows) == sig(tpl)


def ensure_sources(data_dir, profile=None):
    """Add matching sources to sources.csv. Rows the person added or edited are never removed.

    The starter list copied by the installer is replaced only when nobody has touched it."""
    import chatpack
    import profile_store
    data_dir = Path(data_dir)
    profile = profile or profile_store.load_profile(data_dir)
    rec = recommend(profile)
    if not rec["families"]:
        return dict(rec, added=0, replaced_starter=False)
    p = data_dir / "sources.csv"
    replaced = False
    with hfcore.locked_file(p):
        if _template_untouched(hfcore.read_csv(p)):
            chatpack._backup(p, "starter")
            hfcore.write_csv(p, [], chatpack.SOURCE_HEAD)
            replaced = True
        added = chatpack.merge_sources(data_dir, rec["rows"], "sources")
    if added:
        hfcore.log(data_dir, "scout", "sources chosen", "%d for %s%s" % (added, ", ".join(rec["family_labels"]["en"]), " in " + rec["country"] if rec["country"] else ""), "sources.csv")
    return dict(rec, added=added, replaced_starter=replaced)


def active_count(data_dir):
    rows = hfcore.read_csv(Path(data_dir) / "sources.csv")
    return sum(1 for r in rows if str(r.get("enabled") or "").strip().lower() not in ("", "no", "0", "false", "manual") and (r.get("type") or "").strip().lower() != "mail-alerts")
