r"""TEMPLATE — connectivity smoke test.  Adapt per ../BUILD_GUIDE.md §4c.

NOT runnable as-is. Replace <<PLACEHOLDER>>. Usage once built:  <runtime> pi_ping.py [model] [prompt] [timeout]
Expected output: `=== TEXT: pong` within the timeout.
"""
import json, os, subprocess, sys, threading

# WHY: this UTF-8 guard is a WINDOWS-SPECIFIC requirement — but apply it unconditionally. A Windows
# console defaults to a legacy codepage (e.g. cp1252), so the instant pi streams a non-ASCII byte the
# model emitted — an arrow →, an em dash, a smart quote, an accented name — an unguarded print raises
# UnicodeEncodeError and aborts an otherwise-successful run mid-output. POSIX terminals are already
# UTF-8, so reconfigure() is a harmless no-op there. It costs nothing off-Windows and saves you on it,
# so keep all three entry points (driver, ping, launcher) consistent: always force UTF-8 here too.
for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

PI_CMD = "<<PI_CMD>>"                                # TODO(Phase 1)
MODEL = sys.argv[1] if len(sys.argv) > 1 else "<<DEFAULT_MODEL>>"   # TODO(Phase 2)
PROMPT = sys.argv[2] if len(sys.argv) > 2 else "Reply with exactly one word: pong"
TIMEOUT = float(sys.argv[3]) if len(sys.argv) > 3 else 60.0

# WHY: decode pi's stdout as UTF-8 too (not the platform default) so non-ASCII model output round-trips.
popen_kw = dict(stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                text=True, encoding="utf-8", errors="replace", bufsize=1)
if sys.platform != "win32":
    popen_kw["start_new_session"] = True   # WHY: own process group so we can kill pi's whole tree (POSIX)
proc = subprocess.Popen([PI_CMD, "--mode", "rpc", "--model", MODEL, "--no-session", "--no-tools"], **popen_kw)
text, errs, done, info = [], [], threading.Event(), {}


def reader():
    try:
        for raw in proc.stdout:
            line = raw.strip()
            if not line:
                continue
            try:
                ev = json.loads(line)
            except json.JSONDecodeError:
                continue
            t = ev.get("type")           # TODO(Phase 3): verify event shapes for THIS pi version
            if t == "message_update":
                ame = ev.get("assistantMessageEvent") or {}
                if ame.get("type") == "text_delta":
                    text.append(ame.get("delta", ""))
            elif t == "agent_end":
                info["end"] = ev
                return
    finally:
        done.set()


err_thread = threading.Thread(target=lambda: errs.extend(proc.stderr), daemon=True)  # WHY: drain stderr so a bad-model/auth error is captured (and the pipe can't deadlock)
threading.Thread(target=reader, daemon=True).start()
err_thread.start()
proc.stdin.write(json.dumps({"type": "prompt", "message": PROMPT}) + "\n")
proc.stdin.flush()
done.wait(TIMEOUT)
# WHY(§4a): rpc-mode pi lingers after agent_end, and on Windows the .cmd wrapper spawns a node child a
# plain terminate() orphans — so kill the whole tree, same as the driver, even for the smoke test.
if sys.platform == "win32":
    subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True)
else:
    import signal
    try:
        os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
    except Exception:
        proc.kill()
err_thread.join(1.0)   # let stderr finish draining before we report it
ended = bool(info.get("end"))   # WHY: the real success signal is the agent_end EVENT, not that the wait returned
print("=== MODEL:", MODEL)
print("=== TEXT:", "".join(text).strip()[:500])
print("=== agent_end reached:", ended)
if not ended:
    # WHY: empty TEXT + no agent_end is almost always a bad model id / auth error. Show the stderr tail
    # (e.g. "no models match") instead of a misleading "reached: True" — that prior bug hid the cause.
    print("=== no agent_end (bad model / auth?). stderr tail:", "".join(errs)[-800:])
