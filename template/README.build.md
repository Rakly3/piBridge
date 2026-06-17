<!-- TEMPLATE — the build's own README. Fill this in during Phase 6 and drop it in the build dir.
     It records what THIS build actually is, so a future session (or review) understands the setup. -->

# piBridge (this build)

Built per `BUILD_GUIDE.md` on <<DATE>> for **<<INTERFACE>>** (the driving interface).

> Human-readable summary. The **machine-readable source of truth** is [`pibridge.json`](pibridge.json)
> (host, pi invocation + RPC event shapes, runtime, arg-style, gate routing + markers, file locations,
> preferences). Keep the two in sync; agents should read the manifest before changing the bridge.

## Setup recorded
- **Language / runtime:** <<LANGUAGE>> — `<<RUNTIME>>`
- **pi:** `<<PI_CMD>>` (version <<PI_VERSION>>)
- **Command:** `<<PIBRIDGE>>`  ·  **log dir:** `<<LOG_DIR>>`  ·  **skill installed at:** `<<SKILL_DIR>>`
- **Dispatch → wake:** <<HOST_DISPATCH_WAKE>>
- **Tool policy (read-only intent):** <<TOOL_POLICY>>  — *why:* <<WHY_TOOL_POLICY>>
- **Idle kill:** `killEnabled=<<KILL_ENABLED>>` (off by default — `kill --force` to run) · threshold <<IDLE_KILL_MIN>> min · `cleanup` kills all dangling sessions

## Models & roles (the palette your agent picks from)
Each pi model — and `agent`, if this pi selects one — carries one or more **role** classes: `general`
(the default), `reviewer`, `coder`, `researcher`, … (combinable). The agent passes the chosen model
with `--model=<id>`; the optional "when to prefer" note lives in `pibridge.json` → `models`.

| Model (or agent) | Role(s) | When to prefer (optional) |
|---|---|---|
| <<DEFAULT_MODEL>> | general | <<everyday default>> |
| <<MODEL_B>> | reviewer, researcher | <<e.g. strong reasoner — code-review + design-research>> |

**Gate → role:** design-research → researcher · brief-review → reviewer · code-review → reviewer
(each resolves to a palette model with that role; falls back to the general model if none).

> Registered **after** the build passes its tests (Phase 6): the user is asked which models/agents to
> add and what role each plays — "general" is always a fine answer.

## Verify
```
<runtime> pi_ping.py            # expect: === TEXT: pong
<runtime> -m pytest -q          # verdict-scanner tests green
```

## Design decisions (deliberate — don't "fix" these)
<!-- WHY entries so a future review doesn't mis-flag intentional design as bugs (rule 6). -->
- **"Read-only" = don't modify the reviewed artifacts**, not a sandbox — pi may use the terminal to
  inspect and writes its own report. (Shell stays available; the prompt also says "report only.")
- **Clean-answer sidecar + full `PI_RESPONSE`** (never a truncated tail) — caller reads it once.
- **`.done` sentinel + `.status` last-activity** — completion + liveness signals for the host.
- **Process-tree kill after `agent_end`** — rpc-mode pi lingers; plain terminate orphans the child.
- **Bounded `wait`; idle `kill` OFF by default** — `kill` (idle) is opt-in via `--force` because it
  kills pi; `cleanup` is the explicit kill-all. Nothing kills pi automatically.
- **`--cwd` required; no personal paths in defaults** — portability.
- **Tool policy passed verbatim via `--tool-policy`** — the driver forwards the chosen pi tool flags
  unparsed, so denylist / allowlist / no-tools (and any future pi flag) all work through one code path.
- <<ANY DECISION YOU MADE DIFFERENTLY — record it here with its why.>>
