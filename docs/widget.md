# Club website widget (B6)

The club home page shows community numbers for the last 7 days. It never shows names.
The numbers come from `GET /api/v1/public/summary/` (API.md §3), and a small web component
renders them.

## Embed it

Add these two lines wherever the widget should appear. `<tracker>` is the tracker's host,
for example `tracker.devforge.club`.

```html
<script src="https://<tracker>/static/widget/gsoc-summary.js" defer></script>
<devforge-gsoc-summary
  src="https://<tracker>/api/v1/public/summary/"
  dashboard="https://<tracker>/dashboard/"></devforge-gsoc-summary>
```

- **No build step, no dependencies.** It's a standard custom element, so it works in plain
  HTML, React, Next.js, Astro, Vue and others. In React/Next, render the tag as-is and load
  the script once (for example with `next/script`).
- **The script lives on the tracker.** Fixes ship whenever we deploy the tracker, with no
  change to the club site.
- **Attributes:**
  - `src` (required): the summary URL.
  - `dashboard` (optional): adds an "Open the tracker →" link.
  - `heading` (optional): overrides the "GSoC · last 7 days" label.

### TypeScript (JSX) note

JSX doesn't know the tag, so declare it once:

```ts
declare global {
  namespace JSX {
    interface IntrinsicElements {
      "devforge-gsoc-summary": { src: string; dashboard?: string; heading?: string };
    }
  }
}
```

## Server setting

Set `CLUB_SITE_ORIGIN` on the tracker to the club site's origin, with no trailing slash, for
example `https://devforge.club`. Use commas to list several, such as a preview domain.
Browsers only let that origin read the summary. Every other API path stays closed to other
sites.

## What it shows

| Number | Meaning |
|---|---|
| Active this week / members | Members with ≥ 30 min of deduplicated effort in 7 days, out of all consented members |
| Hours of effort | Everyone's deduplicated effort added up (each minute once per person) |
| PRs opened / merged | PRs on registered repos opened, or merged, in the window |
| Organisations | Orgs with at least 2 members. Smaller ones are hidden so nobody is identifiable |

PR counts come from the hourly GitHub sync, which keeps each member's 5 newest PRs per repo.
A member who opens more than 5 PRs in one week is under-counted, which is fine for a
headline number.

## Behaviour

- **Caching:** the server caches the numbers for 10 minutes, and browsers do the same.
- **States:** while loading it shows a shimmer. If the tracker is unreachable it shows a
  one-line message and no broken layout.
- **Motion:** the numbers count up once when the card scrolls into view. Under
  `prefers-reduced-motion` they just appear.
- **Styles:** they stay inside the shadow DOM, so they never leak into the club site. To
  match the site, override the colours from outside:

  ```css
  devforge-gsoc-summary {
    --gsoc-bg: #0a0e18;   --gsoc-accent: #22d3ee;   --gsoc-radius: 14px;
    --gsoc-ink: #f8fafc;  --gsoc-ink-3: #94a3b8;    --gsoc-rule: rgb(148 163 184 / .14);
  }
  ```

- **Font:** it inherits the page's font.
