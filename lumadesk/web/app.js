"use strict";
const $ = (q, r = document) => r.querySelector(q), $$ = (q, r = document) => [...r.querySelectorAll(q)];
let S = null, H = {}, XY = [], frame = new Uint8Array(), thumb = null, info = {}, live = false;
const EFFECTS = {
  aurora: ["Aurora", "#19E3B1", "#6B5BFF", 40], ocean: ["Ocean", "#0077FF", "#2BE8D0", 35],
  ember: ["Ember", "#FF2A00", "#FFB020", 45], sunset: ["Sunset", "#7A3CFF", "#FF7A2E", 30],
  rainbow: ["Rainbow", "#FF0000", "#0066FF", 40], breathe: ["Breathe", "#FF8A3D", "#FF4D6D", 35],
  comet: ["Comet", "#38BDF8", "#FF4D6D", 50], starlight: ["Starlight", "#2540B8", "#FFFFFF", 45]};
const VISUALS = {spectrum: ["Spectrum", "Bass left, treble right"], ripple: ["Ripple", "Beats travel outward"],
  pulse: ["Pulse", "Glows with the bass"], meter: ["Meter", "Fills with volume"]};
const QUICK = ["#FF3B30", "#FF8A3D", "#FFD23F", "#34D36B", "#19E3B1", "#38BDF8", "#6B5BFF", "#FF4DB8"];
const WHITES = ["#FF9329", "#FFAA58", "#FFC183", "#FFD6AA", "#FFE4CE", "#FFF1E5", "#FFFFFF", "#E3ECFF"];

/* ---------- talking to the app ---------- */
async function send(cmd, extra = {}) {
  try {
    const r = await fetch("/api/do", {method: "POST", headers: {"X-LumaDesk": "1"}, body: JSON.stringify({cmd, ...extra})});
    if (!r.ok) throw 0;
  } catch { toast(live ? "That didn't work. Please try again." : "LumaDesk isn't running."); }
}
const nest = (path, v) => path.split(".").reverse().reduce((o, k) => ({[k]: o}), v);
const read = (o, path) => path.split(".").reduce((x, k) => x?.[k], o);
let queue = null;                                   // while dragging, send at most ~30 changes a second
function deep(a, b) {
  for (const k in b) a[k] = b[k] && typeof b[k] === "object" && !Array.isArray(b[k]) ? deep(a[k] || {}, b[k]) : b[k];
  return a;
}
function set(patch) {
  if (!queue) { queue = {}; setTimeout(() => { const p = queue; queue = null; send("set", {patch: p}); }, 33); }
  deep(queue, structuredClone(patch)); deep(S, structuredClone(patch));
}
const bytes = b => Uint8Array.from(atob(b), c => c.charCodeAt(0));
const source = new EventSource("/api/live");
source.onmessage = e => {
  const m = JSON.parse(e.data); live = true;
  frame = bytes(m.f); thumb = m.t ? bytes(m.t) : null;
  if (m.xy) XY = m.xy;
  if (m.s && !queue) { S = m.s; showState(); }
  if (m.h) { H = m.h; showHealth(); }
};
source.onerror = () => { live = false; showHealth(); };
const loadInfo = async () => { try { info = await (await fetch("/api/info")).json(); showInfo(); } catch {} };

