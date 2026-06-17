#!/usr/bin/env bash
# TEMPLATE — bash watcher.  Adapt per ../BUILD_GUIDE.md §4d.  Keep this OR pi-watch.ps1.
# Opens a terminal that live-follows a session transcript; falls back to in-place tail if headless.
set -euo pipefail
LOG_DIR="<<LOG_DIR>>"; SESSION="pi-session"
# accept both `pi-watch.sh --session <name>` and a bare `pi-watch.sh <name>`; default pi-session
case "${1:-}" in
  --session) SESSION="${2:-$SESSION}";;
  ?*)        SESSION="$1";;
esac
LOG="$LOG_DIR/${SESSION}.log"; mkdir -p "$LOG_DIR"; touch "$LOG"
INNER="echo 'Following $LOG (Ctrl+C to stop)'; tail -f '$LOG'"
# TODO(Phase 1): use the terminal emulator you detected; fall back to in-place tail when none.
for term in gnome-terminal kitty konsole xterm; do
  if command -v "$term" &>/dev/null; then "$term" -e bash -c "$INNER; exec bash" & exit 0; fi
done
echo "No terminal emulator found; tailing here."; exec tail -f "$LOG"
