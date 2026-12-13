#!/usr/bin/env python3
"""Repeatable offline benchmark for the Hireframe Efficiency Engine.
Compares naive full-context uncached scoring vs Efficiency Engine
(context budgeting + deterministic pre-filter + exact caching).
"""
import sys
import tempfile
from pathlib import Path

REPO = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO / "scripts"))

import cache_store  # noqa: E402
import context_engine  # noqa: E402
import scout_feeds  # noqa: E402


def run_benchmark():
    with tempfile.TemporaryDirectory() as tmp:
        data = Path(tmp)
        cc = (
            "# Career context\n\n"
            "## Basics\nName: Alex Rivera\nLocation: Madrid, Spain\n\n"
            "## Skills\n- Figma, Design Systems, Accessibility, Prototyping, User Research\n\n"
            "## Employment history\n" + ("### Senior Designer, Acme (2020-2024)\n- Led design system across 12 squads.\n" * 40) + "\n"
            "## Do not claim\n- Kubernetes, Rust\n"
        )
        (data / "career-context.md").write_text(cc, encoding="utf-8")
        (data / "profile.yml").write_text("target_roles:\n  - Senior Product Designer\n", encoding="utf-8")

        jobs = [
            {"company": "Alpha", "role": "Senior Product Designer", "url": "https://example.com/j1?utm_source=li", "location": "Remote", "text": "Figma, Design Systems, Accessibility, Prototyping, User Research.\n" * 10},
            {"company": "Beta", "role": "Backend Engineer", "url": "https://example.com/j2", "location": "Remote", "text": "Kubernetes, Rust, Go, Distributed Systems."},
            {"company": "Alpha", "role": "Senior Product Designer", "url": "https://example.com/j1?ref=hn", "location": "Remote", "text": "Figma, Design Systems, Accessibility, Prototyping, User Research.\n" * 10},
        ]

        naive_chars = sum(len(cc) + len(j["text"]) for j in jobs)
        naive_calls = len(jobs)

        cs = cache_store.CacheStore(data)
        sig = cache_store.profile_signature(data)
        eff_chars = 0
        eff_calls = 0
        cache_hits = 0
        prefiltered = 0

        for j in jobs:
            rs, _, _, _ = scout_feeds.rough_score(j, cc.lower())
            if rs < 2.2:
                prefiltered += 1
                continue
            key_p = {"role": j["role"], "company": j["company"], "url": cache_store.normalize_url(j["url"]), "text": j["text"][:3000]}
            if cs.get("job_scoring", key_p, config_sig=sig) is not None:
                cache_hits += 1
                continue
            ctx = context_engine.build_context("job_matching", data, job=j)
            eff_chars += ctx["metrics"]["sent_chars"]
            eff_calls += 1
            cs.put("job_scoring", key_p, {"score": 4.5}, config_sig=sig)

        char_red = round((1.0 - (eff_chars / float(naive_chars))) * 100.0, 1)
        print("Baseline (naive):   %d model calls, %d chars sent" % (naive_calls, naive_chars))
        print("Efficiency Engine:  %d model calls, %d chars sent (%.1f%% reduction)" % (eff_calls, eff_chars, char_red))
        print("Avoided calls:      %d pre-filtered, %d cache hits" % (prefiltered, cache_hits))


if __name__ == "__main__":
    run_benchmark()
