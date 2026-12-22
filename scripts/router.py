#!/usr/bin/env python3
"""Central Smart Router for Hireframe. Standard library only, Python 3.8+.

Selects deterministic code, local models, external API models, or CLI agents
for each task according to user policy, privacy, automation level, budgets,
and detected capabilities. Never silently falls back to a paid external API.
"""
import cli_agent_runner
import providers

ROUTING_POLICIES = (
    "local_first",
    "lowest_cost",
    "lowest_latency",
    "quality_first",
    "user_selected",
)

TASK_TIERS = {
    "url_normalization": "deterministic",
    "deduplication": "deterministic",
    "gate_filtering": "deterministic",
    "receptionist_routing": "deterministic",
    "reception_interpretation": "light",
    "repetitive_summary": "light",
    "browser_inspect": "deterministic",
    "daily_scout": "deterministic",
    "job_scoring": "light",
    "job_analysis": "light",
    "job_classification": "light",
    "cv_tailoring": "complex",
    "cv_adaptation": "complex",
    "cover_letter": "complex",
    "application_answers": "complex",
    "company_research": "complex",
    "career_strategy": "complex",
    "application_prep": "complex",
    "prepare_application": "complex",
    "analyze_job": "light",
}

CORE_ROUTING_TASKS = (
    "daily_scout",
    "job_scoring",
    "job_analysis",
    "cv_tailoring",
    "company_research",
    "application_prep",
    "browser_inspect",
    "receptionist_routing",
)


def classify_access_kind(provider_obj):
    if not provider_obj:
        return "deterministic"
    ptype = (provider_obj.get("type") or "").lower()
    if ptype in ("local", "local_llm"):
        return "local"
    if ptype == "cli_agent":
        return "subscription_cli"
    if ptype == "api":
        return "api_key"
    return "deterministic"


def get_policy():
    reg = providers.load_registry()
    pol = reg.get("routing_policy") or "local_first"
    return pol if pol in ROUTING_POLICIES else "local_first"


def set_policy(policy):
    if policy not in ROUTING_POLICIES:
        raise ValueError("Invalid routing policy: %s" % policy)
    reg = providers.load_registry()
    reg["routing_policy"] = policy
    providers.save_registry(reg, sync_config=False)
    return policy


def _is_light_model(p):
    m = (p.get("model") or "").lower()
    return any(k in m for k in ("mini", "flash", "haiku", "nano", "3b", "7b", "8b", "9b"))


def _evaluate_cli_agent(agent_obj, privacy):
    if privacy == "local-only" and not providers.is_trusted_local(agent_obj):
        return (
            "blocked",
            "privacy_blocked",
            "PRIVACY=local-only blocks cloud-backed CLI agent '%s'." % (agent_obj.get("name") or agent_obj.get("provider")),
        )
    _, contract = cli_agent_runner.get_agent_contract(agent_obj.get("provider") or "")
    if not contract or not contract.get("supported") or not contract.get("restrictions_enforceable"):
        reason = (contract or {}).get("unsupported_reason") or ("Unsupported CLI agent: %s" % agent_obj.get("provider"))
        return ("blocked", "unsupported_agent", reason)
    return ("ok", "", "")


def _check_provider_budget(data_dir, provider_obj):
    if not data_dir or not provider_obj or not provider_obj.get("is_paid"):
        return True, ""
    import usage
    return usage.check_budget(data_dir, provider_obj)


def _decorate(result, task, fallback_reason="", budget_ok=True):
    prov = result.get("provider")
    out = dict(result)
    out["access_kind"] = classify_access_kind(prov) if result.get("mode") != "deterministic" else "deterministic"
    out["fallback_reason"] = fallback_reason or ""
    out["requires_browser"] = bool(task == "browser_inspect")
    out["budget_ok"] = bool(budget_ok)
    return out


