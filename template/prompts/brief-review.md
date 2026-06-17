<!-- TEMPLATE prompt — brief-review gate (§4f). Fill <<…>>. Written to scratch per run, --consume'd. -->

# Brief review — <<FEATURE>>

READ-ONLY — report only; do NOT modify anything. Judge whether this build brief is ready to hand to
the build agent to implement. You MAY read the repo to check the brief against reality.

## The brief
<<PASTE THE BUILD BRIEF — goal, acceptance criteria/test cases, files to touch, constraints>>

## Assess
- Is it unambiguous and complete enough to implement without guessing?
- Are the acceptance criteria / test cases concrete and verifiable?
- Any missing edge case, risk, or scope problem? Anything that contradicts the codebase?

## Output
Concrete fixes the brief needs (if any). Then end with EXACTLY one of:
- `READY TO BUILD` — an agent could implement this correctly as written.
- `REVISE FIRST` — list exactly what to change before dispatching.
