# Spec: pin scope, a passing A/B gate and a repo monitor

## Problem

The replay-and-pins run (PRs #144 and #145, report
`docs/factory/feedback/2026-12-04-replay-and-pins-run.md`) ranked 12 fixes. This run takes the
highest-ranked fixes that touch spec-first-planning and the A/B scripts.

1. The version-pin check skips a stale pin when any requirement's `[where: ...]` list names the
   file. A pin can then stay stale when the requirement that bumps the version does not move
   it, and the lint still passes (fix 1).
2. The `PIN-RECIPE:` note sees only quoted versions, and it needs the skill's directory name in
   the recipe text. A recipe that writes the version in prose, or that sits in the bumped
   skill's own `.claude/skills/<skill>/features/` folder without naming the skill, stays
   silent (fix 2).
3. `make ab-validate` prints `AB_RESULT: FAIL` on `main`. The row "gate-plan --time --cmd times
   commands with no plan" formats the base value and the head value differently, so the row
   can never read HELD* once its change is on both sides. A gate that always fails teaches
   everyone to ignore it (fix 3).
4. The run's monitor was a scratch script. It broke once when edited mid-run, and it counted
   112 held guards against the real 111 because it matched "HELD" in the summary text (fix 4).
5. A full `make ab-validate` takes about 8 minutes, so an executor cannot check its own rows
   inside its time limit (fix 9).
