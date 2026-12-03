# Spec: a pre-run gate-plan check in verification-skill-forge

## Problem

Two factory runs on 2026-12-02 lost work to defects that were visible in the plan before
the run started:

- Run 1 (`run-20261202T114127Z-06b43a`) stopped because the verify skill's feature map
  anchored `postmortem-ontology` to `spec-first-planning/assets/spec_lint.py`. The
  evidence gate adds every feature whose anchor a task's diff touches, so T1 had to prove a
  feature that a later task built. No commit could pass.
- Run 2 (`run-20261202T124955Z-ff3097`) parked T16 because its verify step, `make gate`,
  cannot finish inside factory-conductor's fixed 600 s per-command cap. No commit could pass.

Nothing checks a task-plan envelope against the feature map or the cap before
factory-conductor starts. A replay of run 1's plan against the map before commit `f7b99b7`,
with the conductor's own anchor rule, names T1 and `postmortem-ontology` (and T2, T3, T4,
T12). The same replay of run 2's plan against the fixed map finds nothing.

## Users

- The owner, who approves a plan and a grant and wants the run not to die on a plan defect.
- The planner agent in spec-first-planning's unattended mode, which writes the plan and the
  grant summary.
- factory-conductor, which runs the plan; it does not change in this work.

## Goals

- Before a run, a planner can see which tasks will have to prove a feature they do not
  declare, and which declared features have no map entry.
- With the owner's opt-in, a planner can see which verify commands cannot finish inside the
  conductor's cap.
- The unattended planner is told to run the check before it shows the grant summary.

## Non-goals

- Blocking a run: `write_grant.py` and `conductor.py` do not change, and a gate-plan PASS
  approves nothing.
- Predicting files that a task changes outside its `where` list, or anchors that a task
  adds at its own head.
- Reading past run durations: past runs record no per-command duration.
- Changing the task-plan envelope schema.

## Constraints

- B1 [goal]: A plan whose task must prove a mapped feature that it does not declare is
  reported before the run, as run 1's plan would have been.
- B2 [invariant]: gate-plan only reports. It writes no file in the working tree, changes no
  run state and approves nothing.
- B3 [goal]: When the owner opts in, a verify command that cannot finish inside the cap is
  reported before the run, as run 2's T16 would have been.
- T1 [invariant]: No new dependency; stdlib-only Python, as the house style requires.
- T2 [invariant]: gate-plan parses and matches anchors exactly as factory-conductor's
  `feature_map_at` and `touched_features` do, on the same map and paths.
- T3 [boundary]: Without `--time`, gate-plan runs no plan command and finishes in under 10 s
  on a 20-task plan.
- T4 [invariant]: `conductor.py`, `write_grant.py` and `assets/schemas/task-plan.v1.json`
  do not change.
- S1 [invariant]: `--time` runs commands only in a temporary clean checkout that it removes
  afterwards, never in the working tree, and it refuses a plan that carries intake items or
  ideas.
- S2 [boundary]: `--time` stops each command at the cap: 600 s by default, the same value as
  factory-conductor's `VERIFY_TIMEOUT`.
- O1 [invariant]: Every verify command in this plan finishes in under 120 s on the base
  (measured on 2026-12-03: the slowest, `make gate-skill SKILL=verification-skill-forge`,
  took 33 s).
- O2 [goal]: The unattended planner runs gate-plan before the grant summary, and the skill
  graph shows that call.
- U1 [invariant]: Each finding line names the task, the feature or the command, and what to
  do next.

## Required truths

