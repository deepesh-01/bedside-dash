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
document.getElementById("fs").onclick = () => {
  if (document.fullscreenElement) {
    document.exitFullscreen();
  } else {
    document.documentElement.requestFullscreen().catch(() => {});
  }
};
document.addEventListener("fullscreenchange", () => {
  const label = document.fullscreenElement ? "Exit full screen" : "Full screen";
  const fs = document.getElementById("fs");
  fs.setAttribute("aria-label", label);
  fs.title = label;
});
