python3 -c '
p = "/home/steve/keanapps/EM-TRANSMISSION-LINES.html"
s = open(p).read()
# Keep everything up to the first </div><!-- #shell --> or first <body> block cleanly
idx = s.find("<body>")
head = s[:idx]
# Fix any duplicate </head> in head
head = head.split("</head>")[0] + "</head>\n"
body_and_js = """<body>
<div id="shell">
  <header id="topbar">
    <h1>Transmission Lines</h1>
    <span class="sub">Kraus &amp; Fleisch, <em>Electromagnetics with Applications</em>, 5th ed. — Chapter 3</span>
    <span class="badge" id="status-badge">0 / 9</span>
  </header>

  <div id="body">
    <aside id="sidebar">
      <h2>Modules</h2>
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

const renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: "high-performance" });
const initW = Math.max(1, stageEl.clientWidth || window.innerWidth - 240);
const initH = Math.max(1, stageEl.clientHeight || Math.round(window.innerHeight * 0.6));
renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
renderer.setSize(initW, initH);
renderer.setClearColor(0x0a0e13, 1);
renderer.domElement.classList.add("webgl");
stageEl.appendChild(renderer.domElement);

const scene = new THREE.Scene();
scene.fog = new THREE.FogExp2(0x0a0e13, 0.03);
const camera = new THREE.PerspectiveCamera(50, initW / initH, 0.1, 200);
camera.position.set(4.6, 3.6, 5.6);

const controls = new OrbitControls(camera, renderer.domElement);
controls.enableDamping = true;
controls.dampingFactor = 0.08;

scene.add(new THREE.AmbientLight(0xffffff, 0.65));
const dirLight = new THREE.DirectionalLight(0xffffff, 0.9);
dirLight.position.set(5, 8, 6);
scene.add(dirLight);

const content = new THREE.Group();
scene.add(content);

function disposeObj(o) {
  o.traverse(n => {
    const isSharedArrowGeo = n.isArrowHelper || (n.parent && n.parent.isArrowHelper);
    if (!isSharedArrowGeo && n.geometry) n.geometry.dispose();
    if (n.material) {
      if (Array.isArray(n.material)) n.material.forEach(m => m.dispose());
      else n.material.dispose();
    }
  });
}

function clearContent() {
  while (content.children.length) disposeObj(content.children.pop());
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

function addArrowField(group, fn, opts = {}) {
  const { range = 1.8, step = 0.6, color = 0x4fd1c5, scale = 0.35, maxLen = 0.55 } = opts;
  const arrows = [];
  for (let x = -range; x <= range + 1e-9; x += step) {
    for (let y = -range; y <= range + 1e-9; y += step) {
      for (let z = -range; z <= range + 1e-9; z += step) {
        const v = fn(x, y, z);
        const len = Math.hypot(v[0], v[1], v[2]);
        if (len < 1e-6) continue;
        const dir = new THREE.Vector3(v[0], v[1], v[2]).normalize();
        const L = Math.min(len * scale, maxLen);
        const arrow = new THREE.ArrowHelper(dir, new THREE.Vector3(x, y, z), L, color, L * 0.35, L * 0.2);
        group.add(arrow);
        arrows.push(arrow);
      }
    }
  }
  return arrows;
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
  hudValues.innerHTML = rows.map(r => `<span class="k">${r.k}</span><span class="v">${r.v}</span>`).join("");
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
    } else if (c.type === "button") {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.textContent = c.label;
      btn.addEventListener("click", () => { if (c.onClick) c.onClick(mod); mod.update(); });
      row.appendChild(btn);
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
  renderer.render(scene, camera);
  requestAnimationFrame(animate);
}
requestAnimationFrame(animate);
</script>
</body>
</html>
"""
open(p, "w").write(head + body_and_js)
print("Shell ready. Bytes:", len(head + body_and_js))
'
