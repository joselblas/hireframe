# Hireframe 2.0 — Design System Integration Map

> **Historical document.** Written before the visual redesign. The token values and the "Blueprint Desk" look below are no longer in use. For the current system see [design-system.md](design-system.md) and `app/tokens.css`.

## 1. Status when written

- **Active Visual System**: Blueprint Desk (`app/tokens.css` + `app/style.css`), mirrored by `design/system/index.html`.
- **Revised Claude Design Artefact**: Being aligned separately. Do not start the full Design System port until the revised artefact is available and this integration map is reviewed.
- **No external font requests**: Production app uses local system stacks (`--display`, `--sans`, `--mono`) with zero Google Fonts or external CDN requests.

---

## 2. Existing Token Inventory (`app/tokens.css`)

| Group | Token | Light (`:root`) | Dark (`:root[data-theme="dark"]`) |
|---|---|---|---|
| **Surfaces** | `--surface` | `#E1EBF0` | `#0F2029` |
| | `--surface-raised` | `#ffffff` | `#16303C` |
| | `--surface-sunken` | `#D2E1E8` | `#0B171E` |
| **Ink** | `--ink` | `#17313E` | `#E1EBF0` |
| | `--ink-muted` | `#4A6574` | `#A9BEC8` |
| | `--ink-faint` | `#476675` | `#93AAB6` |
| **Lines** | `--line` | `#C8D9E1` | `#244757` |
| | `--line-strong` | `#5F8191` | `#5F8697` |
| **Action & Accents** | `--accent` | `#2E5C72` | `#D6AA58` |
| | `--accent-soft` | `#CBE0E8` | `#20404E` |
| | `--on-accent` | `#ffffff` | `#0F2029` |
| | `--closed` / `--closed-soft` | `#3F5967` / `#E9F0F3` | `#B3C7D1` / `#12262F` |
| | `--calm` / `--calm-soft` | `#1D5F6B` / `#D3E8EC` | `#A9CDD4` / `#14323A` |
| | `--aqua` | `#477A91` | `#A9CDD4` |
| **Status Semantics** | `--caution` / `--caution-soft` | `#8a4b00` / `#fff1dc` | `#ffc875` / `#3a2a10` |
| | `--err` / `--err-soft` | `#8A3F33` / `#F3E0DB` | `#E0A396` / `#2B1A17` |
| | `--gold` / `--gold-fill` / `--gold-soft` / `--gold-line` | `#8A5D0A` / `#C8962E` / `#FBF4E4` / `#DFC27D` | `#E2BA6B` / `#D6AA58` / `#2A2416` / `#6B5528` |
| | `--st-idle` / `--st-idle-bg` | `var(--ink-muted)` / `var(--surface-sunken)` | same |
| | `--st-working` / `--st-working-bg` | `var(--accent)` / `var(--accent-soft)` | same |
| | `--st-waiting` / `--st-waiting-bg` | `var(--caution)` / `var(--caution-soft)` | same |
| | `--st-review` / `--st-review-bg` | `var(--gold)` / `var(--gold-soft)` | same |
| | `--st-done` / `--st-done-bg` | `var(--calm)` / `var(--calm-soft)` | same |
| | `--st-err` / `--st-err-bg` | `var(--err)` / `var(--err-soft)` | same |
| **Office Palette** | `--px-wall`, `--px-floor`, `--px-desk`, `--px-dark` | `#C9DBE3`, `#A9C3CF`, `#7F9AA8`, `#17313E` | `#1B3A48`, `#12303C`, `#3B6272`, `#06101A` |
| **Elevation** | `--shadow`, `--shadow-hard`, `--shadow-pop` | `0 0 0 1px var(--line)`, `3px 3px 0 var(--ink)` | `0 0 0 1px var(--line)`, `3px 3px 0 #000` |
| **Shape & Target** | `--r-sm`, `--r-md`, `--r-lg`, `--r-pill`, `--target` | `4px`, `6px`, `8px`, `3px`, `40px` | same |
| **Spacing (4 px)** | `--s-1` .. `--s-9`, `--grid-gap`, `--stack-gap` | `4, 8, 12, 16, 20, 24, 32, 48, 64px` (`20px`) | same |
| **Typography** | `--t-xs` .. `--t-lg` | `12, 13, 15, 18, 28px` | same |
| **Motion** | `--dur-1`, `--dur-2`, `--ease` | `120ms`, `250ms`, `ease` (`0ms` under `prefers-reduced-motion: reduce`) | same |

