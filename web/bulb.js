// Bulb panel: scan, controls, presets, scenes, music sync and visualizer.
// Extracted unchanged from ~/wiz/wiz_control.py; the scene list used to be
// templated in from Python and now lives here.

// Standard WiZ dynamic scenes, id -> name.
const SCENES = {
  1: "Ocean", 2: "Romance", 3: "Sunset", 4: "Party", 5: "Fireplace",
  6: "Cozy", 7: "Forest", 8: "Pastel Colors", 9: "Wake-up", 10: "Bedtime",
  11: "Warm White", 12: "Daylight", 13: "Cool White", 14: "Night Light",
  15: "Focus", 16: "Relax", 17: "True Colors", 18: "TV Time", 19: "Plant Growth",
  20: "Spring", 21: "Summer", 22: "Fall", 23: "Deep Dive", 24: "Jungle",
  25: "Mojito", 26: "Club", 27: "Christmas", 28: "Halloween", 29: "Candlelight",
  30: "Golden White", 31: "Pulse", 32: "Steampunk",
};
let bulb = null;
let bulbOn = false;   // music sync drives the bulb only while this is true

const $ = id => document.getElementById(id);
const scenesel = $("scene");
scenesel.innerHTML = '<option value="">—</option>' +
  Object.entries(SCENES).map(([k,v]) => `<option value="${k}">${v}</option>`).join("");

function setStatus(el, text, ok) { el.textContent = text; }

async function cmd(params, method) {
  if (!bulb) return;
  const r = await fetch("/api/cmd", {
    method: "POST",
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify({ip: bulb.ip, params, method: method || "setPilot"})
  });
  const j = await r.json();
  if (j.result && j.result.state !== undefined) reflect(j.result);
  return j;
}

// Fire-and-forget: no await, no reply wait. Used by music sync.
function cmdFast(params) {
  if (!bulb) return;
  fetch("/api/cmd", {
    method: "POST", keepalive: true,
    headers: {"Content-Type": "application/json"},
    body: JSON.stringify({ip: bulb.ip, params, method: "setPilot", fast: true})
  }).catch(() => {});
}

const PRESETS = {
  reading: {state: true, temp: 4200, dimming: 100},
  warm:    {state: true, temp: 2400, dimming: 25},
  movie:   {state: true, r: 40, g: 0, b: 60, dimming: 12},
  focus:   {state: true, temp: 6000, dimming: 100},
  sunset:  {state: true, sceneId: 3},
  relax:   {state: true, sceneId: 16},
  night:   {state: true, temp: 2200, dimming: 10},
  party:   {state: true, sceneId: 4},
};

function reflect(s) {
  if (s.state !== undefined) {
    bulbOn = !!s.state;
    $("power").className = "power " + (s.state ? "on" : "off");
    $("power").textContent = s.state ? "ON  (tap to turn off)" : "OFF  (tap to turn on)";
  }
  if (s.dimming) { $("dim").value = s.dimming; $("dimv").textContent = s.dimming + "%"; }
  if (s.temp) { $("temp").value = s.temp; $("tempv").textContent = s.temp + "K"; }
}

let scanning = false, autoTimer = null;
async function runScan(auto) {
  if (bulb || scanning) return;
  scanning = true;
  setStatus($("scanmsg"), auto ? "Searching for bulb…" : "Scanning…");
  let list = [];
  try { list = await (await fetch("/api/discover")).json(); } catch (e) {}
  scanning = false;
  if (!list.length) {
    setStatus($("scanmsg"), auto ? "Searching… (bulb must be on 2.4 GHz)"
                                 : "No bulb found. Check it's on 2.4 GHz.");
    return;
  }
  bulb = list[0];
  if (autoTimer) { clearInterval(autoTimer); autoTimer = null; }
  $("controls").classList.remove("disabled");
  $("scancard").hidden = true;   // scan card only shows while searching
  $("dot").classList.add("ok");
  $("who").textContent = bulb.ip + (bulb.module ? "  ·  " + bulb.module : "");
  setStatus($("scanmsg"), list.length > 1 ? (list.length + " bulbs, using first") : "Connected");
  reflect(bulb);
}
$("scan").onclick = () => runScan(false);

// Auto-scan on load, then retry every 4s until a bulb answers.
runScan(true);
autoTimer = setInterval(() => runScan(true), 4000);

$("power").onclick = () => {
  const on = $("power").classList.contains("off");  // currently off -> turn on
  bulbOn = on;                                       // optimistic, so music respects it at once
  cmd({state: on});
};
$("dim").oninput = () => $("dimv").textContent = $("dim").value + "%";
$("dim").onchange = () => cmd({state: true, dimming: +$("dim").value});
$("temp").oninput = () => $("tempv").textContent = $("temp").value + "K";
$("temp").onchange = () => cmd({state: true, temp: +$("temp").value});
$("applycolor").onclick = () => {
  const h = $("color").value;
  const r = parseInt(h.slice(1,3),16), g = parseInt(h.slice(3,5),16), b = parseInt(h.slice(5,7),16);
  cmd({state: true, r, g, b, dimming: +$("dim").value});
};
$("scene").onchange = () => { if ($("scene").value) cmd({state: true, sceneId: +$("scene").value}); };
$("speed").oninput = () => $("speedv").textContent = $("speed").value;
$("speed").onchange = () => cmd({speed: +$("speed").value});

// Presets
document.querySelectorAll("[data-p]").forEach(b => {
  b.onclick = () => cmd(PRESETS[b.dataset.p]);
});

