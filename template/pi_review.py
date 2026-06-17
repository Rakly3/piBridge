r"""TEMPLATE — review + wait + kill + cleanup skeleton.  Adapt per ../BUILD_GUIDE.md §4b, §4g.

NOT runnable as-is. Replace <<PLACEHOLDER>>; resolve TODO(§…). Port if not Python. Keep `# WHY:`.

Subcommands — agent-invokable CLI commands (the agent runs these as shell/background calls; they are
NOT user-facing slash commands). review/wait are each launched as ONE background task (see
dispatch->wake); kill/cleanup/manifest are quick synchronous calls.
  review    drive a read-only pi review, surface pi's CLEAN answer, encode the verdict in the exit code
  wait      bounded poll on external state (git commit, file)           exit 0 met / 2 timeout / 1 error
  kill      kill pi processes idle past a threshold (§4g); OFF BY DEFAULT — pass --force to run
  cleanup   kill ALL dangling registered pi sessions (explicit kill-all; --dry-run to preview)
  manifest  print this install's pibridge.json (host/runtimes/execution/pi/routing/paths/prefs) to stdout
"""
from __future__ import annotations
import argparse, json, os, re, subprocess, sys, time

for _s in (sys.stdout, sys.stderr):
    try:
        _s.reconfigure(encoding="utf-8", errors="replace")
    except (AttributeError, ValueError):
        pass

_HERE = os.path.dirname(os.path.abspath(__file__))
_PI_RPC = os.path.join(_HERE, "pi_rpc.py")          # TODO: point at your driver's real path/name
_MANIFEST = "<<MANIFEST_PATH>>"                     # Phase 6: abs path to pibridge.json; falls back to next to this tool
_KILL_ENABLED = False   # §4g: the idle `kill` sweep is OFF by default (it KILLS pi processes). `kill --force` runs
                        # it anyway; the build may set this True. `cleanup` (kill-all) is always explicit, ignores this.

# WHY(§4b): two gates. <<…>> markers are a CUSTOMIZABLE default (override with --markers); this is one
# example workflow, not the only use. Priority order breaks positional ties (earlier wins).
DEFAULT_MARKERS = ("READY TO BUILD", "REVISE FIRST", "OVERALL: SHIP", "OVERALL: REWORK")


def scan_markers(text: str, markers: tuple[str, ...]) -> str | None:
    """The decisive verdict = the marker whose LAST occurrence is latest in the text.
    `markers` is in priority order, so on a positional tie the earlier (higher-priority) marker wins:
    we update only on a STRICTLY greater index, so the first marker to reach a given position keeps it.
    WHY: we scan pi's CLEAN answer (the .response.md sidecar), which never contains the echoed prompt,
    so there is no prompt-contamination to strip. (Scanning the raw transcript would need that.)"""
    low = text.lower()
    best_idx, best = -1, None
    for m in markers:
        idx = low.rfind(m.lower())
        if idx > best_idx:          # latest wins; equal index => earlier-priority marker (already set) keeps it
            best_idx, best = idx, m
    return best


