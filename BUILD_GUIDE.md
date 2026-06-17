# piBridge — Agent Build Guide

**Audience: an AI coding agent (Claude Code, pi, Cursor, etc.) building piBridge for the user whose
machine you are on right now.**

You are going to build **piBridge** — a small tool that drives a local **`pi`** agent over its
`--mode rpc` JSONL protocol so your agent can **dispatch tasks** to it — read-only review gates and bounded waits being the built-in conveniences. The reason this is a
*build guide* and not a ready-made script: a universal tool would have to anticipate every OS, every
`pi` install, every configured provider/model, every community package, and every language
preference — and still get them subtly wrong. **You don't have to anticipate. You can look when given explicit permission by the user.** Probe
*this* system, ask the user what only they can answer, and bake the resolved facts in.

**Starting scaffolding:** the [`template/`](template/) subfolder holds **skeletons** for every file
below (driver, `review`/`wait`/`kill`/`cleanup`, ping, launchers, watcher, tests, `SKILL.md`, the build README,
the `pibridge.json` manifest, and prompt templates), with env-specific bits as `<<PLACEHOLDER>>`s and `# TODO(§…)` markers pointing
back here. Copy each out to where it belongs and fill it in — don't edit in place, and don't ship a
skeleton unmodified. See [`template/README.md`](template/README.md).

**About the code in this guide:** the snippets are **illustrative reference** (mostly shown in
Python for concreteness). They show *what* each piece must do, not *what to type*. **Reimplement
them in the language you and the user choose (Phase 0), adapted to this machine.** Do not copy them
verbatim; do not assume Python.

Work through the phases in order. Each ends with an **acceptance check** — do not proceed until it
passes. If at any point you cannot satisfy a step within this environment's constraints
(permissions, sandboxing, missing tools), **stop and tell the user exactly what you need** rather
than guessing or half-building — see Phase 0d.

---

## Non-negotiable rules for you, the building agent

These bound how you gather information, make decisions, and record them. They override convenience.
When in doubt, stop and ask.

1. **Get permission before running commands that inspect the user's pi setup** — `pi list` (installed
   packages), `pi config`, `pi --list-models`, or reading pi's config files. The issue isn't that
   these leak deep secrets: `pi --list-models`, for instance, lists what the install *supports*, not
   what's actually configured or usable — so it won't even tell you what to wire in. The rule is
   simpler — **you don't run commands that probe the user's environment without an OK, and asking the
   user is the more reliable answer anyway.** Neutral, non-inspecting commands (`pi --version`,
   `pi --help` / `pi -h`) are fine to run; capturing `pi --help` to a build reference early is
   actively encouraged (Phase 1).
2. **Never ask for or handle secrets.** You do not need API keys, tokens, or account/login data —
   ever. `pi` already reads provider keys from the environment at runtime and the bridge inherits
   that. If you think you need a secret, you've taken a wrong turn — stop and reconsider.
3. **Configuring pi is out of scope.** Assume the user's pi is already set up with whatever providers
   and packages they use. You build the bridge around what they *tell you* to use; you do **not**
   install, configure, or validate pi or its providers. If verification later fails because pi has no
   working model, **report it and let the user fix their pi config** — don't try to fix it yourself.
4. **Ask up front; ask at every wall.** Batch the *decisions* you need (language, location, which
   model(s) + routing, any custom providers/packages to support, read-only policy) into clear
   questions **before** building. When you hit a wall, an ambiguity, or a choice only the user can
   make, **stop and ask** rather than assume the answer or paper over it.
5. **Probe neutral facts yourself; ask only for decisions and config.** Don't make the user a
   manual oracle for things you can just check — the OS, the shell, whether `pi` is on PATH, runtime
   versions, whether you're in a venv / container / global install. With consent to run commands
   (which the permission system grants when it prompts), **investigate these yourself** — don't ask
   "is pi on PATH?". Reserve asking for **(a)** decisions only the user can make (rule 4) and **(b)**
   inspecting their pi *configuration* (rule 1). The line: neutral technical fact → probe it;
   preference or private setup → ask.
