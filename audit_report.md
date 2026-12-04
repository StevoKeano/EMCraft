# HTML Audit Report

Workspace: `/home/steve/keanapps`  
Scope: review HTML apps/files alphabetically, one file at a time.  
Focus: coding bugs, UI/state bugs, math/model bugs, factual or misleading claims, and recommended fixes.

Review order: alphabetical `*.html` files from `/home/steve/keanapps`.

## Progress

- Completed:
  1. `3D-SURFACES.html`
  2. `bigcycle.html`
  3. `bioelectromagnetics.html`
  4. `contextcut_em_kraus_report.html`
  5. `cycle-engine.html`
  6. `cycle_engine.html`
  7. `da_gauss.html`
  8. `dailo_big_cycleCCP.html`
  9. `dailo_big_cycle.html`
  10. `EM-ANTENNAS-CH5.html`
  11. `EM-BIOELECTROMAGNETICS-CH9.html`
- Next:
  12. `em_ch11_numerical.html`

---

## 1/28 — `3D-SURFACES.html`

Status: reviewed.  
Severity: low/medium.

### Coding bugs
- Plotly `sendDataToCloud` reference is outdated/invalid for Plotly 2.x and can fail in cloud button behavior.
- `renderMathInElement` may be referenced without KaTeX/MathJax auto-render being loaded.
- ResizeObserver plus Plotly `responsive: true` can cause redundant resize work or console warnings.

### Factual / model issues
- Supported-function hint understates `math.js` capabilities.
- 3D-surface plot examples are mathematically sound; no major physics/math false claims found.

---

## 2/28 — `bigcycle.html`

Status: reviewed.  
Severity: medium/high.

### Coding bugs
- Real-return formula is inconsistent with displayed Fisher equation. Code uses:
  ```js
  realReturn = st.inflation - st.money_supply
  ```
  while display says `r = i - π`.
- Hidden `#chart-canvas` is still drawn to, wasting CPU and potentially causing confusing layout behavior.
- `show_arrows` cannot recreate arrows after toggling off.
- A new `MutationObserver` is created on module switch without disconnecting the previous observer.
- `emissiveIntensity` is a no-op on `MeshBasicMaterial`.
- `cashRec` and `goldRec` are computed but unused.

### Factual / model issues
- Empire triangle model falsely reports China as the leading power in 2000.
- Module titled “8 Determinants” implements only 6 controls/nodes.
- Historical facts are broadly acceptable: Amsterdam exchange 1602, Wisselbank 1609, Tulip Mania 1637, Bretton Woods 1944, Nixon 1971, Century of Humiliation 1839–1949, Deng 1978, ~97% USD purchasing-power loss since 1913.

---

## 3/28 — `bioelectromagnetics.html`

Status: reviewed.  
Severity: high.

### Coding bugs
- Major arrow-field leak: `addArrowField()` always adds groups directly to `content`, but modules clear unrelated `fieldGroup`, `rayGroup`, or `arrowGroup` and call it again during updates. This leaks meshes while sliders move in modules 3, 4, 6, and 7.
- Module 1: conductivity slider is overridden by tissue presets, making the slider ineffective.
- Chart canvas resize bug: Module 1 and Module 7 cache canvas dimensions during build; after resize, stale dimensions are used for chart drawing.
- Device-pixel-ratio canvas resizing is inconsistent: canvas internal width/height are multiplied, but 2D context transform is not consistently adjusted.
- `buildControls()` is called twice in `loadModule()`, which can overwrite module state and reset controls to defaults.
- Module 2: axon velocity calculations are off by roughly 1000×:
  ```js
  const vUnmy = 1.1 * Math.sqrt(a * 1e6) * 1e-3;
  const vMy = st.myelinated ? 6.0 * (a * 1e6) * 1e-3 : vUnmy;
  ```
- Module 3: fill-factor calculation uses hardcoded visual scene radii, not the physical fiber-radius slider.
- Module 4: ECG lead voltage is displayed as mV but is missing the conductor/distance denominator `4πσr²`.
- Module 6: cleanup loop condition is wrong and can fail if children exceed 200.
- Module 7: SAR vs frequency chart is flat/frequency-independent even though the lesson text says frequency matters.
- `renderMathInElement()` is called, but KaTeX auto-render is not loaded.

### Factual / model issues
- Module 2 title says “Active, Lossless, Shielded, Noiseless Transmission Line,” but the model is a leaky passive cable model.
- Module 3 biologically falsely claims retinal optic fibers are photoreceptor/ganglion fibers behaving as multi-core optical waveguides. Optic nerve fibers are ganglion-cell axons and biological signaling is electrochemical, not optical total internal reflection.
- Module 6 displays MEG amplitude in volts; MEG should be in tesla, and the lesson itself uses `1e-13 T`.
- ICNIRP SAR limits are mislabeled as occupational:
  - Page/quiz calls `0.08 W/kg` whole-body and `2 W/kg` localized occupational limits.
  - These are commonly cited general-public averaged/localized limits.
  - Occupational RF limits are commonly higher, roughly `0.4 W/kg` whole-body and `10 W/kg` localized in older ICNIRP RF guidelines.
