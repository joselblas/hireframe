# Recruitment Office

Spanish version: [recruitment-office.es.md](recruitment-office.es.md). Status: implemented since v0.6.0.

hireframe works like a small recruitment agency at your side. **You are the Director of your job search.** You talk to **Nora**, who hands the work out. The five agents are your team. They prepare, check and suggest. You decide, and you press every final button.

## Where it is

The office is on **Home**, next to the chat, and larger under More → **Office and tracker**. Office and Tracker are two views of the same workspace. Switching between them keeps your data and your place. The Office is in `app/office.js`; the character sprites are in `app/agents.js`.

## The team

| Agent | Responsibility | Workflows it reflects | Actor id in `activity.csv` |
|---|---|---|---|
| **Scout** | Opportunity discovery, gate checks, and fit evaluation | `daily_scout`, `analyze_job`, `evaluate_fit` | `scout` |
| **Milo** | CV, portfolio, and case studies; prepares applications and runs fact-check | `prepare_application`, `cv_factcheck`, `cv_review`, `case_studies` | `craft` |
| **Iris** | Workspace organisation, communication, and proposed tracker changes | `inbox`, proposals, `record_update` | `inbox` |
| **Echo** | Reflection, alternatives, and interview preparation | `perspective`, `steady`, `interview_prep` | `perspective` |
| **Piper** | Pipeline metrics, follow-up monitoring, and weekly reviews | `review`, `followups`, `bottlenecks` | `review` |

The names are visual identities only. Internal workflow ids and the `actor` values in `activity.csv` do not change, so scripts, agents and older logs keep working.

### Boundaries between agents

- **Piper gives data and follow-up. Echo gives perspective and questions.**
- Echo never calculates metrics.
- Piper is not a comfort agent.
- Milo holds everything about preparing an application.
- Milo also prepares the form, in a browser on your computer or through an agent that can use one. It always stops before Submit.

## How states work

Every state shown in the Office comes from real application state: persistent tasks (`tasks.json`), the plan Nora is running, proposals, follow-ups, stats and settings. The states used are idle, working, waiting for approval, needs attention, fact check failed, interrupted and completed.

- An agent is only "working" when a real task is running.
- A task is never shown as completed unless it is.
- No activity is invented to make the room look busy. Steps that finish between two refreshes are replayed one after another; a step that had nothing to do is not shown.
- When nothing needs you, the office says so ("All quiet").

Characters can speak when they have something useful to say in context, such as a task waiting for your approval. They never pretend to work.

## Approvals and control

Sensitive steps wait in the approval queue (Activity). Submitting an application, sending a message, creating an account, entering a password, making a payment, accepting legal declarations and submitting unverified information are always locked to explicit approval, at every automation level (`scripts/automation.py`). Interrupted tasks can be resumed safely; stale or failed results fail closed rather than being reused.

## Visual direction

- Isometric pixel-art office, inspired by ZX Spectrum games such as Knight Lore, Head Over Heels and The Great Escape.
- Coherent rooms, floor in perspective, desks, objects and characters.
- Same colours and type as the rest of the app (see [design-system.md](design-system.md)).
- Pixel art is used for characters and the office only. Frames, charts, tables, status marks and the logo stay vector and text.
- It is not an admin dashboard dressed as a game. Every character has a real responsibility.

## Accessibility

The office scene is a labelled group. Each station is a keyboard-focusable button named with the agent and its current state, with `aria-pressed` for the selected one. Small portraits elsewhere (Activity rows) are decorative (`aria-hidden`). Names, roles and states are always available as text in the roster and the inspector, so nothing is lost without the pictures. Add the `no-agents` class to `body` to hide the portraits. The Office has not been through the automated accessibility check yet.
