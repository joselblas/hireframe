#!/usr/bin/env python3
"""Free Starter: a routing profile for the existing Smart Router, and an honest usage estimator.

There is no second router here. Applying a profile only writes what router.route_task already reads:
registry["workflow_routing"] (task -> provider id), registry["routing_policy"], and the automation
permission to run CLI agents text-only. Everything else is decided by the router as before.

Rules:
* Only free tiers, local models and subscription quota the person has confirmed are used. Paid API providers
  are never selected: they stay available for an explicit choice.
* Availability and sign-in are checked again when the profile is planned, not read from an old discovery.
* Cloud-backed CLI agents need PRIVACY=cloud-ok. Applying the profile asks for that explicitly; without it
  only local providers are used.
* Numbers are labelled measured (recorded by a provider), estimated (this module's stated assumptions) or
  not reported (the provider does not expose it). Remaining quota is never invented.

Stdlib only, Python 3.8+.
"""
import json
import math
import sys
from datetime import date, datetime, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import automation  # noqa: E402
import hfcore  # noqa: E402
import llm  # noqa: E402
import provider_setup  # noqa: E402
import remote_ai  # noqa: E402
import providers  # noqa: E402
import router  # noqa: E402
import usage  # noqa: E402

PROFILES = {
    "free_starter": {
        "label": "Free Starter",
        "summary": "Free tiers, local models and subscription quota you already have. No paid API calls.",
        "order": {"cheapest": ("local", "remote", "free_tier", "subscription"),
                  "efficient": ("free_tier", "local", "remote", "subscription"),
                  "strong": ("subscription", "free_tier", "local")},
    },
    "free_starter_lean": {
        "label": "Free Starter (lean)",
        "summary": "Same rules, but nothing goes to subscription quota unless no free or local option exists. For when quota runs short.",
        "order": {"cheapest": ("local", "remote", "free_tier", "subscription"),
                  "efficient": ("local", "remote", "free_tier", "subscription"),
                  "strong": ("free_tier", "local", "subscription")},
    },
}

# Hireframe work, by what it needs. Task names are the Smart Router's own.
BUCKETS = {
    "cheapest": ("job_classification", "reception_interpretation", "repetitive_summary"),
    "efficient": ("job_scoring", "job_analysis", "analyze_job", "cover_letter", "application_answers", "company_research"),
    "strong": ("cv_tailoring", "cv_adaptation", "prepare_application", "application_prep", "career_strategy"),
}
BUCKET_TEXT = {
    "cheapest": "Simple classification, extraction and summaries: the cheapest reliable option.",
    "efficient": "Job analysis, ranking, cover letters and answers: an efficient model (facts are still checked by Hireframe).",
    "strong": "CV tailoring and complex reasoning: the strongest option you have included quota for.",
}
DETERMINISTIC_NOTE = "Discovery filters, dedupe, browser and form steps use Hireframe's own tools and no model."


# ------------------------------------------------------------------ candidates
def _template_key(p):
    return next((k for k, t in providers.PROVIDER_TEMPLATES.items() if t.get("type") == "cli_agent" and t.get("provider") == p.get("provider")), None)


def _antigravity_included(sess):
    """Antigravity reports its own limits. Gemini models with allowance left count as included quota."""
    rows = [q for q in (sess.get("quota") or []) if "gemini" in q.get("group", "").lower()]
    return any(q.get("remaining", "").strip().rstrip("%").replace(".", "").isdigit() and float(q["remaining"].strip().rstrip("%")) > 0 for q in rows)