// ---- Music sync (browser mic + Web Audio) ----
let musicOn = false, audioCtx, analyser, micStream, rafId, lastSend = 0;
let sr = 0, sg = 0, sb = 0, sd = 40;
let vcv, vcx;

function sizeCanvas() {
  if (!vcv) return;
  const dpr = window.devicePixelRatio || 1;
  vcv.width = vcv.clientWidth * dpr;
  vcv.height = vcv.clientHeight * dpr;
}
window.addEventListener("resize", sizeCanvas);
// The visualizer flexes to fill the side panel, so also re-size on layout changes.
if (window.ResizeObserver) new ResizeObserver(sizeCanvas).observe($("viz"));

function drawViz(data) {
  if (!vcx) return;
  const W = vcv.width, H = vcv.height;
  // Fade the previous frame for motion trails, old-WMP style.
  vcx.fillStyle = "rgba(0,0,0,0.28)";
  vcx.fillRect(0, 0, W, H);
  // Mirrored spectrum bars, coloured by band to match the bulb mapping.
  const n = 56, bw = W / (n * 2);
  for (let i = 0; i < n; i++) {
    const v = data[i] / 255;
    const bh = v * v * H * 0.95;
    let col;
    if (i < n * 0.18) col = "rgb(255,70,70)";       // bass -> red
    else if (i < n * 0.5) col = "rgb(90,230,130)";  // mid -> green
    else col = "rgb(90,150,255)";                    // treble -> blue
    vcx.fillStyle = col;
    vcx.fillRect(W / 2 + i * bw, H - bh, bw - 1, bh);       // right
    vcx.fillRect(W / 2 - (i + 1) * bw, H - bh, bw - 1, bh); // mirror left
  }
  // Central orb in the EXACT colour/brightness sent to the bulb -> they sync.
  const cr = clamp255(sr), cg = clamp255(sg), cb = clamp255(sb);
  const rad = (0.18 + 0.55 * (sd / 100)) * Math.min(W, H) / 2;
  const grad = vcx.createRadialGradient(W / 2, H / 2, 0, W / 2, H / 2, rad);
  grad.addColorStop(0, `rgba(${cr},${cg},${cb},0.95)`);
  grad.addColorStop(0.6, `rgba(${cr},${cg},${cb},0.35)`);
  grad.addColorStop(1, `rgba(${cr},${cg},${cb},0)`);
  vcx.fillStyle = grad;
  vcx.beginPath();
  vcx.arc(W / 2, H / 2, rad, 0, Math.PI * 2);
  vcx.fill();
}

function bandAvg(data, lo, hi) {
  let s = 0; for (let i = lo; i < hi; i++) s += data[i];
  return s / (hi - lo);
}
const clamp255 = v => Math.max(0, Math.min(255, Math.round(v)));

async function startMusic() {
  try {
    micStream = await navigator.mediaDevices.getUserMedia({
      audio: {echoCancellation: false, noiseSuppression: false, autoGainControl: false}
    });
  } catch (e) {
    setStatus($("musicmsg"), "Mic blocked. Allow microphone for this page and retry.");
    return;
  }
  audioCtx = new (window.AudioContext || window.webkitAudioContext)();
  const src = audioCtx.createMediaStreamSource(micStream);
  analyser = audioCtx.createAnalyser();
  analyser.fftSize = 256;
  analyser.smoothingTimeConstant = 0.6;
  src.connect(analyser);
  const data = new Uint8Array(analyser.frequencyBinCount);  // 128 bins
  musicOn = true;
  $("music").classList.add("live");
  $("music").textContent = "Stop music sync";
  setStatus($("musicmsg"), "Listening…");
  vcv = $("viz"); vcv.classList.add("on"); vcx = vcv.getContext("2d"); sizeCanvas();

  const loop = () => {
    if (!musicOn) return;
    analyser.getByteFrequencyData(data);
    const bass = bandAvg(data, 1, 8);
    const mid  = bandAvg(data, 8, 40);
    const treb = bandAvg(data, 40, 120);
    const level = (bass * 1.2 + mid + treb) / 3;
    const r = bass, g = mid * 1.1, b = treb * 1.4;
    let dim = 20 + (level / 180) * 80;        // floor 20, never fully dark
    dim = Math.max(20, Math.min(100, dim));
    const a = 0.35;                            // smoothing, kills strobe
    sr += a * (r - sr); sg += a * (g - sg); sb += a * (b - sb); sd += a * (dim - sd);
    const now = performance.now();
    // Only drive the bulb while it's on. No state:true here, so music never
    // forces an off bulb back on. The visualizer keeps running either way.
    if (bulbOn && now - lastSend > 125) {      // ~8 updates/sec, bulb-safe
      lastSend = now;
      cmdFast({r: clamp255(sr), g: clamp255(sg), b: clamp255(sb), dimming: Math.round(sd)});
    }
    drawViz(data);                             // visualizer runs at full frame rate
    rafId = requestAnimationFrame(loop);
  };
  loop();
}

function stopMusic() {
  musicOn = false;
  if (rafId) cancelAnimationFrame(rafId);
  if (micStream) micStream.getTracks().forEach(t => t.stop());
  if (audioCtx) audioCtx.close();
  $("music").classList.remove("live");
  $("music").textContent = "Start music sync";
  setStatus($("musicmsg"), "Stopped");
  if (vcv) { vcv.classList.remove("on"); if (vcx) vcx.clearRect(0, 0, vcv.width, vcv.height); }
  if (bulbOn) cmd({temp: 3000, dimming: 60});   // settle to calm white, only if on
}

$("music").onclick = () => musicOn ? stopMusic() : startMusic();
