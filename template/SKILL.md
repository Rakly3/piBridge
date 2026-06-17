---
name: pi-bridge
description: "Dispatch a job to the local `pi` agent via the piBridge and get its result — and any VERDICT — back automatically, no hand-rolled polling or heartbeat. Use it for read-only review / design-research / critique / Q&A, for bounded waits on external state (e.g. a build agent's commit landing on a branch), or to task pi with its OWN tools and skills (read-only is just the review default — loosen the tool policy to let pi do work). One example workflow is the design → brief → code gates (READY TO BUILD / REVISE FIRST / OVERALL: SHIP / OVERALL: REWORK), but markers, templates, and workflows are all customizable."
---

<!-- TEMPLATE — adapt into the installed SKILL.md (Phase 6), then DELETE this comment.
     Replace every <<PLACEHOLDER>>: <<PIBRIDGE>> (the built command, e.g. `python pi_review.py`),
     <<DEFAULT_MODEL>>, <<TOOL_POLICY>>, <<HOST_DISPATCH_WAKE>>, <<IDLE_KILL_MIN>>,
     <<MANIFEST_PATH>> (abs path to pibridge.json).

     WRITE THE INSTALLED FILE LEAN. This skeleton over-explains on purpose (to teach you); the installed
     file must not. It loads into context every session, so minimize tokens WITHOUT losing accuracy or
     adding ambiguity — decisive imperative bullets, no prose, no rationale, no meta.
       KEEP: the command synopses; verdict markers + exit codes; the dispatch→wake rule (one background
       task = one wake; on a timeout re-attach with `--attach`, never re-send); the model/role table;
       the workflow steps; the regression/TDD rules; the manifest pointer.
       DROP: this comment; the "## The core idea / why this exists" section; the sentence about how the
       bridge was built; any line that explains instead of instructs. If a line doesn't change what the
       agent DOES, cut it. -->

# pi-bridge — drive pi via piBridge (the verdict comes back to you)

This bridge was built and installed once for this machine via `BUILD_GUIDE.md`. For pi's exact CLI
flags here, see `pi-help.txt` next to this file.

## The core idea (why this exists)

The bridge **drives pi to `agent_end`, captures the clean answer, and exits** — the ideal shape for a
backgrounded task. **The bridge process waits for pi; your agent does not.** You launch it as a
background task and keep working.

