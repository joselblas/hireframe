#!/usr/bin/env python3
"""Read a CV and a portfolio, and propose a profile. Standard library only, Python 3.8+.

The rule that matters: nothing read here becomes a fact until the person says it is right.
`stage` reads the file and keeps a draft. `confirm` writes career-context.md and profile.yml
from the values the person accepted. Values are copied from the CV, never improved.

Everything runs on this computer. No model sees the CV here. The portfolio reader makes a plain
request to the address the person typed, and to nothing else.
"""
import html
import ipaddress
import json
import re
import shutil
import socket
import urllib.error
import urllib.request
import zipfile
from datetime import date, datetime
from html.parser import HTMLParser
from io import BytesIO
from pathlib import Path
from urllib.parse import urljoin, urlsplit

import career_parser
import hfcore
import pdf_text
import profile_store
import source_finder

MAX_FILE = 15 * 1024 * 1024
MAX_TEXT = 60000
MAX_PAGE = 2 * 1024 * 1024
TYPES = (".pdf", ".docx", ".txt", ".md")


class ImportProblem(ValueError):
    """Message is written for the person."""


# ---------------------------------------------------------------- file -> text
def docx_text(data):
    try:
        with zipfile.ZipFile(BytesIO(data)) as z:
            info = z.getinfo("word/document.xml")
            if info.file_size > 40 * 1024 * 1024:
                raise ImportProblem("That Word file is too large to read.")
            xml = z.read(info).decode("utf-8", "ignore")
    except (zipfile.BadZipFile, KeyError):
        raise ImportProblem("I could not open that Word file. Save it again as .docx, or export a PDF.")
    xml = re.sub(r"(?s)<w:(?:del|instrText)\b.*?</w:(?:del|instrText)>", "", xml)
    xml = re.sub(r"(?s)<mc:Fallback>.*?</mc:Fallback>", "", xml)  # text boxes are stored twice
    xml = re.sub(r"<w:tab\b[^>]*/>", "\t", re.sub(r"<w:(?:br|cr)\b[^>]*/>", "\n", xml))
    xml = re.sub(r"</w:p>", "\n", xml)
    return html.unescape(re.sub(r"<[^>]+>", "", xml))


def extract(filename, data):
    """Return (text, how). `filename` only decides the format."""
    ext = Path(str(filename or "")).suffix.lower()
    if not data:
        raise ImportProblem("That file is empty.")
    if len(data) > MAX_FILE:
        raise ImportProblem("That file is over 15 MB. Export a lighter version of your CV.")
    if ext in (".doc", ".pages", ".odt", ".rtf"):
        raise ImportProblem("I cannot read %s files. Export your CV as PDF or .docx and drop it again." % ext)
    if ext not in TYPES:
        raise ImportProblem("Drop your CV as PDF, Word (.docx) or text.")
    if ext == ".pdf":
        try:
            text, how = pdf_text.extract(data)
        except pdf_text.PdfTextError as e:
            raise ImportProblem(str(e))
    elif ext == ".docx":
        text, how = docx_text(data), "Word file"
    else:
        text, how = data.decode("utf-8", "replace"), "text file"
    text = tidy(text)
    if len(re.findall(r"[^\W\d_]", text)) < 40:
        raise ImportProblem("I could not find enough text in that file. Try the Word version, or paste the text.")
    return text[:MAX_TEXT], how