def route_task(
    task,
    privacy="local-only",
    escalate=False,
    policy=None,
    allow_cli_agents=False,
    trigger_source=None,
    cli_scheduled_allowed=False,
    data_dir=None,
    registry_override=None,
    required_capabilities=None,
):
    tier = TASK_TIERS.get(task, "light")
    reg = registry_override if isinstance(registry_override, dict) else providers.load_registry()
    pol = policy or reg.get("routing_policy") or "local_first"
    if pol not in ROUTING_POLICIES:
        pol = "local_first"

    if tier == "deterministic":
        return _decorate({
            "mode": "deterministic",
            "provider": None,
            "reason": "deterministic code sufficient",
            "policy": pol,
            "escalated": False,
        }, task)

    cli_permitted = bool(allow_cli_agents) and (
        trigger_source == "user" or (trigger_source == "scheduled" and bool(cli_scheduled_allowed))
    )
    req_caps = tuple(required_capabilities or ())
    if req_caps:
        if not cli_permitted:
            return _decorate({
                "mode": "blocked",
                "provider": None,
                "reason": "CLI agent execution is required for %s (%s) but not permitted" % (task, ", ".join(req_caps)),
                "policy": pol,
                "escalated": False,
                "required_capabilities": list(req_caps),
            }, task)
        import cli_agent_runner as _car
        for p in reg.get("providers", []):
            if not p.get("enabled", True) or p.get("type") != "cli_agent":
                continue
            caps = _car.get_agent_capabilities(p.get("cli_agent") or p.get("provider") or p.get("id"))
            if not all(caps.get(c) for c in req_caps):
                continue
            st, code, msg = _evaluate_cli_agent(p, privacy)
            if st == "ok":
                return _decorate({
                    "mode": "cli_agent",
                    "provider": p,
                    "capabilities": caps,
                    "required_capabilities": list(req_caps),
                    "reason": "routed to capability-compatible CLI agent (%s)" % p.get("name", p.get("id")),
                    "policy": pol,
                    "escalated": False,
                }, task)
        return _decorate({
            "mode": "blocked",
            "provider": None,
            "reason": "No authenticated CLI agent satisfies required capabilities: %s" % ", ".join(req_caps),
            "policy": pol,
            "escalated": False,
            "required_capabilities": list(req_caps),
        }, task)

    if cli_permitted:
        wr = reg.get("workflow_routing") or {}
        alias = {"analyze_job": "job_analysis", "prepare_application": "cv_tailoring"}.get(task, task)
        routed_id = wr.get(task) or wr.get(alias)
        if routed_id and routed_id != "default":
            target_cli = next(
                (p for p in reg.get("providers", []) if p.get("id") == routed_id and p.get("enabled", True) and p.get("type") == "cli_agent"),
                None,
            )
            if target_cli:
                st, code, msg = _evaluate_cli_agent(target_cli, privacy)
                if st == "ok":
                    return _decorate({
                        "mode": "cli_agent",
                        "provider": target_cli,
                        "reason": "explicitly routed to CLI agent (%s)" % target_cli.get("name", target_cli.get("id")),
                        "policy": pol,
                        "escalated": False,
                    }, task)
                return _decorate({
                    "mode": "error",
                    "provider": target_cli,
                    "error_code": code,
                    "reason": msg,
                    "policy": pol,
                    "escalated": False,
                }, task)

    all_provs = [
        p for p in reg.get("providers", [])
        if p.get("enabled", True) and p.get("type") != "cli_agent"
    ]
    if privacy == "local-only":
        all_provs = [p for p in all_provs if providers.is_trusted_local(p)]

    if not all_provs:
        if cli_permitted:
            da_id = reg.get("default_agent_id")
            default_cli = next(
                (p for p in reg.get("providers", []) if p.get("id") == da_id and p.get("enabled", True) and p.get("type") == "cli_agent"),
                None,
            )
            if default_cli:
                st, code, msg = _evaluate_cli_agent(default_cli, privacy)
                if st == "ok":
                    return _decorate({
                        "mode": "cli_agent",
                        "provider": default_cli,
                        "reason": "routed to enabled default CLI agent (%s)" % default_cli.get("name", default_cli.get("id")),
                        "policy": pol,
                        "escalated": False,
                    }, task)
                return _decorate({
                    "mode": "error",
                    "provider": default_cli,
                    "error_code": code,
                    "reason": msg,
                    "policy": pol,
                    "escalated": False,
                }, task)
        return _decorate({
            "mode": "deterministic",
            "provider": None,
            "reason": "no compatible provider available under current privacy/routing settings",
            "policy": pol,
            "escalated": False,
        }, task, fallback_reason="No compatible AI provider under current privacy/routing settings; using deterministic local rules.")

    if pol == "user_selected":
        if isinstance(registry_override, dict):
            wr = reg.get("workflow_routing") or {}
            alias = {"analyze_job": "job_analysis", "prepare_application": "cv_tailoring"}.get(task, task)
            rid = wr.get(task) or wr.get(alias)
            if rid and rid != "default":
                p = next((x for x in all_provs if x.get("id") == rid), None)
                reason = ("explicitly routed to %s" % p.get("name", rid)) if p else "explicit provider unavailable"
            else:
                dp_id = reg.get("default_provider_id")
                p = next((x for x in all_provs if x.get("id") == dp_id), None) or (all_provs[0] if all_provs else None)
                reason = ("default provider %s" % p.get("name", "")) if p else "no compatible provider"
        else:
            p, reason = providers.select_provider(task, privacy=privacy)
        if p:
            ok_b, bmsg = _check_provider_budget(data_dir, p)
            if not ok_b:
                locals_fb = [x for x in all_provs if x.get("is_local", False)]
                if locals_fb:
                    return _decorate({
                        "mode": "model",
                        "provider": locals_fb[0],
                        "reason": "budget limit reached for external API; using local model",
                        "policy": pol,
                        "escalated": False,
                    }, task, fallback_reason=bmsg, budget_ok=False)
                return _decorate({
                    "mode": "deterministic",
                    "provider": None,
                    "reason": bmsg,
                    "policy": pol,
                    "escalated": False,
                }, task, fallback_reason=bmsg, budget_ok=False)
        return _decorate({
            "mode": "model" if p else "deterministic",
            "provider": p,
            "reason": reason,
            "policy": pol,
            "escalated": False,
        }, task)

    locals_ = [p for p in all_provs if p.get("is_local", False)]
    exts = [p for p in all_provs if not p.get("is_local", False)]

    chosen = None
    escalated = False
    fallback_reason = ""
    budget_ok = True

    if pol == "local_first":
        if locals_:
            chosen = locals_[0]
        elif privacy == "cloud-ok":
            dp_id = reg.get("default_provider_id")
            chosen = next((p for p in exts if p["id"] == dp_id), None)
    elif pol == "lowest_cost":
        if locals_:
            chosen = locals_[0]
        elif exts:
            light_exts = [p for p in exts if _is_light_model(p)]
            chosen = light_exts[0] if light_exts else exts[0]
    elif pol == "lowest_latency":
        light_all = [p for p in all_provs if _is_light_model(p)]
        chosen = light_all[0] if light_all else (locals_[0] if locals_ else all_provs[0])
    elif pol == "quality_first":
        if (tier == "complex" or escalate) and exts:
            strong = [p for p in exts if not _is_light_model(p)]
            chosen = strong[0] if strong else exts[0]
            escalated = bool(escalate)
        elif locals_:
            chosen = locals_[0]
        elif exts:
            chosen = exts[0]

    if chosen:
        ok_b, bmsg = _check_provider_budget(data_dir, chosen)
        if not ok_b:
            budget_ok = False
            fallback_reason = bmsg
            if locals_ and not chosen.get("is_local", False):
                chosen = locals_[0]
            else:
                chosen = None

    return _decorate({
        "mode": "model" if chosen else "deterministic",
        "provider": chosen,
        "reason": ("routed via %s" % pol) if chosen else (fallback_reason or "no compatible provider available"),
        "policy": pol,
        "escalated": escalated,
    }, task, fallback_reason=fallback_reason, budget_ok=budget_ok)


