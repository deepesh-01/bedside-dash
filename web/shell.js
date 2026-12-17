// Page shell: the clock, Screen Wake Lock and the full-screen toggle.

// ---- Clock ----
// Re-renders every second, scheduled on the wall-clock second boundary, so a new
// minute shows within a few ms of it starting and the clock never looks stale.
const timeFmt = new Intl.DateTimeFormat(undefined, {hour: "numeric", minute: "2-digit"});
const dateFmt = new Intl.DateTimeFormat(undefined, {weekday: "long", day: "numeric", month: "long"});
function renderClock() {
  const now = new Date();
  let hm = "", ampm = "";
  for (const p of timeFmt.formatToParts(now)) {
    if (p.type === "dayPeriod") ampm = p.value;
    else hm += p.value;
  }
  const hmEl = document.getElementById("clock-hm");
  const apEl = document.getElementById("clock-ampm");
  const dEl = document.getElementById("clock-date");
  hm = hm.trim();
  if (hmEl.textContent !== hm) hmEl.textContent = hm;
  if (apEl.textContent !== ampm) apEl.textContent = ampm;
  const d = dateFmt.format(now);
  if (dEl.textContent !== d) dEl.textContent = d;
}
function tickClock() {
  renderClock();
  setTimeout(tickClock, 1000 - (Date.now() % 1000) + 20);
}
tickClock();
// Timers are throttled in hidden tabs; redraw at once when the page comes back.
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "visible") renderClock();
});

// ---- Keep the Mac awake while this page is open ----
// Screen Wake Lock holds off display sleep while the tab is visible, and the OS
// releases it the instant the tab is hidden or closed. The browser also drops
// it on tab-switch, so re-acquire whenever the page becomes visible again.
let wakeLock = null;
async function acquireWake() {
  if (!("wakeLock" in navigator)) return;
  try {
    wakeLock = await navigator.wakeLock.request("screen");
    wakeLock.addEventListener("release", () => { wakeLock = null; });
  } catch (e) { /* denied or not supported; ignore */ }
}
document.addEventListener("visibilitychange", () => {
  if (document.visibilityState === "visible" && !wakeLock) acquireWake();
});
acquireWake();

// ---- Fullscreen toggle ----
// The #fs button and Option+F share this one path.
function toggleFullscreen() {
  if (document.fullscreenElement) {
    document.exitFullscreen();
  } else {
    document.documentElement.requestFullscreen().catch(() => {});
  }
}
document.getElementById("fs").onclick = toggleFullscreen;

// Option+F toggles full screen. Match on e.code, because Option+F on macOS gives
// e.key "ƒ". Esc is a fallback: browsers normally leave Fullscreen API mode on
// their own and swallow the key, but if the page still sees it, exit here.
// Only fields where a keypress types text block it; sliders, the colour picker
// and the scene select keep focus after use, so they must not.
// input.type reads "text" when the attribute is missing, empty or unknown.
const TEXT_INPUT_TYPES = new Set(["text", "search", "email", "url", "tel", "password", "number"]);
function isTextTarget(t) {
  if (!t || t.nodeType !== 1) return false;
  if (t.isContentEditable) return true;
  if (t.tagName === "TEXTAREA") return true;
  return t.tagName === "INPUT" && TEXT_INPUT_TYPES.has(t.type);
}
document.addEventListener("keydown", (e) => {
  if (e.key === "Escape") {
    if (document.fullscreenElement) document.exitFullscreen().catch(() => {});
    return;
  }
  if (e.code !== "KeyF" || !e.altKey) return;
  if (e.metaKey || e.ctrlKey || e.shiftKey || e.repeat) return;
  if (isTextTarget(e.target)) return;
  e.preventDefault();
  toggleFullscreen();
});
document.addEventListener("fullscreenchange", () => {
  const label = document.fullscreenElement ? "Exit full screen" : "Full screen";
  const fs = document.getElementById("fs");
  fs.setAttribute("aria-label", label);
  fs.title = label;
});
