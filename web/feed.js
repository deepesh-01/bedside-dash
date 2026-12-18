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
  const phoneEl = document.getElementById("feed-phone");
  const PHONE_AWAY_S = 45 * 60; // past this, the phone line steps up (15 min heartbeat)

  let serverItems = [];  // last good reply from the server, newest first
  let lastSeq = null;
  let lastSig = "";
  let firstRender = true;
  let seenKeys = new Set();   // id:ts of items already shown, so restarted ids still glow
  const itemKey = it => it.id + ":" + it.ts;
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
    renderPhone();
  }

  // ---------- Phone last seen ----------
  // phoneSeen: undefined = the server sent no usable field (line hidden),
  // null = not seen since the server started, number = epoch seconds.
  let phoneSeen;
  function phoneAgo(age) {
    if (age < 60) return "just now"; // also covers a phone_seen slightly in the future
    const m = Math.floor(age / 60);
    if (m < 60) return m + "m ago";
    const h = Math.floor(m / 60);
    if (h < 24) return h + "h ago";
    return Math.floor(h / 24) + "d ago";
  }
  function renderPhone() {
    if (phoneSeen === undefined) {
      phoneEl.hidden = true;
      return;
    }
    let text, away = false;
    if (phoneSeen === null) {
      text = "phone not seen yet";
    } else {
      const age = Math.max(0, Date.now() / 1000 - phoneSeen);
      text = "phone \u00b7 " + phoneAgo(age);
      away = age > PHONE_AWAY_S;
    }
    if (phoneEl.textContent !== text) phoneEl.textContent = text;
    phoneEl.classList.toggle("away", away);
    phoneEl.hidden = false;
  }
  function setPhone(data) {
    const v = data.phone_seen;
    phoneSeen = v === null ? null
      : (typeof v === "number" && isFinite(v)) ? v
      : undefined;
    renderPhone();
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
  // Display-only cleanup of an untrusted app name. The raw name is still used for
  // grouping and Clear; this only changes what is drawn. It strips characters that
  // can reorder or break the surrounding text:
  //   U+202A-U+202E  bidi embeddings and overrides
  //   U+2066-U+2069  bidi isolates (a stray PDI would close our own isolate early)
  //   U+200E U+200F U+061C  directional marks
  //   U+2028 U+2029 U+0085  line and paragraph separators
  //   U+0000-U+001F U+007F  C0 controls, including LF, CR and U+001C-U+001E
  //   U+0080-U+009F  C1 controls
  // Paragraph separators matter because a new bidi paragraph ends an FSI isolate,
  // so the rest of the line would be laid out under the name's direction.
  // Hebrew, Arabic and other letters are left alone.
  const UNSAFE_NAME_CHARS = /[\u0000-\u001f\u007f-\u009f\u061c\u200e\u200f\u2028-\u202e\u2066-\u2069]/g;
  function displayApp(app) {
    const a = String(app).replace(UNSAFE_NAME_CHARS, "").trim();
    return a || "Unknown app";
  }
  // An app name placed inside a longer line of text is also wrapped in FSI ... PDI,
  // so a right-to-left name cannot pull the counts and words around it out of
  // order. CSS isolates the single-field elements such as .feed-app.
  function isoApp(app) {
    return "\u2068" + displayApp(app) + "\u2069";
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
      box.appendChild(el("div", "feed-group-more", "+" + extra + " more from " + isoApp(g.app)));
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

  // Fit the groups into the feed box without scrolling. Geometry is read after
  // layout, so the result never needs a scrollbar.
  //  1. Every group at PER_GROUP items. If that fits, done.
  //  2. Otherwise later groups are waiting, so no app may eat the screen: every
  //     group drops to 1 item and we count how many apps fit (at least the newest,
  //     clipped if it must be).
  //  3. Spare room goes back evenly: each shown group is raised to 2 items, then
  //     to 3, as long as the last shown group still fits.
  // Groups that still do not fit are hidden behind "+N more from <apps>".
  function fit(now) {
    if (now === undefined) now = performance.now();
    const groups = groupsCache;
    const n = groups.length;
    timeEls = [];
    listEl.replaceChildren();
    if (!n) return;

    const caps = new Array(n).fill(PER_GROUP);
    let els = [];
    // Sub-pixel rects, not rounded offsets: rounding let a card overhang by <1px.
    const fits = k => k === 0 ||
      els[k - 1].getBoundingClientRect().bottom <= listEl.getBoundingClientRect().bottom + 0.1;
    function layout() {
      timeEls = [];
      listEl.replaceChildren();
      els = groups.map((g, i) => buildGroup(g, caps[i], now));
      for (const e of els) listEl.appendChild(e);
    }
    function setCap(i, cap) {
      const e = buildGroup(groups[i], cap, now);
      listEl.replaceChild(e, els[i]);
      els[i] = e;
      caps[i] = cap;
    }
    function reserveMore(on) {
      moreEl.hidden = !on;
      moreEl.textContent = on ? "+0 more" : ""; // one line (nowrap), so the height is final
    }

    reserveMore(false);
    layout();
    let k = n;
    if (!fits(n)) {
      caps.fill(1);
      layout();
      if (!fits(n)) {
        // Some groups will be hidden: reserve the "+N more" line, then count.
        reserveMore(true);
        k = 0;
        while (k < n && fits(k + 1)) k++;
        if (k === 0) k = 1; // nothing fits at all: keep the newest group, clipped
        for (let i = k; i < n; i++) listEl.removeChild(els[i]);
        els.length = k;
      }
      for (let level = 2; level <= PER_GROUP; level++) {
        for (let i = 0; i < k; i++) {
          if (caps[i] !== level - 1 || groups[i].items.length < level) continue;
          setCap(i, level);
          if (!fits(k)) setCap(i, level - 1);
        }
      }
    }

    timeEls = timeEls.filter(([e]) => listEl.contains(e));
    if (k < n) {
      let hiddenCount = 0;
      const names = [];
      for (let i = k; i < n; i++) {
        hiddenCount += groups[i].items.length;
        const name = isoApp(groups[i].app);
        if (!names.includes(name)) names.push(name);
      }
      setMoreText(hiddenCount, names);
    } else {
      reserveMore(false);
    }
  }

  // "+6 more from Mailbox, Calendar", or "... from Mailbox, Calendar and 3 others"
  // when the names do not fit on one line. App names only ever go in via textContent,
  // and arrive already wrapped by isoApp.
  function moreText(count, names, shown) {
    let s = "+" + count + " more from " + names.slice(0, shown).join(", ");
    const rest = names.length - shown;
    if (rest > 0) s += " and " + rest + (rest === 1 ? " other" : " others");
    return s;
  }
  function setMoreText(count, names) {
    moreEl.hidden = false;
    for (let shown = Math.min(names.length, 3); shown >= 1; shown--) {
      moreEl.textContent = moreText(count, names, shown);
      if (moreEl.scrollWidth <= moreEl.clientWidth) return;
    }
    // Still too wide (one very long app name): CSS ellipsis trims the first name.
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
    }).then(r => r.arrayBuffer()).catch(() => {})   // read the reply or the loader leaks (T-030)
      .finally(() => { action.done = true; });
  }
  function dismiss(id) {
    post("/api/notifications/dismiss", {id: id}, {kind: "id", id: id, done: false});
  }
  function clearApp(app) {
    const m = maxId();
    post("/api/notifications/clear", {app: app, upto: m}, {kind: "app", app: app, maxId: m, done: false});
  }
  function clearAll() {
    const m = maxId();
    post("/api/notifications/clear", {upto: m}, {kind: "all", maxId: m, done: false});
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
      if (!r.ok) {
        await r.arrayBuffer().catch(() => {});   // free the loader (T-030)
        throw new Error("status " + r.status);
      }
      const data = await r.json();
      if (!data || !Array.isArray(data.items)) throw new Error("shape");
      failures = 0;
      feedEl.classList.remove("stale");
      setPhone(data); // phone_seen never bumps seq, so it is read on every poll

      const items = [];
      for (const raw of data.items) {
        const it = clean(raw);
        if (it) items.push(it);
      }
      // Content-aware: a server restart can land on the same seq and ids with
      // different notifications, so id alone is not enough.
      const sig = JSON.stringify(items.map(it => [it.id, it.ts, it.app, it.title, it.body]));
      const hadPending = pending.length;
      if (settled.length) pending = pending.filter(p => !settled.includes(p));

      if (data.seq !== lastSeq || sig !== lastSig || pending.length !== hadPending) {
        const t = performance.now();
        if (!firstRender) {
          for (const it of items) if (!seenKeys.has(itemKey(it))) freshAt.set(it.id, t);
        }
        seenKeys = new Set(items.map(itemKey));
        const ids = new Set(items.map(it => it.id));
        for (const id of freshAt.keys()) if (!ids.has(id)) freshAt.delete(id);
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
