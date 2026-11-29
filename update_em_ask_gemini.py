#!/usr/bin/env python3
"""
Extracts and embeds the Ask Gemini selection popover into all EM*.html files.

Usage:
  python3 update_em_ask_gemini.py --dry-run
  python3 update_em_ask_gemini.py --dir . --backup
"""

import argparse
import re
import shutil
from pathlib import Path

ASK_GEMINI_STYLE = """<style>
  #askGeminiPill {
    position: fixed; z-index: 9999; display: none; align-items: center; gap: 6px;
    padding: 6px 12px; border-radius: 999px; border: 1px solid #5ab0ff;
    background: linear-gradient(135deg, #132238 0%, #1c3557 100%);
    color: #eaf4ff; font: 600 12.5px/1 system-ui, -apple-system, sans-serif;
    box-shadow: 0 6px 20px rgba(0,0,0,0.45); cursor: pointer; user-select: none;
    transition: transform 0.12s ease, background 0.15s ease;
  }
  #askGeminiPill:hover { transform: translateY(-1px); background: #21426d; }
  #askGeminiUnhide {
    position: fixed; right: 16px; bottom: 16px; z-index: 9999; display: none;
    align-items: center; gap: 6px; padding: 7px 13px; border-radius: 999px;
    border: 1px solid #5ab0ff; background: #132238; color: #eaf4ff;
    font: 600 12px/1 system-ui, -apple-system, sans-serif;
    box-shadow: 0 8px 24px rgba(0,0,0,0.5); cursor: pointer; user-select: none;
  }
  #askGeminiUnhide:hover { background: #21426d; }
  #askGeminiBox {
    position: fixed; z-index: 10000; display: none; flex-direction: column; gap: 8px;
    width: min(440px, calc(100vw - 24px)); max-height: min(74vh, 620px);
    padding: 12px; border-radius: 12px;
    background: #101927; border: 1px solid #355075; color: #e6eef8;
    font: 13px/1.45 system-ui, -apple-system, sans-serif;
    box-shadow: 0 16px 40px rgba(0,0,0,0.65);
  }
  #askGeminiBox .ag-head {
    display: flex; justify-content: space-between; align-items: center;
    font-weight: 600; color: #7cc0ff; font-size: 12.5px; flex-shrink: 0;
  }
  #askGeminiBox .ag-actions { display: flex; align-items: center; gap: 6px; }
  #askGeminiBox .ag-clear,
  #askGeminiBox .ag-hide {
    background: #19283d; border: 1px solid #2d4463; color: #9cb6d6;
    font-size: 11px; border-radius: 6px; padding: 2px 8px; cursor: pointer;
  }
  #askGeminiBox .ag-clear:hover,
  #askGeminiBox .ag-hide:hover { color: #fff; border-color: #5ab0ff; }
  #askGeminiBox .ag-close {
    background: none; border: none; color: #8fa6c4; font-size: 17px;
    cursor: pointer; padding: 0 4px; line-height: 1;
  }
  #askGeminiBox .ag-quote {
    font-size: 11.5px; color: #b7c8df; background: #0b121c;
    border-left: 3px solid #5ab0ff; padding: 6px 8px; border-radius: 4px;
    max-height: 58px; overflow-y: auto; white-space: pre-wrap; flex-shrink: 0;
  }
  #agThread {
    display: flex; flex-direction: column; gap: 8px; overflow-y: auto;
    max-height: 310px; padding-right: 2px;
  }
  #agThread:empty { display: none; }
  .ag-msg {
    padding: 8px 10px; border-radius: 8px; font-size: 12.8px; line-height: 1.45;
    word-wrap: break-word;
  }
  .ag-msg.user {
    background: #1a2d47; border: 1px solid #2d4b73; color: #dcebff; align-self: flex-end; max-width: 92%;
  }
  .ag-msg.model {
    background: #0c1420; border: 1px solid #22354f; color: #edf4fc; align-self: stretch;
  }
  .ag-msg.model p { margin: 0 0 6px 0; }
  .ag-msg.model p:last-child { margin-bottom: 0; }
  .ag-msg.err {
    background: #2b1419; border: 1px solid #752b38; color: #ffb8c2;
  }
  #askGeminiBox textarea {
    width: 100%; box-sizing: border-box; min-height: 54px; max-height: 120px; resize: vertical;
    background: #0b121c; color: #f0f6ff; border: 1px solid #2d4463;
    border-radius: 8px; padding: 8px; font: 13px/1.35 system-ui, sans-serif;
    outline: none; flex-shrink: 0;
  }
  #askGeminiBox textarea:focus { border-color: #5ab0ff; }
  #askGeminiBox .ag-foot {
    display: flex; justify-content: space-between; align-items: center; gap: 8px; flex-shrink: 0;
  }
  #askGeminiBox .ag-hint { font-size: 11px; color: #7e96b5; }
  #askGeminiBox .ag-send {
    background: #2b7de9; color: #fff; border: none; border-radius: 7px;
    padding: 6px 14px; font: 600 12.5px/1 system-ui, sans-serif; cursor: pointer;
  }
  #askGeminiBox .ag-send:hover:not(:disabled) { background: #3b8ef9; }
  #askGeminiBox .ag-send:disabled { opacity: 0.55; cursor: wait; }
</style>"""

