# piBridge templates — skeletons to adapt, not files to ship

These are **starting-point skeletons** for the files described in [`../BUILD_GUIDE.md`](../BUILD_GUIDE.md).
They are **not runnable as-is** and are **not** the files you install. Read the BUILD_GUIDE first,
then use these to move faster:

1. **Copy** the relevant skeleton out to where the real file belongs (the build dir / skill dir you
   chose in Phase 0b) under whatever name your language uses. **Don't edit in place here.**
2. **Replace every `<<PLACEHOLDER>>`** with the value you resolved during the build.
3. **Resolve every `# TODO(§…)`** — they point at the BUILD_GUIDE section that decides that bit.
4. If you chose a language other than Python (Phase 0a), treat the `.py` skeletons as **reference
   pseudocode and port them.** The shell skeletons come in PowerShell and bash — keep only the one
   for the user's shell.

Anything env-specific is a **placeholder or a clearly-marked example**, never a baked-in value.

## Placeholders used in these skeletons

| Placeholder | What to substitute | Resolved in |
|---|---|---|
| `<<PI_CMD>>` | absolute path/command for `pi` | Phase 1 |
| `<<RUNTIME>>` | absolute interpreter/runtime path (e.g. python/node) | Phase 1 |
| `<<DEFAULT_MODEL>>` | default model id the user approved | Phase 2 |
| `<<MODEL_B>>`, … | additional model(s) in the role palette (reviewer/coder/researcher), if any | Phase 6 |
| `<<LOG_DIR>>` | log/artifacts directory (gitignored) | Phase 0b/6 |
| `<<SKILL_DIR>>` | where `SKILL.md` is installed | Phase 0b |
| `<<KILL_ENABLED>>` | whether the idle `kill` sweep is on by default (recommended `false` — `kill` then needs `--force`) | §4g |
| `<<IDLE_KILL_MIN>>` | idle-kill threshold (min) recorded in the docs; the code bakes `--idle-min 10`, overridable | §4g |
| `<<HOST_DISPATCH_WAKE>>` | how the host backgrounds + wakes (e.g. "Claude Code `run_in_background` + task notification") | Phase 0e |
| `<<MANIFEST_PATH>>` | absolute path to the installed `pibridge.json` build manifest | Phase 6 |
| `<<TOOL_POLICY>>` | the read-only pi tool flags the user chose, passed verbatim via `--tool-policy` (e.g. `--exclude-tools edit,write`, an allowlist `--tools read,grep,find,ls`, or `--no-tools`) | §4b |

## Files here

| Skeleton | Becomes | BUILD_GUIDE |
|---|---|---|
| `pi_rpc.py` | the driver | §4a |
| `pi_review.py` | `review` + `wait` + `kill` + `cleanup` + `manifest` | §4b, §4g |
| `pi_ping.py` | connectivity smoke test | §4c |
| `pi-rpc.ps1` / `pi-rpc.sh` | shell launcher (keep one) | §4d |
| `pi-watch.ps1` / `pi-watch.sh` | live-transcript watcher (keep one) | §4d |
| `test_pi_review.py` | verdict-scanner tests | §4e |
| `SKILL.md` | the installed skill (tune placeholders) | Phase 6 |
| `README.build.md` | the build's own README (human-readable) | Phase 6 |
| `pibridge.json` | build manifest — machine-readable source of truth (non-secret metadata only) | Phase 6 |
| `prompts/*.md` | per-gate prompt templates | §4f |

> Every deliberate tradeoff in these skeletons carries a `# WHY:` comment (rule 6). Keep those, and
> add your own for any decision you make differently — so a future review doesn't "fix" intentional
> design.
