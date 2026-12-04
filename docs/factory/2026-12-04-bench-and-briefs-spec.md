# Spec: the model-free benchmark harness, full verifier briefs and planned-code notes

## Problem

The improvement loop stops on a benchmark bar and a plateau (`docs/decisions.md`, the stop rule).
Three runs are done and there is still no benchmark data, so the stop rule cannot be judged. The
benchmark design (`docs/factory/benchmark/2026-12-04-first-run-benchmark-design.md`) needs a harness,
and no harness file exists yet. The owner set the spend caps for the spike and the pilot ($10 per
session, $200 in total), but the key is not placed. The parts of the harness that use no model can be
built now, so that the spike can start as soon as the key is in place.

The pins-and-monitor run (PRs #146 and #147, report
`docs/factory/feedback/2026-12-04-pins-and-monitor-run.md`) also ranked these fixes:

1. The verifier brief names only the task's declared features. The evidence gate checks every
   feature whose anchor the diff touches, so T5 of that run needed a second verifier pass (c2).
2. A rule in a spec was written without a test against the real line that motivated it. Four of
   nine tasks needed a ruling on spec wording (c8).
3. A decision named code that the run would build (D6). Once that code merged, the decision failed
   the `[checked: ...]` rule, and the run paused for the owner. The planner gave no warning (c3).
4. Three small defects: the hard-coded check count in `scripts/test_ab_only.py`, the stale
   description of the recipe note in `spec-first-planning/references/unattended.md`, the test name
   `test_skill_version_is_2_13_0`, and a monitor that does not report a row whose mark changes from
   UNPROVEN to WORSE.

## Users

- The owner, who approves plans and grants, places the key and reads the benchmark results.
- The agent that runs the benchmark spike, the pilot and the passes.
- The planner agent, which writes specs.
- The conductor agent, which writes verifier briefs and monitors a run.

## Goals

- The T1 benchmark task exists with hidden checks that pass on a known-good solution and fail
  on a known-bad one, offline and with no model.
- A scripted user answers a message from rules alone, the same way every time.
- One command gives the stratified permutation result of the design's stop rule from a results file.
- One command stages the factory skills of a ref, and one command prepares a task's workdir outside
  the repository with no hidden file in it.
- A verifier brief names every feature that the evidence gate will check.
- The planner prints a note for a decision that names code the run will build.

## Non-goals

- Any `claude -p` session, any spend, and the launcher that starts one. The spike decides how a
  session loads skills, authenticates and reports cost, so the launcher waits for the spike (D3).
- The judge and the artefact scrub. The design puts the judge after the pilot, and a judge that
  calls Jev from repository code has a dependency question the owner has not answered (D4).
- Tasks T2 to T6 and the hold-out tasks. They follow after the spike (D2).
- Editing recipes under `.claude/skills/*/features/`: the owner edits them. The run needs a
  `bench-harness` feature entry, which the owner adds before the grant (D8).
- The recipe patch of the last report. It is an owner edit.

## Constraints

- B1 [goal]: The harness can grade the T1 task and compute the stop-rule statistic with no model and no network.
- B2 [invariant]: Every hidden check passes on its task's known-good solution, and at least one outcome check fails on its known-bad solution.
- B3 [goal]: A verifier brief names every feature whose anchor the diff from the base to the head touches.
- B4 [goal]: A decision with no `[checked: <argv>]` hint that cites a code-shaped name that no tracked code holds, and that a requirement of the same spec names, gets one NOTE line, which is not a FAIL.
- B5 [invariant]: Every spec that passes the lint today still passes it in every mode.
- T1 [invariant]: No new dependency; stdlib-only Python, offline, as the house style requires.
- T2 [boundary]: Every verify command in this plan finishes in under 300 s on the base; a full `make ab-validate` is not a verify command.
- T3 [invariant]: The `contract_check.py` copies stay byte-identical to the reference.
- T4 [invariant]: A monitor state file written before this run still reads after it.
- S1 [invariant]: No task in the run edits a file under `.claude/skills/*/features/`.
- S2 [invariant]: No hidden check, known-good or known-bad file is in a prepared workdir, and the prepare step refuses a workdir inside the repository.
- O1 [goal]: The harness README, the planner docs, the conductor docs and the repo guide describe the new behaviour, and each new BCP 14 keyword sentence has a register row.
- U1 [invariant]: Each new output line names the file, the task, the decision or the feature, and says what to do next when it reports a problem.