/* ---------- generic controls ---------- */
const touched = new Map();
$$("[data-bind]").forEach(el => el.addEventListener(el.matches("select,[type=checkbox],[type=number],[type=time]") ? "change" : "input", () => {
  let v = el.type === "checkbox" ? el.checked : el.value;
  if (el.type === "range" || "num" in el.dataset) {
    v = Number(v);
    if (el.type === "number") v = Math.max(+el.min, Math.min(+el.max, v || 0));
  }
  if (v === "") return;
  touched.set(el, Date.now()); set(nest(el.dataset.bind, v)); showValues();
}));
function showValues() {
  for (const el of $$("[data-bind]")) {
    const v = read(S, el.dataset.bind);
    if (el.type === "checkbox") el.checked = v;
    else if (!(Date.now() - (touched.get(el) || 0) < 500 || (el === document.activeElement && /number|time/.test(el.type)))) el.value = v;
    if (el.type === "range") el.style.setProperty("--p", (el.value - el.min) / (el.max - el.min) * 100 + "%");
  }
  for (const o of $$("[data-out]"))
    o.textContent = (o.dataset.div ? (read(S, o.dataset.out) / o.dataset.div).toFixed(1) : read(S, o.dataset.out)) + (o.dataset.unit || "");
}
function showState() {
  showValues();
  $("#powerText").textContent = S.on ? "On" : "Off";
  $$("#modes button").forEach(b => b.setAttribute("aria-selected", b.dataset.mode === S.mode));
  $$(".panel").forEach(p => p.classList.toggle("show", p.dataset.panel === S.mode));
  document.body.classList.toggle("painting", S.mode === "paint");
  $$("#feels button").forEach(b => b.setAttribute("aria-pressed", b.dataset.feel === S.screen.feel));
  $$("#effects button").forEach(b => b.setAttribute("aria-pressed", b.dataset.id === S.effect.id));
  $$("#visuals button").forEach(b => b.setAttribute("aria-pressed", b.dataset.id === S.music.id));
  $("#effectColours").hidden = S.effect.id === "rainbow";
  const accent = {color: S.color.hex, effect: S.effect.a, music: S.music.a}[S.mode] || "#FFB46B";
  document.documentElement.style.setProperty("--lit", lum(accent) < .28 ? "#FFB46B" : accent);
  if (document.activeElement !== $("#hex")) $("#hex").value = S.color.hex;
  placeKnob(); showScenes(); if (Tool.open) { showAlign(); showTune(); }
  const n = S.layout.top + S.layout.right + S.layout.bottom + S.layout.left;
  $("#fullDraw").textContent = `Your ${n} lights could draw about ${(n * .061).toFixed(1)} A at full white.`;
}
$$("#modes button").forEach(b => b.onclick = () => setMode(b.dataset.mode));
function setMode(m) { set({mode: m, on: true}); showState(); }
$$("#feels button").forEach(b => b.onclick = () => set({screen: {feel: b.dataset.feel}}));

/* ---------- colour maths ---------- */
const rgb = h => [1, 3, 5].map(i => parseInt(h.slice(i, i + 2), 16));
const hex = c => "#" + c.map(v => Math.round(Math.max(0, Math.min(255, v))).toString(16).padStart(2, "0")).join("").toUpperCase();
const lum = h => { const [r, g, b] = rgb(h); return (.299 * r + .587 * g + .114 * b) / 255; };
const hsv = (h, s, v = 1) => [5, 3, 1].map(n => { const k = (n + h / 60) % 6; return 255 * v * (1 - s * Math.max(0, Math.min(k, 4 - k, 1))); });
function toHs([r, g, b]) {
  const m = Math.max(r, g, b), d = m - Math.min(r, g, b);
  if (!d) return [0, 0];
  const h = m === r ? (g - b) / d % 6 : m === g ? (b - r) / d + 2 : (r - g) / d + 4;
  return [(h * 60 + 360) % 360, d / m];
}
const mix = (a, b, k) => a.map((v, i) => v + (b[i] - v) * k);

/* ---------- colour wheel ---------- */
const wheel = $("#wheel");
{
  const c = wheel.getContext("2d"), n = 440, im = c.createImageData(n, n);
  for (let y = 0; y < n; y++) for (let x = 0; x < n; x++) {
    const dx = x - 220, dy = y - 220, d = Math.hypot(dx, dy) / 220;
    if (d <= 1.01) im.data.set([...hsv((Math.atan2(dy, dx) * 180 / Math.PI + 360) % 360, Math.min(1, d)), 255], (y * n + x) * 4);
  }
  c.putImageData(im, 0, 0);
}
function placeKnob() {
  const [h, s] = toHs(rgb(S.color.hex)), a = h * Math.PI / 180, k = $("#knob");
  k.style.left = 110 + Math.cos(a) * s * 104 + "px"; k.style.top = 110 + Math.sin(a) * s * 104 + "px";
  k.style.background = S.color.hex; wheel.setAttribute("aria-valuenow", Math.round(h));
}
const setColour = h => { set({color: {hex: h}}); showState(); };
wheel.onpointerdown = e => { wheel.setPointerCapture(e.pointerId); wheel.onpointermove(e); };
wheel.onpointermove = e => {
  if (!e.buttons) return;
  const r = wheel.getBoundingClientRect(), x = e.clientX - r.left - 110, y = e.clientY - r.top - 110;
  setColour(hex(hsv((Math.atan2(y, x) * 180 / Math.PI + 360) % 360, Math.min(1, Math.hypot(x, y) / 104))));
};
wheel.onkeydown = e => {
  const d = {ArrowRight: 5, ArrowUp: 5, ArrowLeft: -5, ArrowDown: -5}[e.key];
  if (!d) return;
  e.preventDefault(); e.stopPropagation();
  const [h, s] = toHs(rgb(S.color.hex)); setColour(hex(hsv((h + d + 360) % 360, s || 1)));
};
$("#hex").onchange = e => {
  let v = e.target.value.trim(); if (v[0] !== "#") v = "#" + v;
  /^#[0-9a-f]{6}$/i.test(v) ? setColour(v.toUpperCase()) : toast("Use six letters or digits, like #FF8A3D");
};
function swatches(el, list, pick) {
  list.forEach(c => { const b = document.createElement("button"); b.style.background = c; b.ariaLabel = b.title = c; b.onclick = () => pick(c); el.append(b); });
}
swatches($("#whites"), WHITES, setColour); swatches($("#quick"), QUICK, setColour);
swatches($("#brushes"), QUICK, c => { $("#brush").value = c; erase(false); });