- Module 5 “Pacemaker” mode cannot model typical pacemaker pulse ranges because controls start around `100 V` and `1 A`, while pacemaker pulses are typically about `1–5 V`, `~1 mA`, and microjoule-to-millijoule energy.

---

## 4/28 — `contextcut_em_kraus_report.html`

Status: reviewed.  
Severity: low/medium.

### Coding / UI bugs
- Ask Gemini context selectors are copied from simulation pages and do not match this report page:
  - `#moduleSelect`
  - `.mod-btn.active`, also wrong case relative to `.modBtn`
  - `#hud-values`
  - `#hudRows`
  Context therefore mostly falls back to the document title.
- `renderMathInElement()` is used, but KaTeX auto-render is not loaded.
- Selection-pill logic can leave a stale pill visible when selection occurs inside the Gemini box.
- Fetch error handling assumes JSON response bodies; an HTML/text proxy error would throw as a network error.
- Version checker’s dismissed flag suppresses future update checks for the open page even if a newer version appears later.

### Factual / consistency issues
- The report repeatedly references `EM-KRAUS-LAB.html`, but the active workspace file is `EM-Kraus-LAB.html`; only backup filenames use the all-caps form. On case-sensitive Linux, the commands are not directly runnable against the current file.
- Prompt/report says Module 8 chapter is `Kraus Ch. 7`, but current `EM-Kraus-LAB.html` uses `Kraus Ch. 6` for the Maxwell module.
- Report line-number ranges are stale relative to the current file.
- Prompt says Module 10 is about 100 lines, but the reported appended range is 166 lines.
- The sequence is described as complete/successful, but Prompt 4 lacks a verified result badge/line range.

---

## 5/28 — `cycle-engine.html`

Status: reviewed.  
Severity: medium/high.

### Coding bugs
- XSS/markdown sanitizer bypass: `formatRichTextHtml()` protects `$...$` and `$$...$$` math before escaping, escapes everything else, then restores the original math block unchanged at `/home/steve/keanapps/cycle-engine.html:862-879`. A model reply containing HTML inside math delimiters can be inserted as raw HTML.
- The executive-summary thread treats fallback/error summaries as real model history. On worker failure, `runExecutiveSummary()` pushes the local fallback model message into `summaryHistory` at lines `1189-1195`, so later worker prompts receive fake prior Gemini context.
- Changing the summary mode automatically re-runs the summary because `summaryModeSelect` change calls `runExecutiveSummary()` at line `1420`. This can duplicate user/model turns unintentionally.
- Update toast shows on every load until dismissed because `seenSha` starts `null` and is only persisted when dismissed at lines `916-924` and `961-968`.
- `render()` rebuilds the leaf slider table and reattaches listeners on every slider `input` event at lines `1307-1330`. It works, but it causes full table redraw and can interfere with focus/continuous slider interaction.
- `applyCycleJsonUpdate()` can set `activePresetKey = "custom"` when applying JSON weights, but custom weights are not persisted to `localStorage`; reload discards them.

### Factual / model issues
- The UI calls the values “Level Z-score (-3.0 to +3.0)” at line `599`, but the baselines are hardcoded qualitative estimates. They are not derived z-scores from a defined sample mean and standard deviation.
- The sources modal links to credible macro datasets (FRED, IMF, BIS, World Bank, WID, ACLED/GDELT, V-Dem/WJP, SIPRI/WIPO) at lines `670-703`, but the actual `BASELINES` values at lines `806-819` are static estimates with no stated date, normalization, or provenance.
- The “Tail Penalty” rule is a heuristic, not a Dalio formula: stressed cycles count `>= 2`, then negative three-cycle and overall scores are multiplied by `1.15` at lines `1229-1240`. It is defensible as a warning penalty, but should be labeled as an invented stress amplifier.
- `EIGHT_MAP` maps “Financial Center” to Debt/Financial Cycle plus Governance/Rule of Law at lines `821-830`. Dalio’s “financial center” pillar is narrower; governance/rule of law contributes indirectly, but this mapping should be described as a custom aggregation.

### Recommended fixes
- Sanitize/restore only KaTeX-safe math text, or render math through KaTeX without reinserting arbitrary raw HTML.
- Do not add fallback summaries to `summaryHistory`, or mark them as local/system and exclude them from worker context.
- Do not auto-run summary on mode select; update mode and require explicit re-run.
- Persist baseline weights/custom state and show update toast only for genuinely new commits.
- Label all scores as calibrated analyst estimates, not observed z-scores.

---

## 6/28 — `cycle_engine.html`

Status: reviewed.  
Severity: medium.

