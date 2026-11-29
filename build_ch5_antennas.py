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

SLUG = "em_ch5_antennas"
CHAPTER_LABEL = "CHAPTER 5"
TARGET_FILENAME = "EM-ANTENNAS-CH5.html"
LIVE_TARGET = f"/home/steve/keanapps/{TARGET_FILENAME}"
STAGE_DIR = f"/tmp/{SLUG}_stage"
STAGE_HTML = f"{STAGE_DIR}/{TARGET_FILENAME}"

BASE_URL = "http://192.168.137.1:8080/v1"
MODEL = "deepseek-v4.1-flash"
ANCHOR = "/* === UI CONTROLLER === */"

API_CONTRACT = """You are an expert computational physics & engineering web developer building an interactive 3D/2D WebGL lab in Three.js + 2D HTML5 Canvas + KaTeX.
Output ONLY a single valid JavaScript `modules.push({...});` statement.
No <script> tags, no markdown fences, no prose. Never use raw ' or '' in LaTeX; use \\prime.

Available globals in <script type="module">:
  - `renderer` (THREE.WebGLRenderer), `scene` (THREE.Scene), `camera` (THREE.PerspectiveCamera)
  - `content` (THREE.Group — add all 3D meshes, lines, and groups to `content`)
  - `chartEl` (HTMLCanvasElement 2D — draw analytical plots, radiation polar patterns, or diagrams in a clean top-left inset box e.g. x=16, y=16, w=290, h=210 with dark translucent backdrop so the 3D scene remains visible)
  - `addArrowField(vectors, color = 0x7fd1ff)` where `vectors` is `[{ origin: THREE.Vector3, dir: THREE.Vector3, len?: number }, ...]`
  - `setHud(titleStr, latexEqStr, [{ k: 'label', v: 'value' }, ...])`
  - Required object keys inside `modules.push({ ... })`:
      id: '<MODULE_ID>',
      title: '<SECTION_TITLE>',
      controls: [
        { id: 'param1', label: '...', type: 'range', min: ..., max: ..., step: ..., value: ... },
        { id: 'mode', label: '...', type: 'select', options: ['Option A', 'Option B'], value: 'Option A' },
        { id: 'flag', label: '...', type: 'check', value: true }
      ], // ONLY type: 'range', 'select', or 'check' — NEVER 'checkbox'; use `id:` — NEVER `key:`
      build() { /* populate `content` and initialize mesh references */ },
      update() { /* read `const st = this.state;`, update 3D meshes, draw `chartEl`, call `setHud(...)` */ },
      tick(dt) { /* optional time-harmonic animation */ },
      lesson: `<p>Concise HTML summary of governing equations, physical intuition, and limiting cases.</p>`,
      quiz: [
        { q: '...', options: ['A', 'B', 'C', 'D'], answer: 0 }
      ] // 2-3 items using `answer: 0..3` (NEVER `correct:`)
"""

