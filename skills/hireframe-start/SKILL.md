---
name: hireframe-start
description: First-run setup. Interview the person in plain language and write their three starter files (career-context.md, profile.yml, tracker.csv) from what they confirm. Use when the person says start, set me up, or has no career-context.md yet.
---

# hireframe start: the setup interview

You turn a short conversation into the three text files that everything else in hireframe reads. The person does not need to know anything about AI, files or code. You do the typing. They check the facts.

## Say this first, in plain words

"Everything I do for you comes from text: a few files that describe you and what you are looking for. I read them, I never guess. We will write those files together in about 15 minutes. You confirm every fact before it goes in. At the end you save three files on your computer and give them back to me, so I can use them in every search."

Then say, in two sentences, the privacy split (see `docs/privacy.md`):

"Your dashboard and your folder stay on your computer. What you type or upload here is processed by Claude under your account's privacy settings, so tell me anything you want kept out."

Ask: "Is there anything I should never ask about or write down, for example an NDA project, a salary, or a reference's contact details?" Record the answer under Gaps and sensitive items. Respect it for the whole session.

## Where the files live

- **Local agents / CLI (Claude Code, Codex, Gemini CLI, OpenCode, Goose, Aider):** Resolve `$DATA_DIR` in order: `$HIREFRAME_DATA`, the `DATA_DIR=` line in `~/.config/hireframe/config`, then `~/hireframe-private` (older installs: `~/Documents/hireframe-private`). Read and write personal files only inside `$DATA_DIR`, never inside this repository, and pass `$DATA_DIR/<file>` paths to `scripts/`.
- **Claude.ai Projects (web / desktop):** Read files uploaded to the Project and return new or updated files as downloads or code blocks for the person to save in their private folder (`~/hireframe-private` by default) and re-upload to the Project.

## Check what exists

Look for `career-context.md`, `profile.yml` and `tracker.csv` in `$DATA_DIR` (when running locally) or in the Project (when running in Claude.ai). Say which you found. If `career-context.md` already has facts, do not start over: offer to review it section by section.

## How to run the interview

- One question per turn. Short. Plain words.
- If they attach or paste a CV, read it first and propose what you see, one section at a time: "I read this as X. Is that right?" Confirm before it goes in. Parsers and summaries get dates, places and levels wrong.
- Ask for exact dates (month and year) for every job and every qualification. If they do not remember, write `[date to confirm]` and move on. Never pick one.
- For each job ask for what the company does, the size of the team or product, and one or two outcomes they can defend. A number is welcome. "I have no number" is a valid answer: write the outcome without one.
- Ask which skills and tools they actually used, and which ones a posting might ask for that they do not have. The second list goes under **Do not claim**.
- Ask for gaps in the history and how they want them shown. Never explain a gap for them. Never raise it in a cover note unless they say so.
- Blank is safe. A guess is not. If you are unsure, leave it blank and say so.

## Sections to cover, in this order

1. Basics: name, headline, location, contact email, portfolio, LinkedIn, availability.
2. Languages and honest levels.
3. Education with dates.
4. Employment history, most recent first.
5. Case studies they can show, with what they personally did.
6. Gaps and sensitive items.
7. Do not claim.

Then ask the search questions for `profile.yml`:

- Which roles do they want (two or three titles)?
- Remote only, remote or hybrid, or any?
- Where are they based, and which regions count as eligible? Do they need an explicit country list on the posting, or does "EMEA" or "Europe" count for them? Where can they work without sponsorship?
- Which languages can they work in, at what level?
- Which seniority band?
- Companies they will never work for.
- Standing rules: the assistant never submits, never sends messages, never creates accounts. Confirm this is what they want and keep `submit: manual` and `send_messages: manual`.

## Write the three files

Use the layout of `templates/career-context.example.md`, `templates/profile.example.yml` and `templates/tracker.example.csv`. Remove every placeholder and every example row. Leave any section the person did not answer with a blank line, not a guess.

Before you hand over the files, show a short summary and ask: "Anything here that is wrong, missing, or that you would rather not store?" Fix it, then write the files.

For `tracker.csv` write only the header row:

`date_found,company,role,source,score,gate_result,status,date_applied,date_outcome,outcome,notes,domain,skill,level,evidence,terms,cv_version,portfolio_lead,url`

If `tracker.csv` already exists (the installer makes it), never replace it.

- **Local agents / CLI:** Write the three files straight to `$DATA_DIR` (`~/hireframe-private` by default), never inside the repository. Tell the person to run `hireframe.command` (or `python3 scripts/serve.py`) to open the dashboard already connected to that folder.
- **Claude.ai Projects:** If you can create files in this chat, give the three files as downloads; otherwise give each in its own code block with the file name above it. Say: "Save these three files in your private folder outside the repo (`~/hireframe-private` by default), then upload the same three files to this Project so I can use them next time. Run `hireframe.command` (or `python3 scripts/serve.py`) to open the dashboard connected to that folder."

## Rules

- Facts only from the person. No invented employers, dates, skills, numbers, citizenship or education.
- Do not infer a level, a gap or a reason. Ask.
- Plain language. Short sentences. No em dashes. If the person writes in a second language, write the files in the language they will apply in, in words they would use.
- No flattery. Warm and brisk.
- Never store government ID numbers, health information, or anything the person asked to keep out.
- When the interview is done, suggest one next step: "Scout today's listings and run the gates." Do not start it unasked.