### Coding bugs
- Same XSS/markdown sanitizer bypass as `cycle-engine.html`: `formatRichTextHtml()` protects `$...$` math, escapes the rest, then restores raw math unchanged at `/home/steve/keanapps/cycle_engine.html:587-606`.
- Wrong metadata link: the info link points to `cycle-engine.html` commit history even though this file is `cycle_engine.html` at line `379`.
- Summary-mode selector re-runs the executive summary automatically on change at line `944`, causing duplicate thread turns.
- Error fallback summaries are pushed into `summaryHistory` at lines `770-776`, so failed worker/local fallback text becomes prior context for later worker requests.
- `applyCycleJsonUpdate()` accepts and assigns arbitrary `BASELINES` with no shape validation at line `905`. A malformed JSON file can crash `render()` because it assumes every baseline has 18-item `level` and `delta` arrays.
- Weight sliders rebuild the entire leaf table on each `input` event at lines `859-879`, which can interrupt dragging/focus.

### Factual / model issues
- Header says values are “Level Z-score (-3.0 to +3.0)” at line `381`, but baselines are illustrative analyst estimates, not normalized z-scores.
- Sources modal correctly says baselines are illustrative at line `433`, but the main UI still presents the numbers as precise levels/momentum. This is acceptable only if framed as a toy model.
- Tail-penalty logic is an invented heuristic: when two or more of three cycles are below `-0.5`, negative three-cycle scores are multiplied by `1.15` at lines `807-811`.
- Same aggregation concern as `cycle-engine.html`: “Financial Center” is represented by Debt/Financial Cycle plus Governance/Rule of Law at lines `550-559`.

### Recommended fixes
- Point the info link to `cycle_engine.html` or make the path data-driven.
- Add shape validation/import sanitization for JSON baselines and weights.
- Avoid pushing fallback summaries into worker history.
- Reuse the shared sanitizer with a safe math renderer or escape/neutralize raw HTML before restoring math blocks.

---

## 7/28 — `da_gauss.html`

Status: reviewed.  
Severity: medium/high.

### Coding / Three.js lifecycle bugs
- Repeated update cleanup is incomplete and can leak GPU resources. Many slider-driven `update()` calls create new Three.js meshes, line geometries, sprite materials, and canvas textures:
  - Module 3 calls `this.lblGrp.clear()` at line `1342`, but `Object3D.clear()` does not dispose sprite materials or `CanvasTexture` maps.
  - Module 4 calls `this.arrows.clear()` and `this.labels.clear()` at lines `1435-1436`, but neither disposes the newly created mesh geometries, mesh materials, sprite materials, or sprite textures.
  - Module 5A calls `this.pts.clear()` at line `1674`, then creates a new `SphereGeometry` and `MeshBasicMaterial` for lattice dots at lines `1675-1684` without disposing the previous ones.
  - Module 5B calls `this.group.clear()` at line `1892`, then creates many planes, nodes, lines, cones, torus rings, and materials in `update()` at lines `1995-2098` without disposal.
  - Module 7 manually pops and disposes geometry/material at lines `2414-2416`, but does not dispose sprite material `map` textures, and sprite labels are rebuilt on every update at lines `2490-2503`.
- `loadModule()` calls `content.clear()` at line `3063` when switching modules, but the file does not consistently traverse old objects and dispose geometries, materials, and textures. Module switching can therefore accumulate GPU resources even if the module update path itself were fixed.
- Module 5A reduction state can become non-canonical for positive definite forms because the algorithm stops when `Math.abs(B) > A` and `A > C` are both false at lines `1691-1700`. It does not enforce the boundary convention `b >= 0` when `A === C`, so a form like `(1, -1, 1)` can be reported as reduced even though the module’s own lesson says positive definite reduced forms require `|b| <= a <= c` with `b >= 0` when `a = c` at line `1864`.
- Module 4 permits selecting the same prime for `p` and `q` at lines `1397-1398`, but quadratic reciprocity is a theorem about distinct odd primes. The code special-cases `p === q` with a zero sign at line `1432` and HUD label at line `1489`; this avoids a crash, but the UI should probably prevent `p === q` or explicitly state that the reciprocity comparison is not defined there.
- Ask Gemini panel is present but header still says `Ask Gemini (EM Lab)` at line `3350`, while this file is the Gauss number-theory lab. The worker URL and context selectors are copied from another app family; context mostly works because the fallback selectors find `#hudRows`, but the label is misleading.