def collect_candidates(reg, privacy, allow_cloud, revalidate=True, runner=None):
    """Return (eligible, excluded). Each eligible: {id, name, kind, type, evidence}. kind is
    local | remote | free_tier | subscription. Every decision uses provider_setup.provider_state, so this screen
    and the routing can never disagree about what is signed in or usable."""
    eligible, excluded = [], []
    local_rt = llm.local_runtime_status()
    for p in reg.get("providers", []):
        name = p.get("name") or p.get("id")
        if not p.get("enabled", True):
            excluded.append({"id": p["id"], "name": name, "reason": "Turned off."})
            continue
        ptype = p.get("type")
        if ptype == "api":
            excluded.append({"id": p["id"], "name": name, "reason": "Paid API: kept for when you choose it explicitly."})
        elif ptype in ("local", "local_llm"):
            rt = local_rt.get({"lm_studio": "lmstudio", "llama_cpp": "llamacpp"}.get(p.get("provider"), p.get("provider")), {})
            if not (rt.get("reachable") and rt.get("models")):
                excluded.append({"id": p["id"], "name": name, "reason": "Not running or no model installed."})
            elif not providers.is_trusted_local(p):
                excluded.append({"id": p["id"], "name": name, "reason": "Not a local endpoint."})
            else:
                eligible.append({"id": p["id"], "name": name, "kind": "local", "type": "local", "evidence": "Runs on this computer."})
        elif ptype == "cli_agent":
            key = _template_key(p)
            cat = provider_setup.CATALOG.get(key or "")
            if not cat:
                excluded.append({"id": p["id"], "name": name, "reason": "Not in the supported list."})
                continue
            st = provider_setup.provider_state(key, reg=reg)
            if not st["states"]["installed"]:
                excluded.append({"id": p["id"], "name": name, "reason": "Not installed."})
                continue
            if not st["states"]["usable"]:
                excluded.append({"id": p["id"], "name": name, "reason": st["unsupported_reason"] or "No verified text-only mode."})
                continue
            if not st["states"]["authenticated"] and st["session"]["state"] in ("none", "expired"):
                excluded.append({"id": p["id"], "name": name, "reason": st["status_line"], "action": "sign_in"})
                continue
            remote = key == "opencode" and bool((p.get("model") or "").count("/"))
            if remote:
                pid_, _, _ = (p.get("model") or "").partition("/")
                is_tailnet = any(x["id"] == pid_ and x["tailnet"] for x in remote_ai.opencode_providers())
            if not allow_cloud and not (remote and is_tailnet):
                excluded.append({"id": p["id"], "name": name, "reason": "Cloud-backed: needs your OK to send task text to its provider."})
                continue
            if revalidate:
                res = providers.test_provider(p["id"])
                if not res.get("ok"):
                    excluded.append({"id": p["id"], "name": name, "reason": "Failed its check just now: %s" % (res.get("error") or "no answer")[:140]})
                    continue
                p = next((x for x in providers.load_registry()["providers"] if x["id"] == p["id"]), p)
            elif not (p.get("last_status") == "ok" and p.get("auth_verified")):
                excluded.append({"id": p["id"], "name": name, "reason": "Not tested and signed in yet."})
                continue
            if remote:
                prof = p.get("remote_profile")
                tier = remote_ai.tier_of(prof)
                if tier == "unavailable" or not prof:
                    excluded.append({"id": p["id"], "name": name, "reason": "The remote model has not been measured yet or its last measurement failed. Run its test first.", "action": "test_remote"})
                    continue
                eligible.append({"id": p["id"], "name": name, "kind": "remote", "type": "cli_agent", "tier": tier,
                                 "evidence": "Your own model server; measured %.0fs, %s." % ((prof.get("latency_ms") or 0) / 1000.0, "complete" if prof.get("complete") else "incomplete answer")})
                continue
            billing = st["billing"]
            kind = cat["cost_model"]
            if key == "antigravity" and _antigravity_included(st["session"]):
                kind, billing = "subscription", "subscription"
            if billing == "api":
                excluded.append({"id": p["id"], "name": name, "reason": "Signed in with an API key, so every request is billed."})
                continue
            if kind == "subscription":
                if billing != "subscription":
                    excluded.append({"id": p["id"], "name": name, "reason": "Confirm you use your subscription's included quota, not an API key.", "needs_confirmation": "billing"})
                    continue
                evidence = "Signed in with a subscription (%s)." % (st["session"]["method"])
            elif kind == "free_tier":
                evidence = "Free tier with limits; the provider does not report what is left."
            else:
                if billing not in ("free", "subscription"):
                    excluded.append({"id": p["id"], "name": name, "reason": "Cost depends on your account: confirm it is free or included.", "needs_confirmation": "billing"})
                    continue
                kind = "free_tier" if billing == "free" else "subscription"
                evidence = "You confirmed it is %s." % ("free" if billing == "free" else "included in your plan")
            eligible.append({"id": p["id"], "name": name, "kind": kind, "type": "cli_agent", "evidence": evidence})
    return eligible, excluded