6. **Record *why*, not just *what*.** Every deliberate tradeoff you bake into the build gets a short
   `# WHY:` comment (or your language's equivalent) at the point of decision — the process-tree kill,
   the clean-answer sidecar, the bounded waits, the verbatim tool-policy passthrough, any unusual flag.
   A later review (pi's or a human's) then *reads the intent instead of "fixing" it.* The `template/`
   skeletons already carry these `# WHY:` notes — keep them and add your own. (This is the rule the
   templates' `(rule 6)` citations refer to.)

---

## What piBridge does (the behavioral contract — identical on every system)

**The core principle is non-blocking dispatch** — the way an orchestrating agent should interact with
*any* agent it drives, pi included: **fire the task as a background job and keep working; its
completion (or its `.done` sentinel) is the wake — no polling, no heartbeat, never a blocking wait.**
(A host with no async/notify is a *degraded* mode — see "The dispatch → wake integration".) Everything
below serves this principle.

The bridge's commands are **agent-invoked** — your agent runs them as shell/background calls; they are
**not** user-facing slash commands. Two carry this core behavioral contract:

- **`review`** — drives a read-only pi review over a prompt file to completion: the *backgrounded
  bridge process* waits for pi's `agent_end` (it's the thing driving pi), captures pi's clean answer,
  scans it for a **verdict marker**, and **encodes the verdict in the exit code**. Your agent isn't
  waiting — it's off doing other work until the task wakes it:
  - `0` → a marker was found (print `PI_VERDICT: <marker>` + the full answer as `PI_RESPONSE:`)
  - `3` → pi finished but **no** marker (indecisive/malformed review)
  - `1` → pi failed / timed out / no output
- **`wait`** — a **bounded** poller (hard cap = interval × max-iters) for state nothing notifies you
  about, e.g. a Cursor commit landing on a branch. Exit `0` = condition met, `2` = timed out.

The other subcommands — `kill`, `cleanup`, `manifest` — are quick synchronous maintenance/introspection
calls, **not** part of the dispatch contract (see §4g and Phase 6).

**Two layers — don't conflate them.** The *bridge process* internally waits for pi's `agent_end` —
that's its job (drive pi, capture the answer) — but **your agent never waits on it.** You launch the
bridge as a background task and keep working; its exit (or `.done`) wakes you. That internal wait is
exactly what makes it a clean background task — it finishes the instant the task is done. So
wherever this guide says "waits for pi" / "blocks until `agent_end`," it means *the backgrounded
process*, **never your agent.**

Default verdict markers, in priority order (first wins on a positional tie):
`READY TO BUILD`, `REVISE FIRST`, `OVERALL: SHIP`, `OVERALL: REWORK`.

This *mechanism* — commands, exit-code semantics, and the clean-answer behavior — is the same
everywhere. **Everything else is local:** the language, paths, how processes are killed, the shell,
which model(s) run which gate, and the tool policy. Keep the mechanism; tune the plumbing.

**The gate workflow is just one (usable) example.** At bottom piBridge is *how the orchestrating agent
talks to pi* — dispatch a prompt, let pi work, get the result back — **not** a fixed set of allowed
actions. Anything pi can do is reachable through it: code review, design research, critique, a quick
Q&A, a bounded wait, **or tasking pi to use its own tools and skills** (e.g. "run your `autoresearch`
skill on X" if that pi has one, "use your web-search tool", any skill/tool the install provides).
**"Read-only" is the review gate's default tool policy, not a property of the bridge** — it's
`--exclude-tools edit,write` so a *review* can't change what it reviews; set a more permissive
`--tool-policy` and pi does as much as the user allows (writes, runs, researches). The design→brief→code
gate loop, the default verdict markers, and the prompt templates are a **starting point the user and
their agent can replace or extend** (custom markers via `--markers`, their own templates, whatever
workflow fits). Build the mechanism to be general; ship the gate loop as a ready example, not a cage.

---

## The dispatch → wake integration (host-specific — get this exactly right)

**This is the most important environment-specific piece, and the one most likely to differ between
interfaces.** piBridge's whole value is: **fire one background `task`; its completion is your wake —
no polling, no heartbeat.** That depends on the **host** (the agent harness running the orchestrating
agent) providing two things: (1) a way to **launch a long command without blocking** the agent's
turn, and (2) a **notification/wake when it finishes**.

**Non-blocking is a core concept, not a nicety.** The point isn't just to avoid a frozen turn — it's
that the orchestrating agent stays **free to do other work while pi works in parallel.** A common,
high-value pattern: the agent dispatches a pi review, then **does its own independent review of the
same diff while pi runs**, and **compares notes** when pi returns — two independent passes for one
wall-clock wait. Any wiring that blocks the agent until pi finishes **loses this**, so treat
non-blocking as a requirement and a synchronous-only host as a degraded mode to flag (below).

The bridge scripts themselves are **host-agnostic** — they block until pi's `agent_end`, then print
the verdict and exit, which is the ideal shape for a backgrounded task. **What differs per
environment is how the orchestrating agent launches the bridge and receives the done-signal.**
**Ask the user which interface(s) will drive the bridge**, identify that host's mechanism, wire to
it, and **document it in the installed `SKILL.md`** so future sessions use it correctly:

- **Claude Code CLI / Claude Desktop** (the reference, and what most users have): launch with the
  host's background facility (a `run_in_background` Bash/PowerShell tool call); the host emits a
  **completion notification** that re-invokes the agent. **One backgrounded `task` = one wake.** Do
  **not** add a second poller or a long `ScheduleWakeup` heartbeat — the completion *is* the wake.
- **pi driving pi** (pi as orchestrator calling another pi rpc instance): pi runs the bridge as a
  subprocess inside its own tool loop and **awaits it synchronously** — the blocking call returns with
  the verdict; no separate notification needed. Just ensure pi's shell/subprocess tool is allowed a
  long-enough timeout.
- **Another harness with background + notify:** map to its job/await primitive (background job + an
  on-complete event/hook).
- **A synchronous-only host (no async/notify):** a **degraded mode — you lose the core non-blocking
  benefit** (no parallel work while pi runs). **Tell the user** this is a real limitation of that
  interface, and prefer a host with true background+notify if they have the choice. The simplest
  correct option is to run the bridge **synchronously** (the call blocks until the verdict). To
  recover *some* concurrency, dispatch detached and do a **bounded** poll on the `.done` sentinel
  (capped by interval × max-iters) — **never** an unbounded `while/until … sleep` loop.

**Completion sentinel — build this in; it makes every host robust.** After the driver writes the
clean-answer sidecar, have it **write a `<log-stem>.done` marker last** (and/or print a final
`PI_DONE` line). That's a **race-free "done" signal**: once `.done` exists, the verdict and
`.response.md` are complete and flushed. Notify-poor hosts (or the user) can watch that one file, and
it makes the bounded-poll fallback reliable. (The sidecar alone is a weaker signal — it can be
mid-write; `.done` is written only after everything is flushed.)

**Liveness / progress probe — the in-progress counterpart to the sentinel.** The sentinel says
*done*; the streaming **transcript log** says *still alive and working.* Because the driver appends to
the log in real time (text deltas, tool-call lines), the agent or user can check whether pi is
**actually progressing** — is the log growing / recently modified, what's the latest tool call —
versus **stalled or hung**, *without* waiting out the full timeout. Three distinguishable states:
`.done` exists → finished; log advancing → working, keep waiting; log silent for a while and no
`.done` → likely stuck, consider intervening. (The watcher in 4d is the human view of this same
stream.) Expose it cheaply: a `review --status <name>` / `--probe` mode, or just let the caller check
the log's mtime/size — whatever fits the host.

**Telling "stuck" from "still working" (there is no pi heartbeat).** Confirmed from `pi --help` and a
reference build: pi exposes **no explicit heartbeat/status** in rpc mode — liveness is inferred from
its **event/output stream**. The driver sees every event, so the cleanest signal is a **last-activity
timestamp** it updates on each event (write a `<log-stem>.status` line, or just use the transcript
log's **mtime/size** as a free proxy). Read it:
- **Working** — output advanced within a **generous threshold**, *or* a tool is mid-execution (a
  `tool_execution_start` with no matching `_end` yet — pi may be waiting on a long command). Set the
  threshold **above normal model latency** so a slow first token isn't misread as stuck.
- **Stuck** — no output past the threshold, the process is alive, and no `.done`.
- **Crashed** — the driver's reader sees stdout **close without `agent_end`**; that's distinct from a
  hang, and the stderr tail says why.

**Every wait is bounded, and a timeout is a *decision point*, not a death.** No wait anywhere may be
unbounded — the bridge's internal pi-wait, the agent's background launch, and every poll all carry a
timeout/cap. When one fires, **don't assume failure** — check liveness (above) and branch:
- `.done` present → finished; read the result.
- working → **re-attach a monitor** — a *new* bounded background watch on the `.done` sentinel/log,
  **without re-sending the prompt** (never start a second task).
- stuck past the threshold → intervene (kill + retry/report).

This needs the result to live in files (sidecar + `.done`) and a **monitor-only path** (`wait` on the
`.done` sentinel, or a dedicated `review --attach <name>` mode) that watches without launching pi.
So coordinate the timeouts to the host: **does its background-task timeout *kill* the process or just
*signal* the agent?** If it only signals, the running task continues and you re-monitor it. If it
**kills**, run pi **detached** from the launching task (the result still lands in sidecar + `.done`)
so a check-in timeout can't abort an in-progress task — then every wait is a separate, relaunchable
monitor.

**Anti-patterns — forbidden regardless of host:**
- No unbounded background `while`/`until … sleep` loop — if the exit condition never fires it runs
  forever, leaking long-lived processes the user can't stop.
- Don't pair a backgrounded `task` with *both* a separate poller and a heartbeat — pick the host's
  one native wake.
- Don't guess a long fixed wakeup interval when the host can notify on completion.

**Acceptance check:** you can state, for this user's interface, exactly how a `task` is launched
without blocking and how the agent learns it finished — and that mechanism is written into `SKILL.md`.

---

## Phase 0 — Decisions, preferences, and feasibility (ask before you build)

These are the things you **cannot** detect by probing. Resolve them up front. Where a default is
reasonable, propose it and proceed; where the choice is genuinely the user's (language, which
models, what the tool is allowed to do), **ask** — this is exactly the kind of decision the
build-guide approach exists to get right.

### 0a. Implementation language

Do **not** assume Python. Decide the language deliberately:
- **Almost always present:** the user has `pi`, an **npm package, so Node.js is almost certainly
  installed** — making JavaScript/TypeScript a first-class, usually-zero-install choice. Still
  **verify the runtime path** (containers, shims, or repackaging can change this); don't treat it as
  guaranteed.
- **What's common but not guaranteed:** Python 3. Great fit (the tool is just subprocess + stdio +
  JSON + regex, all stdlib), but confirm it's installed before committing to it.
- **Ask the user** if there's any doubt: *"Build piBridge in Python or Node (or another language you
  prefer)?"* Respect a stated preference even if another option is more convenient. The behavioral
  specs below are language-neutral — every one is achievable in any general-purpose language with
  subprocess, stdio, JSON, and regex.