### Math / visualization correctness issues
- Module 4 quadratic-reciprocity root highlights on the `q` ring are tied to the wrong residue test. In `addRingArrows()`, root highlighting is controlled by `ap === 1` at line `1453`, where `ap` is the Legendre symbol `(a/p)`. The ring is then called for `q` with target residue `p % q` at line `1477`. This means green “square-root orbs” on the `q` ring appear only if the unrelated selected residue `a` is a square mod `p`, not when `p` is a square mod `q`. The condition should test solvability of `x^2 ≡ p (mod q)` or check `(k * k) % q === p % q` independently for that ring.
- Module 7 “Gaussian period size” control is mathematically unsafe when the selected period size does not divide `phi(n)`. The controls allow sizes `1` through `8` at lines `2384-2385`, and the code computes `eCount = ceil(phiN / per)` at line `2445`, then partitions primitive roots by stride at lines `2447-2450`. For `n = 7`, `phi(7) = 6`; a requested period size of `4` produces uneven stride partitions rather than true equal-sized Gaussian periods. The control should snap to divisors of `phi(n)` or disable invalid period sizes.
- Module 7 lesson text gives an incorrect Gaussian-period formula at line `2633`: it says periods of size `4` for `n = 17` give sums such as `eta_j = sum_{k ≡ j mod 4} zeta^k`. The subgroup/coset structure for `17` is not “exponents congruent modulo 4” as ordinary residues; the code and deep legend correctly use powers of a primitive root and stride through that cyclic order, and the deep legend at line `2740` gives the correct subgroup `{1, 4, 16, 13}`. The lesson formula contradicts the actual math and the page’s own legend.
- Module 6 quiz and lesson mix up the object being sieved. The code tests whether `x^2 - N` is a quadratic residue modulo small primes at lines `2250-2255`, then detects exact `x^2 - N = y^2` hits at lines `2262-2266`. But the lesson at line `2373` talks about candidate divisors `d` surviving a modulus, and the quiz at line `2376` marks the correct answer as `d^2 ≡ N mod p`. That quiz answer describes solving for square roots of `N` modulo `p`, which is related to Fermat-style `x` search, not directly to candidate divisors `d`. The section should be reworded to say the sieve filters candidate `x` values for `x^2 - N = y^2`, or else the code needs a true divisor-residue sieve.
- Module 1 uses “least positive residue” but implements “least nonnegative residue.” The control label is `least positive` at line `366`, the residue function returns `0 <= r < m` at lines `467-470`, and HUD values may display `0` at lines `560-561`. Strictly, a least positive representative would use `{1, ..., m}` or at least exclude `0`; the mathematical definition in the lesson at line `671` should say “least nonnegative” if using `0 <= r < m`.
- Module 5A and Module 5B use two different discriminant conventions without clearly warning the reader:
  - Module 5A uses forms `a x^2 + 2 b x y + c y^2` and HUD `D = b^2 - ac` at lines `1711-1716`.
  - Module 5B uses forms and enumeration conditions consistent with `a x^2 + b x y + c y^2` and `D = b^2 - 4 a c` at lines `1898`, `1944`, and `1953`.
  This is not necessarily wrong if intentional, but it is confusing in one page and should be explicitly documented or converted to one convention.
- Module 5B claims to compute a “true Gauss genus signature” at line `1995`, but the implementation is simplified at lines `2015-2027`: it evaluates Legendre characters mostly from coefficients `a`, `c`, or `a+b+c` and adds only limited 2-power characters. This may be acceptable for the small hardcoded discriminants, but it should be labeled as a heuristic/simplified genus-character demo unless tested across all supported `D`.
- Module 3 can select a non-generator for the control labeled “generator g” at line `1086`. The visualization and HUD do show whether `g` is primitive, so this is not a fatal error, but the control name and lesson wording should use “base g” or “candidate generator” to avoid implying every allowed value generates the whole group.

### Factual / documentation issues
- The overall number-theory content is mostly correct: congruence arithmetic, CRT compatibility, Fermat/Wilson, primitive roots, quadratic reciprocity theorem statement, constructibility criterion for the 17-gon, and class-group composition background are broadly sound.
- Some quiz questions begin with a `$` before English text, for example line `1574`, line `1866`, and line `2637`. Because `buildQuiz()` renders quiz content through KaTeX, these questions can render as malformed or overly math-mode text. These should be normalized to plain text plus explicit math delimiters, e.g. `For $f(x,y)=3x^2+2xy+5y^2$, the discriminant $D=b^2-ac$ is:`.
- The `Ask Gemini` assistant’s header is wrong for this file (`EM Lab` rather than Gauss Lab) at line `3350`, and its context extraction still contains selectors copied from other simulation pages at lines `3387-3404`. It mostly falls back correctly here, but it should be retargeted to this file’s HUD and module controls.

### Recommended fixes
- Add a shared Three.js disposal helper that traverses removed objects and calls `geometry.dispose()`, `material.dispose()`, and `material.map?.dispose()` where appropriate. Call it before rebuilding modules or clearing label/arrow/lattice groups.
- In Module 4, compute `isRoot` per ring using that ring’s target residue and Legendre value, not the unrelated `ap` flag. For the `q` ring, test whether `(k * k) % q === p % q`, optionally only when `leg(p, q) === 1`.
- In Module 7, snap period size to divisors of `phi(n)`; for `n = 17`, offer sizes such as `1`, `2`, `4`, `8`, and `16`, and fix the lesson’s Gaussian-period notation to match primitive-root cosets instead of ordinary residue classes.
- In Module 6, align the prose and quiz with the actual sieve: it filters candidate `x` values for Fermat difference-of-squares factoring by requiring `x^2 - N` to be a QR modulo each small prime.
- In Module 5A, enforce the reduced-form boundary convention `b >= 0` when `|b| = a` or `a = c`, as appropriate.
- Document or unify the `D = b^2 - ac` vs `D = b^2 - 4ac` convention between Modules 5A and 5B.
- Normalize quiz/math-string delimiters so KaTeX only mathifies formulas, not whole English sentences.

---

## 8/28 — `dailo_big_cycleCCP.html`

Status: reviewed.  
Severity: medium/high.

