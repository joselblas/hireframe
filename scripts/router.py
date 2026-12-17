#!/usr/bin/env python3
"""Intelligent task router for Hireframe. Standard library only, Python 3.8+.

Routes each task to deterministic code, local models, or external models
according to user policy and privacy rules. Never silently switches to a
paid external provider.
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
    "browser_inspect": "deterministic",
    "job_scoring": "light",
    "job_analysis": "light",
    "job_classification": "light",
    "cv_adaptation": "complex",
    "cover_letter": "complex",
    "application_answers": "complex",
    "company_research": "complex",
    "career_strategy": "complex",
    "application_prep": "complex",
}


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


def route_task(task, privacy="local-only", escalate=False, policy=None, allow_cli_agents=False, trigger_source=None, cli_scheduled_allowed=False):
    tier = TASK_TIERS.get(task, "light")
    pol = policy or get_policy()
    if pol not in ROUTING_POLICIES:
        pol = "local_first"

    if tier == "deterministic":
        return {
            "mode": "deterministic",
            "provider": None,
            "reason": "deterministic code sufficient",
            "policy": pol,
            "escalated": False,
        }

    reg = providers.load_registry()
    # Phase 3.2.2: scheduled CLI execution remains inactive even if cli_scheduled_allowed is True.
    cli_permitted = bool(allow_cli_agents) and trigger_source == "user"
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
                    return {
                        "mode": "cli_agent",
                        "provider": target_cli,
                        "reason": "explicitly routed to CLI agent (%s)" % target_cli.get("name", target_cli.get("id")),
                        "policy": pol,
                        "escalated": False,
                    }
                return {
                    "mode": "error",
                    "provider": target_cli,
                    "error_code": code,
                    "reason": msg,
                    "policy": pol,
                    "escalated": False,
                }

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
                    return {
                        "mode": "cli_agent",
                        "provider": default_cli,
                        "reason": "routed to enabled default CLI agent (%s)" % default_cli.get("name", default_cli.get("id")),
                        "policy": pol,
                        "escalated": False,
                    }
                return {
                    "mode": "error",
                    "provider": default_cli,
                    "error_code": code,
                    "reason": msg,
                    "policy": pol,
                    "escalated": False,
                }
        return {
            "mode": "deterministic",
            "provider": None,
            "reason": "no compatible provider available under current privacy/routing settings",
            "policy": pol,
            "escalated": False,
        }

    if pol == "user_selected":
        p, reason = providers.select_provider(task, privacy=privacy)
        return {
            "mode": "model" if p else "deterministic",
            "provider": p,
            "reason": reason,
            "policy": pol,
            "escalated": False,
        }

    locals_ = [p for p in all_provs if p.get("is_local", False)]
    exts = [p for p in all_provs if not p.get("is_local", False)]

    chosen = None
    escalated = False

    if pol == "local_first":
        if locals_:
            chosen = locals_[0]
        elif privacy == "cloud-ok":
            # Only use external if user explicitly configured it and privacy is cloud-ok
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

    return {
        "mode": "model" if chosen else "deterministic",
        "provider": chosen,
        "reason": ("routed via %s" % pol) if chosen else "no compatible provider available",
        "policy": pol,
        "escalated": escalated,
    }
