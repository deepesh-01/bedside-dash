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

// The bulb is the source of truth. A setPilot reply is only {success:true}, so once
// the last pending setPilot settles we read the real state back with getPilot.
// bulbOn (the music gate) only becomes true from a real getPilot reply. An off tap
// clears it at once, and so does a power command whose outcome is unknown, because
// music colour packets wake an off bulb.
let gen = 0;            // bumps on every setPilot, so an older getPilot reply can't undo it
let pending = 0;        // setPilots awaiting a reply; no getPilot is sent or believed meanwhile
let want;               // power state the user last asked for
let failed = "";        // message held back until the follow-up getPilot says it didn't work
let failedPower = false;  // whether a power command was among the failures
let unsure = false;     // a setPilot went out since the last getPilot we believed
let queue = Promise.resolve();  // setPilots go out one at a time, in tap order

async function post(params, method) {
  try {
    const r = await fetch("/api/cmd", {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({ip: bulb.ip, params, method})
    });
    if (r.ok) return (await r.json()) || {};
  } catch (e) {}
  return {};
}

async function cmd(params, method) {
  if (!bulb) return;
  if (method && method !== "setPilot") return post(params, method);
  gen++; pending++; unsure = true;
  if (params.state !== undefined) {
    want = !!params.state;
    if (want) paintPower(true); else showPower(false);  // instant; "on" waits for getPilot
  }
  const j = await (queue = queue.then(() => post(params, "setPilot")));
  pending--;
  if (j.result) setStatus($("msg"), "");
  else {
    if (params.state !== undefined) { bulbOn = false; failedPower = true; }  // unknown: off for music
    failed = j.error ? "Bulb refused that." : "Bulb didn't answer.";
  }
  if (!pending) sync();   // the authoritative read, after the last setPilot settles
  return j;
}

// One getPilot at a time. A request made while one is in flight runs once after it.
let syncing = false, syncAgain = false;
async function sync(tries) {
  tries = tries || 0;
  if (!bulb || pending) return;   // the last setPilot to settle calls sync() itself
  if (syncing) { syncAgain = true; return; }
  syncing = true;
  const g = gen;
  const j = await post({}, "getPilot");
  syncing = false;
  if (g === gen && !pending) {    // no setPilot went out meanwhile, so the reply is current
    if (j.result) {
      reflect(j.result);
      const wrong = failed && failedPower && !!j.result.state !== want;
      setStatus($("msg"), wrong ? failed : "");
      failed = ""; failedPower = false; unsure = false;
    } else if (unsure && tries < 2) {    // the check went unanswered: ask again shortly
      setTimeout(() => sync(tries + 1), 300);
    } else if (unsure) {          // still unknown: show power as music treats it
      if (failed || bulbOn !== shownOn) {
        showPower(false);
        setStatus($("msg"), failed || "Bulb didn't answer.");
      }
      failed = ""; failedPower = false; unsure = false;
    }
  }
  if (syncAgain) { syncAgain = false; sync(); }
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

let shownOn = false;   // what the button shows; a tap asks for the opposite
function paintPower(on) {
  shownOn = !!on;
  $("power").className = "power " + (on ? "on" : "off");
  $("power").textContent = on ? "ON  (tap to turn off)" : "OFF  (tap to turn on)";
}
function showPower(on) {
  bulbOn = !!on;   // the music loop reads this
  paintPower(on);
}

let held = null;   // slider under the user's finger; syncs leave it alone
function reflect(s) {
  if (s.state !== undefined) showPower(s.state);
  if (s.dimming && held !== $("dim")) { $("dim").value = s.dimming; $("dimv").textContent = s.dimming + "%"; }
  if (s.temp && held !== $("temp")) { $("temp").value = s.temp; $("tempv").textContent = s.temp + "K"; }
  scenesel.value = s.sceneId ? String(s.sceneId) : "";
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

// Light periodic sync so changes from the WiZ app or wall switch show up.
// Paused during music sync, which drives rgb and dimming constantly.
setInterval(() => { if (bulb && !musicOn) sync(); }, 5000);

["dim", "temp"].forEach(id => $(id).addEventListener("pointerdown", () => held = $(id)));
["pointerup", "pointercancel"].forEach(t => window.addEventListener(t, () => held = null));

// The button flips at once. An off tap stops music driving at once; an on tap lets
// music drive only after getPilot confirms the bulb is on.
$("power").onclick = () => cmd({state: !shownOn});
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