### Coding bugs
- `loadModule()` uses `content.clear()` when switching modules, but it does not dispose Three.js geometries/materials for removed meshes. Over repeated module switches, tube/sphere/bar/geometry allocations can leak GPU/CPU memory.
- `addArrowField.setVectors()` traverses child meshes and disposes every `o.geometry`, but the helper creates one shared `shaftGeo` and `headGeo` used by many arrows. Disposing those shared geometries invalidates them for the rest of the field and then reuses already disposed geometry when creating new arrows. The helper is currently unused, so this is latent rather than visible.
- `getActiveContext()` uses stale/wrong selectors for this page:
  - Queries `#moduleSelect option:checked`, but the page has no `#moduleSelect`.
  - Queries `.mod-btn.active`, but the page uses `.modbtn.active`.
  - Queries `#hud-values .k/.v`, but the HUD uses `#hudRows > span`.
  - Falls back to `#hudRows > div`, but the HUD creates `<span>` elements, not `<div>` elements.
  Result: Ask Gemini context likely includes only the active module title, losing important current parameter values.
- The “Close” button hides the Ask Gemini box without showing the “Unhide Gemini” button, unlike “Hide.” If the user closes the box and does not select new text, the popup is effectively hidden until another text-selection triggers the pill.
- Quiz option buttons are not reset. Clicking a wrong option adds `.no`, clicking the correct option adds `.ok`, but previous wrong/answer states remain and answers can be clicked repeatedly.
- `applyPreset()` mutates `mod.state` correctly and then rebuilds controls, but its `mod.controls.forEach` block selects only `input[type=range]` and does nothing besides comments. This dead code could make someone think the preset UI is not being applied correctly.
- The update banner regex only matches `<meta name=... content=...>` in that attribute order. If the meta tag order changes, update detection silently fails.

### Math / modeling bugs
- Module 2 labels the series and HUD as `Interest/Tax`, but `intSeries` is computed as:
  ```js
  (r * d) / (st.pb / 100 + st.rBase / 100 * d + 0.001) * 100
  ```
  The denominator is primary deficit plus base interest, not tax revenue. That makes “Year-20 Interest/Tax” and the “Interest Crow-Out Warning” mathematically meaningless. It should compute interest divided by tax revenue, or rename the metric and add a tax/revenue control.
- Module 2 uses the same variable name `pb` for primary deficit/deficit ratio. The displayed formula uses `pb_t` in ratio units, while the control is percent-of-GDP and the code adds `st.pb / 100`. The math is internally workable, but the lesson/HUD should explicitly show `pb_t` as a ratio or use `deficit_t / 100` to avoid unit confusion.
- Module 2’s quiz states bond vigilantes are “triggered when debt/GDP exceeds 110%” as if that were a factual economic constant. It is only the simulation’s chosen threshold. The lesson already says “bond vigilantes raise r when debt exceeds 110%,” but the quiz should frame this as “in this model.”
- Module 3’s `Private/Foreign Buyer Cap (% GDP)` slider is completely unused by the model. The lesson says monetization matters when the deficit exceeds private demand, but no control or calculation checks that condition. The slider can move without changing the simulation.
- Module 3’s chart plots nominal yield, inflation, and real bond dollar value on the same y-axis scale:
  ```js
  const maxY = Math.max(...yields, ...infls, 100);
  ```
  The first two series are percent rates, while `powers` is a dollar value around `$100`. This is not strictly a JavaScript error, but it is a unit-confusing chart because percent values and dollars are visually treated as the same quantity.
- Module 4’s chart title/axes imply a quantitative phase space with `Debt/GDP →` and `Stress ↑`, but the 2D chart is a decorative six-color ring with a beacon. The ring position is driven directly by `stagePos`, not by debt, deficit, policy mix, reserve privilege, or stress. The HUD labels are also not connected to a stress calculation.

### Factual / content issues
- The title and filename use `dailo` while the economic figure is `Dalio`. The body mostly says “Dalio,” but the filename is misspelled and should ideally be `dalio_big_cycleCCP.html` if links can be updated.
- The “U.S. Status Quo (~6.6% Deficit)” preset and debt level are plausible as rough illustrative values, but the page does not date them or explain that U.S. fiscal aggregates change yearly. For a factual page, the preset should include a reference year/source or be labeled “illustrative.”
- Module 1’s 3% rule is simplified. Dalio’s debt sustainability discussion is broader than a simple total-deficit ceiling, and “3% rule” needs a citation or context. The simulation is usable as a model, but the lesson should not imply this is a formal law of macroeconomics.
- Module 4’s six stages are a simplified Dalio framing. The visualization should label itself as a schematic, not an empirically measured debt-cycle state machine, because stage transitions are slider-driven and not modeled from economic variables.

### Recommended fixes
- Add explicit Three.js disposal when switching modules: traverse removed `content` children, dispose unique geometries/materials, and clear geometry/material references where appropriate.
- Remove or fix the unused `addArrowField` helper. If it is kept, do not dispose shared geometries; either use unique geometries or dispose only group-level resources once.
- Update Ask Gemini context selectors to the current DOM:
  - Active module: `.modbtn.active`.
  - HUD values: parse `#hudRows > span` directly.
  - Include module id/title and key-value HUD rows in `getActiveContext()`.
