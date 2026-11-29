import os, re, subprocess, sys, tempfile

TARGET_FILE = "EM-WAVE-PROPAGATION.html"
target = TARGET_FILE if os.path.isfile(TARGET_FILE) else f"/home/steve/keanapps/{TARGET_FILE}"
html = open(target, encoding="utf-8").read()
expected_ids = sys.argv[1:]

assert "/* === UI CONTROLLER === */" in html, "Missing UI CONTROLLER anchor"
for selector in ("#shell {", "#body {", "#sidebar {", "#stage {", "#module-list {"):
    assert selector in html, f"Missing required layout CSS rule: {selector}"

found_ids = re.findall(r"modules\.push\(\{\s*id:\s*['\"]([^'\"]+)['\"]", html)
assert len(found_ids) == len(set(found_ids)), f"Duplicate module IDs: {found_ids}"
for eid in expected_ids:
    assert eid in found_ids, f"Missing expected module id: {eid}"

mod_section = html.split("const modules = [];")[1].split("/* === UI CONTROLLER === */")[0]
assert not re.search(r"controls:\s*\[[^\]]*?\bkey\s*:", mod_section, re.S), "Found control using key: instead of id:"
assert not re.search(r"type:\s*['\"]checkbox['\"]", mod_section), "Found type: 'checkbox'; must use type: 'check'"
assert "setHud([" not in mod_section, "Found 1-arg setHud([...]); must be setHud(title, eqTex, rows)"
assert "this.setHud(" not in mod_section, "Found this.setHud(...); must call global setHud(...)"
assert not re.search(r"quiz:\s*\[[^\]]*?\bcorrect\s*:", mod_section, re.S), "Found quiz using correct: instead of answer:"

script_body = html.split('<script type="module">')[1].split('</script>')[0]
with tempfile.NamedTemporaryFile(suffix=".mjs", mode="w", encoding="utf-8") as tf:
    tf.write(script_body)
    tf.flush()
    res = subprocess.run(["node", "--check", tf.name], capture_output=True, text=True)
    assert res.returncode == 0, f"JS syntax error:\n{res.stderr}"

print(f"PASS: Verified {len(found_ids)} modules {found_ids}")
