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

        # Scenario 2: Realistic plain-text headings career-context.md + cv_adaptation
        plain_cc = (
            "Career context (source of truth)\n\n"
            "Basics\nName: Alex Rivera\nHeadline: Staff Product Designer\nLocation: Madrid, Spain\n\n"
            "Professional summary\n12 years designing B2B developer tools and design systems.\n\n"
            "Skills and tools\n- Design Systems, Figma, Prototyping, Accessibility\n\n"
            "Tools\n- Storybook, CSS Tokens\n\n"
            "Employment history\n" + ("Northstar Labs — Staff Product Designer (2022-2026)\n- Led design system across 12 squads.\n" * 45) + "\n"
            "Portfolio and case studies\n" + ("Case study: unified token architecture.\n" * 30) + "\n"
            "Work preferences\nRemote only in EU/UK.\n\n"
            "Gaps and sensitive items\n6-month sabbatical in 2021.\n\n"
            "Do not claim\n- Never claim Kubernetes or Rust\n"
        )
        (data / "career-context.md").write_text(plain_cc, encoding="utf-8")
        sig_plain = cache_store.profile_signature(data)
        job_a = {"company": "Northstar", "role": "Staff Product Designer", "url": "https://example.com/a?utm_source=x", "location": "Remote", "text": "Design Systems, Figma, Accessibility.\n" * 15}
        job_b = {"company": "Cedar", "role": "Design Lead", "url": "https://example.com/b", "location": "Remote", "text": "Design Systems, Prototyping.\n" * 15}

        naive_prompt = (
            "Draft a concise tailored CV headline, 3-sentence summary, and a short cover note for %s at %s.\n"
            "Use ONLY the confirmed facts below. Never invent numbers, dates, or skills.\nFACTS:\n%s\n\nJOB:\n%s"
            % (job_a["role"], job_a["company"], plain_cc[:6000], job_a["text"][:3000])
        )
        naive_cv_chars = len(naive_prompt)
        ctx_cv = context_engine.build_context("cv_adaptation", data, job=job_a)
        m = ctx_cv["metrics"]
        has_dnc = "Never claim Kubernetes or Rust" in ctx_cv["user"]
        has_basics = "Alex Rivera" in ctx_cv["user"]

        key_a = {"company": job_a["company"], "role": job_a["role"], "url": cache_store.normalize_url(job_a["url"]), "text": job_a["text"][:3000]}
        key_b = {"company": job_b["company"], "role": job_b["role"], "url": cache_store.normalize_url(job_b["url"]), "text": job_b["text"][:3000]}
        miss_a = cs.get("cv_adaptation", key_a, config_sig=sig_plain) is None
        cs.put("cv_adaptation", key_a, {"draft_txt": "Draft A"}, config_sig=sig_plain)
        hit_a = cs.get("cv_adaptation", key_a, config_sig=sig_plain) is not None
        sep_b = cs.get("cv_adaptation", key_b, config_sig=sig_plain) is None
        (data / "career-context.md").write_text(plain_cc + "\n- Added skill: Motion\n", encoding="utf-8")
        inv_a = cs.get("cv_adaptation", key_a, config_sig=cache_store.profile_signature(data)) is None

        print("\nPlain-text cv_adaptation:")
        print("  Naive raw:        %d chars (~%d est. tokens)" % (naive_cv_chars, context_engine.estimate_tokens("x" * naive_cv_chars)))
        print("  Context Engine:   %d chars (~%d est. tokens), sections=%s" % (m["sent_chars"], m["est_tokens_sent"], m["sections_included"]))
        print("  Retained facts:   basics=%s do_not_claim=%s" % (has_basics, has_dnc))
        print("  Cache lifecycle:  miss=%s hit=%s job_sep=%s profile_invalidation=%s" % (miss_a, hit_a, sep_b, inv_a))


if __name__ == "__main__":
    run_benchmark()