- Make Close behave like Hide, or keep the unhide control visible after closing.
- Fix Module 2 interest/tax calculation:
  - Add a tax revenue control or carry `tax` through Module 2.
  - Compute `netInterest % GDP / taxRevenue % GDP * 100`.
  - Or rename the metric to something accurate, such as “interest share of deficit financing.”
- Use Module 3’s `privDemand` in the model:
  - Show unmet financing = `deficit - privDemand`.
  - Only allow/require monetization above that gap, or display “buyer-cap breach.”
- Separate chart axes/units in Module 3, or plot percent rates and real bond value in separate panels.
- Replace Module 4’s decorative ring chart with either:
  - a real stress-vs-stage plot using policy/debt/reserve inputs, or
  - a clearly labeled “schematic stage wheel” without misleading Debt/Stress axes.
- Quiz UX: on first click, mark selected answer, reveal the correct option, disable further clicks, and provide a short explanation.

## 9/28 — `dailo_big_cycle.html`

Status: reviewed.  
Severity: medium.

### Coding bugs
- `loadModule()` calls `content.clear()` when switching modules, but it does not dispose geometries, materials, or sprite textures. This leaks Three.js resources across module switches.
- `makeSpriteLabel()` creates a new `THREE.CanvasTexture` for each 3D label. Because module content is cleared without texture disposal, these canvas textures are especially prone to leaking.
- The chart canvas uses device-pixel sizing in `resize()` but does not scale the 2D canvas context for DPR:
  ```js
  chartEl.width = cw;
  chartEl.height = ch;
  ```
  Chart drawing then uses those larger canvas dimensions with CSS-like padding/font assumptions and no `ctx.scale(dpr, dpr)`. The initial HTML canvas is also `width="680" height="430"` while CSS is `340x215`, so text/layout are scaled oddly.
- `#sliderTip` is declared after the main module script that queries it. This probably works because inline module scripts are deferred, but the DOM ordering is fragile; moving `#sliderTip` before the script would be safer.
- Ask Gemini context extraction has stale/dead selector paths:
  - `#hud-values .k` and `#hud-values .v` do not exist.
  - `.mod-btn.active` does not match this page’s module selector.
  - The fallback `#hudRows > div` works here, but it returns raw keys and values as separate strings, so context becomes `Key | Value` rather than cleanly paired `Key: Value`.
- The Ask Gemini “Close” button hides the popup without showing the “Unhide Gemini” button. This can leave the assistant inaccessible until the user selects new text or reloads.
- Module 1 preset handling is better than in the CCP variant: it updates input controls through `mod._inputs`, but `onControl()` assumes numeric range/select values and will not update controls not present in `_inputs`.

### Math / modeling bugs
- Module 2 labels the metric `Interest / Tax`, but the tax denominator is hardcoded:
  ```js
  const intToTax = Math.min(999, (netInt / 0.175) * 100);
  ```
  The user cannot change tax revenue in Module 2, and the hard-coded `17.5%` is not connected to Module 1. The label is therefore not truly “interest divided by tax” for the current scenario.
- Module 2’s debt simulation caps `rEff` at `0.35` and `d` at `9.99` (`999% Debt/GDP`) to avoid runaway UI values. That prevents chart crashes, but it silently truncates the mathematical model; HUD/lesson should state the caps or the chart should visually mark saturation.
- Module 4’s chart treats every non-`Dalio 3% Beautiful Deleveraging` path as stress-increasing, including `Hard Austerity` and `Status Quo Drift`:
  ```js
  const endY = policyMix === 'Dalio 3% Beautiful Deleveraging'
    ? Math.max(0.22, curY - 0.24)
    : Math.min(0.96, curY + 0.22);
  ```
  The currency-risk label has the same simplification:
  ```js
  const risk = u > 0.65 && st.policyMix !== 'Dalio 3% Beautiful Deleveraging' ? 'Elevated Late-Cycle' : 'Contained';
  ```
  If austerity is intended to reduce debt stress or provide an alternative stabilizing path, this model does not reflect that.
- Module 3 is an improvement over the CCP variant because `privDemand` is actually used through `unabsorbed = max(0, deficit - cap)`. However `rMarket = 0.035 + 1.4 * unabsorbed` is still an arbitrary phenomenological equation; the UI should label it as a toy model rather than a Dalio-calibrated relationship.

### Factual / content issues
- The filename `dailo_big_cycle.html` misspells “Dalio.” The visible text mostly uses “Dalio,” but links/filenames are inconsistent.
- The `U.S. Status Quo (~8.0% Deficit)` preset is plausible as a recent rough federal-deficit number, but it should be date-stamped because U.S. deficit/GDP values move quickly.
- The page presents Dalio’s “3% Rule,” six-stage Big Debt Cycle, and reserve-currency path as broadly factual historical/economic structure. These are useful teaching simplifications, but the lesson text should more clearly distinguish Dalio’s framework from consensus macroeconomic law.
- “Across 500 years of reserve-currency empires” is a broad Dalio-style claim. It should probably cite the specific source or label it as Dalio’s historical narrative rather than a precise empirical finding.

