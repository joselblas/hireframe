# Application Preparation

Hireframe's **Application Preparation** workflow takes a selected opportunity from discovery to a verified, ready-to-review application in your browser—while keeping **you** in control of the final Submit click.

## How to start it

- In the chat: "Prepare the best 3", or name a job.
- On a job: **Prepare**, whatever its score.

Without an agent, Hireframe builds the CV from your confirmed facts, checks it, and tries to fill the form in a browser it starts. If the browser does not start or the page has no form, you still get the CV and the link, and Nora says why. The stages below describe the full route with an agent.

## End-to-end stages

1. **Opportunity & Context:** Reads the opportunity details, your verified `career-context.md`, and your configured master CV (strictly read-only, verified via SHA-256).
2. **Capability Routing:** The Smart Router selects an authenticated provider that declares the required capabilities (`workspace_rw`, `file_generation`, `browser_access`, `interactive`). No silent fallback to paid APIs or deterministic generators occurs.
3. **Tailored CV & Answers:** Generates an opportunity-specific DOCX (`tailor_docx_structured`, preserving tables, headers, footers, and styles without `{{...}}` placeholders), converts it to a validated PDF (rejecting 0-byte or truncated files), and drafts answers to required screening questions.
4. **Browser Form Filling & Verification:** Opens the application URL in your configured browser mode (`Use my browser` or `Use Hireframe browser`), fills verified profile fields and drafted answers, attaches the tailored PDF, and verifies values and attachment filenames in the DOM.
5. **Interactive Questions (`waiting_user`):** If personal undocumented information or a decision is needed, the session pauses in Recruitment Office, shows the question, and resumes the same provider session (`--resume`) once you reply.
6. **Human Review (`ready_for_review`):** Once documents and form fields are verified, the item enters **Ready for your review**. Hireframe **never** clicks Submit or marks an application as submitted automatically.

## Recruitment Office phases

| Phase | Meaning |
|---|---|
| `generating_cv` | Tailoring DOCX from master CV |
| `validating_docs` | Checking DOCX/PDF integrity and provenance |
| `drafting_answers` | Drafting responses from `career-context.md` |
| `waiting_browser` | Connecting to the configured browser |
| `filling_form` | Entering verified fields and attaching PDF |
| `verifying` | Reading back DOM values and uploaded filename |
| `waiting_user` | Paused for your inline reply in Recruitment Office |
| `ready_for_review` | Verified and waiting for your manual submission |
| `blocked` | Stopped with an explicit reason (missing doc, auth, or browser error) |

## Provider capability matrix

| Provider | Text-only | Workspace R/W | File Gen | Interactive / Resume | Browser Access | E2E Verified |
|---|---|---|---|---|---|---|
| **Claude Code (`claude`)** | Yes | Yes | Yes | Yes | Yes (Claude in Chrome) | **Yes** (local form) |
| **Codex CLI (`codex`)** | Yes | Yes | Yes | Yes | No | Text/CLI only |
| **Gemini CLI (`gemini`)** | Yes | Yes | Yes | Yes | No | Text/CLI only |
| **OpenCode (`opencode`)** | Yes | Yes | Yes | No | No | Text-only |
| **Mistral Vibe (`vibe`)** | Yes | No | No | No | No | Text-only |

## Claude in Chrome requirements

To use **Use my browser** with Claude Code:
- Google Chrome must be running with the **Claude in Chrome** extension active and connected.
- Claude Code CLI must be authenticated (`claude auth status`).
- If Claude in Chrome cannot connect, Hireframe reports the block rather than silently switching browsers.

## Safety guarantees

- **Never clicks Submit:** Submission is always performed manually by you.
- **Master CV is read-only:** Checked before and after execution with SHA-256.
- **No invented facts:** Answers and CVs use only verified data from `career-context.md` and your master CV.