def cmd_review(a) -> int:
    markers = tuple(s.strip() for s in a.markers.split(",") if s.strip()) if a.markers else DEFAULT_MARKERS
    log_path = a.out or os.path.join("<<LOG_DIR>>", f"review-{a.name or 'unnamed'}.log")
    stem = os.path.splitext(log_path)[0]
    response_path, done_path = stem + ".response.md", stem + ".done"

    # WHY(§4g): --attach RE-MONITORS an already-running review (bounded wait for .done, NEVER re-dispatch).
    # It locates the run from the same --name/--out used at dispatch and needs NEITHER a prompt file nor
    # --cwd, so it short-circuits BEFORE the dispatch-only guards below (and before the artifact wipe, so
    # it can't clobber the in-flight run). Pass the same --name/--out you dispatched with.
    if a.attach:
        return _await_done(done_path, response_path, markers, a.timeout)

    # Dispatch path only: a readable prompt file and a --cwd are required (attach needs neither, above).
    if not (a.message_file and os.path.isfile(a.message_file)):
        print(f"PI_VERDICT: NONE\nERROR: no prompt file: {a.message_file}"); return 1
    if not a.cwd:
        print("PI_VERDICT: NONE\nERROR: --cwd is required to dispatch a review"); return 1
    os.makedirs(os.path.dirname(log_path) or ".", exist_ok=True)   # only the dispatch path creates the log dir

    for p in (log_path, response_path, done_path, stem + ".status", stem + ".jsonl"):  # fresh artifacts: scan only THIS run
        try: os.remove(p)
        except OSError: pass

    cmd = ["<<RUNTIME>>", _PI_RPC, f"--model={a.model}", f"--cwd={a.cwd}", f"--timeout={a.timeout}",
           f"--tool-policy={a.tool_policy}", f"--prompt-file={a.message_file}", f"--log={log_path}"]
    # NOTE: <<RUNTIME>> = your interpreter (Phase 1). Every single-value arg uses the `--opt=value` form
    # for uniformity — and it's REQUIRED for --tool-policy (its value starts with `-`, so the space form
    # "--tool-policy --no-tools" makes argparse error). Boolean flags below stay bare. Names match §4a.
    if a.session: cmd.append(f"--session={a.session}")
    if a.no_session: cmd.append("--no-session")   # WHY(§4g): forward the independent/unbiased-pass flag to the driver
    if a.consume: cmd.append("--consume")
    print(f"PI_REVIEW: dispatching (model={a.model} cwd={a.cwd})\nPI_LOG: {log_path}", flush=True)
    # WHY(dispatch->wake): if THIS host's background-task timeout kills the process TREE (not just signals
    # the agent), spawn the driver DETACHED here (new process group / DETACHED_PROCESS) so a check-in
    # timeout can't abort an in-progress review — the result still lands in the sidecar + .done and
    # `review --attach` re-monitors it. On a signal-only host (e.g. Claude Code) this plain call is fine.
    try:
        subprocess.run(cmd, timeout=a.timeout + 60)
    except subprocess.TimeoutExpired:
        print("PI_VERDICT: NONE\nERROR: wall-clock timeout"); return 1
    return _await_done(done_path, response_path, markers, 0)