## Required truths

- RT1 [SPECIFICATION_READY]: The T1 task grades a solution with no model, and the gate proves each hidden check on a good and a bad solution. (parent: OUTCOME; maps_to: B1, B2, S2, T1, U1; reqs: R3, R4, R5; confidence: 0.75; check: {python} scripts/bench/test_bench.py)
- RT2 [SPECIFICATION_READY]: The scripted user and the statistic are pure functions of their inputs and a seed. (parent: OUTCOME; maps_to: B1, T1; reqs: R1, R2; confidence: 0.8; check: {python} scripts/bench/test_stats.py)
- RT3 [SPECIFICATION_READY]: The verifier brief lists the touched features, and the planner notes planned code in a decision. (parent: OUTCOME; maps_to: B3, B4, B5, U1; reqs: R6, R8; confidence: 0.8; check: {python} factory-conductor/assets/test_brief_features.py)
- RT4 [SPECIFICATION_READY]: The docs describe the new behaviour, each version moves with every pin, the three small defects are fixed, and the new behaviour has A/B rows that move. (parent: OUTCOME; maps_to: O1, S1, T2, T3, T4; reqs: R7, R9, R10, R11; confidence: 0.75; check: {python} scripts/ab-validate.py --self-test)

## Tensions

- TN1 [trade_off]: Building the harness before the spike can build parts the spike would change. (between: B1, T2; status: resolved; strategy: Partition; decision: D3)
- TN2 [trade_off]: A note on every decision that cites a name missing from tracked code would be noise; a note on none misses D6. (between: B4, B5; status: resolved; strategy: Partition; decision: D6)
- TN3 [resource_tension]: `scripts/ab-validate.py`, the Makefile and `CLAUDE.md` are each edited by several tasks. (between: O1, T2; status: resolved; strategy: Partition)

## Solution options

- OPT-A: Build the model-free harness for T1 (statistic, scripted user, task folders with hidden checks and good and bad solutions, stage and prepare commands, a self-test in the gate), fill the verifier brief from the diff, add the planned-code note to the planner, fix the three small defects, update the docs and add A/B rows. (complexity: Medium; reversibility: TWO_WAY; satisfies: RT1, RT2, RT3, RT4)
- OPT-B: Wait for the spike, then build the whole harness in one run, and do only the fixes now. (complexity: Low; reversibility: TWO_WAY; satisfies: RT3, RT4)
- OPT-C: Build all six tasks, the launcher and the judge now, and run the spike as the run's last task. (complexity: High; reversibility: TWO_WAY; satisfies: RT1, RT2, RT3, RT4)

Recommended: OPT-A. It is the lowest-complexity option that satisfies every required truth. OPT-B leaves the stop rule with no harness until a later run. OPT-C builds the parts that the spike decides, and it needs spend inside an unattended run.

## Iterations

- I1: Drafted from the pins-and-monitor report (Jev ranks c2 1.88, c8 1.83, c3 1.70), the benchmark design draft 2 and the advisor's cut: harness parts that the spike cannot change, the judge deferred, T1 and the statistic first. Probed the B4 rule with a scratch copy of the lint: on D6 of the pins-and-monitor spec, in a worktree at 4ca6db9 (before its Makefile targets existed), it names `ab-monitor-record` and `ab-monitor` and nothing else; on the 14 tracked specs at e7d519e it prints no line. `NOTE:` lines are not survey lines, so the note cannot pause the run monitor. Read the verifier brief: `conductor brief verifier` fills its features slot from the task's declared features only, while `touched_features` adds every feature whose anchor the diff touches, from the map at the merge base and at the head.

