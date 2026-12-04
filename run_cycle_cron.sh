#!/usr/bin/env bash
set -euo pipefail

export PATH="/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin"
cd /home/steve/keanapps

# Load FRED_API_KEY if stored in ~/.bashrc or ~/.profile (non-interactive safe)
if [ -f "$HOME/.env" ]; then
  set -a
  source "$HOME/.env"
  set +a
fi

# Prevent overlapping runs
exec 9>/tmp/cycle_update.lock
flock -n 9 || exit 0

echo "=== $(date -u +%Y-%m-%dT%H:%M:%SZ) ==="

# 1. Regenerate cycle-data.json and gdelt_state.json
python3 update_cycle_data.py

# 2. Only commit & push if cycle-data.json or gdelt_state.json actually changed
if ! git diff --quiet -- cycle-data.json gdelt_state.json; then
  git add cycle-data.json gdelt_state.json
  git commit -m "chore: daily cycle-data.json update ($(date -u +%Y-%m-%d))"
  git pull --rebase --autostash origin main
  git push origin main
else
  echo "No changes to commit."
fi
