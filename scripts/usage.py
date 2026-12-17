#!/usr/bin/env python3
"""Execution telemetry, usage tracking, and optional budget limits.
Standard library only, Python 3.8+.

Never invents cost information:
- External APIs with known per-million-token rates -> cost_basis='estimated_from_tokens'
- External APIs with unknown models or missing tokens -> cost_basis='unavailable'
- Local models -> cost_basis='local_hardware' (uses local hardware & electricity)
- CLI agents -> cost_basis='unavailable' unless tokens are reported
"""
import json
import os
import tempfile
from datetime import date, datetime
from pathlib import Path

import hfcore

# Approximate public USD per 1M tokens: (input_per_1m, output_per_1m)
# Used ONLY for clearly labeled estimates when provider reports token counts.
REFERENCE_RATES = {
    "gpt-4o": (2.50, 10.00),
    "gpt-4o-mini": (0.15, 0.60),
    "gpt-4.1": (2.00, 8.00),
    "gpt-4.1-mini": (0.40, 1.60),
    "o3-mini": (1.10, 4.40),
    "claude-sonnet-4": (3.00, 15.00),
    "claude-3-5-sonnet": (3.00, 15.00),
    "claude-3-5-haiku": (0.80, 4.00),
    "claude-3-7-sonnet": (3.00, 15.00),
    "gemini-2.5-flash": (0.15, 0.60),
    "gemini-2.5-pro": (1.25, 10.00),
    "gemini-2.0-flash": (0.10, 0.40),
    "mistral-large": (2.00, 6.00),
    "mistral-medium": (0.40, 2.00),
    "mistral-small": (0.10, 0.30),
    "codestral": (0.30, 0.90),
    "devstral": (0.40, 2.00),
}