### Recommended fixes
- Add a `disposeContent()` helper that traverses removed `content` children and disposes geometry, material, and material maps/textures before `content.clear()`.
- Fix chart canvas DPR handling:
  - Store `dpr = Math.min(window.devicePixelRatio || 1, 2)`.
  - Set `chartEl.width = cssWidth * dpr`, `chartEl.height = cssHeight * dpr`.
  - Call `chartCtx.setTransform(dpr, 0, 0, dpr, 0, 0)` before drawing.
  - Draw using CSS pixel coordinates.
- Move `#sliderTip` into the initial body markup before scripts that query it.
- Replace Ask Gemini context fallback with a page-specific function that reads `#moduleSelect`, `#hudRows`, and optionally `#controls` input values.
- Make Close behave like Hide, or make the unhide control always visible after Close.
- Add a tax/revenue input to Module 2 or rename `Interest / Tax` to `Interest / Financing Need` if the fixed denominator remains.
- Make Module 4’s policy-path logic distinguish `Dalio 3%`, `Hard Austerity`, `Status Quo`, and `Printing` rather than treating only Dalio 3% as stabilizing.

## 10/28 — `EM-ANTENNAS-CH5.html`

Status: reviewed.  
Severity: medium/high.

### File scope
- Length: 9,644 lines.
- Main purpose: large Three.js/KaTeX interactive app for Kraus & Fleisch antenna topics, with roughly 17 modules, controls, HUD readouts, 2D charts, lessons, quizzes, Ask Gemini chat, and an update checker.

### Coding bugs
- Critical Ask Gemini bug near line 9482: `unhideBtn` is referenced, but no matching declaration appears in that script. This should throw a `ReferenceError` when the Ask Gemini pill is clicked, preventing the chat box from opening correctly.
- Capstone/link code has a shadowing bug around lines 8670/8685: an inner `const fspl` is used while an outer `fspl` is expected by later fallback logic. This can leave the outer link/free-space path-loss value undefined or inconsistently defined.
- Some modules have dead statements or dead computations, for example:
  - lines around 1778: `chartEl.width; chartEl.height;`
  - lines around 3942: unused `mainTheta` computation.
- Module `tick()` functions can advance time/state but not call `update()`, so animation changes are not reflected until another interaction triggers a redraw. This was seen in modules using `tick()` without calling their own update path, for example modules around lines 2554 and 4607.
- Quiz progress is stored only in memory, so answered/correct state is lost on reload. The progress badge can also overcount or undercount if quiz state is not reconstructed for unvisited modules.

### Three.js / resource lifecycle issues
- The generic dispose helper around lines 519–539 has an `ArrowHelper` special case that skips geometry disposal via `sharedArrowGeoms`, then clears the shared set afterward. Arrow geometries can leak across module switches.
- Module 12 adds lights directly to `scene` around lines 6461–6468 instead of inside module content. Switching away and back can accumulate extra lights. Module 13 uses the safer pattern of putting lights inside its content group.
- Geometry churn is common:
  - Module 2 rebuilds radiation-pattern geometry and recomputes normals frequently.
  - Module 6 clears child groups without disposing tube/marker geometry.
  - Module 10 rebuilds beam cylinder geometry per update.
  - The capstone module rebuilds link-line geometry per update.
- Environment/PMREM setup is not disposed after startup.
- Module 5’s arrow-field path appends new arrow groups on updates without removing/disposing the previous groups, causing visual accumulation and memory growth.

### Math / physics issues
- Major antenna directivity bug around line 3366: the directivity estimator is described as using `4π maxF² / ∫F²dΩ`, but for the implemented 2D polar integral the normalization factor should be `2 maxF² / ∫F² sinθ dθ`, not `4π`. The reported directivity is overstated. For a half-wave dipole this can produce values far above the expected ~1.64.
- Antenna pattern/taper math around line 7436 uses a cosine-taper denominator `1 − (a/π)²` where the correct pattern relation is closer to `1 − (2a/π)²`. This affects sidelobe/pole structure.
- Triangular taper HPBW wording around line 7346 gives about `73° λ/D`; a sinc² triangular-aperture far-field is closer to about `101.6° λ/D`.
- Module 4’s RF animation uses actual RF angular frequency in real time. At radio frequencies, phase advances many cycles per frame, causing visual aliasing. The animation should use a scaled visual time base.
- Module 8’s wave impedance is hardcoded to free-space `Z0` at all distances, while the module text discusses near-field behavior. A correct Hertzian-dipole field includes reactive near-field terms that make `Eθ/Hφ` range-dependent.
- Module 12 radar cross-section uses optical-size sphere RCS `σ = πa²` over too wide a range. The Rayleigh regime `σ = 4πa⁴/λ²` should be used when the sphere is electrically small.
- Module 15 rain-loss model plots loss versus frequency but uses a constant offset, ignoring frequency dependence. It is labeled loosely as an ITU-R-style heuristic but is not physically frequency-consistent.