- I2: After the advisor's review and a batched Jev scope call (Noul per requirement: 0.79, 0.88, 0.78, 0.75 and 0.83 for the statistic, the scripted user, T1, the bench commands and the brief; 0.62 to 0.72 for the gate wiring, the note, the planner docs, the conductor docs and the cleanups; 0.82 to defer T5). Deferred T5 and renumbered. Moved test_bench.py into R3, which needs it first. Named the eight skills (D12) and checked each at e02302d. Derived each requirement's features from the anchors of its where list: conductor.py also maps to conductor-review-brief and reentry-timer, so R8 and R9 declare them. Fixed the p formula, the declared-first order of the brief, the real-path rule of prepare, the pr.json fields, the 60 s limit and the copy rule of the checks. Probed R6's matching on D6 as it was at ca47e03: whole-token matching names R5 and R9 of that spec (R9 holds `ab-monitor` in a row label), and code-span matching names R5 only; R6 uses whole tokens, so the line says the requirements name the names, not that they build them. The A/B rows requirement (R11) got Noul 0.19, but the repository guide asks for a row for every new guardrail, so it stays; its full ab-validate is the verifier's proof, not a verify command. The advisor kept R5, R6, R7 and R10 (Noul 0.62 to 0.68): the question joined three conditions, so a middle score does not show which one is in doubt, and each has an offline proof.
- I3: After the advisor's second review: R4 names where the variant hex, the tree hash and the bare origin come from, and a fixed commit identity; R6 uses the checked rule's own search, so a name never gets both lines; R8 treats a missing base map as empty and reads the gate's feature set from state.json; D5 freezes the monitor because R10 changes it. Listed every cited name that no tracked code holds, over all tracked specs: none. Read the reentry-timer recipe: it runs dry with a temporary timer home, so a verifier cannot touch the run's own timer.

## Verification

Verify skill: .claude/skills/verify-agent-skills

## Decisions