ASK_GEMINI_HTML = """<button id="askGeminiPill" type="button">✦ Ask Gemini</button>
<button id="askGeminiUnhide" type="button" title="Unhide Ask Gemini popup">✦ Unhide Gemini</button>
<div id="askGeminiBox" role="dialog" aria-label="Ask Gemini">
  <div class="ag-head">
    <span>✦ Ask Gemini (EM Lab)</span>
    <div class="ag-actions">
      <button type="button" class="ag-hide" id="agHide" title="Hide popup while keeping session">Hide</button>
      <button type="button" class="ag-clear" id="agClear" title="Clear chat history">Clear</button>
      <button type="button" class="ag-close" id="agClose" title="Close">×</button>
    </div>
  </div>
  <div class="ag-quote" id="agQuote"></div>
  <div id="agThread"></div>
  <textarea id="agInput" placeholder="Ask about this passage… (Enter to send, Shift+Enter for newline)"></textarea>
  <div class="ag-foot">
    <span class="ag-hint" id="agHint">Continuous session thread</span>
    <button type="button" class="ag-send" id="agSend">Ask ✦</button>
  </div>
</div>"""

ASK_GEMINI_SCRIPT = """<script>
(() => {
  const WORKER_URL = 'https://gauss-gemini-proxy.ppsel03.workers.dev/';
  const pill = document.getElementById('askGeminiPill');
  const unhideBtn = document.getElementById('askGeminiUnhide');
  const box = document.getElementById('askGeminiBox');
  const quoteEl = document.getElementById('agQuote');
  const threadEl = document.getElementById('agThread');
  const inputEl = document.getElementById('agInput');
  const sendBtn = document.getElementById('agSend');
  const hideBtn = document.getElementById('agHide');
  const clearBtn = document.getElementById('agClear');
  const closeBtn = document.getElementById('agClose');
  const hintEl = document.getElementById('agHint');
  if (!pill || !box) return;

  let selectedText = '';
  let lastRect = null;
  let isHidden = false;
  const chatHistory = [];

  function getActiveContext() {
    const sel = document.querySelector('#moduleSelect option:checked');
    const activeModBtn = document.querySelector('.mod-btn.active');
    const hudTitleEl = document.querySelector('#hud-title, #hudTitle');
    const secTitle = sel
      ? sel.textContent.trim()
      : (activeModBtn ? activeModBtn.textContent.trim() : (hudTitleEl ? hudTitleEl.textContent.trim() : document.title));

    const kvRows = Array.from(document.querySelectorAll('#hud-values .k, #hud-values .v'));
    let hudRows = [];
    if (kvRows.length >= 2) {
      for (let i = 0; i + 1 < kvRows.length; i += 2) {
        hudRows.push(`${kvRows[i].textContent.trim()}: ${kvRows[i + 1].textContent.trim()}`);
      }
    } else {
      hudRows = Array.from(document.querySelectorAll('#hudRows > div'))
        .map(el => el.textContent.replace(/\\s+/g, ' ').trim())
        .filter(Boolean);
    }
    return hudRows.length ? `${secTitle} [${hudRows.join(' | ')}]` : secTitle;
  }

  function positionNearRect(el, rect, offsetY = 8) {
    el.style.display = 'flex';
    const w = el.offsetWidth || 140;
    const h = el.offsetHeight || 38;
    let left = rect.left + rect.width / 2 - w / 2;
    left = Math.max(12, Math.min(window.innerWidth - w - 12, left));
    let top = rect.top - h - offsetY;
    if (top < 12) top = Math.min(window.innerHeight - h - 12, rect.bottom + offsetY);
    el.style.left = `${Math.round(left)}px`; el.style.top = `${Math.round(top)}px`;
  }

  function escapeHtml(str) {
    return str.replace(/[&<>"']/g, c => ({ '&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;' }[c]));
  }

  function formatReplyHtml(md) {
    let safe = escapeHtml(md);
    safe = safe.replace(/\\*\\*(.+?)\\*\\*/g, '<strong>$1</strong>');
    safe = safe.replace(/`([^`]+)`/g, '<code>$1</code>');
    return safe.split(/\\n{2,}/).map(p => `<p>${p.replace(/\\n/g, '<br>')}</p>`).join('');
  }

  function appendMessage(role, text, isError = false) {
    const div = document.createElement('div');
    div.className = `ag-msg ${isError ? 'err' : role}`;
    if (role === 'model' && !isError) {
      div.innerHTML = formatReplyHtml(text);
      if (typeof renderMathInElement === 'function') {
        renderMathInElement(div, {
          delimiters: [
            { left: '$$', right: '$$', display: true },
            { left: '$', right: '$', display: false }
          ],
          throwOnError: false
        });
      }
    } else {
      div.textContent = text;
    }
    threadEl.appendChild(div);
    threadEl.scrollTop = threadEl.scrollHeight;
    return div;
  }

  function checkSelection() {
    if (isHidden) return;
    const sel = window.getSelection();
    const txt = sel ? sel.toString().trim() : '';
    if (!txt || txt.length < 2 || !sel.rangeCount) {
      pill.style.display = 'none';
      return;
    }
    const anchorNode = sel.anchorNode && (sel.anchorNode.nodeType === 3 ? sel.anchorNode.parentElement : sel.anchorNode);
    if (anchorNode && box.contains(anchorNode)) return;
    const rect = sel.getRangeAt(0).getBoundingClientRect();
    if (!rect || (rect.width === 0 && rect.height === 0)) {
      pill.style.display = 'none';
      return;
    }
    selectedText = txt;
    lastRect = rect;
    positionNearRect(pill, rect, 8);
  }

  document.addEventListener('mouseup', () => setTimeout(checkSelection, 10));
  document.addEventListener('touchend', () => setTimeout(checkSelection, 30));
  document.addEventListener('keyup', (e) => { if (e.shiftKey) setTimeout(checkSelection, 10); });

  pill.addEventListener('mousedown', (e) => e.preventDefault());
  pill.addEventListener('click', () => {
    isHidden = false;
    if (unhideBtn) unhideBtn.style.display = 'none';
    pill.style.display = 'none';
    quoteEl.style.display = selectedText ? 'block' : 'none';
    quoteEl.textContent = selectedText.length > 260 ? selectedText.slice(0, 257) + '…' : selectedText;
    inputEl.value = '';
    positionNearRect(box, lastRect || { left: 40, top: 80, width: 200, height: 24 }, 10);
    setTimeout(() => inputEl.focus(), 20);
  });

  function hideBox() {
    isHidden = true;
    box.style.display = 'none';
    pill.style.display = 'none';
    if (unhideBtn) unhideBtn.style.display = 'flex';
  }

  function unhideBox() {
    isHidden = false;
    if (unhideBtn) unhideBtn.style.display = 'none';
    box.style.display = 'flex';
    if (!box.style.left || !box.style.top) {
      positionNearRect(box, lastRect || { left: 40, top: 80, width: 200, height: 24 }, 10);
    }
    setTimeout(() => inputEl.focus(), 20);
  }

  function closeBox() {
    isHidden = false;
    if (unhideBtn) unhideBtn.style.display = 'none';
    box.style.display = 'none';
    pill.style.display = 'none';
  }

  if (hideBtn) hideBtn.addEventListener('click', hideBox);
  if (unhideBtn) unhideBtn.addEventListener('click', unhideBox);
  closeBtn.addEventListener('click', closeBox);
  clearBtn.addEventListener('click', () => {
    chatHistory.length = 0;
    threadEl.innerHTML = '';
    hintEl.textContent = 'Thread cleared';
  });

  document.addEventListener('mousedown', (e) => {
    if (box.style.display === 'flex' && !box.contains(e.target) && e.target !== pill && e.target !== unhideBtn) {
      hideBox();
    }
  });

  async function submitToGemini() {
    const extra = inputEl.value.trim();
    if (!extra && !selectedText) return;

    const ctx = getActiveContext();
    const userQuestion = extra || 'Explain this highlighted passage clearly in the context of the current simulation parameters.';
    const fullTurnText = selectedText
      ? `Context: ${ctx}\\nHighlighted passage:\\n"${selectedText}"\\n\\nQuestion: ${userQuestion}`
      : `Context: ${ctx}\\n\\nFollow-up question: ${userQuestion}`;

    appendMessage('user', selectedText ? `"${selectedText.slice(0, 90)}${selectedText.length > 90 ? '…' : ''}" — ${userQuestion}` : userQuestion);
    chatHistory.push({ role: 'user', parts: [{ text: fullTurnText }] });

    selectedText = '';
    quoteEl.style.display = 'none';
    inputEl.value = '';

    sendBtn.disabled = true;
    hintEl.textContent = 'Thinking…';
    const thinkingEl = appendMessage('model', 'Thinking…');

    try {
      const resp = await fetch(WORKER_URL, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ contents: chatHistory })
      });
      const data = await resp.json();
      thinkingEl.remove();

      if (!resp.ok || data.error) {
        const errMsg = (data.error && (data.error.message || data.error)) || `HTTP ${resp.status}`;
        appendMessage('model', `Error: ${errMsg}`, true);
        chatHistory.pop();
      } else {
        const reply = data?.candidates?.[0]?.content?.parts?.map(p => p.text).join('') || '(No response returned)';
        chatHistory.push({ role: 'model', parts: [{ text: reply }] });
        appendMessage('model', reply);
        hintEl.textContent = `${Math.floor(chatHistory.length / 2)} turn(s) in thread`;
      }
    } catch (err) {
      thinkingEl.remove();
      appendMessage('model', `Network error: ${err.message}`, true);
      chatHistory.pop();
    } finally {
      sendBtn.disabled = false;
      inputEl.focus();
    }
  }

  sendBtn.addEventListener('click', submitToGemini);
  inputEl.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      submitToGemini();
    } else if (e.key === 'Escape') {
      hideBox();
    }
  });
})();
</script>"""


