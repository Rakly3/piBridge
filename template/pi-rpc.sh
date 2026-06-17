#!/usr/bin/env bash
# TEMPLATE — bash launcher.  Adapt per ../BUILD_GUIDE.md §4d.  Keep this OR pi-rpc.ps1, not both.
# Replace <<PLACEHOLDER>>. Thin wrapper over the driver; --tail just follows the live log.
set -euo pipefail
DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
DRIVER="$DIR/pi_rpc.py"                 # TODO: real driver path/name
RUNTIME="<<RUNTIME>>"                   # TODO(Phase 1): interpreter, or a project venv
LOG_DIR="<<LOG_DIR>>"
MODEL="<<DEFAULT_MODEL>>"               # TODO(Phase 2)
CWD=""; SESSION="pi-session"; TIMEOUT=300; TOOL_POLICY="--no-tools"; TAIL=0; PROMPT=""; PROMPT_FILE=""

while [[ $# -gt 0 ]]; do case "$1" in
  --cwd) CWD="$2"; shift 2;; --model) MODEL="$2"; shift 2;; --session) SESSION="$2"; shift 2;;
  --timeout) TIMEOUT="$2"; shift 2;; --tool-policy) TOOL_POLICY="$2"; shift 2;; --tail) TAIL=1; shift;;
  --prompt) PROMPT="$2"; shift 2;; --prompt-file) PROMPT_FILE="$2"; shift 2;;
  *) echo "unknown: $1" >&2; exit 1;; esac; done

LOG="$LOG_DIR/${SESSION}.log"
if [[ "$TAIL" -eq 1 ]]; then mkdir -p "$LOG_DIR"; touch "$LOG"; exec tail -f "$LOG"; fi
[[ -z "$CWD" ]] && { echo "--cwd is required" >&2; exit 1; }
[[ -z "$PROMPT" && -z "$PROMPT_FILE" ]] && { echo "provide --prompt or --prompt-file (or --tail)" >&2; exit 1; }

# WHY: every single-value arg to the (Python) driver uses the --opt=value form for uniformity — and
# it's REQUIRED for --tool-policy, whose value starts with `-` (the space form makes argparse error).
ARGS=("$DRIVER" "--model=$MODEL" "--cwd=$CWD" "--session=$SESSION" "--timeout=$TIMEOUT")
[[ -n "$TOOL_POLICY" ]] && ARGS+=("--tool-policy=$TOOL_POLICY")
if [[ -n "$PROMPT_FILE" ]]; then ARGS+=("--prompt-file=$PROMPT_FILE"); else ARGS+=("--prompt=$PROMPT"); fi
"$RUNTIME" "${ARGS[@]}"
