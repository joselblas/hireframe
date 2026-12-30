# Design system

The tokens and components behind the hireframe dashboard. The live version is [design/system/](https://joselblas.github.io/hireframe/design/system/). It uses the real stylesheet (`app/style.css`), so the page and the product cannot drift apart.

## Principles

1. **Calm over urgent.** A job search is stressful already. No streaks, no countdowns. Red is kept for errors and for actions that lose data, and always says why.
2. **Honest numbers.** A small sample is labelled small. A number never appears without its label.
3. **Text carries meaning.** Colour, shape and position only add emphasis. Every state has words, so it survives forced colors and colour blindness.
4. **Works with a keyboard.** Every control is a real button, link or field, with a visible focus ring and a target of at least 30 px.

## Tokens

All tokens are CSS custom properties in `:root`, with a dark set under `[data-theme="dark"]`.

| Group | Tokens |
|-------|--------|
| Surfaces | `--bg`, `--surface`, `--surface-raised`, `--surface-soft`, `--surface-sunken` |
| Text | `--ink`, `--ink-muted`, `--ink-faint` |
| Action and state | `--accent`, `--accent-soft`, `--calm`, `--calm-soft`, `--closed`, `--closed-soft`, `--caution`, `--caution-soft` |
| Lines | `--line`, `--line-strong` |
| Agents | One identity colour each, `--agent-scout` to `--agent-nora`, with `-soft` and `-ink`. Never used for status |
| Space | `--s-1` to `--s-8` (4, 8, 12, 16, 24, 32, 48, 72 px), plus `--grid-gap` and `--stack-gap` (24 px) |
| Type | `--t-xs` 12, `--t-sm` 13, `--t-base` 15, `--t-md` 18, `--t-lg` 24, `--t-xl` 30, `--t-2xl` 38 |
| Shape | `--r-sm` 6, `--r-md` 10, `--r-lg` 14, `--r-pill` 999 |
| Elevation | `--shadow` is almost flat (cards, with a hairline border), `--shadow-pop` lifts menus, `--shadow-dialog` lifts dialogs. No gradients |
| Motion | `--dur-1` 120 ms, `--dur-2` 200 ms, `--dur-3` 320 ms, `--ease` |
| Targets | `--target` 36 px, small controls 30 px. A compact density set exists (`data-density="compact"`) |

The app is white with warm greys in light, and cool charcoal in dark. One blue marks what is yours to act on: `#2457D6` in light, `#7EA3FF` in dark with dark text on it. Green reassures. A closed application is grey, not red. The logo and the brand material keep the earlier palette of mist, teal, steel and gold (see [brand](brand.md)).

The fonts are Instrument Sans for the interface, JetBrains Mono for data and Pixelify Sans for the office. They are bundled in `app/fonts/`, so the app makes no font request.

Every margin, padding and gap in the product and site follows a strict **4 px spacing grid** (`0` or a multiple of `4 px`). Cards stacked inside a `.grid12` column must be wrapped in `.stack` (`--stack-gap`, `24 px`) so vertical and horizontal gutters match.

### Contrast

Text pairs need 4.5 to 1 and control borders 3 to 1. The design page computes every pair live in both themes. Read the current values there: they are measured from the tokens, not written by hand.

## Characters, logo and pages

- **Home.** One chat, one office, one short list of what needs the person. No cards around the conversation.
- **Agents.** Six pixel-art characters, each tied to a real feature: **Nora** receives every request and hands it out, **Scout** handles opportunity discovery and fit, **Milo** handles CV, portfolio and case studies, **Iris** handles workspace organisation, communication and proposed changes, **Echo** handles reflection, alternatives and interview preparation, and **Piper** handles pipeline metrics, follow-ups and weekly reviews. Names are shown only on screen: `activity.csv` keeps functional actor ids (`scout`, `craft`, `inbox`, `perspective`, `review`), and `app/agents.js` maps them to a character. Piper gives the data, Echo gives the perspective and interview prep. They are drawn in `app/agents.js`, 10 by 14 cells, never smoothed, beside an agent's rows in Activity. The Office (`app/office.js`; also reachable at `#office`) shows them in an isometric room, one station each, with states derived from real data. On Home they are larger, type at their desks, say what they are doing and pass papers, only while real work runs; with reduced motion they stay still. Nameplates are drawn last so they never overlap, and the inspector and roster give the same information as text. Every row keeps its text name, so removing the portraits loses nothing. Add `no-agents` to `body` to hide them. More in [recruitment-office.md](recruitment-office.md).
- **Pixel versus vector.** Pixel art for characters and the office only. Frames, charts, tables, status marks and the logo stay vector and text.
- **Logo.** Frame corners on an 8 unit grid with a square gold core. The previous rounded mark is retired. Source marks are in `design/brand/assets/`, the 1024 px app icon is `desktop/src-tauri/icons/app-icon-1024.png`.
- **GitHub Pages.** Design, Setup and Story use the product colours and fonts. The brand pages keep the brand palette.
- **Quick jump.** Cmd or Ctrl + K opens a list of pages and sends anything else to Nora.

## Components

| Component | Class | Use it for |
|-----------|-------|-----------|
| Button | `.btn`, `.ghost`, `.sm`, `.caution` | One filled button per view, the rest ghost. Caution only for actions that lose data. |
| Tag | `.tag`, `.accent`, `.closed`, `.calm`, `.caution` | A status with text. |
| Chip and segmented control | `.chip`, `.seg` | Filter a list, or switch mode. Use `aria-pressed`. |
| Field | `.field`, `.input`, `.hint`, `.err` | Label above, hint and error below. Link them with `aria-describedby`. |
| Callout | `.callout`, `.info`, `.calm`, `.caution` | A short note inside a page. |
| Card and KPI | `.card`, `.kpi` | Group one idea. A number always has a label. |
| Grid and stack | `.grid12`, `.stack` | 12-column layout grid (`--grid-gap`: 24 px) and vertical card stack (`--stack-gap`: 24 px). |
| Checklist row | `.chk` | A step with a state and one action. |
| More menu | `details.more` | One primary action, the rest tucked away. |
| Empty state | `.proof-empty`, `.empty` | Say what is missing and what to do next. |

Each component has its markup, when to use it and its accessibility notes on the design page.

## Rules for new components

- Start from a native element. Add ARIA only for state (`aria-pressed`, `aria-invalid`, `aria-describedby`).
- Use multiples of `4 px` for all margins, paddings and gaps, and wrap stacked cards in `.stack`.
- Give every state words, not only colour.
- Check both themes and forced colors. Run `python3 scripts/a11y_audit.py` before committing.
- Add the component to the design page with its markup and accessibility note.
