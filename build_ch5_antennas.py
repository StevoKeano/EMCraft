#!/usr/bin/env python3
"""Generate the CHAPTER 5 EMCraft antenna lab modules into EM-ANTENNAS-CH5.html.

This file keeps only the network streaming (LLM completion) and the staged
file I/O (seed -> /tmp stage -> live target). The prompt contract, per-module
specs, prompt assembly, and the HTML/JS sanitizer/verifier live in
ch5_build_helpers.py and are unit-tested in tests/test_build_ch5_antennas.py.
"""
import json
import os
import re
import shutil
import subprocess
import sys
import time
import urllib.request

from ch5_build_helpers import (
    ANCHOR,
    API_CONTRACT,
    MODULES,
    build_prompt,
    sanitize_js,
    verify_html,
)

SLUG = "em_ch5_antennas"
CHAPTER_LABEL = "CHAPTER 5"
TARGET_FILENAME = "EM-ANTENNAS-CH5.html"
LIVE_TARGET = f"/home/steve/keanapps/{TARGET_FILENAME}"
STAGE_DIR = f"/tmp/{SLUG}_stage"
STAGE_HTML = f"{STAGE_DIR}/{TARGET_FILENAME}"

BASE_URL = "http://192.168.137.1:8080/v1"
MODEL = "deepseek-v4.1-flash"
MAX_ATTEMPTS = 5


# --------------------------------------------------------------------------
# Network: streaming LLM completion
# --------------------------------------------------------------------------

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


# --------------------------------------------------------------------------
# Staged file I/O
# --------------------------------------------------------------------------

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


def prepare_stage() -> None:
    """Seed the staging copy (and the live target when absent) from any candidate."""
    os.makedirs(STAGE_DIR, exist_ok=True)
    os.makedirs(os.path.dirname(LIVE_TARGET), exist_ok=True)
    if not os.path.exists(STAGE_HTML):
        seed = resolve_seed_html()
        shutil.copy2(seed, STAGE_HTML)
        if not os.path.exists(LIVE_TARGET):
            shutil.copy2(seed, LIVE_TARGET)


def persist_stage(html: str) -> None:
    open(STAGE_HTML, "w", encoding="utf-8").write(html)
    shutil.copy2(STAGE_HTML, LIVE_TARGET)


# --------------------------------------------------------------------------
# Orchestration
# --------------------------------------------------------------------------

def attempt_generate(html: str, expected_ids: list[str], prompt: str) -> tuple[str, list[str]]:
    """Generate one module, sanitize it, splice before the anchor, verify.

    Returns the candidate HTML plus all verified module ids; raises on any
    contract/syntax violation so the caller can retry."""
    clean_js = sanitize_js(stream_completion(prompt))
    if "modules.push(" not in clean_js:
        raise AssertionError("Output missing modules.push(")
    candidate_html = html.replace(ANCHOR, f"{clean_js}\n{ANCHOR}", 1)
    found = verify_html(candidate_html, expected_ids)
    return candidate_html, found


def main() -> None:
    node_ver = subprocess.check_output(["node", "-v"], text=True).strip()
    print(f"Node.js {node_ver}", flush=True)

    prepare_stage()
    html = open(STAGE_HTML, encoding="utf-8").read()
    verify_html(html, [])

    total = len(MODULES)
    expected_ids: list[str] = []

    for idx, (mod_id, mod_title, spec) in enumerate(MODULES, start=1):
        expected_ids.append(mod_id)
        if re.search(rf"id:\s*['\"]{re.escape(mod_id)}['\"]", html):
            print(f"[{idx}/{total}] {mod_id}: SKIP (already verified)", flush=True)
            continue

        prompt = build_prompt(idx, total, mod_id, mod_title, spec)
        passed = False
        for attempt in range(1, MAX_ATTEMPTS + 1):
            print(f"[{idx}/{total}] {mod_id} (attempt {attempt})...", flush=True)
            t_start = time.time()
            try:
                html, found = attempt_generate(html, expected_ids, prompt)
                persist_stage(html)
                dt = time.time() - t_start
                print(f"  PASS ({dt:.1f}s): PASS: Verified {len(found)} modules {found}", flush=True)
                passed = True
                break
            except Exception as exc:
                dt = time.time() - t_start
                print(f"  FAIL ({dt:.1f}s): {exc}", flush=True)

        if not passed:
            print(f"ERROR: {mod_id} failed all {MAX_ATTEMPTS} attempts.", flush=True)
            sys.exit(1)

    verify_html(open(LIVE_TARGET, encoding="utf-8").read(), expected_ids)
    print(f"ALL {total} {CHAPTER_LABEL} MODULES GENERATED AND VERIFIED!", flush=True)


if __name__ == "__main__":
    main()
