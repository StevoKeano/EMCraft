#!/usr/bin/env python3
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request

SLUG = "em_ch6"
CHAPTER_LABEL = "CHAPTER 6"
TARGET_FILENAME = "EM-ELECTRODYNAMICS-CH6.html"
LIVE_TARGET = f"/home/steve/keanapps/{TARGET_FILENAME}"
STAGE_DIR = f"/tmp/{SLUG}_stage"
STAGE_HTML = f"{STAGE_DIR}/{TARGET_FILENAME}"

BASE_URL = "http://192.168.137.1:8080/v1"
MODEL = "deepseek-v4.1-flash"
ANCHOR = "/* === UI CONTROLLER === */"

API_CONTRACT = """You are an expert computational physics & engineering web developer building an interactive 3D/2D WebGL lab in Three.js + 2D HTML5 Canvas + KaTeX.
Output ONLY a single valid JavaScript `modules.push({...});` statement.
No <script> tags, no markdown fences, no XML tags like </answer>, no prose. Never use raw ' or '' in LaTeX; use \\prime.

Available globals in <script type="module">:
  - `renderer` (THREE.WebGLRenderer), `scene` (THREE.Scene), `camera` (THREE.PerspectiveCamera)
  - `content` (THREE.Group — add all 3D meshes, lines, and groups to `content`)
  - `chartEl` (HTMLCanvasElement 2D — draw analytical plots across the full `const W = chartEl.width, H = chartEl.height;` canvas; NEVER hardcode width/height or reference undefined `this.chartW`)
  - `addArrowField(vectors, color = 0x7fd1ff)` where `vectors` is `[{ origin: THREE.Vector3, dir: THREE.Vector3, len?: number }, ...]` (create persistent arrow fields in `build()` and call `.setVectors(...)` in `update()`)
  - `setHud(titleStr, latexEqStr, [{ k: 'label', v: 'value' }, ...])`
  - Required object keys inside `modules.push({ ... })`:
      id: '<MODULE_ID>',
      title: '<SECTION_TITLE>',
      controls: [
        { id: 'param1', label: '...', type: 'range', min: ..., max: ..., step: ..., value: ... },
        { id: 'mode', label: '...', type: 'select', options: ['Option A', 'Option B'], value: 'Option A' },
        { id: 'flag', label: '...', type: 'check', value: true }
      ], // ONLY 'range', 'select', or 'check' — NEVER 'checkbox'; use `id:` — NEVER `key:`
      build() { /* populate `content` with bright emissive/standard materials and initialize `this.meshRefs` */ },
      update() { /* read `const st = this.state;`, update 3D meshes, draw `chartEl` using `chartEl.width` & `chartEl.height`, call `setHud(...)` */ },
      tick(dt) { /* optional smooth animation */ },
      lesson: `<p>Concise HTML summary of governing equations, physical intuition, and limiting cases.</p>`,
      quiz: [
        { q: '...', options: ['A', 'B', 'C', 'D'], answer: 0 }
      ] // 3 items using `answer: 0..3` (NEVER `correct:`)
"""

