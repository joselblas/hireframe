#!/usr/bin/env python3
"""Read job alert emails (LinkedIn, Indeed, InfoJobs, Tecnoempleo) from a mailbox export.

Sites that need a login can still send you new jobs by email, for free. Set up a
job alert on the site, export your mailbox into mail-inbox/ in your private folder,
and the daily run reads the alerts as listings. No agent, no browser, no password.

    python3 scripts/alerts.py --mbox ~/hireframe-private/mail-inbox        # print what it finds
    python3 scripts/alerts.py --mbox ... --details 10                        # also read 10 LinkedIn descriptions

In sources.csv:  yes,mail-alerts,Job alert emails,mail-inbox,Alerts from LinkedIn, Indeed, InfoJobs, Tecnoempleo

LinkedIn alerts are parsed from their plain text and tested on real alerts. The
others use their job links and are best effort: check the first results.
With --details, LinkedIn's public job page is read for the description, so the
remote, region and language rules can run on the full text. It stops at the first
refusal (LinkedIn limits requests). Nothing about you is sent.

Standard library only.
"""
import argparse
import email.header
import email.utils
import html
import mailbox
import os
import re
import sys
import time
import urllib.error
import urllib.request
from datetime import datetime, timedelta, timezone

SENDERS = {
    "linkedin": re.compile(r"jobalerts-noreply@linkedin\.com|jobs-listings@linkedin\.com", re.I),
    "indeed": re.compile(r"alert@indeed\.|jobalerts?@indeed\.|@jobalert\.indeed\.", re.I),
    "infojobs": re.compile(r"infojobs\.net", re.I),
    "tecnoempleo": re.compile(r"alertas@(?:push\.)?tecnoempleo\.com", re.I),
}
LABEL = {"linkedin": "LinkedIn alert", "indeed": "Indeed alert", "infojobs": "InfoJobs alert", "tecnoempleo": "Tecnoempleo alert"}
LI_URL = re.compile(r"https?://(?:www\.)?linkedin\.com/(?:comm/)?jobs/view/(\d+)")
JOB_LINK = {
    "indeed": re.compile(r"https?://[a-z.]*indeed\.[a-z.]+/(?:rc/clk|viewjob|pagead/clk)[^\"'\s<>]*?[?&](?:jk|vjk)=([0-9a-f]{10,})", re.I),
    "infojobs": re.compile(r"https?://(?:www\.)?infojobs\.net/[^\"'\s<>]*?/of-i([0-9a-f]{20,})", re.I),
    "tecnoempleo": re.compile(r"https?://(?:www\.)?tecnoempleo\.com/[^\"'\s<>]+?/rf-([0-9a-z]{10,})", re.I),
}
CANON = {
    "linkedin": "https://www.linkedin.com/jobs/view/%s/",
    "indeed": "https://www.indeed.com/viewjob?jk=%s",
    "infojobs": None,
    "tecnoempleo": None,
}
NOISE_LINE = re.compile(
    r"^(tu alerta|your job alert|esta empresa busca|this company is actively|solicitar|easy apply|apply with|"
    r"ver anuncio|view job|see all jobs|ver todos|antiguos? alumnos?|alumni|contactos?|connections?|"
    r"promocionad|promoted|be an early applicant|adelántate|nuevo|new$|\d+ (?:solicitudes|applicants))", re.I)
UA = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) hireframe/1.0"}


def dec(s):
    try:
        return str(email.header.make_header(email.header.decode_header(s or "")))
    except Exception:
        return s or ""


def body(msg, kind):
    out = ""
    for p in (msg.walk() if msg.is_multipart() else [msg]):
        if p.get_content_type() == kind:
            try:
                out += p.get_payload(decode=True).decode(p.get_content_charset() or "utf-8", "ignore")
            except Exception:
                pass
    return out


def text_of(h):
    h = re.sub(r"(?is)<(script|style)\b.*?</\1>", " ", html.unescape(h or ""))
    return re.sub(r"\s+", " ", re.sub(r"<[^>]+>", " ", h)).strip()


def mboxes(path):
    """Every mbox file under path: Apple Mail exports (X.mbox/mbox) and plain mbox files."""
    if os.path.isfile(path):
        yield path
        return
    for dp, dn, fn in os.walk(path):
        for f in fn:
            full = os.path.join(dp, f)
            if (f == "mbox" or f.endswith(".mbox")) and os.path.isfile(full):
                yield full