- RT1 [SPECIFICATION_READY]: gate-plan predicts the same touched features as the conductor for a task's `where` paths, and reports unmapped and undeclared features. (parent: OUTCOME; maps_to: B1, B2, T1, T2, T3, T4, U1; reqs: R1, R2; confidence: 0.85; check: {python} verification-skill-forge/assets/test_gate_plan.py)
- RT2 [SPECIFICATION_READY]: Run 1's plan, replayed against the map before the run 2 prep, gives a FAIL that names T1 and postmortem-ontology, and the fixed plan passes. (parent: RT1; maps_to: B1; reqs: R3; confidence: 0.9; check: {python} verification-skill-forge/eval/run_eval.py)
- RT3 [SPECIFICATION_READY]: The opt-in timing pass catches a command over the cap in a clean checkout, leaves the working tree unchanged, and refuses intake and idea plans. (parent: OUTCOME; maps_to: B3, S1, S2, O1; reqs: R4; confidence: 0.8; check: {python} verification-skill-forge/assets/test_gate_plan_time.py)
- RT4 [SPECIFICATION_READY]: The forge docs describe gate-plan and its limits, and spec-first-planning's unattended mode calls it before the grant summary. (parent: OUTCOME; maps_to: O2, U1; reqs: R5, R6; confidence: 0.8; check: {python} spec-first-planning/assets/test_gate_plan_call.py)
- RT5 [SPECIFICATION_READY]: The new guardrail has A/B rows that move from the baseline to the head. (parent: RT2; maps_to: B1, B3; reqs: R7; confidence: 0.75; check: {python} scripts/ab-validate.py --self-test)

## Tensions

- TN1 [trade_off]: Timing needs the plan's commands to run, but a human approves those commands before they run. (between: B3, S1; status: resolved; strategy: Partition; decision: D2)
- TN2 [hidden_dependency]: gate-plan copies the conductor's anchor rule, and the two skills install apart, so the copies can drift. (between: T2, T4; status: resolved; strategy: Transform; decision: D15)
- TN3 [resource_tension]: Several tasks edit `forge.py`, `gate_plan.py` and the BCP 14 register; parallel edits conflict at merge. (between: T1, O1; status: resolved; strategy: Partition)
- TN4 [trade_off]: Declaring `consumes task-plan/v1` would follow the contract's reader rules, but spec-first-planning's discover step would then list forge as a handoff target for every plan. (between: B2, O2; status: accepted; strategy: Accept; decision: D3)

## Solution options

- OPT-A: A `gate_plan.py` module in verification-skill-forge, run as `forge.py gate-plan`, with static feature checks by default and opt-in `--time`; spec-first-planning's unattended mode calls it before the grant summary. (complexity: Medium; reversibility: TWO_WAY; satisfies: RT1, RT2, RT3, RT4, RT5)
- OPT-B: A `conductor init --dry-run` that runs both checks inside factory-conductor. (complexity: Medium; reversibility: TWO_WAY; satisfies: RT1, RT2, RT3)
- OPT-C: A spec_lint rule that reads the feature map at spec time. (complexity: Medium; reversibility: TWO_WAY; satisfies: RT1, RT2)

Recommended: OPT-A — it is the only option that satisfies every required truth and keeps T4; OPT-B changes conductor.py, and OPT-C cannot time commands and couples the spec linter to one verify skill.

## Iterations

- I1: Drafted from the two run failures; replayed both run plans with a prototype of the anchor rule to confirm the run 1 claim; timed every candidate verify command on the base (O1); Jev chose opt-in timing (0.97) and was uncertain on contract adoption (0.64) and the base branch (0.5), so both go to the owner (D3, D4).
- I2: Applied the advisor's review: R3 and R7 gained checks that fail before the work; R6 runs --time on plain plans and lists every version pin; R1 tests all three plan kinds and the envelope's type and digests; R3 builds its fixtures at run time; R4 clones instead of adding a worktree, kills the process group and keeps the C6 rule; R2 names its parity cases.

## Verification

Verify skill: .claude/skills/verify-agent-skills

## Decisions

