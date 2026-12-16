// Members dashboard (B5): filter, whole-row links, day tooltips, linked hover, count-up.
// Plain JS, no dependencies. Everything degrades: without JS the table still works.
(function () {
  "use strict";
  var reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;

  function hm(minutes) {
    if (minutes < 1) return "—";
    if (minutes < 60) return minutes + " m";
    var m = minutes % 60;
    return Math.floor(minutes / 60) + " h " + (m < 10 ? "0" : "") + m + " m";
  }

  // --- Filter, with "/" to focus ---------------------------------------------------
  var filter = document.getElementById("filter");
  var table = document.getElementById("members");
  if (filter && table) {
    var rows = Array.prototype.slice.call(table.tBodies[0].rows);
    var noMatch = document.getElementById("no-match");
    filter.addEventListener("input", function () {
      var q = filter.value.trim().toLowerCase();
      var shown = 0;
      rows.forEach(function (row) {
        var hit = !q || row.dataset.search.indexOf(q) !== -1;
        row.hidden = !hit;
        if (hit) shown += 1;
      });
      noMatch.hidden = shown > 0;
      document.getElementById("no-match-q").textContent = filter.value.trim();
    });
    document.addEventListener("keydown", function (e) {
      var typing = /^(INPUT|TEXTAREA|SELECT)$/.test(document.activeElement.tagName);
      if (e.key === "/" && !typing && !e.metaKey && !e.ctrlKey) {
        e.preventDefault();
        filter.focus();
      } else if (e.key === "Escape" && document.activeElement === filter) {
        filter.value = "";
        filter.dispatchEvent(new Event("input"));
        filter.blur();
      }
    });

    // Whole row opens the member; real links inside keep working (and stay the
    // keyboard path: the name is a normal link).
    table.addEventListener("click", function (e) {
      if (e.target.closest("a") || window.getSelection().toString()) return;
      var row = e.target.closest("tr[data-href]");
      if (!row) return;
      if (e.metaKey || e.ctrlKey) window.open(row.dataset.href, "_blank");
      else window.location.href = row.dataset.href;
    });
  }

  // --- Day tooltip -------------------------------------------------------------------
  var tip = document.createElement("div");
  tip.className = "tip";
  tip.setAttribute("role", "tooltip");
  tip.id = "day-tip";
  document.body.appendChild(tip);
  var LABELS = [["editor", "Editor"], ["chat", "AI chat"], ["agent", "Coding agents"]];

  function line(label, value, key) {
    var row = document.createElement("div");
    row.className = "tip-row" + (value === "—" ? " zero" : "");
    var name = document.createElement("span");
    if (key) {
      var swatch = document.createElement("span");
      swatch.className = "key " + key;
      name.appendChild(swatch);
    }
    name.appendChild(document.createTextNode(label));
    var amount = document.createElement("b");
    amount.textContent = value;
    row.append(name, amount);
    return row;
  }

  function showTip(el) {
    var head = document.createElement("div");
    head.className = "tip-head";
    var day = document.createElement("span");
    day.textContent = el.dataset.tip;
    var total = document.createElement("span");
    total.textContent = el.dataset.tipTotal;
    head.append(day, total);
    tip.replaceChildren(head);
    if (el.dataset.tipTotal === "—") {
      total.textContent = "";
      tip.appendChild(line("No activity", ""));
    } else if (el.dataset.tipEditor !== undefined) {
      LABELS.forEach(function (pair) {
        var key = "tip" + pair[0].charAt(0).toUpperCase() + pair[0].slice(1);
        tip.appendChild(line(pair[1], el.dataset[key], pair[0]));
      });
    }
    // Anchor to the bar itself (grows from it), not the full-height column.
    var box = (el.querySelector(".bar") || el).getBoundingClientRect();
    tip.classList.add("show");
    var w = tip.offsetWidth, h = tip.offsetHeight;
    var left = Math.min(Math.max(8, box.left + box.width / 2 - w / 2), window.innerWidth - w - 8);
    var top = box.top - h - 10;
    var below = top < 8;
    if (below) top = box.bottom + 10;
    tip.style.transformOrigin = below ? "top center" : "bottom center";
    tip.style.left = left + "px";
    tip.style.top = top + "px";
  }
  function hideTip() { tip.classList.remove("show"); }

  document.querySelectorAll("[data-tip]").forEach(function (el) {
    el.addEventListener("pointerenter", function () { showTip(el); });
    el.addEventListener("pointerleave", hideTip);
    el.addEventListener("focus", function () { showTip(el); });
    el.addEventListener("blur", hideTip);
  });
  window.addEventListener("scroll", hideTip, { passive: true });

  document.querySelectorAll("[data-contribution-scroll]").forEach(function (calendar) {
    var days = Array.from(calendar.querySelectorAll("[data-contribution-day]"));
    var current = days.length - 1;
    var steps = {ArrowLeft: -7, ArrowRight: 7, ArrowUp: -1, ArrowDown: 1};

    calendar.scrollLeft = calendar.scrollWidth;
    calendar.addEventListener("keydown", function (event) {
      var index = days.indexOf(event.target);
      if (index < 0) return;
      var next = steps[event.key] === undefined ? index : index + steps[event.key];
      if (event.key === "Home") next = 0;
      else if (event.key === "End") next = days.length - 1;
      else if (steps[event.key] === undefined) return;
      event.preventDefault();
      days[Math.max(0, Math.min(days.length - 1, next))].focus();
    });
    calendar.addEventListener("focusin", function (event) {
      var index = days.indexOf(event.target);
      if (index < 0 || index === current) return;
      days[current].tabIndex = -1;
      event.target.tabIndex = 0;
      current = index;
    });
  });

  // --- Linked hover: things that show the same day or week light up together ----------
  // A [data-link-scope] container holds elements tagged data-link="<key>"; hovering or
  // focusing one marks every element with the same key, and dims the rest of that scope.
  document.querySelectorAll("[data-link-scope]").forEach(function (scope) {
    var items = scope.querySelectorAll("[data-link]");
    function link(key) {
      scope.classList.toggle("linking", key !== null);
      items.forEach(function (el) { el.classList.toggle("is-linked", el.dataset.link === key); });
    }
    items.forEach(function (el) {
      el.addEventListener("pointerenter", function () { link(el.dataset.link); });
      el.addEventListener("pointerleave", function () { link(null); });
      el.addEventListener("focus", function () { link(el.dataset.link); });
      el.addEventListener("blur", function () { link(null); });
    });
  });

  // --- Count-up: the one peak moment, the member's weekly total ------------------------
  var figure = document.querySelector("[data-countup]");
  if (figure && !reduceMotion) {
    var target = parseInt(figure.dataset.countup, 10) || 0;
    if (target > 0) {
      var start = null, duration = 800;
      var final = figure.textContent;
      var step = function (now) {
        if (start === null) start = now;
        var t = Math.min((now - start) / duration, 1);
        var eased = 1 - Math.pow(1 - t, 4);                 // ease-out quart
        figure.textContent = t < 1 ? hm(Math.round(target * eased)) : final;
        if (t < 1) requestAnimationFrame(step);
      };
      figure.textContent = hm(0);
      requestAnimationFrame(step);
    }
  }
  // --- Journey: a long line starts scrolled so Today is in view ----------------------
  var journeys = document.querySelectorAll("[data-journey]");
  Array.prototype.forEach.call(journeys, function (box) {
    var now = box.querySelector(".j-now");
    if (now && box.scrollWidth > box.clientWidth) {
      box.scrollLeft = Math.max(0, now.offsetLeft - box.clientWidth / 2);
    }
  });
  // --- Request mentor help: opening the form puts the cursor in the message box ---------
  var ask = document.querySelector(".help-ask");
  if (ask) {
    ask.addEventListener("toggle", function () {
      // Just after: the button that was clicked hides itself, which would undo an earlier focus.
      if (ask.open) setTimeout(function () { ask.querySelector("textarea").focus(); }, 0);
    });
  }
})();