def _write_atomic(path, text):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".hf-use-", suffix=".tmp", dir=str(path.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def estimate_cost(integration_type, model, input_tokens, output_tokens, reported_cost_usd=None):
    if isinstance(reported_cost_usd, (int, float)):
        return round(float(reported_cost_usd), 6), "measured"
    if integration_type == "local":
        return None, "local_hardware"
    if input_tokens is None and output_tokens is None:
        return None, "unavailable"
    m = (model or "").lower()
    rate = None
    for prefix, r in REFERENCE_RATES.items():
        if prefix in m:
            rate = r
            break
    if not rate:
        return None, "unavailable"
    in_tok = input_tokens or 0
    out_tok = output_tokens or 0
    cost = (in_tok / 1_000_000.0) * rate[0] + (out_tok / 1_000_000.0) * rate[1]
    return round(cost, 6), "estimated_from_tokens"


def record_execution(data_dir, rec):
    data_dir = Path(data_dir)
    data_dir.mkdir(parents=True, exist_ok=True)
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    itype = rec.get("integration_type") or "none"
    model = rec.get("model") or ""
    in_tok = rec.get("input_tokens")
    out_tok = rec.get("output_tokens")
    est_cost, basis = estimate_cost(itype, model, in_tok, out_tok, reported_cost_usd=rec.get("reported_cost_usd"))
    row = {
        "id": rec.get("id") or ("exec-" + datetime.now().strftime("%Y%m%d%H%M%S%f")[:18]),
        "task_id": rec.get("task_id") or "",
        "started_at": rec.get("started_at") or now,
        "completed_at": rec.get("completed_at") or now,
        "duration_ms": int(rec.get("duration_ms") or 0),
        "task": rec.get("task") or "",
        "workflow": rec.get("workflow") or "",
        "provider_id": rec.get("provider_id") or "",
        "provider_name": rec.get("provider_name") or "none",
        "integration_type": itype,
        "model": model,
        "status": rec.get("status") or "ok",
        "input_tokens": in_tok,
        "output_tokens": out_tok,
        "cached_tokens": rec.get("cached_tokens"),
        "usage_source": rec.get("usage_source") or ("provider" if (in_tok is not None or out_tok is not None) else "unavailable"),
        "estimated_cost_usd": est_cost,
        "cost_basis": basis,
        "files_affected": list(rec.get("files_affected") or []),
        "error": rec.get("error") or "",
        "summary": rec.get("summary") or "",
        "cache_hit": bool(rec.get("cache_hit", False)),
        "context_chars_raw": rec.get("context_chars_raw"),
        "context_chars_sent": rec.get("context_chars_sent"),
        "escalated": bool(rec.get("escalated", False)),
        "retries": int(rec.get("retries") or 0),
        "prompt_version": rec.get("prompt_version") or "",
        "routing_policy": rec.get("routing_policy") or "",
        "local_rss_mb": rec.get("local_rss_mb"),
    }
    p = data_dir / "executions.jsonl"
    try:
        with hfcore.locked_file(p):
            with open(p, "a", encoding="utf-8") as f:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")
    except OSError:
        pass
    actor = row["provider_name"] if row["provider_name"] != "none" else "hireframe"
    detail = row["summary"] or row["error"] or row["status"]
    files = ", ".join(row["files_affected"][:3])
    hfcore.log(data_dir, actor, row["task"] or row["workflow"], detail, files)
    return row


def list_executions(data_dir, limit=200):
    p = Path(data_dir) / "executions.jsonl"
    if not p.exists():
        return []
    rows = []
    try:
        for line in p.read_text(encoding="utf-8").splitlines():
            line = line.strip()
            if not line:
                continue
            try:
                rows.append(json.loads(line))
            except ValueError:
                continue
    except OSError:
        return []
    rows.reverse()
    return rows[:limit]


def load_limits(data_dir):
    p = Path(data_dir) / "usage-limits.json"
    default = {"monthly_limit_usd": None, "warning_threshold_pct": 80, "block_on_limit": False}
    if not p.exists():
        return default
    try:
        raw = json.loads(p.read_text(encoding="utf-8"))
        if isinstance(raw, dict):
            default.update(raw)
    except (OSError, ValueError):
        pass
    return default


def save_limits(data_dir, payload):
    cur = load_limits(data_dir)
    if "monthly_limit_usd" in payload:
        v = payload["monthly_limit_usd"]
        cur["monthly_limit_usd"] = float(v) if v not in (None, "", 0, "0") else None
    if "warning_threshold_pct" in payload:
        try:
            cur["warning_threshold_pct"] = max(1, min(100, int(payload["warning_threshold_pct"])))
        except (TypeError, ValueError):
            pass
    if "block_on_limit" in payload:
        cur["block_on_limit"] = bool(payload["block_on_limit"])
    _write_atomic(Path(data_dir) / "usage-limits.json", json.dumps(cur, indent=2) + "\n")
    return cur


def summarize_usage(data_dir):
    rows = list_executions(data_dir, limit=5000)
    today_str = date.today().isoformat()
    month_str = today_str[:7]
    limits = load_limits(data_dir)

    ext_requests = 0
    ext_in = 0
    ext_out = 0
    ext_cached = 0
    ext_cost_month = 0.0
    ext_measured_cost_month = 0.0
    ext_cost_today = 0.0
    ext_cost_all = 0.0
    has_estimated_cost = False
    has_unavailable_cost = False

    local_execs = 0
    local_ms = 0
    cli_execs = 0
    cli_ms = 0

    by_provider = {}
    by_workflow = {}

    total_runs = len(rows)
    model_calls = 0
    deterministic_runs = 0
    cache_hits = 0
    escalations = 0
    failures = 0
    total_retries = 0
    total_dur = 0
    ctx_reds = []
    succ_tokens = 0
    succ_count = 0
    succ_cost = 0.0
    succ_cost_count = 0

    for r in rows:
        itype = r.get("integration_type") or "none"
        started = str(r.get("started_at") or "")
        is_today = started.startswith(today_str)
        is_month = started.startswith(month_str)
        dur = int(r.get("duration_ms") or 0)
        in_t = r.get("input_tokens") or 0
        out_t = r.get("output_tokens") or 0
        cac_t = r.get("cached_tokens") or 0
        cost = r.get("estimated_cost_usd")
        is_hit = bool(r.get("cache_hit", False))
        total_dur += dur
        total_retries += int(r.get("retries") or 0)
        if r.get("escalated"):
            escalations += 1
        if r.get("status") in ("error", "fact_check_failed"):
            failures += 1
        else:
            succ_count += 1
            if in_t or out_t:
                succ_tokens += (in_t + out_t)
            if cost is not None:
                succ_cost += cost
                succ_cost_count += 1
        if is_hit:
            cache_hits += 1
        elif itype in ("local", "api"):
            model_calls += 1
        elif itype == "none":
            deterministic_runs += 1
        raw_c = r.get("context_chars_raw")
        sent_c = r.get("context_chars_sent")
        if raw_c and sent_c is not None and raw_c > 0:
            ctx_reds.append(max(0.0, (1.0 - (sent_c / float(raw_c))) * 100.0))

        if itype == "api":
            ext_requests += 1
            ext_in += in_t
            ext_out += out_t
            ext_cached += cac_t
            if cost is not None:
                has_estimated_cost = True
                ext_cost_all += cost
                if is_month:
                    ext_cost_month += cost
                    if r.get("cost_basis") == "measured":
                        ext_measured_cost_month += cost
                if is_today:
                    ext_cost_today += cost
            else:
                has_unavailable_cost = True
        elif itype == "local":
            local_execs += 1
            local_ms += dur
        elif itype == "cli_agent":
            cli_execs += 1
            cli_ms += dur

        access_kind = (
            "local" if itype in ("local", "local_llm")
            else "subscription_cli" if itype == "cli_agent"
            else "api_key" if itype == "api"
            else "deterministic"
        )
        pk = "%s|%s|%s" % (r.get("provider_name") or "none", itype, r.get("model") or "-")
        bp = by_provider.setdefault(pk, {
            "provider_name": r.get("provider_name") or "none",
            "integration_type": itype,
            "access_kind": access_kind,
            "model": r.get("model") or "-",
            "requests": 0,
            "duration_ms": 0,
            "input_tokens": 0,
            "output_tokens": 0,
            "cached_tokens": 0,
            "tokens_measured": False,
            "estimated_cost_usd": 0.0,
            "cost_measured_usd": 0.0,
            "cost_estimated_usd": 0.0,
            "has_cost": False,
            "cost_basis": "local_hardware" if itype == "local" else "unavailable",
            "errors": 0,
            "rate_limits": 0,
            "cache_hits": 0,
            "last_activity": "",
        })
        bp["requests"] += 1
        bp["duration_ms"] += dur
        bp["input_tokens"] += in_t
        bp["output_tokens"] += out_t
        bp["cached_tokens"] += cac_t
        if r.get("usage_source") == "provider" or (in_t > 0 or out_t > 0):
            bp["tokens_measured"] = True
        if is_hit:
            bp["cache_hits"] += 1
        err_str = str(r.get("error") or "")
        if r.get("status") in ("error", "fact_check_failed") or err_str:
            bp["errors"] += 1
            if "429" in err_str or "rate limit" in err_str.lower():
                bp["rate_limits"] += 1
        if started and (not bp["last_activity"] or started > bp["last_activity"]):
            bp["last_activity"] = started
        if cost is not None:
            bp["estimated_cost_usd"] += cost
            bp["has_cost"] = True
            cb = r.get("cost_basis") or "estimated_from_tokens"
            if cb == "measured":
                bp["cost_measured_usd"] += cost
            else:
                bp["cost_estimated_usd"] += cost
            if bp["cost_measured_usd"] > 0 and bp["cost_estimated_usd"] > 0:
                bp["cost_basis"] = "mixed"
            elif bp["cost_measured_usd"] > 0:
                bp["cost_basis"] = "measured"
            elif itype != "local":
                bp["cost_basis"] = "estimated_from_tokens"

        wf = r.get("workflow") or r.get("task") or "other"
        bw = by_workflow.setdefault(wf, {"workflow": wf, "requests": 0, "duration_ms": 0, "estimated_cost_usd": 0.0, "has_cost": False})
        bw["requests"] += 1
        bw["duration_ms"] += dur
        if cost is not None:
            bw["estimated_cost_usd"] += cost
            bw["has_cost"] = True

    mlim = limits.get("monthly_limit_usd")
    warn_pct = limits.get("warning_threshold_pct") or 80
    budget_status = "none"
    if mlim:
        pct_used = (ext_cost_month / mlim) * 100.0
        if pct_used >= 100.0:
            budget_status = "exceeded"
        elif pct_used >= warn_pct:
            budget_status = "warning"
        else:
            budget_status = "ok"

    return {
        "external": {
            "requests": ext_requests,
            "input_tokens": ext_in,
            "output_tokens": ext_out,
            "cached_tokens": ext_cached,
            "estimated_cost_today_usd": round(ext_cost_today, 4),
            "estimated_cost_month_usd": round(ext_cost_month, 4),
            "measured_cost_month_usd": round(ext_measured_cost_month, 4),
            "estimated_cost_total_usd": round(ext_cost_all, 4),
            "has_estimated_cost": has_estimated_cost,
            "has_unavailable_cost": has_unavailable_cost,
        },
        "local": {
            "executions": local_execs,
            "duration_ms": local_ms,
            "note": "Local inference uses your own hardware and electricity.",
        },
        "cli_agents": {
            "executions": cli_execs,
            "duration_ms": cli_ms,
            "note": "CLI agents do not consistently expose token or cost metrics.",
        },
        "by_provider": sorted(by_provider.values(), key=lambda x: -x["requests"]),
        "by_workflow": sorted(by_workflow.values(), key=lambda x: -x["requests"]),
        "recent_executions": [
            {
                "id": r.get("id") or "",
                "started_at": r.get("started_at") or "",
                "task": r.get("task") or "",
                "workflow": r.get("workflow") or "",
                "provider_name": r.get("provider_name") or "none",
                "model": r.get("model") or "",
                "integration_type": r.get("integration_type") or "none",
                "status": r.get("status") or "ok",
                "duration_ms": int(r.get("duration_ms") or 0),
                "input_tokens": r.get("input_tokens"),
                "output_tokens": r.get("output_tokens"),
                "usage_source": r.get("usage_source") or "unavailable",
                "estimated_cost_usd": r.get("estimated_cost_usd"),
                "cost_basis": r.get("cost_basis") or "unavailable",
                "cache_hit": bool(r.get("cache_hit", False)),
                "error": r.get("error") or "",
            }
            for r in rows[:20]
        ],
        "limits": limits,
        "budget_status": budget_status,
        "efficiency": {
            "total_runs": total_runs,
            "model_calls": model_calls,
            "deterministic_runs": deterministic_runs,
            "cache_hits": cache_hits,
            "calls_avoided": cache_hits + deterministic_runs,
            "cache_hit_rate_pct": round((cache_hits / float(cache_hits + model_calls)) * 100.0, 1) if (cache_hits + model_calls) > 0 else 0.0,
            "avg_duration_ms": int(total_dur / total_runs) if total_runs > 0 else 0,
            "tokens_per_successful_task": int(succ_tokens / succ_count) if (succ_count > 0 and succ_tokens > 0) else None,
            "avg_cost_per_successful_task": round(succ_cost / succ_cost_count, 5) if succ_cost_count > 0 else None,
            "avg_context_reduction_pct": round(sum(ctx_reds) / len(ctx_reds), 1) if ctx_reds else 0.0,
            "escalation_rate_pct": round((escalations / float(total_runs)) * 100.0, 1) if total_runs > 0 else 0.0,
            "failure_rate_pct": round((failures / float(total_runs)) * 100.0, 1) if total_runs > 0 else 0.0,
            "total_retries": total_retries,
            "local_share_pct": round(((local_execs + deterministic_runs) / float(total_runs)) * 100.0, 1) if total_runs > 0 else 0.0,
        },
    }


def check_budget(data_dir, provider_obj):
    if not provider_obj or not provider_obj.get("is_paid"):
        return True, ""
    summary = summarize_usage(data_dir)
    limits = summary["limits"]
    if limits.get("block_on_limit") and summary["budget_status"] == "exceeded":
        return False, "Monthly external API spending limit reached ($%.2f)." % (limits.get("monthly_limit_usd") or 0)
    return True, ""