def _pick(eligible, bucket_order, bucket, i):
    """First kind in order that has candidates; tasks rotate over equals so no one provider takes everything."""
    for kind in bucket_order:
        pool = [c for c in eligible if c["kind"] == kind and not (kind == "remote" and (bucket == "strong" or (bucket == "efficient" and c.get("tier") != "standard")))]
        if pool:
            return pool[i % len(pool)]
    return None


def build_plan(reg, privacy, allow_cloud, profile="free_starter", revalidate=True, runner=None):
    prof = PROFILES.get(profile) or PROFILES["free_starter"]
    eligible, excluded = collect_candidates(reg, privacy, allow_cloud, revalidate=revalidate, runner=runner)
    routing = {}
    for bucket, tasks in BUCKETS.items():
        for i, t in enumerate(tasks):
            pick = _pick(eligible, prof["order"][bucket], bucket, i)
            routing[t] = {"bucket": bucket, "provider_id": pick["id"] if pick else "", "provider": pick["name"] if pick else "Hireframe's own rules",
                          "kind": pick["kind"] if pick else "deterministic", "why": BUCKET_TEXT[bucket], "evidence": pick["evidence"] if pick else ""}
    return {"profile": profile, "label": prof["label"], "summary": prof["summary"], "routing": routing, "eligible": eligible, "excluded": excluded,
            "deterministic": DETERMINISTIC_NOTE, "cloud_allowed": bool(allow_cloud), "privacy": privacy,
            "needs_cloud": any(c["type"] == "cli_agent" and c["kind"] != "remote" for c in eligible)}


def plan(profile="free_starter", allow_cloud=None, revalidate=True):
    reg = providers.load_registry()
    privacy = (hfcore.read_config().get("PRIVACY") or "local-only").strip().lower()
    cloud = (privacy == "cloud-ok") if allow_cloud is None else bool(allow_cloud)
    out = build_plan(reg, privacy, cloud, profile=profile, revalidate=revalidate)
    out["active"] = (reg.get("routing_profile") or {}).get("id") == profile
    return out


# ------------------------------------------------------------------ apply
def apply(data_dir, profile="free_starter", allow_cloud=False, confirm_billing=None):
    """Write the profile into the existing registry and automation settings. Test results are fresh."""
    confirm_billing = confirm_billing or {}
    if confirm_billing:
        with hfcore.locked_file(providers._registry_path()):
            reg0 = providers._load_registry_unlocked()
            for pid, mode in confirm_billing.items():
                rec = next((x for x in reg0["providers"] if x["id"] == pid), None)
                if rec and mode in ("subscription", "free", "api"):
                    rec["billing_mode"] = mode
            providers._write_atomic(providers._registry_path(), reg0)
    cfg = hfcore.read_config()
    privacy = (cfg.get("PRIVACY") or "local-only").strip().lower()
    if allow_cloud and privacy != "cloud-ok":
        cfg["PRIVACY"] = "cloud-ok"
        hfcore.write_config(cfg)
        privacy = "cloud-ok"
        hfcore.log(data_dir, "dashboard", "privacy updated", "cloud-ok (Free Starter, confirmed by you)")
    reg = providers.load_registry()
    pl = build_plan(reg, privacy, privacy == "cloud-ok", profile=profile, revalidate=True)
    with hfcore.locked_file(providers._registry_path()):
        reg = providers._load_registry_unlocked()
        wr = reg.setdefault("workflow_routing", {})
        for task, r in pl["routing"].items():
            local = next((c for c in pl["eligible"] if c["id"] == r["provider_id"] and c["type"] == "local"), None)
            # A local provider is chosen by the router's own policy; only CLI agents need an explicit route.
            wr[task] = r["provider_id"] if (r["provider_id"] and not local) else "default"
        # local_first never picks an external API on its own except the registry's default provider, so a paid
        # API that was the default is set aside (kept, configured) rather than left as a silent fallback.
        reg["routing_policy"] = "local_first"
        prev = reg.get("default_provider_id") or ""
        dp = next((x for x in reg["providers"] if x["id"] == prev), None)
        local_ids = [c["id"] for c in pl["eligible"] if c["type"] == "local"]
        kept_prev = ""
        if dp and dp.get("type") == "api":
            kept_prev = prev
            reg["default_provider_id"] = local_ids[0] if local_ids else ""
        reg["routing_profile"] = {"id": profile, "applied_at": datetime.now().isoformat(timespec="seconds"),
                                  "providers": sorted({r["provider_id"] for r in pl["routing"].values() if r["provider_id"]}),
                                  "excluded": pl["excluded"], "previous_default_provider_id": kept_prev}
        providers.save_registry(reg, sync_config=True)
    uses_cli = any(c["type"] == "cli_agent" for c in pl["eligible"])
    if uses_cli:
        automation.save_automation(data_dir, {"cli_agent_execution_enabled": True})
    hfcore.log(data_dir, "dashboard", "routing profile applied", "%s: %d provider(s) in use" % (profile, len(pl["eligible"])))
    pl["applied"] = True
    pl["scheduled_note"] = ("Scheduled runs use local models or Hireframe's own rules until you also allow scheduled CLI execution in Automation."
                            if uses_cli else "")
    return pl


