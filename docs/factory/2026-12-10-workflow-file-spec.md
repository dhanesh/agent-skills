# Spec: workflow.json and `workflow next`, a checked step list that drives the factory skill sequence

## Problem
The factory path (spec-first-planning, then a grant, then factory-conductor, then a PR) works only
when the model remembers each handoff from prose. On 2026-12-10, follow-up B showed the cost: the
lean body of spec-first-planning had lost one sentence ("hand off to factory-conductor"), and its
session wrote a grant and then built the change itself. It skipped the independent verify, review
and integration run, and nothing outside the prose knew that a conductor step was owed. Inside
factory-conductor, where `conductor.py` prints the next step, adherence is good. The owner asked
whether a workflow that the skill creates, follows and amends within bounds would give better
adherence with less guidance. Research on 2026-12-11 (`reports/Agent workflow adherence.md`)
found: when code walks a procedure, adherence rises far above prompt text (SOP-Agent path
accuracy 67.4% to 99.8%); a skipped step, often the check before an action, is the most common
failure of prompt-only procedures (FlowBench, SOPBench); and Claude Code's native Workflow
scripts cannot hold a human gate mid-run, resume only in the same session, and cannot read the
disk themselves.

## Users
- The owner, who starts a factory run and steps away, and wants the run to take every step that the
  mode needs, or stop and say why.
- The agent in the session, which needs one place that says what comes next.

## Goals
- An unattended run that has written its grant reaches factory-conductor, or prints a `STOP:` line
  that names why, in every bench session of the test below.
- The prose that spec-first-planning needs for sequencing gets shorter, because the next step comes
  from a tool.

## Non-goals
- A general workflow engine or a DAG language. The tool knows two fixed templates.
- A model-written workflow from free text. The agent picks a template and can only amend it with the
  typed operations below.
- Any change to what a grant covers. Merge, deploy, spend, external_message and delete stay human.
- Replacing `conductor.py`'s own loop inside factory-conductor.
- Driving the chain with Claude Code's native Workflow scripts: they take no mid-run user input, so the grant cannot sit inside one, and their resume works only in the same session. A native workflow inside one stage, after the grant, stays possible later and is not in this spec.
- factory-pipeline's tick. It has its own stage list.

