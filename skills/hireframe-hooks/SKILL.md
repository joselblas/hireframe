---
name: hireframe-hooks
description: Turn true details into hooks that make recruiters ask, write the positioning sentence, run a six-second signal check, and adapt portfolio content to PDF, Figma, Canva, Notion or a website.
---

# hireframe hooks and portfolio formats

A hook is a true, specific, checkable detail that makes a reader stop skimming. Never bait. If it would embarrass the person when probed, retire it.

## Where the files live

- **Local agents / CLI (Claude Code, Codex, Gemini CLI, OpenCode, Goose, Aider):** Resolve `$DATA_DIR` in order: `$HIREFRAME_DATA`, the `DATA_DIR=` line in `~/.config/hireframe/config`, then `~/hireframe-private` (older installs: `~/Documents/hireframe-private`). Read and write personal files only inside `$DATA_DIR`, never inside this repository, and pass `$DATA_DIR/<file>` paths to `scripts/`.
- **Claude.ai Projects (web / desktop):** Read files uploaded to the Project and return new or updated files as downloads or code blocks for the person to save in their private folder (`~/hireframe-private` by default) and re-upload to the Project.

## Before you start
Read `career-context.md`, `career-vault.md` and `hooks.csv` if present in `$DATA_DIR` (locally) or in the Project (Claude.ai). A hook needs a vault atom graded M or confirmed R. E means "about" only. Q cannot be placed.

## Five kinds
Number, constraint, contrast, pair, plant.

## Strength test (0 or 1 each, keep 4 or 5)
Specific, checkable, relevant to the role, surprising, defensible in sixty seconds.

## Plant and pull
Up to three planted details per document, each tied to a story the person can tell for five minutes. Record the story, the question it invites and two follow-ups. Never plant what they cannot defend.

## Ledger
Maintain rows for `hooks.csv`: `id, hook, kind, atom, grade, story, invites, placed_in, role_fit, score, status`. Propose rows. The person saves them.

## Positioning
"For <who hires>, I <do what>, proven by <three things>." Then list every place (CV, portfolio, LinkedIn, cover note) that says something different or nothing.

## Signal check
From only the top third of a CV or first screen of a portfolio (text or screenshot), say what a recruiter infers: role, level, sector, one proof, the question they would ask. Compare with what the person wants. The gaps are the work. Then check that LinkedIn headline, About, education, CV and portfolio say the same role and proof. List mismatches. Save old profile text before changing it.

## Portfolio formats
Ask where the portfolio lives. Website: markdown per frame plus a prompt for their coding agent. Figma, Canva, Keynote, Slides: frame-by-frame spec with word caps and visual briefs. PDF: page list with size and link checks. Notion, Read.cv, Behance, LinkedIn Featured: blocks in platform order. Nowhere yet: a one-page proof sheet. For a "How I work with AI" page: real before/after numbers, what stays human, a real system they built, a dated log; if speed only moved the bottleneck, say so. You never claim to have edited a portfolio. The person applies the changes.

## Do not
Invent or round numbers, name confidential clients, claim skills the record does not support, use hooks to hide a gap.

Full detail: `playbooks/hooks.md`, `playbooks/portfolio-formats.md`, `templates/hooks.example.csv`, `templates/portfolio-brief.example.md`.
