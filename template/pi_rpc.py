r"""TEMPLATE — pi RPC driver skeleton.  Adapt per ../BUILD_GUIDE.md §4a (and §4g for cleanup).

NOT runnable as-is. Replace every <<PLACEHOLDER>>; resolve every TODO(§…). If you build in another
language, treat this as reference pseudocode and port it. Keep the `# WHY:` comments (rule 6).

Job: launch pi in rpc mode, send one prompt, stream the transcript, return when pi reaches
`agent_end`. The PROCESS waits for pi; the calling agent does not — it backgrounds this (see
"dispatch -> wake" in the guide).
"""
import argparse
import datetime
import json
import os
import shlex
import subprocess
import sys
import threading

# WHY: Windows consoles default to a codepage that crashes mid-print on chars like → (U+2192).
# Force UTF-8 so a transcript print never aborts a successful run. Harmless elsewhere.
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

# WHY(§4a/§4f): a prompt file written into a scratch dir of THIS name is single-use and auto-consumed
# after sending (same effect as --consume). One place to change if your build's scratch dir differs;
# reusable prompt TEMPLATES live elsewhere and are NEVER auto-deleted. Explicit --consume always works.
SCRATCH_DIRNAME = ".prompts"

ap = argparse.ArgumentParser()
ap.add_argument("--model", default="<<DEFAULT_MODEL>>")        # TODO(Phase 2): the model id the user approved
ap.add_argument("--cwd", required=True)
ap.add_argument("--session", default=None)                    # reuse an id for follow-ups (§4g); None => sessionless
ap.add_argument("--no-session", action="store_true")          # force a fresh, sessionless pass even if --session is set
# verbatim pi tool flags (§4b); "" => pi's own default. Callers build every single-value arg in the
# `--opt=value` form (uniform, and required here: the value starts with `-`, so the space form
# "--tool-policy --no-tools" makes argparse error). argparse still accepts either form when parsing.
ap.add_argument("--tool-policy", default="--no-tools")
ap.add_argument("--timeout", type=float, default=300.0)
ap.add_argument("--prompt", default=None)
ap.add_argument("--prompt-file", default=None)
ap.add_argument("--consume", action="store_true")            # delete a one-shot prompt after sending
ap.add_argument("--log", default=None)
ap.add_argument("--raw", action="store_true")
ap.add_argument("--pi-cmd", default="<<PI_CMD>>")            # TODO(Phase 1): bake in the resolved pi path/command
args = ap.parse_args()

PI_CMD = args.pi_cmd
# TODO(Phase 1): if `pi` needs Node on PATH in this environment (some Windows npm setups), prepend it
# to env["Path"] here. If `pi --version` works in a clean shell, add NOTHING.

# === TRANSPORT: this driver assumes pi is LOCAL ===========================================
# It Popens pi as a local subprocess, kills it by LOCAL pid, and runs it in a LOCAL cwd. To drive a
# REMOTE pi, set --pi-cmd to an ssh invocation (e.g. `ssh user@host pi`): the RPC stream then works
# unchanged, but FOUR things become remote and MUST be adapted (see BUILD_GUIDE transport section /
# pibridge.json execution.transport):
#   1. KILL  — proc.pid is the local ssh client, NOT remote pi (closing the channel usually HUPs pi,
#              but a guaranteed kill is `ssh host kill <remote-pid>`).
#   2. --cwd — set it on the REMOTE (`ssh host 'cd /repo && pi …'`), not via popen_kw["cwd"] below.
#   3. wait --git-ahead runs git LOCALLY — point it at the remote repo over ssh.
#   4. build-time probing (pi --version/help, model resolve) happens over ssh too.
# ==========================================================================================

prompt = (open(args.prompt_file, encoding="utf-8").read() if args.prompt_file
          else (args.prompt or "Reply with one word: pong"))

log_path = args.log or os.path.join("<<LOG_DIR>>", (args.session or "no-session") + ".log")
os.makedirs(os.path.dirname(log_path) or ".", exist_ok=True)
stem = os.path.splitext(log_path)[0]
response_path = stem + ".response.md"   # WHY(§4b): clean answer only — caller reads this, not the noisy log
status_path = stem + ".status"          # WHY(§4g): last-activity stamp — O(1) liveness probe
done_path = stem + ".done"              # WHY(dispatch->wake): race-free "finished" sentinel, written LAST
_lock = threading.Lock()
_reg_lock = threading.Lock()

