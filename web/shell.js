// Page shell: Screen Wake Lock and the full-screen toggle.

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
  document.getElementById("fs").textContent = document.fullscreenElement ? "Exit full screen" : "Full screen";
});