MODULES = [
    (
        "intro_radiation_principles",
        "5-1 Introduction to Antennas & Radiation",
        """Model how accelerated charges on a time-harmonic conductor launch a detached spherical electromagnetic wave from a guided transmission-line mode into free space.
Controls:
- `freq_MHz` (range 50..1000, step 10, value 300): Frequency f (MHz)
- `I0` (range 0.5..5.0, step 0.1, value 2.0): Feed current amplitude I0 (A)
- `mode` (select: ['Transmitting (Tx)', 'Receiving (Rx)'], value 'Transmitting (Tx)'): Reciprocity mode
- `animate` (check, true): Animate spherical wave shells
Physics & Equations:
- Free-space speed c = 2.998e8 m/s, wavelength lambda = c / f, wave number beta = 2*pi / lambda, intrinsic impedance Z0 = 376.73 ohms.
- Radiation condition: E_theta proportional to (sin(theta) / r) * cos(omega*t - beta*r) for r >> lambda, while induction terms decay as 1/r^2 and 1/r^3.
- By reciprocity, transmitting directional pattern equals receiving effective-aperture pattern.
3D Scene & 2D Chart:
- Render a center-fed two-wire flared feed transitioning into expanding spherical wavefront rings in `content`, plus transverse E_theta (orange 0xff5533) and H_phi (blue 0x33aaff) arrows via `addArrowField` (moving outward in Tx mode, inward in Rx mode).
- On `chartEl` top-left inset, plot 1/r (radiation) vs 1/r^2 and 1/r^3 (near-field induction) radial decay curves.
HUD:
- Equation: `E_\\theta(r,\\theta,t) \\propto \\frac{\\sin\\theta}{r}\\cos(\\omega t - \\beta r),\\quad Z_0 = \\sqrt{\\frac{\\mu_0}{\\varepsilon_0}} \\approx 377\\,\\Omega`
- Rows: lambda (m), beta (rad/m), far-field Z_w (ohms), Mode (Tx/Rx reciprocity).""",
    ),
    (
        "basic_antenna_parameters",
        "5-2 Basic Antenna Parameters",
        """Interactive 3D & 2D exploration of radiation intensity U(theta,phi), beam solid angle Omega_A, directivity D, gain G, and effective aperture A_e.
Controls:
- `n_exp` (range 1..12, step 0.5, value 2): Pattern directivity exponent n in U(theta) = U_max * sin^n(theta)
- `eta_rad` (range 0.2..1.0, step 0.02, value 0.90): Radiation efficiency eta_rad
- `freq_GHz` (range 0.5..10.0, step 0.1, value 2.4): Frequency f (GHz)
- `show_omega_a` (check, true): Show equivalent beam solid angle cone Omega_A
Physics & Equations:
- Normalized power pattern P_n(theta) = sin^n(theta). Numerical integration over theta in [0, pi]: Omega_A = 2*pi * integral_0^pi sin^(n+1)(theta) d_theta.
- Directivity D = 4*pi / Omega_A, D_dBi = 10*log10(D).
- Gain G = eta_rad * D, G_dBi = 10*log10(G).
- Effective aperture A_e = (lambda^2 / (4*pi)) * G.
- Half-Power Beamwidth (HPBW): 2 * arccos(0.5^(1/n)) in degrees (from broadside theta=90 deg).
3D Scene & 2D Chart:
- Build a color-mapped 3D spherical radiation pattern mesh r(theta,phi) = 2.6 * P_n(theta) around the origin in `content`, plus a translucent equivalent uniform-gain cone of solid angle Omega_A when `show_omega_a` is checked.
- On `chartEl`, draw a 2D polar elevation cut of P_n(theta) with -3 dB HPBW markers.
HUD:
- Equation: `D = \\frac{4\\pi}{\\Omega_A},\\quad G = \\eta_{\\mathrm{rad}} D,\\quad A_e = \\frac{\\lambda^2}{4\\pi}G`
- Rows: Omega_A (sr), Directivity D (linear & dBi), Gain G (linear & dBi), HPBW (deg), A_e (cm^2).""",
    ),
    (
        "antenna_arrays_binomial_uniform",
        "5-3 Arrays: Point Sources, Pattern Multiplication & Binomial",
        """Cover Kraus & Fleisch Section 5-3: Two Isotropic Point Sources, Pattern Multiplication, Binomial Array, and Linear Arrays of n Isotropic Point Sources of Equal Amplitude and Spacing.
Controls:
- `array_type` (select: ['Two Isotropic Sources', 'Uniform Linear Array (ULA)', 'Binomial Array (No Sidelobes)'], value 'Uniform Linear Array (ULA)'): Array architecture
- `n_elem` (range 2..10, step 1, value 5): Number of elements n
- `d_lambda` (range 0.15..1.50, step 0.05, value 0.50): Element spacing d / lambda
- `delta_deg` (range -180..180, step 5, value 0): Progressive phase shift delta (deg)
- `elem_pat` (check, true): Apply dipole element pattern sin(theta) (Pattern Multiplication)
Physics & Equations:
- Progressive phase psi = (2*pi * d_lambda) * cos(theta) + delta_rad.
- Two sources: |AF| = |cos(psi / 2)|.
- Uniform Linear Array (ULA): |AF| = |sin(n * psi / 2) / (n * sin(psi / 2))|.
- Binomial Array: weights w_k = C(n-1, k) (Pascal's triangle), giving |AF| = |cos(psi / 2)|^(n-1) with zero sidelobes when d <= lambda/2.
- Pattern Multiplication: E_total(theta) = E_element(theta) * AF(theta), where E_element(theta) = sin(theta) if `elem_pat` is true else 1.
3D Scene & 2D Chart:
- Render n glowing array element spheres along the z-axis spaced by d/lambda, plus the 3D revolved radiation lobe |E_total(theta)|^2 in `content`.
- On `chartEl`, plot normalized Array Factor |AF(theta)| and total pattern |E_total(theta)| vs angle theta (0..180 deg) showing main-lobe steering and sidelobe suppression in Binomial mode.
HUD:
- Equation: `E_{\\mathrm{total}}(\\theta) = E_{\\mathrm{elem}}(\\theta)\\cdot\\mathrm{AF}(\\psi),\\quad \\psi = \\beta d\\cos\\theta + \\delta`
- Rows: Elements n, Spacing d/lambda, Main beam theta_0 (deg), Peak Sidelobe Level (dB).""",
    ),
    (
        "retarded_potentials",
        "5-4 Retarded Potentials",
        """Visualize scalar potential V(r,t) and magnetic vector potential A(r,t) evaluated at retarded time t_r = t - R/c due to finite propagation speed c.
Controls:
- `freq_MHz` (range 50..600, step 10, value 200): Source frequency f (MHz)
- `I0` (range 0.5..5.0, step 0.1, value 2.5): Current amplitude I0 (A)
- `R_obs` (range 0.5..6.0, step 0.1, value 3.0): Observation distance R (m)
- `animate` (check, true): Animate retarded wave propagation
Physics & Equations:
- Retarded time t_r = t - R / c, propagation delay tau_d = R / c (ns), electrical phase delay beta * R (rad and deg).
- Magnetic vector potential for z-directed current element I0*dl: A_z(R, t) = (mu_0 * I0 * dl / (4*pi*R)) * cos(omega*(t - R/c)).
- Lorenz gauge relation: nabla dot A + mu_0 * eps_0 * (dV/dt) = 0; E = -nabla V - dA/dt, B = nabla x A.
3D Scene & 2D Chart:
- Render a vertical oscillating source dipole at the origin, concentric expanding retarded-potential wavefront spheres, an observation probe sphere at distance R_obs, and A_z arrows along the radial path.
- On `chartEl`, plot instantaneous source current I(t) vs retarded potential A_z(R_obs, t) illustrating the time lag tau_d = R/c.
HUD:
- Equation: `\\mathbf{A}(\\mathbf{r},t) = \\frac{\\mu_0}{4\\pi}\\int \\frac{\\mathbf{J}(\\mathbf{r}^{\\prime}, t - R/c)}{R}\\,dv^{\\prime}`
- Rows: Delay tau_d = R/c (ns), Electrical length R/lambda, Phase lag beta*R (deg), |A_z| (nWb/m).""",
    ),
    (
        "short_dipole_radiation_resistance",
        "5-5 Short Dipole Antenna & Radiation Resistance",
        """Model the Hertzian / short dipole (l << lambda), its far-field E_theta and H_phi, directivity D = 1.5, and radiation resistance R_r.
Controls:
- `l_lambda` (range 0.01..0.15, step 0.005, value 0.05): Electrical length l / lambda
- `I0` (range 0.5..10.0, step 0.5, value 2.0): Terminal current I0 (A)
- `current_dist` (select: ['Uniform (Hertzian)', 'Triangular (Center-Fed Short)'], value 'Triangular (Center-Fed Short)'): Current profile
- `animate` (check, true): Animate radiated fields
Physics & Equations:
- Uniform current: R_r = 80 * pi^2 * (l/lambda)^2 ohms; Triangular current (effective length l_eff = l/2): R_r = 20 * pi^2 * (l/lambda)^2 ohms.
- Radiated power P_rad = 0.5 * I0^2 * R_r.
- Far-field pattern P_n(theta) = sin^2(theta), Directivity D = 1.5 (1.76 dBi), HPBW = 90 deg.
- Far-field amplitude at r = 100 m: |E_theta| = (Z0 * beta * I0 * l_eff * sin(theta)) / (4*pi*r).
3D Scene & 2D Chart:
- Render the short z-axis dipole conductor with current-distribution color/thickness, the classic doughnut/torus 3D radiation pattern r(theta) = 2.6 * sin^2(theta), and E_theta / H_phi field vectors via `addArrowField`.
- On `chartEl`, plot R_r (ohms) vs l/lambda for both Uniform and Triangular current distributions with the active operating point highlighted.
HUD:
- Equation: `R_r = 80\\pi^2\\left(\\frac{l_{\\mathrm{eff}}}{\\lambda}\\right)^2,\\quad E_\\theta = \\frac{j Z_0 \\beta I_0 l_{\\mathrm{eff}}\\sin\\theta}{4\\pi r}e^{-j\\beta r}`
- Rows: l / lambda, R_r (ohms), P_rad (W), Directivity D (1.50 / 1.76 dBi), HPBW (90.0 deg).""",
    ),
    (
        "half_three_half_wave_dipoles",
        "5-6 Pattern & Radiation Resistance of λ/2 and 3λ/2 Dipoles",
        """Compare thin center-fed linear dipoles of arbitrary length L/lambda, highlighting the half-wave dipole (L = 0.5*lambda) and 3*lambda/2 dipole (L = 1.5*lambda).
Controls:
- `preset` (select: ['Half-Wave (L = 0.5 λ)', 'Full-Wave (L = 1.0 λ)', '3λ/2 Dipole (L = 1.5 λ)', 'Custom L/λ'], value 'Half-Wave (L = 0.5 λ)'): Dipole preset
- `L_lambda` (range 0.25..2.00, step 0.05, value 0.50): Dipole length L / lambda
- `show_current` (check, true): Show standing-wave sinusoidal current I(z) along dipole
Physics & Equations:
- Sinusoidal current distribution: I(z) = I_m * sin(beta*(L/2 - |z|)).
- Far-field normalized pattern: F(theta) = |[cos((pi * L_lambda)*cos(theta)) - cos(pi * L_lambda)] / sin(theta)| (with F(0)=F(pi)=0).
- Numerical integration of P_rad = (Z0 / (4*pi)) * I_m^2 * integral_0^pi F^2(theta)*sin(theta) d_theta gives radiation resistance R_r = 2 * P_rad / I_in^2 (at L=0.5*lambda: R_r = 73.1 ohms, D = 1.64 = 2.15 dBi, HPBW = 78 deg; at L=1.5*lambda: R_r = 105.5 ohms, 3 lobes with nulls at cos(theta) = +/- 1/3).
3D Scene & 2D Chart:
- Render the dipole along z with a 3D sinusoidal current envelope curve I(z), plus the 3D revolved radiation pattern |F(theta)|^2 (showing single doughnut at lambda/2 and multi-lobe cloverleaf at 3*lambda/2).
- On `chartEl`, draw the 2D polar elevation pattern |F(theta)| comparing L/lambda against the lambda/2 reference dashed curve.
HUD:
- Equation: `F(\\theta) = \\frac{\\cos\\left(\\frac{\\beta L}{2}\\cos\\theta\\right) - \\cos\\left(\\frac{\\beta L}{2}\\right)}{\\sin\\theta}`
- Rows: Length L/lambda, R_r (ohms), Directivity D (linear & dBi), Number of Lobes.""",
    ),
    (
        "broadside_endfire_arrays",
        "5-7 Broadside & End-Fire Arrays",
        """Analyze Kraus & Fleisch Section 5-7: Broadside Array (delta = 0) vs. Ordinary End-Fire (delta = -beta*d) and Hansen-Woodyard Enhanced End-Fire arrays of N elements.
Controls:
- `steer_mode` (select: ['Broadside (δ = 0)', 'Ordinary End-Fire (δ = −βd)', 'Hansen-Woodyard End-Fire'], value 'Broadside (δ = 0)'): Array excitation mode
- `N` (range 2..16, step 1, value 8): Number of isotropic elements N
- `d_lambda` (range 0.15..1.00, step 0.05, value 0.50): Element spacing d / lambda
Physics & Equations:
- Array length L = (N - 1)*d.
- Broadside (delta = 0): max at theta = 90 deg, first nulls at cos(theta_n) = +/- lambda / (N*d), HPBW_deg approx 50.8 / (N * d_lambda), Directivity D approx 2 * N * d_lambda.
- Ordinary End-Fire (delta = -beta*d): max at theta = 0 deg, HPBW_deg approx 2 * arccos(1 - 1.391/(pi * N * d_lambda)) * 180/pi, Directivity D approx 4 * N * d_lambda.
- Hansen-Woodyard End-Fire (delta = -(beta*d + pi/N)): increased directivity D approx 7.2 * N * d_lambda at cost of higher sidelobes.
3D Scene & 2D Chart:
- Render the N-element array along z with phase-colored element spheres and the 3D pencil/fan beam pattern in `content`.
- On `chartEl`, plot normalized Array Factor in dB (0 to -30 dB) vs angle theta (0..180 deg) showing beamwidth narrowing as N increases.
HUD:
- Equation: `\\mathrm{HPBW}_{\\mathrm{broadside}} \\approx \\frac{50.8^\\circ}{N d/\\lambda},\\quad D_{\\mathrm{broadside}} \\approx \\frac{2 N d}{\\lambda}`
- Rows: Array Length L/lambda, Phase delta (deg), HPBW (deg), Directivity D (linear & dBi).""",
    ),
    (
        "fields_half_wave_dipole",
        "5-8 Near & Far Fields of λ/2 Dipole Antenna",
        """Visualize the complete near-field and far-field structure (E_theta, E_r, H_phi) of a half-wave (lambda/2) dipole from reactive near zone into Fraunhofer far field.
Controls:
- `r_lambda` (range 0.10..3.00, step 0.05, value 0.40): Observation shell radius r / lambda
- `theta_deg` (range 5..175, step 5, value 60): Polar observation angle theta (deg)
- `I0` (range 0.5..5.0, step 0.1, value 1.0): Feed current I0 (A)
- `animate` (check, true): Animate E & H field vectors
Physics & Equations:
- Exact sinusoidal half-wave dipole fields (beta = 2*pi/lambda, L = lambda/2):
  H_phi = (j * I0 / (2*pi*r*sin(theta))) * [cos((pi/2)*cos(theta))] * exp(-j*beta*r)
  E_theta = (j * Z0 * I0 / (2*pi*r*sin(theta))) * [cos((pi/2)*cos(theta))] * exp(-j*beta*r)
  E_r = (j * Z0 * I0 / (2*pi*r^2)) * [sin((pi/2)*cos(theta)) / (beta*r) - cos(theta)*cos((pi/2)*cos(theta)) / sin^2(theta)] (near-field radial component decaying faster than 1/r).
- Phase angle between E_theta and H_phi approaches 0 deg in far field (r >> lambda), yielding purely real outward Poynting power.
3D Scene & 2D Chart:
- Render the lambda/2 dipole along z, a translucent observation sphere of radius r_lambda, and 3D field vectors E_theta (orange), E_r (green radial), and H_phi (blue azimuthal) around the observation shell via `addArrowField`.
- On `chartEl`, plot |E_theta|, |E_r|, and |H_phi|*Z0 vs r/lambda showing reactive E_r dominance at small r and convergence to far-field TEM impedance Z0 for r > lambda.
HUD:
- Equation: `E_\\theta = \\frac{j Z_0 I_0}{2\\pi r}\\frac{\\cos\\left(\\frac{\\pi}{2}\\cos\\theta\\right)}{\\sin\\theta}e^{-j\\beta r},\\quad \\frac{E_\\theta}{H_\\phi} \\xrightarrow{r\\gg\\lambda} Z_0`
- Rows: r / lambda, |E_theta| (V/m), |E_r| (V/m), |H_phi| (mA/m), Wave impedance |E_theta/H_phi| (ohms).""",
    ),
    (
        "antenna_types_catalog",
        "5-9 Antenna Types: Loops, Horns, Reflectors, Yagi, Helical, Patch & FSS",
        """Comprehensive interactive 3D geometry & performance explorer covering all Kraus & Fleisch Section 5-9 antenna families.
Controls:
- `antenna_type` (select: ['Loop & Babinet Slot', 'Opened-Out Coaxial (Discone)', 'Opened-Out Two-Conductor (V/Rhombic)', 'Pyramidal Waveguide Horn', 'Flat-Sheet / Corner Reflector', 'Parabolic Dish & Dielectric Lens', 'End-Fire: Yagi-Uda & Axial Helical', 'Broadband: Conical Spiral & Log-Periodic', 'Microstrip Patch Antenna', 'Frequency Selective Surface (FSS)'], value 'Parabolic Dish & Dielectric Lens'): Antenna family
- `size_lambda` (range 0.5..10.0, step 0.25, value 4.0): Characteristic dimension D / lambda (or turns N)
- `eta_ap` (range 0.45..0.85, step 0.05, value 0.65): Aperture / radiation efficiency
Physics & Equations:
- Loop & Slot: Small loop R_r = 31171 * (A/lambda^2)^2 ohms; Babinet slot impedance Z_slot = Z0^2 / (4 * Z_dipole).
- Pyramidal Horn & Parabolic Dish / Lens: Gain G = eta_ap * (pi * D / lambda)^2, HPBW approx 70 / (D / lambda) deg.
- Axial-Mode Helical: Circularly polarized end-fire, G approx 15 * N * S * C^2 / lambda^3 (with C = lambda, S = 0.25*lambda).
- Log-Periodic & Conical Spiral: Frequency-independent geometry scaled by tau = R_(n+1)/R_n.
- Microstrip Patch: Resonant length L approx 0.49 * lambda_0 / sqrt(eps_r), broadside hemispheroidal pattern (G ~ 6-8 dBi).
- FSS: Periodic dipole/slot array reflecting at resonance f_0 and transmitting off-resonance.
3D Scene & 2D Chart:
- Dynamically construct a detailed 3D geometric model in `content` corresponding to the selected `antenna_type` (e.g., parabolic dish + feed horn + focal rays, Yagi boom + driven/reflector/director elements, helical coil + ground plane, pyramidal horn flare, microstrip patch substrate, or periodic FSS grid) together with its 3D radiation main lobe.
- On `chartEl`, display the characteristic radiation pattern or frequency response curve (e.g., FSS bandpass/bandstop S21/S11 or dish gain/beamwidth curve).
HUD:
- Equation: `G = \\eta_a\\left(\\frac{\\pi D}{\\lambda}\\right)^2,\\quad Z_{\\mathrm{slot}} Z_{\\mathrm{dipole}} = \\frac{Z_0^2}{4}`
- Rows: Selected Family, Characteristic Size, Gain G (dBi), HPBW (deg), Polarization.""",
    ),
    (
        "radio_link_friis_formula",
        "5-10 Radio Link and Friis Formula",
        """Interactive Friis transmission equation and wireless link-budget simulator across distance R, frequency f, and antenna gains G_t, G_r.
Controls:
- `Pt_dBm` (range 0..50, step 1, value 30): Transmit power P_t (dBm)
- `Gt_dBi` (range 0..35, step 1, value 15): Transmit antenna gain G_t (dBi)
- `Gr_dBi` (range 0..35, step 1, value 12): Receive antenna gain G_r (dBi)
- `freq_GHz` (range 0.3..30.0, step 0.1, value 2.4): Carrier frequency f (GHz)
- `dist_km` (range 0.1..50.0, step 0.1, value 5.0): Link distance R (km)
Physics & Equations:
- Wavelength lambda = c / f.
- Friis Formula: P_r = P_t * G_t * G_r * (lambda / (4*pi*R))^2.
- Free-Space Path Loss: FSPL_dB = 20*log10(4*pi*R / lambda).
- Received power in dBm: P_r(dBm) = P_t(dBm) + G_t(dBi) + G_r(dBi) - FSPL_dB.
3D Scene & 2D Chart:
- Render Tx tower/dish and Rx tower/dish separated along z with expanding/intercepted Fresnel-zone/wavefront rings and power-flux Poynting arrows in `content`.
- On `chartEl`, draw a step-by-step dBm Link Budget Waterfall bar chart (P_t -> +G_t -> -FSPL -> +G_r -> P_r).
HUD:
- Equation: `P_r = P_t G_t G_r \\left(\\frac{\\lambda}{4\\pi R}\\right)^2,\\quad \\mathrm{FSPL}_{\\mathrm{dB}} = 20\\log_{10}\\left(\\frac{4\\pi R}{\\lambda}\\right)`
- Rows: Wavelength lambda (cm), FSPL (dB), Received Power P_r (dBm), Received Power P_r (pW/nW).""",
    ),
    (
        "antenna_temp_snr_remote_sensing",
        "5-11 Antenna Temperature, SNR & Remote Sensing",
        """Model brightness temperature T_b, antenna noise temperature T_A, system noise temperature T_sys, thermal noise floor N = k_B * T_sys * B, SNR, and Ratios & Decibels.
Controls:
- `T_sky` (range 3..300, step 1, value 25): Main-beam sky/target brightness T_b (K)
- `T_gnd` (range 250..310, step 1, value 290): Ground sidelobe brightness T_gnd (K)
- `beam_eff` (range 0.50..0.99, step 0.01, value 0.85): Main-beam efficiency eta_M
- `T_rx` (range 20..500, step 5, value 110): Receiver noise temperature T_rx (K)
- `BW_MHz` (range 0.1..50.0, step 0.1, value 5.0): Bandwidth B (MHz)
- `Pr_dBm` (range -130..-70, step 1, value -102): Received signal power P_r (dBm)
Physics & Equations:
- Antenna temperature: T_A = eta_M * T_sky + (1 - eta_M) * T_gnd.
- System noise temperature: T_sys = T_A + T_rx (assuming lossless feed at T_0 = 290 K).
- Boltzmann constant k_B = 1.38065e-23 J/K; Noise power N = k_B * T_sys * B, N_dBm = 10*log10(N * 1000).
- Signal-to-Noise Ratio: SNR_dB = P_r(dBm) - N_dBm, linear ratio S/N = 10^(SNR_dB / 10).
3D Scene & 2D Chart:
- Render a remote-sensing radiometer dish scanning above an Earth terrain patch with a blue main-beam cone (weight eta_M) toward sky/target and orange sidelobe cones (weight 1 - eta_M) hitting warm ground.
- On `chartEl`, plot Radiometer Brightness Scan T_A (K) and SNR (dB) across scan angle and bandwidth.
HUD:
- Equation: `T_A = \\frac{1}{\\Omega_A}\\iint T_b(\\theta,\\phi)P_n(\\theta,\\phi)\\,d\\Omega,\\quad \\mathrm{SNR} = \\frac{P_r}{k_B T_{\\mathrm{sys}} B}`
- Rows: T_A (K), T_sys (K), Noise Floor N (dBm), SNR (dB & linear ratio).""",
    ),
    (
        "radar_rcs_doppler_corner",
        "5-12 Radar, RCS, Pulse Doppler & Corner Reflector",
        """Simulate the monostatic Radar Range Equation, Radar Cross-Section (RCS) of targets including the trihedral corner reflector, and Pulse Doppler weather radar velocity/range ambiguity.
Controls:
- `target_type` (select: ['Trihedral Corner Reflector', 'Conducting Sphere', 'Flat Plate (Normal)', 'Weather Rain Cell'], value 'Trihedral Corner Reflector'): Radar target
- `target_size` (range 0.1..2.0, step 0.05, value 0.50): Characteristic size a (m)
- `R_km` (range 1..100, step 1, value 20): Target slant range R (km)
- `v_radial` (range -60..60, step 1, value 25): Radial velocity v_r (m/s, + approaching)
- `PRF_Hz` (range 500..4000, step 100, value 1500): Pulse Repetition Frequency PRF (Hz)
Physics & Equations:
- Operating at S/C-band weather radar f = 5.6 GHz (lambda = 0.0535 m), P_t = 250 kW, G = 42 dBi.
- Trihedral corner reflector RCS: sigma = (4 * pi * a^4) / (3 * lambda^2); Sphere: sigma = pi * a^2; Flat plate: sigma = (4 * pi * a^4) / lambda^2; Weather cell: sigma = 10 m^2 * a^2.
- Radar equation: P_r = (P_t * G^2 * lambda^2 * sigma) / ((4*pi)^3 * R^4).
- Pulse Doppler shift: f_d = 2 * v_r / lambda; Unambiguous range R_max = c / (2 * PRF); Nyquist velocity v_max = lambda * PRF / 4.
3D Scene & 2D Chart:
- Render the rotating radar dish, transmitted & backscattered pulse wavefronts, and a 3D trihedral corner reflector (three mutually orthogonal triangular plates showing triple-bounce retroreflection) or spherical/plate target.
- On `chartEl`, plot Echo Power P_r (dBm) vs Range R (1/R^4 law) and Doppler spectrum spike at f_d.
HUD:
- Equation: `P_r = \\frac{P_t G^2 \\lambda^2 \\sigma}{(4\\pi)^3 R^4},\\quad \\sigma_{\\mathrm{corner}} = \\frac{4\\pi a^4}{3\\lambda^2},\\quad f_d = \\frac{2 v_r}{\\lambda}`
- Rows: Target RCS sigma (m^2 & dBsm), Echo P_r (dBm), Doppler f_d (Hz), R_max / v_max.""",
    ),
    (
        "gps_satellites_relativity",
        "5-13 Global Positioning Satellites & Relativity",
        """Interactive 3D GPS constellation trilateration and Special + General Relativistic clock-rate correction lab (Kraus & Fleisch Section 5-13).
Controls:
- `elev_deg` (range 10..85, step 5, value 45): Constellation elevation angle (deg)
- `rel_corr` (check, true): Apply Relativistic Clock Correction (−38.5 μs/day offset)
- `hours_elapsed` (range 0.5..24.0, step 0.5, value 6.0): Mission time since clock sync (hours)
- `freq_band` (select: ['L1 (1575.42 MHz)', 'L2 (1227.60 MHz)'], value 'L1 (1575.42 MHz)'): GPS carrier
Physics & Equations:
- GPS orbital radius r_sat = 26,560 km (altitude h = 20,180 km above Earth radius R_E = 6,378 km), orbital speed v_sat = 3,874 m/s.
- Special Relativity (time dilation): df_SR / f = -v_sat^2 / (2*c^2) = -8.35e-11 => -7.21 us/day (satellite clock runs slower).
- General Relativity (gravitational blueshift): df_GR / f = (GM/c^2)*(1/R_E - 1/r_sat) = +5.29e-10 => +45.68 us/day (satellite clock runs faster).
- Net relativistic clock rate: +38.47 us/day (+4.4647e-10 fractional offset, factory-tuned from 10.23 MHz to 10.22999999543 MHz).
- Uncorrected position error drift: Delta_R = c * (38.47 us/day) * (hours / 24) = 11.53 km/day * (hours / 24).
3D Scene & 2D Chart:
- Render Earth sphere with observer receiver pin, 4 orbiting GPS satellites with intersecting pseudorange spheres in `content`, and position error halo when `rel_corr` is unchecked.
- On `chartEl`, plot cumulative clock drift (us) and range error (km) over 24 hours showing SR (-7.2 us/d), GR (+45.7 us/d), and Net (+38.5 us/d).
HUD:
- Equation: `\\frac{\\Delta f}{f} = \\frac{\\Delta \\Phi}{c^2} - \\frac{v^2}{2c^2} \\approx +4.465\\times 10^{-10}\\;(+38.5\\,\\mu\\mathrm{s/day})`
- Rows: SR / GR Offset (us/day), Clock Drift (us), Position Error (m or km), L1/L2 Wavelength (cm).""",
    ),
    (
        "far_field_near_field_fourier",
        "5-14 Far Field, Near Field & Fourier Transform",
        """Visualize reactive near-field, radiating Fresnel near-field, and Fraunhofer far-field boundaries (2*D^2/lambda), plus the 1D Aperture-to-Far-Field Fourier Transform.
Controls:
- `D_lambda` (range 2..20, step 0.5, value 8.0): Aperture width D / lambda
- `taper` (select: ['Uniform (sinc pattern)', 'Cosine Taper (low sidelobes)', 'Triangular Taper (sinc^2)'], value 'Uniform (sinc pattern)'): Aperture illumination E_a(x)
- `r_ratio` (range 0.1..1.5, step 0.05, value 1.0): Observer distance r / R_ff
Physics & Equations:
- Reactive near-field boundary: R_1 = 0.62 * sqrt(D^3 / lambda).
- Fraunhofer far-field boundary (pi/8 phase curvature criterion): R_ff = 2 * D^2 / lambda.
- Far-field angular spectrum via Fourier Transform: F(u) = integral_(-D/2)^(D/2) E_a(x) * exp(j * 2*pi * x * u) dx, where u = sin(theta) / lambda.
- Uniform taper yields F(u) = sinc(D * u) with -13.2 dB first sidelobe and HPBW = 50.8 / (D/lambda) deg; Cosine taper drops first sidelobe to -23 dB with wider main beam.
3D Scene & 2D Chart:
- Render the linear aperture of width D/lambda, spherical-to-planar phasefront transition rings out to R_ff = 2*D^2/lambda, and the Fourier-transformed far-field pattern in `content`.
- On `chartEl`, plot both the Aperture Illumination E_a(x) and its Fourier Transform far-field pattern |F(sin theta)| (dB).
HUD:
- Equation: `R_{\\mathrm{ff}} = \\frac{2D^2}{\\lambda},\\quad F(\\sin\\theta) = \\int_{-D/2}^{D/2} E_a(x) e^{j\\beta x \\sin\\theta}\\,dx`
- Rows: Aperture D/lambda, Reactive R_1/lambda, Far-Field R_ff/lambda, HPBW (deg) & First Sidelobe (dB).""",
    ),
    (
        "cellular_systems_earth_air_space",
        "5-15 Earth-Based, Airborne & Spaceborne Cellular Systems",
        """Compare Earth-based terrestrial cellular clusters, High-Altitude Platform (HAP / airborne), and LEO spaceborne multi-beam cellular coverage, frequency reuse, and CIR.
Controls:
- `platform` (select: ['Earth-Based Tower (n = 3.8)', 'Airborne HAP at 20 km (n = 2.4)', 'Spaceborne LEO at 550 km (n = 2.05)'], value 'Earth-Based Tower (n = 3.8)'): Cellular tier
- `cluster_N` (select: ['N = 3 (i=1, j=1)', 'N = 4 (i=2, j=0)', 'N = 7 (i=2, j=1)', 'N = 12 (i=2, j=2)'], value 'N = 7 (i=2, j=1)'): Frequency reuse factor N
- `cell_R_km` (range 0.5..50.0, step 0.5, value 2.0): Cell radius R (km)
Physics & Equations:
- Hexagonal cluster size N = i^2 + i*j + j^2; Co-channel reuse ratio Q = D / R = sqrt(3 * N).
- Carrier-to-Interference Ratio (6 first-tier co-channel interferers): CIR_linear = (D / R)^n / 6 = (3 * N)^(n/2) / 6, CIR_dB = 10 * log10(CIR_linear).
- Slant range & elevation geometry: terrestrial R vs airborne (h = 20 km) vs LEO spaceborne (h = 550 km) multi-beam spot projection.
3D Scene & 2D Chart:
- Render a 3D hexagonal cellular grid on the ground plane color-coded by frequency channel (1..N), highlighting co-channel reuse distance D, plus an elevated airborne HAP or LEO satellite projecting spot beams onto the cells.
- On `chartEl`, plot CIR (dB) vs Cluster Size N (3, 4, 7, 12) comparing terrestrial (n=3.8), airborne (n=2.4), and spaceborne (n=2.05) propagation exponents.
HUD:
- Equation: `N = i^2 + ij + j^2,\\quad \\frac{D}{R} = \\sqrt{3N},\\quad \\mathrm{CIR} \\approx \\frac{(3N)^{n/2}}{6}`
- Rows: Cluster N, Reuse Ratio D/R, Co-channel Dist D (km), CIR (dB).""",
    ),
    (
        "absorption_atmosphere_foliage",
        "5-16 Absorption by Atmosphere & Foliage",
        """Model microwave/mmWave attenuation through Earth's atmosphere (O2 60 GHz & H2O 22.2 GHz resonance lines), rainfall, and vegetation/foliage depth.
Controls:
- `freq_GHz` (range 1..100, step 0.5, value 22.0): Carrier frequency f (GHz)
- `elev_deg` (range 5..90, step 1, value 30): Path elevation angle theta_el (deg)
- `rain_mmh` (range 0..50, step 1, value 5): Rain rate R (mm/hr)
- `foliage_m` (range 0..60, step 1, value 10): Foliage canopy depth d_f (m)
Physics & Equations:
- Specific clear-air atmospheric attenuation gamma_atm(f) = gamma_O2(f) + gamma_H2O(f) in dB/km (modeling the 22.235 GHz water-vapor peak ~0.2 dB/km and the 60 GHz oxygen complex peak ~15 dB/km, with effective scale height h_eff = 6 km).
- Slant atmospheric loss: L_atm = gamma_atm * (6.0 / sin(theta_el)) dB.
- Rain specific attenuation (ITU-R power law): gamma_rain = k * R^alpha dB/km, L_rain = gamma_rain * (4.0 / sin(theta_el)) dB.
- Weissberger / ITU foliage attenuation: L_fol = 0.2 * (f_GHz^0.3) * (d_f^0.6) dB for d_f > 0.
3D Scene & 2D Chart:
- Render a ground terminal transmitting a slant beam through a translucent green foliage canopy layer, a rain cloud layer, and a stratified blue atmospheric shell to a satellite/high-altitude receiver.
- On `chartEl`, plot the full 1-100 GHz Atmospheric + Rain + Foliage Attenuation Spectrum (dB) with a vertical cursor marker at `freq_GHz`.
HUD:
- Equation: `L_{\\mathrm{total}} = \\frac{\\gamma_{\\mathrm{atm}} h_{\\mathrm{atm}} + \\gamma_{\\mathrm{rain}} h_{\\mathrm{rain}}}{\\sin\\theta_{\\mathrm{el}}} + L_{\\mathrm{foliage}}`
- Rows: Clear-Air L_atm (dB), Rain Loss L_rain (dB), Foliage Loss L_fol (dB), Total Excess Loss (dB).""",
    ),
    (
        "ch5_link_radar_array_capstone",
        "5-17 Ch. 5 Link Budget, Radar & Array Capstone Solver",
        """Capstone Chapter 5 synthesis module combining end-to-end wireless link budget (Array Gain + Friis FSPL + Atmospheric/Foliage Loss + System Noise SNR), monostatic radar range margin, and parabolic dish sizing.
Controls:
- `scenario` (select: ['SATCOM Downlink (Ku-Band)', '5G mmWave Urban Microcell', 'S-Band Weather Radar'], value 'SATCOM Downlink (Ku-Band)'): Engineering scenario
- `freq_GHz` (range 1..60, step 0.5, value 12.0): Operating frequency f (GHz)
- `D_dish_m` (range 0.2..5.0, step 0.1, value 1.2): Aperture diameter D (m)
- `R_km` (range 1..1000, step 5, value 550): Link / Radar range R (km)
- `Pt_W` (range 1..500, step 1, value 40): Transmitter power P_t (W)
Physics & Equations:
- Dish / Aperture Gain: G = 0.65 * (pi * D / lambda)^2; HPBW = 70 * lambda / D (deg).
- Wireless Link Mode: P_r = P_t * G_t * G_r * (lambda / (4*pi*R))^2 / L_atm; Thermal noise N = k_B * T_sys * B (T_sys = 150 K, B = 20 MHz); Link Margin = SNR_dB - 10 dB.
- Radar Mode (sigma = 10 m^2): P_r = (P_t * G^2 * lambda^2 * sigma) / ((4*pi)^3 * R^4); SNR_radar = P_r / N.
3D Scene & 2D Chart:
- Render an integrated 3D system overview showing the parabolic aperture, main beam lobe, atmospheric loss layer, and remote target/satellite with live SNR margin color coding (green = closed link, red = link outage).
- On `chartEl`, plot SNR (dB) vs Range R across 0.1*R to 2.0*R showing the 10 dB detection threshold and maximum operational range.
HUD:
- Equation: `\\mathrm{SNR}_{\\mathrm{dB}} = P_{t,\\mathrm{dBm}} + G_t + G_r - \\mathrm{FSPL} - L_{\\mathrm{atm}} - 10\\log_{10}(k_B T_{\\mathrm{sys}} B)`
- Rows: Antenna Gain G (dBi) & HPBW, FSPL (dB), Received P_r (dBm), System SNR & Margin (dB).""",
    ),
]


