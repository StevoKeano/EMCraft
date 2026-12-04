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

# Match the range branch regardless of the input variable name (inp / el / r, etc.)
# Captures: V = variable name, IND = indentation of the appendChild line.
RANGE_RE = re.compile(
    r'(?P<V>\w+)\.type = "range";.*?'
    r'(?P<IND>[ \t]*)row\.appendChild\((?P=V)\);',
    re.S,
)

SWATCH_TMPL = (
    '\n{IND}if (c.color) {{\n'
    '{IND}  const sw = document.createElement("span");\n'
    '{IND}  sw.className = "swatch";\n'
    '{IND}  sw.style.background = c.color;\n'
    '{IND}  sw.title = "Changes the " + (c.label || c.id) + " element (" + c.color + ")";\n'
    '{IND}  {V}.style.accentColor = c.color;\n'
    '{IND}  row.insertBefore(sw, row.firstChild);\n'
    '{IND}}}\n'
    '{IND}row.appendChild({V});'
)

CSS_ANCHOR = ".ctl .val {"
CSS_ADD = """.ctl .swatch {
        display: inline-block; width: 12px; height: 12px; border-radius: 3px;
        border: 1px solid rgba(255,255,255,0.35); flex: 0 0 auto; order: 1;
        box-shadow: 0 0 6px rgba(0,0,0,0.4);
      }
      .ctl .val {"""

# module color pool + inject color into each slider control object (same as v1)
MOD_RE = re.compile(r'modules\.push\(\{')
CTRL_RE = re.compile(r'\{\s*id:\s*"([A-Za-z_]\w*)"\s*,')
HEX_RE = re.compile(r'#[0-9a-fA-F]{6}')
NAMED_RE = re.compile(r'(?:color|Color)\s*:\s*"(red|blue|green|yellow|orange|cyan|magenta|purple|white|gray|grey|tomato|gold|lime|teal|salmon|skyblue|hotpink|steelblue|crimson|khaki|violet)"')


def module_color_pool(seg):
    cols = HEX_RE.findall(seg)
    cols += [c.lower() for c in NAMED_RE.findall(seg)]
    seen, out = set(), []
    for c in cols:
        if c not in seen:
            seen.add(c); out.append(c)
    return out or ["#38bdf8"]


def inject_colors(src):
    starts = [m.start() for m in MOD_RE.finditer(src)]
    bounds = starts + [len(src)]
    edits = []
    for i in range(len(starts)):
        seg = src[bounds[i]:bounds[i + 1]]
        pool = module_color_pool(seg)
        for cm in CTRL_RE.finditer(seg):
            if 'color:' in cm.group(0) or 'color :' in cm.group(0):
                continue
            col = pool[0]
            abs_pos = bounds[i] + cm.end()
            edits.append((abs_pos, ' color: "%s",' % col))
    for pos, text in sorted(edits, key=lambda x: -x[0]):
        src = src[:pos] + text + src[pos:]
    return src, len(edits)


def main():
    for f in FILES:
        path = os.path.join(WS, f)
        if not os.path.exists(path):
            print("skip (missing):", f); continue
        src = open(path, encoding="utf-8", errors="ignore").read()
        orig = src
        n_branch = 0

        def repl(m):
            nonlocal n_branch
            n_branch += 1
            V = m.group("V"); IND = m.group("IND")
            return SWATCH_TMPL.format(IND=IND, V=V)

        # Only patch if a swatch isn't already present in this branch
        if 'className = "swatch"' not in src:
            src = RANGE_RE.sub(repl, src)

        if ".ctl .swatch" not in src and CSS_ANCHOR in src:
            src = src.replace(CSS_ANCHOR, CSS_ADD, 1)

        n_color = src.count('color: "')
        if src != orig:
            bak = path + ".bak-colorfix2"
            if not os.path.exists(bak):
                open(bak, "w", encoding="utf-8").write(orig)
            open(path, "w", encoding="utf-8").write(src)
        print("%-44s swatch_branches=%d css=%s colors=%d" %
              (f, n_branch, ".ctl .swatch" in src, n_color))


if __name__ == "__main__":
    main()