/* ---------- effect and music cards ---------- */
for (const [id, [name, a, b, speed]] of Object.entries(EFFECTS)) card($("#effects"), id, name, "", () => set({effect: {id, a, b, speed}}));
for (const [id, [name, sub]] of Object.entries(VISUALS)) card($("#visuals"), id, name, sub, () => set({music: {id}}));
function card(box, id, name, sub, pick) {
  const b = document.createElement("button"); b.dataset.id = id;
  if (!sub) { const c = document.createElement("canvas"); c.width = 60; c.height = 8; b.append(c); }
  const t = document.createElement("b"); t.textContent = name; b.append(t);
  if (sub) { const s = document.createElement("span"); s.textContent = sub; b.append(s); }
  b.onclick = () => { pick(); showState(); }; box.append(b);
}
function miniEffect(id, t) {
  const g = $(`#effects [data-id=${id}] canvas`).getContext("2d"), now = S?.effect.id === id ? S.effect : null;
  const a = rgb(now ? now.a : EFFECTS[id][1]), b = rgb(now ? now.b : EFFECTS[id][2]);
  for (let i = 0; i < 60; i++) {
    const x = i / 60, n = .5 + .45 * Math.sin(x * 9 + t) * Math.cos(x * 5 - t * .7); let col;
    if (id === "rainbow") col = hsv((x * 360 + t * 30) % 360, .95);
    else if (id === "comet") col = mix([0, 0, 0], a, Math.exp(-((t * .25 - x + 1e4) % 1) * 5));
    else if (id === "breathe") col = mix(a, b, .5).map(v => v * (.3 + .7 * (.5 + .5 * Math.sin(t))));
    else if (id === "starlight") col = mix(a.map(v => v * .4), b, Math.max(0, Math.sin(t + i * 77.7)) ** 8);
    else if (id === "sunset") col = mix(a, b, x);
    else col = mix(a, b, n).map(v => v * (.45 + .55 * (id === "ember" ? n : 1 - n * .6)));
    g.fillStyle = `rgb(${col.map(Math.round)})`; g.fillRect(i, 0, 1, 8);
  }
}