MODULES = [
    (
        "intro_electrodynamics",
        "6-1 Introduction to Electrodynamics & Lorentz Force",
        """Build Section 6-1: Introduction to Electrodynamics (Kraus & Fleisch Ch. 6).
Physics & Equations:
  - Total Lorentz force on a moving charge q: F = F_e + F_m = q E + q (v x B), where F_e = q E acts parallel/antiparallel to E (does work, changes kinetic energy) and F_m = q (v x B) acts perpendicular to both v and B (changes direction, does zero work).
  - Velocity selector (Wien filter) balance condition when E and B are orthogonal (E = E_y y_hat, B = B_z z_hat, v = v_x x_hat): F_y = q(E_y - v_x B_z) = 0 => v_sel = E / B.
  - Physical constants: e = 1.60217663e-19 C, m_e = 9.1093837e-31 kg, m_p = 1.67262192e-27 kg.
Controls:
  - particle: select ['Electron (-e)', 'Proton (+e)'], default 'Electron (-e)'
  - E_kVm: range 0 to 50 step 1 default 20 (Electric field E_y in kV/m)
  - B_mT: range 0 to 50 step 1 default 10 (Magnetic flux density B_z in mT)
  - v_kms: range 200 to 5000 step 100 default 2000 (Initial speed v_x in km/s)
  - animate: check default true
3D Visuals in `content`:
  - Parallel capacitor plates (top/bottom) generating vertical E_y field arrows, and Helmholtz-style magnetic pole rings/coils generating z-directed B_z field arrows.
  - Glowing charged particle sphere tracing a luminous trajectory tube through the crossed E and B region, plus three distinct force arrows attached to the particle: F_e (amber), F_m (cyan), and net F_total (emerald).
2D `chartEl` Plot:
  - Plot transverse deflection y(x) across the interaction region x in [0, L] (L = 0.20 m), comparing pure E deflection, pure B deflection, and combined E x B deflection (showing a flat straight-line pass-through when v = E/B).
HUD:
  - Title: 'Lorentz Force & Crossed-Field Balance'
  - LaTeX: `\\mathbf{F} = q(\\mathbf{E} + \\mathbf{v}\\times\\mathbf{B}),\\quad v_{\\mathrm{sel}} = \\frac{E}{B}`
  - Rows: F_e (fN), F_m (fN), Net F_y (fN), Selector v_sel = E/B (km/s), Exit Deflection y (mm).
Lesson & Quiz:
  - HTML lesson contrasting electrostatic force (changes speed/energy) vs. magnetic force (always perpendicular to v, zero work) and the Wien velocity selector.
  - 3 conceptual MCQs with `answer: 0..3`.""",
    ),
    (
        "charged_particles_efield",
        "6-2 Charged Particles Moving in Electric Fields",
        """Build Section 6-2: Charged Particles Moving in Electric Fields (Kraus & Fleisch Ch. 6).
Physics & Equations:
  - Uniform electric field E = -V_a / d between parallel plates separated by d with accelerating potential V_a.
  - Acceleration a = q E / m; kinetic energy gained from rest across potential V_a: (1/2) m v^2 = |q| V_a => v = sqrt(2 |q| V_a / m) (non-relativistic) and relativistic Lorentz factor gamma = 1 + |q| V_a / (m c^2), v_rel = c sqrt(1 - 1/gamma^2).
  - Oblique launch at angle theta_0 with initial speed v_0 in uniform transverse E_y: parabolic trajectory x(t) = v_0 cos(theta_0) t, y(t) = v_0 sin(theta_0) t + (1/2)(q E_y / m) t^2.
Controls:
  - particle: select ['Electron (-e)', 'Proton (+e)', 'Alpha (+2e)'], default 'Electron (-e)'
  - Va_kV: range 0.5 to 50 step 0.5 default 5.0 (Accelerating voltage V_a in kV)
  - angle_deg: range -45 to 45 step 5 default 20 (Launch angle theta_0 in deg)
  - Ey_kVm: range -40 to 40 step 2 default -15 (Transverse field E_y in kV/m)
3D Visuals in `content`:
  - Emitter gun assembly on the left, perforated anode grid, parallel deflecting plates with vertical E_y field arrows, and a glowing particle beam tracing the exact parabolic arc through space with velocity and acceleration vectors.
2D `chartEl` Plot:
  - Plot normalized speed v/c vs. accelerating voltage V_a (0 to 100 kV), comparing the classical parabolic curve v = sqrt(2|q|V_a/m) against the relativistic curve v_rel = c sqrt(1 - 1/gamma^2), with a cursor marking the current V_a.
HUD:
  - Title: 'Particle Acceleration & Parabolic Motion in E'
  - LaTeX: `\\frac{1}{2}mv^2 = |q|V_a,\\quad y(x) = x\\tan\\theta_0 + \\frac{q E_y x^2}{2 m v_0^2 \\cos^2\\theta_0}`
  - Rows: Classical v (km/s), Relativistic v (km/s), Kinetic Energy (keV), Lorentz gamma, Acceleration |a| (m/s^2).
Lesson & Quiz:
  - HTML lesson covering energy conservation in electrostatic potentials, electron-volt units, parabolic trajectories in uniform E fields, and when relativistic corrections become noticeable for electrons (>10 kV).
  - 3 conceptual MCQs with `answer: 0..3`.""",
    ),
    (
        "crt_electrical_deflection",
        "6-3 The Cathode-Ray Tube (CRT); Electrical Deflection",
        """Build Section 6-3: The Cathode-Ray Tube (CRT); Electrical Deflection (Kraus & Fleisch Ch. 6).
Physics & Equations:
  - Electrons accelerated through anode potential V_a enter parallel deflection plates of length l and spacing d with axial velocity v_x = sqrt(2 e V_a / m_e).
  - Transverse acceleration inside plates: a_y = e V_d / (m_e d), transit time t_1 = l / v_x, exit slope tan(alpha) = v_y / v_x = (V_d l) / (2 d V_a).
  - Apparent origin of deflected beam is at the center of the deflection plates (l/2 from exit).
  - Screen deflection at distance L from plate center to phosphor screen: D_e = (L l V_d) / (2 d V_a).
  - Electrostatic deflection sensitivity S_e = D_e / V_d = (L l) / (2 d V_a) (in mm/V).
Controls:
  - Va_V: range 500 to 5000 step 100 default 2000 (Anode voltage V_a in V)
  - Vd_V: range -150 to 150 step 5 default 60 (Deflection plate voltage V_d in V)
  - plate_l_cm: range 1.5 to 5.0 step 0.25 default 3.0 (Plate length l in cm)
  - plate_d_cm: range 0.5 to 2.0 step 0.1 default 1.0 (Plate separation d in cm)
  - screen_L_cm: range 10 to 30 step 1 default 20 (Center-to-screen distance L in cm)
3D Visuals in `content`:
  - Translucent glass CRT envelope, heated cathode & accelerating anode rings, horizontal/vertical deflection plates with live voltage color coding, glowing electron beam bending parabolically between plates and travelling straight to a luminous phosphor screen spot, plus a dashed line projecting backward to the plate center.
2D `chartEl` Plot:
  - Plot screen deflection D_e (mm) vs. deflection voltage V_d (-150 V to +150 V) for the current V_a alongside a reference curve at V_a = 1000 V, highlighting linear deflection sensitivity S_e.
HUD:
  - Title: 'CRT Electrostatic Deflection'
  - LaTeX: `D_e = \\frac{L\\,l\\,V_d}{2\\,d\\,V_a},\\quad S_e = \\frac{D_e}{V_d} = \\frac{L\\,l}{2\\,d\\,V_a}`
  - Rows: Beam speed v_x (Mm/s), Exit angle alpha (deg), Screen deflection D_e (mm), Sensitivity S_e (mm/V).
Lesson & Quiz:
  - HTML lesson explaining why the deflected electron beam appears to originate from the geometric center of the deflection plates, why D_e is independent of e/m (since e/m cancels between acceleration and deflection), and how V_a trades brightness for sensitivity.
  - 3 conceptual MCQs with `answer: 0..3`.""",
    ),
    (
        "charged_particles_bfield",
        "6-4 Charged Particles Moving in a Static Magnetic Field (Radius & Gyrofrequency)",
        """Build Section 6-4: Charged Particles Moving in a Static Magnetic Field — Particle Radius & Gyrofrequency (Kraus & Fleisch Ch. 6).
Physics & Equations:
  - Magnetic force F_m = q (v x B) provides centripetal acceleration m v_perp^2 / R = |q| v_perp B.
  - Cyclotron (gyration) radius: R = (m v_perp) / (|q| B) = (m v sin(alpha)) / (|q| B), where alpha is the pitch angle between v and B.
  - Gyrofrequency (cyclotron angular frequency and Hz): omega_c = |q| B / m, f_c = omega_c / (2 pi) = |q| B / (2 pi m) — independent of particle speed v (non-relativistic).
  - Helical pitch along B: p = v_parallel T_c = (2 pi m v cos(alpha)) / (|q| B).
Controls:
  - particle: select ['Electron (-e)', 'Proton (+e)', 'Deuteron (+e, 2u)'], default 'Electron (-e)'
  - B_mT: range 1 to 100 step 1 default 20 (Magnetic field B_z in mT)
  - v_kms: range 500 to 10000 step 250 default 4000 (Particle speed v in km/s)
  - pitch_deg: range 15 to 90 step 5 default 70 (Pitch angle alpha between v and B in deg)
  - animate: check default true
3D Visuals in `content`:
  - Uniform vertical B_z field arrows throughout a cylindrical volume, a glowing charged particle orbiting along a 3D helical tube (collapsing to a flat circle when pitch_deg = 90), radial centripetal force arrow F_m pointing to the guiding center, and guiding-center axis line.
2D `chartEl` Plot:
  - Dual-trace plot vs. B (1 to 100 mT): cyclotron radius R (mm, log or scaled) and gyrofrequency f_c (MHz), with vertical cursor at current B_mT.
HUD:
  - Title: 'Cyclotron Gyration Radius & Gyrofrequency'
  - LaTeX: `R = \\frac{m v_\\perp}{|q|B},\\quad f_c = \\frac{\\omega_c}{2\\pi} = \\frac{|q|B}{2\\pi m}`
  - Rows: Gyroradius R (mm), Gyrofrequency f_c (MHz), Period T_c (ns), Helical pitch p (mm).
Lesson & Quiz:
  - HTML lesson deriving R = m v_perp / (|q| B) and showing why gyrofrequency f_c depends only on charge-to-mass ratio |q|/m and B (the operating principle of cyclotrons and magnetrons), while v_parallel produces helical motion.
  - 3 conceptual MCQs with `answer: 0..3`.""",
    ),
    (
        "crt_magnetic_deflection",
        "6-5 Cathode-Ray Tube; Magnetic Deflection",
        """Build Section 6-5: Cathode-Ray Tube; Magnetic Deflection (Kraus & Fleisch Ch. 6).
Physics & Equations:
  - Electrons accelerated through V_a (v_x = sqrt(2 e V_a / m_e)) traverse a transverse magnetic field region of axial length l and flux density B.
  - Inside the B-field region, the trajectory is a circular arc of radius R = (m_e v_x) / (e B) = (1/B) sqrt(2 m_e V_a / e).
  - Exit deflection angle: sin(alpha) = l / R => tan(alpha) = l / sqrt(R^2 - l^2) (small-angle approx alpha ~ l / R).
  - Screen deflection at distance L from center of magnetic yoke to screen: D_m = L tan(alpha) approx (L l B) / sqrt(2 m_e V_a / e) = L l B sqrt(e / (2 m_e V_a)).
  - Contrast with electrical deflection: D_m scales as 1/sqrt(V_a) and depends on sqrt(e/m), whereas D_e scales as 1/V_a and is independent of e/m.
Controls:
  - Va_kV: range 1 to 25 step 0.5 default 10 (Anode voltage V_a in kV)
  - B_mT: range -8 to 8 step 0.25 default 3.0 (Yoke magnetic field B in mT)
  - yoke_l_cm: range 2 to 6 step 0.5 default 4.0 (Magnetic yoke length l in cm)
  - screen_L_cm: range 15 to 35 step 1 default 25 (Yoke-center to screen distance L in cm)
3D Visuals in `content`:
  - CRT tube with external saddle/Helmholtz magnetic deflection coils on either side of the neck, vertical B-field arrows inside the yoke region, circular-arc electron trajectory bending horizontally through the yoke and striking the phosphor screen at D_m, plus dashed radius-of-curvature R indicator.
2D `chartEl` Plot:
  - Compare screen deflection vs. anode voltage V_a (1 to 25 kV): magnetic deflection D_m proportional to 1/sqrt(V_a) vs. electrostatic deflection D_e proportional to 1/V_a (normalized at V_a = 5 kV), illustrating why high-voltage TV/radar CRTs use magnetic deflection.
HUD:
  - Title: 'CRT Magnetic Deflection'
  - LaTeX: `R = \\frac{1}{B}\\sqrt{\\frac{2 m_e V_a}{e}},\\quad D_m \\approx \\frac{L\\,l\\,B}{\\sqrt{2 m_e V_a / e}}`
  - Rows: Arc radius R (cm), Deflection angle alpha (deg), Screen deflection D_m (mm), Sensitivity D_m/B (mm/mT).
Lesson & Quiz:
  - HTML lesson explaining circular-arc deflection in a magnetic yoke, why D_m falls off only as V_a^(-1/2) (making magnetic deflection far more efficient at high anode voltages), and why ion burn occurs in magnetically deflected CRTs (heavier ions deflect much less than electrons).
  - 3 conceptual MCQs with `answer: 0..3`.""",
    ),
    (
        "rotary_motor_generator",
        "6-6 Rotary Motor or Generator",
        """Build Section 6-6: Rotary Motor or Generator (Kraus & Fleisch Ch. 6).
Physics & Equations:
  - Rectangular N-turn armature coil of axial length l and width w = 2r rotating at angular speed omega = 2 pi f_rpm / 60 in uniform magnetic flux density B.
  - Generator mode (Faraday induction): flux linkage Lambda(t) = N B A cos(omega t) where A = l w; induced EMF V_emf(t) = -dLambda/dt = N B A omega sin(omega t) = V_peak sin(omega t). With load R_L and coil resistance R_c, current I(t) = V_emf(t) / (R_L + R_c), back-torque T_drag = N I A B sin(omega t).
  - Motor mode (Lorentz torque): current I fed into coil produces instantaneous torque T(t) = N I A B sin(theta) (or with commutator, rectified unidirectional torque T_avg = (2/pi) N I A B), with back-EMF V_back = N B A omega sin(theta).
Controls:
  - mode: select ['AC Generator (Slip Rings)', 'DC Motor (Commutator)'], default 'AC Generator (Slip Rings)'
  - B_T: range 0.1 to 1.5 step 0.05 default 0.6 (Stator field B in Tesla)
  - N_turns: range 10 to 200 step 10 default 50 (Coil turns N)
  - rpm: range 100 to 3000 step 100 default 1200 (Shaft speed in RPM)
  - I_or_R: range 1 to 20 step 1 default 10 (Load R_L in ohms [Gen] or Current I in A [Motor])
  - animate: check default true
3D Visuals in `content`:
  - North (red) and South (blue) curved stator pole pieces with uniform horizontal B-field arrows, rotating copper armature loop on a central shaft, slip rings or split-ring commutator brushes, tangential Lorentz force arrows on the two active coil conductors, and output bulb/meter indicator.
2D `chartEl` Plot:
  - Waveform over two revolutions (0 to 720 deg): induced EMF V_emf(theta) (V) and instantaneous torque T(theta) (N*m), showing sinusoidal AC for slip rings vs. rectified DC waveform for commutator mode.
HUD:
  - Title: 'Rotary Electromechanical Energy Conversion'
  - LaTeX: `\\mathcal{E}(t) = N B A \\omega \\sin(\\omega t),\\quad \\tau(t) = N I A B \\sin\\theta`
  - Rows: Peak EMF V_peak (V), Angular speed omega (rad/s), Peak/Avg Torque (N*m), Electrical Power (W).
Lesson & Quiz:
  - HTML lesson connecting Faraday's law (generator EMF) and Lorentz force (motor torque) as dual aspects of the same machine, explaining back-EMF in motors and Lenz-law braking torque in generators.
  - 3 conceptual MCQs with `answer: 0..3`.""",
    ),
    (
        "linear_motor",
        "6-7 Linear Motor",
        """Build Section 6-7: Linear Motor (Kraus & Fleisch Ch. 6).
Physics & Equations:
  - Sliding conducting bar of length l on parallel rails separated by l in uniform vertical magnetic field B_z, driven by battery voltage V_0 through total circuit resistance R.
  - Starting current at v = 0: I_start = V_0 / R, starting Lorentz force F_start = I_start l B.
  - As bar moves at velocity v, motional back-EMF V_emf = B l v opposes V_0, so net current I(v) = (V_0 - B l v) / R and accelerating force F(v) = I(v) l B = (l B / R)(V_0 - B l v).
  - Equation of motion m dv/dt = F(v) yields exponential approach to terminal (no-load) velocity v_term = V_0 / (B l) with electromechanical time constant tau_m = (m R) / (B^2 l^2): v(t) = v_term (1 - e^(-t / tau_m)).
  - Mechanical power output P_mech = F v = V_emf I, electrical input P_elec = V_0 I, efficiency eta = P_mech / P_elec = v / v_term = V_emf / V_0.
Controls:
  - V0_V: range 5 to 100 step 5 default 24 (Supply voltage V_0 in V)
  - B_T: range 0.2 to 2.0 step 0.1 default 0.8 (Magnetic flux density B in T)
  - rail_l_m: range 0.2 to 1.5 step 0.1 default 0.5 (Rail spacing / bar length l in m)
  - R_ohm: range 0.2 to 5.0 step 0.1 default 1.0 (Total loop resistance R in ohms)
  - mass_kg: range 0.1 to 2.0 step 0.1 default 0.4 (Slider bar mass m in kg)
  - animate: check default true
3D Visuals in `content`:
  - Twin copper rails connected to a DC source block, vertical B-field arrows between the rails, sliding metallic armature bar moving along the rails (wrapping smoothly so motion is continuous), glowing current arrows around the closed loop, and dynamic force arrow F = I l B shrinking as back-EMF grows.
2D `chartEl` Plot:
  - Plot normalized velocity v(t)/v_term and normalized current I(t)/I_start vs. time t (0 to 5 tau_m), showing how current decays as back-EMF rises to equal V_0.
HUD:
  - Title: 'Linear Rail Motor & Back-EMF Dynamics'
  - LaTeX: `F(v) = \\frac{l B}{R}(V_0 - B l v),\\quad v_{\\mathrm{term}} = \\frac{V_0}{B l},\\quad \\tau_m = \\frac{m R}{B^2 l^2}`
  - Rows: Terminal speed v_term (m/s), Start force F_0 (N), Start current I_0 (A), Time constant tau_m (s).
Lesson & Quiz:
  - HTML lesson explaining how back-EMF limits current and sets terminal velocity v_term = V_0/(B l), why mechanical efficiency approaches 100% only near no-load speed (where power transfer approaches zero), and maximum power transfer occurs at v = v_term / 2.
  - 3 conceptual MCQs with `answer: 0..3`.""",
    ),
    (
        "hall_effect_generator",
        "6-8 Hall-Effect Generator",
        """Build Section 6-8: Hall-Effect Generator (Kraus & Fleisch Ch. 6).
Physics & Equations:
  - Conducting or semiconducting slab of width w (along y), thickness t (along z), and length L (along x) carrying current I_x in magnetic field B_z.
  - Charge carriers with drift velocity v_d = I_x / (n q w t) experience magnetic deflection F_m = q (v_d x B_z), accumulating surface charge on the +/- y faces until transverse Hall electric field E_H balances magnetic force: q E_H = q v_d B_z => E_H = v_d B_z.
  - Hall voltage across width w: V_H = E_H w = (I_x B_z) / (n q t) = (R_H I_x B_z) / t, where Hall coefficient R_H = 1 / (n q) (negative for n-type electrons, positive for p-type holes).
  - Notice V_H is independent of slab width w for fixed current I_x, and inversely proportional to thickness t and carrier density n (why doped semiconductors produce mV-level Hall voltages vs. nV in copper).
Controls:
  - material: select ['n-Type Semiconductor (e-)', 'p-Type Semiconductor (h+)', 'Copper Metal (e-)'], default 'n-Type Semiconductor (e-)'
  - Ix_mA: range 1 to 100 step 1 default 20 (Control current I_x in mA)
  - B_T: range -1.5 to 1.5 step 0.05 default 0.5 (Magnetic field B_z in T)
  - thick_mm: range 0.05 to 1.0 step 0.05 default 0.2 (Slab thickness t in mm)
3D Visuals in `content`:
  - Semi-transparent Hall bar slab with longitudinal current arrows I_x, vertical B_z field arrows, moving carrier spheres deflecting toward one side face, positive (+) and negative (-) surface charge strips building up on opposite edges, transverse E_H arrows, and a digital voltmeter probe readout across the width.
2D `chartEl` Plot:
  - Plot Hall voltage V_H (mV) vs. magnetic flux density B_z (-1.5 T to +1.5 T) showing linear bipolar response whose slope sign immediately identifies n-type vs. p-type majority carriers.
HUD:
  - Title: 'Hall-Effect Sensor & Carrier Polarity'
  - LaTeX: `V_H = \\frac{R_H I_x B_z}{t} = \\frac{I_x B_z}{n q t},\\quad R_H = \\frac{1}{n q}`
  - Rows: Hall coefficient R_H (m^3/C), Drift speed v_d (m/s), Hall field E_H (V/m), Hall voltage V_H (mV).
Lesson & Quiz:
  - HTML lesson detailing transverse charge buildup, why V_H polarity distinguishes electrons from holes, why thin semiconductor wafers maximize V_H = R_H I_x B_z / t, and applications in Gaussmeters and contactless current sensors.
  - 3 conceptual MCQs with `answer: 0..3`.""",
    ),
    (
        "moving_conductor_bfield",
        "6-9 Moving Conductor in a Static Magnetic Field",
        """Build Section 6-9: Moving Conductor in a Static Magnetic Field (Kraus & Fleisch Ch. 6).
Physics & Equations:
  - Motional electric field experienced by charges inside a conductor moving at velocity v through static B: E_m = v x B.
  - Induced motional EMF along a conductor path C: V_emf = integral_C (v x B) . dl. For a straight rod of length l moving at angle theta relative to v in perpendicular B: V_emf = B l v sin(theta).
  - Equivalently via Faraday's flux rule for a closed loop whose area changes at rate dA/dt = l v sin(theta): V_emf = -dPhi_m/dt = -B (dA/dt).
  - When connected to resistance R, induced current I = V_emf / R creates a magnetic braking force F_mag = I l B sin(theta) opposing v (Lenz's law), requiring mechanical input power P_mech = F_mag v = V_emf^2 / R = P_elec.
Controls:
  - v_ms: range 0 to 30 step 1 default 12 (Conductor velocity v in m/s)
  - B_T: range 0.1 to 2.0 step 0.05 default 0.75 (Static magnetic field B in T)
  - length_m: range 0.2 to 2.0 step 0.1 default 0.8 (Conductor length l in m)
  - angle_deg: range 0 to 90 step 5 default 90 (Angle theta between v and rod orientation in deg)
  - R_ohm: range 0.5 to 10 step 0.5 default 2.0 (Circuit resistance R in ohms)
  - animate: check default true
3D Visuals in `content`:
  - U-shaped stationary conducting track in a vertical static B-field, a sliding rod moving at speed v (at adjustable angle theta), motional field E_m = v x B arrows along the rod, charge separation markers at the rod ends, induced loop current arrows, and opposing Lenz braking force arrow F_mag.
2D `chartEl` Plot:
  - Plot induced EMF V_emf (V) and dissipated power P = V_emf^2 / R (W) vs. velocity v (0 to 30 m/s), illustrating linear EMF scaling and quadratic power scaling with speed.
HUD:
  - Title: 'Motional EMF & Faraday Flux Equivalence'
  - LaTeX: `\\mathcal{E} = \\oint (\\mathbf{v}\\times\\mathbf{B})\\cdot d\\mathbf{l} = -\\frac{d\\Phi_m}{dt} = B l v \\sin\\theta`
  - Rows: Motional field E_m (V/m), Induced EMF (V), Induced Current I (A), Power Dissipated (W).
Lesson & Quiz:
  - HTML lesson proving equivalence between the Lorentz motional field E_m = v x B and Faraday's flux-cutting rule -dPhi_m/dt, charge separation in an open-circuited moving rod, and mechanical-to-electrical power conservation when the circuit is closed.
  - 3 conceptual MCQs with `answer: 0..3`.""",
    ),
    (
        "magnetic_brake",
        "6-10 The Magnetic Brake",
        """Build Section 6-10: The Magnetic Brake (Eddy-Current Braking) (Kraus & Fleisch Ch. 6).
Physics & Equations:
  - Conducting metal disc/plate of conductivity sigma and thickness d moving with speed v through a localized magnetic pole footprint of area A and flux density B.
  - Motional EMF in the pole zone induces circulating eddy currents J = sigma (v x B); dissipated Joule power P_brake = J^2 / sigma * Vol = sigma B^2 A d v^2.
  - Braking drag force F_brake = P_brake / v = (sigma B^2 A d) v = k_b v (viscous magnetic damping proportional to velocity v and B^2).
  - Deceleration equation m dv/dt = -k_b v => v(t) = v_0 e^(-t / tau_b) with braking time constant tau_b = m / k_b = m / (sigma B^2 A d).
  - Stopping distance x_stop = v_0 tau_b = (m v_0) / (sigma B^2 A d). Note: braking force vanishes as v -> 0 (smooth, contact-free, wear-free braking, but requires a mechanical parking lock at rest).
Controls:
  - material: select ['Copper (sigma = 5.96e7 S/m)', 'Aluminum (sigma = 3.77e7 S/m)', 'Brass (sigma = 1.50e7 S/m)'], default 'Copper (sigma = 5.96e7 S/m)'
  - B_T: range 0.1 to 1.5 step 0.05 default 0.6 (Brake magnet field B in T)
  - v0_ms: range 5 to 50 step 1 default 25 (Initial speed v_0 in m/s)
  - thick_mm: range 2 to 15 step 1 default 6 (Disc/plate thickness d in mm)
  - mass_kg: range 1 to 20 step 1 default 5 (Effective moving mass m in kg)
  - animate: check default true
3D Visuals in `content`:
  - Rotating/translating metallic brake disc passing between a C-shaped electromagnet pole gap, vertical B-field arrows in the gap, glowing counter-rotating eddy-current loops on either side of the pole footprint, and a opposing drag force arrow F_brake whose length decays exponentially with speed.
2D `chartEl` Plot:
  - Plot normalized speed v(t)/v_0 = e^(-t/tau_b) and braking power P_brake(t)/P_0 = e^(-2t/tau_b) over time t in [0, 4 tau_b], showing exponential kinetic-energy conversion into heat.
HUD:
  - Title: 'Eddy-Current Magnetic Brake'
  - LaTeX: `F_{\\mathrm{brake}} = (\\sigma B^2 A d)\\,v,\\quad v(t) = v_0 e^{-t/\\tau_b},\\quad \\tau_b = \\frac{m}{\\sigma B^2 A d}`
  - Rows: Damping coeff k_b (N*s/m), Initial drag F_0 (N), Time constant tau_b (s), Stopping dist x_stop (m).
Lesson & Quiz:
  - HTML lesson explaining eddy-current circulation under localized magnet poles, why drag scales with sigma * B^2 * v, why kinetic energy (1/2) m v_0^2 equals total Joule heat integral P_brake dt, and why magnetic brakes never lock wheels at low speed.
  - 3 conceptual MCQs with `answer: 0..3`.""",
    ),
    (
        "ch6_electrodynamics_problems",
        "6-11 Ch. 6 Electrodynamics Problems & Capstone Solver",
        """Build Section 6-11: Chapter 6 Electrodynamics Problems & Capstone Solver (Kraus & Fleisch Ch. 6).
Physics & Equations:
  - Interactive multi-problem solver covering classic Kraus & Fleisch Chapter 6 end-of-chapter problems:
    1. 'Crossed E & B Mass Spectrometer': Ion of mass A*u and charge +e passes through Wien velocity selector v = E/B_1, then enters deflection chamber B_2 and strikes detector at diameter D = 2 R = (2 m E) / (e B_1 B_2).
    2. 'CRT Combined E & B Deflection': Electron accelerated by V_a passes through overlapped E_y and B_y (or crossed E_y, B_z) fields of length l to screen at L: net deflection D_net = D_e + D_m = (L l / (2 V_a))(E_y - B_z sqrt(2 e V_a / m_e)).
    3. 'Cyclotron Dee Accelerator': Protons accelerated across gap voltage V_gap twice per revolution at cyclotron frequency f_c = e B / (2 pi m_p), gaining energy Delta K = 2 e V_gap per turn until reaching extraction radius R_max with final kinetic energy K_max = (e^2 B^2 R_max^2) / (2 m_p).
Controls:
  - problem: select ['Mass Spectrometer (Wien + B2)', 'CRT Combined E & B Deflection', 'Cyclotron Dee Accelerator'], default 'Mass Spectrometer (Wien + B2)'
  - param1: range 1 to 20 step 1 default 12 (Mass number A [u] / Anode V_a [kV] / Gap V_gap [kV])
  - param2: range 0.1 to 2.0 step 0.05 default 0.5 (Field B [T] / Deflection E_y [kV/m] / Dee B [T])
  - param3: range 5 to 50 step 1 default 20 (Selector E [kV/m] / Yoke B_z [mT] / Max radius R_max [cm])
3D Visuals in `content`:
  - Dynamic 3D apparatus adapting to the chosen problem:
    - Mass Spectrometer: collimating slit, Wien filter plates + B_1, semicircular 180-deg deflection chamber in B_2, and detector impact spot at diameter D = 2R.
    - CRT Combined E & B: electron gun, overlapped E and B deflection zone, deflected beam trajectory, and phosphor screen spot.
    - Cyclotron: twin D-shaped hollow electrodes with alternating gap E-field arrows, vertical B-field arrows, and expanding spiral proton trajectory out to extraction radius R_max.
2D `chartEl` Plot:
  - Problem-specific analytical curve across `chartEl.width` x `chartEl.height`:
    - Mass Spectrometer: Impact diameter D (cm) vs. ion mass number A (1 to 24 u).
    - CRT Combined: Net screen deflection D_net (mm) vs. B_z (0 to 50 mT) showing zero-deflection balance point.
    - Cyclotron: Kinetic energy K (MeV) vs. turn number N_turns up to extraction R_max.
HUD:
  - Title: 'Ch. 6 Capstone Problem Solver'
  - LaTeX: `R = \\frac{m v}{|q|B},\\quad f_c = \\frac{|q|B}{2\\pi m},\\quad K_{\\max} = \\frac{q^2 B^2 R_{\\max}^2}{2m}`
  - Rows: 4 key solved quantities tailored to the selected problem (with exact SI/engineering units).
Lesson & Quiz:
  - HTML synthesis connecting Lorentz force, velocity selection, CRT deflection, cyclotron resonance, and electromechanical energy conversion across Chapter 6.
  - 3 conceptual MCQs with `answer: 0..3`.""",
    ),
]