def _is_provider_verified(prov_obj, local_rt):
    if not prov_obj:
        return True
    ptype = (prov_obj.get("type") or "").lower()
    if ptype in ("local", "local_llm"):
        pname = (prov_obj.get("provider") or "").lower()
        rt = (local_rt or {}).get(pname) or {}
        if rt.get("reachable"):
            return True
        return prov_obj.get("last_status") == "ok"
    return prov_obj.get("last_status") == "ok"


def _build_level_guide(auto, provs, browser_rt, privacy, local_rt):
    has_verified_ai = any(
        p.get("enabled", True)
        and (privacy == "cloud-ok" or providers.is_trusted_local(p))
        and _is_provider_verified(p, local_rt)
        for p in provs
    )
    has_browser = bool(browser_rt.get("available"))
    perms = auto.get("permissions") or {}
    fill_enabled = perms.get("fill_application_forms", "disabled") != "disabled"
    sched_cli = bool(auto.get("cli_agent_execution_enabled") and auto.get("scheduled_cli_agent_execution_enabled"))

    always_human = [
        "Submitting applications",
        "Sending external messages or emails",
        "Entering passwords, OTPs, or solving CAPTCHAs",
    ]

    guide = []
    for lvl in (1, 2, 3, 4):
        if lvl == 1:
            works = ["Deterministic job discovery & gate filtering", "Pipeline metrics & follow-up reminders", "Document Viewer & manual tracking"]
            unavail = ["AI job analysis & CV tailoring (disabled in Level 1)"]
            req = ["None (deterministic local rules only)"]
        elif lvl == 2:
            works = ["Deterministic discovery & pipeline metrics", "On-demand job analysis & CV drafts" if has_verified_ai else "Keyword analysis (no verified AI provider yet)"]
            unavail = ([] if has_verified_ai else ["AI analysis & CV tailoring (connect and test an AI provider)"]) + (
                ["Web form filling (disabled in Level 2 by default)"] if not fill_enabled else []
            )
            req = ["At least one verified local or external AI provider for AI tasks"]
        elif lvl == 3:
            works = ["Multi-step Nora coordination & parallel workflows", "Application draft preparation (pauses for approval)"]
            if has_browser:
                works.append("Agent Browser inspection" + (" & form prep" if fill_enabled else ""))
            unavail = ([] if has_verified_ai else ["AI-assisted CV tailoring (no verified AI provider)"]) + (
                ["Live Agent Browser (Playwright runtime unavailable)"] if not has_browser else []
            )
            req = ["Verified AI provider", "Playwright Chromium for browser steps"]
        else:
            works = ["Quality-first routing for complex tasks", "Scheduled discovery & draft preparation routines (when enabled)"]
            if sched_cli:
                works.append("Scheduled CLI agent execution (explicitly enabled)")
            unavail = ([] if has_verified_ai else ["Quality-first AI escalation (no verified AI provider)"]) + (
                ["Live Agent Browser (Playwright runtime unavailable)"] if not has_browser else []
            )
            req = ["Verified AI provider", "Playwright Chromium", "Explicitly enabled routines in Scheduler"]
        guide.append({
            "level": lvl,
            "works": works,
            "unavailable": unavail,
            "required_integrations": req,
            "requires_human": always_human,
        })
    return guide