# WHY(§4g): register every pi we spawn so the `kill`/`cleanup` sweeps can find and kill danglers later — a crashed
# driver, an externally-killed host task, or an abandoned keep-alive can't unregister itself, so without
# this they pile up invisibly. One shared active.json in the log dir, written with an atomic replace.
# (Per-run pidfiles are the race-free alternative if MANY reviews run at once — see BUILD_GUIDE §4g.)
registry_path = os.path.join(os.path.dirname(log_path) or ".", "active.json")


def _registry_update(mutate):
    try:
        with _reg_lock:
            data = {"pis": []}
            if os.path.isfile(registry_path):
                try:
                    data = json.load(open(registry_path, encoding="utf-8"))
                except (OSError, ValueError):
                    data = {"pis": []}
            data["pis"] = mutate(data.get("pis", []))
            tmp = registry_path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(data, f, indent=2)
            os.replace(tmp, registry_path)         # atomic: a concurrent reader never sees a half-written file
    except OSError:
        pass


def register_pi(pid):
    # statusFile is the cheap last-activity signal the `kill` sweep reads to tell idle from working (per event).
    entry = {"pid": pid, "session": args.session, "started": _ts,
             "statusFile": status_path, "logFile": log_path}
    _registry_update(lambda pis: [e for e in pis if e.get("pid") != pid] + [entry])


def unregister_pi(pid):
    _registry_update(lambda pis: [e for e in pis if e.get("pid") != pid])


def logw(s):
    with _lock:
        with open(log_path, "a", encoding="utf-8") as f:
            f.write(s)


def touch_status():
    # WHY(§4g): updated on every event so a watcher can tell "working" (recent) from "stuck" (stale).
    try:
        with open(status_path, "w", encoding="utf-8") as f:
            f.write(datetime.datetime.now().isoformat(timespec="seconds"))
    except OSError:
        pass


_ts = datetime.datetime.now().isoformat(timespec="seconds")
logw(f"\n{'='*70}\n[{_ts}] model={args.model} cwd={args.cwd} session={args.session}\n")
logw(f">>> PROMPT:\n{prompt}\n\n<<< PI ({args.model}):\n")

cmd = [PI_CMD, "--mode", "rpc", "--model", args.model]
cmd += (["--session-id", args.session] if (args.session and not args.no_session) else ["--no-session"])
# WHY(§4b): pass the chosen tool policy through VERBATIM as pi's own flags instead of modeling pi's
# tool semantics here. One code path covers every shape — denylist (`--exclude-tools edit,write`),
# inspect-only allowlist (`--tools read,grep,find,ls`), or none (`--no-tools`) — and any tool flag a
# future pi version adds works with no code change. ("Read-only" is intent about the reviewed
# artifacts, not a hard sandbox; the prompt says "report only" too.) An empty policy => pi's own default.
if args.tool_policy:
    cmd += shlex.split(args.tool_policy)

# WHY(POSIX): start_new_session puts pi in its own process group so kill_tree can take the whole tree.
popen_kw = dict(stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                text=True, encoding="utf-8", errors="replace", bufsize=1, cwd=args.cwd)
if sys.platform != "win32":
    popen_kw["start_new_session"] = True
proc = subprocess.Popen(cmd, **popen_kw)
register_pi(proc.pid)   # §4g: add to active.json; unregister in `finally` after the kill

text_parts, tools_used, stderr_lines = [], [], []
done = threading.Event()
info = {}


