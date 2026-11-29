cat << 'EOF' > /home/steve/keanapps/EM-WAVE-PROPAGATION.html
<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8" />
<meta name="viewport" content="width=device-width, initial-scale=1" />
<title>EM-WAVE-PROPAGATION — Kraus &amp; Fleisch Ch. 4</title>
<link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/katex@0.16.9/dist/katex.min.css" crossorigin="anonymous" />
<script defer src="https://cdn.jsdelivr.net/npm/katex@0.16.9/dist/katex.min.js" crossorigin="anonymous"></script>
<script type="importmap">
{
  "imports": {
    "three": "https://unpkg.com/three@0.160.0/build/three.module.js",
    "three/addons/": "https://unpkg.com/three@0.160.0/examples/jsm/"
  }
}
</script>
<style>
  :root {
    --bg: #0b0f19;
    --panel: rgba(15, 23, 42, 0.86);
    --border: rgba(56, 189, 248, 0.22);
    --text: #e2e8f0;
    --muted: #94a3b8;
    --accent: #38bdf8;
    --ok: #68d391;
    --bad: #fc8181;
  }
  * { box-sizing: border-box; }
  html, body {
    margin: 0; height: 100%; overflow: hidden;
    background: var(--bg); color: var(--text);
    font-family: ui-sans-serif, system-ui, -apple-system, "Segoe UI", Roboto, sans-serif;
    font-size: 13px;
  }
  #shell { display: grid; grid-template-rows: auto 1fr; height: 100%; }
  #topbar {
    display: flex; align-items: center; gap: 16px;
    padding: 10px 16px;
    border-bottom: 1px solid rgba(56,189,248,0.15);
    background: rgba(2,6,23,0.6);
  }
  #topbar h1 { margin: 0; font-weight: 700; letter-spacing: 0.04em; font-size: 15px; color: #f1f5f9; }
  #topbar .sub { color: var(--muted); font-size: 12px; }
  #topbar .badge {
    margin-left: auto; font-size: 11px; color: var(--accent);
    background: rgba(56,189,248,0.12); border: 1px solid rgba(56,189,248,0.3);
    padding: 3px 9px; border-radius: 999px; font-variant-numeric: tabular-nums;
  }
  #body { display: grid; grid-template-columns: 268px 1fr; min-height: 0; }
  #sidebar {
    border-right: 1px solid rgba(56,189,248,0.12);
    background: rgba(2,6,23,0.45);
    overflow-y: auto;
    padding: 10px 8px;
  }
  #sidebar h2 {
    margin: 0; font-size: 10px; text-transform: uppercase; letter-spacing: 0.14em;
    color: var(--muted); padding: 6px 8px 10px; font-weight: 600;
  }
  #module-list { display: flex; flex-direction: column; gap: 4px; }
  .mod-btn {
    display: flex; align-items: flex-start; gap: 8px;
    width: 100%; text-align: left;
    padding: 8px 10px;
    border-radius: 8px; border: 1px solid transparent;
    background: transparent; color: var(--text);
    font-size: 12px; line-height: 1.35; cursor: pointer;
  }
  .mod-btn:hover { background: rgba(56,189,248,0.08); }
  .mod-btn.active { background: rgba(56,189,248,0.16); border-color: rgba(56,189,248,0.4); }
  .mod-btn .num { font-size: 10px; color: var(--muted); font-variant-numeric: tabular-nums; min-width: 18px; margin-top: 1px; }
  #main { display: flex; flex-direction: column; min-height: 0; }
  #stage { flex: 1; position: relative; min-height: 0; overflow: hidden; background: #0a0e13; }
  #stage canvas.webgl, #chart-canvas {
    position: absolute; inset: 0; width: 100% !important; height: 100% !important; display: block;
  }
  #chart-canvas { display: none; z-index: 2; pointer-events: none; }
  #controls {
    position: absolute; top: 12px; right: 12px; width: 295px;
    max-height: calc(100% - 24px); overflow-y: auto;
    background: var(--panel); border: 1px solid var(--border); border-radius: 12px;
    box-shadow: 0 12px 40px rgba(0,0,0,0.55); backdrop-filter: blur(14px);
    padding: 12px 14px; font-size: 12px; z-index: 10;
  }
  .ctl { margin-bottom: 10px; display: flex; flex-wrap: wrap; align-items: center; justify-content: space-between; gap: 4px; }
  .ctl:last-child { margin-bottom: 0; }
  .ctl label { color: var(--muted); font-size: 11px; flex: 1 1 auto; }
  .ctl .val { color: var(--accent); font-size: 11px; font-variant-numeric: tabular-nums; min-width: 44px; text-align: right; }
  .ctl input[type="range"] {
    width: 100%; height: 4px; border-radius: 2px; order: 3;
    background: rgba(56,189,248,0.2); outline: none; -webkit-appearance: none;
  }
  .ctl input[type="range"]::-webkit-slider-thumb {
    -webkit-appearance: none; width: 14px; height: 14px; border-radius: 50%;
    background: var(--accent); cursor: pointer; box-shadow: 0 0 8px rgba(56,189,248,0.6);
  }
  .ctl input[type="checkbox"] { accent-color: var(--accent); }
  .ctl select {
    width: 100%; padding: 6px 8px; border-radius: 7px;
    background: rgba(2,6,23,0.75); color: var(--text);
    border: 1px solid rgba(56,189,248,0.25); font-size: 12px; outline: none;
  }
  #hud {
    position: absolute; left: 12px; bottom: 12px; width: 390px; max-width: calc(100% - 330px);
    background: var(--panel); border: 1px solid var(--border); border-radius: 12px;
    box-shadow: 0 12px 40px rgba(0,0,0,0.55); backdrop-filter: blur(14px);
    padding: 12px 14px; font-size: 12px; z-index: 10;
  }
  #hud-title { font-weight: 600; color: #f1f5f9; font-size: 12px; margin-bottom: 6px; }
  #hud-eq { color: #cbd5e1; min-height: 20px; margin-bottom: 8px; }
  #hud-eq .katex { font-size: 0.95em; }
  #hud-values { display: grid; grid-template-columns: 1fr auto; gap: 3px 12px; }
  #hud-values .k { color: var(--muted); font-size: 11px; }
  #hud-values .v {
    font-family: ui-monospace, SFMono-Regular, Menlo, monospace;
    color: var(--accent); font-variant-numeric: tabular-nums; font-size: 12px; text-align: right;
  }
  #bottom {
    height: 31vh; min-height: 185px;
    display: grid; grid-template-columns: 1fr 1fr;
    border-top: 1px solid rgba(56,189,248,0.12);
    background: rgba(2,6,23,0.5);
  }
  #lesson, #quiz { overflow-y: auto; padding: 14px 16px; }
  #lesson { border-right: 1px solid rgba(56,189,248,0.12); }
  #lesson h3, #quiz h3 { margin: 0 0 8px; font-size: 13px; color: #f1f5f9; }
  #lesson p { margin: 0 0 8px; font-size: 12px; line-height: 1.55; color: #cbd5e1; }
  #lesson .eq, #lesson .eqblock { margin: 8px 0; color: #e2e8f0; }
  .qcard { margin-bottom: 12px; }
  .qcard .qtext { font-size: 12px; color: #e2e8f0; margin-bottom: 6px; }
  .qcard .opts { display: flex; flex-direction: column; gap: 4px; }
  .qcard .opts button {
    text-align: left; padding: 5px 9px; border-radius: 6px; cursor: pointer;
    background: rgba(15, 23, 42, 0.7); color: #cbd5e1;
    border: 1px solid rgba(56,189,248,0.18); font-size: 11.5px;
  }
  .qcard .opts button:hover { background: rgba(56,189,248,0.12); }
  .qcard .opts button.correct { border-color: var(--ok); background: rgba(104,211,145,0.18); color: #f0fff4; }
  .qcard .opts button.wrong { border-color: var(--bad); background: rgba(252,129,129,0.18); color: #fff5f5; }
  .qcard .fb { font-size: 11px; color: var(--muted); margin-top: 4px; }
  @media (max-width: 900px) {
    #body { grid-template-columns: 1fr; }
    #sidebar { display: none; }
    #controls { width: 240px; }
    #hud { width: calc(100% - 24px); max-width: none; }
    #bottom { grid-template-columns: 1fr; height: 40vh; }
    #lesson { border-right: none; border-bottom: 1px solid rgba(56,189,248,0.12); }
  }
</style>
</head>
<body>
<div id="shell">
  <header id="topbar">
    <h1>EM-WAVE-PROPAGATION</h1>
    <span class="sub">Kraus &amp; Fleisch · Electromagnetics with Applications · Ch. 4 Wave Propagation, Attenuation, Polarization, Reflection, Refraction &amp; Diffraction</span>
    <span class="badge" id="status-badge">0 / 0</span>
  </header>
  <div id="body">
    <aside id="sidebar">
      <h2>Chapter 4 Modules</h2>
      <div id="module-list"></div>
    </aside>
    <section id="main">
      <div id="stage">
        <canvas id="chart-canvas"></canvas>
        <div id="controls"></div>
        <div id="hud">
          <div id="hud-title">—</div>
          <div id="hud-eq"></div>
          <div id="hud-values"></div>
        </div>
      </div>
      <div id="bottom">
        <div id="lesson"></div>
        <div id="quiz"></div>
      </div>
    </section>
  </div>
</div>
<script type="module">
import * as THREE from "three";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";

const stageEl    = document.getElementById("stage");
const chartEl    = document.getElementById("chart-canvas");
const controlsEl = document.getElementById("controls");
const hudTitle   = document.getElementById("hud-title");
const hudEq      = document.getElementById("hud-eq");
const hudValues  = document.getElementById("hud-values");
const lessonEl   = document.getElementById("lesson");
const quizEl     = document.getElementById("quiz");
const moduleList = document.getElementById("module-list");
const badgeEl    = document.getElementById("status-badge");

const renderer = new THREE.WebGLRenderer({ antialias: true });
const initW = Math.max(1, stageEl.clientWidth || window.innerWidth - 268);
const initH = Math.max(1, stageEl.clientHeight || Math.round(window.innerHeight * 0.6));
renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
renderer.setSize(initW, initH);
renderer.setClearColor(0x0a0e13, 1);
renderer.domElement.classList.add("webgl");
renderer.domElement.style.outline = "none";
stageEl.appendChild(renderer.domElement);

const scene = new THREE.Scene();
scene.fog = new THREE.FogExp2(0x0a0e13, 0.025);
const camera = new THREE.PerspectiveCamera(50, initW / initH, 0.1, 200);
camera.position.set(4.8, 3.6, 5.8);

const controls = new OrbitControls(camera, renderer.domElement);
controls.enableDamping = false;
controls.enableZoom = false;
controls.minDistance = 1.5;
controls.maxDistance = 40;

renderer.domElement.addEventListener("wheel", (e) => {
  e.preventDefault();
  const dir = Math.sign(e.deltaY);
  if (!dir) return;
  const offset = camera.position.clone().sub(controls.target);
  const dist = offset.length() || 1;
  const factor = dir > 0 ? 1.04 : 1 / 1.04;
  offset.setLength(Math.min(40, Math.max(1.5, dist * factor)));
  camera.position.copy(controls.target).add(offset);
}, { passive: false });

scene.add(new THREE.AmbientLight(0xffffff, 0.65));
const dirLight = new THREE.DirectionalLight(0xffffff, 0.9);
dirLight.position.set(5, 8, 6);
scene.add(dirLight);

const content = new THREE.Group();
scene.add(content);
const sharedArrowGeoms = new Set();

function disposeObj(o) {
  o.traverse(n => {
    const isShared = sharedArrowGeoms.has(n.geometry) || n.isArrowHelper || (n.parent && n.parent.isArrowHelper);
    if (!isShared && n.geometry) n.geometry.dispose();
    if (n.material) {
      if (Array.isArray(n.material)) n.material.forEach(m => m.dispose());
      else n.material.dispose();
    }
  });
}

function clearContent() {
  while (content.children.length) disposeObj(content.children.pop());
  sharedArrowGeoms.clear();
}

function addAxes(group, len = 3.2) {
  const mk = (color, a, b) => new THREE.Line(
    new THREE.BufferGeometry().setFromPoints([a, b]),
    new THREE.LineBasicMaterial({ color, transparent: true, opacity: 0.75 })
  );
  group.add(mk(0xef4444, new THREE.Vector3(-len, 0, 0), new THREE.Vector3(len, 0, 0)));
  group.add(mk(0x22c55e, new THREE.Vector3(0, -len, 0), new THREE.Vector3(0, len, 0)));
  group.add(mk(0x3b82f6, new THREE.Vector3(0, 0, -len), new THREE.Vector3(0, 0, len)));
}

function addGrid(group, size = 8, y = -2.2) {
  const g = new THREE.GridHelper(size, 16, 0x1e2a36, 0x1e2a36);
  g.position.y = y;
  group.add(g);
}

function addArrowField(vectors, color = 0x7fd1ff) {
  const g = new THREE.Group();
  for (const v of vectors) {
    if (!v || !v.dir || !v.origin) continue;
    const mag = v.dir.length();
    if (mag < 1e-6) continue;
    const dir = v.dir.clone().normalize();
    const L = v.len !== undefined ? v.len : Math.min(mag, 1.5);
    if (L < 1e-4) continue;
    const arrow = new THREE.ArrowHelper(dir, v.origin, L, v.color ?? color, L * 0.25, L * 0.15);
    if (arrow.line && arrow.line.geometry) sharedArrowGeoms.add(arrow.line.geometry);
    if (arrow.cone && arrow.cone.geometry) sharedArrowGeoms.add(arrow.cone.geometry);
    g.add(arrow);
  }
  content.add(g);
  return g;
}

function renderMath(el, tex, display = true) {
  if (window.katex) {
    try { katex.render(tex, el, { throwOnError: false, displayMode: display }); return; } catch (e) {}
  }
  el.textContent = tex;
}

function renderAllMath(root) {
  root.querySelectorAll("[data-tex]").forEach(el => {
    renderMath(el, el.getAttribute("data-tex"), el.classList.contains("eq") || el.classList.contains("eqblock"));
  });
}

function setHud(title, eqTex, rows) {
  hudTitle.textContent = title;
  renderMath(hudEq, eqTex, true);
  hudValues.innerHTML = (rows || []).map(r => `<span class="k">${r.k}</span><span class="v">${r.v}</span>`).join("");
}

function fmt(v, d = 3) {
  return isFinite(v) ? (v >= 0 ? "+" : "") + v.toFixed(d) : "—";
}

const modules = [];

/* === UI CONTROLLER === */

let activeIdx = 0;
const progress = {};

function buildModuleList() {
  moduleList.innerHTML = "";
  modules.forEach((m, i) => {
    const b = document.createElement("button");
    b.type = "button";
    b.className = "mod-btn";
    b.dataset.idx = String(i);
    b.innerHTML = `<span class="num">${i + 1}.</span>${m.title}`;
    b.addEventListener("click", () => selectModule(i));
    moduleList.appendChild(b);
  });
}

function buildControls(mod) {
  controlsEl.innerHTML = "";
  if (!mod.state) mod.state = {};
  (mod.controls || []).forEach(c => {
    if (!(c.id in mod.state)) mod.state[c.id] = c.value;
    const row = document.createElement("div");
    row.className = "ctl";
    const lab = document.createElement("label");
    lab.textContent = c.label || c.id;
    row.appendChild(lab);
    if (c.type === "select") {
      const sel = document.createElement("select");
      (c.options || []).forEach(opt => {
        const o = document.createElement("option");
        o.value = opt; o.textContent = opt;
        if (opt === mod.state[c.id]) o.selected = true;
        sel.appendChild(o);
      });
      sel.addEventListener("change", () => { mod.state[c.id] = sel.value; mod.update(); });
      row.appendChild(sel);
    } else if (c.type === "check") {
      const inp = document.createElement("input");
      inp.type = "checkbox";
      inp.checked = !!mod.state[c.id];
      inp.addEventListener("change", () => { mod.state[c.id] = inp.checked; mod.update(); });
      row.appendChild(inp);
    } else {
      const inp = document.createElement("input");
      inp.type = "range";
      inp.min = c.min ?? 0; inp.max = c.max ?? 1; inp.step = c.step ?? 0.01;
      inp.value = mod.state[c.id];
      const val = document.createElement("span");
      val.className = "val";
      val.textContent = Number(mod.state[c.id]).toFixed(2);
      inp.addEventListener("input", () => {
        mod.state[c.id] = parseFloat(inp.value);
        val.textContent = Number(mod.state[c.id]).toFixed(2);
        mod.update();
      });
      row.appendChild(inp);
      row.appendChild(val);
    }
    controlsEl.appendChild(row);
  });
}

function buildLesson(mod) {
  const raw = mod.lesson || mod.blurb || "";
  lessonEl.innerHTML = raw.trim().startsWith("<") ? raw : `<h3>${mod.title}</h3><p>${raw}</p>`;
  renderAllMath(lessonEl);
}

function buildQuiz(mod) {
  quizEl.innerHTML = "<h3>Concept Check</h3>";
  const key = mod.id || String(activeIdx);
  progress[key] = progress[key] || {};
  (mod.quiz || []).forEach((q, qi) => {
    const card = document.createElement("div");
    card.className = "qcard";
    const qt = document.createElement("div");
    qt.className = "qtext";
    qt.textContent = `${qi + 1}. ${q.q}`;
    card.appendChild(qt);
    const opts = document.createElement("div");
    opts.className = "opts";
    const fb = document.createElement("div");
    fb.className = "fb";
    q.options.forEach((opt, oi) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.textContent = opt;
      btn.addEventListener("click", () => {
        progress[key][qi] = oi;
        opts.querySelectorAll("button").forEach((b, idx) => {
          b.classList.toggle("correct", idx === q.answer);
          b.classList.toggle("wrong", idx === oi && oi !== q.answer);
        });
        fb.textContent = oi === q.answer ? ("✓ " + (q.explain || "Correct")) : ("✗ " + (q.explain || "Try again"));
        updateBadge();
      });
      opts.appendChild(btn);
    });
    card.appendChild(opts);
    card.appendChild(fb);
    quizEl.appendChild(card);
  });
  updateBadge();
}

function updateBadge() {
  let correct = 0, total = 0;
  modules.forEach((m, i) => {
    const saved = progress[m.id || String(i)] || {};
    (m.quiz || []).forEach((q, qi) => { total++; if (saved[qi] === q.answer) correct++; });
  });
  badgeEl.textContent = `${correct} / ${total} CORRECT`;
}

function selectModule(idx) {
  if (!modules.length || idx < 0 || idx >= modules.length) return;
  activeIdx = idx;
  const mod = modules[idx];
  moduleList.querySelectorAll(".mod-btn").forEach(b => b.classList.toggle("active", Number(b.dataset.idx) === idx));
  buildControls(mod);
  buildLesson(mod);
  buildQuiz(mod);
  clearContent();
  camera.position.set(4.8, 3.6, 5.8);
  controls.target.set(0, 0, 0);
  controls.update();
  chartEl.style.display = "none";
  renderer.domElement.style.display = "block";
  if (typeof mod.build === "function") mod.build();
  mod._built = true;
  if (typeof mod.update === "function") mod.update();
  renderer.render(scene, camera);
}

function onResize() {
  const rect = stageEl.getBoundingClientRect();
  const w = Math.max(1, Math.round(rect.width || stageEl.clientWidth));
  const h = Math.max(1, Math.round(rect.height || stageEl.clientHeight));
  camera.aspect = w / h;
  camera.updateProjectionMatrix();
  renderer.setSize(w, h);
  chartEl.width = Math.round(w * Math.min(window.devicePixelRatio || 1, 2));
  chartEl.height = Math.round(h * Math.min(window.devicePixelRatio || 1, 2));
  const mod = modules[activeIdx];
  if (mod && mod._built && typeof mod.update === "function") {
    mod.update();
    renderer.render(scene, camera);
  }
}

buildModuleList();
selectModule(0);
window.addEventListener("resize", onResize);
if (window.ResizeObserver) new ResizeObserver(onResize).observe(stageEl);
onResize();

let last = performance.now();
function animate(now) {
  const dt = Math.min(0.05, (now - last) / 1000);
  last = now;
  const mod = modules[activeIdx];
  if (mod && mod._built && typeof mod.tick === "function") mod.tick(dt);
  controls.update();
  if (!Number.isFinite(camera.position.x) || !Number.isFinite(camera.position.y) || !Number.isFinite(camera.position.z)) {
    camera.position.set(4.8, 3.6, 5.8);
    controls.target.set(0, 0, 0);
    controls.update();
  }
  renderer.render(scene, camera);
  requestAnimationFrame(animate);
}
requestAnimationFrame(animate);
</script>
</body>
</html>
EOF