def recommend_configuration(
    data_dir,
    level=None,
    privacy=None,
    policy_override=None,
    workflow_routing_override=None,
    allow_cli_override=None,
    allow_sched_cli_override=None,
):
    import automation
    import browser_runtime
    import hfcore
    import llm
    import usage

    cfg = hfcore.settings(data_dir, hfcore.read_config())
    eff_privacy = (privacy or cfg.get("PRIVACY") or "local-only").strip().lower()
    auto = automation.load_automation(data_dir)
    eff_level = int(level) if level in automation.AUTOMATION_LEVELS else int(auto.get("level") or 2)
    lpol = automation.get_level_policy({"level": eff_level})

    reg = providers.load_registry()
    sim_reg = {
        "version": reg.get("version", 1),
        "default_provider_id": reg.get("default_provider_id"),
        "default_agent_id": reg.get("default_agent_id"),
        "routing_policy": policy_override or reg.get("routing_policy") or "local_first",
        "workflow_routing": dict(workflow_routing_override) if isinstance(workflow_routing_override, dict) else dict(reg.get("workflow_routing") or {}),
        "providers": list(reg.get("providers") or []),
    }

    has_ext = any(not p.get("is_local", False) and p.get("enabled", True) for p in sim_reg["providers"])
    recommended_policy = "quality_first" if (eff_level == 4 and eff_privacy == "cloud-ok" and has_ext) else "local_first"

    is_sim = any(x is not None for x in (level, privacy, policy_override, workflow_routing_override, allow_cli_override, allow_sched_cli_override))
    eff_policy = policy_override or (lpol["routing_override"] if (lpol["routing_override"] and sim_reg["routing_policy"] != "user_selected") else sim_reg["routing_policy"])
    allow_cli = bool(lpol["allow_cli"] and (auto.get("cli_agent_execution_enabled", False) if allow_cli_override is None else allow_cli_override))
    allow_sched_cli = bool(auto.get("scheduled_cli_agent_execution_enabled", False) if allow_sched_cli_override is None else allow_sched_cli_override)

    browser_rt = browser_runtime.detect_runtime()
    local_rt = llm.local_runtime_status()
    usage_sum = usage.summarize_usage(data_dir)

    routes = []
    for task in CORE_ROUTING_TASKS:
        if not lpol["allow_ai"] and TASK_TIERS.get(task, "light") != "deterministic":
            r = _decorate({
                "mode": "deterministic",
                "provider": None,
                "reason": "Level 1 (Manual): AI execution disabled",
                "policy": "manual",
                "escalated": False,
            }, task)
        else:
            r = route_task(
                task,
                privacy=eff_privacy,
                escalate=bool(lpol["escalate_complex"]),
                policy=eff_policy,
                allow_cli_agents=allow_cli,
                trigger_source="user",
                cli_scheduled_allowed=allow_sched_cli,
                data_dir=data_dir,
                registry_override=sim_reg,
            )
        prov = r.get("provider")
        verified = _is_provider_verified(prov, local_rt) if prov else True
        if task == "browser_inspect" and not browser_rt.get("available"):
            verified = False
            r["fallback_reason"] = browser_rt.get("reason") or "Playwright runtime unavailable."
        wr_val = (sim_reg.get("workflow_routing") or {}).get(task)
        routes.append({
            "task": task,
            "tier": TASK_TIERS.get(task, "light"),
            "mode": r.get("mode"),
            "provider_id": (prov or {}).get("id", ""),
            "provider_name": (prov or {}).get("name", "none"),
            "model": (prov or {}).get("model", ""),
            "access_kind": r.get("access_kind", "deterministic"),
            "policy": r.get("policy", eff_policy),
            "reason": r.get("reason", ""),
            "fallback_reason": r.get("fallback_reason", ""),
            "verified_ok": verified,
            "requires_browser": bool(r.get("requires_browser")),
            "budget_ok": bool(r.get("budget_ok", True)),
            "is_override": bool(wr_val and wr_val != "default"),
        })

    warnings = []
    if not browser_rt.get("available"):
        warnings.append("Agent Browser runtime unavailable: " + (browser_rt.get("reason") or "install Playwright."))
    if eff_level >= 2 and not any(r["mode"] in ("model", "cli_agent") and r["verified_ok"] for r in routes):
        warnings.append("No verified AI provider is active under current privacy settings; AI tasks will fall back to deterministic rules.")
    if eff_privacy == "local-only" and has_ext:
        warnings.append("PRIVACY=local-only blocks configured external API/cloud CLI providers.")
    if usage_sum.get("budget_status") == "exceeded":
        warnings.append("Monthly external API spending limit exceeded.")

    return {
        "level": eff_level,
        "privacy": eff_privacy,
        "active_policy": eff_policy,
        "recommended_policy": recommended_policy,
        "is_simulation": is_sim,
        "routes": routes,
        "warnings": warnings,
        "level_guide": _build_level_guide(auto, sim_reg["providers"], browser_rt, eff_privacy, local_rt),
        "browser_runtime": browser_rt,
        "budget_status": usage_sum.get("budget_status", "none"),
    }