- D1: Scope? -> A `forge.py gate-plan` dry-run for verification-skill-forge that checks a task-plan envelope against the verify skill's feature map and, on opt-in, against the conductor's per-command cap; spec it and run it unattended (source: owner, 2026-12-03: "spec item 1", "do unattended")
- D2: How does timing work in v1? -> Static checks by default; `--time` runs each distinct verify command once in a temporary clean checkout, refuses intake and idea plans, FAILs only on a real timeout and WARNs at 80% of the cap or more; it is a lower bound, because the task's own code does not exist yet (source: Jev, choice opt_in_flag at 0.97, 2026-12-03)
- D3: Does verification-skill-forge declare `consumes task-plan/v1`? -> No. gate-plan reads the envelope as data, checks the fields it needs and stops with exit 2 when they are missing; it is not a handoff target (source: advisor at the owner's request, 2026-12-03, after Jev gave 0.64; the contract binds only skills that adopt it, and gate-plan meets the receiver duties itself: predicateType, subject digests and the C6 command rule)
- D4: Base branch? -> `factory/gate-plan-work`, cut from `factory/ontology-step-work`, so the decision log and the recent feature files are present; its PR goes to main after #137 merges (source: owner, 2026-12-03)
- D5: May the work add a dependency? -> No. Stdlib-only Python and git (source: CLAUDE.md house style; owner decision sweep, 2026-11-04)
- D6: May it change a public interface, schema or data format? -> Only by addition: a new forge subcommand and new forge flags; the task-plan schema, conductor.py and write_grant.py do not change (source: proposed; owner confirms on the grant summary)
- D7: May it add a service or scheduled job? -> No (source: owner decision sweep, 2026-11-04)
- D8: Expiry and budget? -> 3 days; max_parallel 2; max_repairs_per_task 2; max_dispatches derived by the conductor; wall clock 1440 minutes (source: owner answer for run 2, 2026-12-02, proposed again; owner confirms on the grant summary)
- D9: Enforce a token cap? -> No. Tokens are recorded; the dispatch cap is the cost bound (source: owner answer for run 5, 2026-11-07, proposed again)
- D10: Re-entry if the session dies? -> Yes, headless claude by absolute path, every 10 minutes, stall 30, at most 5 re-entries, no permission-bypass flag (source: owner answer for run 2, 2026-12-02, proposed again)
- D11: May the run consult a System One model? -> Yes, Jev, for naming, classification and test-case selection, with requirement text, file names and commands only (source: owner, 2026-12-02: "use advisor and jev for decisioning")
- D12: Which branches does the grant cover? -> factory/* (source: owner decision sweep, 2026-11-04)
- D13: How are the A/B rows proven? -> The rows are added in the run and checked by `ab-validate.py --self-test` and the forge eval; the `ab-validate` verifier drives the full `make ab-validate`, which is too slow for a verify step; `make ab-report` runs attended after the run (source: advisor, 2026-12-03) [checked: git grep -n -w -F -e ab-validate -- .github/workflows/skill-gates.yml]
- D14: Does gate-plan block anything? -> No. spec-first-planning's unattended mode runs it and fixes every FAIL before it shows the grant summary; no tool refuses a plan on its result in v1 (source: advisor, 2026-12-03)
- D15: How is drift from the conductor's anchor rule caught? -> A parity test runs both on shared fixtures when `factory-conductor/assets/conductor.py` is in the same repository, and skips with a reason when it is not (source: advisor, 2026-12-03)
- D16: Which feature proves gate-plan? -> A new `gate-plan` feature, added before the run, anchored only to `verification-skill-forge/assets/gate_plan.py`, with its recipe staged by requirement; a task that edits `forge.py` also proves `forge-feature-map`, and a task that changes the root README also proves `skill-catalog` and `factory-status-gate` (source: advisor, 2026-12-03) [checked: git grep -n -w -F -e gate-plan -e forge.py -- .claude/skills/verify-agent-skills/scripts/drive.py]

## Ontology

- TERM PlanKind: where a task plan came from, which decides whether gate-plan may run its commands (identity: n/a; values: plain | intake | idea; standard: none)
- VARSET PlanKind: plain, intake, idea over static, timed
- INV1: gate-plan --time runs no command of an intake or idea plan, and the static checks run on every plan kind (terms: PlanKind; kind: completeness; reqs: R1, R4)

## Requirements

- R1: `forge.py gate-plan <plan> [--root <dir>] [--base <ref>]` must read a task-plan envelope, exit 2 unless its `predicateType` is task-plan/v1 and every subject digest still matches its file, read the verify skill named in its `verification.skill` from the commit `--base` (default `HEAD`), and print `FAIL: <task> declares <feature>, which has no feature file` for each declared feature with no map entry, `FAIL: <task> will have to prove <feature> (its where touches <anchor>); declare it or narrow where` for each feature that the task's `where` paths derive and the task does not declare, `WARN: <task> has no where; touched features cannot be predicted` for a task with no `where`, and a last line `GATE_PLAN: PASS (<n> findings)` or `GATE_PLAN: FAIL (<n> findings)`, exiting 0 on PASS, 1 on FAIL and 2 on unreadable input. [where: verification-skill-forge/assets/gate_plan.py, verification-skill-forge/assets/forge.py, verification-skill-forge/assets/test_gate_plan.py] [covers: PlanKind.plain x static, PlanKind.intake x static, PlanKind.idea x static] [feature: gate-plan, forge-feature-map] [proof: an agent runs forge.py gate-plan on a scratch repo whose plan has a task with an undeclared derived feature and sees a FAIL line naming the task and the feature, then declares it and sees GATE_PLAN: PASS] [parallel-safe]
- R2: A parity test must run gate-plan's anchor parsing and matching and factory-conductor's `feature_map_at` and `touched_features` on the same fixture map and paths, including a `path:symbol` anchor, a backticked anchor, a trailing slash, a directory anchor, a verify skill nested under an app directory and a feature id that differs from its file name, and must fail when they differ, and must skip with a reason when `factory-conductor/assets/conductor.py` is not in the repository. [where: verification-skill-forge/assets/test_gate_plan_parity.py] [feature: gate-plan] [proof: an agent runs the parity test and sees it pass, then changes one anchor rule in a scratch copy of gate_plan.py and sees it fail] [after: R1]
- R3: The verification-skill-forge eval must build its gate-plan fixtures at run time in a scratch git repository, read no history of this repository and commit no digest, and must grade gate-plan with a trimmed run 1 plan replayed against the map before `f7b99b7`, which must FAIL naming T1 and postmortem-ontology, the same plan against the fixed map, which must PASS, a declared feature with no file, which must FAIL, a timeout fixture with `--time --cap 1`, which must FAIL, and an intake plan with `--time`, which must exit 2. [where: verification-skill-forge/eval/run_eval.py, verification-skill-forge/assets/test_gate_plan_eval.py] [feature: gate-plan] [proof: an agent runs the eval and sees one CHECK line per gate-plan fixture and EVAL_RESULT: PASS] [after: R4]
- R4: `forge.py gate-plan --time [--cap <s>]` must run each distinct verify command once in a temporary clone of `--base` outside the repository (not `git worktree add`) that it removes afterwards, must stop each command's whole process group at the cap, must not run a command that names an absolute path or an interpreter path (skill-contract C6) and must report it as a FAIL instead, with `{python}` replaced by the running interpreter, must print `TIME: <task> <seconds>s <command>` per command, `FAIL: <task> <command> did not finish inside <cap> s` on a timeout, `WARN: <task> <command> took <s> s, over 80% of the <cap> s cap` at 80% or more, `WARN: <task> <command> not timed: it uses a {skill_dir} placeholder` for such a command, must exit 2 for a plan that carries intake items or ideas (an intake plan and an idea plan each tested), and must leave the working tree unchanged; the default cap must equal factory-conductor's `VERIFY_TIMEOUT`, checked when conductor.py is in the repository. [where: verification-skill-forge/assets/gate_plan.py, verification-skill-forge/assets/forge.py, verification-skill-forge/assets/test_gate_plan_time.py] [covers: PlanKind.plain x timed, PlanKind.intake x timed, PlanKind.idea x timed] [feature: gate-plan, forge-feature-map] [proof: an agent runs gate-plan --time --cap 1 on a scratch plan whose verify command sleeps 3 s and sees a FAIL naming the command, sees git status unchanged, and sees exit 2 for an intake plan] [after: R1]
- R5: verification-skill-forge SKILL.md, README.md and a new `references/gate-plan.md` must document gate-plan, its findings, `--time`, `--cap`, its limits (where is a prediction; head anchors are invisible; timing is a lower bound) and that it approves nothing, SKILL.md must carry version 1.2.0, and every new BCP 14 keyword sentence must have a register row. [where: verification-skill-forge/SKILL.md, verification-skill-forge/README.md, verification-skill-forge/references/gate-plan.md, verification-skill-forge/assets/test_gate_plan_docs.py, docs/rfc2119/2026-09-19-classification.md] [feature: gate-plan] [proof: an agent reads the gate-plan section of SKILL.md and the reference, sees version 1.2.0, and runs make bcp14 and sees PASS] [after: R3]
- R6: spec-first-planning SKILL.md's unattended mode must tell the planner to run `forge.py gate-plan` on the plan envelope before the grant summary and fix every FAIL first, to run it with `--time` on a plan that is not from intake or an idea and report the slowest command in the summary, to write "not timed" in the summary for an intake or idea plan, and to write "gate-plan not run: verification-skill-forge is not installed" when forge is missing, SKILL.md and `SKILL_VERSION` in spec_to_tasks.py must carry version 2.10.0, the README history must name 2.10.0, every new BCP 14 keyword sentence must have a register row, and `docs/skill-graph/graph.json` must carry the call with an evidence quote, with the READMEs regenerated. [where: spec-first-planning/SKILL.md, spec-first-planning/README.md, spec-first-planning/assets/spec_to_tasks.py, spec-first-planning/assets/test_spec_to_tasks.py, spec-first-planning/assets/test_spec_ontology_docs.py, spec-first-planning/assets/test_gate_plan_call.py, docs/rfc2119/2026-09-19-classification.md, docs/skill-graph/graph.json, README.md, verification-skill-forge/README.md] [feature: spec-hints, skill-catalog, factory-status-gate] [proof: an agent reads the unattended section of spec-first-planning SKILL.md and sees the gate-plan step before the grant summary, sees version 2.10.0, and runs make skill-graph-check and sees PASS] [after: R5]
- R7: `scripts/ab-validate.py` must add a `SINCE_GATE_PLAN` constant and rows labelled `verification-skill-forge (gate plan)` for the run 1 replay (FAIL at the head), the fixed replay (PASS at the head) and the timeout fixture (FAIL at the head), each with a baseline where forge.py has no gate-plan command. [where: scripts/ab-validate.py, scripts/test_ab_gate_plan_rows.py] [feature: ab-validate] [proof: an agent runs make ab-validate and sees three IMPROVED rows labelled verification-skill-forge (gate plan), 0 UNPROVEN, 0 WORSE and AB_RESULT: PASS] [after: R3]

## Acceptance criteria

- R1: An undeclared derived feature gives a FAIL naming the task and the feature; declaring it passes; a plain, an intake and an idea plan give the same static findings; a wrong predicateType or a stale subject digest exits 2; an unmapped declared feature fails; a task with no where gives a WARN; the exit codes are 0, 1 and 2. [cmd: {python} verification-skill-forge/assets/test_gate_plan.py]
- R2: The parity test passes on the shared fixtures and fails on a changed anchor rule; it skips with a reason when conductor.py is absent. [cmd: {python} verification-skill-forge/assets/test_gate_plan_parity.py]
- R3: The eval prints one named CHECK line per gate-plan fixture, each passing, and EVAL_RESULT: PASS. [cmd: {python} verification-skill-forge/assets/test_gate_plan_eval.py]
- R3: The whole eval passes. [cmd: {python} verification-skill-forge/eval/run_eval.py]
- R4: A 3 s sleeper with `--cap 1` gives a FAIL; a command at 80% of the cap gives a WARN; a {skill_dir} command gives a WARN; an intake plan exits 2; git status is unchanged; the default cap equals VERIFY_TIMEOUT. [cmd: {python} verification-skill-forge/assets/test_gate_plan_time.py]
- R5: The docs name gate-plan, each finding, `--time`, `--cap`, the three limits and that it approves nothing; SKILL.md says 1.2.0; the BCP 14 register check passes. [cmd: {python} verification-skill-forge/assets/test_gate_plan_docs.py]
- R5: The whole skill passes its gate. [cmd: make gate-skill SKILL=verification-skill-forge]
- R6: The unattended section names gate-plan before the grant summary, `--time` for a plain plan with the slowest command reported, "not timed" for intake and idea plans, and the not-installed line; SKILL.md and SKILL_VERSION say 2.10.0. [cmd: {python} spec-first-planning/assets/test_gate_plan_call.py]
- R6: The version test passes. [cmd: {python} spec-first-planning/assets/test_spec_to_tasks.py]
- R6: The call graph matches graph.json. [cmd: make skill-graph-check]
- R6: The BCP 14 register check passes. [cmd: make bcp14]
- R6: The whole skill passes its gate. [cmd: make gate-skill SKILL=spec-first-planning]
- R7: `SINCE_GATE_PLAN` and the three row labels exist, and each row's probe gives FAIL, PASS and FAIL on the head tree. [cmd: {python} scripts/test_ab_gate_plan_rows.py]
- R7: The A/B self-test passes with the new rows. [cmd: {python} scripts/ab-validate.py --self-test]

## Open questions
