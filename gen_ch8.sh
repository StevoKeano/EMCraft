mkdir -p /tmp/em_ch8_stage /home/steve/keanapps
cat <<'EOF' > /tmp/em_ch8_stage/EM-WAVEGUIDES-RESONATORS-FIBER-CH8.html
<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>Electromagnetics with Applications — Ch. 8: Waveguides, Resonators, and Fiber Optics</title>
  <link rel="icon" href="data:image/svg+xml,<svg xmlns=%22http://www.w3.org/2000/svg%22 viewBox=%220 0 100 100%22><text y=%22.9em%22 font-size=%2290%22>⚡</text></svg>" />
  <link rel="stylesheet" href="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/katex.min.css" />
  <script defer src="https://cdn.jsdelivr.net/npm/katex@0.16.11/dist/katex.min.js"></script>
  <script type="importmap">
    {
      "imports": {
        "three": "https://cdn.jsdelivr.net/npm/three@0.169.0/build/three.module.js",
        "three/addons/": "https://cdn.jsdelivr.net/npm/three@0.169.0/examples/jsm/"
      }
    }
  </script>
  <style>
    :root {
      --bg: #0b1018;
      --panel: #121a26;
      --panel-2: #182232;
      --text: #e6edf7;
      --muted: #93a4bc;
      --accent: #49b6ff;
      --accent-2: #34d399;
      --border: #253449;
    }
    * { box-sizing: border-box; }
    body {
      margin: 0;
      background: var(--bg);
      color: var(--text);
      font-family: system-ui, -apple-system, Segoe UI, Roboto, sans-serif;
      display: grid;
      grid-template-columns: 330px 1fr;
      grid-template-rows: 54px 1fr;
      height: 100vh;
      overflow: hidden;
    }
    header {
      grid-column: 1 / -1;
      background: var(--panel);
      border-bottom: 1px solid var(--border);
      display: flex;
      align-items: center;
      justify-content: space-between;
      padding: 0 16px;
      gap: 12px;
    }
    header h1 {
      font-size: 15px;
      margin: 0;
      font-weight: 600;
      letter-spacing: 0.2px;
    }
    header .meta {
      font-size: 12px;
      color: var(--muted);
    }
    aside {
      background: var(--panel);
      border-right: 1px solid var(--border);
      overflow-y: auto;
      padding: 12px;
      display: flex;
      flex-direction: column;
      gap: 12px;
    }
    select, input[type="range"] {
      width: 100%;
    }
    .box {
      background: var(--panel-2);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 10px;
    }
    .box h2 {
      font-size: 12px;
      text-transform: uppercase;
      letter-spacing: 0.6px;
      color: var(--muted);
      margin: 0 0 8px 0;
    }
    .ctrl { margin-bottom: 10px; }
    .ctrl:last-child { margin-bottom: 0; }
    .ctrl label {
      display: flex;
      justify-content: space-between;
      font-size: 12px;
      margin-bottom: 4px;
    }
    main {
      display: grid;
      grid-template-columns: 1.35fr 1fr;
      grid-template-rows: 1fr 250px;
      gap: 10px;
      padding: 10px;
      overflow: hidden;
    }
    #sceneWrap {
      grid-row: 1 / -1;
      position: relative;
      background: #070b11;
      border: 1px solid var(--border);
      border-radius: 8px;
      overflow: hidden;
    }
    #hud {
      position: absolute;
      top: 10px;
      left: 10px;
      background: rgba(12, 18, 28, 0.86);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 10px 12px;
      min-width: 250px;
      max-width: 390px;
      pointer-events: none;
    }
    #hudTitle { font-size: 13px; font-weight: 600; color: var(--accent); margin-bottom: 6px; }
    #hudEq { font-size: 13px; margin-bottom: 8px; overflow-x: auto; }
    .hudRow { display: flex; justify-content: space-between; font-size: 12px; padding: 2px 0; border-top: 1px solid rgba(255,255,255,0.05); }
    .hudRow span:first-child { color: var(--muted); }
    #chartWrap {
      background: var(--panel);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 8px;
      display: flex;
      flex-direction: column;
    }
    #chartEl { width: 100%; height: 100%; flex: 1; background: #090e16; border-radius: 6px; }
    #infoWrap {
      background: var(--panel);
      border: 1px solid var(--border);
      border-radius: 8px;
      padding: 10px;
      overflow-y: auto;
      font-size: 13px;
      line-height: 1.45;
    }
    .quizOpt { display: block; margin: 4px 0; font-size: 12px; cursor: pointer; }
    @media (max-width: 820px) {
      body {
        display: flex;
        flex-direction: column;
        height: auto;
        min-height: 100vh;
        overflow-y: auto;
      }
      header { padding: 8px 12px; height: auto; flex-wrap: wrap; }
      header h1 { font-size: 13px; }
      aside { border-right: none; border-bottom: 1px solid var(--border); overflow-y: visible; }
      main {
        display: flex;
        flex-direction: column;
        overflow: visible;
      }
      #sceneWrap { height: 52vh; min-height: 300px; }
      #chartWrap { height: 220px; }
      #infoWrap { max-height: none; }
    }
  </style>