def replace_block(html: str, start_marker: str, end_marker: str, replacement: str) -> tuple[str, bool]:
    pattern = re.compile(
        rf"({re.escape(start_marker)}).*?({re.escape(end_marker)})",
        flags=re.DOTALL,
    )
    if not pattern.search(html):
        return html, False
    updated = pattern.sub(lambda m: f"{m.group(1)}\n{replacement}\n{m.group(2)}", html, count=1)
    return updated, True


def update_html_content(html: str) -> str:
    out = html
    out, found_style = replace_block(out, "<!-- ASK_GEMINI_STYLE_START -->", "<!-- ASK_GEMINI_STYLE_END -->", ASK_GEMINI_STYLE)
    out, found_html = replace_block(out, "<!-- ASK_GEMINI_HTML_START -->", "<!-- ASK_GEMINI_HTML_END -->", ASK_GEMINI_HTML)
    out, found_script = replace_block(out, "<!-- ASK_GEMINI_SCRIPT_START -->", "<!-- ASK_GEMINI_SCRIPT_END -->", ASK_GEMINI_SCRIPT)

    if not (found_style and found_html and found_script):
        out = re.sub(r'<button id="askGeminiPill".*?</script>\s*', "", out, flags=re.DOTALL)
        bundle = f"{ASK_GEMINI_STYLE}\n{ASK_GEMINI_HTML}\n{ASK_GEMINI_SCRIPT}\n"
        if re.search(r"</body>", out, flags=re.IGNORECASE):
            out = re.sub(r"</body>", lambda m: f"{bundle}{m.group(0)}", out, count=1, flags=re.IGNORECASE)
        else:
            out = out + "\n" + bundle

    return out