# ------------------------------------------------------------------ usage estimator
SCENARIO = {
    "name": "Normal use",
    "description": "22 working days a month: one daily run scoring 15 new listings, 2 job analyses, 3 tailored CVs, 3 cover letters or answer sets and 5 questions to Nora each day.",
    "working_days": 22,
    "per_day": {"job_scoring": 15, "job_analysis": 2, "cv_tailoring": 3, "cover_letter": 3, "reception_interpretation": 5},
}
# Assumed output size per call (tokens) when no provider has reported one. Inputs are estimated from your own files.
ASSUMED_OUTPUT_TOKENS = {"job_scoring": 150, "job_analysis": 600, "cv_tailoring": 1800, "cover_letter": 500, "reception_interpretation": 200}
JOB_TEXT_CHARS = 3000
CONTEXT_CHARS_CAP = 6000


def _measured(data_dir, days=30):
    """What was really recorded in the last `days`, per provider and per task."""
    since = (datetime.now() - timedelta(days=days)).strftime("%Y-%m-%d")
    by_task, by_provider = {}, {}
    for r in usage.list_executions(data_dir, limit=5000):
        if str(r.get("started_at") or "")[:10] < since or r.get("status") in ("error", "fact_check_failed"):
            continue
        if r.get("integration_type") in (None, "none"):
            continue
        reported = r.get("input_tokens") is not None or r.get("output_tokens") is not None
        for bucket, key in ((by_task, r.get("task") or "unknown"), (by_provider, r.get("provider_id") or r.get("provider_name") or "unknown")):
            b = bucket.setdefault(key, {"requests": 0, "tokens": 0, "reported": 0, "in": 0, "out": 0})
            b["requests"] += 1
            if reported:
                b["reported"] += 1
                b["in"] += int(r.get("input_tokens") or 0)
                b["out"] += int(r.get("output_tokens") or 0)
                b["tokens"] += int(r.get("input_tokens") or 0) + int(r.get("output_tokens") or 0)
    return by_task, by_provider


def _est_input_tokens(data_dir):
    try:
        ctx = len((Path(data_dir) / "career-context.md").read_text(encoding="utf-8"))
    except OSError:
        ctx = 0
    return int(math.ceil((min(ctx, CONTEXT_CHARS_CAP) + JOB_TEXT_CHARS) / 4.0)), ctx > 0