Record the chosen language and its runtime path. The rest of the build is in that language; name
files with that language's conventions (the guide's `*.py` names are just labels for the roles).

### 0b. Where it lives

- **Build directory** for the tool (default: a `piBridge/` dir the user picks).
- **Skill directory** where `SKILL.md` is installed so future agent sessions discover the
  `pi-bridge` skill (e.g. `~/.claude/skills/pi-bridge/` for Claude Code, or pi's `--skill` path).
  Confirm the path and that you can write to it (see 0d).

### 0c. Models, providers, and task routing (preview — finalize in Phase 2)

The single biggest source of "it works on my machine but not yours." You must end up knowing
**exactly which provider/model string to pass for each kind of work** — and you get that by **asking
the user**, not by enumerating their config (rule 1). Questions to put to them:
- **Which model(s) should piBridge use?** Ask the user to name the provider/model ID(s) they want
  wired in. They may restrict it (cost, privacy, rate limits) — honor that.
- **One model for everything, or per-task routing?** Many want a strong reasoner for the
  **code-review** and **design-research** gates and something cheaper/faster for **brief-review** or
  quick checks. `wait` needs no model at all.
- **Custom providers/models/packages?** The user's pi may have separately-installed packages that add
  providers or agents (e.g. one that exposes Cursor-subscription models, or an extra provider). If
  they want any of those supported, they'll **tell you which** — don't go looking. Build support only
  for what they ask for.

If the user doesn't recall their exact model IDs, they can paste them — or **explicitly approve** you
running `pi --list-models`. Note that command lists what the install *supports*, not what's
configured or usable, so even then it only narrows the field: confirm with the user which of those
they actually want wired in.

### 0d. Feasibility & constraints — *can you actually build and verify this here?*

Before writing code, confirm the environment lets you finish. Check each; if any fails, **stop and
tell the user precisely what's missing or needed** instead of producing something you can't verify.
Note what is **not** your concern: you do **not** configure pi, set up providers, or handle API keys
(rules 2–3) — you assume the user's pi works and ask them to confirm it.

- **Is `pi` runnable?** On PATH, or do you need an explicit filepath the user must provide? If you
  can't find it and the user hasn't given a path, ask. (`pi --version` is a fine, non-invasive check.)
- **Does the user confirm pi has a working model they want used?** You don't test their provider or
  inspect their keys — just ask them to confirm pi is configured and which model to use. If a later
  verification review fails for lack of a working model, that's theirs to fix.
- **Write permissions** to the build dir and the skill dir? If not, ask for a writable location or
  the needed permission.
- **Can you spawn subprocesses** (and is running an external agent allowed) from this context? In a
  locked-down sandbox you may be able to *author* the scripts but not *run* the Phase 5 verification
  — if so, say so explicitly and agree a plan (the user runs verification, or grants access).
- **Privileges/policy:** any org or agent-permission rule blocking running external agents or git
  operations? Surface it now, not halfway through.

### 0e. Which interface will drive the bridge (dispatch → wake)

Ask the user **which interface(s)** they'll run tasks from — Claude Code CLI, Claude Desktop, pi
driving pi, or something else. This decides the **dispatch → wake** wiring (see that section above) —
the most environment-specific part of the build. Record it; you'll bake the host-specific
launch/notify into `SKILL.md` (Phase 6).

### 0f. Where does pi run? — transport / boundary (decide this explicitly)

**This kit assumes pi runs LOCALLY** — invoked as a subprocess on the same machine as the bridge, with
local PIDs, a local `--cwd`, and local `git`. That's the default and the simplest case — **but confirm
it**, because three topologies need different handling, and getting it wrong **silently** breaks process
kill, `--cwd`, and `wait`:

| pi runs… | `transport` | vs the local default |
|---|---|---|
| Local subprocess (default) | `local-subprocess` | nothing changes — build as written |
| On a remote host over SSH | `ssh` | `--pi-cmd` becomes `ssh user@host pi`; RPC stream still works, but **four things go remote** (below) |
| Across a container boundary | `container-exec` | same via `docker exec`; pi + repo + runtime must all be inside |

**If pi is remote (SSH) or in another container, these four LOCAL assumptions break — adapt each:**
1. **Process kill** — `proc.pid` is the **local** ssh/exec client, not remote pi (closing the channel
   usually HUPs pi; a guaranteed kill is `ssh host kill <remote-pid>`). The PID registry, `kill`, and
   `cleanup` track local PIDs, so they don't reach remote pi.
2. **`--cwd`** — set it **on the remote** (`ssh host 'cd /repo && pi …'`); a remote path won't exist
   locally and the local working dir doesn't apply.
3. **`wait --git-ahead`** — runs `git` **locally**; point it at the remote repo (`ssh host git -C …`).
4. **Build-time probing** (Phases 1/3: `pi --version` / `--help`, the RPC probe) — run it **over the
   same transport**, so you observe pi where it will actually run.

Record the choice in `pibridge.json` (`execution.transport`, `pi.host`). A full remote build is
per-setup — resolve it on the user's actual machine like everything else; **don't hardcode SSH into the
skeletons.** When unsure whether pi is local or remote, **ask.**

**Acceptance check:** language + runtime chosen; build + skill dirs chosen and writable; **pi's
transport resolved (local / ssh / container — §0f)**; pi is runnable and the user has confirmed a model
to use; the driving interface and its background+notify mechanism are known; any gap surfaced to the user.

---

## Phase 1 — Discover the environment (record everything)

Run these and **keep a notes block** for the rest of the build. Use the right command for the
platform; don't guess.

| Fact | How to find it |
|---|---|
| OS / arch | `uname -sm` (POSIX) · `[Environment]::OSVersion`, `$env:PROCESSOR_ARCHITECTURE` (PowerShell) |
| Shell — yours **and** pi's | Detect your primary shell for the wrappers (`$SHELL` / `$PSVersionTable` — note **PowerShell 5 vs 7**, bash, zsh, …). **Also note what shell pi's own shell/`bash` tool runs in** (cmd / pwsh / git-bash / WSL?) — it governs which commands work *inside* a review and how to react to a command failure there. Confirm with the user only if genuinely ambiguous. |
| `pi` on PATH? / absolute path | `command -v pi` / `which pi` · `Get-Command pi \| Select Source` · `where.exe pi`. If not on PATH, check common install locations; **ask the user for the path only if you still can't find it.** Bake the resolved path in. |
| `pi` version | `pi --version` |
| `pi` RPC flags exist | `pi --help` — confirm `--mode rpc`, `--no-session`, `--session-id`, `--tools`, `--exclude-tools`, `--no-tools` (static help, non-invasive) |
| models / packages to wire in | **from the user, not from probing** (rule 1 / Phase 0c) — run `pi --list-models` / `pi list` only with explicit approval |
| chosen-language runtime | absolute path + version (e.g. `node -v` & `which node`, or `python3 --version` & its path) |
| execution context | venv/conda? container? global? — `echo $VIRTUAL_ENV` / `$CONDA_PREFIX`; `/.dockerenv` or `/proc/1/cgroup` for Docker; nvm/pyenv shims. Determines which runtime path to bake and whether pi is reachable from where the bridge runs (see below). |
| git | `git --version` (needed by `wait --git-ahead`) |
| terminal emulator (optional, for `watch`) | POSIX: `gnome-terminal`/`kitty`/`alacritty`/`konsole`/`xterm`? · Windows: Windows Terminal? |

**Capture pi's own help as a build reference (do this early — it's explicitly fine).** Run
`pi --help` and save the verbatim output to **`pi-help.txt`**, to live alongside `SKILL.md`. pi's
flags and tool names vary by version, so the captured help — not this guide's assumptions — is your
authoritative CLI reference while building, and it stays next to the skill for future sessions.