def _await_done(done_path, response_path, markers, wait_secs) -> int:
    # On a normal (blocking) host the driver subprocess already returned and .done exists, so wait_secs
    # is 0 and we read immediately. On re-attach we bounded-poll for the .done sentinel (the driver writes
    # it LAST, after the sidecar is flushed) so a "still running" review isn't misread as "no verdict".
    if wait_secs > 0:
        for _ in range(max(1, int(wait_secs // 3))):   # WHY: bounded — fixed iteration count, never an open-ended wait
            if os.path.exists(done_path):
                break
            time.sleep(3)
    clean = ""
    try:
        clean = open(response_path, encoding="utf-8").read().strip()
    except OSError:
        pass
    verdict = scan_markers(clean, markers) if clean else None
    print("PI_RESPONSE:\n" + clean if clean else "PI_RESPONSE: <empty>", flush=True)  # WHY(§4b): FULL answer, no tail
    if verdict:
        print(f"PI_VERDICT: {verdict}"); return 0
    print("PI_VERDICT: NONE"); return 3


def _git_ahead(repo, branch, base) -> int:
    # WHY(transport): runs git LOCALLY. If the repo lives on a REMOTE pi host (manifest
    # execution.transport=ssh), this polls the WRONG machine — wrap the git call in `ssh host …` so it
    # checks the remote repo. Local pi (the default) needs no change.
    out = subprocess.run(["git", "-C", repo, "rev-list", "--count", f"{base}..{branch}"],
                         capture_output=True, text=True)
    return int((out.stdout or "0").strip() or "0") if out.returncode == 0 else -1


def cmd_wait(a) -> int:
    interval, max_iters = max(5, a.interval), max(1, a.max_iters)   # WHY: bounded — cap ≈ interval*max_iters
    msg_re = re.compile(a.require_msg) if a.require_msg else None
    for i in range(1, max_iters + 1):
        if a.git_ahead:
            branch, base = a.git_ahead
            n = _git_ahead(a.cwd, branch, base)
            if n < 0:
                print("PI_WAIT: ERROR (bad repo/branch/base or git failed)"); return 1  # WHY(§4b): error != "not yet"
            if n > 0:
                subj = subprocess.run(["git", "-C", a.cwd, "log", "-1", "--format=%s", branch],
                                      capture_output=True, text=True).stdout.strip()
                if msg_re and not msg_re.search(subj):   # WHY: ignore the intermediate red: commit in 2-commit TDD
                    pass
                else:
                    print(f"PI_WAIT: MET iter={i} ahead={n}"); return 0
        elif a.file_regex:
            fpath, pat = a.file_regex
            try:
                if re.search(pat, open(fpath, encoding="utf-8", errors="replace").read(), re.M):
                    print(f"PI_WAIT: MET iter={i}"); return 0
            except OSError:
                pass
        if i < max_iters:
            time.sleep(interval)
    print("PI_WAIT: TIMEOUT"); return 2


def _pid_alive(pid: int) -> bool:
    # WHY: must NOT use os.kill(pid, 0) on Windows — there it maps to TerminateProcess and would KILL the
    # pid. Use a non-destructive query per platform.
    if sys.platform == "win32":
        out = subprocess.run(["tasklist", "/FI", f"PID eq {pid}", "/NH"], capture_output=True, text=True)
        return str(pid) in (out.stdout or "")
    try:
        os.kill(pid, 0); return True            # signal 0 = existence check on POSIX
    except ProcessLookupError:
        return False
    except (PermissionError, OSError):
        return True                              # exists but not ours -> still "alive"


def _kill_tree(pid: int) -> None:
    # Same tree-kill as the driver (§4a): pi lingers and its wrapper spawns a child a plain kill orphans.
    if sys.platform == "win32":
        subprocess.run(["taskkill", "/F", "/T", "/PID", str(pid)], capture_output=True)
    else:
        import signal
        try:
            os.killpg(os.getpgid(pid), signal.SIGKILL)
        except OSError:
            try: os.kill(pid, signal.SIGKILL)
            except OSError: pass


def _idle_seconds(entry: dict, now: float) -> float:
    # Idle = seconds since the driver last touched this run's .status (it stamps it on EVERY pi event),
    # falling back to the log's mtime. An active review keeps these fresh, so it never looks idle.
    for key in ("statusFile", "logFile"):
        p = entry.get(key)
        if p and os.path.isfile(p):
            try: return now - os.path.getmtime(p)
            except OSError: pass
    return -1.0                                  # no activity signal -> unknown; do NOT kill on a guess


def _sweep(reg, should_kill, dry_run=False):
    # Shared sweep for kill + cleanup. Reads the registry the driver writes; for each entry: prune dead
    # pids, and for live ones kill (by REGISTERED pid — never by name) when `should_kill(entry, now)`.
    # Writes survivors back atomically. Returns (killed, pruned, kept) lists, or None if no registry.
    # CAVEAT (PID reuse): if a registered pid died and the OS reassigned it, we could act on the new
    # owner. `kill` guards with a generous idle threshold; cleanup is blunt by design (use --dry-run to
    # preview). To harden, record each pi's process start-time at registration and re-verify it here.
    try:
        pis = json.load(open(reg, encoding="utf-8")).get("pis", [])
    except (OSError, ValueError):
        return None
    now = time.time()
    kept, killed, pruned = [], [], []
    for e in pis:
        pid = e.get("pid")
        if not isinstance(pid, int):
            continue
        if not _pid_alive(pid):
            pruned.append(pid); continue                 # already gone -> drop from the registry
        if should_kill(e, now):
            if not dry_run:
                _kill_tree(pid)
            killed.append((pid, e.get("session")))
        else:
            kept.append(e)
    if not dry_run:
        try:                                             # write back survivors; killed + dead are removed
            tmp = reg + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump({"pis": kept}, f, indent=2)
            os.replace(tmp, reg)
        except OSError:
            pass
    return killed, pruned, kept


def cmd_kill(a) -> int:
    # WHY(§4g): per-call kills aren't bulletproof (a crashed driver / killed host task / abandoned
    # keep-alive can't unregister), so idle pi accumulates. This sweep kills pi still ALIVE but IDLE past
    # the threshold. OFF BY DEFAULT (it kills processes) — pass --force, or the build sets _KILL_ENABLED.
    if not (a.force or _KILL_ENABLED):
        print("PI_KILL: disabled by default — pass --force to run the idle sweep, or use `cleanup` to kill all")
        return 0
    reg = a.registry or os.path.join("<<LOG_DIR>>", "active.json")
    threshold = a.idle_min * 60
    res = _sweep(reg, lambda e, now: _idle_seconds(e, now) >= threshold)   # >=0 only; never kill on unknown idle
    if res is None:
        print(f"PI_KILL: no readable registry at {reg} — nothing to kill"); return 0
    killed, pruned, kept = res
    print(f"PI_KILL: killed={len(killed)} pruned_dead={len(pruned)} kept={len(kept)} "
          f"(idle>={a.idle_min}m, registry={reg})")
    for pid, sess in killed:
        print(f"  killed pid={pid} session={sess}")
    return 0


def cmd_cleanup(a) -> int:
    # §4g: the explicit "kill ALL dangling sessions" command — kills every ALIVE registered pi regardless
    # of idle time and clears the registry. Always runs when invoked (it IS the deliberate override); not
    # gated by _KILL_ENABLED. Destructive — use --dry-run first to see exactly what it would kill.
    reg = a.registry or os.path.join("<<LOG_DIR>>", "active.json")
    res = _sweep(reg, lambda e, now: True, dry_run=a.dry_run)
    if res is None:
        print(f"PI_CLEANUP: no readable registry at {reg} — nothing to clean"); return 0
    killed, pruned, _ = res
    verb = "would kill" if a.dry_run else "killed"
    print(f"PI_CLEANUP: {verb}={len(killed)} pruned_dead={len(pruned)} (registry={reg})")
    for pid, sess in killed:
        print(f"  {verb} pid={pid} session={sess}")
    return 0


def cmd_manifest(a) -> int:
    # WHY: agent-invokable — let a session read THIS install's resolved facts (host, runtimes, execution
    # context, pi RPC shapes, gate routing, file locations, prefs) WITHOUT knowing the manifest's path.
    # Prints raw JSON to stdout (pipe straight into a parser); errors go to stderr so stdout stays clean.
    path = a.path or (_MANIFEST if os.path.isfile(_MANIFEST) else os.path.join(_HERE, "pibridge.json"))
    try:
        sys.stdout.write(open(path, encoding="utf-8").read())
    except OSError as e:
        print(f"PI_MANIFEST: ERROR reading {path}: {e}", file=sys.stderr); return 1
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(); sub = ap.add_subparsers(dest="sub", required=True)
    r = sub.add_parser("review")
    r.add_argument("--message-file", "-f", dest="message_file")
    r.add_argument("--out", "-o"); r.add_argument("--name")
    r.add_argument("--model", default="<<DEFAULT_MODEL>>")        # TODO(Phase 2)
    r.add_argument("--cwd", default=None)   # required to DISPATCH (validated in cmd_review); --attach needs no cwd
    r.add_argument("--timeout", type=float, default=300.0)
    r.add_argument("--markers", default=None)
    r.add_argument("--tool-policy", default="<<TOOL_POLICY>>")    # TODO(§4b): e.g. "--exclude-tools edit,write"
    r.add_argument("--session", default=None)
    r.add_argument("--no-session", action="store_true", help="force an independent, sessionless pass (forwarded to the driver, §4g)")
    r.add_argument("--consume", action="store_true")
    r.add_argument("--attach", action="store_true", help="re-monitor a running review by --name/--out; no re-dispatch (§4g)")
    r.set_defaults(func=cmd_review)
    w = sub.add_parser("wait"); w.add_argument("--cwd", required=True)
    w.add_argument("--git-ahead", nargs=2, metavar=("BRANCH", "BASE"))
    w.add_argument("--require-msg"); w.add_argument("--file-regex", nargs=2, metavar=("FILE", "REGEX"))
    w.add_argument("--interval", type=int, default=15); w.add_argument("--max-iters", type=int, default=40)
    w.set_defaults(func=cmd_wait)
    p = sub.add_parser("kill")
    p.add_argument("--idle-min", type=int, default=10)   # idle-kill threshold in minutes (~10 default; overridable)
    p.add_argument("--registry", default=None, help="path to active.json (default: <<LOG_DIR>>/active.json)")
    p.add_argument("--force", action="store_true", help="run the idle sweep even though it is disabled by default")
    p.set_defaults(func=cmd_kill)
    c = sub.add_parser("cleanup")                        # kill ALL dangling registered pi sessions (always explicit)
    c.add_argument("--registry", default=None, help="path to active.json (default: <<LOG_DIR>>/active.json)")
    c.add_argument("--dry-run", action="store_true", help="list what would be killed without killing")
    c.set_defaults(func=cmd_cleanup)
    mf = sub.add_parser("manifest")
    mf.add_argument("--path", default=None, help="override the pibridge.json path (default: baked-in / next to this tool)")
    mf.set_defaults(func=cmd_manifest)
    a = ap.parse_args(); return a.func(a)


if __name__ == "__main__":
    raise SystemExit(main())
