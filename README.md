# piBridge — build instructions + templates

## Quickstart

- **Clone this repo** onto the machine where your agent runs.
- **Point your coding agent at [`BUILD_GUIDE.md`](BUILD_GUIDE.md)** — preferably **Claude Opus 4.8** or **GPT-5.5**.
- **Have it explain first, then ask before building:** *"Read `BUILD_GUIDE.md`, tell me what this is and what you'd set up, then ask my permission before implementing anything."*

---

This folder is **a kit for an AI coding agent to build piBridge tuned to your machine** — not a tool
you install as-is. The top level is **instructions**; the [`template/`](template/) subfolder holds
**skeletons** the agent copies out and fills in.

**This isn't software or a service you install — it's a *skill*, not a harness.** The whole idea is that
it's non-invasive, two ways:
- **You keep working exactly as you do now.** Same agent, same editor, same `pi`, same habits — piBridge
  changes nothing about *how you work*; your agent simply gains the know-how to drive `pi` when it helps.
- **Everything it does already exists on your system.** A capable agent can already launch `pi`, read its
  rpc stream, and watch a branch unaided — piBridge adds **no new capability**, it just captures *how* to
  do those things well (non-blocking dispatch, verdict gates, bounded waits).

The scripts the build produces are pure **convenience** — the agent could do it all by hand; they only keep
the recurring moves consistent and accurate. So "installing" piBridge is nothing more than dropping a
skill doc (plus a few optional helper scripts) into your own project — no daemon, no dependency, nothing
left running.

You hand the guide to your agent (Claude Code, Claude Desktop, pi, Cursor IDE, Cursor CLI, Aider, …). If you give it permission, it probes your environment — OS,
your `pi` install + version + RPC schema, your runtime, your shell — asks you the few things only you
can answer (language, which models, what the tool may do), then builds the real files and skill, and verifies end to end.

Why a kit instead of a ready-made script: pi's exact RPC event shapes, tool policy, models, and paths
differ per machine and interface. An agent resolving all that **once, at build time, on your system**
beats a one-size script doing fragile runtime detection.

## What piBridge is

An agent skillset that **drives a local `pi` agent** over its `--mode rpc` JSONL protocol. (`pi`
installs via npm, so Node is *assumed* already present, making JS/TS a usually-zero-install choice;
Python works too.) Fundamentally it's *how your agent talks to pi* — fire a prompt, let pi work, get
the result back. Two built-in conveniences cover the common cases:
- **Review gates** — dispatch a read-only review and get a verdict back (`READY TO BUILD`,
  `OVERALL: SHIP`, …) encoded in the exit code, with pi's full clean answer surfaced. The
  design→brief→code gate loop is one example; markers/templates/workflows are all customizable.
- **Bounded waits** — poll (with a hard cap) for external state nothing notifies you about, e.g. a
  build agent's commit landing on a branch.

These are conveniences, not limits — **anything pi can do, you can drive through the bridge** (pi's own
tools and skills included; see *piBridge is general*, below).

**Always drive pi through the bridge, dispatched as a background task** — don't hand-roll pi's raw rpc
in the foreground. That's what keeps your agent free to work while pi runs (it's woken on completion)
and lets it read pi's clean answer once (`PI_RESPONSE`) instead of parsing noisy JSONL; the manual way
blocks your agent for the whole run and burns tokens — defeating half the reason this exists. (The
`pi-rpc` launcher and `pi-watch` watcher are *optional* shell conveniences on top — the non-blocking
win comes from how the host backgrounds the `review`/`wait` call, not from those scripts.)

The crucial, most environment-specific part is the **non-blocking dispatch → wake** (your agent fires
a task and keeps working while pi runs, woken on completion) — the guide treats it as first-class.

## How to use this

1. Tell your agent: **"Follow `BUILD_GUIDE.md`."**
2. It discovers your environment, **adapts the `template/` skeletons** into real files where they
   belong, places the `pi-bridge` skill, and runs the acceptance checks.
3. Done — invoke the `pi-bridge` skill in future sessions.

## What the build produces — and what you can change

The build places a working piBridge SKILL.md tuned to your machine. **Everything below is a starting point
you can change during the build or anytime after** — edit the tool, the skill, or the prompt
templates, or just pass different flags per call.

### Included artifacts (build what you want — skip the rest)

The kit can build all of these, but **you choose which.** Two are essential — the **bridge
tool** (the dispatch mechanism) and the **`pi-bridge` skill** (what lets an agent find
and correctly drive it); the rest are conveniences you can keep, skip, edit, remove or add later.

| Artifact | Role | Change it by… |
|---|---|---|
| **bridge tool** — `review` / `wait` / `kill` / `cleanup` / `manifest` | *(core)* the CLI the agent drives | edit the script(s); add your own subcommands |
| **`pi-bridge` skill** | *(core)* what makes the bridge usable by an agent — how a future session discovers it and learns the moves (dispatch→wake, verdict markers, the workflow) | edit the `SKILL.md` |
| **launcher + watcher** (your shell only) | *(optional)* ad-hoc driving + a live-transcript window | edit the shell script, or omit |
| **prompt templates** — `design-research`, `brief-review`, `code-review` | *(optional)* reusable, consistent review prompts | edit/add `.md` files, or write prompts inline |
| **`pibridge.json`** · **`pi-help.txt`** · **`README.build.md`** | *(optional, recommended)* build manifest · pi CLI reference · human build record | regenerate/edit as the setup changes |