**On this install** the dispatch → wake works via: **<<HOST_DISPATCH_WAKE>>**
*(e.g. "Claude Code `run_in_background` + the task-completion notification re-invokes the agent").*
So: one backgrounded `review` = one wake. **Do not** set a long heartbeat or start a second poller —
the completion (or the driver's `<log-stem>.done` sentinel) IS the wake.

**Non-blocking is the point: keep working while pi reviews.** A high-value pattern: dispatch the
review, do **your own** independent review of the same diff while pi runs, and **compare notes** when
it returns — two passes, one wall-clock wait. To tell **working** from **stuck** mid-run, check the
live transcript (or `<log-stem>.status`): advancing → working; silent past a generous threshold with
no `.done` → likely stuck. **Every background launch has a timeout** — if it fires before `.done`,
don't assume failure: check liveness, and if pi's still working, **re-attach a bounded monitor** on
`.done` (`<<PIBRIDGE>> review --attach --name <label>`, same label as dispatch) — **never re-send the prompt**.

## review — run a gate, get the verdict

```
<<PIBRIDGE>> review -f <prompt.md> --cwd <repo> [--out <log>] [--name <label>]
                    [--model <<DEFAULT_MODEL>>] [--timeout 300] [--session <id> | --no-session]
                    [--markers "READY TO BUILD,REVISE FIRST,OVERALL: SHIP,OVERALL: REWORK"]
<<PIBRIDGE>> review --attach --name <label>     # re-monitor a running review; no re-dispatch
```
- **"Read-only" means: don't modify the code/docs under review** — *not* that pi can't write its own
  report or use the terminal to inspect. This install's tool policy is **<<TOOL_POLICY>>**. Whatever
  it is, also put "report only, do NOT modify the repo" in your prompt.
- **Tell pi NOT to re-run tests/lint you've already done** — feed it the diff instead, or it burns its
  budget hunting for an interpreter and returns no verdict (`PI_VERDICT: NONE`, exit 3).
- Captures pi's **clean answer** and scans it for the **last/decisive** marker.
- **Exit code encodes the verdict:** `0` marker found (`PI_VERDICT: <marker>`) · `3` finished, no
  marker · `1` failed/timed out.
- Prints `PI_VERDICT:`, `PI_LOG:`, and **`PI_RESPONSE:`** (pi's *full* clean answer). **Read
  `PI_RESPONSE` — no need to open the log.**

## Models — pass the right one with `--model=<id>`

Each configured pi model/agent carries role class(es); the default role is **general**. Pick by role:

| Model | Roles |
|---|---|
| `<<DEFAULT_MODEL>>` | general |
<!-- TEMPLATE: one row per model the user registered (Phase 6); roles ∈ general · reviewer · coder · researcher, combinable. Fill from pibridge.json `models`; drop this comment. -->

Gate→role: code-review → **reviewer** · design-research → **researcher** · brief-review → **reviewer**
(resolves to a model with that role; falls back to the general model if none). "When to prefer" notes
live in `<<PIBRIDGE>> manifest` → `models`.

## wait — bounded poll on external state

```
<<PIBRIDGE>> wait --cwd <repo> --git-ahead <branch> <base> [--interval 15] [--max-iters 40] [--require-msg REGEX]
<<PIBRIDGE>> wait --cwd <repo> --file-regex <file> <regex> [--interval 15] [--max-iters 40]
```
- `--git-ahead BRANCH BASE` → MET when BRANCH has ≥1 commit not in BASE. `--file-regex` → MET on match.
- Exit `0` met · `2` timed out · `1` error (bad repo/branch). Bounded: ≈ `interval × max-iters` s
  (a fixed iteration count — never an open-ended loop).

## An example workflow: the revise → rework → ship gates

**One usable workflow, not the only way to use piBridge** — markers, templates, and workflows are all
yours to change. ("Build agent" = whatever you dispatch builds to; `<base>` = your integration branch.)

1. **Design-research (advisory — not a gate)** — `review` a design brief → fold Pi's recommendations
   in. If you want a verdict here, pass distinct `--markers` (e.g. `PROCEED,RECONSIDER`) rather than
   reusing the brief gate's pair.
2. **Brief-review (gate)** — `review` the build brief: `REVISE FIRST` → revise & re-run until
   `READY TO BUILD`; then **dispatch the build agent.**
3. Dispatch; **`wait --git-ahead <feat-branch> <base>`** for the commit.
4. Verify locally (tests, linter, scope).
5. **Code-review (gate)** — `review` the diff: `OVERALL: REWORK` → focused rework & re-check until
   `OVERALL: SHIP`.
6. On `SHIP` + green: merge to `<base>`.

### Regression-test rule (non-negotiable)
Anything wrongly implemented that the tests did NOT catch → the fix MUST add a **regression test that
reproduces that specific failure** (red before, green after). The re-check must confirm the test
actually exercises the bug path, not a green-regardless smoke test.

### TDD enforcement (Hybrid policy)
- **Fixes / REWORK → real red-green two-commit:** failing test(s) first (subject `red:`), then impl
  (subject ends `[done]`). Confirm `red:` fails; use `--require-msg '\[done\]'` with `wait` so it
  fires on the FINAL commit, not the intermediate `red:`.
- **Feature builds → spec-first + teeth-check:** the code-review gate verifies each new test via a
  mutation (break the behavior → test must fail; revert). Vacuous tests are rejected.

## Notes / gotchas

- One review = one background task. Don't pair it with a poller or a heartbeat.
- **Iterating a gate?** Reuse the same pi `--session` for the rework/revise re-check (pi keeps its
  prior context); use `--no-session` for an independent pass. Kill the session at loop end.
- **Cleanup:** `<<PIBRIDGE>> kill` (idle sweep) is **off by default** — run `<<PIBRIDGE>> kill --force`
  to clear pi idle past ~<<IDLE_KILL_MIN>> min, or `<<PIBRIDGE>> cleanup` to kill **all** dangling pi
  sessions (`--dry-run` to preview first).
- `--markers` overrides the verdict set for non-standard gates (e.g. `APPROVED,REJECTED`).
- Logs land in the build's log dir as `<name>.log` (gitignored); pass `--out` to control the path.
- **Before changing or extending this bridge, read its build manifest** — run **`<<PIBRIDGE>> manifest`**
  (prints `pibridge.json` to stdout; no need to know its path) or open `<<MANIFEST_PATH>>` directly. It's
  the machine-readable record of this install's host, **runtimes + execution context (Node/Python
  versions, global/venv/container)**, pi invocation + RPC event shapes, arg-style, gate routing +
  markers, file locations, and preferences — the source of truth, so you don't re-probe the machine or
  re-ask the user. (`manifest`, like `review`/`wait`/`kill`, is an **agent command you run** — not a
  user-facing slash command.)
