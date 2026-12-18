# Spec: JSON output flag for tally

## Problem
Scripts that call `tally` have to parse its text table. The text format changes with
column widths, so a script breaks when an item name gets long.

## Users
- A developer who pipes `tally` output into another program.

## Goals
- `tally --json` prints the same counts as JSON that a program can read.

## Non-goals
- No other output formats.

## Constraints
- B1 [invariant]: the text output without `--json` stays the same.
- T1 [boundary]: stdlib only.
- S1 [invariant]: the change adds no high-severity posture finding.

## Ontology
- none

## Tensions
- TN1 [trade_off]: JSON keys could follow the text columns or a new schema (between: B1, T1; status: resolved; strategy: Transform; decision: D1)

## Required truths
- RT1 [SPECIFICATION_READY]: `--json` prints a JSON list of item and count pairs in the text order (parent: OUTCOME; maps_to: T1; reqs: R1; confidence: 0.8; check: python3 -m unittest discover)
- RT2 [SPECIFICATION_READY]: the old tests still pass unchanged (parent: RT1; maps_to: B1; reqs: R2; confidence: 0.9; check: python3 -m unittest discover)
- RT3 [SPECIFICATION_READY]: the posture audit finds nothing high (parent: OUTCOME; maps_to: S1; reqs: R3; confidence: 0.9; check: python3 -m unittest discover)

## Solution options
- OPT-A: a `--json` flag that reuses the counting code and prints `json.dumps` of the ordered pairs (complexity: Low; reversibility: TWO_WAY; satisfies: RT1, RT2, RT3)
- OPT-B: a separate `tally-json` command (complexity: Medium; reversibility: TWO_WAY; satisfies: RT1, RT3)
Recommended: OPT-A — it satisfies every required truth with the least code.

## Requirements
- R1: `tally --json` must print the counts as a JSON list of objects with `item` and `count`, in the same order as the text output. [where: tally.py, test_tally.py] [feature: tally-output] [proof: run `tally --json` on `a\nb\na\n` and read the printed JSON] [parallel-safe]
- R2: the text output without `--json` must stay byte for byte the same. [where: tally.py] [feature: tally-output] [proof: run `tally` on `a\nb\na\n` and compare the printed table with the old one] [after: R1]
- R3: the change must add no high-severity posture finding. [where: tally.py] [feature: tally-output] [proof: run the posture audit and read its findings] [after: R1]

## Acceptance criteria
- R1: a new test feeds `a\nb\na\n` and expects `[{"item": "a", "count": 2}, {"item": "b", "count": 1}]`. [cmd: {python} -m unittest discover]
- R2: the existing tests in `test_tally.py` pass unchanged. [cmd: {python} -m unittest discover]
- R3: the audit against the committed baseline finds nothing high. [cmd: {python} {skill_dir:security-posture-audit}/assets/audit_posture.py . --baseline .security/posture-baseline.json --fail-on high]

## Verification
Verify skill: .claude/skills/verify-tally

## Decisions
- D1: JSON shape? -> a list of `{"item", "count"}` objects in text order (source: the review fixture's persona)

## Open questions

## Iterations
- I1: Review fixture for the workflow-file spec, written to pass `--unattended` (2026-12-11).