/* ---------- live preview ---------- */
const view = $("#view"), vg = view.getContext("2d"), glow = document.createElement("canvas"), gg = glow.getContext("2d"), pic = document.createElement("canvas");
pic.width = 32; pic.height = 18;
let box = {}, hover = -1;
new ResizeObserver(() => {
  const d = devicePixelRatio, r = view.getBoundingClientRect();
  view.width = r.width * d; view.height = r.height * d; vg.setTransform(d, 0, 0, d, 0, 0);
  const w = Math.min(r.width * .66, (r.height - 60) * .62 * 16 / 9), h = w * 9 / 16;
  box = {x: (r.width - w) / 2, y: (r.height - 60 - h) * .44, w, h, W: r.width, H: r.height};
  glow.width = Math.ceil(r.width / 4); glow.height = Math.ceil(r.height / 4);
}).observe(view);
const dot = i => [box.x - 9 + XY[i][0] * (box.w + 18), box.y - 9 + XY[i][1] * (box.h + 18)];
const colourAt = i => [frame[i * 3], frame[i * 3 + 1], frame[i * 3 + 2]];
function draw(ms) {
  requestAnimationFrame(draw);
  if (document.hidden || !S || !box.W) return;
  const n = Math.min(XY.length, Math.floor(frame.length / 3)), {x, y, w, h, W, H: Hh} = box;
  gg.globalCompositeOperation = "source-over"; gg.filter = "none"; gg.fillStyle = "#0f1013"; gg.fillRect(0, 0, glow.width, glow.height);
  // One soft blob per light, averaged with neighbours so the wall looks lit rather than dotted.
  gg.globalCompositeOperation = "lighter";
  const reach = w * .062, k = Math.min(.5, 22 / n);
  for (let i = 0; i < n; i++) {
    const c = colourAt(i); if (c[0] + c[1] + c[2] < 6) continue;
    const [px, py] = dot(i), g = gg.createRadialGradient(px / 4, py / 4, 0, px / 4, py / 4, reach);
    g.addColorStop(0, `rgba(${c},${k})`); g.addColorStop(.45, `rgba(${c},${k * .38})`); g.addColorStop(1, `rgba(${c},0)`);
    gg.fillStyle = g; gg.fillRect(Math.floor(px / 4 - reach), Math.floor(py / 4 - reach), Math.ceil(reach * 2) + 1, Math.ceil(reach * 2) + 1);
  }
  vg.imageSmoothingEnabled = true; vg.imageSmoothingQuality = "high"; vg.filter = "blur(7px)"; vg.drawImage(glow, -14, -14, W + 28, Hh + 28); vg.filter = "none";
  vg.fillStyle = "#0b0c0f"; vg.beginPath();
  vg.roundRect(x + w * .43, y + h, w * .14, h * .13, 3); vg.roundRect(x + w * .33, y + h * 1.12, w * .34, 9, 5); vg.fill();
  vg.beginPath(); vg.roundRect(x, y, w, h, 9); vg.fill();
  vg.save(); vg.beginPath(); vg.roundRect(x + 7, y + 7, w - 14, h - 14, 4); vg.clip();
  if (thumb) {
    const c = pic.getContext("2d"), im = c.createImageData(32, 18);
    for (let i = 0; i < 576; i++) { im.data.set(thumb.subarray(i * 3, i * 3 + 3), i * 4); im.data[i * 4 + 3] = 255; }
    c.putImageData(im, 0, 0); vg.drawImage(pic, x + 7, y + 7, w - 14, h - 14);
  } else { vg.fillStyle = "#1b1d23"; vg.fillRect(x, y, w, h); }
  vg.restore();
  const painting = S.mode === "paint" && !H.test, r = painting ? Math.min(7, w / n * 1.45) : 2.4;
  for (let i = 0; i < n; i++) {
    const [px, py] = dot(i); vg.beginPath(); vg.arc(px, py, i === hover && painting ? r * 1.6 : r, 0, 7);
    vg.fillStyle = painting ? (S.paint.leds[i] || "#000000") : `rgb(${mix(colourAt(i), [255, 255, 255], Math.max(...colourAt(i)) > 12 ? .55 : .08).map(Math.round)})`; vg.fill();
    if (painting) { vg.strokeStyle = "#ffffff80"; vg.lineWidth = 1; vg.stroke(); }
  }
  if (S.mode === "effect" && ms - (draw.at || 0) > 60) { draw.at = ms; for (const id in EFFECTS) miniEffect(id, ms / 700); }
}
requestAnimationFrame(draw);

