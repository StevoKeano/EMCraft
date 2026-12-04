import re, os

WS = "/home/steve/keanapps"
FILES = [
    "EM-ANTENNAS-CH5.html",
    "EM-ELECTRODYNAMICS-CH6.html",
    "EM-DIELECTRICS-MAGNETICS-CH7.html",
    "EM-WAVEGUIDES-RESONATORS-FIBER-CH8.html",
    "EM-WAVE-PROPAGATION.html",
    "EM-TRANSMISSION-LINES.html",
    "da_gauss.html",
]

OLD_BRANCH = '''inp.type = "range";
            inp.min = c.min ?? 0;
            inp.max = c.max ?? 1;
            inp.step = c.step ?? 0.01;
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
            row.appendChild(val);'''

NEW_BRANCH = '''inp.type = "range";
            inp.min = c.min ?? 0;
            inp.max = c.max ?? 1;
            inp.step = c.step ?? 0.01;
            inp.value = mod.state[c.id];
            if (c.color) {
              const sw = document.createElement("span");
              sw.className = "swatch";
              sw.style.background = c.color;
              sw.title = "Changes the " + (c.label || c.id) + " element (" + c.color + ")";
              inp.style.accentColor = c.color;
              inp.style.background = "linear-gradient(90deg," + c.color + "55," + c.color + "22)";
              row.insertBefore(sw, inp);
            }
            const val = document.createElement("span");
            val.className = "val";
            val.textContent = Number(mod.state[c.id]).toFixed(2);
            inp.addEventListener("input", () => {
              mod.state[c.id] = parseFloat(inp.value);
              val.textContent = Number(mod.state[c.id]).toFixed(2);
              mod.update();
            });
            row.appendChild(inp);
            row.appendChild(val);'''

CSS_ANCHOR = '.ctl .val {'
CSS_ADD = '''.ctl .swatch { width: 12px; height: 12px; border-radius: 3px; flex: 0 0 auto;
    border: 1px solid rgba(255,255,255,0.25); box-shadow: 0 0 6px currentColor; }
  .ctl .val {'''

PALETTE = ["#38bdf8", "#f472b6", "#34d399", "#fbbf24", "#a78bfa",
           "#fb7185", "#22d3ee", "#facc15", "#4ade80", "#c084fc"]


def module_blocks(src):
    spans = []
    for m in re.finditer(r"modules\.push\(", src):
        i = m.end()
        depth = 1
        j = i
        while j < len(src) and depth:
            ch = src[j]
            if ch == "{":
                depth += 1
            elif ch == "}":
                depth -= 1
            j += 1
        spans.append((m.start(), j))
    return spans


def three_colors(block):
    cols = re.findall(r"(?:0x[0-9a-fA-F]{6}|#[0-9a-fA-F]{6})", block)
    norm = []
    for c in cols:
        norm.append("#" + c[2:] if c.startswith("0x") else c)
    seen, out = set(), []
    for c in norm:
        if c.lower() not in seen:
            seen.add(c.lower())
            out.append(c)
    return out


def inject_colors(src):
    spans = module_blocks(src)
    edits = []
    for (s, e) in spans:
        block = src[s:e]
        cols = three_colors(block)
        for cm in re.finditer(r"\{[^{}]*?type\s*:\s*[\"']range[\"'][^{}]*?\}", block):
            ctrl = cm.group(0)
            if "color" in ctrl:
                continue
            idm = re.search(r"id\s*:\s*[\"']([^\"']+)[\"']", ctrl)
            cid = idm.group(1) if idm else ""
            if cols:
                idx = sum(ord(ch) for ch in cid) % len(cols)
                col = cols[idx]
            else:
                idx = sum(ord(ch) for ch in cid) % len(PALETTE)
                col = PALETTE[idx]
            abs_pos = s + cm.start()
            edits.append((abs_pos + 1, ' color: "%s",' % col))
    for pos, text in sorted(edits, key=lambda x: -x[0]):
        src = src[:pos] + text + src[pos:]
    return src, len(edits)


def main():
    for f in FILES:
        path = os.path.join(WS, f)
        if not os.path.exists(path):
            print("skip (missing):", f)
            continue
        src = open(path, encoding="utf-8", errors="ignore").read()
        orig = src
        n_branch = 0
        if OLD_BRANCH in src:
            src = src.replace(OLD_BRANCH, NEW_BRANCH)
            n_branch = 1
        if ".ctl .swatch" not in src and CSS_ANCHOR in src:
            src = src.replace(CSS_ANCHOR, CSS_ADD, 1)
        src, n_color = inject_colors(src)
        if src != orig:
            bak = path + ".bak-colorfix"
            if not os.path.exists(bak):
                open(bak, "w", encoding="utf-8").write(orig)
            open(path, "w", encoding="utf-8").write(src)
        print("%-44s builder=%d css=%s colors_injected=%d" %
              (f, n_branch, ".ctl .swatch" in src, n_color))


if __name__ == "__main__":
    main()