---

## 3. Light/Dark Theme & Font Architecture

- **Theme switching**: `document.documentElement.dataset.theme` (`"light"` | `"dark"`), persisted in `localStorage("jo.theme")`. Both themes set `color-scheme` and preserve >= 4.5:1 text contrast and >= 3:1 border contrast.
- **Reduced motion & forced colors**: `@media (prefers-reduced-motion: reduce)` zeros `--dur-1`/`--dur-2` and disables isometric bobbing animations in `app/style.css`; `@media (forced-colors: active)` preserves explicit borders.
- **Font loading & fallbacks**:
  - Current: `--display` (`"Avenir Next", "Century Gothic", Futura, "Trebuchet MS", system-ui, sans-serif`), `--sans` (`system-ui, -apple-system, ...`), `--mono` (`ui-monospace, "SF Mono", Menlo, Consolas, monospace`).
  - Future port: Bundle WOFF2 font files locally under `app/fonts/` and register `@font-face` in `app/tokens.css`. Never add external Google Fonts `<link>` tags.

---

## 4. Component Styles & Integration Matrix

| Component / Area | Current Location | Action on Design System Port | Rationale |
|---|---|---|---|
| **Shell, Sidebar & Topbar** | `app/index.html`, `app/style.css` (`.shell`, `.side`, `.topbar`) | **Update tokens/spacing** | Map to revised Design System surface/border/type tokens while keeping 7-item IA. |
| **Buttons, Tags, Chips, Inputs** | `app/style.css` (`.btn`, `.tag`, `.chip`, `.input`, `.seg`) | **Update tokens/radii** | Keep native elements, `aria-pressed`, `40px` target height, and 1 primary CTA per row. |
| **Cards, KPIs, Funnel, Tables** | `app/style.css` (`.card`, `.kpi`, `.funnel`, `table`) | **Update tokens/typography** | Preserve tabular numerals (`.num`), denominators, and honest empty states. |
| **Office \| Tracker \| Board Switcher** | `app/style.css` (`.ws-switch`, `.view-tabs`, `.board-grid`, `.board-col`, `.board-card`) | **Preserve structure, style via tokens** | Connected 3-way workspace view switcher sharing `state.rows` and `#q` search. |
| **Recruitment Office (Isometric)** | `app/office.js`, `app/agents.js`, `app/style.css` (`.iso-*`, `.office-*`) | **Preserve** | Interactive 5-specialist stations, speech bubbles, keyboard station bar, and Inspector. |
| **Guided Recipe Runner & Catalogue** | `app/recipes.js`, `app/style.css` (`.recipe-*`, `.proposal-item`, `.diff-block`) | **Preserve workflow, update dialog tokens** | 14 recipes, live task polling, and explicit Accept / Edit / Reject approval gates. |
| **Opportunities & CV/Interview Cards** | `app/style.css` (`.opp-card`, `.opp-split`, `.primary-action-row`) | **Update tokens/spacing** | Preserve hard-gate vs inferred-fit split and single-primary-action `<details class="more">` pattern. |
| **Provider Honesty & Usage Provenance** | `app/settings.js`, `app/style.css` (`.prov-status-grid`, `.status-pill`) | **Preserve** | 5 distinct provider states (`Installed`, `Authenticated`, `Available`, `Tested`, `Working`) and `Measured`/`Estimated`/`Not reported` labels. |
| **Design System Reference Page** | `design/system/index.html`, `design/system/es/index.html` | **Update alongside port** | Links `../../app/style.css` (which imports `app/tokens.css`), keeping live docs and app synchronized. |
