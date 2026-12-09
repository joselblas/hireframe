#!/usr/bin/env python3
"""One point of view for today: a line, a question and a small action.

    python3 scripts/perspective.py                # uses your mode and your tracker
    python3 scripts/perspective.py --mode ikigai --lang es

Modes: auto, off, stoic, ikigai, critical, balance, socratic, pragmatist,
epicurean, taoist, existentialist, ubuntu. "auto" reads your tracker, names the
situation (rejections, silence, overload, quiet week, interview, start) and picks
a lens that tends to help there, skipping any you listed under avoid.

Lines are paraphrases in plain words, written for this kit. Not therapy. If a
search is making you feel unsafe or low for weeks, talk to a person: a doctor,
a counsellor, someone you trust. See playbooks/perspective.md.
"""
import argparse
import json
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import hfcore  # noqa: E402

MODES = ["stoic", "ikigai", "critical", "balance", "socratic", "pragmatist", "epicurean", "taoist", "existentialist", "ubuntu"]
NAMES = {
    "stoic": ("Stoic", "Estoico"), "ikigai": ("Ikigai", "Ikigai"), "critical": ("Critical thinking", "Pensamiento crítico"),
    "balance": ("Life balance", "Equilibrio vital"), "socratic": ("Socratic", "Socrático"), "pragmatist": ("Pragmatist", "Pragmático"),
    "epicurean": ("Epicurean", "Epicúreo"), "taoist": ("Taoist", "Taoísta"), "existentialist": ("Existentialist", "Existencialista"),
    "ubuntu": ("Ubuntu", "Ubuntu"),
}
# Situation -> lenses that tend to help, best first (see the map in playbooks/perspective.md)
AUTO = {
    "dream_marked": ["ikigai", "socratic", "existentialist", "critical"],
    "dream_waiting": ["stoic", "balance", "pragmatist", "taoist"],
    "dream_rejected": ["balance", "epicurean", "socratic", "stoic"],
    "rejections": ["critical", "pragmatist", "socratic", "balance"],
    "silence": ["stoic", "ubuntu", "pragmatist", "taoist"],
    "overload": ["balance", "taoist", "epicurean", "stoic"],
    "quiet": ["taoist", "existentialist", "ikigai", "pragmatist"],
    "interview": ["stoic", "ikigai", "socratic"],
    "start": ["ikigai", "socratic", "existentialist"],
    "steady": ["ikigai", "critical", "balance", "stoic"],
}
SIT_NAMES = {
    "dream_marked": ("A dream role or company", "Un puesto o empresa sueño"),
    "dream_waiting": ("Waiting on a dream application", "Esperando respuesta de un sueño"),
    "dream_rejected": ("A no from a dream role", "Un no de un puesto sueño"),
    "rejections": ("Several rejections this week", "Varios rechazos esta semana"),
    "silence": ("No replies for a while", "Sin respuestas desde hace un tiempo"),
    "overload": ("A lot of applications in a short time", "Muchas candidaturas en poco tiempo"),
    "quiet": ("A quiet week", "Una semana tranquila"),
    "interview": ("An interview in play", "Una entrevista en marcha"),
    "start": ("Just starting", "Empezando"),
    "steady": ("A steady week", "Una semana normal"),
}


def load_lines():
    return json.loads((hfcore.REPO / "app" / "perspective-lines.json").read_text(encoding="utf-8"))


def dream_context(rows, today=None):
    today = today or date.today()
    day1 = False
    other_active = 0
    for r in rows:
        out = (r.get("outcome") or "").lower()
        gate = (r.get("gate_result") or "").lower()
        st = (r.get("status") or "").lower()
        if hfcore.is_dream(r):
            d_out = hfcore.parse_date(r.get("date_outcome"))
            if out.startswith("rejected") and d_out == today:
                day1 = True
        else:
            if not gate.startswith("fail") and not out.startswith("rejected") and out not in ("no-response", "withdrawn"):
                if st in ("applied", "shortlisted", "tailored", "new", "found") or out == "interview":
                    other_active += 1
    return {"day1": day1, "other_active": other_active}