/* ---------- painting ---------- */
let rubber = false, last = -1;
function erase(on) { rubber = on; $("#eraser").setAttribute("aria-pressed", on); }
$("#eraser").onclick = () => erase(!rubber); $("#brush").oninput = () => erase(false);
const cells = () => Array.from({length: XY.length}, (_, i) => S.paint.leds[i] || "#000000");
const ink = () => rubber ? "#000000" : $("#brush").value.toUpperCase();
function near(e) {
  const r = view.getBoundingClientRect(), mx = e.clientX - r.left, my = e.clientY - r.top; let best = -1, d = 34;
  for (let i = 0; i < XY.length; i++) { const [px, py] = dot(i), q = Math.hypot(px - mx, py - my); if (q < d) { d = q; best = i; } }
  return best;
}
function twin(i) {
  let best = i, d = 9;
  XY.forEach(([a, b], j) => { const q = Math.hypot(a - (1 - XY[i][0]), b - XY[i][1]); if (q < d) { d = q; best = j; } });
  return best;
}
function stroke(i) {
  const c = cells(), n = c.length; let path = [i];
  if (last >= 0) {                                  // fill in lights skipped by a fast drag
    const gap = ((i - last) % n + n) % n, step = gap <= n / 2 ? 1 : -1, len = Math.min(gap, n - gap);
    if (len < 14) path = Array.from({length: len + 1}, (_, k) => ((last + step * k) % n + n) % n);
  }
  for (const p of path) { c[p] = ink(); if ($("#mirror").checked) c[twin(p)] = ink(); }
  last = i; set({paint: {leds: c}});
}
view.onpointerdown = e => { if (S?.mode !== "paint") return; view.setPointerCapture(e.pointerId); last = -1; const i = near(e); if (i >= 0) stroke(i); };
view.onpointermove = e => { if (S?.mode !== "paint") return; hover = near(e); if (e.buttons && hover >= 0 && hover !== last) stroke(hover); };
view.onpointerleave = () => hover = -1;
const inner = v => v > 0 && v < 1;
const onSide = {top: p => p[1] === 0, bottom: p => p[1] === 1, left: p => p[0] === 0 && inner(p[1]), right: p => p[0] === 1 && inner(p[1]), all: () => true};
$$("#fills button").forEach(b => b.onclick = () => set({paint: {leds: cells().map((c, i) => onSide[b.dataset.side](XY[i]) ? ink() : c)}}));
$("#clear").onclick = () => set({paint: {leds: cells().map(() => "#000000")}});
$("#blend").onclick = () => {
  let c = cells().map(rgb); const n = c.length;
  for (let k = 0; k < 6; k++) c = c.map((v, i) => v.map((q, j) => (c[(i + n - 1) % n][j] + 2 * q + c[(i + 1) % n][j]) / 4));
  set({paint: {leds: c.map(hex)}});
};

/* ---------- scenes ---------- */
function paintOf(look) {
  const m = look.mode, v = look[m] || {};
  if (m === "color") return v.hex;
  if (m === "effect" && v.id === "rainbow") return "linear-gradient(90deg,#f33,#fd3,#3d6,#39f,#c4f)";
  if (m === "effect" || m === "music") return `linear-gradient(90deg,${v.a},${v.b})`;
  if (m === "paint") { const l = v.leds || []; return `linear-gradient(90deg,${[0, .25, .5, .75, .99].map(k => l[Math.floor(k * l.length)] || "#000000")})`; }
  return "linear-gradient(90deg,#8a3b76,#ff9a4d 55%,#2c5a86)";
}
const same = (a, b) => a && typeof a === "object" ? Object.keys(a).every(k => same(a[k], b?.[k])) : a === b;
let sceneKey = "";
function showScenes() {
  const key = JSON.stringify(S.scenes), row = $("#scenes");
  if (key !== sceneKey) {
    sceneKey = key;
    row.replaceChildren(...S.scenes.map(s => {
      const d = document.createElement("div"), go = document.createElement("button"), i = document.createElement("i"), x = document.createElement("button");
      d.className = "scene"; i.style.background = paintOf(s.look); go.append(i, s.name); go.onclick = () => send("scene.apply", {id: s.id});
      x.className = "del"; x.textContent = "✕"; x.ariaLabel = `Delete ${s.name}`;
      x.onclick = async () => { if (await ask("Delete this scene?", `“${s.name}” will be removed.`, "Delete")) send("scene.delete", {id: s.id}); };
      d.append(go, x); return d;
    }));
  }
  [...row.children].forEach((d, i) => d.classList.toggle("now", S.on && same(S.scenes[i].look, S)));
}
async function saveScene() {
  const name = await ask("Save this look", "It keeps the mode, colours and brightness.", "Save", "My scene");
  if (name) { await send("scene.save", {name}); toast(`Saved “${name}”`); }
}
$("#saveScene").onclick = saveScene;
function ask(title, text, yes, value) {
  const d = $("#ask"), i = $("input", d);
  $("h2", d).textContent = title; $("p", d).textContent = text; $("[data-yes]", d).textContent = yes; i.hidden = value === undefined; i.value = value || "";
  d.showModal(); if (value !== undefined) i.select();
  return new Promise(res => {
    const end = v => { d.onclose = null; d.close(); res(v); };
    $("[data-yes]", d).onclick = () => end(value === undefined ? true : i.value.trim());
    $("[data-no]", d).onclick = () => end(null); d.onclose = () => res(null);
    i.onkeydown = e => { if (e.key === "Enter") { e.preventDefault(); end(i.value.trim()); } };
  });
}