6. `spec_lint.py --survey` prints the same installed-copy STALE line once per spec (fix 12).
7. The planner's outcome eval does not check the behaviour of the last run: the survey, the
   escaped pin, the recipe note and the `critical` list (semantic review of #144).
8. The SKILL.md sentence that asks for a `[checked: ...]` command on every decision about code
   does not say that it applies only under `--unattended` (semantic review of #144, c33).

## Users

- The owner, who approves plans and grants and reads the run's feedback report.
- The planner agent, which writes specs and bumps versions.
- The conductor agent, which monitors a run after each merge.
- An executor, which checks its own A/B rows before it reports DONE.

## Goals

- A version bump fails when a stale pin is listed only in another requirement's where list.
- A recipe that holds the current version in prose, or that sits in the bumped skill's own
  features folder, gets a `PIN-RECIPE:` note.
- `make ab-validate` can print `AB_RESULT: PASS` on `main`.
- One repo command records the A/B and survey state at the start of a run and reports only new
  WORSE rows, UNPROVEN rows and survey lines after each merge.
- An executor can run the A/B rows of one skill in under 300 s.

## Non-goals

- Editing recipes under `.claude/skills/*/features/`: the owner edits them. Line 403 of
  `conductor-evidence-gate.md` says "1.8.1", an older version than the current 1.9.0. Fix 2
  matches only the current version, so it does not see that line (D4).
- The factory-conductor fixes (8, 10, 11), the verification-skill-forge fixes (6) and the
  register helper (7). They go to the next run (D1).
- Moving the replay guidance out of the planner's SKILL.md, and the run-in rule of the
  conductor's SKILL.md. No command can prove a prose move, so these stay attended work.
- The first-run model benchmark. It waits for the owner's spend cap.

## Constraints

- B1 [invariant]: A spec that bumps no version gets the same lint result as before this change.
- B2 [goal]: A version bump fails when a file under the bumped skill holds the current version as a pin and the bumping requirement's where list does not name it.
- B3 [goal]: `make ab-validate` prints `AB_RESULT: PASS` on a tree with no real regression.
- B4 [invariant]: A real regression of the gate-plan row still reads WORSE after the format fix.
- T1 [invariant]: No new dependency; stdlib-only Python, offline, as the house style requires.
- T2 [boundary]: Every verify command in this plan finishes in under 300 s on the base; a full `make ab-validate` is not a verify command.
- T3 [invariant]: The `contract_check.py` copies stay byte-identical to the reference.
- S1 [invariant]: No task in the run edits a file under `.claude/skills/*/features/`.
- O1 [goal]: The monitor reports only rows and lines that are new since the run started, and it reads the counts from ab-validate's summary line.
- O2 [goal]: The planner docs and the repo guide describe the new behaviour, and each new BCP 14 keyword sentence has a register row.
- U1 [invariant]: Each new output line names the file, the row or the skill, and says what to do next.

## Required truths

- RT1 [SPECIFICATION_READY]: The pin check skips a file only for the requirement that lists it, and the recipe note sees prose versions and own-folder recipes. (parent: OUTCOME; maps_to: B1, B2, S1, U1; reqs: R2, R3; confidence: 0.8; check: {python} spec-first-planning/assets/test_spec_pin_scope.py)
- RT2 [SPECIFICATION_READY]: The gate-plan row reads HELD* when nothing changed and WORSE on a real regression. (parent: OUTCOME; maps_to: B3, B4; reqs: R1; confidence: 0.8; check: {python} scripts/test_ab_gate_plan_row.py)
- RT3 [SPECIFICATION_READY]: The monitor and the per-skill subset work from saved output and selected checks, inside the verify time limit. (parent: OUTCOME; maps_to: O1, T1, T2, U1; reqs: R5, R6; confidence: 0.7; check: {python} scripts/test_ab_monitor.py)
- RT4 [SPECIFICATION_READY]: The survey prints each STALE line once, and the planner eval checks the new behaviour with negative fixtures. (parent: OUTCOME; maps_to: B1, T1; reqs: R4, R7; confidence: 0.8; check: {python} spec-first-planning/eval/run_eval.py)
- RT5 [SPECIFICATION_READY]: The docs describe the new behaviour, the version moves with every pin, and the new guardrails have A/B rows that move. (parent: OUTCOME; maps_to: O2, S1, T2, T3, B3; reqs: R8, R9; confidence: 0.75; check: {python} scripts/ab-validate.py --self-test)

## Tensions

- TN1 [trade_off]: A per-requirement skip catches more stale pins, but it can fail specs that passed before. (between: B1, B2; status: resolved; strategy: Partition; decision: D3)
- TN2 [trade_off]: A format fix that makes the row pass could also hide a real regression. (between: B3, B4; status: resolved; strategy: Partition; decision: D5)
- TN3 [resource_tension]: `spec_lint.py`, `scripts/ab-validate.py`, the Makefile and `CLAUDE.md` are each edited by several tasks. (between: O2, T2; status: resolved; strategy: Partition)

## Solution options

- OPT-A: Narrow the pin skip, widen the recipe note, fix the row format with one shared formatter, add `scripts/ab_monitor.py` with Makefile targets, add `--only <skill>` to ab-validate, dedupe the survey's STALE lines, extend the planner eval, and update the docs. (complexity: Medium; reversibility: TWO_WAY; satisfies: RT1, RT2, RT3, RT4, RT5)
- OPT-B: Docs only: tell planners to list pins in the bumping requirement, and tell the conductor which ab-validate lines to read. (complexity: Low; reversibility: TWO_WAY; satisfies: RT5)
- OPT-C: Rewrite ab-validate to emit JSON and build the monitor and subset on it. (complexity: High; reversibility: TWO_WAY; satisfies: RT1, RT2, RT3, RT4, RT5)

Recommended: OPT-A. It is the lowest-complexity option that satisfies every required truth. OPT-B leaves both gaps to an agent's reading, and OPT-C changes a 13,000-line script that every run depends on.

## Iterations

- I1: Drafted from the ranked fixes, a Jev scope call (11 of 12 items at Noul 0.70 or higher; the bundled semantic follow-ups at 0.47) and the advisor's cut (one bumped skill, at most 12 tasks). Probed fix 1 with a patched `spec_lint.py` over the 13 tracked specs: 0 new lines in light and `--unattended` mode, because every merged spec bumps to a version that is already current. Read the gate-plan row: the base value is "exit 2, usage error" or "exit N, RESULT", and the head value adds ", N TIME", so the two strings differ even when nothing changed.
- I2: After the advisor's review: copied the skill with the patched lint to a scratch folder; its tests and eval give the same results as unpatched (81/81; three tests fail in a copied tree either way), and three tests assert the FAIL wording, so R2 keeps it. Timed each ab-validate check function at 4ca6db9: the full set takes 512 s, and the 11 functions that emit spec-first-planning rows take 30 s, so R6's 300 s bound holds per skill. A check function can emit rows for several skills, so the R6 map is many-to-many. Added R6's subset marker, the `--report-dir` refusal and the map check of a full run, R5's `--only` refusal, the version-read rule for new tests (R2, R3, R4, R7) and AC15.

## Verification

Verify skill: .claude/skills/verify-agent-skills

## Decisions

- D1: Scope? -> Fixes 3, 1, 2, 12, 4 and 9 of the replay-and-pins report, the planner eval checks, and the c33 scope sentence; one bumped skill (spec-first-planning). The factory-conductor fixes (8, 10, 11), fix 6 and fix 7 go to the next run (source: agent, from the Jev scope call and the advisor's cut; the owner confirms it in the grant summary)
- D2: Monitoring? -> As D5 of the last run: after each merge the conductor runs the A/B gate and the spec survey on the run branch and logs both; a new WORSE row, a new UNPROVEN row or a new survey line pauses the run. This run keeps the scratch monitor, fixed to read the summary line, and does not switch to `make ab-monitor` mid-run (source: owner, 2026-12-04, "Check + pause on regress"; advisor, 2026-12-04)
- D3: Replay rule for fix 1? -> None needed: a patched lint over the 13 tracked specs gives 0 new lines, because the rule only fires for a bump past the current version (source: agent, probe of 2026-12-04) [checked: git grep -n -F -e "def _bumped_skills" -- spec-first-planning/assets/spec_lint.py]
- D4: Recipe line 403? -> Not covered by this run: it says 1.8.1, and fix 2 matches only the current version; R3's tests use a synthetic recipe; the owner patch for line 403 stays open (source: agent, advisor, 2026-12-04) [checked: git grep -n -F -e "carries version 1.8.1" -- .claude/skills/verify-agent-skills/features/conductor-evidence-gate.md]
- D5: Fix 3 form? -> Both arms of the gate-plan row print their value through one formatter, and a test proves that a planted regression still reads WORSE (source: agent, advisor, 2026-12-04) [checked: git grep -n -F -e "gate-plan --time --cmd times commands with no plan" -- scripts/ab-validate.py]
- D6: Monitor form? -> `scripts/ab_monitor.py` with `record <state file>` and `check <state file>`, reading ab-validate's output from `--ab-output <file>` or from a fresh run, and the survey from a fresh run or `--survey-output <file>`; Makefile targets `ab-monitor-record` and `ab-monitor` (source: agent) [checked: git grep -n -E -e "^ab-monitor(-record)?:" -- Makefile]
- D7: Subset form? -> `scripts/ab-validate.py --only <skill>` runs only the check functions that emit rows labelled with that skill, as a constant in the script maps them, and a test fails when a check function's source holds a row label literal that its map entry lacks (source: agent)
- D8: Versions? -> spec-first-planning 2.14.0 (a new behaviour), with every pin of 2.13.0 in its where list; the scripts carry no version (source: agent)
- D9: Budget? -> As the last run: max_parallel 2, max_repairs_per_task 2, wall clock 1440 min, no enforced token cap; the owner confirms it in the grant summary (source: agent, assumed from the last run's answer)
- D10: Base branch? -> `factory/pins-and-monitor-work`, cut from `main` at 4ca6db9, with this spec and the decision-log commits (source: agent)
- D11: Which copies run this plan? -> The copies installed from `main` on 2026-12-04 (spec-first-planning 2.13.0, factory-conductor 1.9.0), not reinstalled during the run (source: agent)

## Ontology

- TERM PinForm: how a file writes a skill's version (identity: the version text; values: quoted | escaped | prose; standard: none)
- VARSET PinForm: quoted, escaped, prose over skillfile, recipe
- NA PinForm.prose x skillfile: a skill file that names its version in prose is documentation, and the bump requirement already lists the docs it rewrites
- INV1: A recipe pin never fails the lint on any form (terms: PinForm; kind: completeness; reqs: R3)

## Requirements

- R1: The A/B row "gate-plan --time --cmd times commands with no plan" in `scripts/ab-validate.py` must print the base value and the head value through one formatter, so that the row reads HELD* when both trees behave the same, and it must still read WORSE when the head's gate-plan stops printing a TIME line for the command that exits within the 1 s cap. [where: scripts/ab-validate.py, scripts/test_ab_gate_plan_row.py] [feature: ab-validate] [proof: an agent runs the row's probe and classify step from the test on the base tree twice and sees HELD*, then plants a head copy of gate-plan that drops the TIME line of the command that exits within the cap and sees WORSE] [parallel-safe]
- R2: `spec_lint.py --unattended` must, for each requirement that bumps a skill's version, skip a file under the skill's directory that pins the current version only when that requirement's own `[where: ...]` list names the file, and fail it when only another requirement's where list names it, with the same FAIL wording as today ("add each to R<n>'s where list"). New tests read the skill's version from its `SKILL.md` and pin no version string. [where: spec-first-planning/assets/spec_lint.py, spec-first-planning/assets/test_spec_pin_scope.py] [feature: spec-hints] [covers: PinForm.quoted x skillfile, PinForm.escaped x skillfile] [proof: an agent lints an unattended spec in a scratch repository where R1 bumps a scratch skill and R2's where list names the skill's pinned test file, sees a FAIL naming R1 and that file, moves the file into R1's where list and sees LINT_RESULT: PASS] [parallel-safe]
- R3: `spec_lint.py --unattended` must print the `PIN-RECIPE:` line of a bumped skill for a tracked recipe that holds the current version written as a plain dotted version with no digit or dot on either side, as well as in the quoted and escaped forms, and for a recipe under `.claude/skills/<skill>/features/` whose `<skill>` is the bumped skill's directory name even when its text does not name the skill; it must not count either line as a FAIL. New tests read the skill's version from its `SKILL.md` and pin no version string. [where: spec-first-planning/assets/spec_lint.py, spec-first-planning/assets/test_spec_pin_prose.py] [feature: spec-hints] [covers: PinForm.quoted x recipe, PinForm.escaped x recipe, PinForm.prose x recipe] [proof: an agent lints an unattended spec that bumps a scratch skill from 1.0.0 while one scratch recipe says "carries version 1.0.0" and names the skill, and another sits in .claude/skills/<skill>/features/ without naming it, sees two PIN-RECIPE lines and LINT_RESULT: PASS, and sees no line for a recipe that says 11.0.0] [after: R2]
- R4: `spec_lint.py --survey` must print each distinct `STALE:` line once, as `SURVEY: <path of the first spec that printed it>: <line>`, and count it once in `SURVEY_RESULT`, while it still prints every `FAIL:` line of every spec. New tests read the skill's version from its `SKILL.md` and pin no version string. [where: spec-first-planning/assets/spec_lint.py, spec-first-planning/assets/test_spec_survey.py] [feature: spec-hints] [proof: an agent runs the survey on a scratch repository with two specs and an older installed copy in SPEC_LINT_SKILL_ROOTS and sees one SURVEY STALE line and `SURVEY_RESULT: 2 spec(s), 1 with findings, 1 line(s)`, then adds a FAIL to the second spec and sees its line too] [after: R3]
- R5: `scripts/ab_monitor.py record <state>` must save the WORSE and UNPROVEN row names of an ab-validate output, the five counts of its summary line and the survey's lines; `check <state>` must print `MONITOR: new <WORSE|UNPROVEN> <row name>` and `MONITOR: new survey <line>` for each one not in the saved state, then `MONITOR_RESULT: <n> new (<counts from the summary line>)`, and exit 3 when n is above 0, 0 when it is 0 and 2 on a usage error, an output with no summary line, or an output from an `--only` run; each row is keyed by its section label and its row name; both must take `--ab-output <file>` and `--survey-output <file>` in place of a fresh run, and the Makefile must have `ab-monitor-record` and `ab-monitor` targets that `CLAUDE.md` describes. [where: scripts/ab_monitor.py, scripts/test_ab_monitor.py, Makefile, CLAUDE.md] [feature: ab-validate] [proof: an agent records a state from a saved ab-validate output whose summary says 111 guards held and whose note text says HELD, checks a second output with one new WORSE row and sees one MONITOR line, MONITOR_RESULT: 1 new with 111 held and exit 3, then checks the first output again and sees 0 new and exit 0] [after: R1]
- R6: `scripts/ab-validate.py --only <skill>` must run only the check functions that a constant in the script maps to that skill, print only rows labelled with that skill or with a bracketed qualifier after it, and end with its usual summary line, then `AB_SUBSET: <skill> (not the full gate)`, then its `AB_RESULT:` line; it must exit 2 with a usage line, before any SKIP path, for a skill that no check function emits, and exit 2 when `--only` is given with `--report-dir`; a test must fail when a check function's source holds a `row(` label literal that its map entry lacks; a full run must print `MAP: <check function> emits <label>, which its map entry lacks; add it to the map` for each row label that the function's map entry lacks, and end with `AB_RESULT: FAIL`; and `CLAUDE.md` must describe `--only`. [where: scripts/ab-validate.py, scripts/test_ab_only.py, Makefile, CLAUDE.md] [feature: ab-validate] [proof: an agent runs scripts/ab-validate.py --only spec-first-planning, sees only spec-first-planning rows and an AB_RESULT line, times it under 300 s, and runs --only no-such-skill and sees exit 2] [after: R5]
- R7: `spec-first-planning/eval/run_eval.py` must add checks, each with a negative fixture, for the survey's totals, an escaped pin that fails, a recipe pin that gives a `PIN-RECIPE:` line without failing, the envelope's `critical` list, the bumping-requirement pin rule of R2 and the prose recipe pin of R3, and still end with `EVAL_RESULT: PASS`. New tests read the skill's version from its `SKILL.md` and pin no version string. [where: spec-first-planning/eval/run_eval.py] [feature: spec-hints] [proof: an agent runs the eval and sees EVAL_RESULT: PASS with more checks than the 81 of 2.13.0, then breaks the escaped-pin regex in a scratch copy of the skill and sees the eval fail] [after: R4]
- R8: spec-first-planning `SKILL.md`, `README.md` and `references/spec-format.md` must describe the bumping-requirement pin rule, the prose and own-folder recipe notes and the single STALE survey line; the `SKILL.md` sentence that asks for a `[checked: <argv>]` command on every decision that claims something about code must say that it applies under `--unattended`; `SKILL.md` must carry 2.14.0 and every pin of 2.13.0 must move with it. [where: spec-first-planning/SKILL.md, spec-first-planning/README.md, spec-first-planning/references/spec-format.md, spec-first-planning/assets/spec_to_tasks.py, spec-first-planning/assets/test_spec_to_tasks.py, spec-first-planning/assets/test_gate_plan_call.py, spec-first-planning/assets/test_spec_cells.py, spec-first-planning/assets/test_fixes_docs.py, spec-first-planning/assets/test_spec_ontology_docs.py, spec-first-planning/assets/test_replay_docs.py, spec-first-planning/assets/test_pins_docs.py, docs/rfc2119/2026-09-19-classification.md] [feature: spec-hints] [proof: an agent reads the planner docs, sees each new item, the --unattended scope of the checked sentence and version 2.14.0, and runs make bcp14 and sees PASS] [after: R2, R3, R4, R7]
- R9: `scripts/ab-validate.py` must add a `SINCE_PINS_MONITOR` constant and rows, each labelled with the skill's directory name, for: a stale pin listed only in another requirement's where list (PASS on the baseline), a prose recipe pin (no PIN-RECIPE line on the baseline), an own-folder recipe (no PIN-RECIPE line on the baseline), the single survey STALE line (repeated on the baseline), `ab_monitor.py` (absent on the baseline; label `scripts (ab-monitor)`) and `--only` (no subset on the baseline; label `scripts (ab-validate --only)`); and a full `make ab-validate` on the merged run branch must print `AB_RESULT: PASS`. [where: scripts/ab-validate.py, scripts/test_ab_pins_monitor_rows.py] [feature: ab-validate] [proof: an agent runs make ab-validate on the merged run branch and sees six IMPROVED rows from this change, the gate-plan row as HELD*, 0 UNPROVEN, 0 WORSE and AB_RESULT: PASS] [after: R1, R2, R3, R4, R5, R6]

## Acceptance criteria

- AC1 (R1): The gate-plan row test passes: HELD* on equal trees and WORSE on the planted regression. [cmd: {python} scripts/test_ab_gate_plan_row.py]
- AC2 (R1): The ab-validate self-test still passes. [cmd: {python} scripts/ab-validate.py --self-test]
- AC3 (R2): The pin-scope test passes. [cmd: {python} spec-first-planning/assets/test_spec_pin_scope.py]
- AC4 (R2): The existing pin-form tests still pass. [cmd: {python} spec-first-planning/assets/test_spec_pin_forms.py]
- AC5 (R3): The prose and own-folder recipe test passes. [cmd: {python} spec-first-planning/assets/test_spec_pin_prose.py]
- AC6 (R3): The existing recipe-pin tests still pass. [cmd: {python} spec-first-planning/assets/test_spec_pin_recipes.py]
- AC7 (R4): The survey tests pass, the single STALE line included. [cmd: {python} spec-first-planning/assets/test_spec_survey.py]
- AC8 (R5): The monitor tests pass. [cmd: {python} scripts/test_ab_monitor.py]
- AC9 (R6): The subset tests pass, the map check included. [cmd: {python} scripts/test_ab_only.py]
- AC10 (R7): The planner eval passes. [cmd: {python} spec-first-planning/eval/run_eval.py]
- AC11 (R8): The planner docs tests pass. [cmd: {python} spec-first-planning/assets/test_pins_docs.py]
- AC12 (R8): The BCP 14 register check passes. [cmd: make bcp14]
- AC13 (R9): The new A/B row tests pass. [cmd: {python} scripts/test_ab_pins_monitor_rows.py]
- AC14 (R9): The ab-validate self-test passes with the new rows. [cmd: {python} scripts/ab-validate.py --self-test]
- AC15 (R9): The subset map test passes with the new check functions. [cmd: {python} scripts/test_ab_only.py]

## Open questions
