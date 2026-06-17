<!-- TEMPLATE prompt — design-research gate (§4f). Fill <<…>>. Written to scratch per run, --consume'd.
     Note: design-research often wants a fresh/--no-session pass for an unbiased view (§4g). -->

# Design research — <<TOPIC/PROBLEM>>

READ-ONLY — report only; do NOT modify anything. You MAY read the repo and run read-only shell to
ground your analysis. Produce a design opinion, not code.

## Problem
<<WHAT WE'RE TRYING TO DO, constraints, what exists today (files/approach)>>

## Questions to answer
- What approaches fit, and the tradeoffs between them?
- Risks, edge cases, and failure modes of the leading option.
- Concrete recommendation + the minimal slice to build first.
- <<ANY SPECIFIC UNKNOWN>>

## Output
A reasoned recommendation with tradeoffs. Design-research is usually **advisory** — you read the
recommendation rather than gating on it — so a verdict is optional. If you do want one, end with a
one-line verdict using a marker set you pass via `--markers`. Prefer markers **distinct** from the
brief-review gate (e.g. EXACTLY one of `PROCEED` / `RECONSIDER`) so the two gates don't share a pair.
