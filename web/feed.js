// Notification feed: polls the server, groups by app, dismisses and clears.
//
// Security: every item field (app, title, body) is untrusted text from the phone.
// It only ever reaches the DOM through textContent on elements built with
// createElement. No innerHTML, no attributes, no URLs are built from item data.

(function () {
  "use strict";

  const POLL_MS = 1500;        // poll cadence, measured from the end of the last poll
  const POLL_TIMEOUT_MS = 5000; // abort a hung request so polling never stalls
  const STALE_AFTER = 2;       // consecutive failures before the dim indicator shows
  const TIME_REFRESH_MS = 30000;
  const PER_GROUP = 3;         // items shown per app group before "+k more from app"
  const FRESH_MS = 4000;       // must match the feed-fresh animation length in style.css

  const feedEl = document.getElementById("feed");
  const listEl = document.getElementById("feed-list");
  const moreEl = document.getElementById("feed-more");
  const emptyEl = document.getElementById("feed-empty");
  const clearAllEl = document.getElementById("feed-clear");
  const countEl = document.getElementById("feed-count");

  let serverItems = [];  // last good reply from the server, newest first
  let lastSeq = null;
  let lastSig = "";
  let firstRender = true;
  let seenIds = new Set();
  const freshAt = new Map(); // id -> performance.now() when it first appeared
  let timeEls = [];          // [element, ts] pairs for the 30 s relative-time refresh

  // Optimistic actions waiting for the server to catch up. Each hides matching
  // items locally until a poll that started after its POST finished comes back.
  // {kind: "id"|"app"|"all", id, app, maxId, done}
  let pending = [];

  // ---------- Relative time ----------
  function relTime(ts) {
    const now = Date.now();
    const t = ts * 1000;
    const s = Math.max(0, (now - t) / 1000);
    if (s < 60) return "now";
    const m = Math.floor(s / 60);
    if (m < 60) return m + "m";
    const h = Math.floor(m / 60);
    const then = new Date(t), today = new Date(now);
    const dayStart = new Date(today.getFullYear(), today.getMonth(), today.getDate()).getTime();
    if (t >= dayStart || h < 12) return h + "h";
    if (t >= dayStart - 86400000) return "yesterday";
    const d = Math.max(2, Math.round((dayStart - new Date(then.getFullYear(), then.getMonth(), then.getDate()).getTime()) / 86400000));
    return d + "d";
  }
  function refreshTimes() {
    for (const [el, ts] of timeEls) {
      const v = relTime(ts);
      if (el.textContent !== v) el.textContent = v;
    }
  }

  // ---------- DOM helpers (textContent only) ----------
  function el(tag, cls, text) {
    const e = document.createElement(tag);
    if (cls) e.className = cls;
    if (text !== undefined) e.textContent = text;
    return e;
  }
  function button(cls, text, label, onClick) {
    const b = el("button", cls, text);
    b.type = "button";
    b.setAttribute("aria-label", label); // fixed strings only, never item data
    b.title = label;
    b.addEventListener("click", onClick);
    return b;
  }

  // ---------- Data ----------
  function clean(raw) {
    if (!raw || typeof raw !== "object") return null;
    const id = raw.id;
    if (typeof id !== "number" || !isFinite(id)) return null;
    const ts = typeof raw.ts === "number" && isFinite(raw.ts) ? raw.ts : Date.now() / 1000;
    return {
      id: id,
      app: raw.app == null ? "" : String(raw.app),
      title: raw.title == null ? "" : String(raw.title),
      body: raw.body == null ? "" : String(raw.body),
      ts: ts,
    };
  }
  function hiddenByPending(it) {
    for (const p of pending) {
      if (p.kind === "id" && it.id === p.id) return true;
      if (p.kind === "app" && it.app === p.app && it.id <= p.maxId) return true;
      if (p.kind === "all" && it.id <= p.maxId) return true;
    }
    return false;
  }
  function visibleItems() {
    return pending.length ? serverItems.filter(it => !hiddenByPending(it)) : serverItems;
  }
  function groupByApp(items) {
    // items are newest first, so Map insertion order puts the newest group first.
    const groups = new Map();
    for (const it of items) {
      let g = groups.get(it.app);
      if (!g) { g = []; groups.set(it.app, g); }
      g.push(it);
    }
    return Array.from(groups, ([app, list]) => ({app, items: list}));
  }
  function displayApp(app) {
    const a = app.trim();
    return a || "Unknown app";
  }

  // ---------- Build ----------
  function buildItem(it, now) {
    const row = el("div", "feed-item");
    const text = el("div", "feed-text");
    const title = (it.title.trim() ? it.title : it.body).trim();
    const body = it.title.trim() ? it.body : "";
    text.appendChild(el("div", "feed-title", title));
    if (body.trim()) text.appendChild(el("div", "feed-body", body));
    row.appendChild(text);

    const time = el("div", "feed-time", relTime(it.ts));
    timeEls.push([time, it.ts]);
    row.appendChild(time);

    row.appendChild(button("feed-x", "×", "Dismiss", () => dismiss(it.id)));

    const t0 = freshAt.get(it.id);
    if (t0 !== undefined) {
      const age = now - t0;
      if (age < FRESH_MS) {
        row.classList.add("fresh");
        row.style.animationDelay = (-Math.round(age)) + "ms"; // continue the fade across re-renders
      } else {
        freshAt.delete(it.id);
      }
    }
    return row;
  }
  function buildGroup(g, cap, now) {
    const box = el("section", "feed-group");
    const head = el("div", "feed-group-head");
    head.appendChild(el("span", "feed-app", displayApp(g.app)));
    head.appendChild(el("span", "feed-n", String(g.items.length)));
    head.appendChild(el("span", "feed-spacer"));
    head.appendChild(button("feed-clear-group", "Clear", "Clear this app", () => clearApp(g.app)));
    box.appendChild(head);
    const shown = g.items.slice(0, cap);
    for (const it of shown) box.appendChild(buildItem(it, now));
    const extra = g.items.length - shown.length;
    if (extra > 0) {
      box.appendChild(el("div", "feed-group-more", "+" + extra + " more from " + displayApp(g.app)));
    }
    return box;
  }

  // ---------- Render and fit ----------
  let groupsCache = [];
  function render() {
    const items = visibleItems();
    const now = performance.now();
    timeEls = [];
    listEl.replaceChildren();

    if (!items.length) {
      groupsCache = [];
      moreEl.hidden = true;
      moreEl.textContent = "";
      emptyEl.hidden = false;
      clearAllEl.hidden = true;
      countEl.textContent = "";
      return;
    }
    emptyEl.hidden = true;
    clearAllEl.hidden = false;
    countEl.textContent = String(items.length);

    groupsCache = groupByApp(items);
    fit(now);
  }

  // Lay out every group, then walk them in order. A group that does not fit is
  // first shown with fewer items ("+k more from app"); if even one item will not
  // fit, it and every later group are hidden behind "+N more". Geometry is read
  // after layout, so the result never needs a scrollbar.
  function fit(now) {
    if (now === undefined) now = performance.now();
    const groups = groupsCache;
    timeEls = [];
    listEl.replaceChildren();
    if (!groups.length) return;

    const els = groups.map(g => buildGroup(g, PER_GROUP, now));
    for (const e of els) listEl.appendChild(e);

    // Reserve the "+N more" line while measuring so the result never overlaps it.
    moreEl.textContent = "+0 more";
    moreEl.hidden = false;
    const limit = listEl.clientHeight;
    const bottom = e => e.offsetTop + e.offsetHeight;

    let cut = els.length;
    for (let i = 0; i < els.length; i++) {
      if (bottom(els[i]) <= limit) continue;
      let fitted = false;
      for (let cap = Math.min(PER_GROUP, groups[i].items.length) - 1; cap >= 1; cap--) {
        const shorter = buildGroup(groups[i], cap, now);
        listEl.replaceChild(shorter, els[i]);
        els[i] = shorter;
        if (bottom(shorter) <= limit) { fitted = true; break; }
      }
      if (fitted) continue;
      // Nothing fits at all: keep the newest group (clipped) rather than show nothing.
      cut = i === 0 ? 1 : i;
      break;
    }

    let hiddenCount = 0;
    for (let i = cut; i < els.length; i++) {
      hiddenCount += groups[i].items.length;
      listEl.removeChild(els[i]);
    }
    timeEls = timeEls.filter(([e]) => listEl.contains(e));
    if (hiddenCount) {
      moreEl.textContent = "+" + hiddenCount + " more";
    } else {
      moreEl.hidden = true;
      moreEl.textContent = "";
    }
  }

  // ---------- Actions (optimistic, then POST) ----------
  function maxId() {
    let m = 0;
    for (const it of serverItems) if (it.id > m) m = it.id;
    return m;
  }
  function post(path, payload, action) {
    pending.push(action);
    render();
    fetch(path, {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify(payload),
      keepalive: true,
    }).catch(() => {}).finally(() => { action.done = true; });
  }
  function dismiss(id) {
    post("/api/notifications/dismiss", {id: id}, {kind: "id", id: id, done: false});
  }
  function clearApp(app) {
    post("/api/notifications/clear", {app: app}, {kind: "app", app: app, maxId: maxId(), done: false});
  }
  function clearAll() {
    post("/api/notifications/clear", {}, {kind: "all", maxId: maxId(), done: false});
  }
  clearAllEl.addEventListener("click", clearAll);

  // ---------- Polling ----------
  let inFlight = false;
  let timer = null;
  let failures = 0;

  function schedule(ms) {
    clearTimeout(timer);
    timer = setTimeout(poll, ms);
  }

  async function poll() {
    if (inFlight) return;
    inFlight = true;
    clearTimeout(timer);
    // Actions whose POST had finished before this request left are reflected in its reply.
    const settled = pending.filter(p => p.done);
    const ctl = new AbortController();
    const kill = setTimeout(() => ctl.abort(), POLL_TIMEOUT_MS);
    try {
      const r = await fetch("/api/notifications", {cache: "no-store", signal: ctl.signal});
      if (!r.ok) throw new Error("status " + r.status);
      const data = await r.json();
      if (!data || !Array.isArray(data.items)) throw new Error("shape");
      failures = 0;
      feedEl.classList.remove("stale");

      const items = [];
      for (const raw of data.items) {
        const it = clean(raw);
        if (it) items.push(it);
      }
      const sig = items.map(it => it.id).join(",");
      const hadPending = pending.length;
      if (settled.length) pending = pending.filter(p => !settled.includes(p));

      if (data.seq !== lastSeq || sig !== lastSig || pending.length !== hadPending) {
        const t = performance.now();
        if (!firstRender) {
          for (const it of items) if (!seenIds.has(it.id)) freshAt.set(it.id, t);
        }
        seenIds = new Set(items.map(it => it.id));
        for (const id of freshAt.keys()) if (!seenIds.has(id)) freshAt.delete(id);
        firstRender = false;
        serverItems = items;
        lastSeq = data.seq;
        lastSig = sig;
        render();
      }
    } catch (e) {
      // Server restart or network blip: stay quiet, keep the last view, try again.
      failures++;
      if (failures >= STALE_AFTER) feedEl.classList.add("stale");
    } finally {
      clearTimeout(kill);
      inFlight = false;
      schedule(POLL_MS);
    }
  }

  // ---------- Wiring ----------
  setInterval(refreshTimes, TIME_REFRESH_MS);
  document.addEventListener("visibilitychange", () => {
    if (document.visibilityState === "visible") {
      refreshTimes();
      if (!inFlight) poll();
    }
  });

  // Re-fit when the feed box changes size (window resize, full screen, font scale).
  let lastH = 0, lastW = 0, fitQueued = false;
  if ("ResizeObserver" in window) {
    new ResizeObserver(() => {
      const h = feedEl.clientHeight, w = feedEl.clientWidth;
      if (h === lastH && w === lastW) return;
      lastH = h; lastW = w;
      if (fitQueued) return;
      fitQueued = true;
      requestAnimationFrame(() => { fitQueued = false; if (groupsCache.length) fit(); });
    }).observe(feedEl);
  } else {
    window.addEventListener("resize", () => { if (groupsCache.length) fit(); });
  }

  poll();
})();
