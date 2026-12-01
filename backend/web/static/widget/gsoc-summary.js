/*
 * <devforge-gsoc-summary> — the club home page widget (B6, docs/widget.md).
 *
 *   <script src="https://<tracker>/static/widget/gsoc-summary.js" defer></script>
 *   <devforge-gsoc-summary src="https://<tracker>/api/v1/public/summary/"
 *                          dashboard="https://<tracker>/dashboard/"></devforge-gsoc-summary>
 *
 * Plain web component, no dependencies, works in any framework. Shadow DOM keeps its
 * styles in and the site's styles out; colours can be themed with --gsoc-* properties.
 * Shows aggregates only (the endpoint never returns names). All text via textContent.
 */
(function () {
  "use strict";
  if (window.customElements.get("devforge-gsoc-summary")) return;

  var STYLE = [
    ":host{display:block;--gsoc-bg:#0a0e18;--gsoc-rule:rgb(148 163 184/.14);--gsoc-ink:#f8fafc;",
    "--gsoc-ink-2:#cbd5e1;--gsoc-ink-3:#94a3b8;--gsoc-ink-4:#64748b;--gsoc-accent:#22d3ee;--gsoc-good:#4ade80;",
    "--gsoc-radius:14px;font-family:inherit;color:var(--gsoc-ink-2)}",
    ".card{background:var(--gsoc-bg);border-radius:var(--gsoc-radius);box-shadow:0 0 0 1px var(--gsoc-rule);",
    "padding:24px;container-type:inline-size}",
    ".head{display:flex;align-items:center;justify-content:space-between;gap:12px;margin-bottom:20px}",
    ".eyebrow{display:flex;align-items:center;gap:8px;font-size:12px;font-weight:500;letter-spacing:.08em;",
    "text-transform:uppercase;color:var(--gsoc-ink-4);margin:0}",
    ".dot{width:7px;height:7px;border-radius:50%;background:var(--gsoc-accent);",
    "box-shadow:0 0 0 0 rgb(34 211 238/.5);animation:pulse 2.4s ease-out infinite}",
    ".when{font-size:12px;color:var(--gsoc-ink-4);font-variant-numeric:tabular-nums}",
    ".stats{display:grid;grid-template-columns:repeat(4,minmax(0,1fr));gap:20px;margin:0}",
    "@container (max-width:520px){.stats{grid-template-columns:repeat(2,minmax(0,1fr))}}",
    ".stat{display:grid;gap:4px;min-width:0}",
    ".stat dt{font-size:13px;color:var(--gsoc-ink-3);order:2}",
    ".stat dd{margin:0;font-size:32px;line-height:1.05;font-weight:600;letter-spacing:-.03em;",
    "color:var(--gsoc-ink);font-variant-numeric:tabular-nums;order:1;white-space:nowrap}",
    ".stat dd small{font-size:15px;font-weight:500;color:var(--gsoc-ink-4);letter-spacing:0;margin-left:2px}",
    ".stat.merged dd{color:var(--gsoc-good)}",
    ".orgs{display:flex;flex-wrap:wrap;gap:8px;list-style:none;margin:20px 0 0;padding:20px 0 0;",
    "border-top:1px solid var(--gsoc-rule)}",
    ".orgs li{font-size:12.5px;color:var(--gsoc-ink-2);border:1px solid var(--gsoc-rule);border-radius:999px;",
    "padding:4px 10px;display:flex;gap:6px}",
    ".orgs b{font-weight:500;color:var(--gsoc-ink-4);font-variant-numeric:tabular-nums}",
    ".foot{display:flex;flex-wrap:wrap;align-items:center;justify-content:space-between;gap:12px;",
    "margin-top:20px;font-size:12px;color:var(--gsoc-ink-4)}",
    ".foot p{margin:0;max-width:44ch}",
    "a{color:var(--gsoc-accent);text-decoration:none;font-size:13px;font-weight:500;display:inline-flex;",
    "align-items:center;gap:6px;border-radius:6px}",
    "a:hover{text-decoration:underline;text-underline-offset:3px}",
    "a:focus-visible{outline:2px solid var(--gsoc-accent);outline-offset:3px}",
    "a span{transition:transform 150ms cubic-bezier(.23,1,.32,1)}a:hover span{transform:translateX(3px)}",
    ".sk{display:block;height:32px;border-radius:6px;background:linear-gradient(90deg,",
    "rgb(148 163 184/.08),rgb(148 163 184/.16),rgb(148 163 184/.08));background-size:200% 100%;",
    "animation:shimmer 1.4s linear infinite}",
    ".sk.line{height:12px;width:60%;margin-top:8px}",
    ".msg{margin:0;color:var(--gsoc-ink-3);font-size:14px}",
    ".in{animation:rise 420ms cubic-bezier(.23,1,.32,1) both}",
    "@keyframes rise{from{opacity:0;transform:translateY(6px)}to{opacity:1;transform:none}}",
    "@keyframes shimmer{from{background-position:200% 0}to{background-position:-200% 0}}",
    "@keyframes pulse{0%{box-shadow:0 0 0 0 rgb(34 211 238/.45)}70%,100%{box-shadow:0 0 0 7px rgb(34 211 238/0)}}",
    "@media (prefers-reduced-motion:reduce){.dot,.sk,.in{animation:none}a span{transition:none}}"
  ].join("");

  var STATS = [
    { key: "active_members", label: "active this week", of: "members" },
    { key: "total_effort_hours", label: "hours of effort", decimals: 1 },
    { key: "prs_opened", label: "PRs opened" },
    { key: "prs_merged", label: "PRs merged", cls: "merged" }
  ];

  function el(tag, cls, text) {
    var node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function fmt(value, decimals) {
    return new Intl.NumberFormat(undefined, {
      minimumFractionDigits: decimals || 0, maximumFractionDigits: decimals || 0
    }).format(value);
  }

  function ago(iso) {
    var mins = Math.round((Date.now() - Date.parse(iso)) / 60000);
    if (!isFinite(mins)) return "";
    if (mins < 1) return "Updated just now";
    if (mins < 60) return "Updated " + mins + " min ago";
    return "Updated " + Math.round(mins / 60) + " h ago";
  }

  function num(value) {
    return typeof value === "number" && isFinite(value) && value >= 0 ? value : 0;
  }

  var reduce = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  function countUp(node, target, decimals) {
    if (reduce || target === 0) { node.firstChild.textContent = fmt(target, decimals); return; }
    var start = null, duration = 900;
    function step(now) {
      if (start === null) start = now;
      var t = Math.min((now - start) / duration, 1);
      var eased = 1 - Math.pow(1 - t, 4);
      node.firstChild.textContent = fmt(t < 1 ? target * eased : target, decimals);
      if (t < 1) requestAnimationFrame(step);
    }
    requestAnimationFrame(step);
  }

  class GsocSummary extends HTMLElement {
    connectedCallback() {
      if (this._root) return;
      this._root = this.attachShadow({ mode: "open" });
      var style = el("style"); style.textContent = STYLE;
      this._card = el("section", "card");
      this._card.setAttribute("aria-label", "GSoC contributors this week");
      this._root.append(style, this._card);
      this.loading();
      this.load();
    }

    head(updated) {
      var head = el("div", "head");
      var eyebrow = el("p", "eyebrow");
      eyebrow.append(el("span", "dot"), document.createTextNode(this.getAttribute("heading") || "GSoC · last 7 days"));
      head.appendChild(eyebrow);
      if (updated) head.appendChild(el("span", "when", ago(updated)));
      return head;
    }

    loading() {
      var stats = el("div", "stats");
      stats.setAttribute("aria-busy", "true");
      for (var i = 0; i < 4; i++) {
        var s = el("div", "stat"); s.append(el("span", "sk"), el("span", "sk line")); stats.appendChild(s);
      }
      this._card.replaceChildren(this.head(), stats);
    }

    load() {
      var src = this.getAttribute("src");
      var self = this;
      if (!src) return this.fail();
      fetch(src, { credentials: "omit", headers: { Accept: "application/json" } })
        .then(function (r) { if (!r.ok) throw new Error(r.status); return r.json(); })
        .then(function (data) { self.render(data); })
        .catch(function () { self.fail(); });
    }

    fail() {
      this._card.replaceChildren(this.head(), el("p", "msg", "Community numbers are unavailable right now."));
      this.foot();
    }

    render(data) {
      var stats = el("dl", "stats");
      var counters = [];
      STATS.forEach(function (spec, i) {
        var box = el("div", "stat in" + (spec.cls ? " " + spec.cls : ""));
        box.style.animationDelay = i * 50 + "ms";
        var value = num(data[spec.key]);
        var dd = el("dd");
        dd.appendChild(document.createTextNode(fmt(0, spec.decimals)));
        if (spec.of) dd.appendChild(el("small", null, "/" + fmt(num(data[spec.of]))));
        var dt = el("dt", null, spec.label);
        box.append(dt, dd);
        stats.appendChild(box);
        counters.push([dd, value, spec.decimals]);
      });
      this._card.replaceChildren(this.head(data.updated_at), stats);

      var orgs = Array.isArray(data.orgs) ? data.orgs : [];
      if (orgs.length) {
        var list = el("ul", "orgs in");
        list.setAttribute("aria-label", "Organisations");
        list.style.animationDelay = "200ms";
        orgs.forEach(function (org) {
          if (!org || typeof org.name !== "string") return;
          var li = el("li", null, org.name);
          li.appendChild(el("b", null, fmt(num(org.members))));
          list.appendChild(li);
        });
        this._card.appendChild(list);
      }
      this.foot();
      this.whenVisible(function () {
        counters.forEach(function (c) { countUp(c[0], c[1], c[2]); });
      });
    }

    foot() {
      var foot = el("div", "foot");
      foot.appendChild(el("p", null, "Self-reported engagement signals, not verified productive hours."));
      var href = this.getAttribute("dashboard");
      if (href && /^https?:\/\//.test(href)) {
        var a = el("a", null, "Open the tracker");
        a.href = href;
        a.appendChild(el("span", null, "→"));
        foot.appendChild(a);
      }
      this._card.appendChild(foot);
    }

    whenVisible(fn) {
      if (!("IntersectionObserver" in window)) return fn();
      var io = new IntersectionObserver(function (entries) {
        if (entries.some(function (e) { return e.isIntersecting; })) { io.disconnect(); fn(); }
      }, { threshold: 0.3 });
      io.observe(this);
    }
  }

  window.customElements.define("devforge-gsoc-summary", GsocSummary);
})();
