# Set up hireframe in 15 minutes

Spanish version: [setup.es.md](setup.es.md). An illustrated version is at https://joselblas.github.io/hireframe/setup/.

You do not write code, and you do not fill in templates by hand. You install the skills once, and Claude interviews you to write your starter files. The whole idea in one line: **everything is context, written as text.** Claude reads a few files about you and about what you want. It never guesses.

## What you need

| You need | Why |
|---|---|
| A Claude account that can create Projects and add skills | The assistant lives in a Project |
| Your current CV, as a file or pasted text | Claude starts from it and asks you to confirm each fact |
| Any modern browser (Safari, Firefox, Chrome, Edge) | When launched via `hireframe.command` or `scripts/serve.py`, the dashboard connects automatically to your private folder in any browser. Direct file mode (`app/index.html`) also works in Chrome or Edge |
| About 15 minutes | Mostly answering questions about yourself |
| Room in your Claude plan | Filling forms in your browser needs a paid plan, and agent steps use more of it. Read [usage.md](usage.md) to see how much each step uses |

You do not need Python or Git. They are only for the optional scripts.

## Before you start: what stays where

- **On your computer only:** the dashboard, your `tracker.csv` and your private folder (`~/Documents/hireframe-private` by default, stored outside the repo so `git pull` never touches your data). When run via `hireframe.command` or `scripts/serve.py`, a local-only Python server (`127.0.0.1`) connects your browser using a random per-session token, with zero external network requests and no analytics.
- **In your Claude account:** whatever you type or upload to the Project. It is handled under your account's privacy settings. Check them in Claude under **Settings, Privacy** before you upload anything.

Read [privacy.md](privacy.md) once. It is short.

## Steps

**1. Get the files and run the one-click installer.**
Open https://github.com/joselblas/hireframe, click **Code**, then **Download ZIP**, and unzip it (or `git clone`).
- **macOS (double-click):** Double-click `hireframe.command` in Finder.
- **Terminal (macOS / Linux):** Run `./install.sh` (add `--claude-code` if you use Claude Code).

The installer automatically:
- Creates your private folder outside the repo (`~/Documents/hireframe-private` by default) and saves its path in `~/.config/hireframe/config`.
- Packages all skills into ready-to-upload `.zip` files inside `dist/skills/`.
- Launches a guided walkthrough and opens the local dashboard (`scripts/serve.py` on `127.0.0.1`) already connected to your private folder.

*(Manual alternative without running the script: create an empty `hireframe-private` folder in Documents and zip each folder inside `skills/` yourself.)*

**2. Verify your private folder.**
Check `~/Documents/hireframe-private` (or the custom path saved in `~/.config/hireframe/config`).
You should see your private workspace folder ready outside the repository, plus `AGENTS.md` and `CLAUDE.md` if you passed `--claude-code`.

**3. Add the skills.**
In Claude open **Settings, Skills**. Upload the pre-built `.zip` files from `dist/skills/` for these five skills: `hireframe-start`, `hireframe-screen`, `hireframe-craft`, `hireframe-apply`, `hireframe-review`.
You should see five hireframe skills listed and switched on. Optional: also add `hireframe-perspective` (or the newer `hireframe-vault`, `hireframe-hooks`, `hireframe-cv` zips).

**4. Make a Project.**
Create a Project called "Job search". In its instructions paste: `Use the hireframe skills for job search tasks.`
You should see an empty Project.

**5. Say start.**
Open a chat in the Project. Attach your CV if you have one. Type: `Start`.
Claude explains how this works, asks what to keep private, then asks you questions one at a time. It shows you each fact before keeping it. Leave anything you do not know blank. A blank is safe, a guess is not.
At the end you should get three files: `career-context.md`, `profile.yml` and `tracker.csv`.

**6. Save the three files in `hireframe-private`.**
You should see three files in the folder.

**7. Upload the same three files to the Project.**
Claude cannot see your folder, so this is how it keeps your facts for the next chat.
You should see the three files listed under the Project files.

**8. Run your first search.**
In a new chat in the Project type: `Scout today's listings and run the gates.`
You should get a short note: new leads with a score, the gates checked on the employer's own page with quoted evidence, and a list of listings that did not pass, each with the reason.

**9. Open the dashboard.**
Double-click `hireframe.command` on macOS (or run `python3 scripts/serve.py` in terminal). It opens the dashboard in your default browser, already connected to `~/Documents/hireframe-private` with no extra permission prompts after restarts.
*(Alternative: open `app/index.html` directly in Chrome or Edge, press **Connect folder**, and choose `hireframe-private`.)*
You should see your own search in the overview. Edits save straight back to your file.

You can stop after step 8 and use only the assistant, or open only the dashboard from step 9 with your own `tracker.csv`.

## The rules the assistant follows

It never submits an application, sends a message or creates an account. You press the final button every time. It never invents anything about you. See `AGENTS.md`.

## Your weekly rhythm

| When | Do this |
|---|---|
| Each day you search | Ask the Project to scout. Pick leads. Review each tailored CV before anything is filled |
| After each application | **Log an update** in the dashboard |
| When replies arrive | **Log an update**, or run the email sweep and accept proposals under **Proposed updates** |
| After three weeks of silence | **Follow-ups**: copy a draft, send it yourself |
| Once a week | **Weekly review**. Five minutes |

## Other ways to run it

- **Without skills.** Skip step 3. Upload `AGENTS.md` and everything in `playbooks/` to the Project instead, then say `Start`. Claude follows `playbooks/start.md`. The rules are the same.
- **With Claude Code or local agents.** Run `./install.sh --claude-code`. It places `AGENTS.md` and `CLAUDE.md` in your private folder (`~/Documents/hireframe-private`, path stored in `~/.config/hireframe/config`) so local agents read and write your data outside the repo without needing copies inside the codebase.
- **Dashboard only.** Open the demo at https://joselblas.github.io/hireframe/app/ or open `app/index.html`. Add your listings by hand. No Claude account needed.

## If something looks wrong

| You see | Try |
|---|---|
| Claude does not offer to start | Check `hireframe-start` is switched on in Settings, Skills. Or type: `Use the hireframe-start skill` |
| The dashboard shows sample data | You have not connected your folder yet. Press **Connect folder** |
| No **Connect folder** button works | Launch the dashboard via `hireframe.command` or `python3 scripts/serve.py` so it works in any browser, or use Chrome/Edge in direct file mode |
| The assistant invents a fact | It should not. Correct it in the chat, update `career-context.md` and upload it again |
| Scout results ignore your gates | Check `profile.yml` is in the Project and has no placeholders left |
| A listing said remote but is not | Expected. Gates are checked on the employer's page. Tell the assistant and it logs the reason |

## Keep your data private

Never commit `career-context.md`, `profile.yml`, `tracker.csv`, `cv/` or `logs/`. They are gitignored. Run `python3 scripts/privacy_check.py` before you publish a fork. See [lessons-learned.md](lessons-learned.md).
