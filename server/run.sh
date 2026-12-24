#!/bin/bash
# One check, started every 3 hours by jobwatch.timer. Same steps as run_pc.ps1 on Windows.
set -u
HOME_DIR=/opt/jobwatch
LOG="$HOME_DIR/pc.log"
cd "$HOME_DIR/repo" || exit 1
export LOCAL_ONLY=1 PYTHONIOENCODING=utf-8 TZ=Asia/Karachi GIT_TERMINAL_PROMPT=0
export NTFY_TOPIC="$(head -n1 "$HOME_DIR/topic.txt" 2>/dev/null)"
{
  echo "=== $(date '+%Y-%m-%d %H:%M')"
  git pull --rebase --autostash -q
  "$HOME_DIR/venv/bin/python" watch.py
  git add docs/jobs_pc.json
  if ! git diff --cached --quiet; then
    git commit -q -m "update PC job list"
    git push -q || { git pull --rebase -q && git push -q; }
    echo "push exit $?"
  fi
} >> "$LOG" 2>&1
# keep the log small
tail -n 2000 "$LOG" > "$LOG.tmp" && mv "$LOG.tmp" "$LOG"