**Record facts into the build manifest as you resolve them.** Start filling
[`template/pibridge.json`](template/pibridge.json) now (host; pi invocation/version/PATH; **Node and
Python versions**; the **execution context** — global vs venv/conda vs container; RPC event shapes
once Phase 3 confirms them) and keep adding through Phases 2–6. It's the
machine-readable source of truth a future session reads instead of re-probing — Phase 6 finalizes it.
**Non-secret metadata only** (rules 1–2): never keys/tokens or NDA content; briefs and chat logs by
**location, not contents.**

**Account for where things actually run (venv / container / global).** Resolve not just *that* pi
and the runtime exist, but *where* — the bridge must invoke them from wherever it will run:
- **Virtual env (Python venv/conda; nvm/pyenv for Node):** bake the **environment's** interpreter
  path, not a bare `python`/`node` that resolves differently per shell or when no env is active. If
  the user runs the bridge with an env activated, capture that env's absolute interpreter.
- **Container (Docker):** if the agent/bridge runs *inside* a container, a `pi` or runtime installed
  on the **host** is **not** reachable — `pi`, the runtime, and the `--cwd` repo must all sit on the
  **same side** of the boundary. Confirm they do; if pi is on the host and the bridge in a container
  (or vice-versa), that's a wall — surface it to the user rather than building something that can't
  invoke pi.
- **Global:** simplest — but still bake the **absolute** path; don't rely on PATH at runtime.
- **Remote (SSH) / separate container:** if pi runs on another host or in a different container than
  the bridge, that's a **transport boundary** — `--pi-cmd` becomes an `ssh` / `docker exec` invocation,
  and process-kill, `--cwd`, `wait`, and this phase's probing all go remote. Resolve it in **§0f**.

**Models and packages come from the user, not from probing (rule 1).** Two things still have to be
*exactly* right — get them by asking:
- **The exact model ID(s)** for the gates. Model strings are provider-prefixed and specific
  (`openai-codex/gpt-5.5`, `anthropic/claude-…`, a Cursor model exposed by a package, …); a guessed
  or remembered string fails with "no models match." Have the user give you the IDs verbatim — or
  explicitly approve you running `pi --list-models` to read them off.
- **Whether they want any package-provided providers/models/tools supported.** If so, they name them.
  You do **not** need to enumerate their installed packages: the review tool policy is a setup
  decision the user makes (see 4b), not something you must derive from their package list.

**Also capture:** whether `pi` needs Node on PATH to run (some Windows npm setups do — test
`pi --version` in a clean shell; if it works, add no PATH hack).

**Acceptance check:** you can state, each in one line — OS+shell, the pi invocation (path or
command), pi version, the **model ID(s) the user gave you** (and any package-provided models/tools
they asked you to support), the chosen-language runtime path, and git availability.

---

## Phase 2 — Confirm the model routing with the user

Settle 0c concretely, using the model ID(s) the **user gave you** (or that they approved you listing
— never silently enumerated).

**Pick the primary "general" model now — the one you build and validate against.** Phases 3–5 all run
on it. You do **not** need the user's full line-up yet: piBridge supports a *palette* of models (and
agents) tagged by **role** — `general` (the default), `reviewer`, `coder`, `researcher`, … (combinable)
— but that palette is **finalized after the build passes its tests** (Phase 6), since extra models are
easier to reason about once the bridge demonstrably works. For now:

- *"Which model should be the everyday default?"* — that's the `general` model the build uses.
- Honor allow/deny: if the user says a given provider is off-limits (cost/privacy), don't wire it in.
- If they already know they want per-task routing (e.g. a stronger reasoner for code-review), note it —
  you'll record it as roles in Phase 6; don't block the build on it.

Implement routing as a **per-invocation `--model` argument** with the general model as the **baked-in
default**. You never hardcode a per-gate switch — the **`models` palette in `pibridge.json` (mirrored
as a tiny role table in the skill doc)** says which model to pass for which role/gate, and the agent
passes `--model=<id>` accordingly. One code path; vary the argument.

**Acceptance check:** a chosen **default (`general`) model**, confirmed to resolve simply by *using* it
(the Phase 3 round-trip / Phase 5 ping), not by listing the user's whole model set. (The full
model/role palette is captured in Phase 6, after verification.)

---

## Phase 3 — Verify the RPC protocol empirically (do not skip)