def sanitize_js(txt: str) -> str:
    txt = txt.strip()
    txt = re.sub(r"<think>[\s\S]*?</think>\s*", "", txt, flags=re.I)
    m_ans = re.search(r"<answer>([\s\S]*?)</answer>", txt, flags=re.I)
    if m_ans:
        txt = m_ans.group(1).strip()
    else:
        txt = re.sub(r"</?answer>\s*", "", txt, flags=re.I)
    txt = re.sub(r"^```[a-zA-Z]*\s*", "", txt)
    txt = re.sub(r"\s*```$", "", txt)
    txt = re.sub(r"^<script[^>]*>\s*", "", txt, flags=re.I)
    txt = re.sub(r"\s*</script>$", "", txt, flags=re.I)
    txt = re.sub(r"type:\s*['\"]checkbox['\"]", "type: 'check'", txt)
    txt = re.sub(r"(\\[a-zA-Z]+)''", r"\1^{\\prime\\prime}", txt)
    txt = re.sub(r"(\\[a-zA-Z]+)'(?=[}\s\-\+\*/=^_)])", r"\1^{\\prime}", txt)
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


def resolve_seed_html() -> str:
    candidates = [
        STAGE_HTML,
        LIVE_TARGET,
        os.path.join(os.getcwd(), TARGET_FILENAME),
        os.path.expanduser(f"~/Downloads/{TARGET_FILENAME}"),
    ]
    for path in candidates:
        if os.path.isfile(path):
            return path
    raise FileNotFoundError(
        f"Could not find {TARGET_FILENAME} in {candidates}. Copy {TARGET_FILENAME} to {LIVE_TARGET} first."
    )


def main() -> None:
    node_ver = subprocess.check_output(["node", "-v"], text=True).strip()
    print(f"Node.js {node_ver}", flush=True)

    os.makedirs(STAGE_DIR, exist_ok=True)
    os.makedirs(os.path.dirname(LIVE_TARGET), exist_ok=True)
    if not os.path.exists(STAGE_HTML):
        seed = resolve_seed_html()
        shutil.copy2(seed, STAGE_HTML)
        if not os.path.exists(LIVE_TARGET):
            shutil.copy2(seed, LIVE_TARGET)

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
            f"Physics, Visuals, Controls, Lesson & Quiz Specification:\n{spec}\n"            f"IMPORTANT: Keep JavaScript concise (<4500 tokens) using compact helper functions so the complete modules.push({{...}}); closes cleanly without truncation.\n"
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
                print(f"  PASS ({dt:.1f}s): PASS: Verified {len(found)} modules {found}", flush=True)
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