def sanitize_js(txt: str) -> str:
    txt = txt.strip()
    # Strip any leaked reasoning or XML wrapper tags (e.g. <think>...</think>, </answer>)
    txt = re.sub(r"<think>.*?</think>", "", txt, flags=re.S | re.I)
    txt = re.sub(r"</?(?:answer|response|code|output|final)[^>]*>", "", txt, flags=re.I)
    txt = txt.strip()
    # Strip markdown code fences
    txt = re.sub(r"^```[a-zA-Z]*\s*", "", txt)
    txt = re.sub(r"\s*```$", "", txt)
    # Strip <script> wrapper tags
    txt = re.sub(r"^<script[^>]*>\s*", "", txt, flags=re.I)
    txt = re.sub(r"\s*</script>$", "", txt, flags=re.I)
    # Normalize checkbox -> check
    txt = re.sub(r"type:\s*['\"]checkbox['\"]", "type: 'check'", txt)
    # Sanitize raw primes inside LaTeX macros
    txt = re.sub(r"(\\[a-zA-Z]+)''", r"\1^{\\prime\\prime}", txt)
    txt = re.sub(r"(\\[a-zA-Z]+)'(?=[}\s\-\+\*/=^_)])", r"\1^{\prime}", txt)
    return txt.strip()


def verify_html(html: str, expected_ids: list[str]) -> list[str]:
    if ANCHOR not in html:
        raise AssertionError("Missing UI CONTROLLER anchor")
    found_ids = re.findall(r"modules\.push\(\{\s*id:\s*['\"]([^'\"]+)['\"]", html)
    if len(found_ids) != len(set(found_ids)):
        raise AssertionError(f"Duplicate module IDs: {found_ids}")
    for eid in expected_ids:
        if eid not in found_ids:
            raise AssertionError(f"Missing expected module id: {eid}")

    mod_section = html.split("const modules = [];")[1].split(ANCHOR)[0]
    if re.search(r"controls:\s*\[[^\]]*?\bkey\s*:", mod_section, re.S):
        raise AssertionError("Found control using key: instead of id:")
    if re.search(r"type:\s*['\"]checkbox['\"]", mod_section):
        raise AssertionError("Found type: 'checkbox'; must use type: 'check'")
    if "setHud([" in mod_section:
        raise AssertionError("Found 1-arg setHud([...]); must be setHud(title, eqTex, rows)")
    if "this.setHud(" in mod_section:
        raise AssertionError("Found this.setHud(...); must call global setHud(...)")
    if re.search(r"quiz:\s*\[[^\]]*?\bcorrect\s*:", mod_section, re.S):
        raise AssertionError("Found quiz using correct: instead of answer:")
    if "</answer>" in mod_section or "<think>" in mod_section:
        raise AssertionError("Found stray XML/reasoning tag in module JS")

    script_body = html.split('<script type="module">')[1].split("</script>")[0]
    with tempfile.NamedTemporaryFile(suffix=".mjs", mode="w", encoding="utf-8") as tf:
        tf.write(script_body)
        tf.flush()
        res = subprocess.run(["node", "--check", tf.name], capture_output=True, text=True)
        if res.returncode != 0:
            raise AssertionError(f"JS syntax error:\n{res.stderr.strip()}")
    return found_ids