def reader():
    try:
        for raw in proc.stdout:
            line = raw.rstrip("\r\n")
            if not line:
                continue
            if args.raw and "message_update" not in line:   # WHY(§4a): don't persist every cumulative re-dump → O(n²)
                with _lock:
                    open(stem + ".jsonl", "a", encoding="utf-8").write(line + "\n")
            try:
                ev = json.loads(line)
            except json.JSONDecodeError:
                continue
            touch_status()
            t = ev.get("type")
            # TODO(Phase 3): VERIFY these event shapes against THIS pi version before trusting them.
            if t == "response":
                info["ack"] = ev
            elif t == "message_update":
                ame = ev.get("assistantMessageEvent") or {}
                if ame.get("type") == "text_delta":
                    d = ame.get("delta", "")
                    # WHY(§4a): deltas APPEND. If your pi emits cumulative snapshots instead, REPLACE.
                    text_parts.append(d)
                    logw(d)
            elif t == "tool_execution_start":
                tools_used.append(str(ev.get("toolName") or "?"))
                logw(f"\n  [tool: {ev.get('toolName')}] {json.dumps(ev.get('args') or {})[:300]}\n")
            elif t == "tool_execution_end":
                logw(f"  [tool done: {ev.get('toolName', '?')} ok={ev.get('success', ev.get('ok'))}]\n")
            elif t == "agent_end":
                info["agent_end"] = ev
                logw(f"\n--- agent_end (stopReason={ev.get('stopReason')}) ---\n")
                return
            else:
                # WHY(§4a): log unknown/unhandled events (incl. pi 'error' events) to the transcript so a
                # surprise event shape or a failure reason is VISIBLE, not silently dropped. Verify the
                # real shapes in Phase 3; never let an unrecognized event vanish.
                logw(f"\n  [event: {t}] {line[:300]}\n")
    finally:
        done.set()  # WHY: stdout closing (pi crashed) must also release the wait — never hang to timeout


def drain_stderr():
    try:
        for ln in proc.stderr:
            stderr_lines.append(ln)
    except Exception:
        pass


def kill_tree(pid):
    # WHY: rpc-mode pi stays alive after agent_end awaiting input, so ALWAYS kill — success or timeout.
    if sys.platform == "win32":
        # WHY: taskkill /T kills the node child the .cmd wrapper spawns; terminate() alone orphans it.
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)], capture_output=True)
    else:
        import signal
        try:
            os.killpg(os.getpgid(pid), signal.SIGKILL)
        except Exception:
            proc.kill()


try:
    threading.Thread(target=reader, daemon=True).start()
    threading.Thread(target=drain_stderr, daemon=True).start()
    proc.stdin.write(json.dumps({"type": "prompt", "message": prompt}) + "\n")
    proc.stdin.flush()
    ok = done.wait(args.timeout)
finally:
    kill_tree(proc.pid)
    unregister_pi(proc.pid)   # §4g: clean exit removes our entry; only crashes/external-kills leave danglers to sweep

response_text = "".join(text_parts).strip()
# WHY(§4b): full clean answer to a sidecar so the caller reads the whole thing once, no truncated tail.
try:
    open(response_path, "w", encoding="utf-8").write(response_text + ("\n" if response_text else ""))
except OSError:
    pass
# WHY(dispatch->wake): .done is written LAST, after the sidecar is flushed, so its presence == complete.
try:
    open(done_path, "w", encoding="utf-8").write(info.get("agent_end") and "ok" or "incomplete")
except OSError:
    pass

print("=== LOG:", log_path)
print("=== RESPONSE_FILE:", response_path)
print("=== TEXT:\n" + response_text[:2000])
if not info.get("agent_end"):
    # WHY(§4a / dispatch->wake): no agent_end => TIMED OUT (wait expired) or CRASHED (stdout closed
    # first — e.g. an unresolvable model id or an auth error). Either way, surface the stderr tail so the
    # cause (e.g. "no models match") is visible, instead of an empty answer that merely looks indecisive.
    why = "TIMED OUT (turn killed)" if not ok else "ENDED without agent_end (crash / bad model?)"
    print(f"=== {why}. stderr tail:", "".join(stderr_lines)[-800:])

# WHY(§4a): a one-shot prompt has done its job once sent; a file in a piBridge-owned scratch dir is
# single-use. Best-effort — cleanup must never fail the run. (Reusable templates are NOT scratch.)
if args.prompt_file and (args.consume or os.path.basename(os.path.dirname(os.path.abspath(args.prompt_file))) == SCRATCH_DIRNAME):
    try:
        os.remove(args.prompt_file)
    except OSError:
        pass