def situation(rows, today=None):
    today = today or date.today()
    wk = today - timedelta(days=7)
    if not rows:
        return "start"
    dreams = [r for r in rows if hfcore.is_dream(r)]
    for r in dreams:
        out = (r.get("outcome") or "").lower()
        d_out = hfcore.parse_date(r.get("date_outcome"))
        if out.startswith("rejected") and d_out and 0 <= (today - d_out).days <= 7:
            return "dream_rejected"
    intv = [r for r in rows if (r.get("outcome") or "") in ("interview", "offer") and (hfcore.parse_date(r.get("date_outcome")) or date.min) >= today - timedelta(days=21)]
    if intv:
        return "interview"
    for r in dreams:
        if r.get("date_applied") and not (r.get("outcome") or "").strip():
            return "dream_waiting"
    for r in dreams:
        out = (r.get("outcome") or "").lower()
        gate = (r.get("gate_result") or "").lower()
        if not r.get("date_applied") and not out.startswith("rejected") and not gate.startswith("fail"):
            return "dream_marked"
    applied = [r for r in rows if r.get("date_applied")]
    if not applied:
        return "start"
    rej = [r for r in rows if (r.get("outcome") or "").startswith("rejected") and (hfcore.parse_date(r.get("date_outcome")) or date.min) >= wk]
    week_apps = [r for r in applied if (hfcore.parse_date(r.get("date_applied")) or date.min) >= wk]
    last_reply = max([hfcore.parse_date(r.get("date_outcome")) or date.min for r in rows] or [date.min])
    if len(rej) >= 3:
        return "rejections"
    if len(week_apps) >= 20:
        return "overload"
    if last_reply != date.min and (today - last_reply).days >= 30:
        return "silence"
    if not week_apps:
        return "quiet"
    return "steady"


def _day(d):
    """Days since 1970-01-01, the same index the dashboard uses, so both show the same line."""
    return (d - date(1970, 1, 1)).days


def pick(mode, sit, lang="en", avoid=(), today=None, ctx=None):
    if mode == "off":
        return None
    lines = load_lines()
    today = today or date.today()
    li = "es" if lang == "es" else "en"
    if sit == "dream_rejected" and ctx and ctx.get("day1"):
        pool = lines["_dream_rejected_day1"][li]
        line, question, action = pool[_day(today) % len(pool)]
        return {"mode": "day1", "mode_name": ("Acknowledgement" if li == "en" else "Reconocimiento"),
                "situation": sit, "situation_name": SIT_NAMES[sit][1 if li == "es" else 0],
                "line": line, "question": question, "action": action, "day1": True}
    if mode == "auto" or mode not in MODES:
        order = [m for m in AUTO.get(sit, AUTO["steady"]) if m not in avoid] or [m for m in MODES if m not in avoid]
        mode = order[_day(today) % min(2, len(order))] if order else "socratic"
    pool = lines[mode].get(sit + "_" + li) or lines[mode][li]
    line, question, action = pool[_day(today) % len(pool)]
    if sit == "dream_waiting" and ctx and ctx.get("other_active", 0) > 0:
        guard = lines.get("_dream_waiting_guard", {}).get(li, "")
        if guard:
            action = action + " " + guard.replace("{n}", str(ctx["other_active"]))
    return {"mode": mode, "mode_name": NAMES[mode][1 if li == "es" else 0], "situation": sit,
            "situation_name": SIT_NAMES[sit][1 if li == "es" else 0], "line": line, "question": question, "action": action}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode")
    ap.add_argument("--lang")
    ap.add_argument("--data")
    a = ap.parse_args()
    cfg = hfcore.read_config()
    data = hfcore.data_dir(a.data, cfg)
    cfg = hfcore.settings(data, cfg)
    rows = hfcore.read_csv(data / "tracker.csv")
    sit = situation(rows)
    p = pick(a.mode or cfg.get("PHILOSOPHY", "auto"), sit, a.lang or cfg.get("LANG", "en"),
             [x for x in cfg.get("AVOID", "").split(",") if x], ctx=dream_context(rows))
    if not p:
        print("Perspective is off.")
        return 0
    print("%s · %s\n\n%s\n\n? %s\n> %s" % (p["mode_name"], p["situation_name"], p["line"], p["question"], p["action"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