def main() -> None:
    parser = argparse.ArgumentParser(description="Update EM*.html files with Ask Gemini popover.")
    parser.add_argument("--dir", type=Path, default=Path("."), help="Directory containing EM*.html files")
    parser.add_argument("--pattern", type=str, default="EM*.html", help="Glob pattern (default: EM*.html)")
    parser.add_argument("--dry-run", action="store_true", help="Preview changes without writing files")
    parser.add_argument("--backup", action="store_true", help="Save .bak copy before overwriting each file")
    args = parser.parse_args()

    files = sorted(args.dir.glob(args.pattern))
    if not files:
        print(f"No files matching '{args.pattern}' found in {args.dir.resolve()}")
        return

    changed_count = 0
    for path in files:
        original = path.read_text(encoding="utf-8")
        updated = update_html_content(original)
        if updated != original:
            changed_count += 1
            status = "[DRY-RUN] Would update" if args.dry_run else "Updated"
            print(f"{status}: {path}")
            if not args.dry_run:
                if args.backup:
                    shutil.copy2(path, path.with_suffix(path.suffix + ".bak"))
                path.write_text(updated, encoding="utf-8")
        else:
            print(f"Unchanged: {path}")

    print(f"Done. {changed_count}/{len(files)} file(s) {'would be ' if args.dry_run else ''}updated.")


if __name__ == "__main__":
    main()
