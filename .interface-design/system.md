# DevForge GSoC Tracker: interface system

The rules behind the web app (`backend/web/`). Read this before adding or changing a page.
The tokens live in `backend/web/static/web/app.css`. The dashboard-only styles live in `dashboard.css`.

## Intent

- **Who uses it:** GSoC students and their mentors, checking in between work sessions.
  A mentor scans the whole group. A student checks their own week.
- **What it's for:** seeing *who is engaged and when*, at a glance. It is not a contest.
- **How it should feel:** a night-time workbench. Dark, calm and dense, and never loud.
  The data carries the colour, and the frame stays quiet.

## Non-negotiables (product rules, not style)

- **Alphabetical, never ranked.** No sort by hours, no "top", no medals, no
  highlighting of a leader.
- **Every page carries the footer disclaimer:** "Self-reported engagement signals, not verified
  productive hours."
- **Totals are deduplicated** (each minute counted once). Per-source numbers overlap, and a
  page that shows both says so.
- **Times are in IST.**
- **Never render** refs, tokens or raw interval data.

## Colour

| Role | Token | Use |
|---|---|---|
| Page / panel / inset | `--night` / `--night-raised` / `--night-inset` | Lightness steps of a few %. Inputs are *darker* than their surroundings |
| Hairlines | `--rule`, `--rule-strong` | Low-opacity slate. Prefer space over lines |
| Text | `--ink` … `--ink-4` | Primary, supporting, metadata, muted. Use all four |
| Accent | `--forge` (cyan) | Links, focus rings, selection only. Never decoration |
| Sources | `--src-editor` cyan, `--src-chat` violet, `--src-agent` amber | **Colour only ever means a source.** Charts, strips, legends, keys |
| State | `--good`, `--bad` | Merged PR, errors. PR "open" is an outline and "closed" is muted, never a source colour |

## Type

- Inter on a 1.25 scale from 14 px: `12 · 14 · 16 · 18 · 22 · 28 · 36`.
- The mono stack is for repo names, token values, axes and PR refs.
- Build hierarchy from weight and colour before size:
  - values: 600 / `--ink`
  - labels: 500 / `--ink-3`
  - metadata: 400 / `--ink-4`
- Every number gets `font-variant-numeric: tabular-nums`. Durations use the `hm` filter:
  `3 h 05 m`, `45 m`, `<1 m`, `—`.
- Eyebrows are 12 px uppercase with 0.08em tracking. Large figures get negative tracking
  (the member page hero is 56 px at −0.035em).

## Space and shape

- **Grid:** 4 px (`--s1`…`--s8`). Table cells use 12 px; cards use 24 px (16 px on mobile).
- **Radius:** `--r-sm` 6 for controls and rows, `--r-md` 10 for cards, and pills for
  buttons, search and state tags.
- **Depth:** borders and tonal steps only, no drop shadows. The one exception is the
  floating tooltip.
- **Width:** forms and settings use `.shell` (46rem). Data pages use `.shell.wide` (78rem).

## Signature: the interval strip

A 24 h bar with absolutely positioned blocks (`.strip i.<group>`), which shows *when*
someone worked. On the member page each source has its own 4 px lane (editor, chat, agent,
top to bottom), so overlapping sources stay visible. The week spark and the day bars are
the same idea compressed: stacked by source, on one shared scale (2 h floor) so rows can be
compared without being ranked.

## Season view patterns

- **The season track:**
  - a 10 px pill whose neutral fill shows the share of the season that has passed
  - 2 px milestone ticks, with labels above
  - a white "today" dot with one soft ring
  - week labels underneath, with the current week in bold
- **The heat scale:** five slate steps, `--heat-0` to `--heat-4`, defined in `season.css`.
  **Lightness means amount; it is never a hue.** Thresholds are fixed and absolute (day:
  30 min / 90 min / 3 h; week: 3 h / 8 h / 15 h), so a cell means the same for everyone and
  nobody is compared with anyone else.
- **Future cells:** an outline only (`inset 0 0 0 1px var(--rule)`), never a filled zero.
- **Merged PRs:** a 6 px `--good` dot sitting on the week it was merged.
- **Linked areas:** wrap them in `data-link-scope`, and tag each item with
  `data-link="<key>"` (for example `d3` for a day or `w2` for a week). Hovering or focusing
  one item lights up everything with the same key and dims the rest of that scope.

## Navigation

- **Top nav:** Members / Season / Settings, using `aria-current` for the active page.
- **Settings:** has its own sub-nav (`_settings_nav.html`) with Repo, Hackatime, Token and
  Delete my data.
- **Row links:** a whole row is clickable, and the member's name stays the real `<a>`, so
  keyboard and middle-click work.

## Interaction

- **Search:** `/` focuses it, Esc clears it, and a no-match line says what was typed.
- **Tooltip:** one shared tooltip, built with `textContent` (never `innerHTML`). It is
  anchored to the bar it describes and flips below the bar if there's no room. Empty days
  say "No activity".
- **Linked hover:** elements that share a `data-day` highlight together. The others dim to
  about 0.4.
- **Hover feedback:** a row tint and a chevron nudge, at 120–150 ms.

## Motion

| Moment | Effect | Timing |
|---|---|---|
| Rows / list items | fade + 6 px rise | 360 ms, stagger 24 ms, capped at 12 items |
| Bars | `scaleY` from the baseline | 560 ms, staggered by day |
| Day strips | `clip-path` draws left → right | 640 ms, staggered by day |
| Tooltip | fade + slight scale from its anchor | 140–160 ms |
| Week total | count-up (the one peak moment) | 800 ms, ease-out quart |

- **Easing:** `--ease-out` `cubic-bezier(0.23, 1, 0.32, 1)` everywhere.
- **What to animate:** only `transform`, `opacity` and `clip-path`. Nothing blocks input.
- **Reduced motion:** `prefers-reduced-motion` turns off every entrance and the count-up,
  and the tooltip keeps a plain fade.

## Responsive

Below 860 px the members table becomes cards. Each card shows:
- avatar and name
- the spark and total
- last active
- the latest PR

The per-source columns are hidden (the member page has them). Touch hides the `/` hint.

## Checklist for a new page

- [ ] One focal element. Can you name it?
- [ ] Colour used only for sources or state
- [ ] Numbers tabular, durations through `hm`
- [ ] Empty, no-match and no-data states written
- [ ] Keyboard path and visible `:focus-visible`
- [ ] Reduced motion checked
- [ ] Checked at 375 px
- [ ] Footer disclaimer present; nothing ranked
