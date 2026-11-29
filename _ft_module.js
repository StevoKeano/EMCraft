modules.push({
  id: 'field_theory',
  title: 'Field Theory & Poynting Vector (TEM)',
  chapter: 'Kraus §3-2–3-3',

  controls: [
    { key: 'V0',       label: 'V0 (V)',  type: 'range', min: 1,   max: 10,  step: 0.1, value: 5 },
    { key: 'ratio_ba', label: 'b/a',     type: 'range', min: 1.5, max: 5.0, step: 0.1, value: 2.3 },
    { key: 'epsr',     label: 'εr',      type: 'range', min: 1,   max: 9.8, step: 0.1, value: 2.2 },
    { key: 'speed',    label: 'Speed',   type: 'range', min: 0.2, max: 2.0, step: 0.1, value: 1.0 }
  ],

  compute(state) {
    const V0    = state.V0 ?? 5;
    const ratio = state.ratio_ba ?? 2.3;
    const epsr  = state.epsr ?? 2.2;
    const lnba  = Math.log(ratio);
    const Z0    = (60 / Math.sqrt(epsr)) * lnba;
    const eta   = 376.73 / Math.sqrt(epsr);
    const vp    = 299792458 / Math.sqrt(epsr);
    const P     = (V0 * V0) / (2 * Z0);
    return { V0, ratio, epsr, lnba, Z0, eta, vp, P };
  },

  build(root) {
    const st = this.state || {};
    const a = 1.0;
    const b = a * (st.ratio_ba ?? 2.3);
    const L = 9;
    const g = new THREE.Group();

    const matInner = new THREE.MeshStandardMaterial({ color: 0xf6ad55, metalness: 0.9, roughness: 0.22 });
    const matOuter = new THREE.MeshStandardMaterial({ color: 0x8ea2b6, metalness: 0.85, roughness: 0.3, side: THREE.DoubleSide });
    const matDiel  = new THREE.MeshStandardMaterial({ color: 0x4fd1c5, transparent: true, opacity: 0.14, side: THREE.DoubleSide, depthWrite: false });

    const inner = new THREE.Mesh(new THREE.CylinderGeometry(a, a, L, 32, 1, false), matInner);
    inner.rotation.x = Math.PI / 2;
    g.add(inner);

    const outer = new THREE.Mesh(new THREE.CylinderGeometry(b, b, L, 56, 1, true), matOuter);
    outer.rotation.x = Math.PI / 2;
    g.add(outer);

    const diel = new THREE.Mesh(new THREE.CylinderGeometry(b * 0.99, b * 0.99, L, 56, 1, true), matDiel);
    diel.rotation.x = Math.PI / 2;
    g.add(diel);

    const rings = [];
    const ringGeo = new THREE.TorusGeometry(b, 0.05, 8, 56);
    for (const z of [-L / 2, L / 2]) {
      const r = new THREE.Mesh(ringGeo, matOuter);
      r.position.z = z;
      g.add(r);
      rings.push(r);
    }

    const eArrows = [], hArrows = [], sArrows = [];
    const NZ = 5, NPHI = 8;

    for (let iz = 0; iz < NZ; iz++) {
      const z = -L / 2 + (iz + 0.5) * (L / NZ);
      for (let ip = 0; ip < NPHI; ip++) {
        const phi = (ip / NPHI) * Math.PI * 2 + (iz % 2) * (Math.PI / NPHI);
        const dir = new THREE.Vector3(Math.cos(phi), Math.sin(phi), 0);
        const arrow = new THREE.ArrowHelper(dir, dir.clone().multiplyScalar(a * 1.02), (b - a) * 0.8, 0x4fd1c5, 0.16, 0.09);
        arrow.position.z = z;
        g.add(arrow);
        eArrows.push({ arrow, phi, z });
      }
    }

    for (let iz = 0; iz < NZ; iz++) {
      const z = -L / 2 + (iz + 0.5) * (L / NZ);
      for (let ip = 0; ip < NPHI; ip++) {
        const phi = (ip / NPHI) * Math.PI * 2 + (iz % 2) * (Math.PI / NPHI);
        const dir = new THREE.Vector3(-Math.sin(phi), Math.cos(phi), 0);
        const arrow = new THREE.ArrowHelper(dir, new THREE.Vector3(0, 0, 0), 0.55, 0xff8fb1, 0.14, 0.08);
        arrow.position.z = z;
        g.add(arrow);
        hArrows.push({ arrow, phi, z });
      }
    }

    for (let ip = 0; ip < NPHI; ip++) {
      const phi = (ip / NPHI) * Math.PI * 2;
      const arrow = new THREE.ArrowHelper(new THREE.Vector3(0, 0, 1), new THREE.Vector3(0, 0, 0), 0.9, 0x68d391, 0.18, 0.1);
      g.add(arrow);
      sArrows.push({ arrow, phi, base: (ip / NPHI) * L });
    }

    this.outer = outer;
    this.diel = diel;
    this.rings = rings;
    this.eArrows = eArrows;
    this.hArrows = hArrows;
    this.sArrows = sArrows;
    this.L = L;

    root.add(g);
    return g;
  },
  update() {
    const st = this.state || {};
    const r = this.compute(st);
    const t = performance.now() / 1000;
    const speed = st.speed ?? 1.0;
    const L = this.L || 9;

    const b = 1.0 * r.ratio;
    if (this.outer) this.outer.scale.set(b, b, 1);
    if (this.diel) this.diel.scale.set(b, b, 1);
    if (this.rings) this.rings.forEach(ring => ring.scale.set(b, b, 1));

    const phase = t * speed * 2.0;

    if (this.eArrows) {
      this.eArrows.forEach(({ arrow, phi, z }) => {
        const amp = 0.55 + 0.45 * Math.cos(phase - z * 0.9);
        const dir = new THREE.Vector3(Math.cos(phi), Math.sin(phi), 0);
        arrow.position.set(dir.x * 1.02, dir.y * 1.02, z);
        arrow.setLength(Math.max(0.05, (b - 1.0) * 0.8 * amp), 0.16, 0.09);
      });
    }

    if (this.hArrows) {
      this.hArrows.forEach(({ arrow, phi, z }) => {
        const amp = 0.55 + 0.45 * Math.cos(phase - z * 0.9);
        const dir = new THREE.Vector3(-Math.sin(phi), Math.cos(phi), 0);
        arrow.position.set(dir.x * 0.55, dir.y * 0.55, z);
        arrow.setLength(Math.max(0.05, 0.55 * amp), 0.14, 0.08);
      });
    }

    if (this.sArrows) {
      this.sArrows.forEach(({ arrow, phi, base }) => {
        const z = -L / 2 + ((base + phase * 1.2) % L);
        arrow.position.set(Math.cos(phi) * (1.0 + (b - 1.0) * 0.5), Math.sin(phi) * (1.0 + (b - 1.0) * 0.5), z);
        arrow.setLength(0.9, 0.18, 0.1);
      });
    }

    this.hudHTML =
      `<div class="hud-line"><b>S = E × H</b> — power flows in the dielectric, not in the metal.</div>` +
      `<div class="hud-line">Z₀ = (60/√εr)·ln(b/a) = <b>${r.Z0.toFixed(2)} Ω</b></div>` +
      `<div class="hud-line">η = 376.73/√εr = <b>${r.eta.toFixed(2)} Ω</b></div>` +
      `<div class="hud-line">v_p = c/√εr = <b>${(r.vp / 1e8).toFixed(3)} × 10⁸ m/s</b></div>` +
      `<div class="hud-line">P = V₀²/(2Z₀) = <b>${r.P.toFixed(3)} W</b></div>`;

    const el = document.getElementById('hud');
    if (el) el.innerHTML = this.hudHTML;
  },

  lesson: `
    <h3>Field Theory &amp; Poynting Vector (TEM)</h3>
    <p>In a coaxial line the <b>TEM</b> mode has no longitudinal field components: <b>E</b> is purely radial
    (between the conductors) and <b>H</b> is purely azimuthal. Both are transverse, mutually perpendicular,
    and perpendicular to the propagation direction <b>z</b>.</p>
    <p>The characteristic impedance follows from the geometry and dielectric:
    $$Z_0=\\frac{60}{\\sqrt{\\varepsilon_r}}\\ln\\frac{b}{a},\\qquad \\eta=\\frac{376.73}{\\sqrt{\\varepsilon_r}},\\qquad v_p=\\frac{c}{\\sqrt{\\varepsilon_r}}$$</p>
    <p>Power is transported by the electromagnetic field in the dielectric annulus, not by current inside the metal:
    $$\\mathbf{S}=\\mathbf{E}\\times\\mathbf{H},\\qquad P=\\frac{V_0^{2}}{2Z_0}$$</p>
    <p>Watch the cyan radial <b>E</b> arrows, the pink azimuthal <b>H</b> arrows, and the emerald
    <b>S = E × H</b> arrows travelling along +z inside the dielectric gap.</p>
  `,

  quiz: [
    {
      q: 'For the TEM mode in a coaxial line, the electric and magnetic fields are:',
      options: [
        'Perpendicular to each other and to the propagation direction z',
        'Parallel to each other and to z',
        'Both purely longitudinal along z',
        'Radial E and longitudinal H'
      ],
      answer: 0,
      explain: 'TEM means E and H are both transverse: E radial, H azimuthal, mutually perpendicular and perpendicular to z.'
    },
    {
      q: 'Electromagnetic power in a coaxial line flows mainly:',
      options: [
        'Inside the metal conductors as resistive heating',
        'In the dielectric space between the conductors, via S = E × H',
        'Along the inner conductor surface only',
        'Outside the outer conductor'
      ],
      answer: 1,
      explain: 'The Poynting vector S = E × H is concentrated in the dielectric annulus; the conductors guide the field but carry little net power.'
    }
  ]
});