</head>
<body>
  <header>
    <h1>Kraus &amp; Fleisch — Electromagnetics with Applications · Ch. 8: Waveguides, Resonators, and Fiber Optics</h1>
    <div class="meta">3D WebGL + 2D Analytical Plot + Interactive Lab</div>
  </header>
  <aside>
    <div class="box">
      <h2>Section Module</h2>
      <select id="modSelect"></select>
    </div>
    <div class="box">
      <h2>Parameters</h2>
      <div id="controlsHost"></div>
    </div>
    <div class="box">
      <h2>Quick Check</h2>
      <div id="quizHost"></div>
    </div>
  </aside>
  <main>
    <div id="sceneWrap">
      <div id="hud">
        <div id="hudTitle">Ready</div>
        <div id="hudEq"></div>
        <div id="hudRows"></div>
      </div>
    </div>
    <div id="infoWrap"><div id="lessonHost"></div></div>
    <div id="chartWrap"><canvas id="chartEl" width="600" height="210"></canvas></div>
  </main>

  <script type="module">
    import * as THREE from 'three';
    import { OrbitControls } from 'three/addons/controls/OrbitControls.js';

    const sceneWrap = document.getElementById('sceneWrap');
    const renderer = new THREE.WebGLRenderer({ antialias: true });
    renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2));
    renderer.setSize(sceneWrap.clientWidth || 800, sceneWrap.clientHeight || 600);
    sceneWrap.appendChild(renderer.domElement);

    const scene = new THREE.Scene();
    scene.background = new THREE.Color(0x070b11);
    const camera = new THREE.PerspectiveCamera(45, (sceneWrap.clientWidth || 800) / (sceneWrap.clientHeight || 600), 0.1, 200);
    camera.position.set(5, 4, 7);

    const controls = new OrbitControls(camera, renderer.domElement);
    controls.enableDamping = true;

    scene.add(new THREE.AmbientLight(0xffffff, 0.75));
    const dirLight = new THREE.DirectionalLight(0xffffff, 1.1);
    dirLight.position.set(6, 10, 8);
    scene.add(dirLight);
    scene.add(new THREE.GridHelper(12, 12, 0x26354d, 0x131c2a));

    const content = new THREE.Group();
    scene.add(content);

    const chartEl = document.getElementById('chartEl');

    function addArrowField(vectors, color = 0x7fd1ff) {
      const group = new THREE.Group();
      const arrowObjs = (vectors || []).map((v) => {
        const origin = v.origin ? v.origin.clone() : new THREE.Vector3();
        const dir = v.dir ? v.dir.clone().normalize() : new THREE.Vector3(0, 1, 0);
        const len = v.len ?? 1.0;
        const arr = new THREE.ArrowHelper(dir, origin, Math.max(len, 0.05), color, Math.min(0.28, len * 0.3), Math.min(0.16, len * 0.18));
        group.add(arr);
        return arr;
      });
      content.add(group);
      return {
        group,
        setVectors(nextVecs) {
          (nextVecs || []).forEach((v, i) => {
            if (!arrowObjs[i]) return;
            if (v.origin) arrowObjs[i].position.copy(v.origin);
            if (v.dir) arrowObjs[i].setDirection(v.dir.clone().normalize());
            if (typeof v.len === 'number') {
              const l = Math.max(v.len, 0.05);
              arrowObjs[i].setLength(l, Math.min(0.28, l * 0.3), Math.min(0.16, l * 0.18));
            }
          });
        }
      };
    }

    function setHud(titleStr, latexEqStr, rows) {
      document.getElementById('hudTitle').textContent = titleStr || '';
      const eqEl = document.getElementById('hudEq');
      if (window.katex && latexEqStr) {
        try { window.katex.render(latexEqStr, eqEl, { throwOnError: false }); }
        catch (_) { eqEl.textContent = latexEqStr; }
      } else {
        eqEl.textContent = latexEqStr || '';
      }
      const rowsEl = document.getElementById('hudRows');
      rowsEl.innerHTML = (rows || []).map((r) => `<div class="hudRow"><span>${r.k}</span><span>${r.v}</span></div>`).join('');
    }

    const modules = [];

    /* === UI CONTROLLER === */
    const modSelect = document.getElementById('modSelect');
    const controlsHost = document.getElementById('controlsHost');
    const lessonHost = document.getElementById('lessonHost');
    const quizHost = document.getElementById('quizHost');
    let activeMod = null;

    function renderQuiz(mod) {
      const items = mod.quiz || [];
      quizHost.innerHTML = items.map((qItem, qi) => `
        <div style="margin-bottom:8px;">
          <div style="font-size:12px;font-weight:600;margin-bottom:3px;">${qi + 1}. ${qItem.q}</div>
          ${(qItem.options || []).map((opt, oi) => `
            <label class="quizOpt"><input type="radio" name="q_${mod.id}_${qi}" data-qi="${qi}" data-oi="${oi}" /> ${opt}</label>
          `).join('')}
          <div id="qfb_${mod.id}_${qi}" style="font-size:11px;color:var(--accent-2);margin-top:2px;"></div>
        </div>
      `).join('');
      quizHost.querySelectorAll('input[type="radio"]').forEach((inp) => {
        inp.addEventListener('change', () => {
          const qi = Number(inp.dataset.qi);
          const oi = Number(inp.dataset.oi);
          const ans = items[qi].answer;
          const fb = document.getElementById(`qfb_${mod.id}_${qi}`);
          fb.textContent = oi === ans ? 'Correct.' : `Not quite — answer: ${items[qi].options[ans]}`;
        });
      });
    }

    function loadModule(idx) {
      if (!modules.length) return;
      const mod = modules[Math.max(0, Math.min(modules.length - 1, idx))];
      activeMod = mod;
      while (content.children.length > 0) {
        content.remove(content.children[0]);
      }
      mod.state = {};
      (mod.controls || []).forEach((c) => { mod.state[c.id] = c.value; });

      controlsHost.innerHTML = '';
      (mod.controls || []).forEach((c) => {
        const wrap = document.createElement('div');
        wrap.className = 'ctrl';
        if (c.type === 'range') {
          const lbl = document.createElement('label');
          const valSpan = document.createElement('span');
          valSpan.textContent = String(mod.state[c.id]);
          lbl.innerHTML = `<span>${c.label}</span>`;
          lbl.appendChild(valSpan);
          const inp = document.createElement('input');
          inp.type = 'range';
          inp.min = c.min; inp.max = c.max; inp.step = c.step; inp.value = mod.state[c.id];
          inp.addEventListener('input', () => {
            mod.state[c.id] = Number(inp.value);
            valSpan.textContent = String(mod.state[c.id]);
            if (typeof mod.update === 'function') mod.update();
          });
          wrap.appendChild(lbl);
          wrap.appendChild(inp);
        } else if (c.type === 'select') {
          const lbl = document.createElement('label');
          lbl.textContent = c.label;
          const sel = document.createElement('select');
          (c.options || []).forEach((o) => {
            const opt = document.createElement('option');
            if (typeof o === 'string') { opt.value = o; opt.textContent = o; }
            else { opt.value = o.value; opt.textContent = o.label; }
            if (opt.value === mod.state[c.id]) opt.selected = true;
            sel.appendChild(opt);
          });
          sel.addEventListener('change', () => {
            mod.state[c.id] = sel.value;
            if (typeof mod.update === 'function') mod.update();
          });
          wrap.appendChild(lbl);
          wrap.appendChild(sel);
        } else if (c.type === 'check') {
          const lbl = document.createElement('label');
          const chk = document.createElement('input');
          chk.type = 'checkbox';
          chk.checked = Boolean(mod.state[c.id]);
          chk.addEventListener('change', () => {
            mod.state[c.id] = chk.checked;
            if (typeof mod.update === 'function') mod.update();
          });
          lbl.appendChild(chk);
          const sp = document.createElement('span');
          sp.style.marginLeft = '6px';
          sp.textContent = c.label;
          lbl.appendChild(sp);
          wrap.appendChild(lbl);
        }
        controlsHost.appendChild(wrap);
      });

      lessonHost.innerHTML = mod.lesson || '';
      renderQuiz(mod);
      if (typeof mod.build === 'function') mod.build();
      if (typeof mod.update === 'function') mod.update();
    }

    modSelect.innerHTML = modules.map((m, i) => `<option value="${i}">${m.title || m.id}</option>`).join('');
    modSelect.addEventListener('change', () => loadModule(Number(modSelect.value)));

    window.addEventListener('resize', () => {
      const w = sceneWrap.clientWidth || 800;
      const h = sceneWrap.clientHeight || 600;
      camera.aspect = w / h;
      camera.updateProjectionMatrix();
      renderer.setSize(w, h);
    });

    let prevT = performance.now();
    function animate(now) {
      requestAnimationFrame(animate);
      const dt = Math.min((now - prevT) / 1000, 0.05);
      prevT = now;
      controls.update();
      if (activeMod && typeof activeMod.tick === 'function') {
        try { activeMod.tick(dt); }
        catch (e) { console.warn('tick error:', e); activeMod.tick = null; }
      }
      renderer.render(scene, camera);
    }
    if (modules.length > 0) loadModule(0);
    requestAnimationFrame(animate);
  </script>
</body>
</html>
EOF
cp /tmp/em_ch8_stage/EM-WAVEGUIDES-RESONATORS-FIBER-CH8.html /home/steve/keanapps/EM-WAVEGUIDES-RESONATORS-FIBER-CH8.html