/* ---------- connection and strip check ---------- */
const STATES = {live: ["ok", "Connected"], virtual: ["ok", "Practice mode"], quiet: ["warn", "Sending, no reply"], waking: ["warn", "Waking the controller…"],
  searching: ["warn", "Looking for your strip…"], busy: ["bad", "Port in use"], missing: ["bad", "Strip not found"]};
function element(tag, text, state) { const e = document.createElement(tag); e.textContent = text; if (state) e.dataset.s = state; return e; }
function showHealth() {
  const [s, text] = live ? STATES[H.state] || STATES.searching : ["bad", "LumaDesk isn't running"], p = $("#pill");
  p.dataset.s = s; $("span", p).textContent = text + (live && H.port && s === "ok" ? ` · ${H.port}` : "");
  $("#undo").disabled = !H.undo;
  $("#sleep").options[0].textContent = H.sleep != null ? `${Math.ceil(H.sleep / 60)} min left` : "Off";
  if (document.activeElement !== $("#sleep")) $("#sleep").value = "0";
  const n = $("#notice"), msg = H.test ? "Test pattern showing on your strip" : H.source || (H.limited ? "Dimmed a little to protect your power adapter" : "");
  n.hidden = !msg;
  if (n.dataset.m !== msg) {
    n.dataset.m = msg; n.textContent = msg;
    if (H.test) { const b = element("button", "Stop"); b.onclick = () => send("test"); n.append(b); }
  }
  const plugged = !!H.state && !["missing", "searching"].includes(H.state), open = plugged && H.state !== "busy", hello = H.state === "live", practice = H.state === "virtual";
  const steps = practice ? [["ok", "Practice mode", "Nothing is sent to a real strip. Turn this off in Settings, General"]] : [
    [plugged ? "ok" : "bad", "Controller plugged in", plugged ? `Found on ${H.port}` : "No USB controller found"],
    [open ? "ok" : plugged ? "bad" : "", "Port available", open ? "LumaDesk has the connection" : plugged ? `${H.blocker || "Another program"} is using it` : "Waiting for the controller"],
    [hello ? "ok" : open ? "warn" : "", "Controller answers", hello ? "It greeted us in the right language (Adalight)" : H.state === "waking" ? "Restarting it now…" : open ? "No greeting. The speed or firmware may differ" : "Waiting"],
    [hello || H.state === "quiet" ? "ok" : "", "Colours are being sent", H.fps ? `${H.fps} updates a second, about ${H.amps} A` : "Waiting"],
    ["warn", "Strip lights up", "Only you can see this one. If it stays dark, use the test below"]];
  $("#steps").replaceChildren(...steps.map(([st, a, b]) => { const li = element("li", "", st); li.append(element("b", a), element("span", b)); return li; }));
  const tips = H.state === "missing" ? ["Plug in the controller's USB cable, or try another USB port.", "Some cables only charge. Try one that also carries data."]
    : H.state === "quiet" ? ["Check Settings, Strip, Speed. Most Nano strips use 115200.", "The lights may still work, so look at the strip first."]
    : H.state === "busy" ? [`Close ${H.blocker || "the other lighting or serial program"}, then reconnect.`] : [];
  const key = H.state + "/" + H.blocker, adv = $("#advice");
  if (adv.dataset.k === key) return;
  adv.dataset.k = key; adv.replaceChildren();
  if (tips.length) { const ul = document.createElement("ul"); tips.forEach(t => ul.append(element("li", t))); adv.append(ul); }
  if (H.blocker) {
    const b = element("button", `Close ${H.blocker} and connect`);
    b.onclick = async () => { if (await ask(`Close ${H.blocker}?`, "It will be closed straight away. Save anything open in it first.", "Close it")) send("close_blocker"); };
    adv.append(b);
  }
}
$("#pill").onclick = () => $("#health").showModal(); $("#reconnect").onclick = () => send("reconnect");
$("#undo").onclick = () => send("undo");
$("#sleep").onchange = e => { const m = +e.target.value; send("sleep", {minutes: m}); toast(m ? `Lights will fade out in ${m} minutes` : "Sleep timer off"); e.target.blur(); };