def estimate(data_dir, scenario=None, privacy=None):
    """Monthly picture under a stated scenario. Routes come from the Smart Router itself, so the estimate follows
    what would really happen; quotas come only from what the person entered."""
    sc = dict(SCENARIO if scenario is None else scenario)
    reg = providers.load_registry()
    cfg = hfcore.read_config()
    privacy = privacy or (cfg.get("PRIVACY") or "local-only").strip().lower()
    by_task, by_provider = _measured(data_dir)
    in_est, has_ctx = _est_input_tokens(data_dir)
    auto = automation.load_automation(data_dir)
    allow_cli = bool(auto.get("cli_agent_execution_enabled"))
    tasks_out, per_provider = [], {}
    for task, per_day in sc["per_day"].items():
        monthly = int(per_day) * int(sc["working_days"])
        route = router.route_task(task, privacy=privacy, allow_cli_agents=allow_cli, trigger_source="user", data_dir=data_dir)
        prov = route.get("provider") or {}
        pid = prov.get("id") or "none"
        m = by_task.get(task)
        if m and m["reported"] >= 3:
            tin, tout, basis = m["in"] / m["reported"], m["out"] / m["reported"], "measured"
        else:
            tin, tout, basis = in_est, ASSUMED_OUTPUT_TOKENS.get(task, 300), "estimated"
        tokens = int(monthly * (tin + tout))
        tasks_out.append({"task": task, "per_month": monthly, "provider_id": pid, "provider": prov.get("name") or "Hireframe's own rules",
                          "mode": route.get("mode"), "tokens_per_call": int(tin + tout), "tokens_basis": basis, "tokens_month": tokens if pid != "none" else 0})
        if pid != "none":
            d = per_provider.setdefault(pid, {"provider_id": pid, "provider": prov.get("name"), "requests_month": 0, "tokens_month": 0, "basis": set(), "workloads": {}})
            d["requests_month"] += monthly
            d["tokens_month"] += tokens
            d["basis"].add(basis)
            d["workloads"][task] = tokens
    total_tokens = sum(d["tokens_month"] for d in per_provider.values()) or 1
    out_providers = []
    for pid, d in per_provider.items():
        rec = next((x for x in reg["providers"] if x["id"] == pid), {}) or {}
        q = rec.get("quota") or {}
        row = {"provider_id": pid, "provider": d["provider"], "requests_month": d["requests_month"], "tokens_month": d["tokens_month"],
               "basis": "measured" if d["basis"] == {"measured"} else ("estimated" if "measured" not in d["basis"] else "mixed"),
               "share_pct": round(100.0 * d["tokens_month"] / total_tokens, 1),
               "top_workloads": sorted(d["workloads"], key=lambda k: -d["workloads"][k])[:3],
               "last_30_days": by_provider.get(pid) or by_provider.get(d["provider"]) or {"requests": 0, "reported": 0},
               "quota": {"status": "not reported", "note": "This provider does not report remaining quota. Enter your plan's limit to see an estimate."}}
        if q.get("amount"):
            per_month_factor = {"day": 30.0, "week": 4.345, "month": 1.0}.get(q.get("period"), 1.0)
            allowance = float(q["amount"]) * per_month_factor
            need = row["requests_month"] if q.get("unit") == "requests" else row["tokens_month"]
            days = 30.0 * allowance / need if need else None
            row["quota"] = {"status": "you entered", "amount": q["amount"], "unit": q.get("unit"), "period": q.get("period"),
                            "estimated_days_of_capacity": round(days, 1) if days is not None else None,
                            "sustainable": bool(days is None or days >= 30), "basis": "estimated"}
        out_providers.append(row)
    known = [p for p in out_providers if p["quota"]["status"] == "you entered"]
    risky = [p for p in known if not p["quota"]["sustainable"]]
    if not out_providers:
        verdict = {"state": "no_model_use", "text": "Nothing in this scenario would use a model: Hireframe's own rules handle it."}
    elif risky:
        verdict = {"state": "at_risk", "text": "%s would run out before the month ends under this scenario." % ", ".join(p["provider"] for p in risky),
                   "suggestion": "free_starter_lean"}
    elif len(known) == len(out_providers):
        verdict = {"state": "sustainable", "text": "Within the limits you entered, under this scenario."}
    else:
        verdict = {"state": "unknown", "text": "Cannot say: some providers do not report their limit. Enter it to get an estimate."}
    return {"scenario": sc, "has_context_file": has_ctx, "tasks": tasks_out, "providers": out_providers, "verdict": verdict,
            "basis_note": "Measured = recorded by a provider in the last 30 days. Estimated = this scenario's assumptions plus the size of your own files. "
                          "No provider benchmark exists in Hireframe, so none is quoted."}


def set_quota(provider_id, amount, unit, period):
    if unit not in ("requests", "tokens") or period not in ("day", "week", "month"):
        raise ValueError("unit must be requests or tokens, period day, week or month.")
    amount = float(amount)
    if amount <= 0:
        raise ValueError("amount must be positive.")
    with hfcore.locked_file(providers._registry_path()):
        reg = providers._load_registry_unlocked()
        rec = next((x for x in reg["providers"] if x["id"] == provider_id), None)
        if not rec:
            raise LookupError("Provider not found: " + provider_id)
        rec["quota"] = {"amount": amount, "unit": unit, "period": period, "source": "entered by you", "at": date.today().isoformat()}
        providers._write_atomic(providers._registry_path(), reg)
    return rec["quota"]