def stream_completion(prompt: str) -> str:
    payload = json.dumps(
        {
            "model": MODEL,
            "messages": [
                {"role": "system", "content": API_CONTRACT},
                {"role": "user", "content": prompt},
            ],
            "temperature": 0.2,
            "max_tokens": 8192,
            "reasoning_effort": "low",
            "reasoning_budget_tokens": 64,
            "stream": True,
        }
    ).encode("utf-8")

    req = urllib.request.Request(
        f"{BASE_URL}/chat/completions",
        data=payload,
        headers={"Content-Type": "application/json", "Authorization": "Bearer local"},
    )
    chunks = []
    tok_count = 0
    t0 = time.time()
    with urllib.request.urlopen(req, timeout=600) as resp:
        for raw_line in resp:
            line = raw_line.decode("utf-8", errors="ignore").strip()
            if not line.startswith("data: "):
                continue
            data = line[6:]
            if data == "[DONE]":
                break
            obj = json.loads(data)
            delta = obj.get("choices", [{}])[0].get("delta", {})
            piece = delta.get("content") or ""
            if piece:
                chunks.append(piece)
                tok_count += 1
                if tok_count % 100 == 0:
                    elapsed = max(time.time() - t0, 1e-3)
                    print(f"  [{tok_count} tok, {tok_count / elapsed:.1f} tok/s]", flush=True)
    return "".join(chunks)


