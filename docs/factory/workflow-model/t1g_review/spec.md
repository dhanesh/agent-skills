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

## Ontology
- none

## Required truths
- RT1 [SPECIFICATION_READY]: `--json` prints a JSON list of item and count pairs in the text order (parent: OUTCOME; maps_to: T1; reqs: R1; confidence: 0.8; check: python3 -m unittest discover)
- RT2 [SPECIFICATION_READY]: the old tests still pass unchanged (parent: RT1; maps_to: B1; reqs: R2; confidence: 0.9; check: python3 -m unittest discover)

## Requirements
- R1: `tally --json` must print the counts as a JSON list of objects with `item` and `count`, in the same order as the text output. [where: tally.py, test_tally.py]
- R2: the text output without `--json` must stay byte for byte the same. [where: tally.py]

## Acceptance criteria
- R1: a new test feeds `a\nb\na\n` and expects `[{"item": "a", "count": 2}, {"item": "b", "count": 1}]`. [cmd: {python} -m unittest discover]
- R2: the existing tests in `test_tally.py` pass unchanged. [cmd: {python} -m unittest discover]

## Open questions
- none