`pi`'s RPC event schema can differ by version and by installed packages. **Confirm the real event
shapes before building a parser around them.** Run a minimal raw round-trip **using the model the
user chose in Phase 2** (this runs pi, which they've approved) and **read the JSONL yourself.** This
probe is illustrative (Python) — do the equivalent in your language, or just run it once to inspect
output. **If pi is remote/containerized (§0f), run this probe over that same transport** so you observe
pi where it will actually run, not a local stand-in:

```python
# probe_rpc.py — throwaway; run once, inspect, then DELETE. ILLUSTRATIVE — rewrite as needed.
import json, subprocess, threading, sys
PI, MODEL = sys.argv[1], sys.argv[2]            # absolute pi path + a model that resolves
CAP = 120                                        # bounded — like every wait in the bridge; NOT a blind sleep
p = subprocess.Popen([PI, "--mode", "rpc", "--model", MODEL, "--no-session", "--no-tools"],
                     stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                     text=True, encoding="utf-8", errors="replace", bufsize=1)
seen, errs, done = set(), [], threading.Event()
def rd():
    try:
        for line in p.stdout:                    # ends on agent_end (below) or when stdout closes
            line = line.strip()
            if not line: continue
            print("RAW:", line[:400])
            try:
                t = json.loads(line).get("type"); seen.add(t)
                if t == "agent_end": return       # turn ended — you've seen the full event sequence
            except: pass
    finally:
        done.set()
threading.Thread(target=rd, daemon=True).start()
threading.Thread(target=lambda: errs.extend(p.stderr), daemon=True).start()
p.stdin.write(json.dumps({"type":"prompt","message":"Reply with one word: pong"})+"\n"); p.stdin.flush()
done.wait(CAP)                                    # wait FOR agent_end, capped — not time.sleep(20)
print("EVENT TYPES SEEN:", sorted(t for t in seen if t))
if "agent_end" not in seen:                       # no agent_end = crash / bad model — show the reason
    print("NO agent_end within cap. stderr tail:", "".join(errs)[-800:])
```

**Confirm against what you observe** (shapes pi has used around v0.79 / v2.x — verify against *your*
version, don't trust):
- **Prompt sent** as `{"type":"prompt","message":"..."}` on one stdin line.
- **Assistant text** arrives as `message_update` with `assistantMessageEvent.type == "text_delta"`,
  chunk in `.delta`. (Different field/event name on your version? Note the real shape.)
- **Tool calls**: `tool_execution_start` (`toolName`, `args`) / `tool_execution_end` (`success`/`ok`).
- Turn ends with **`agent_end`** (`stopReason`, `willRetry`) — your "done" signal.
- **Critical:** does pi **stay alive** after `agent_end` (awaiting input) or exit? If it lingers you
  must kill its process tree (3a). Confirm on your version.

**Acceptance check:** a written list of the real event types and the exact path to the
assistant-text delta. Delete the probe.

---

## Phase 4 — Build the components

Build to these **behavioral** specs in your chosen language. **Bake in** the Phase-1 facts (pi
invocation, runtime path, default model); branch on OS only where behavior truly differs (process
kill, terminal launch). Prefer baked-in facts over runtime detection — you already know this machine.
The role names below use `*.py` as labels; name files per your language.

### 4a. The driver (role of `pi_rpc.py`)

**Job:** launch pi in rpc mode with a model/cwd/session/tool-policy, send one prompt, stream the
transcript to a log, return when `agent_end` arrives.

- **CLI:** `--model --cwd [--session | --no-session] --tool-policy --timeout
  (--prompt | --prompt-file) [--log] [--raw] [--consume] [--pi-cmd]`. `--tool-policy` holds pi's tool
  flags **verbatim** (e.g. `--exclude-tools edit,write`, `--tools read,grep,find,ls`, or `--no-tools`;
  empty = pi's own default) — the driver splits and forwards them, so it never has to model pi's tool
  semantics and any tool flag a future pi version adds works untouched. **Construct every single-value
  arg to the bridge's tools in `--opt=value` form** — uniform, and *required* for `--tool-policy` (its
  value begins with `-`, so the space form `--tool-policy --no-tools` makes most parsers, argparse
  included, read the value as another flag and error). Bare boolean flags (`--no-session`, `--consume`)
  and the two-value `wait` options (`--git-ahead`, `--file-regex`) stay as they are. `--no-session`
  forces a sessionless pass even when a `--session` id is also supplied.
- **Force UTF-8 on stdout/stderr** (or your language's equivalent). **This is a Windows-specific
  requirement — but apply it unconditionally.** *Why:* a Windows console defaults to a legacy codepage
  (e.g. cp1252), so the instant pi streams a non-ASCII byte the model emitted — an arrow `→`, an em
  dash, a smart quote, an accented name — an unguarded print raises `UnicodeEncodeError` and aborts an
  otherwise-successful run mid-transcript. POSIX terminals are already UTF-8, so the call is a harmless
  no-op there. Because it costs nothing off-Windows and saves you on Windows, **always do it, in every
  entry point that prints pi's output** (driver, ping, launcher) — never make it conditional. Decode
  pi's *stdout* as UTF-8 too (not the platform default), so non-ASCII model output round-trips instead
  of turning into mojibake or crashing the reader.
- **Transcript log** (human/debug view): header line, `>>> PROMPT:` + the prompt, a banner, then each
  text delta streamed in as it arrives, plus tool-call lines. This is **noisy** (echoed prompt + tool
  metadata) — it's for the watch window and debugging, **not** what the caller reads. Because it's
  appended in **real time**, it doubles as the **liveness/progress signal** (see dispatch → wake): a
  growing / recently-modified log means pi is still working. (For an O(1) check, the driver may also
  write a `<log-stem>.status` last-activity timestamp updated on each event.)
- **Clean answer sidecar** `<log-stem>.response.md`: **only** the joined assistant text — no prompt,
  no banners, no tool lines. Write fresh each run, even on timeout (partial text beats nothing).
  **This is what the caller surfaces and scans.** Because it never contains the echoed prompt, it
  eliminates prompt-contamination at the source.
- **Accumulate assistant text defensively.** From Phase 3 you know the real event shape: **delta**
  events *append*; if your pi version emits **cumulative** snapshots instead, *replace* the
  accumulated text rather than appending (or you'll double it); **unknown** event types log raw but
  never crash. Don't try to enumerate every variant in advance — build to what you observed and let
  Phase 5's real-review test catch a mis-accumulation (a doubled or empty answer).
- **`--raw` JSONL dump** (optional): **don't persist every `message_update`** — each re-dumps the
  cumulative message, so writing them all is O(n²) and bloats the file to hundreds of MB on a long
  answer. Compact them (e.g. keep only the final message snapshot) but **keep enough to debug a
  parser problem** — the start/end + tool + agent events plus that snapshot. Don't strip so much that
  a future parser failure becomes undiagnosable.
- **Kill the process tree** after `agent_end`/timeout if Phase 3 showed pi lingers:
  - Windows: `taskkill /F /T /PID <pid>` (the `.cmd` wrapper spawns a node child that a plain
    terminate orphans).
  - POSIX: launch in a new process group and kill the group (`setsid`/`start_new_session` then
    `killpg(..., SIGKILL)`).
- **Robust process handling.** Continuously **drain stderr** on its own thread (a full stderr pipe
  can deadlock the child); tolerate launch failure and a broken pipe on the stdin write without
  crashing; **flush the clean-answer sidecar before you kill**; after killing, **await (wait on)** the
  process so it doesn't linger.
- **Completion sentinel.** After the sidecar (and everything else) is written and flushed, write a
  `<log-stem>.done` marker **last** — the race-free "run complete" signal the dispatch → wake fallback
  and notify-poor hosts watch (see that section). Optionally also print a final `PI_DONE` line.
- **Prompt-file cleanup:** delete the file if `--consume`, or if it lives in a **piBridge-owned**
  scratch dir (single-use, created by the bridge — never auto-delete from an arbitrary user dir). The
  skeleton matches a scratch dir named `.prompts` via a single `SCRATCH_DIRNAME` constant — change it
  if your build's scratch dir differs. Best-effort — never let cleanup fail the run. (Reusable
  templates are *not* scratch — see 4f.)
- **Resolve `pi`:** `--pi-cmd` → the baked-in path/command from Phase 1. No runtime PATH search
  needed.
- **REMOTE pi? (see §0f.)** This driver assumes pi is **local** — it kills by local `proc.pid` and runs
  pi in a local `--cwd`. If `--pi-cmd` is an `ssh` / `docker exec` invocation, the kill hits the local
  client (not remote pi) and `--cwd` must be set on the remote. Adapt both per §0f, or it fails silently.

### 4b. review + wait (role of `pi_review.py`)

**`review`:**
- **CLI:** `review -f <prompt.md> --cwd <repo> [--out <log>] [--name <label>] [--model] [--timeout]
  [--markers CSV] [--tool-policy "<pi tool flags>"] [--session | --no-session] [--consume]`, plus a
  monitor-only **`review --attach --name <label>`** (re-attach to a running review by its label; needs
  **neither** `-f` nor `--cwd`). `-f` and `--cwd` are required only to **dispatch**. pi and the runtime
  are resolved inside the driver, so `review` itself takes no `--pi-cmd`.
- **Tool policy is a *setup decision the user makes* — don't bake in ours.** Be precise about what
  "read-only review" means: **the review must not modify the codebase or docs under review.** It does
  **not** mean pi can't write its own report, or can't use the terminal to inspect (`git diff`,
  `grep`, reading files). "Read-only" is intent *about the target artifacts*, not a sandbox that
  blocks all writes or shell — pi may use whatever tools it needs to investigate, and may follow the
  user's own agent rules; it just must not change the thing being reviewed. Ask what review-pi may
  do, and set **`--tool-policy`** to the matching pi tool flags — the driver forwards them to pi
  verbatim (§4a), so the same one option expresses every shape below. Offer these and let the user pick:
  - **Exclude the file-editing tools** — `--exclude-tools edit,write`. pi can read and run shell
    (e.g. `git diff`) but won't reach for its edit/write tools. A sensible **default**, and what most
    "report-only" reviews want. It's *intent*, not a guarantee — shell can still write, so it leans on
    the prompt instruction and on pi behaving.
  - **Tighter inspect-only** — an allowlist with no shell, e.g. `--tools read,grep,find,ls`. Closest
    to a hard read-only, but then *you* feed pi the diff/context in the prompt (it can't run `git`).
  - **Plus extras** — if the user wants pi to use additional tools their packages provide, add them.
  - Whichever they choose, **belt-and-suspenders:** write "report only, do NOT modify" in the prompt,
    and prefer running reviews against a branch / throwaway checkout when in doubt.
- **Model:** default to the gate's model ID from the Phase 2 routing table; allow `--model` override.
- **Fresh artifacts per run:** delete any existing log **and** sidecar before dispatching.
- Invoke the driver as a subprocess (baked-in runtime + driver path). Wall-clock timeout =
  `timeout + 60`.
- **Surface the full clean answer — the whole point.** Read the `<log-stem>.response.md` sidecar and
  print it **verbatim and untruncated** as `PI_RESPONSE:` to stdout (the task output the orchestrator
  reads on completion). **Never** print only a truncated tail of the noisy log — that forces a second
  read of the transcript, wasting steps and tokens. Fall back to a transcript tail only if the
  sidecar is missing/empty.
- **Verdict scan — on the clean sidecar, pick the decisive marker:**
  1. Read the sidecar (fall back to transcript if empty).
  2. For each marker, take its **last** occurrence in the lowercased text.
  3. Pick the marker whose last occurrence is **latest** (the decisive verdict). Ties → earlier in
     the priority list wins.
  4. Return that marker, or none.
  The sidecar holds only pi's answer, so you need **no** "isolate the response from the echoed
  prompt" step. (If you ever scan the raw transcript instead, you must first cut everything before
  the last response banner — the echoed prompt lists every marker as an instruction and would
  otherwise be read as the verdict. This is a real bug that shipped once; the tests in 4e guard it.)
- **Exit codes:** marker → `0` (`PI_VERDICT: <marker>`); clean finish, no marker → `3`; failure /
  timeout / dirty exit → `1`. Also print `PI_LOG:` (transcript path, debugging only).
- **Monitor-only / re-attach (no re-dispatch).** Provide a way to wait for an *already-running*
  review's completion **without launching pi** — either a `review --attach <name>` mode (watch that
  run's `.done`/log, bounded) or just `wait` on the `<log-stem>.done` sentinel. This is what the agent
  calls after a check-in timeout when pi is still working (see dispatch → wake). It must **never**
  re-send the prompt or start a second pi.

**`wait`** (bounded — never an unbounded loop):
- **CLI:** `wait --cwd <repo> (--git-ahead BRANCH BASE | --file-regex FILE REGEX) [--require-msg
  REGEX] [--interval] [--max-iters]`. Hard cap = `interval × max-iters`; loop a **fixed** count,
  never `while true`.
- `--git-ahead BRANCH BASE` → MET when `git -C <repo> rev-list --count BASE..BRANCH` > 0 (real work
  landed, not just a branch created at BASE). **REMOTE repo? (§0f)** this `git` runs **locally** — for a
  remote pi host, wrap it (`ssh host git -C …`) or it polls the wrong machine.
- `--require-msg REGEX` → with `--git-ahead`, only MET when the **latest** commit subject matches
  (e.g. `\[done\]`). Makes two-commit TDD safe: the intermediate `red:` commit leaves the branch
  ahead but won't match, so you fire on the **final** commit, not a half-done state.
- `--file-regex FILE REGEX` → MET when FILE exists and matches (multiline).
- **Distinguish errors from "not yet."** A missing repo/branch/base, a detached/invalid worktree, or
  any failed `git` call is a **misconfiguration** → print the error and exit `1`. Only a valid
  "condition not satisfied yet" state continues polling — don't let a typo'd branch silently poll to
  timeout.
- Exit `0` = met, `2` = timed out, `1` = error/misconfig.

### 4c. ping (role of `pi_ping.py`)

Minimal one-shot round-trip (launch → send → read to `agent_end`), prints the reply. The
connectivity smoke test. Bake in the pi invocation; accept `[model] [prompt] [timeout]` for
convenience. **Apply the same UTF-8 guard and process-tree kill as the driver (§4a)** — even the smoke
test must not crash on a non-ASCII reply (Windows codepage) or leak a lingering pi/node child.

### 4d. Launcher + watcher (the user's primary shell only)

Build **only the shell the user uses** — don't emit both a PowerShell and a bash script.
- **Launcher:** thin wrapper over the driver with the default model/session; resolves a project-local
  runtime (e.g. a venv / local node) else the baked one; a `--tail` mode to follow the live log.
  Make `--cwd` required (no hardcoded personal project path).
- **Watcher:** open a terminal window that live-follows the session log (`tail -f` /
  `Get-Content -Wait`). Use the **terminal emulator you detected in Phase 1**; if none (headless),
  fall back to an in-place tail. Don't probe six emulators at runtime — you know which exists.

### 4e. Tests — lock in the verdict contract

Write regression tests for the verdict scanner (the bug-prone part). They must guard the failure this
design prevents: a `REWORK` review misread as `SHIP` because the scan picked a non-decisive marker.
Assert, with hand-written strings:
- **Both real verdicts present, last wins (the canonical case):** a response containing **both**
  `OVERALL: SHIP` and `OVERALL: REWORK` picks whichever appears **last** — and test it **both ways**
  (SHIP-then-REWORK → `OVERALL: REWORK`; REWORK-then-SHIP → `OVERALL: SHIP`). Don't settle for a string
  where only one real marker is present: that never exercises the decision this design exists for.
- A bare `AREA: SHIP` line is **not** read as the `OVERALL:` verdict.
- Brief-gate markers resolve (`READY TO BUILD` / `REVISE FIRST`).
- No marker → none.
- If you scan the raw transcript anywhere: an echoed prompt listing both markers is stripped before
  scanning.

### 4f. Prompt templates (recommended) — uniform, reusable review prompts

piBridge reviews are driven by prompt files. For gates you run repeatedly (design-research,
brief-review, code-review), don't hand-write a fresh prompt each time — provide **reusable templates**
in a `templates/` dir next to the tool, so every agent that uses the bridge produces consistent,
well-formed prompts (starter templates: [`template/prompts/`](template/prompts/)). This is best
practice: a shared house style keeps each caller from inventing its
own format and keeps the verdict scanner reliable.

Default formatting conventions (a starting point — agree the exact house style with the user; it
depends on their setup):
- Open with the role + **"READ-ONLY — report only; do NOT modify the code/docs under review"** (pi
  may still use the terminal to inspect and writes its own report — it just must not change the
  reviewed artifacts).
- State the gate and exactly what to assess.
- Tell pi **not** to re-run tests/lint you've already done; feed it the diff/context instead of
  making it hunt.
- **End with the precise verdict instruction** — e.g. "end with EXACTLY `OVERALL: SHIP` or
  `OVERALL: REWORK`" — so the scanner gets one clean, decisive marker.
- Parameterize the variable bits (repo, diff, scope) with clearly-marked placeholders.

Keep one template per gate. A per-run prompt is produced by filling a template, written to the
**piBridge-owned** scratch dir, and `--consume`d after dispatch (templates are permanent; scratch
prompts are not).

### 4g. Session continuity & process cleanup (no dangling pi)

**Continue the conversation across a gate loop.** When pi returns `REVISE FIRST` / `OVERALL: REWORK`
(or any verdict that leads to a follow-up), the next request should usually go to the **same pi
session** so pi keeps the context of what it just said — it can verify *its own* prior findings
against the rework instead of re-deriving everything. Two ways:
- **Same `--session <id>`, fresh process per call (recommended).** pi persists the session to disk, so
  reusing the id resumes the context on the next call **with no process kept alive** — continuity
  *and* no danglers. The driver already takes `--session`; reuse the id for the re-check and phrase
  the prompt as a follow-up.
- **Keep one rpc process alive** and send follow-up prompts to its stdin (in-memory context, saves
  reload cost). More fragile — **you** own its lifecycle, and a forgotten one becomes a dangling
  process. Only for rapid back-and-forth, and **kill it when the loop ends.**
- Use a **fresh / `--no-session`** instance when you deliberately want an **independent, unbiased**
  pass (no anchoring on a prior verdict).

**Kill when no further interaction is anticipated.** rpc-mode pi stays alive after `agent_end`
awaiting input, so a finished, no-follow-up review must **kill the process tree** (§4a). Kill-per-call
does this inherently; a kept-alive process must be killed explicitly at loop end.

**Dangling-session cleanup — the fix for leaked pi.** Per-call kills aren't bulletproof (a crashed
driver, an externally-killed host task, or an abandoned keep-alive leaves pi running — they pile up in
Task Manager). Build the registry-backed sweeps as a safety net (the `template/` skeleton implements
all of this — port it):
- The driver **registers** each pi it spawns — `pid` + `session` + `started` + the **`statusFile`** and
  `logFile` paths — in a small registry (`active.json` in the log dir; or per-run pidfiles), written
  with an **atomic replace**, and **unregisters** on clean exit/kill. Example `active.json`:

  ```json
  {
    "pis": [
      { "pid": 48213, "session": "review-feat-x", "started": "2026-06-17T14:03:11",
        "statusFile": "/…/pi_logs/review-feat-x.status", "logFile": "/…/pi_logs/review-feat-x.log" },
      { "pid": 48999, "session": "design-q",       "started": "2026-06-17T14:10:02",
        "statusFile": "/…/pi_logs/design-q.status",     "logFile": "/…/pi_logs/design-q.log" }
    ]
  }
  ```
- **Two sweep commands, both matching by registered PID (never by name):**
  - **`kill`** — the **idle** sweep: kills pi **still alive but idle past a threshold** (`--idle-min`,
    default ~10 min), prunes killed + dead entries. **Idle is measured from the `.status` mtime** (the
    driver stamps it on every pi event), so an active review — fresh status — is never touched.
    **OFF BY DEFAULT** because it kills processes: it no-ops with a message unless you pass **`--force`**
    (or the build sets the default on). Prints e.g. `PI_KILL: killed=1 pruned_dead=2 kept=1 (idle>=10m, …)`.
  - **`cleanup`** — the explicit **kill-all**: kills **every** alive registered pi regardless of idle and
    clears the registry (a clean slate). Always runs when invoked (it *is* the deliberate override, not
    gated by the idle-kill default); offer **`--dry-run`** to list what it would kill first. This is the
    "kill all dangling sessions" button.
- **Default OFF is deliberate** — `kill`/`cleanup` are destructive (they kill the user's pi processes),
  so nothing kills automatically without an explicit `--force`/`cleanup`. The user picks the baked
  default (recorded as `bridge.killEnabled` in the manifest); honor a request to keep it off.
- **Two safety subtleties the skeleton bakes in:** (1) liveness is checked with a *non-destructive*
  probe — never `os.kill(pid, 0)` on Windows, where that maps to `TerminateProcess` and would kill the
  pid; use `tasklist` instead. (2) **PID reuse:** if a registered pid died and the OS reassigned it, a
  sweep could act on the new owner — `kill`'s generous idle threshold makes a same-pid collision
  unlikely, but `cleanup` is blunt by design (hence `--dry-run`); to harden, record each pi's **process
  start-time** at registration and re-verify it before killing.

**Acceptance check:** all components built in the chosen language, tuned to this machine; tests green;
a template exists for each gate the user runs regularly; session reuse works for a re-check;
`kill --force` clears an idle pi past the threshold (plain `kill` no-ops — off by default), and
`cleanup` kills all dangling sessions.

---

## Phase 5 — Verify the build end-to-end

(If Phase 0d found you *can't* run pi here, hand these steps to the user instead and say so.)

1. **Ping:** the smoke test prints the model's reply within the timeout.
2. **Real review:** a throwaway git repo with a trivial diff + a prompt that says "report only; end
   with exactly `OVERALL: SHIP` or `OVERALL: REWORK`." Run `review` backgrounded → it returns a
   `PI_VERDICT:` and the **exit code matches** the verdict, and `PI_RESPONSE:` holds the full clean
   answer.
3. **Indecisive review:** a prompt yielding no marker → exit `3`, `PI_VERDICT: NONE`.
4. **wait (met):** a branch one commit ahead of a base → `wait --git-ahead` exits `0` fast.
5. **wait (timeout):** an already-merged branch with a tiny cap → exits `2` at the cap.

**Acceptance check:** all five behave as specified. If the verdict scan misfires, re-check that you're
scanning the **clean sidecar** and picking the **last/decisive** marker.

---

## Phase 6 — Install the skill & write a tuned README

- **Register the model/agent palette (ask the user now — *after* Phase 5 passed).** The bridge was
  built and validated on one **general** model; now find out the rest. Ask: *"Do you want piBridge to
  use more than one pi model or agent? For each, what role does it play — `reviewer`, `coder`,
  `researcher`, or just `general`? ('general' is a fine answer.)"* Combinations are allowed (one model
  can be `reviewer, researcher`). Record each in **`pibridge.json` → `bridge.models`** as
  `{ "model", "agent" (or null), "roles": [...], "description": <freeform "when to prefer", or null> }`,
  and mirror **only the model→role names** into the skill's tiny Models table — the prose description
  stays in the manifest, referenced from the skill. Point each gate at a role (`code-review` →
  `reviewer`, `design-research` → `researcher`, …); a role with no model falls back to the general
  default. If this pi distinguishes **agents/personas**, confirm how one is selected (a `pi --help`
  flag, or just naming a skill in the prompt — *"run your autoresearch skill"*) and note it in the
  entry's `agent` / `description`; **don't invent a flag.**
- Install the skill: start from [`template/SKILL.md`](template/SKILL.md), replace its `<<PLACEHOLDER>>`s
  (the built command, default model, `<<HOST_DISPATCH_WAKE>>`, tool policy, `<<MANIFEST_PATH>>`), adapt
  the **gate workflow** to the user's actual build agent and integration branch, and write the result
  into the skill dir (Phase 0b).
  Keep the operational discipline intact — the verdict-driven **revise → rework → ship** loop
  (`REVISE FIRST` / `READY TO BUILD`, `OVERALL: REWORK` / `OVERALL: SHIP`), the exit-code mapping,
  the "one background task = one wake" rule, and the regression-test / TDD rules.
- **Write the installed `SKILL.md` lean and decisive.** The template over-explains to teach *you*; the
  installed file must not — it loads into context every session, so minimize tokens **without** losing
  accuracy or adding ambiguity. Strip the template's `<!-- … -->` header and every word of rationale
  (the "core idea / why this exists" prose, the "how it was built" line); write **imperative bullets,
  not prose.** Keep only what changes what a future agent *does*: the command synopses, verdict markers
  + exit codes, the dispatch→wake rule (one task = one wake; re-attach on timeout, never re-send), the
  workflow steps, the regression/TDD rules, and the `manifest` pointer. If a line doesn't change an
  action, cut it. **Keep the YAML frontmatter valid:** if `description` (or any value) contains a
  colon-space like `OVERALL: SHIP`, **quote the whole value** (`description: "…"`) or the frontmatter
  won't parse.
- **Document this host's dispatch → wake mechanism in `SKILL.md`** — how a `task` is launched
  without blocking and how the agent learns it finished. It's the most environment-specific usage
  detail; replace the template's reference (Claude Code background task + completion notification) with
  the user's actual interface (Phase 0e) if different, and note the `.done` sentinel as the fallback
  signal.
- Place the **`pi-help.txt`** sidecar (captured in Phase 1) next to the installed skill — a
  version-accurate pi CLI reference for future sessions.
- **Write the build manifest `pibridge.json`** (start from [`template/pibridge.json`](template/pibridge.json),
  in the build dir) — the **machine-readable source of truth** for everything you resolved, so a future
  session that extends or fixes the bridge reads it instead of re-probing the machine or re-asking the
  user. Capture it incrementally as you go (Phases 0–3) and finalize it here. It records: host (OS/arch,
  the shell + whether Windows PowerShell 5.1 is the in-box default, pi's own shell tool); the
  **runtimes** — **Node *and* Python versions** + PATH status + version-manager (nvm/pyenv/conda) +
  which one the bridge runs on; the **execution context** (global vs venv/conda vs container, the
  active env path / container image, and whether pi + runtime + `--cwd` sit on the same side of any
  container boundary); the pi invocation + version + PATH status + **confirmed RPC event shapes**
  (Phase 3) + whether pi lingers; the bridge command, **arg-style convention**, tool policy, default
  model, per-**gate** model + marker sets, idle-kill threshold and timeouts; the **dispatch→wake**
  interface + mechanism + sentinel/liveness files; the **locations** for logs, scratch prompts,
  templates, briefs, and multi-round agent↔pi chat logs; and non-private user preferences (integration
  branch, TDD policy, …). **Privacy (rules 1–2):** non-secret metadata ONLY — never API
  keys, tokens, credentials, or NDA/confidential content; for briefs and chat logs record their
  **location, never their contents.**
- Fill in [`template/README.build.md`](template/README.build.md) and drop it in the build dir — the
  **human-readable** companion to `pibridge.json` (point it at the manifest so they don't drift): record
  what you actually built: language + runtime, the pi invocation + version, the **model/role palette**
  (each model's roles + gate→role), the **tool policy the user chose** (and why), the prompt-template
  house style, and the one-line verify commands.
- Expose the manifest to agents **two ways**: a **`manifest` subcommand** (`<<PIBRIDGE>> manifest`
  prints `pibridge.json` to stdout — an *agent* command the session runs, **not** a user slash command,
  so it fetches the facts without knowing the path) **and** record the manifest's absolute path in
  `SKILL.md` (the `<<MANIFEST_PATH>>` placeholder) as a fallback.
- Add the log directory (e.g. `pi_logs/`) to `.gitignore`.

**Acceptance check:** invoking the `pi-bridge` skill from a fresh agent session finds the tool and
runs a review with no further setup.

---

## Gotchas checklist (carry through every phase)

- [ ] **Consent:** no inspection of the user's pi config (`pi list` / `pi --list-models` / config
      files) without explicit OK; no secrets ever requested; you did not configure pi.
- [ ] Right split: **neutral facts probed** (OS, shell, PATH, runtime, venv/container/global), only
      **decisions and private config asked** — the user wasn't quizzed on things you can check.
- [ ] Decisions settled **up front** (language, location, models/routing, package support, read-only
      policy); stopped to ask at every wall instead of assuming.
- [ ] Language + runtime chosen with the user (not assumed); specs implemented, not Python copied.
- [ ] **Execution context handled:** runtime + pi paths valid from where the bridge actually runs
      (venv/conda interpreter baked, not bare `python`/`node`); pi, runtime, and `--cwd` all on the
      same side of any container boundary.
- [ ] **Transport resolved (§0f):** is pi **local** (default) or **remote (SSH) / another container**?
      If remote, process-kill, `--cwd`, `wait --git-ahead`, and build-time probing were adapted to run
      on the remote — recorded in `pibridge.json` `execution.transport` / `pi.host`.
- [ ] Feasibility confirmed (pi runnable, user-confirmed model, dirs writable, subprocess allowed) —
      gaps surfaced to the user, not worked around silently.
- [ ] **Exact** model IDs come from the user (or enumeration they approved). The **general** model is
      chosen up front (Phases 2–5); the full **model/agent palette tagged by role** (general / reviewer /
      coder / researcher, combinable) is captured **after tests pass** (Phase 6) in `pibridge.json`
      `models` and mirrored as a tiny role table in `SKILL.md`; each gate points at a role.
- [ ] Tool policy is the **user's setup decision**, carried **verbatim in `--tool-policy`** (default:
      `--exclude-tools edit,write`; the driver forwards it to pi unparsed). "Read-only" = don't modify
      the code/docs under review — *not* "no writes/shell"; pi still writes its report and may use the
      terminal. Prompt also says "report only, don't modify the reviewed artifacts."
- [ ] Default **shell known** (PowerShell 5 vs 7 / bash / what pi's shell tool runs) so a command
      failure inside a task can be diagnosed.
- [ ] Reusable **prompt templates** per gate, uniform format ending in the exact verdict marker;
      per-run prompts in a piBridge-owned scratch dir, `--consume`d.
- [ ] UTF-8 forced on stdout/stderr **and** pi's stdout decoded as UTF-8, in **every** entry point
      (driver, ping, launcher). Windows-specific (legacy codepage + a non-ASCII byte = `UnicodeEncodeError`
      mid-print), a harmless no-op on POSIX — so apply it unconditionally, never behind an OS check.
- [ ] Process **tree** killed after `agent_end` if pi lingers (OS-appropriate) — in the driver **and**
      the ping smoke test, so neither leaks a node child.
- [ ] **Non-blocking dispatch → wake wired to the host** — agent stays free to work while pi runs,
      woken on completion; documented in `SKILL.md`. Driver writes a `.done` sentinel **and** streams
      a live transcript (liveness/progress probe); no unbounded poll loops, no redundant heartbeat.
- [ ] **Every wait is bounded by a timeout** (bridge wait, agent launch, every poll). On timeout,
      **check liveness and re-monitor** (bounded watch on `.done`, **no re-dispatch**) — don't assume
      failure; tell **stuck** (silent past a generous threshold, process alive, no `.done`) from
      **working** (output advancing / tool mid-flight) from **crashed** (stdout closed, no `agent_end`).
- [ ] **No dangling pi:** finished tasks kill the process tree; gate-loop follow-ups **reuse the
      `--session`** for context and are killed at loop end. Backstops via the PID registry: **`kill`**
      (idle sweep, **off by default** — `--force` to run; `--idle-min` threshold) and **`cleanup`**
      (kill **all** dangling sessions; `--dry-run` to preview). Both match by registered PID, never by name.
- [ ] Driver writes a **clean answer sidecar**; `review` surfaces it as **`PI_RESPONSE:` in full**
      (never a truncated tail) — caller reads the whole answer once.
- [ ] Verdict scan on the **clean sidecar**, **last/decisive** marker wins.
- [ ] `--raw` log skips `message_update` (O(n²) bloat); fresh log + sidecar per run.
- [ ] `wait` is **bounded** (fixed iteration count); `--require-msg` for two-commit TDD.
- [ ] **Arg style uniform:** every single-value arg to the bridge's own tools is built as `--opt=value`
      (required for dash-leading values like `--tool-policy`); booleans bare; pi-binary args in pi's space form.
- [ ] **Build manifest `pibridge.json` written** — machine-readable record of host/pi/runtime/arg-style/
      gate routing + markers/paths/preferences, finalized in Phase 6 and its path noted in `SKILL.md`.
      Non-secret only: no keys/tokens/NDA content; briefs & chat logs by **location, not contents**.
- [ ] **Installed `SKILL.md` is lean** — template comment + all rationale stripped; imperative bullets,
      minimal tokens, no ambiguity (it loads into context every session); only action-changing lines kept.
- [ ] All personal paths/projects removed from defaults; `--cwd` required.