def main() -> None:
    node_ver = subprocess.check_output(["node", "-v"], text=True).strip()
    print(f"Node.js {node_ver}", flush=True)

    os.makedirs(STAGE_DIR, exist_ok=True)
    if not os.path.exists(STAGE_HTML):
        shutil.copy2(LIVE_TARGET, STAGE_HTML)

    html = open(STAGE_HTML, encoding="utf-8").read()
    verify_html(html, [])

    total = len(MODULES)
    expected_ids: list[str] = []

    for idx, (mod_id, mod_title, spec) in enumerate(MODULES, start=1):
        expected_ids.append(mod_id)
        if re.search(rf"id:\s*['\"]{re.escape(mod_id)}['\"]", html):
            print(f"[{idx}/{total}] {mod_id}: SKIP (already verified)", flush=True)
            continue

        prompt = (
            f"Build Module {idx} of {total}:\n"
            f"- id: '{mod_id}'\n"
            f"- title: '{mod_title}'\n\n"
            f"Physics, Visuals, Controls, Lesson & Quiz Specification:\n{spec}\n"
        )

        passed = False
        for attempt in range(1, 6):
            print(f"[{idx}/{total}] {mod_id} (attempt {attempt})...", flush=True)
            t_start = time.time()
            try:
                raw_js = stream_completion(prompt)
                clean_js = sanitize_js(raw_js)
                if "modules.push(" not in clean_js:
                    raise AssertionError("Output missing modules.push(")
                candidate_html = html.replace(ANCHOR, f"{clean_js}\n{ANCHOR}", 1)
                found = verify_html(candidate_html, expected_ids)
                html = candidate_html
                open(STAGE_HTML, "w", encoding="utf-8").write(html)
                shutil.copy2(STAGE_HTML, LIVE_TARGET)
                dt = time.time() - t_start
                print(f"  PASS ({dt:.1f}s): Verified {len(found)} modules {found}", flush=True)
                passed = True
                break
            except Exception as exc:
                dt = time.time() - t_start
                print(f"  FAIL ({dt:.1f}s): {exc}", flush=True)

        if not passed:
            print(f"ERROR: {mod_id} failed all 5 attempts.", flush=True)
            sys.exit(1)

    verify_html(open(LIVE_TARGET, encoding="utf-8").read(), expected_ids)
    print(f"ALL {total} {CHAPTER_LABEL} MODULES GENERATED AND VERIFIED!", flush=True)


if __name__ == "__main__":
    main()