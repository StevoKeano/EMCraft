import re
path = '/home/steve/keanapps/EM-TRANSMISSION-LINES.html'
src = open(path, encoding='utf-8').read()
print('LEN', len(src))
print('PUSH_COUNT', src.count('modules.push('))
print('CTRL_COUNT', src.count('/* === UI CONTROLLER === */'))
ids = re.findall(r"id:\s*'([^']+)'", src)
print('MODULE_IDS', ids[:40])
m = src.find('modules.push({')
print('=== FIRST_MODULE_START ===')
print(src[m:m+1800])
print('=== FIRST_MODULE_END ===')
idx = src.find('/* === UI CONTROLLER === */')
print('=== MARKER_BEFORE ===')
print(src[max(0, idx-600):idx])
print('=== MARKER_AFTER ===')
print(src[idx:idx+140])
for pat in ['setHud(', 'chartEl', 'renderer', 'this.state', 'mod.state', 'controls:', 'quiz:']:
    print('###', pat, 'count=', src.count(pat))