def tidy(t):
    t = t.replace("\r\n", "\n").replace("\r", "\n").replace("\u00a0", " ").replace("\u200b", "")
    lines = [re.sub(r"[ \t]{2,}", "  ", x).strip() for x in t.split("\n")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


# ---------------------------------------------------------------- text -> sections
HEADINGS = {
    "summary": ("summary", "profile", "about", "about me", "professional summary", "professional profile", "career summary", "personal statement", "objective", "career objective",
                "perfil", "perfil profesional", "resumen", "resumen profesional", "sobre mi", "acerca de mi", "extracto", "objetivo", "objetivo profesional"),
    "experience": ("experience", "work experience", "professional experience", "employment", "employment history", "work history", "career history", "relevant experience", "selected experience",
                   "experiencia", "experiencia laboral", "experiencia profesional", "trayectoria", "trayectoria profesional", "historial laboral"),
    "education": ("education", "education and training", "academic background", "studies", "qualifications", "formacion", "formacion academica", "educacion", "estudios", "titulacion"),
    "skills": ("skills", "key skills", "core skills", "technical skills", "professional skills", "skills and tools", "skills & tools", "tools", "tools and skills", "core competencies", "competencies", "expertise", "technologies", "tech stack",
               "habilidades", "competencias", "aptitudes", "conocimientos", "herramientas", "competencias clave", "habilidades tecnicas", "conocimientos tecnicos", "capacidades"),
    "languages": ("languages", "language skills", "idiomas", "lenguas"),
    "contact": ("contact", "contact details", "contact information", "personal details", "personal information", "contacto", "datos personales", "datos de contacto", "informacion personal"),
    "other": ("projects", "selected projects", "side projects", "proyectos", "certifications", "certificates", "courses", "certificaciones", "cursos", "awards", "premios", "publications", "publicaciones", "interests",
              "hobbies", "intereses", "volunteering", "volunteer experience", "voluntariado", "references", "referencias", "links", "enlaces", "portfolio", "portafolio", "additional information", "informacion adicional", "otros datos", "speaking"),
}
_HEAD = {source_finder.plain(h): k for k, hs in HEADINGS.items() for h in hs}


def heading(line):
    s = re.sub(r"^[#*•\-–\s\d.]+|[:*\s_]+$", "", line)
    # Letter-spaced headings ("S K I L L S") are common in designed CVs.
    if re.match(r"^(?:\w ){3,}\w$", s):
        s = s.replace(" ", "")
    return _HEAD.get(source_finder.plain(s)) if len(s) <= 40 else None


def split_sections(text):
    out, cur, order = {"header": []}, "header", []
    for line in text.split("\n"):
        h = heading(line)
        if h:
            cur = h
            out.setdefault(cur, [])
            order.append(cur)
            continue
        out[cur].append(line)
    return {k: "\n".join(v).strip() for k, v in out.items()}


# ---------------------------------------------------------------- sections -> fields
LANGS = {"english": "English", "ingles": "English", "spanish": "Spanish", "espanol": "Spanish", "castellano": "Spanish", "french": "French", "frances": "French", "german": "German", "aleman": "German",
         "italian": "Italian", "italiano": "Italian", "portuguese": "Portuguese", "portugues": "Portuguese", "catalan": "Catalan", "valenciano": "Valencian", "valencian": "Valencian", "galician": "Galician",
         "gallego": "Galician", "basque": "Basque", "euskera": "Basque", "dutch": "Dutch", "neerlandes": "Dutch", "holandes": "Dutch", "polish": "Polish", "polaco": "Polish", "russian": "Russian", "ruso": "Russian",
         "ukrainian": "Ukrainian", "ucraniano": "Ukrainian", "romanian": "Romanian", "rumano": "Romanian", "arabic": "Arabic", "arabe": "Arabic", "chinese": "Chinese", "chino": "Chinese", "mandarin": "Mandarin",
         "japanese": "Japanese", "japones": "Japanese", "korean": "Korean", "coreano": "Korean", "hindi": "Hindi", "turkish": "Turkish", "turco": "Turkish", "swedish": "Swedish", "sueco": "Swedish",
         "danish": "Danish", "danes": "Danish", "norwegian": "Norwegian", "noruego": "Norwegian", "finnish": "Finnish", "greek": "Greek", "griego": "Greek", "czech": "Czech", "hebrew": "Hebrew"}
_LEVEL = re.compile(r"\b(native|nativo|nativa|mother tongue|lengua materna|materna|bilingual|bilingue|fluent|fluida|fluido|professional|profesional|proficient|advanced|avanzado|alto|intermediate|intermedio|medio|basic|basico|elementary|conversational|[abc][12])\b")
_PRESENT = r"(?:present|current|now|today|actualidad|actual|presente|hoy)"
_DOMAIN = re.compile(r"(?<![@\w.])(?:https?://)?(?:www\.)?([a-z0-9][a-z0-9-]*(?:\.[a-z0-9-]+)*\.[a-z]{2,12})(/[^\s|,;•·)<>]*)?", re.I)
_NOT_SITES = ("node.js", "vue.js", "next.js", "react.js", "asp.net", "d3.js", "three.js", "express.js", "nuxt.js", "socket.io")


def _bits(line):
    return [b.strip(" \t-–") for b in re.split(r"\s*[|•·●▪◦\t]\s*|\s{2,}|\s+[–—]\s+", line) if b.strip(" \t-–")]


def _email(text):
    m = re.search(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+", text)
    return m.group(0).rstrip(".") if m else ""


def _phone(text):
    for m in re.finditer(r"(?<![\w/.-])(\+?\(?\d[\d\s().-]{7,17}\d)(?![\w/])", text):
        raw = m.group(1).strip()
        digits = re.sub(r"\D", "", raw)
        if 9 <= len(digits) <= 15 and not re.search(r"\b(?:19|20)\d\d\s*[-.]\s*(?:19|20)\d\d\b", raw):
            return re.sub(r"\s+", " ", raw)
    return ""


def _links(text):
    out = {"linkedin": "", "portfolio": "", "github": ""}
    for m in _DOMAIN.finditer(text):
        dom, path = m.group(1).lower(), (m.group(2) or "").rstrip("./")
        if dom in _NOT_SITES or dom.rsplit(".", 1)[-1] in ("js", "css", "html", "pdf", "docx", "py"):
            continue
        url = "https://" + dom + path
        if dom.endswith("linkedin.com"):
            out["linkedin"] = out["linkedin"] or url
        elif dom.endswith("github.com"):
            out["github"] = out["github"] or url
        elif not out["portfolio"] and not dom.endswith(("gmail.com", "outlook.com", "hotmail.com", "yahoo.com", "icloud.com")):
            out["portfolio"] = url
    return out


def _name(lines, email):
    toks = set(re.findall(r"[a-z]{3,}", source_finder.plain(email.split("@")[0]))) if email else set()
    joined = re.sub(r"[^a-z]", "", source_finder.plain(email.split("@")[0]).replace(" ", "")) if email else ""
    best, score = "", 0
    for i, line in enumerate(lines[:60]):
        for b in _bits(line)[:3]:
            ws = b.split()
            if not 2 <= len(ws) <= 5 or re.search(r"[\d@:/,;()&]", b) or heading(b) or len(b) > 45:
                continue
            if not all(w[0].isupper() or w.lower() in ("de", "del", "la", "van", "von", "da", "dos", "di", "y", "i") for w in ws):
                continue
            pl = source_finder.plain(b)
            if source_finder.family_of(b)["id"] != "general" or source_finder.country_of(b) or any(w in LANGS for w in pl.split()):
                continue
            hit = sum(1 for w in pl.split() if len(w) > 2 and (w in toks or w in joined))
            sc = 10 * hit + max(0, 8 - i) + (2 if i == 0 else 0)
            if sc > score:
                best, score = b, sc
    if best.isupper():
        best = " ".join(w if w.lower() in ("de", "del", "la", "y") else w[:1] + w[1:].lower() for w in best.title().split())
    return best


def _role(lines, name, exp):
    def clean(b):
        b = re.split(r"\s+(?:at|en|@)\s+|\s*,\s+(?=[A-Z])", b)[0]
        return re.sub(r"\s*\(.*?\)\s*$", "", b).strip(" .,-–")
    start = next((i for i, x in enumerate(lines) if name and source_finder.plain(name) in source_finder.plain(x)), 0)
    for src in (lines[start:start + 6], lines[:12], exp.split("\n")[:12]):
        for line in src:
            for b in _bits(line)[:3]:
                if len(b) > 70 or b.endswith(".") or "@" in b or source_finder.plain(b) == source_finder.plain(name):
                    continue
                c = clean(b)
                if 1 <= len(c.split()) <= 7 and source_finder.family_of(c)["id"] != "general" and not heading(c):
                    return c
    return ""


def _location(sections, lines):
    pool = [b for x in (sections.get("contact", "") + "\n" + sections.get("header", "")).split("\n") + lines[:15] for b in _bits(x)]
    for b in pool:
        b = re.sub(r"^(?:location|address|based in|ubicacion|ubicación|direccion|dirección|residencia)\s*:\s*", "", b, flags=re.I)
        if len(b) <= 60 and "@" not in b and "http" not in b and not re.search(r"\.\w{2,4}/|\d{4}", b) and source_finder.country_of(b):
            parts = [p.strip() for p in b.split(",") if p.strip()]
            return ", ".join(parts[-3:])
    return ""


def _years(text, exp):
    m = re.search(r"(\d{1,2})\s*\+?\s*(?:years|yrs|a[nñ]os)\b", text, re.I)
    if m and 0 < int(m.group(1)) < 55:
        return m.group(1), "stated"
    ys = [int(y) for y in re.findall(r"\b(19[6-9]\d|20[0-4]\d)\b", exp)]
    now = date.today().year
    ys = [y for y in ys if y <= now]
    if not ys:
        return "", ""
    end = now if re.search(_PRESENT, exp, re.I) else max(ys)
    return (str(end - min(ys)), "dates") if end > min(ys) else ("", "")


def _list_items(block):
    out, seen = [], set()
    for line in block.split("\n"):
        line = re.sub(r"^[^\w(]*", "", line).strip()
        line = re.sub(r"^[A-Z][\w &/]{2,28}:\s+", "", line)  # "Tools: Figma, Sketch"
        for x in re.split(r"\s*[,;|•·●▪◦\t]\s*|\s{2,}", line):
            x = x.strip(" .-–")
            if 1 < len(x) <= 48 and len(x.split()) <= 6 and source_finder.plain(x) not in seen and source_finder.plain(x):
                seen.add(source_finder.plain(x))
                out.append(x)
    return out[:40]


def _languages(block):
    out, seen = [], set()
    chunk = re.split(r"[,;\n|•·●▪]", block)
    for i, x in enumerate(chunk):
        pl = source_finder.plain(x)
        for w in pl.split():
            if w in LANGS and LANGS[w] not in seen:
                m = _LEVEL.search(pl) or (_LEVEL.search(source_finder.plain(chunk[i + 1])) if i + 1 < len(chunk) and not any(k in LANGS for k in source_finder.plain(chunk[i + 1]).split()) else None)
                lv = m.group(1) if m else ""
                lv = lv.upper() if re.match(r"^[abc][12]$", lv) else {"nativo": "native", "nativa": "native", "materna": "native", "lengua materna": "native", "mother tongue": "native", "bilingue": "bilingual",
                                                                        "profesional": "professional", "avanzado": "advanced", "alto": "advanced", "intermedio": "intermediate", "medio": "intermediate", "basico": "basic",
                                                                        "fluido": "fluent", "fluida": "fluent"}.get(lv, lv)
                seen.add(LANGS[w])
                out.append({"lang": LANGS[w], "level": lv})
                break
    return out


def propose(text):
    """Fields read from a CV. Empty means "not found", never a guess."""
    sec = split_sections(text)
    lines = [x for x in text.split("\n") if x.strip()]
    email = _email(text)
    exp = sec.get("experience", "")
    name = _name(lines, email)
    role = _role(lines, name, exp)
    yrs, how = _years(sec.get("summary", "") + "\n" + sec.get("header", ""), exp)
    links = _links(re.sub(r"[\w.+-]+@[\w.-]+", " ", "\n".join([sec.get("header", ""), sec.get("contact", ""), "\n".join(lines[:15]), sec.get("other", "")])))
    f = {
        "name": name, "email": email, "phone": _phone("\n".join([sec.get("contact", ""), "\n".join(lines[:15])]) or text), "current_role": role,
        "years_experience": yrs, "location": _location(sec, lines), "linkedin": links["linkedin"], "portfolio": links["portfolio"] or links["github"],
        "skills": _list_items(sec.get("skills", "")), "languages": _languages(sec.get("languages", "")), "target_roles": [role] if role else [],
        "experience_summary": re.sub(r"\s*\n\s*", " ", sec.get("summary", ""))[:900],
    }
    missing = [k for k in ("name", "email", "current_role", "location") if not f[k]] + ([] if exp else ["experience"])
    return {"fields": f, "years_from": how, "missing": missing, "sections": {"experience": exp, "education": sec.get("education", ""), "other": sec.get("other", "")}}


# ---------------------------------------------------------------- draft and confirm
def _draft_dir(data_dir):
    return Path(data_dir) / "cv" / ".import"


def load_draft(data_dir):
    try:
        d = json.loads((_draft_dir(data_dir) / "draft.json").read_text(encoding="utf-8"))
        return d if isinstance(d, dict) and d.get("fields") else None
    except (OSError, ValueError):
        return None


def public_draft(d):
    if not d:
        return None
    exp = d["sections"].get("experience", "")
    return {"filename": d["filename"], "read_with": d["how"], "fields": d["fields"], "missing": d["missing"], "years_from": d["years_from"], "conflicts": d.get("conflicts") or {},
            "experience": exp, "education": d["sections"].get("education", ""), "is_word": d["ext"] == ".docx", "had_profile": bool(d.get("had_profile"))}


def stage(data_dir, filename, data=None, text=None):
    """Read a CV and keep it as a draft. Writes nothing outside cv/.import/."""
    if text is not None:
        filename, data = "pasted-cv.txt", str(text).encode("utf-8")
    body, how = extract(filename, data)
    prop = propose(body)
    cur = profile_store.load_profile(data_dir)
    conflicts = {}
    for k, v in list(prop["fields"].items()):
        have = cur.get(k)
        if k == "skills" and have:
            low = {s.lower() for s in have}
            prop["fields"][k] = have + [s for s in v if s.lower() not in low]
        elif k in ("languages", "target_roles", "experience_summary") and have:
            prop["fields"][k] = have  # what the person already confirmed wins
        elif have and not v:
            prop["fields"][k] = have
        elif have and v and source_finder.plain(have) != source_finder.plain(v):
            conflicts[k] = have
    ext = Path(filename).suffix.lower()
    d = dict(prop, filename=Path(filename).name[:120], ext=ext, how=how, conflicts=conflicts, had_profile=profile_store.is_profile_configured(data_dir), created=datetime.now().strftime("%Y-%m-%d %H:%M"))
    dd = _draft_dir(data_dir)
    dd.mkdir(parents=True, exist_ok=True)
    hfcore.write_bytes_atomic(dd / ("original" + ext), data)
    hfcore.write_text_atomic(dd / "draft.json", json.dumps(d, ensure_ascii=False, indent=1) + "\n")
    hfcore.log(data_dir, "craft", "CV read", "%s (%s), waiting for confirmation" % (d["filename"], how), "cv/.import/draft.json")
    return public_draft(d)


def discard(data_dir):
    dd = _draft_dir(data_dir)
    if dd.is_dir():
        shutil.rmtree(dd, ignore_errors=True)


def _quote_block(text):
    """CV text as it is, except lines a parser would mistake for one of our own headings."""
    out = []
    for line in text.split("\n"):
        line = re.sub(r"^#+\s*", "", line)
        out.append("- " + line if career_parser.match_heading(line) else line)
    return "\n".join(out).strip()


def _append_sections(data_dir, blocks):
    """Add sections career-context.md does not have yet. Existing ones are kept untouched."""
    p = Path(data_dir) / "career-context.md"
    added, kept = [], []
    with hfcore.locked_file(p):
        cur = p.read_text(encoding="utf-8") if p.exists() else ""
        have = career_parser.parse_career_sections(cur)
        for title, body in blocks:
            if not body.strip():
                continue
            canon = career_parser.SECTION_ALIASES.get(title.lower(), title.lower())
            old = "\n".join(have.get(canon, "").split("\n")[1:]).strip()
            if old and canon != "education" or re.search(r"(?mi)^## %s\s*$" % re.escape(title), cur):
                kept.append(title)
                continue
            cur = cur.rstrip() + "\n\n## %s\n%s\n" % (title, body.strip())
            added.append(title)
        if added:
            hfcore.write_text_atomic(p, cur)
    return added, kept


def _keep_master(data_dir, d):
    """Put the original in cv/ as the master. An older master moves to cv/previous/, never deleted."""
    src = _draft_dir(data_dir) / ("original" + d["ext"])
    if not src.is_file():
        return ""
    cv = Path(data_dir) / "cv"
    dst = cv / ("master-cv" + d["ext"])
    if dst.exists():
        if dst.read_bytes() == src.read_bytes():
            return "cv/" + dst.name
        (cv / "previous").mkdir(exist_ok=True)
        stamp = datetime.now().strftime("%Y-%m-%d-%H%M%S")
        shutil.move(str(dst), str(cv / "previous" / ("master-cv-%s%s" % (stamp, d["ext"]))))
    shutil.copyfile(src, dst)
    return "cv/" + dst.name


EDITABLE = ("name", "email", "phone", "current_role", "years_experience", "location", "linkedin", "portfolio", "skills", "languages", "target_roles", "work_mode", "eligible_regions", "salary_expectation",
            "experience_summary", "work_authorization")


def confirm(data_dir, fields, projects=None):
    """Write the values the person accepted. `fields` comes from the card they saw, not from us."""
    data_dir = Path(data_dir)
    d = load_draft(data_dir)
    pay = {k: fields[k] for k in EDITABLE if k in fields}
    if not str(pay.get("name") or "").strip():
        raise ImportProblem("I need your name before I can prepare anything.")
    if not profile_store._parse_list(pay.get("target_roles")):
        raise ImportProblem("Tell me at least one job title you want.")
    if "location" in pay:
        pay["based_in"] = pay["location"]
    cur = profile_store.load_profile(data_dir)
    if "eligible_regions" not in pay and not cur.get("eligible_regions"):
        pl = source_finder.country_of(pay.get("location"))
        if pl:  # their own country, plus the wide regions job boards use for it
            pay["eligible_regions"] = [pl["label"]] + (["Europe", "EMEA", "EU"] if pl["europe"] else []) + ["Worldwide"]
    if "work_mode" not in pay and not (data_dir / "profile.yml").exists():
        pay["work_mode"] = "any"
    if not str(pay.get("experience_summary") or "").strip():
        pay.pop("experience_summary", None)
    pay["languages"] = [x for x in (pay.get("languages") or []) if isinstance(x, dict) and str(x.get("lang") or "").strip()]
    if not pay["languages"]:
        pay.pop("languages")
    prof = profile_store.save_profile(data_dir, pay)
    blocks = []
    if d:
        blocks = [("Employment history", _quote_block(d["sections"].get("experience", ""))), ("Education", _quote_block(d["sections"].get("education", "")))]
    links = [p for p in (projects or []) if isinstance(p, dict) and str(p.get("title") or "").strip()]
    if links:
        blocks.append(("Case studies", "\n".join("- %s: %s" % (re.sub(r"\s+", " ", str(p["title"]))[:140], str(p.get("url") or "")[:300]) for p in links[:20])))
    added, kept = _append_sections(data_dir, blocks)
    master = _keep_master(data_dir, d) if d else ""
    src = source_finder.ensure_sources(data_dir, prof)
    hfcore.log(data_dir, "craft", "profile confirmed", "by the person%s" % (", from " + d["filename"] if d else ""), "career-context.md")
    discard(data_dir)
    return {"profile": profile_store.load_profile(data_dir), "sections_added": added, "sections_kept": kept, "master_cv": master,
            "sources": {"added": src["added"], "feeds": src["feeds"], "families": src["family_labels"], "country": src["country"]}, "search_links": source_finder.search_links(prof)}


# ---------------------------------------------------------------- portfolio
class _Page(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.title, self.desc, self.links, self.heads = "", "", [], []
        self._in, self._href, self._buf, self._skip = "", None, [], 0
        self.words = 0

    def handle_starttag(self, tag, attrs):
        a = dict(attrs)
        if tag in ("script", "style", "noscript", "svg"):
            self._skip += 1
        elif tag == "meta" and (a.get("name") or a.get("property") or "").lower() in ("description", "og:description"):
            self.desc = self.desc or (a.get("content") or "").strip()
        elif tag == "title":
            self._in, self._buf = "title", []
        elif tag in ("h1", "h2", "h3") and self._href is None:
            self._in, self._buf = tag, []
        elif tag == "a" and a.get("href"):
            self._href, self._buf, self._in = a["href"], [a.get("aria-label") or ""], "a"
        elif tag == "img" and self._href is not None and a.get("alt"):
            self._buf.append(a["alt"])

    def handle_endtag(self, tag):
        if tag in ("script", "style", "noscript", "svg"):
            self._skip = max(0, self._skip - 1)
            return
        txt = re.sub(r"\s+", " ", " ".join(self._buf)).strip()
        if tag == "title" and self._in == "title":
            self.title = txt
        elif tag in ("h1", "h2", "h3") and self._in == tag:
            self.heads.append(txt)
        elif tag == "a" and self._href is not None:
            self.links.append((self._href, txt))
            self._href = None
        else:
            return
        self._in, self._buf = "", []

    def handle_data(self, d):
        if self._skip:
            return
        self.words += len(d.split())
        if self._in:
            self._buf.append(d)


def _public_host(host):
    try:
        infos = socket.getaddrinfo(host, None)
    except (OSError, UnicodeError):
        raise ImportProblem("I could not find that address. Check the spelling.")
    for i in infos:
        ip = ipaddress.ip_address(i[4][0].split("%")[0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            raise ImportProblem("That address is not a public website.")


class _SafeRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        u = urlsplit(newurl)
        if u.scheme not in ("http", "https") or not u.hostname:
            raise ImportProblem("That site redirects somewhere I will not follow.")
        _public_host(u.hostname)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def _fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (compatible; hireframe/1.0; personal use)", "Accept": "text/html"})
    try:
        with urllib.request.build_opener(_SafeRedirect).open(req, timeout=15) as r:
            if "html" not in (r.headers.get("Content-Type") or "html").lower():
                raise ImportProblem("That link is not a web page. If it is a PDF portfolio, open it and paste the address of your site instead.")
            return r.read(MAX_PAGE).decode(r.headers.get_content_charset() or "utf-8", "replace"), r.geturl()
    except urllib.error.HTTPError as e:
        raise ImportProblem("Your site answered with an error (%d). It may block automatic visits or need a password." % e.code)
    except (OSError, ValueError) as e:
        if isinstance(e, ImportProblem):
            raise
        raise ImportProblem("I could not open that site. Check the address and your connection.")


_SKIP_LINK = re.compile(r"^(about|sobre|contact|contacto|home|inicio|blog|resume|cv|privacy|privacidad|cookies?|legal|terms|login|sign in|linkedin|github|dribbble|behance|instagram|twitter|x|email|mail|menu|en|es|english|español|skip to.*|next|previous|back|work|projects?|proyectos|trabajos?|portfolio)$", re.I)


_GENERIC_LINK = re.compile(r"^(?:(?:read|view|see|open|explore|ver|leer|abrir)(?: (?:the|full|el|la))*(?: (?:case|case study|project|story|details|caso|caso de estudio|proyecto|historia))?|learn more|more|details|case study|saber más|más)$", re.I)


def read_portfolio(url):
    """Titles and links of the projects on a portfolio page. Reads one page, the one given."""
    url = str(url or "").strip()
    if url and not re.match(r"^https?://", url, re.I):
        url = "https://" + url
    u = urlsplit(url)
    if u.scheme not in ("http", "https") or not u.hostname or "." not in u.hostname or u.username:
        raise ImportProblem("Give me the web address of your portfolio, for example yourname.com.")
    _public_host(u.hostname)
    body, final = _fetch(url)
    pg = _Page()
    pg.feed(body)
    host, base = urlsplit(final).hostname, final.split("#")[0].rstrip("/")
    projects, seen = [], set()
    for href, label in pg.links:
        full = urljoin(final, href).split("#")[0]
        p = urlsplit(full)
        label = re.sub(r"\s*(?:→|↗|»|view (?:project|case study|case)|read more|ver (?:proyecto|caso|más)|leer más)\s*", " ", label, flags=re.I).strip(" -–|")
        if p.scheme not in ("http", "https") or p.hostname != host or full.rstrip("/") in seen or full.rstrip("/") == base:
            continue
        if len(p.path.strip("/")) < 3 or re.search(r"\.(pdf|png|jpe?g|svg|zip|xml|ico|css|js)$", p.path, re.I) or re.search(r"/(tag|category|author|page|feed|wp-|privacy|cookie|legal|terms|contact|about|sobre|contacto)", p.path, re.I):
            continue
        if re.match(r"^(view|see|browse|ver) (all|more|todos|todas)\b", label, re.I):
            continue
        if not label or _GENERIC_LINK.match(label):  # "Read case study" names nothing; the address does
            label = p.path.strip("/").split("/")[-1].replace("-", " ").replace("_", " ").capitalize()
        if _SKIP_LINK.match(label) or len(label) < 3:
            continue
        seen.add(full.rstrip("/"))
        projects.append({"title": label[:140], "url": full})
    thin = pg.words < 40 and not projects
    return {"url": final, "title": pg.title[:160], "description": html.unescape(pg.desc)[:400], "headings": [h for h in pg.heads if h][:12], "projects": projects[:16], "needs_browser": thin,
            "note": "This site builds its pages with JavaScript, so there was almost no text to read." if thin else ""}