### UI / modeling consistency issues
- Module 10/11 HUD duplicate key issue: `Received Power P_r` appears twice in nearby HUD row construction, causing confusing labels.
- Module 12 radar SNR HUD excludes atmospheric loss while the plotted radar curve includes it, so the HUD operating point can visibly disagree with the chart.
- Module 8 slider values at `θ = 0` or `θ = 180` can drive `sinθ` near zero into divisions that assume non-zero sine, creating unstable HUD/chart values.
- `selectModule` resets camera/OrbitControls target before some modules set their own camera framing, creating minor camera conflicts.

### Recommended fixes
- Declare `unhideBtn` correctly, or remove/avoid using it in the Ask Gemini handler.
- Replace `const fspl` shadowing at line 8685 with assignment to the intended outer variable or rename the local.
- Fix the 2D directivity normalization near line 3366 to use the correct integral denominator.
- Correct the cosine-taper denominator near line 7436 and update the triangular-taper HPBW guidance.
- Add explicit geometry/material/texture disposal before replacing rebuilt Three.js objects, especially in animated and capstone modules.
- Put all temporary lights inside module content groups so `content.clear()` removes them with the module.
- Throttle `tick()` calls to `update()` or redraw only when the animated state has advanced enough to be meaningful.
- Persist quiz progress in `localStorage` or another durable store if progress should survive reload.

## 11/28 — `EM-BIOELECTROMAGNETICS-CH9.html`

Status: reviewed.  
Severity: high because the file appears to be a broken template/shell rather than a complete chapter app.

### File scope
- Length: 990 lines.
- Main purpose: appears intended to be the EMCraft chapter lab for Kraus & Fleisch Ch. 9, “Bioelectromagnetics,” with module list, 3D scene, controls, HUD, lesson, quiz, chart scaffolding, Ask Gemini popup, and update checker.

### Coding bugs
- Line 1 begins with a stray Markdown code fence:
  ```html
  ```
  This appears before `<!DOCTYPE html>`, causing quirks-mode rendering and visibly corrupting the page. It also suggests the file was exported or truncated incorrectly.
- The module array is initialized but never populated:
  - `const modules = [];` around line 321.
  - No `modules.push(...)` calls were found.
  Result: the app starts with an empty sidebar and empty main UI panels.
- Ask Gemini popup has a guaranteed `ReferenceError` around lines 826–828 because `isHidden` and `unhideBtn` are referenced without declaration.
- KaTeX auto-render is used around lines 783–790, but only KaTeX core appears to be loaded around line 542; `auto-render.min.js` is not loaded. Math rendering in Ask Gemini replies will silently not work.
- `getActiveContext()` uses stale selectors around lines 735–742:
  - `#moduleSelect` does not exist.
  - `.mod-btn.active` does not match the actual button class.
  - `#hud-values` does not exist.
  The real UI uses module-list buttons and `#hudRows`.
- `chartCtx` is obtained around line 186 but never used. The chart canvas is dead scaffolding.
- A large Ask Gemini CSS block is duplicated verbatim around lines 549–623 and 624–698.

### UI / state bugs
- Checkbox labels may be rendered twice around lines 337 and 385–387.
- Quiz score/answered counters reset whenever modules are switched around lines 397–398 and 455. There is no durable progress persistence.
- Canvas resizing is tied only to `window.resize` around line 504. Sidebar/grid layout changes without a window resize event will not resize the renderer.
- Auto-update checks refetch the whole page every 60 seconds around lines 966–983. This works but is bandwidth-heavy and may behave oddly on some static hosts depending on query-string handling.

### Three.js / resource lifecycle
- Unlike many other files, the dispose helper is relatively reasonable:
  - recursive `disposeNode()` around lines 295–316.
  - cleanup invoked on module switch around lines 439–441.
- `OrbitControls` and `renderer` are not disposed, and the animation loop continues even though the scene has no modules. This is not critical for a single-page demo, but it is still background waste.
- Camera hard reset around lines 443–446 overrides any module-specific framing set in `build()`.

### Math / physics / factual issues
- There is effectively no Ch. 9 physics content to audit. The title and branding promise bioelectromagnetics material, but SAR, tissue exposure, nerve stimulation, RF field interactions, transmission-line torso models, or other chapter equations are absent.
- The file should either be relabeled as an empty shell/template or filled with the missing Ch. 9 modules.

### Recommended fixes
- Remove the Markdown fence at line 1 and restore a normal `<!DOCTYPE html>` start.
- Populate `modules` with the intended Ch. 9 lessons, or compare with sibling chapter files / `bioelectromagnetics.html` and merge missing content.
- Declare missing chat variables:
  - `let isHidden = false;`
  - define `unhideBtn` from the actual unhide button element.
- Load `katex/dist/contrib/auto-render.min.js` if `renderMathInElement` is used, or remove that call.
- Fix `getActiveContext()` selectors to use the actual DOM:
  - selected module: `.modBtn.active` or current module object.
  - HUD rows: `#hudRows`.
- Remove duplicated CSS and unused chart scaffolding unless chart rendering is being restored.

<!-- APPEND BELOW -->
