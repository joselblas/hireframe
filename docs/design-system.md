# Design system

The tokens and components behind the hireframe dashboard. The live version is [design/system/](https://joselblas.github.io/hireframe/design/system/). It uses the real stylesheet (`app/style.css`), so the page and the product cannot drift apart.

## Principles

1. **Calm over urgent.** A job search is stressful already. No red alarms, no streaks, no countdowns. Caution is amber and always says why.
2. **Honest numbers.** A small sample is labelled small. A number never appears without its label.
3. **Text carries meaning.** Colour, shape and position only add emphasis. Every state has words, so it survives forced colors and colour blindness.
4. **Works with a keyboard.** Every control is a real button, link or field, with a visible focus ring and a 40 px target.

## Tokens

All tokens are CSS custom properties in `:root`, with a dark set under `[data-theme="dark"]`.

| Group | Tokens |
|-------|--------|
| Surfaces | `--surface`, `--surface-raised`, `--surface-sunken` |
| Text | `--ink`, `--ink-muted`, `--ink-faint` |
| Action and state | `--accent`, `--accent-soft`, `--calm`, `--calm-soft`, `--closed`, `--closed-soft`, `--caution`, `--caution-soft` |
| Lines | `--line`, `--line-strong` |
| Space | `--s-1` to `--s-9` (4, 8, 12, 16, 20, 24, 32, 48, 64 px), plus `--grid-gap` and `--stack-gap` (20 px) |
| Type | `--t-xs` 12, `--t-sm` 13, `--t-base` 15, `--t-md` 18, `--t-lg` 28, plus the fluid h1 and KPI sizes |
| Shape | `--r-sm` 4, `--r-md` 6, `--r-lg` 8, `--r-pill` 3. Square corners; circles only for avatars |
| Elevation | `--shadow` is a 1 px hairline ring (cards), `--shadow-hard` and `--shadow-pop` are a hard 3 px offset (dialogs, menus). No blur shadows, no gradients |
| Motion | `--dur-1` 120 ms, `--dur-2` 250 ms, `--ease` |
| Targets | `--target` 40 px |

The palette is mist, teal, steel and gold (see [brand](brand.md)). In the light theme the action colour is a deep steel, `#2E5C72`. In the dark theme it is gold, `#D6AA58`, with dark text on it. Gold is never used for small text on a light background, because it only reaches 2.15 to 1 there.

Every margin, padding and gap in the product and site follows a strict **4 px spacing grid** (`0` or a multiple of `4 px`). Cards stacked inside a `.grid12` column must be wrapped in `.stack` (`20 px` gap) so vertical and horizontal gutters match.

### Contrast

Text pairs need 4.5 to 1 and control borders 3 to 1. The design page computes every pair live in both themes. At the time of writing all pairs pass; the lowest text pair is 5.06 to 1 (tertiary text on the page background, light theme) and the lowest border is 3.44 to 1.

## Blueprint Desk (December 2026)

The visual direction since December 2026: a drafting table. Mist ground, hairline frames, square corners, and 2 px steel corner brackets on the one active panel (the Steady card and the step form), echoing the logo. Gold stays the core of the mark and the selected state, never small text on light.

- **Agents.** Five pixel-art characters, each tied to a real feature: **Scout** handles opportunity discovery and fit, **Milo** handles CV, portfolio and case studies, **Iris** handles workspace organisation, communication and proposed changes, **Echo** handles reflection, alternatives and interview preparation, and **Piper** handles pipeline metrics, follow-ups and weekly reviews. Apply has no character yet, because that phase is not built. Names are shown only on screen: `activity.csv` keeps functional actor ids (`scout`, `craft`, `inbox`, `perspective`, `review`), and `app/agents.js` maps them to a character. Piper gives the data, Echo gives the perspective and interview prep. They are drawn in `app/agents.js`, 10 by 14 cells, never smoothed, beside an agent's rows in Activity. The Office (`app/office.js`; also reachable at `#office`) shows them in an isometric room, one station each, with states derived from real data; nameplates are drawn last so they never overlap, and the inspector and roster give the same information as text. Every row keeps its text name, so removing the portraits loses nothing. Add `no-agents` to `body` to hide them. More in [recruitment-office.md](recruitment-office.md).
- **Pixel versus vector.** Pixel art for characters and the office only. Frames, charts, tables, status marks and the logo stay vector and text.
- **Logo.** Frame corners on an 8 unit grid with a square gold core. The previous rounded mark is retired. Source marks are in `design/brand/assets/`, the 1024 px app icon is `desktop/src-tauri/icons/app-icon-1024.png`.
- **GitHub Pages.** Setup, Story and Design have current content, but their styling is still the earlier rounded one. Moving them to Blueprint Desk is pending.
- **Not yet done.** Bundled Poppins and IBM Plex (the app still uses system fonts, so it makes no network request), a compact density setting, an inspector pane, and a command palette.

## Components

| Component | Class | Use it for |
|-----------|-------|-----------|
| Button | `.btn`, `.ghost`, `.sm`, `.caution` | One filled button per view, the rest ghost. Caution only for actions that lose data. |
| Tag | `.tag`, `.accent`, `.closed`, `.calm`, `.caution` | A status with text. |
| Chip and segmented control | `.chip`, `.seg` | Filter a list, or switch mode. Use `aria-pressed`. |
| Field | `.field`, `.input`, `.hint`, `.err` | Label above, hint and error below. Link them with `aria-describedby`. |
| Callout | `.callout`, `.info`, `.calm`, `.caution` | A short note inside a page. |
| Card and KPI | `.card`, `.kpi` | Group one idea. A number always has a label. |
| Grid and stack | `.grid12`, `.stack` | 12-column layout grid (`--grid-gap`: 20 px) and vertical card stack (`--stack-gap`: 20 px). |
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
