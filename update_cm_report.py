#!/usr/bin/env python3
import datetime
import json
import sqlite3
import subprocess
from pathlib import Path

KEANAPPS_DIR = Path.home() / "keanapps"
DATA_OUT = KEANAPPS_DIR / "cm-review-data.json"
CM_DB_DIR = Path.home() / ".contextcut" / "context_mode"
UPSTREAM_DIR = Path.home() / "dev" / "upstream-context-mode"
STATE_FILE = Path.home() / "dev" / "ContextCut-PRO" / ".upstream_context_mode_sha"
PROMPT_FILE = Path("/tmp/cm_upstream_update.md")
CHECK_SCRIPT = Path.home() / "dev" / "ContextCut-PRO" / "check_upstream_cm.py"


def gather_local_stats() -> dict:
    db_files = sorted(CM_DB_DIR.glob("*.db")) if CM_DB_DIR.exists() else []
    total_events = 0
    total_docs = 0
    raw_bytes = 0
    returned_bytes = 0
    recent_events = []

    for db_path in db_files:
        try:
            with sqlite3.connect(db_path) as conn:
                cur = conn.cursor()
                tables = {r[0] for r in cur.execute("SELECT name FROM sqlite_master WHERE type='table'")}
                if "events" in tables:
                    row = cur.execute(
                        "SELECT COUNT(*), COALESCE(SUM(raw_bytes),0), COALESCE(SUM(returned_bytes),0) FROM events"
                    ).fetchone()
                    total_events += row[0]
                    raw_bytes += row[1]
                    returned_bytes += row[2]
                    for ev in cur.execute(
                        "SELECT ts, event_type, tool_name, target, raw_bytes, returned_bytes, summary "
                        "FROM events ORDER BY id DESC LIMIT 10"
                    ).fetchall():
                        recent_events.append({
                            "db": db_path.name,
                            "ts": ev[0],
                            "type": ev[1],
                            "tool": ev[2],
                            "target": ev[3],
                            "raw_bytes": ev[4],
                            "returned_bytes": ev[5],
                            "summary": (ev[6] or "")[:160],
                        })
                if "documents" in tables:
                    total_docs += cur.execute("SELECT COUNT(*) FROM documents").fetchone()[0]
        except Exception:
            continue

    recent_events.sort(key=lambda x: x.get("ts") or "", reverse=True)
    saved_bytes = max(0, raw_bytes - returned_bytes)
    reduction_pct = round((saved_bytes / raw_bytes) * 100, 1) if raw_bytes > 0 else 0.0

    return {
        "session_dbs": len(db_files),
        "indexed_documents": total_docs,
        "logged_events": total_events,
        "raw_bytes": raw_bytes,
        "returned_bytes": returned_bytes,
        "saved_bytes": saved_bytes,
        "reduction_pct": reduction_pct,
        "recent_events": recent_events[:15],
    }


def check_upstream() -> dict:
    if CHECK_SCRIPT.exists():
        subprocess.run(["python3", str(CHECK_SCRIPT)], check=False)

    baseline_sha = STATE_FILE.read_text().strip() if STATE_FILE.exists() else ""
    head_sha = ""
    pending_commits = []

    if UPSTREAM_DIR.exists():
        head_sha = subprocess.check_output(
            ["git", "-C", str(UPSTREAM_DIR), "rev-parse", "HEAD"], text=True
        ).strip()
        if baseline_sha and head_sha and baseline_sha != head_sha:
            log = subprocess.check_output(
                ["git", "-C", str(UPSTREAM_DIR), "log", "--oneline", f"{baseline_sha}..{head_sha}"],
                text=True,
            ).strip()
            pending_commits = [line for line in log.splitlines() if line.strip()]

    return {
        "baseline_sha": baseline_sha[:12],
        "head_sha": head_sha[:12],
        "in_sync": bool(baseline_sha and baseline_sha == head_sha),
        "pending_commits": pending_commits,
        "prompt_ready": PROMPT_FILE.exists() and not (baseline_sha == head_sha),
        "prompt_path": str(PROMPT_FILE),
    }


def main() -> None:
    payload = {
        "generated_at": datetime.datetime.now(datetime.timezone.utc).astimezone().isoformat(timespec="seconds"),
        "local_stats": gather_local_stats(),
        "upstream": check_upstream(),
    }
    DATA_OUT.write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {DATA_OUT} ({payload['local_stats']['logged_events']} events)")

    # Auto-commit & push to EMCraft repo (matching update_cycle_data.py)
    status = subprocess.check_output(
        ["git", "-C", str(KEANAPPS_DIR), "status", "--porcelain", DATA_OUT.name], text=True
    ).strip()
    if status:
        subprocess.run(["git", "-C", str(KEANAPPS_DIR), "add", DATA_OUT.name], check=True)
        subprocess.run(
            ["git", "-C", str(KEANAPPS_DIR), "commit", "-m", "chore(cm-review): daily context-mode telemetry update"],
            check=True,
        )
        subprocess.run(["git", "-C", str(KEANAPPS_DIR), "push"], check=True)


if __name__ == "__main__":
    main()