def apply_recommended_configuration(data_dir, level=None):
    import automation
    import hfcore

    if level is not None:
        lvl = int(level)
        if lvl in automation.AUTOMATION_LEVELS:
            automation.save_automation(data_dir, {"level": lvl, "apply_level_defaults": True})
    rec = recommend_configuration(data_dir)
    set_policy(rec["recommended_policy"])
    providers.set_workflow_routing({w: "default" for w in providers.WORKFLOWS})
    hfcore.log(
        data_dir,
        "settings",
        "restore recommended routing",
        "level=%d policy=%s" % (rec["level"], rec["recommended_policy"]),
        "providers.json",
    )
    return recommend_configuration(data_dir)


def get_control_centre_state(data_dir):
    import automation
    import browser_runtime
    import scheduler
    import usage

    auto = automation.load_automation(data_dir)
    prov = providers.list_providers(check_local=True)
    rec = recommend_configuration(data_dir)
    br_rt = browser_runtime.detect_runtime()
    br_sess = browser_runtime.BROWSER.status(data_dir)
    sched = scheduler.get_status(data_dir)
    usg = usage.summarize_usage(data_dir)
    return {
        "automation": auto,
        "recommendation": rec,
        "providers": prov,
        "browser": {"runtime": br_rt, "session": br_sess},
        "scheduler": sched,
        "usage": usg,
    }