/* ---------- settings ---------- */
function tab(name) {
  $$("#tabs button").forEach(b => b.setAttribute("aria-current", b.dataset.tab === name));
  $$("[data-page]").forEach(p => p.classList.toggle("show", p.dataset.page === name));
}
$$("#tabs button").forEach(b => b.onclick = () => tab(b.dataset.tab)); tab("strip");
$("#openSettings").onclick = () => { loadInfo(); $("#settings").showModal(); };
$("#settings").onclose = () => { if (H.test && !Tool.open) send("test"); };
$$("[data-test]").forEach(b => b.onclick = () => {
  send("test", {kind: b.dataset.test});
  $("#testNote").textContent = b.dataset.test === "walk"
    ? "The first light is green. A red dot runs in the wiring direction. Change the start and direction until the preview matches your strip."
    : "Top red, right green, bottom blue, left yellow. Adjust the counts until every colour stops at its corner.";
});
$("#autostart").onchange = async e => { await send("autostart", {on: e.target.checked}); loadInfo(); };
$("#quit").onclick = async () => { if (await ask("Quit LumaDesk?", "The lights will turn off.", "Quit")) send("quit"); };
function options(sel, list) { sel.replaceChildren(...list.map(([v, t]) => new Option(t, v))); }
function showInfo() {
  $$("[data-monitors]").forEach(el => options(el, info.monitors.map((m, i) => [i, m]))); $("#autostart").checked = info.autostart;
  if (info.mac) { $("#autostartLabel").textContent = "Start when I log in"; $("#undoKey").textContent = "⌘Z"; $("#undo").title = "Undo (⌘Z)"; }
  const list = info.ports.map(p => [p.port, `${p.port}${p.chip ? ` (${p.chip})` : ""}`]), cur = S.device.port;
  if (cur !== "auto" && !list.some(p => p[0] === cur)) list.push([cur, `${cur} (unplugged)`]);
  options($("#port"), [["auto", "Find it for me"], ...list]); showValues();
  if (!S.welcomed) {
    set({welcomed: true});
    toast(info.imported ? "Your GlowSync strip setup was copied over." : "Welcome. Open Settings to describe your strip.", 6000);
  }
}
/* Which colour do you see? Two answers give the wiring order. */
const NAMES = [["Red", "R", "#FF3B30"], ["Green", "G", "#34D36B"], ["Blue", "B", "#3B82F6"]]; let seen = "";
function resetOrder() { seen = ""; const b = element("button", "Check my colours"); b.onclick = askOrder; $("[data-order]").replaceChildren(b); }
function askOrder() {
  hold("wire" + seen.length);
  $("[data-order]").replaceChildren(element("span", seen ? "And now?" : "What colour is the strip?"), ...NAMES.filter(n => !seen.includes(n[1])).map(([t, k, c]) => {
    const b = element("button", t); b.style.borderColor = c;
    b.onclick = () => {
      seen += k; if (seen.length < 2) return askOrder();
      const order = seen + [..."RGB"].find(x => !seen.includes(x));
      set({tune: {order}}); showValues(); goStep(1); toast(`Colours sorted (${order})`);
    };
    return b;
  }));
}
resetOrder();

/* ---------- keyboard, toast ---------- */
addEventListener("keydown", e => {
  if (!S || Tool.open || $("dialog[open]") || e.target.matches("input:not([type=checkbox]),select,textarea") || e.altKey) return;
  const k = e.key.toLowerCase();
  if (e.ctrlKey || e.metaKey) { if (k === "z") { e.preventDefault(); send("undo"); } return; }
  if (k === " " && !e.target.matches("button,summary,[type=checkbox]")) { e.preventDefault(); set({on: !S.on}); showState(); }
  else if (k >= "1" && k <= "5") setMode(["screen", "color", "effect", "music", "paint"][k - 1]);
  else if (k === "arrowup" || k === "arrowdown") { e.preventDefault(); set({brightness: Math.max(1, Math.min(100, S.brightness + (k === "arrowup" ? 5 : -5)))}); showValues(); }
  else if (k === "s") { e.preventDefault(); saveScene(); }
});
let toastAt;
function toast(t, ms = 2800) { const el = $("#toast"); el.textContent = t; el.classList.add("show"); clearTimeout(toastAt); toastAt = setTimeout(() => el.classList.remove("show"), ms); }
addEventListener("focus", () => { if (S) loadInfo(); });     // displays and ports may have changed meanwhile
const boot = setInterval(() => { if (S) { clearInterval(boot); loadInfo(); } }, 50);