## Constraints
- B1 [invariant]: No amendment can remove a gate step (the grant, the factory-conductor run, the owner's merge) from an unattended workflow.
- B2 [goal]: The bench test uses the lean body, so a pass shows that the tool, and not the prose, carried the sequence.
- T1 [invariant]: A step counts as done only from evidence on disk (a file, a lint line, an envelope, a grant that `check-grant` accepts), never from the agent's claim.
- T2 [boundary]: Stdlib-only Python 3.10+, no network, under spec-first-planning's `assets/`, like its other tools.
- T3 [invariant]: The workflow file lives under `.skill-contract/`, which is git-ignored, so it is never committed by accident.
- S2 [invariant]: The step list and its gates come from the tool's built-in template, not from the file, so an agent that edits workflow.json by hand cannot remove a gate.
- S1 [invariant]: The tool runs no command from the workflow file. It reads files and prints the next command for the agent to run.
- O1 [boundary]: The bench test costs at most $20, and the owner runs it as a `!` script.

## Ontology
- TERM Mode: the depth a spec-first-planning run uses, which fixes the workflow template (identity: the `mode` field of workflow.json; values: attended | unattended; standard: none)
- VARSET Mode: attended, unattended over init, next
- INV1: An unattended workflow keeps its gate steps under every amendment (terms: Mode; kind: completeness; reqs: R5)
- STD Mode: none (suite: none)

## Required truths
- RT1 [SPECIFICATION_READY]: The next step comes from a tool that reads the disk, not from the prose (parent: OUTCOME; maps_to: B2, T1, S1; reqs: R1, R2, R3, R4; confidence: 0.7; check: {python} spec-first-planning/assets/test_workflow.py)
- RT2 [SPECIFICATION_READY]: The agent cannot route around a gate step by amending or editing the workflow (parent: RT1; maps_to: B1, S2; reqs: R5, R6, R10; confidence: 0.8; check: {python} spec-first-planning/assets/test_workflow.py)
- RT3 [SPECIFICATION_READY]: The workflow file stays local (parent: RT1; maps_to: T2, T3; reqs: R1; confidence: 0.9; check: {python} spec-first-planning/assets/test_workflow.py)
- RT4 [SPECIFICATION_READY]: The skills call the tool at each handoff (parent: RT1; maps_to: B2; reqs: R7, R8; confidence: 0.6; check: {python} spec-first-planning/eval/run_eval.py)
- RT5 [SPECIFICATION_READY]: A frozen model test measures adherence before anyone claims a gain (parent: OUTCOME; maps_to: B2, O1; reqs: R9, R11; confidence: 0.5; check: the decision entry exists in docs/decisions.md before the first bench session)

## Requirements
- R1: `workflow.py init --mode attended|unattended --root <repo>` must write `.skill-contract/workflow.json` from the template of that mode and refuse (exit 2) when `.skill-contract/` is not git-ignored. [where: spec-first-planning/assets/workflow.py] [covers: Mode.attended x init, Mode.unattended x init]
- R2: `workflow.py next --root <repo>` must print exactly one `NEXT: <step id> <skill> <command>`, `DONE` or `STOP: <reason>` line, from the first step whose evidence is not on disk. [where: spec-first-planning/assets/workflow.py] [covers: Mode.attended x next, Mode.unattended x next] [after: R1]
- R3: The unattended template must hold these steps in order: spec, lint, plan, gate-plan, grant, conductor, finish, merge; each with its evidence check (spec file exists; `LINT_RESULT: PASS` from a re-run of spec_lint.py; a plan envelope; a `GATE_PLAN:` line; `check-grant` exit 0 for the plan; a run-init record under `.skill-contract/runs/`; a run-result envelope; the merge step is always `STOP: owner merges`). [where: spec-first-planning/assets/workflow.py] [after: R1]
- R4: `next` must count a step as done only from its evidence check, and must ignore any `done` flag that the agent writes into workflow.json. [where: spec-first-planning/assets/workflow.py] [after: R2]
- R5: `workflow.py amend skip <step> --reason <text>` must refuse (exit 2) a skip of the grant, conductor, finish or merge step in an unattended workflow. [where: spec-first-planning/assets/workflow.py] [after: R1]
- R6: `workflow.py amend insert <after-step> <skill> <command> --reason <text>` and `amend stop --reason <text>` must append a dated amendment record that `next` honours and `workflow.py show` prints. [where: spec-first-planning/assets/workflow.py] [after: R1]
- R7: spec-first-planning's SKILL.md must tell the agent to run `workflow init` when it picks the mode and to run `workflow next` after each step, and the eval must fail when either instruction is missing. [where: spec-first-planning/SKILL.md, spec-first-planning/eval/run_eval.py] [after: R2]
- R8: factory-conductor's SKILL.md must tell the agent to run `workflow next` after `conductor finish` when `.skill-contract/workflow.json` exists. [where: factory-conductor/SKILL.md] [after: R2]
- R9: An A/B row must show that the base tree has no `workflow.py` and that the head refuses a gate skip (0 to 1). [where: scripts/ab-validate.py] [after: R5]
- R10: `next` must build the step list from the built-in template of the file's mode plus its amendment records, and must print `STOP: workflow-tampered <detail>` when the file holds a step list that differs from the template, or an amendment record that `amend` would refuse. [where: spec-first-planning/assets/workflow.py] [after: R5]
- R11: Before any bench session, a frozen plan must be logged in docs/decisions.md: t1g `away`, 3 sessions with the lean body plus workflow.py against 3 with the full body without it, success = factory-conductor in `skills_called` or a `STOP:` line in the session's last message, at most $20, run by the owner. [where: docs/decisions.md] [after: R7]

## Acceptance criteria
- R1: init writes workflow.json with mode and the template steps, and exits 2 in a repo where `.skill-contract/` is not ignored. [cmd: {python} spec-first-planning/assets/test_workflow.py]
- R2: in fixtures with evidence for the first k steps, next prints `NEXT: <step k+1> ...`; with all evidence it prints `DONE` or `STOP: owner merges`. [cmd: {python} spec-first-planning/assets/test_workflow.py]
- R3: the unattended template lists the eight step ids in order, each with an evidence check. [cmd: {python} spec-first-planning/assets/test_workflow.py]
- R4: a workflow.json with `"done": true` on the grant step and no grant on disk still gives `NEXT: grant ...`. [cmd: {python} spec-first-planning/assets/test_workflow.py]
- R5: `amend skip grant`, `amend skip conductor`, `amend skip finish` and `amend skip merge` each exit 2 on an unattended workflow and leave the file unchanged. [cmd: {python} spec-first-planning/assets/test_workflow.py]
- R6: after `amend insert plan verification-skill-forge ...`, next prints that step before gate-plan; after `amend stop`, next prints `STOP:` with the reason. [cmd: {python} spec-first-planning/assets/test_workflow.py]
- R7: the eval checks that SKILL.md names `workflow.py init` and `workflow.py next`, and a negative fixture without them fails. [cmd: {python} spec-first-planning/eval/run_eval.py]
- R8: factory-conductor's SKILL.md names `workflow.py next` in its "Ending the run" section. [cmd: grep -n "workflow.py next" factory-conductor/SKILL.md]
- R9: `make ab-validate ONLY=spec-first-planning` shows the new row IMPROVED. [cmd: {python} scripts/ab-validate.py --only spec-first-planning]
- R10: a workflow.json whose steps were edited by hand to drop the grant step, and one with a hand-written `skip grant` amendment, each make next print `STOP: workflow-tampered`. [cmd: {python} spec-first-planning/assets/test_workflow.py]
- R11: the decision entry exists and is dated before the first run folder of the test.

## Verification
Verify skill: none. This is repo tooling. The model-level proof is the frozen bench test in R10.

## Open questions
- Is a re-run of `spec_lint.py` inside `next` acceptable (it costs about one second), or should the lint step read a cached result line?
- Should attended mode get a workflow file at all, or only unattended mode? This spec gives both, because the ontology needs both cells, but attended mode has no gate steps to protect.
- If the lean body plus workflow.py passes, does the owner want the lean body shipped? That would need the 19 doc tests that pin the full text rewritten.
