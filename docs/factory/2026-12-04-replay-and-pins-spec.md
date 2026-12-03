# Spec: replay, pin and plan-field guardrails

## Problem

The feedback-fixes run (PR #142, report `docs/factory/feedback/2026-12-03-feedback-fixes-run.md`)
ranked three fixes first, and a review of how the skills couple found two more gaps.

1. A new lint rule went into a spec without a replay over the tracked specs. R3 of that run
   failed every real spec, and it caused the run's only owner gate. Today a replay is a
   hand-written shell loop that nobody is told to run.
2. Decisions about code had no `[checked: ...]` command. The attended prep commit d7793d8 gave
   the 21 flagged decisions a command, and all 12 tracked factory specs now pass
   `--unattended`. The planner docs still do not say to check a claim that has no backticks.
3. The version-pin check matches only the plain quoted version. It missed the escaped pins
   (`"2\.11\.0"`) in two planner tests, and it does not see the recipes under
   `.claude/skills/*/features/`, where `conductor-evidence-gate.md` still describes an old
   conductor version.
4. The staleness check knows only `origin/main` and `main`. A repository whose default branch
   is `master` or `trunk` gets a NOTE on every lint.
5. An older factory-conductor ignores a plan field it does not know. A plan that relies on a
   gate field (`cells`, `min_tier`, `clauses`, `verification`) then runs without that gate,
   and nothing tells the user to update the conductor.

## Users

- The owner, who approves plans and grants and reads the run's feedback report.
- The planner agent, which adds lint rules, writes specs and bumps versions.
- A user who installs only some of the skills, or older copies, and must learn when a plan
  needs a newer conductor.

## Goals

- A planner can see every FAIL line that a new or changed lint rule adds across the tracked
  specs before the rule goes into a spec.
- An unattended version bump finds escaped pins, and it reports stale recipe pins for the owner.
- The staleness check finds the default branch of any repository that has an `origin/HEAD`.
- From factory-conductor 1.9.0, an unknown plan field gives a WARN with a registry link and an
  update hint. An unknown field that the plan marks critical refuses the run.

## Non-goals

- Editing recipes under `.claude/skills/verify-agent-skills/features/`: the owner edits
  them. The expected results that d7793d8 changed are in an owner patch (D3).
- Making conductors that are already installed (1.8.1 and older) report unknown fields: they
  do not have the code. The rule applies from 1.9.0.
- Fetching the registry from the network: the WARN prints the link, and an agent or a human
  may open it.
- Running the survey inside `make gate`: it is a planning tool, and the run's monitor uses it.
- The other ranked fixes (4 to 12) in the feedback report.

## Constraints

- B1 [goal]: Before a lint rule enters a spec, a planner can list every FAIL line that the rule adds across the tracked specs.
- B2 [invariant]: A spec with no escaped pin and no recipe pin, in a repository whose default branch is `main`, gets the same lint result as before this change.
- B3 [goal]: From factory-conductor 1.9.0, a plan field that the conductor does not know is reported with a registry link and an update hint, and an unknown critical field refuses the run.
- B4 [invariant]: A plan with no `critical` key and only known fields gives the same `init` result as before this change.
- T1 [invariant]: No new dependency; stdlib-only Python, offline, as the house style requires. No tool fetches the registry.
- T2 [invariant]: The `contract_check.py` copies stay byte-identical to the reference.
- T3 [boundary]: Every verify command in this plan finishes in under 300 s on the base; `make gate-skill SKILL=factory-conductor` is not a verify command.
- S1 [invariant]: No task in the run edits a file under `.claude/skills/verify-agent-skills/features/`.
- O1 [goal]: The planner and conductor docs describe the new behaviour, and each new BCP 14 keyword sentence has a register row.
- O2 [goal]: After each merge, the run's monitor records the A/B result and the spec survey, so improvements and regressions are both visible.
- U1 [invariant]: Each new line names the file, the field or the skill, and says what to do next.

## Required truths

- RT1 [SPECIFICATION_READY]: `spec_lint.py --survey` lints every tracked spec of a repository and prints each FAIL line with totals, and the run's monitor sees 0 lines across the tracked specs. (parent: OUTCOME; maps_to: B1, O2, T1, U1; reqs: R1; confidence: 0.85; check: {python} spec-first-planning/assets/test_spec_survey.py)
- RT2 [SPECIFICATION_READY]: The version-pin check fails escaped pins and notes recipe pins without failing. (parent: OUTCOME; maps_to: B2, S1, U1; reqs: R2, R3; confidence: 0.8; check: {python} spec-first-planning/assets/test_spec_pin_forms.py)
- RT3 [SPECIFICATION_READY]: The staleness check reads the default branch from `origin/HEAD` first. (parent: OUTCOME; maps_to: B2, T1; reqs: R4; confidence: 0.85; check: {python} spec-first-planning/assets/test_installed_check_ref.py)
- RT4 [SPECIFICATION_READY]: The planner marks gate fields as critical, and the conductor warns on unknown fields and refuses unknown critical ones, both pointing at one field registry. (parent: OUTCOME; maps_to: B3, B4, T1, T2, U1; reqs: R5, R6, R7; confidence: 0.75; check: {python} factory-conductor/assets/test_conductor_fields.py)
- RT5 [SPECIFICATION_READY]: The docs describe the new behaviour, the versions move with every pin, and the new guardrails have A/B rows that move. (parent: OUTCOME; maps_to: O1, O2, S1, T3; reqs: R8, R9, R10; confidence: 0.75; check: {python} scripts/ab-validate.py --self-test)

## Tensions

- TN1 [trade_off]: A recipe pin that fails would force a recipe edit inside the run, but recipes are owner edits. (between: B2, S1; status: resolved; strategy: Partition; decision: D4)
- TN2 [trade_off]: A WARN for every unknown field keeps old plans running, but a gate field that only warns lets an unattended run merge without its gate. (between: B3, B4; status: resolved; strategy: Partition; decision: D7)
- TN3 [resource_tension]: `spec_lint.py`, the planner docs and the BCP 14 register are edited by several tasks. (between: O1, T3; status: resolved; strategy: Partition)

## Solution options

- OPT-A: A survey mode in `spec_lint.py`, two pin-check extensions, a wider default-branch lookup, a `critical` list written by the planner and read by the conductor, one field registry doc with tests on both sides, and docs. (complexity: Medium; reversibility: TWO_WAY; satisfies: RT1, RT2, RT3, RT4, RT5)
- OPT-B: Planner guidance only: describe the replay loop, the escaped pins and unknown fields in prose. (complexity: Low; reversibility: TWO_WAY; satisfies: RT5)
- OPT-C: A versioned plan schema (task-plan/v2) that old conductors refuse as a kind. (complexity: High; reversibility: ONE_WAY; satisfies: RT1, RT2, RT3, RT4, RT5)

Recommended: OPT-A. It is the lowest-complexity option that satisfies every required truth. OPT-B leaves every check to an agent's reading, and OPT-C makes every new field a breaking change for every consumer.

## Iterations

- I1: Drafted from the feedback report, the owner's four answers and the coupling review. Read `spec_lint.py`'s `version_pin_issues` (plain quoted pins under the skill directory only) and `tracked_code_hits`, `installed_check.py`'s `REFS`, conductor `cmd_init` (no check of unknown plan fields), and the task-plan schema (tasks allow extra fields). Replayed the checked rule over the 12 tracked factory specs: 21 FAILs before d7793d8, 0 after. The new pin rules fire only on a requirement that bumps a version past the current one, so the old specs gain no line from them.

## Verification

Verify skill: .claude/skills/verify-agent-skills

## Decisions

- D1: Scope? -> Fixes 1 to 3 of the feedback-fixes report, plus two fixes from the coupling review: the default-branch lookup and unknown plan fields; run unattended with monitoring (source: owner, 2026-12-04: "plan fixes 1-3 as the next run, unattended and monitored for feedback on improvements vs regressions", "add both fixes to this run")
- D2: Fix 1 form? -> `spec_lint.py --survey` plus planner guidance: a requirement that adds or changes a lint rule carries a criterion that compares the survey on the base and the head, and the planner reviews each new line (source: owner, 2026-12-04, "Tool + guidance")
- D3: Fix 2? -> An attended prep commit (d7793d8) adds a `[checked: ...]` hint to the 21 flagged decisions in 9 factory specs; the 4 `spec-hints` recipe expectations that it changes are an owner patch, because the permission check refused the agent's own edit of a recipe; the run's planner docs say to check every claim about code, with or without backticks (source: owner, 2026-12-04, "All 9 factory specs"; recipe route: the permission check) [checked: git grep -n -w -F -e sh-onto-none -- .claude/skills/verify-agent-skills/features/spec-hints.md]
- D4: Recipe pins? -> A non-failing PIN-RECIPE line that names the recipe and asks for an owner edit (source: owner, 2026-12-04, "Non-failing note")
- D5: Monitoring? -> After each merge the conductor runs `make ab-validate` and the spec survey on the run branch and logs both in the feedback log; a WORSE row, an UNPROVEN row or a survey FAIL line that was not there before pauses the run: the conductor removes the re-entry timer and asks the owner (source: owner, 2026-12-04, "Check + pause on regress")
- D6: Default-branch order? -> The target of `refs/remotes/origin/HEAD`, then `origin/main`, `main`, `origin/master`, `master`; today the check reads only `origin/main` and `main` from `REFS` (source: agent) [checked: git grep -n -F -e "REFS = (" -- spec-first-planning/assets/installed_check.py]
- D7: Unknown plan fields? -> A field registry doc that links to GitHub; the conductor WARNs on each unknown field with the link and an update hint, and refuses an unknown field that the plan's `critical` list names (source: owner, 2026-12-04, "Registry + critical list")
- D8: Which fields are critical? -> `verification`, `tasks[].cells`, `tasks[].min_tier` and `tasks[].clauses`, when the plan uses them: each one changes what may merge; a plan that uses none has no `critical` key, so its envelope does not change (source: agent) [checked: git grep -n -w -F -e min_tier -e clauses -e cells -- factory-conductor/assets/conductor.py]
- D9: Where does the conductor's list of known fields live? -> In a constant in `conductor.py`, because an installed conductor cannot read the planner's schema; a test in each skill compares its side with the registry, and the schema's task items already allow extra fields (source: agent) [checked: git grep -n -F -e "\"properties\"" -- spec-first-planning/assets/schemas/task-plan.v1.json]
- D10: Versions? -> spec-first-planning 2.13.0, factory-conductor 1.9.0 (a new behaviour), each with every pin of the old version in its where list; verification-skill-forge does not change (source: agent)
- D11: Budget? -> As the last two runs: max_parallel 2, max_repairs_per_task 2, wall clock 1440 min, no enforced token cap; the owner confirms it in the grant summary (source: agent, assumed from the last run's answer)
- D12: Base branch? -> `factory/replay-pins-work`, cut from `main` at 560418e, with the decision-log commits and the prep commit d7793d8 (source: agent)
- D13: Which copies run this plan? -> The copies installed from `main` on 2026-12-03 (spec-first-planning 2.12.0, verification-skill-forge 1.4.0, factory-conductor 1.8.1), not reinstalled during the run (source: agent, as D9 of the last run)

## Ontology

- TERM PinForm: how a file writes a skill's version (identity: the quoted text; values: quoted | escaped; standard: none)
- VARSET PinForm: quoted, escaped over skillfile, recipe
- TERM PlanField: how factory-conductor knows a field of a task plan (identity: the field path; values: known | unknown | critical; standard: none)
- VARSET PlanField: known, unknown, critical over init
- INV1: A recipe pin never fails the lint on any form (terms: PinForm; kind: completeness; reqs: R3)

## Requirements

- R1: `spec_lint.py --survey [--converged|--unattended] <root>` must lint, in the given mode (light when neither flag is given), every tracked Markdown file of the git repository at `<root>` that has each of the headings `## Requirements`, `## Acceptance criteria`, `## Required truths` and `## Decisions` exactly once, in path order; it must print `SURVEY: <path>: <line>` for each `FAIL:` or `STALE:` line of that file, then `SURVEY_RESULT: <s> spec(s), <f> with findings, <n> line(s)`, exit 0 whatever the lint results are, and exit 2 when `<root>` is not in a git repository. [where: spec-first-planning/assets/spec_lint.py, spec-first-planning/assets/test_spec_survey.py] [feature: spec-hints] [proof: an agent runs spec_lint --survey --unattended on a scratch repository with one passing and one failing spec and sees one SURVEY line for the failing spec's FAIL and SURVEY_RESULT: 2 spec(s), 1 with findings, 1 line(s); then runs it on this repository with SPEC_LINT_SKILL_ROOTS empty and sees 13 spec(s) and 0 line(s)] [parallel-safe]
- R2: `spec_lint.py --unattended` must count as a pin of a bumped skill's current version a quoted string that holds that version with each dot written as `\.` or `\\.` (for example `"2\.12\.0"` or `'2\\.12\\.0'`), as well as the plain quoted version, and fail it as it fails a plain pin. [where: spec-first-planning/assets/spec_lint.py, spec-first-planning/assets/test_spec_pin_forms.py] [feature: spec-hints] [covers: PinForm.quoted x skillfile, PinForm.escaped x skillfile] [proof: an agent lints an unattended spec that bumps a scratch skill whose test file pins the old version as "1\.0\.0", sees the FAIL naming that file, adds it to the where list and sees PASS] [after: R1]
- R3: `spec_lint.py --unattended` must, for a requirement that bumps a skill's version, print `PIN-RECIPE: <file> pins "<old>" for <skill>; recipes are owner edits: ask the owner to update it` for each tracked file under a `.claude/skills/*/features/` directory that holds the current version in either pin form of R2 and contains the skill's directory name, and must not count that line as a FAIL. [where: spec-first-planning/assets/spec_lint.py, spec-first-planning/assets/test_spec_pin_recipes.py] [feature: spec-hints] [covers: PinForm.quoted x recipe, PinForm.escaped x recipe] [proof: an agent lints an unattended spec that bumps a scratch skill while a scratch recipe under .claude/skills/x/features/ pins the old version and names the skill, sees one PIN-RECIPE line and LINT_RESULT: PASS] [after: R2]
- R4: `installed_check.py` must read the default branch as the target of `refs/remotes/origin/HEAD` when it exists, then try `origin/main`, `main`, `origin/master` and `master` in that order, and name the ref it used in each STALE line. [where: spec-first-planning/assets/installed_check.py, spec-first-planning/assets/test_installed_check_ref.py] [feature: spec-hints] [proof: an agent lints a spec in a scratch repository whose only branch is master and sees no installed-check NOTE; then in a clone whose origin/HEAD names trunk, with an older copy in SPEC_LINT_SKILL_ROOTS, sees a STALE line that names origin/trunk] [parallel-safe]
- R5: `spec_to_tasks.py --envelope` must write into the plan payload a `critical` list, sorted, that holds each of `verification`, `tasks[].cells`, `tasks[].min_tier` and `tasks[].clauses` that the plan uses, write no `critical` key when it uses none, and the task-plan schema must allow `critical` as a list of strings. [where: spec-first-planning/assets/spec_to_tasks.py, spec-first-planning/assets/schemas/task-plan.v1.json, spec-first-planning/assets/test_spec_critical.py] [feature: spec-hints] [proof: an agent writes the envelope of a scratch spec with a Verification section and a covers hint and sees a payload critical list of exactly tasks[].cells and verification, then writes one for a spec with neither and sees no critical key] [parallel-safe]
- R6: conductor `init` must, before the tier check, print `WARN: plan field <path> is unknown to factory-conductor <version>; see https://github.com/dhanesh/agent-skills/blob/main/docs/skill-contract/task-plan-fields.md and reinstall factory-conductor from https://github.com/dhanesh/agent-skills` once for each top-level or task field path it does not know, and go on; it must refuse with exit 2, a `FAIL: plan field <path> is critical and unknown to factory-conductor <version>; ...` line with the same link and hint, no run directory and no branch when the plan's `critical` list names that path; and it must refuse a `critical` that is not a list of strings; its tests must read the version from `conductor.py`, not pin it. [where: factory-conductor/assets/conductor.py, factory-conductor/assets/test_conductor_fields.py] [feature: conductor-evidence-gate, conductor-review-brief, reentry-timer] [covers: PlanField.known x init, PlanField.unknown x init, PlanField.critical x init] [proof: an agent runs init on scratch plans: one with only known fields starts as before; one with an extra task field future_hint prints one WARN with the registry link and starts; one that also lists tasks[].future_hint in critical exits 2 with the FAIL line and leaves no run directory] [parallel-safe]
- R7: `docs/skill-contract/task-plan-fields.md` must list each top-level and task field of the task-plan/v1 schema, `critical` included, in one table row with its path, whether it is a gate field, and what a consumer must do with it; a test in spec-first-planning must fail when the schema's fields and the registry's rows differ, and a test in factory-conductor must fail when the conductor's known fields and the registry's rows differ. [where: docs/skill-contract/task-plan-fields.md, spec-first-planning/assets/test_field_registry.py, factory-conductor/assets/test_field_registry.py] [feature: spec-hints, conductor-evidence-gate] [proof: an agent reads the registry and finds a row for each field of a real plan envelope, then adds a fake field to a scratch copy of the schema and sees the planner's registry test fail] [after: R5, R6]
- R8: spec-first-planning `SKILL.md`, `README.md`, `references/spec-format.md` and `references/unattended.md` must describe `--survey` and the replay rule of D2, the escaped pin form, the `PIN-RECIPE:` line, the default-branch order, the `critical` list and the field registry, and must say to give every decision that claims something about code a `[checked: ...]` command, with or without backticks; `SKILL.md` must carry 2.13.0 and every pin of 2.12.0 must move with it. [where: spec-first-planning/SKILL.md, spec-first-planning/README.md, spec-first-planning/references/spec-format.md, spec-first-planning/references/unattended.md, spec-first-planning/assets/spec_to_tasks.py, spec-first-planning/assets/test_spec_to_tasks.py, spec-first-planning/assets/test_gate_plan_call.py, spec-first-planning/assets/test_spec_cells.py, spec-first-planning/assets/test_fixes_docs.py, spec-first-planning/assets/test_spec_ontology_docs.py, spec-first-planning/assets/test_replay_docs.py, docs/rfc2119/2026-09-19-classification.md] [feature: spec-hints] [proof: an agent reads the planner docs, sees each new item and version 2.13.0, and runs make bcp14 and sees PASS] [after: R1, R2, R3, R4, R5, R7]
- R9: factory-conductor `SKILL.md`, `README.md` and `references/run-protocol.md` must describe the unknown-field WARN, the critical refusal and the field registry; `SKILL.md` must carry 1.9.0 and every pin of 1.8.1 must move with it. [where: factory-conductor/SKILL.md, factory-conductor/README.md, factory-conductor/references/run-protocol.md, factory-conductor/assets/conductor.py, factory-conductor/assets/ledger.py, factory-conductor/assets/test_conductor_docs.py, factory-conductor/assets/test_cells_docs.py, factory-conductor/assets/test_fields_docs.py, docs/rfc2119/2026-09-19-classification.md] [feature: conductor-evidence-gate, conductor-review-brief, reentry-timer] [proof: an agent reads the conductor docs, sees the WARN, the refusal and the registry link, sees version 1.9.0, and runs make bcp14 and sees PASS] [after: R6, R7, R8]
- R10: `scripts/ab-validate.py` must add a `SINCE_REPLAY_PINS` constant and rows, each labelled with the skill's directory name, for: the survey (a usage error on the baseline), an escaped pin (PASS on the baseline), a recipe pin (no PIN-RECIPE line on the baseline), a master-only repository (an installed-check NOTE on the baseline), the `critical` list (absent on the baseline) and an unknown critical field (no refusal on the baseline). [where: scripts/ab-validate.py, scripts/test_ab_replay_pins_rows.py] [feature: ab-validate] [proof: an agent runs make ab-validate and sees six IMPROVED rows from this change, 0 UNPROVEN, 0 WORSE and AB_RESULT: PASS] [after: R1, R2, R3, R4, R5, R6]

## Acceptance criteria

- R1: The survey lists each FAIL and STALE line per spec with totals, exits 0, and refuses a root outside git with exit 2, on scratch repositories only. [cmd: {python} spec-first-planning/assets/test_spec_survey.py]
- R1: The existing lint suite still passes. [cmd: {python} spec-first-planning/assets/test_spec_lint.py]
- R2: Escaped pins in both forms fail like plain pins, and listing the file clears them. [cmd: {python} spec-first-planning/assets/test_spec_pin_forms.py]
- R2: The existing pin suite still passes. [cmd: {python} spec-first-planning/assets/test_spec_pins.py]
- R3: A recipe pin prints one PIN-RECIPE line and the lint still passes; a recipe that does not name the skill gives no line. [cmd: {python} spec-first-planning/assets/test_spec_pin_recipes.py]
- R4: origin/HEAD comes first, master is found, and the STALE line names the ref it used. [cmd: {python} spec-first-planning/assets/test_installed_check_ref.py]
- R4: The existing installed-check suite still passes. [cmd: {python} spec-first-planning/assets/test_installed_check.py]
- R5: The envelope payload carries a sorted critical list of the gate fields the plan uses, and no key when it uses none. [cmd: {python} spec-first-planning/assets/test_spec_critical.py]
- R5: The existing compiler suite still passes. [cmd: {python} spec-first-planning/assets/test_spec_to_tasks.py]
- R6: Unknown fields WARN and init goes on; an unknown critical field and a malformed critical list exit 2 with no run directory. [cmd: {python} factory-conductor/assets/test_conductor_fields.py]
- R6: The existing cells suite still passes. [cmd: {python} factory-conductor/assets/test_conductor_cells.py]
- R7: The planner's registry test passes, and fails on a schema field with no row. [cmd: {python} spec-first-planning/assets/test_field_registry.py]
- R7: The conductor's registry test passes, and fails on a known field with no row. [cmd: {python} factory-conductor/assets/test_field_registry.py]
- R8: The planner docs name each new item; SKILL.md says 2.13.0. [cmd: {python} spec-first-planning/assets/test_replay_docs.py]
- R8: The planner's own gate passes. [cmd: make gate-skill SKILL=spec-first-planning]
- R9: The conductor docs name the WARN, the refusal and the registry; the version pins say 1.9.0. [cmd: {python} factory-conductor/assets/test_fields_docs.py]
- R9: The conductor docs suite still passes. [cmd: {python} factory-conductor/assets/test_conductor_docs.py]
- R9: The BCP 14 register check passes. [cmd: make bcp14]
- R10: `SINCE_REPLAY_PINS` and the six rows exist, and each probe gives the head value on the head tree. [cmd: {python} scripts/test_ab_replay_pins_rows.py]
- R10: The A/B self-test passes with the new rows. [cmd: {python} scripts/ab-validate.py --self-test]

## Open questions
