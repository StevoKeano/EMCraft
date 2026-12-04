#!/usr/bin/env python3
"""Ray Dalio audit v4: slider->scene wiring + color-coding for EMCraft chapter labs.

Real schema (discovered by inspection):
  - Each module has a declarative `controls: [ {id, label, min, max, step, ...}, ... ]`.
  - The shell builder creates <input type="range"> for every control with min/max/step.
  - update() reads values via `this.compute(this.state)` (whole state) OR aliased
    `const st = this.state; st.<id>` OR `this.state.<id>`.
  So a slider is WIRED iff its id token is referenced in the module body
  (build/update/compute), not only in the controls declaration.
  - Color-coding: a slider has a color cue iff its control object carries a color
    field (color/accent/hue/swatch/fill) OR the module body sets a THREE color from that id.
"""
import re, os

WS = "/home/steve/keanapps"
FILES = [
    "EM-ANTENNAS-CH5.html",
    "EM-ELECTRODYNAMICS-CH6.html",
    "EM-DIELECTRICS-MAGNETICS-CH7.html",
    "EM-WAVEGUIDES-RESONATORS-FIBER-CH8.html",
    "EM-BIOELECTROMAGNETICS-CH9.html",
    "EM-WAVE-PROPAGATION.html",
    "EM-TRANSMISSION-LINES.html",
    "da_gauss.html",
]

def split_modules(src):
    mods, pos = [], 0
    while True:
        i = src.find("modules.push(", pos)
        if i < 0: break
        j = src.find("modules.push(", i + 1)
        mods.append(src[i:j if j != -1 else len(src)])
        pos = i + 1
    return mods

def control_objs(m):
    out = []
    for mo in re.finditer(r"\{[^{}]*\bid\s*:\s*['\"]([^'\"]+)['\"][^{}]*\}", m):
        out.append((mo.group(1), mo.group(0)))
    return out

def audit(path):
    src = open(path, encoding="utf-8", errors="ignore").read()
    mods = split_modules(src)
    res = {"file": os.path.basename(path), "modules": len(mods),
           "sliders": [], "unwired": [], "uncolored": [],
           "geom": len(re.findall(r"new THREE\.\w+Geometry", src)),
           "scene_updates": len(re.findall(r"\.(?:position|rotation|scale|color|material)\b", src))}
    for m in mods:
        for cid, obj in control_objs(m):
            if not (re.search(r"\bmin\s*:", obj) and re.search(r"\bmax\s*:", obj)):
                continue
            res["sliders"].append(cid)
            uses = len(re.findall(r"(?<![\w.'\"])%s\b" % re.escape(cid), m))
            if uses <= 1:
                res["unwired"].append(cid)
            has_color = bool(re.search(r"\b(color|accent|hue|swatch|fill)\s*:", obj))
            if not has_color:
                res["uncolored"].append(cid)
    return res

def main():
    print("=" * 78)
    print("RAY DALIO 3D/2D AUDIT v4 - slider->scene wiring + color-coding")
    print("=" * 78)
    for f in FILES:
        p = os.path.join(WS, f)
        if not os.path.exists(p):
            print("\n### %s\n  [MISSING]" % f); continue
        r = audit(p)
        print("\n### %s" % r["file"])
        print("  modules=%d  range_sliders=%d  geometry=%d  scene_updates=%d"
              % (r["modules"], len(r["sliders"]), r["geom"], r["scene_updates"]))
        if not r["sliders"]:
            print("  [NOTE] no range sliders found"); continue
        if r["unwired"]:
            print("  [FAIL wiring] sliders never referenced in scene: %s" % sorted(set(r["unwired"])))
        else:
            print("  [PASS wiring] every slider is referenced by the scene")
        if r["uncolored"]:
            print("  [WARN color] sliders with no color cue: %s" % sorted(set(r["uncolored"])))
        else:
            print("  [PASS color] every slider carries a color cue")

if __name__ == "__main__":
    main()

# ---- v5 fix: dot-preceded reads (state.id / s.id / p.id) ARE the wiring ----
def audit5(path):
    src = open(path, encoding="utf-8", errors="ignore").read()
    mods = split_modules(src)
    res = {"file": os.path.basename(path), "modules": len(mods),
           "sliders": [], "unwired": [], "uncolored": [],
           "geom": len(re.findall(r"new THREE\.\w+Geometry", src))}
    for m in mods:
        for cid, obj in control_objs(m):
            if not (re.search(r"\bmin\s*:", obj) and re.search(r"\bmax\s*:", obj)):
                continue
            res["sliders"].append(cid)
            # count ALL occurrences of the id token in the module body
            uses = len(re.findall(r"\b%s\b" % re.escape(cid), m))
            if uses <= 1:  # only the controls declaration -> truly unwired
                res["unwired"].append(cid)
            has_color = bool(re.search(r"\b(color|accent|hue|swatch|fill)\s*:", obj))
            if not has_color:
                res["uncolored"].append(cid)
    return res

def main5():
    print("=" * 78)
    print("RAY DALIO 3D/2D AUDIT v5 - corrected wiring (dot-reads count)")
    print("=" * 78)
    for f in FILES:
        p = os.path.join(WS, f)
        if not os.path.exists(p):
            print("\n### %s\n  [MISSING]" % f); continue
        r = audit5(p)
        print("\n### %s" % r["file"])
        print("  modules=%d  range_sliders=%d  geometry=%d"
              % (r["modules"], len(r["sliders"]), r["geom"]))
        if not r["sliders"]:
            print("  [NOTE] no range sliders found"); continue
        if r["unwired"]:
            print("  [FAIL wiring] sliders never read by scene: %s" % sorted(set(r["unwired"])))
        else:
            print("  [PASS wiring] every slider is read by the scene")
        if r["uncolored"]:
            print("  [WARN color] sliders with no color cue: %d of %d"
                  % (len(set(r["uncolored"])), len(r["sliders"])))
        else:
            print("  [PASS color] every slider carries a color cue")

if __name__ == "__main5__":
    main5()
