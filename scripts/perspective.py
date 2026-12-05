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
    "rejections": ["critical", "pragmatist", "socratic", "balance"],
    "silence": ["stoic", "ubuntu", "pragmatist", "taoist"],
    "overload": ["balance", "taoist", "epicurean", "stoic"],
    "quiet": ["taoist", "existentialist", "ikigai", "pragmatist"],
    "interview": ["stoic", "ikigai", "socratic"],
    "start": ["ikigai", "socratic", "existentialist"],
    "steady": ["ikigai", "critical", "balance", "stoic"],
}
SIT_NAMES = {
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


def situation(rows, today=None):
    today = today or date.today()
    wk = today - timedelta(days=7)
    if not rows:
        return "start"
    applied = [r for r in rows if r.get("date_applied")]
    if not applied:
        return "start"
    rej = [r for r in rows if (r.get("outcome") or "").startswith("rejected") and (hfcore.parse_date(r.get("date_outcome")) or date.min) >= wk]
    intv = [r for r in rows if (r.get("outcome") or "") in ("interview", "offer") and (hfcore.parse_date(r.get("date_outcome")) or date.min) >= today - timedelta(days=21)]
    week_apps = [r for r in applied if (hfcore.parse_date(r.get("date_applied")) or date.min) >= wk]
    last_reply = max([hfcore.parse_date(r.get("date_outcome")) or date.min for r in rows] or [date.min])
    if intv:
        return "interview"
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


def pick(mode, sit, lang="en", avoid=(), today=None):
    if mode == "off":
        return None
    lines = load_lines()
    today = today or date.today()
    if mode == "auto" or mode not in MODES:
        order = [m for m in AUTO.get(sit, AUTO["steady"]) if m not in avoid] or [m for m in MODES if m not in avoid]
        mode = order[_day(today) % min(2, len(order))] if order else "socratic"
    li = "es" if lang == "es" else "en"
    pool = lines[mode].get(sit + "_" + li) or lines[mode][li]
    line, question, action = pool[_day(today) % len(pool)]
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
    sit = situation(hfcore.read_csv(data / "tracker.csv"))
    p = pick(a.mode or cfg.get("PHILOSOPHY", "auto"), sit, a.lang or cfg.get("LANG", "en"), [x for x in cfg.get("AVOID", "").split(",") if x])
    if not p:
        print("Perspective is off.")
        return 0
    print("%s · %s\n\n%s\n\n? %s\n> %s" % (p["mode_name"], p["situation_name"], p["line"], p["question"], p["action"]))
    return 0


if __name__ == "__main__":
    sys.exit(main())
