#!/usr/bin/env python3
"""Web Intelligence (WI1): discovery reliability, provenance, and public connectors.

Standard library only, Python 3.8+.
- Never replaces tracker.csv; stores additive provenance sidecars under $DATA_DIR/intel/.
- Uses locked, atomic writes for records.json and locked appends for runs.jsonl.
- Separates source_facts, deterministic decisions, evidence quotes, and ai_assessment.
"""
import hashlib
import html
import json
import os
import re
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urljoin

import cache_store
import hfcore

MAX_SNAPSHOT_CHARS = 8000
MAX_RUNS_KEEP = 200
_JSONLD_RE = re.compile(r'(?is)<script\b[^>]*type=["\']application/ld\+json["\'][^>]*>(.*?)</script>')
_TAG_RE = re.compile(r"<[^>]+>")
_SCRIPT_STYLE_RE = re.compile(r"(?is)<(script|style)\b.*?</\1>")
_TOKEN_RE = re.compile(r"[a-z0-9]+")


def _utc_now_iso():
    return datetime.now(timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def _text_of(raw_html):
    cleaned = _SCRIPT_STYLE_RE.sub(" ", html.unescape(raw_html or ""))
    return re.sub(r"\s+", " ", _TAG_RE.sub(" ", cleaned)).strip()


def _snapshot_hash(text):
    norm = re.sub(r"\s+", " ", str(text or "")).strip()
    return hashlib.sha256(norm.encode("utf-8")).hexdigest() if norm else ""


def _record_id(normalized_url, company, role):
    key = normalized_url or ("%s||%s" % (hfcore.norm(company), hfcore.norm(role)))
    return "rec-" + hashlib.sha256(key.encode("utf-8")).hexdigest()[:16]


def _role_tokens(role):
    return set(_TOKEN_RE.findall(hfcore.norm(role)))


def _jaccard(a, b):
    if not a or not b:
        return 0.0
    return len(a & b) / float(len(a | b))


def _intel_dir(data_dir):
    return Path(data_dir) / "intel"


def _records_path(data_dir):
    return _intel_dir(data_dir) / "records.json"


def _runs_path(data_dir):
    return _intel_dir(data_dir) / "runs.jsonl"


def _write_atomic(path, payload_dict):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    raw = (json.dumps(payload_dict, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    fd, tmp = tempfile.mkstemp(prefix=".hf-intel-", suffix=".tmp", dir=str(path.parent))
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


def _load_records_unlocked(data_dir):
    p = _records_path(data_dir)
    if not p.exists():
        return {"version": 1, "records": {}}
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(raw, dict) and isinstance(raw.get("records"), dict):
            return raw
    except (OSError, ValueError):
        try:
            bak = p.with_name("records.corrupt-%d.json" % int(time.time()))
            p.replace(bak)
        except OSError:
            pass
    return {"version": 1, "records": {}}


def load_records(data_dir):
    p = _records_path(data_dir)
    if not p.exists():
        return {}
    with hfcore.locked_file(p):
        return dict(_load_records_unlocked(data_dir).get("records") or {})


def load_runs(data_dir, limit=20):
    p = _runs_path(data_dir)
    if not p.exists():
        return []
    out = []
    with hfcore.locked_file(p):
        try:
            for line in p.read_text(encoding="utf-8", errors="ignore").splitlines():
                line = line.strip()
                if not line:
                    continue
                try:
                    obj = json.loads(line)
                    if isinstance(obj, dict):
                        out.append(obj)
                except ValueError:
                    continue
        except OSError:
            return []
    return list(reversed(out[-limit:])) if limit else list(reversed(out))


def append_run(data_dir, report):
    p = _runs_path(data_dir)
    p.parent.mkdir(parents=True, exist_ok=True)
    with hfcore.locked_file(p):
        lines = []
        if p.exists():
            try:
                lines = [ln for ln in p.read_text(encoding="utf-8", errors="ignore").splitlines() if ln.strip()]
            except OSError:
                lines = []
        lines.append(json.dumps(report, ensure_ascii=False))
        if len(lines) > MAX_RUNS_KEEP:
            lines = lines[-MAX_RUNS_KEEP:]
        raw = ("\n".join(lines) + "\n").encode("utf-8")
        fd, tmp = tempfile.mkstemp(prefix=".hf-runs-", suffix=".tmp", dir=str(p.parent))
        try:
            with os.fdopen(fd, "wb") as f:
                f.write(raw)
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, p)
        except BaseException:
            try:
                os.unlink(tmp)
            except OSError:
                pass
            raise


def reconcile_listing(records_map, tracker_rows, job):
    """Conservative identity reconciliation.

    Returns dict:
      - confirmed_duplicate: bool
      - matched_record_id: str
      - possible_duplicate_of: str (company · role or record_id when uncertain)
      - normalized_url: str
    """
    raw_url = (job.get("url") or "").strip()
    norm_u = cache_store.normalize_url(raw_url)
    comp_n = hfcore.norm(job.get("company") or "")
    role_n = hfcore.norm(job.get("role") or "")
    rtoks = _role_tokens(job.get("role") or "")

    # 1. Exact normalized URL match across intel records and tracker rows
    if norm_u:
        for rid, rec in (records_map or {}).items():
            sf = (rec or {}).get("source_facts") or {}
            if sf.get("normalized_url") and sf.get("normalized_url") == norm_u:
                return {"confirmed_duplicate": True, "matched_record_id": rid, "possible_duplicate_of": "", "normalized_url": norm_u}
        for row in tracker_rows or []:
            ru = cache_store.normalize_url(row.get("url") or "")
            if ru and ru == norm_u:
                return {"confirmed_duplicate": True, "matched_record_id": "", "possible_duplicate_of": "", "normalized_url": norm_u}

    # 2. Exact normalized (company, role) match
    if comp_n and role_n:
        for rid, rec in (records_map or {}).items():
            sf = (rec or {}).get("source_facts") or {}
            if hfcore.norm(sf.get("company") or "") == comp_n and hfcore.norm(sf.get("role") or "") == role_n:
                return {"confirmed_duplicate": True, "matched_record_id": rid, "possible_duplicate_of": "", "normalized_url": norm_u}
        for row in tracker_rows or []:
            if hfcore.norm(row.get("company") or "") == comp_n and hfcore.norm(row.get("role") or "") == role_n:
                return {"confirmed_duplicate": True, "matched_record_id": "", "possible_duplicate_of": "", "normalized_url": norm_u}

    # 3. Uncertain overlap (same company + high role token Jaccard >= 0.75, different URL): flag, do NOT merge
    if comp_n and len(rtoks) >= 2:
        for row in tracker_rows or []:
            if hfcore.norm(row.get("company") or "") != comp_n:
                continue
            other_toks = _role_tokens(row.get("role") or "")
            if _jaccard(rtoks, other_toks) >= 0.6:
                return {
                    "confirmed_duplicate": False,
                    "matched_record_id": "",
                    "possible_duplicate_of": "%s · %s" % (row.get("company") or "", row.get("role") or ""),
                    "normalized_url": norm_u,
                }
        for rid, rec in (records_map or {}).items():
            sf = (rec or {}).get("source_facts") or {}
            if hfcore.norm(sf.get("company") or "") != comp_n:
                continue
            other_toks = _role_tokens(sf.get("role") or "")
            if _jaccard(rtoks, other_toks) >= 0.6:
                return {
                    "confirmed_duplicate": False,
                    "matched_record_id": "",
                    "possible_duplicate_of": rid,
                    "normalized_url": norm_u,
                }

    return {"confirmed_duplicate": False, "matched_record_id": "", "possible_duplicate_of": "", "normalized_url": norm_u}


def extract_evidence(job, gate_result):
    """Extract verifiable quotes without inventing missing facts."""
    loc = (job.get("location") or "").strip()
    body = (job.get("text") or "").strip()
    rf = job.get("remote_flag")
    if rf is True:
        work_arr = "remote"
        work_q = "feed remote_flag=true"
    elif rf is False:
        work_arr = "onsite"
        work_q = "feed remote_flag=false"
    else:
        low = (loc + " " + body[:2000]).lower()
        m_rem = re.search(r"\b(fully remote|remote|work from home|distributed|teletrabajo|remoto)\b", low)
        m_hyb = re.search(r"\b(hybrid|on-site|onsite|in[- ]office)\b", low)
        if m_rem:
            work_arr = "remote"
            work_q = m_rem.group(0)
        elif m_hyb:
            work_arr = "hybrid" if "hybrid" in m_hyb.group(0) else "onsite"
            work_q = m_hyb.group(0)
        else:
            work_arr = "unknown"
            work_q = ""

    return {
        "location_quote": loc[:160],
        "work_arrangement": work_arr,
        "work_arrangement_quote": work_q[:120],
        "gate_quote": str(gate_result or "")[:160],
    }


def upsert_records_batch(data_dir, items):
    """Atomically upsert intelligence records while preserving first_discovered_at and historical evidence."""
    if not items:
        return {}
    p = _records_path(data_dir)
    p.parent.mkdir(parents=True, exist_ok=True)
    now = _utc_now_iso()
    with hfcore.locked_file(p):
        store = _load_records_unlocked(data_dir)
        recs = store.setdefault("records", {})
        for item in items:
            job = item["job"]
            raw_url = (job.get("url") or "").strip()
            norm_u = cache_store.normalize_url(raw_url)
            rid = item.get("matched_record_id") or _record_id(norm_u, job.get("company") or "", job.get("role") or "")
            existing = recs.get(rid) or {}
            prev_sf = existing.get("source_facts") or {}
            prev_ts = existing.get("timestamps") or {}
            prev_ev = existing.get("evidence") or {}
            prev_changes = list(existing.get("changes") or [])

            text = (job.get("text") or "").strip()
            snap_hash = _snapshot_hash(text)
            prev_hash = prev_sf.get("snapshot_sha256") or ""
            if prev_hash and snap_hash and snap_hash != prev_hash:
                prev_changes.append({"at": now, "field": "snapshot_sha256", "summary": "Posting text changed"})

            ev = extract_evidence(job, item.get("gate_result", ""))
            new_sf = {
                "company": (job.get("company") or prev_sf.get("company") or "").strip(),
                "role": (job.get("role") or prev_sf.get("role") or "").strip(),
                "raw_url": raw_url or prev_sf.get("raw_url") or "",
                "normalized_url": norm_u or prev_sf.get("normalized_url") or "",
                "source_name": (job.get("source") or prev_sf.get("source_name") or "").strip(),
                "source_type": (item.get("source_type") or prev_sf.get("source_type") or "").strip(),
                "published_at": (job.get("published_at") or prev_sf.get("published_at") or "").strip(),
                "location": (job.get("location") or prev_sf.get("location") or "").strip(),
                "work_arrangement": ev["work_arrangement"] if ev["work_arrangement"] != "unknown" else (prev_sf.get("work_arrangement") or "unknown"),
                "salary": (job.get("salary") or prev_sf.get("salary") or "").strip(),
                "snapshot_sha256": snap_hash or prev_hash,
                "snapshot_excerpt": (text[:MAX_SNAPSHOT_CHARS] if text else (prev_sf.get("snapshot_excerpt") or "")),
            }
            new_ev = {
                "location_quote": ev["location_quote"] or prev_ev.get("location_quote") or "",
                "work_arrangement_quote": ev["work_arrangement_quote"] or prev_ev.get("work_arrangement_quote") or "",
                "gate_quote": ev["gate_quote"] or prev_ev.get("gate_quote") or "",
            }
            recs[rid] = {
                "record_id": rid,
                "source_facts": new_sf,
                "timestamps": {
                    "first_discovered_at": prev_ts.get("first_discovered_at") or now,
                    "last_checked_at": now,
                },
                "evidence": new_ev,
                "deterministic": {
                    "gate_result": item.get("gate_result") or (existing.get("deterministic") or {}).get("gate_result") or "",
                    "possible_duplicate_of": item.get("possible_duplicate_of") or (existing.get("deterministic") or {}).get("possible_duplicate_of") or "",
                },
                "ai_assessment": item.get("ai_assessment") or existing.get("ai_assessment") or {},
                "changes": prev_changes[-20:],
            }
        _write_atomic(p, store)
        return dict(recs)


def latest_summary(data_dir):
    runs = load_runs(data_dir, limit=1)
    recs = load_records(data_dir)
    by_url = {}
    by_key = {}
    for rid, rec in recs.items():
        sf = rec.get("source_facts") or {}
        nu = sf.get("normalized_url") or ""
        if nu:
            by_url[nu] = rec
        cn = hfcore.norm(sf.get("company") or "")
        rn = hfcore.norm(sf.get("role") or "")
        if cn and rn:
            by_key["%s||%s" % (cn, rn)] = rec
    return {
        "latest_run": runs[0] if runs else None,
        "record_count": len(recs),
        "by_url": by_url,
        "by_key": by_key,
    }


# ---------- Public Connectors (Increment B) ----------
def _format_salary(sal):
    if not isinstance(sal, dict):
        return ""
    cur = str(sal.get("currency") or "").strip()
    val = sal.get("value")
    if isinstance(val, dict):
        mn, mx = val.get("minValue"), val.get("maxValue")
        unit = str(val.get("unitText") or "").strip().lower()
        if mn is not None and mx is not None:
            return ("%s %s-%s%s" % (cur, mn, mx, ("/" + unit if unit else ""))).strip()
        if mn is not None or mx is not None:
            return ("%s %s%s" % (cur, mn if mn is not None else mx, ("/" + unit if unit else ""))).strip()
    elif val is not None:
        return ("%s %s" % (cur, val)).strip()
    return ""


def _extract_jsonld_location(jl):
    locs = jl if isinstance(jl, list) else ([jl] if isinstance(jl, dict) else [])
    parts = []
    for loc in locs:
        if not isinstance(loc, dict):
            continue
        addr = loc.get("address") if isinstance(loc.get("address"), dict) else {}
        seg = [addr.get("addressLocality"), addr.get("addressRegion"), addr.get("addressCountry")]
        txt = ", ".join(str(x).strip() for x in seg if x)
        if txt:
            parts.append(txt)
        elif loc.get("name"):
            parts.append(str(loc["name"]).strip())
    return " | ".join(parts)


def parse_jsonld_jobpostings(html_body, base_url="", default_company=""):
    """Extract schema.org/JobPosting objects from HTML without inventing missing fields."""
    out = []
    for raw_json in _JSONLD_RE.findall(html_body or ""):
        raw_json = raw_json.strip()
        if not raw_json:
            continue
        try:
            data = json.loads(raw_json)
        except ValueError:
            continue
        nodes = []
        stack = data if isinstance(data, list) else [data]
        while stack:
            cur = stack.pop(0)
            if isinstance(cur, dict):
                if isinstance(cur.get("@graph"), list):
                    stack.extend(cur["@graph"])
                t = cur.get("@type")
                types = t if isinstance(t, list) else [t]
                if any(str(x).endswith("JobPosting") for x in types if x):
                    nodes.append(cur)
            elif isinstance(cur, list):
                stack.extend(cur)

        for jp in nodes:
            title = str(jp.get("title") or jp.get("name") or "").strip()
            if not title:
                continue
            org = jp.get("hiringOrganization")
            comp = (org.get("name") if isinstance(org, dict) else str(org or "")).strip() or default_company
            raw_u = str(jp.get("url") or base_url or "").strip()
            full_u = urljoin(base_url, raw_u) if (base_url and raw_u) else raw_u
            loc_type = str(jp.get("jobLocationType") or "").upper()
            loc_str = _extract_jsonld_location(jp.get("jobLocation"))
            remote_flag = True if "TELECOMMUTE" in loc_type else None
            if remote_flag is True and not loc_str:
                loc_str = "Remote"
            out.append({
                "company": comp,
                "role": title,
                "url": full_u,
                "location": loc_str,
                "text": _text_of(jp.get("description") or ""),
                "remote_flag": remote_flag,
                "published_at": str(jp.get("datePosted") or "").strip(),
                "salary": _format_salary(jp.get("baseSalary")),
            })
    return out


def parse_workable_jobs(raw_json, default_company=""):
    data = json.loads(raw_json) if isinstance(raw_json, str) else (raw_json or {})
    out = []
    for x in data.get("jobs", []):
        if not isinstance(x, dict):
            continue
        loc_parts = [x.get("city"), x.get("state"), x.get("country")]
        loc = ", ".join(str(p).strip() for p in loc_parts if p)
        if x.get("telecommuting") and "remote" not in loc.lower():
            loc = ("Remote · " + loc).strip(" ·") if loc else "Remote"
        out.append({
            "company": default_company,
            "role": str(x.get("title") or "").strip(),
            "url": str(x.get("url") or x.get("shortlink") or "").strip(),
            "location": loc,
            "text": _text_of(x.get("description") or x.get("department") or ""),
            "remote_flag": True if x.get("telecommuting") else None,
            "published_at": str(x.get("published_on") or "").strip(),
            "salary": "",
        })
    return out


def parse_smartrecruiters_jobs(raw_json, default_company=""):
    data = json.loads(raw_json) if isinstance(raw_json, str) else (raw_json or {})
    out = []
    for x in data.get("content", []):
        if not isinstance(x, dict):
            continue
        loc_obj = x.get("location") or {}
        loc = ", ".join(str(loc_obj.get(k)).strip() for k in ("city", "region", "country") if loc_obj.get(k))
        is_rem = loc_obj.get("remote")
        comp = ((x.get("company") or {}).get("name") or default_company or "").strip()
        ref = str(x.get("ref") or "").strip()
        if not ref and x.get("id") and comp:
            ref = "https://jobs.smartrecruiters.com/%s/%s" % (comp, x["id"])
        out.append({
            "company": comp,
            "role": str(x.get("name") or "").strip(),
            "url": ref,
            "location": loc,
            "text": _text_of((x.get("department") or {}).get("label", "") + " " + (x.get("typeOfEmployment") or {}).get("label", "")),
            "remote_flag": True if is_rem is True else (False if is_rem is False else None),
            "published_at": str(x.get("releasedDate") or "").strip(),
            "salary": "",
        })
    return out


def parse_recruitee_jobs(raw_json, default_company=""):
    data = json.loads(raw_json) if isinstance(raw_json, str) else (raw_json or {})
    out = []
    for x in data.get("offers", []):
        if not isinstance(x, dict):
            continue
        loc = str(x.get("location") or ", ".join(str(p).strip() for p in (x.get("city"), x.get("country")) if p)).strip()
        is_rem = x.get("remote")
        sal = ""
        if x.get("min_salary") or x.get("max_salary"):
            sal = "%s %s-%s" % (x.get("salary_currency") or "", x.get("min_salary") or "", x.get("max_salary") or "")
            sal = sal.strip()
        out.append({
            "company": default_company,
            "role": str(x.get("title") or "").strip(),
            "url": str(x.get("careers_url") or "").strip(),
            "location": loc,
            "text": _text_of((x.get("description") or "") + " " + (x.get("requirements") or "")),
            "remote_flag": True if is_rem is True else None,
            "published_at": str(x.get("published_at") or "").strip(),
            "salary": sal,
        })
    return out