def parse_linkedin(text):
    """Blocks of: title, company, location, ..., a /jobs/view/<id> link."""
    jobs = []
    lines = [l.strip() for l in text.splitlines()]
    buf = []
    for line in lines:
        m = LI_URL.search(line)
        if m:
            info = [l for l in buf if l and not set(l) <= set("-_=*") and not NOISE_LINE.search(l) and "http" not in l]
            if len(info) >= 2:
                role, company = info[0], info[1]
                location = info[2] if len(info) > 2 else ""
                jobs.append({"role": role, "company": company, "location": location,
                             "url": CANON["linkedin"] % m.group(1), "id": m.group(1)})
            buf = []
            continue
        if set(line) <= set("-_=") and line:
            buf = []
            continue
        buf.append(line)
    return jobs


def parse_links(html_text, kind):
    """Best effort: anchors whose link looks like a job on that site; the anchor text is the role."""
    jobs, seen = [], set()
    rx = JOB_LINK[kind]
    for href, inner in re.findall(r'<a\b[^>]*href="([^"]+)"[^>]*>(.*?)</a>', html_text, re.S | re.I):
        href = html.unescape(href)
        m = rx.search(href)
        if not m or m.group(1) in seen:
            continue
        role = text_of(inner)
        if not role or len(role) < 4 or len(role) > 140:
            continue
        seen.add(m.group(1))
        url = CANON[kind] % m.group(1) if CANON[kind] else href.split("?")[0]
        jobs.append({"role": role, "company": "", "location": "", "url": url, "id": m.group(1)})
    return jobs


def read_alerts(path, days=14):
    """Return listings found in alert emails from the last `days` days, newest first, no duplicates."""
    since = datetime.now(timezone.utc) - timedelta(days=days)
    found, seen = [], set()
    for f in mboxes(path):
        try:
            box = mailbox.mbox(f)
        except Exception:
            continue
        for msg in box:
            frm = dec(msg.get("From"))
            kind = next((k for k, rx in SENDERS.items() if rx.search(frm)), None)
            if not kind:
                continue
            try:
                d = email.utils.parsedate_to_datetime(msg.get("Date"))
                if d.tzinfo is None:
                    d = d.replace(tzinfo=timezone.utc)
            except Exception:
                continue
            if d < since:
                continue
            if kind == "linkedin":
                jobs = parse_linkedin(body(msg, "text/plain"))
            else:
                jobs = parse_links(body(msg, "text/html"), kind)
            for j in jobs:
                if j["url"] in seen:
                    continue
                seen.add(j["url"])
                j.update(kind=kind, source=LABEL[kind], date=d.date().isoformat(), text="", remote_flag=None)
                found.append(j)
    found.sort(key=lambda j: j["date"], reverse=True)
    return found


def linkedin_details(jobs, limit=10, pause=3.0):
    """Fill the description of up to `limit` LinkedIn listings from the public job page. Stops at the first refusal."""
    done = 0
    for j in jobs:
        if done >= limit:
            break
        if j.get("kind") != "linkedin" or j.get("text"):
            continue
        url = "https://www.linkedin.com/jobs-guest/jobs/api/jobPosting/%s" % j["id"]
        try:
            raw = urllib.request.urlopen(urllib.request.Request(url, headers=UA), timeout=15).read().decode("utf-8", "ignore")
        except (urllib.error.URLError, OSError):
            break
        m = re.search(r"show-more-less-html__markup[^>]*>(.*?)</div>", raw, re.S)
        j["text"] = text_of(m.group(1) if m else raw)[:8000]
        crit = text_of(" ".join(re.findall(r"job-criteria__text[^>]*>(.*?)<", raw, re.S)))
        if crit:
            j["text"] += " " + crit
        done += 1
        time.sleep(pause)
    return done


def as_feed_jobs(path, days=14, details=10):
    """Listings in the shape scout_feeds.fetch_source returns."""
    jobs = read_alerts(path, days)
    if details:
        linkedin_details(jobs, details)
    out = []
    for j in jobs:
        txt = j.get("text") or ""
        out.append(dict(company=j["company"] or "(company in the alert)", role=j["role"], url=j["url"],
                        location=j.get("location", ""), text=txt, remote_flag=None, source=j["source"]))
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--mbox", required=True, help="mailbox export folder or file")
    ap.add_argument("--days", type=int, default=14)
    ap.add_argument("--details", type=int, default=0, help="read this many LinkedIn descriptions")
    a = ap.parse_args()
    jobs = read_alerts(a.mbox, a.days)
    if a.details:
        linkedin_details(jobs, a.details)
    for j in jobs:
        print("%s | %s | %s | %s | %s%s" % (j["date"], j["source"], j["company"], j["role"], j["location"], " | text" if j.get("text") else ""))
        print("   ", j["url"])
    print("%d listings from alert emails in the last %d days" % (len(jobs), a.days), file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
