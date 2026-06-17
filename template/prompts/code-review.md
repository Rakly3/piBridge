<!-- TEMPLATE prompt — code-review gate (§4f). Fill <<…>>; this gets written to the scratch dir per run
     and --consume'd. House style: read-only header, what to assess, fed-not-hunted context, exact verdict. -->

# Code review — <<FEATURE/BRANCH>>

READ-ONLY — report only; do NOT modify the code under review. You MAY read files and run `git diff`
to inspect; you must not change anything. Do NOT re-run tests/lint — verification is already done
(<<N>> green, lint clean). Just read the diff and reason.

## Scope
<<WHAT CHANGED — paste the diff or name the files/range, e.g. `git diff <base>..<branch>`>>

## Assess
- Correctness & edge cases; does it do what the brief specified?
- Any regression the existing tests would miss (if so, name the missing regression test).
- Reuse / simplification / efficiency; scope creep beyond the brief.
- <<ANYTHING SPECIFIC TO THIS CHANGE>>

## Output
Findings ordered by severity (blocking → minor), each citing file:line. Then end with EXACTLY one of:
- `OVERALL: SHIP` — correct and complete (minor nits OK).
- `OVERALL: REWORK` — blocking issues; list what must change (and the regression test each needs).