### Commands & features

| Command | What it does | Notable defaults (all changeable) |
|---|---|---|
| `review -f <prompt> --cwd <repo>` | Read-only pi review: captures the clean answer, scans for a verdict marker, encodes it in the exit code (`0` marker · `3` none · `1` fail), and prints the full answer | markers `READY TO BUILD / REVISE FIRST / OVERALL: SHIP / OVERALL: REWORK` · tool policy `--exclude-tools edit,write` · timeout 300 s |
| `review --attach --name <label>` | Re-monitor an already-running review by its label (bounded; never re-dispatches) | — |
| `wait --git-ahead <branch> <base>` · `--file-regex <file> <re>` | Bounded poll for external state (a commit landing, a file matching); exit `0` met · `2` timeout · `1` error | interval 15 s × max-iters 40 (≈10 min cap) · `--require-msg` for two-commit TDD |
| `kill` | Idle sweep: kill pi left **idle past a threshold**, by registered PID; prune the registry | **off by default** (it kills) — `--force` to run; idle threshold 10 min (`--idle-min`) |
| `cleanup` | Kill **all** dangling registered pi sessions (clean slate); `--dry-run` to preview | always explicit; not gated by the idle-kill default |
| `manifest` | Print the build manifest (host, runtimes, routing, paths, prefs) to stdout — an agent command | — |
| `ping` | One-shot connectivity smoke test | model · prompt · timeout |
| watcher | Open a window that live-follows the session transcript | terminal emulator detected at build |

### Knobs you can tune (during or after the build)

| Knob | Default | How to change |
|---|---|---|
| Verdict markers | the 4 above | `--markers "A,B"` per call, or change the baked default set |
| Tool policy ("read-only" intent) | `--exclude-tools edit,write` | `--tool-policy` — denylist, allowlist `--tools read,grep,…`, or `--no-tools` |
| Models / agents by **role** | one `general` model; add `reviewer` / `coder` / `researcher` / … (combinable) after the build passes its tests | `--model=<id>` per call; the `models` palette + gate→role in `pibridge.json`, mirrored in `SKILL.md` |
| Idle `kill` sweep | **off by default** (it kills pi) | `kill --force` to run; build can set it on; threshold via `--idle-min` (10 min) |
| Review timeout / wall-clock pad | 300 s / +60 s | `--timeout` |
| `wait` cadence & cap | 15 s × 40 (≈10 min) | `--interval` / `--max-iters` |
| Gate workflow & prompt templates | design→brief→code example | edit `SKILL.md` + the templates dir |
| Dispatch→wake host | your interface (Phase 0e) | re-wire + document in `SKILL.md` |

### piBridge is general — *how you talk to pi*, not a fixed scope

piBridge is the **interaction channel** between your orchestrating agent and a full `pi` agent — not a
narrow set of allowed actions. **Anything you'd do with `pi` directly, you can drive through the bridge.**

- **pi keeps all of its own tools and skills.** Your agent can tell pi to use them — e.g. *"run your
  `autoresearch` skill on X"* (if this pi has one), *"use your web-search tool,"* or any tool/skill the
  pi install provides. The bridge just carries the prompt and streams pi's work back.
- **"Read-only" is the *review gate's* default, not a limit.** It's a tool policy
  (`--exclude-tools edit,write`) chosen so a review can't change what it reviews. Set a more permissive
  `--tool-policy` (an allowlist, or none) and pi does exactly as much as you allow — including work that
  writes, runs, or researches.
- **No *per-task* scaffolding required.** For a one-off, just hand `review` a prompt — you don't build a
  new skill, gate, or template per task. The verdict markers and prompt templates only make **recurring**
  tasks uniform and one-command; use them when a task repeats, skip them for one-offs. (The `pi-bridge`
  skill itself is the bridge's operating manual — that's how your agent knows to do any of this.)

So a "review" is just the framed case of the general primitive: *dispatch a prompt to pi — with whatever
tools and skills you permit — and get its result (plus an optional verdict) back.*

## Contents

| Path | Role |
|---|---|
| `BUILD_GUIDE.md` | The build instructions — **start here.** |
| `README.md` | This file. |
| `template/` | Skeletons to adapt (driver, review/wait/kill/cleanup, ping, launchers, watcher, tests, `SKILL.md`, build README, `pibridge.json` manifest, prompt templates) — see [`template/README.md`](template/README.md). |

## Requires (the guide checks these for you)

`pi` (`npm install -g pi`), a runtime for the language you choose, and an API key for whichever model
provider(s) you have configured in pi. The guide decides the language *with you* and confirms which
configured models to use before building.