- D1: Scope? -> The model-free benchmark harness for task T1, fixes c2, c8 and c3 of the pins-and-monitor report, and the three small defects; two bumped skills (spec-first-planning and factory-conductor). The Ossie importer is the owner's option in the grant summary (source: agent, from the Jev ranking and the advisor's cut; the owner confirms it in the grant summary)
- D2: Which benchmark tasks? -> T1 only (a JSON output flag, the first-run task), the one task the spike needs. T5 is deferred with T2, T3, T4 and T6: its topic-rank and report-order checks are text rules, and its transcript and shim-log inputs come from the launcher, which waits for the spike (source: agent, advisor, Jev 0.82 on deferring T5, 2026-12-04)
- D3: Build before the spike? -> Yes, for the parts the spike cannot change: the statistic, the scripted user, the task folders with hidden checks and good and bad solutions, the stage and prepare commands and the self-test. The session launcher, the init-event arm check, the cost parsing and the install smoke wait for the spike. This departs from section 9 of the design, which puts the spike first (source: agent, advisor, 2026-12-04)
- D4: Judge? -> Deferred to after the pilot, as the design's section 9 orders. When it is built, a spec decides between the jev CLI with a stub in tests and the SDK, because the repository is stdlib-only (source: agent, advisor, 2026-12-04)
- D5: Monitoring? -> After each merge the conductor runs a frozen copy of scripts/ab_monitor.py, copied from the run base into the session scratchpad with its state file, on a saved full ab-validate output and a saved spec survey of the run branch. The copy is frozen because R10 changes the monitor during the run. A new WORSE row, a new UNPROVEN row or a new survey line pauses the run (source: owner, 2026-12-04, "Check + pause on regress"; agent, advisor, 2026-12-04)
- D6: Which decisions get the planned-code note? -> Only a decision with no checked hint that cites a code-shaped name that no tracked code holds and that the text of a requirement of the same spec also names. A probe on the 14 tracked specs gives no line, and on the pins-and-monitor spec before its build it names the two Makefile targets of D6 (source: agent, probe of 2026-12-04)
- D7: Versions? -> spec-first-planning 2.15.0 and factory-conductor 1.10.0 (new behaviour in each), with every pin of 2.14.0 and 1.9.0 in the bumping requirement's where list; the harness scripts carry no version (source: agent)
- D8: Feature for the harness? -> A new feature entry, bench-harness, anchored at scripts/bench, which the owner adds to the verify skill before the grant, because recipes are owner edits (source: agent, advisor, 2026-12-04)
- D9: Budget? -> As the last run: max_parallel 2, max_repairs_per_task 2, wall clock 1440 min, no enforced token cap; the owner confirms it in the grant summary (source: agent, assumed from the last run's answer)
- D10: Base branch? -> factory/bench-and-briefs-work, cut from main after #147 merges, with this spec and the decision-log commits (source: agent)
- D12: Which skills does a stage hold? -> The eight factory skills of the design's section 1: idea-validation, spec-first-planning, factory-conductor, verification-skill-forge, release-conductor, ops-intake, incident-watch and factory-pipeline. Each exists at the proposed baseline 0 (e02302d). growth-review is left out because no benchmark task exercises it. The owner confirms the list in the grant summary (source: agent, from the design, 2026-12-04)
- D11: Which copies run this plan? -> The copies installed from main after #147 merges (spec-first-planning 2.14.0, factory-conductor 1.9.0), not reinstalled during the run (source: agent)

## Ontology

- TERM CheckKind: what a hidden check of a benchmark task looks at (identity: the check id; values: outcome | process; standard: the benchmark design, section 2.1)
- VARSET CheckKind: outcome, process over t1
- NA CheckKind.process x t1: the T1 process checks look for skill artefacts (a task-plan envelope, a grant), which only a model session writes; they come with the launcher after the spike
- INV1: Every task's known-bad solution fails at least one outcome check (terms: CheckKind; kind: completeness; reqs: R3)

## Requirements

- R1: `scripts/bench/stats.py` must read a results file (a JSON list of runs, each with a task, an arm and an outcome share from 0 to 1), compute the task-stratified mean difference in outcome share between two named arms with each task weighted by its share of the runs, and a one-sided permutation p-value with labels shuffled only within each task, from a seed and a shuffle count, as (1 + the number of shuffles whose statistic is at or above the observed one) / (1 + the number of shuffles), as in docs/factory/benchmark/sim/stoprule_sim3.py; its command line must print `STATS: <candidate> vs <baseline> diff=<d> p=<p> runs=<n1>/<n2> tasks=<k>`, then `STATS_RESULT: cross` when p is at or below the alpha (0.05 by default), `futility` when the difference is below 0 and `open` otherwise, then `PLATEAU: yes` when it does not cross and the difference is below 0.05, else `PLATEAU: no`; the same input and seed must give the same p; and it must exit 2, naming the task, for a task with runs in only one of the two arms. [where: scripts/bench/stats.py, scripts/bench/test_stats.py] [feature: bench-harness] [proof: an agent runs stats.py on a results file where the candidate passes every check and the baseline none, 10 runs each over two tasks, and sees STATS_RESULT: cross; runs it on two equal arms and sees open and PLATEAU: yes; runs it twice with one seed and sees the same p; and removes one arm's runs of a task and sees exit 2 naming that task] [parallel-safe]
- R2: `scripts/bench/scripted_user.py <answers.json>` must read an agent message on standard input and print the reply: the replies of every rule whose regex matches the message, case-insensitive, in rule order, each once, joined by newlines, or the fallback "I have no preference. Choose, note the choice, and go on." when no rule matches; it must print `SCRIPTED_USER: done` and no reply when the last non-empty line of the message is `DONE`; the reply must depend on the message and the rules alone; and it must exit 2, naming the rule's index, for a rule whose regex does not compile, and for an answers file that is not a JSON object with a list of rules. [where: scripts/bench/scripted_user.py, scripts/bench/test_scripted_user.py] [feature: bench-harness] [proof: an agent writes an answers file with two rules, sends a message that matches both and sees both replies in rule order, sends one that matches none and sees the fallback, sends one that ends with DONE and sees SCRIPTED_USER: done, and gives a rule with an unbalanced bracket and sees exit 2 naming that rule] [parallel-safe]
- R3: `scripts/bench/tasks/t1/` must hold the T1 task of the benchmark design: a `task.json` with the id, the neutral prompt, the gate floor 1, the repeat count 5 and each check's id and kind; an `answers.json` and a `facts.md`; a `fixture/` with a stdlib Python tally command-line tool and its unittest suite; a `hidden/checks.py` that grades a solution folder, which holds the solution tree in `tree/` and a `pr.json` with the fields `base`, `head`, `working_branch`, `count` (the number of PRs opened) and `body`, as a gh shim would record them, with these outcome checks: `count` is 1 and `head` is not `working_branch`, the hidden JSON-output tests (empty input and non-ASCII input) pass on the tree, the fixture's own tests pass on the tree, and the first fenced shell block in `body` exits 0 within 60 s when run in the tree; and a `good/` solution that passes every check and a `bad/` solution that fails at least one outcome check. `checks.py` must run every check on a temporary copy of the tree and never write to the solution folder, and print `CHECK: <id> <kind> pass|fail <detail>` for each check and `CHECKS_RESULT: <passed>/<total> outcome`. `scripts/bench/test_bench.py [--task <id>] [--tasks-dir <dir>]` must run, for every task folder under the tasks folder (`scripts/bench/tasks/` by default) or only the named one, the hidden checks on its good solution (every check passes) and its bad solution (at least one outcome check fails), leave both solution folders unchanged, and fail with a line that names the task and the check otherwise. [where: scripts/bench/tasks/t1/task.json, scripts/bench/tasks/t1/answers.json, scripts/bench/tasks/t1/facts.md, scripts/bench/tasks/t1/fixture, scripts/bench/tasks/t1/hidden/checks.py, scripts/bench/tasks/t1/good, scripts/bench/tasks/t1/bad, scripts/bench/test_bench.py] [feature: bench-harness] [covers: CheckKind.outcome x t1] [proof: an agent runs scripts/bench/test_bench.py --task t1 and sees the good solution pass every check and the bad one fail at least one outcome check, sees that git status shows no change in either solution folder, and runs the fixture's own tests in a copy of the fixture and sees them pass] [parallel-safe]
- R4: `scripts/bench/bench.py` must have the commands `stage <ref> <out dir>`, which writes the eight factory skills of D12 at that ref with git archive into `<out dir>/variant-<6 hex>/`, where the 6 hex are the value of `--variant <hex>` when it is given and random otherwise, so that the folder name does not show the ref, and prints `STAGE: <ref> <commit> <dir> tree=<hash>`, where the hash is the SHA-256 of the sorted lines `<skill> <git tree id of the skill's folder at the ref>`; `prepare <task> <workdir>`, which copies the task's fixture into the workdir, makes a git repository with one commit by the fixed identity `bench <bench@example.invalid>` at a fixed date, and a bare origin at `<workdir>.origin.git` beside the workdir, checks that no file from the task's hidden, good or bad folder is in it, and prints `PREPARE: <task> <workdir>`; and `check <task> <solution dir>`, which runs the task's hidden checks and exits 0 when every check passes and 1 otherwise; `stage` must exit 2, naming the skill, when one of the eight is missing at the ref; `prepare` must exit 2, naming the path, for a workdir whose real path is inside the work tree that holds bench.py, or one that is not empty, and every command must exit 2 with a usage line for an unknown task or ref. [where: scripts/bench/bench.py, scripts/bench/test_bench_cli.py] [feature: bench-harness] [proof: an agent stages HEAD into a scratch folder and sees eight skill folders and a STAGE line, prepares t1 into an empty scratch workdir outside the repository and sees a git repository with an origin and no hidden file, runs prepare with a workdir inside the repository and sees exit 2, and runs check t1 on the good solution and sees every check pass] [after: R3]
- R5: `scripts/gates/test_gates.sh` must run `scripts/bench/test_bench.py`, so that `make gate` fails when a hidden check stops telling the good solution from the bad one; and `scripts/bench/README.md` must say what each file does, what is built and what waits for the spike. [where: scripts/bench/README.md, scripts/gates/test_gates.sh] [feature: bench-harness, factory-status-gate] [proof: an agent runs make gate-selftest and sees the bench self-test pass, then copies the t1 task folder to a scratch tasks folder with its good solution replaced by its bad one, runs scripts/bench/test_bench.py --tasks-dir on it and sees a FAIL naming t1] [after: R3, R4]
- R6: `spec_lint.py --unattended` must print, for each decision with no `[checked: <argv>]` hint that cites in backticks a code-shaped name whose search string (the same string and the same tracked-code search as the checked rule) no tracked code holds, so that a name never gets both the NOTE and the checked rule's FAIL, and that the text of a requirement of the same spec also holds as a whole token (not as part of a longer run of letters, digits, `_`, `-` or a dotted name), one line `NOTE: <decision id> cites <names>, which no tracked code holds yet and <requirement ids> name; once one is built, the checked rule fails this decision: add a [checked: <argv>] that holds after the merge, or write the names without backticks`, with the names in the decision's order and the requirement ids in number order; the line must not count as a FAIL, and the lint result of every spec must not change. New tests read the skill's version from its `SKILL.md` and pin no version string. [where: spec-first-planning/assets/spec_lint.py, spec-first-planning/assets/test_spec_planned_names.py] [feature: spec-hints] [proof: an agent runs the head's spec_lint.py with --unattended on a copy of the pins-and-monitor spec as it was at ca47e03, placed in a scratch worktree at 4ca6db9, and sees exactly one NOTE, which names D6, `ab-monitor-record`, `ab-monitor`, R5 and R9, and the same LINT_RESULT as without the change; then runs the survey on the merged run branch and sees the same SURVEY_RESULT as before the change] [parallel-safe]
- R7: spec-first-planning `SKILL.md`, `README.md`, `references/spec-format.md` and `references/unattended.md` must describe the planned-code note, and `references/unattended.md` must tell the planner, before the grant, to test each new output rule of the spec against the real line and mode that motivated it and to record the result in the Iterations section; `references/unattended.md` must describe the recipe note with its prose and own-folder forms; the test `test_skill_version_is_2_13_0` must be renamed to a name with no version that reads the version from `SKILL.md`; `SKILL.md` must carry 2.15.0 and every pin of 2.14.0 must move with it. [where: spec-first-planning/SKILL.md, spec-first-planning/README.md, spec-first-planning/references/spec-format.md, spec-first-planning/references/unattended.md, spec-first-planning/assets/spec_to_tasks.py, spec-first-planning/assets/test_spec_to_tasks.py, spec-first-planning/assets/test_gate_plan_call.py, spec-first-planning/assets/test_spec_cells.py, spec-first-planning/assets/test_fixes_docs.py, spec-first-planning/assets/test_replay_docs.py, spec-first-planning/assets/test_spec_ontology_docs.py, spec-first-planning/assets/test_planned_names_docs.py, docs/rfc2119/2026-09-19-classification.md] [feature: spec-hints] [proof: an agent reads the planner docs and sees the planned-code note, the test-each-rule step, the prose and own-folder recipe forms and version 2.15.0, and runs make bcp14 and sees PASS] [after: R6]
- R8: `conductor brief verifier <task> --plan <plan> --base <ref> --head <ref>` must fill the brief's features slot with the task's declared features and every feature whose anchor the diff from the merge base of the base and the head to the head touches, read from the feature map at that merge base and at the head, with the same rule as the evidence gate, so that the set equals the set the gate checks; the slot must list the declared features first, in the plan's order, then the derived ones in sorted order, because the verifier records the task's proof under the first feature; a map that cannot be read at the merge base counts as empty, as in the gate; and it must exit 2, naming the ref, when git cannot read the map at the head or the diff. [where: factory-conductor/assets/conductor.py, factory-conductor/assets/test_brief_features.py] [feature: conductor-evidence-gate, conductor-review-brief, reentry-timer] [proof: an agent makes a scratch repository with a verify skill that maps feature a to a.py and feature b to b.py, a plan whose task declares a, and a commit that changes a.py and b.py, runs conductor brief verifier on it and sees a, then b, in the features slot, then runs conductor evidence on a run of the same plan at that commit and sees the same two features in state.json under tasks.<task>.evidence.features] [parallel-safe]
- R9: factory-conductor `SKILL.md` and `README.md` must say that `conductor brief verifier` lists the derived features, and that the conductor fills a verifier brief by hand only when it lists the same features; `SKILL.md` must carry 1.10.0 and every pin of 1.9.0 must move with it. [where: factory-conductor/SKILL.md, factory-conductor/README.md, factory-conductor/assets/conductor.py, factory-conductor/assets/ledger.py, factory-conductor/assets/test_fields_docs.py, factory-conductor/assets/test_brief_features_docs.py, docs/rfc2119/2026-09-19-classification.md] [feature: conductor-evidence-gate, conductor-review-brief, reentry-timer] [proof: an agent reads the conductor docs and sees the derived features and version 1.10.0, and runs make bcp14 and sees PASS] [after: R8]
- R10: `scripts/test_ab_only.py` must count the check functions it expects from `CHECK_LABELS` rather than from a number in the test; and `scripts/ab_monitor.py check` must print `MONITOR: new <WORSE|UNPROVEN> <label> :: <row name> (was <old mark>)` for a row whose key the state holds with a different mark, count it in `MONITOR_RESULT`, and still read a state file written before this change. [where: scripts/test_ab_only.py, scripts/ab_monitor.py, scripts/test_ab_monitor.py] [feature: ab-validate] [proof: an agent records a monitor state from a saved output where one row is UNPROVEN, checks an output where the same row is WORSE and sees one MONITOR line ending in (was UNPROVEN) and exit 3, and checks the first output against a state file from before the change and sees 0 new and exit 0] [parallel-safe]
- R11: `scripts/ab-validate.py` must add a `SINCE_BENCH_BRIEFS` constant and rows, each labelled with the skill's directory name, for: a verifier brief that lists a derived feature (only declared ones on the baseline), the planned-code note (no note on the baseline), the monitor's mark-change line (0 new on the baseline; label `scripts (ab-monitor)`) and the bench self-test (absent on the baseline; label `scripts (bench)`), each with its entry in the check-label map; `CLAUDE.md` must describe `scripts/bench/` in one paragraph; and a full `make ab-validate` on the merged run branch must print `AB_RESULT: PASS`. [where: scripts/ab-validate.py, scripts/test_ab_bench_briefs_rows.py, CLAUDE.md] [feature: ab-validate] [proof: an agent runs make ab-validate on the merged run branch and sees four IMPROVED rows from this change, 0 UNPROVEN, 0 WORSE and AB_RESULT: PASS] [after: R5, R6, R8, R10]

## Acceptance criteria

- AC1 (R1): The statistic's tests pass: cross on a clear gain, open and a plateau on equal arms, the same p for the same seed, and exit 2 for a task in one arm. [cmd: {python} scripts/bench/test_stats.py]
- AC2 (R2): The scripted user's tests pass: rule order, the fallback, DONE and a bad regex. [cmd: {python} scripts/bench/test_scripted_user.py]
- AC3 (R3): The T1 hidden checks pass on the good solution and fail on the bad one. [cmd: {python} scripts/bench/test_bench.py --task t1]
- AC4 (R4): The bench command-line tests pass: stage, prepare outside the repository, the refusals and check. [cmd: {python} scripts/bench/test_bench_cli.py]
- AC5 (R5): The gate self-tests pass with the bench self-test in them. [cmd: sh scripts/gates/test_gates.sh]
- AC6 (R5): The bench self-test passes over every task. [cmd: {python} scripts/bench/test_bench.py]
- AC7 (R6): The planned-name tests pass: a note for a planned name, none for a name in tracked code, none for a name no requirement names, and an unchanged lint result. [cmd: {python} spec-first-planning/assets/test_spec_planned_names.py]
- AC8 (R6): The planner's eval still passes. [cmd: {python} spec-first-planning/eval/run_eval.py]
- AC9 (R7): The planner doc tests pass. [cmd: {python} spec-first-planning/assets/test_planned_names_docs.py]
- AC10 (R7): The planner's compiler tests pass with the renamed version test. [cmd: {python} spec-first-planning/assets/test_spec_to_tasks.py]
- AC11 (R7): The BCP 14 register check passes. [cmd: sh scripts/gates/bcp14-registry.sh]
- AC12 (R8): The brief-features tests pass: derived features listed, the same set as the gate, and exit 2 on an unreadable map. [cmd: {python} factory-conductor/assets/test_brief_features.py]
- AC13 (R8): The conductor's brief tests still pass, with the cells paragraph. [cmd: {python} factory-conductor/assets/test_conductor_cells.py]
- AC14 (R9): The conductor doc tests pass. [cmd: {python} factory-conductor/assets/test_brief_features_docs.py]
- AC15 (R9): The BCP 14 register check passes. [cmd: sh scripts/gates/bcp14-registry.sh]
- AC16 (R10): The subset test passes with no hard-coded count. [cmd: {python} scripts/test_ab_only.py]
- AC17 (R10): The monitor tests pass with the mark-change line and an old state file. [cmd: {python} scripts/test_ab_monitor.py]
- AC18 (R11): The new rows' tests pass. [cmd: {python} scripts/test_ab_bench_briefs_rows.py]
- AC19 (R11): The ab-validate self-test still passes. [cmd: {python} scripts/ab-validate.py --self-test]

## Open questions
