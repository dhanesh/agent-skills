# Spec: the benchmark launcher and results collection

## Problem

The stop rule of the improvement loop ("benchmark bar + plateau", `docs/decisions.md`) needs model
runs. The model-free half of the benchmark harness is on `main` (`scripts/bench/`, PR #149): the
statistic, the scripted user, task t1 with hidden checks, and `bench.py stage|prepare|check`. Nothing
yet starts a `claude -p` session, drives its replies, caps its spend, reads its cost or turns its
result into a line that `stats.py` reads. The owner chose "Build launcher, then spike" (2026-12-05):
the next run builds that half with no model spend, tested against a fake `claude`, and the owner
places the key after it merges.

The bench-and-briefs run (PR #148, report `docs/factory/feedback/2026-12-04-bench-and-briefs-run.md`)
also showed two gaps:

1. Nothing in the run loop runs a skill's own gate. A merged task broke the leak scan, and a task
   added a sentence that the playbook check marks WORSE; both were found only after a merge. The
   fix is an owner patch to the verify skill before the grant (D12), not a task of this run.
2. Three bench test suites (`test_stats.py`, `test_scripted_user.py`, `test_bench_cli.py`) run in no
   gate, and two bench docs are wrong: the `bench.py` docstring omits `check`'s exit 2, and the
   README says "the last line" where the scripted user reads the last non-empty line.

## Users

- The owner, who places the key, approves the spike and reads the results.
- The agent that runs the spike, the pilot and the passes with the launcher.

## Goals

- One command runs one benchmark session of a task in one arm, isolated from the real home folder,
  answers the agent with the scripted user, holds the whole session under one spend cap, grades the
  result and writes one run record.
- One command turns a folder of run records into the results file that `stats.py` reads, and
  reports every void run.
- The whole launcher is tested offline, with a fake `claude` that writes stream-json events.
- Every bench test suite runs in `make gate`.

## Non-goals

- Any real `claude -p` session and any spend. The spike is the first real run, after this run
  merges, and it is an owner gate (D2).
- A container. The design prefers one; the host fallback (an isolated HOME) is built here, and the
  spike decides whether a container is needed (D7).
- The judge, the artefact scrub, the pilot, tasks T2 to T6 and the hold-outs.
- Editing a skill folder or a recipe under `.claude/skills/*/features/` during the run. The owner
  adds the skill-gate feature and the launcher's recipe part before the grant (D12, D13).
- A merge-check option in factory-conductor. The verify skill's feature map gives the skill gate
  without conductor code; a conductor option is a later run's choice.

## Constraints

- B1 [goal]: One command runs a task in an arm and writes a run record with the outcome share, the replies, the cost, how the session ended and a void reason.
- B2 [invariant]: No test, verify command or gate runs a real `claude`; every launcher test uses the fake.
- B3 [invariant]: A run that cannot prove its arm, that changes the real home's skills or settings, whose session errors or times out, or whose grading fails is void, and every void run is reported, never dropped.
- B4 [invariant]: No task of this run edits a top-level skill folder, so no skill version moves.
- S1 [invariant]: The launcher passes the API key to the session only from the environment, and never writes, prints or logs it.
- S2 [invariant]: A session runs with HOME, its Claude config and its workdir outside the repository and outside the real home folder.
- S3 [invariant]: The spend of one session, summed over all its turns, stays within its budget, which must be above 0 and at most the owner's cap of $10.
- S4 [invariant]: No task in the run edits a file under `.claude/skills/*/features/`.
- T1 [invariant]: No new dependency; stdlib-only Python, offline, as the house style requires.
- T2 [boundary]: Every verify command in this plan finishes in under 300 s on the base; a full `make ab-validate` is not a verify command.
- O1 [goal]: The bench README and the repo guide describe the launcher, the record format, every end and void reason, and what the spike must confirm.
- U1 [invariant]: Each new output line names the task, the arm or the file, and says what to do next when it reports a problem.

## Required truths

- RT1 [SPECIFICATION_READY]: A fake `claude` plays a scripted session, and the session driver runs it with the scripted user, the DONE line, a summed cost and a budget that shrinks each turn. (parent: OUTCOME; maps_to: B1, B2, S3, T1, U1; reqs: R1, R3; confidence: 0.75; check: {python} scripts/bench/test_session.py)
- RT2 [SPECIFICATION_READY]: The isolated home, the environment allowlist, the arm check and the real-home check hold, and the key never reaches a file or output. (parent: OUTCOME; maps_to: B3, S1, S2, T1; reqs: R2, R4; confidence: 0.75; check: {python} scripts/bench/test_isolate.py)
- RT3 [SPECIFICATION_READY]: `bench.py run` runs t1 end to end with the fake, and `collect` reports void runs and feeds `stats.py`. (parent: OUTCOME; maps_to: B1, B3, S3, U1; reqs: R5, R6; confidence: 0.7; check: {python} scripts/bench/test_launch.py)
- RT4 [SPECIFICATION_READY]: Every bench suite runs in the gate, the docs are true, and the new behaviour has A/B rows that move. (parent: OUTCOME; maps_to: B4, O1, S4, T2; reqs: R7, R8, R9; confidence: 0.75; check: sh scripts/gates/test_gates.sh)

## Tensions

- TN1 [trade_off]: Building the launcher before the spike builds parts that the spike may change (the flags, the init event's skill field, auth under an isolated HOME, whether the cost is per call). (between: B1, B2; status: resolved; strategy: Partition; decision: D3)
- TN2 [trade_off]: A cap per call lets a session of 9 calls spend 9 times the cap; one cap over the session needs the driver to track spend. (between: S3, B1; status: resolved; strategy: Partition; decision: D6)
- TN3 [resource_tension]: `bench.py`, `scripts/ab-validate.py` and `CLAUDE.md` are each edited by several tasks. (between: B1, T2; status: resolved; strategy: Partition)

## Solution options

- OPT-A: Build the session driver and the isolation helpers as two modules beside `bench.py`, a gh shim and a fake `claude`, all tested offline; wire them into `bench.py run` and `collect`; gate every bench suite; fix the two bench docs; add A/B rows and a repo-guide paragraph. (complexity: Medium; reversibility: TWO_WAY; satisfies: RT1, RT2, RT3, RT4)
- OPT-B: Run the spike first by hand, then build the launcher to what it found. (complexity: Low; reversibility: TWO_WAY; satisfies: RT4)
- OPT-C: Put the whole launcher in `bench.py` as one task. (complexity: Medium; reversibility: TWO_WAY; satisfies: RT1, RT2, RT3, RT4)

Recommended: OPT-A. The owner chose to build the launcher before the spike. Two modules let the driver and the isolation tasks run in parallel, and a failed task parks less of the plan than OPT-C's single task. Every spike-dependent fact sits in one constant or one check (D3), so the spike changes data, not structure. (decision: D15)

## Iterations

- I1: Drafted from the owner's choice ("Build launcher, then spike"), the benchmark design (sections 3, 4, 6, 7 and 9), the bench-and-briefs report and a Jev ranking of the next-run candidates (gate the bench suites 1.71, the skill gate in the loop 1.69, a recipe-order check 1.56, the model-run half 1.43 at confidence 0.15; most confidences below 0.6, so the owner chose). Read `bench.py`: `prepare` and `check` exist and the launcher reuses them.
- I2: After the advisor's review (6 blocking or validity findings, 6 spec defects) and zero-spend probes. (1) A per-call `--max-budget-usd` would let a 9-call session spend 9 times the cap, so the driver sums cost and passes the remainder (D6). (2) The design's `--append-system-prompt` line was missing, so a real agent would never end with DONE; it goes on every call (D3). (3) factory-conductor's finish calls `gh pr create` with only `--title`, `--base` and `--body-file`, so the shim defaults the head to the current branch. (4) t1's `checks.py` fails a PR whose head is `working_branch`, and `good/pr.json` gives `"working_branch": "main"`, the starting branch: the launcher records it after prepare, not the shim. (5) Hashing all of the real `~/.claude` would void every run: a probe at 02:39 found `history.jsonl`, `sessions/`, `projects/` and `session-env/` changed within minutes. A hash of the depth-2 listing of `.claude/skills` and `.agents/skills` plus `settings.json`, `CLAUDE.md` and `.agents/.skill-lock.json` was equal at 02:39:23 and 02:40:30. (6) The arm check compares only the eight factory names, because a real init event may list built-in skills. `claude --version` is 2.1.337; `--help` lists every flag of the design, plus `--verbose`, which print mode with stream-json needs, so it is in the constant. D12's probe on real lines: T7's head 07c9dc0 has one PP-5 line its parent a1107bb lacks (`spec-first-planning/SKILL.md:204`), and the T10 repair e2b25ba has none its parent dfd16d0 lacks; the line numbers move, so the recipe compares the text after `SKILL.md:<n>:`. Split the launcher into a driver (R3), isolation (R4) and wiring (R5); added a per-turn timeout and the error and timeout ends; counted 10 bench suites on the head; reworded B4.

## Verification

Verify skill: .claude/skills/verify-agent-skills

## Decisions

- D1: Scope? -> The model-run half of the benchmark harness for t1 (a fake claude, a gh shim, a session driver, isolation helpers, a run command and a collect command), every bench suite in the gate, the two bench doc fixes, A/B rows and a repo-guide paragraph. The skill gate in the loop is an owner patch (D12). No skill folder changes, so no skill version moves (source: owner, 2026-12-05, "Build launcher, then spike"; agent)
- D2: Real sessions? -> None in the run. Every test and verify command uses the fake claude; the run command takes the claude program as an option whose default is the real one, and the spike is the first real run, after the merge, with the owner's key (source: owner, 2026-12-05; design section 9)
- D3: Which session flags? -> One constant in the driver: print mode, stream-json output with verbose, the strict MCP config with an empty config file, the project setting source, the task's allowed tools, the disallowed tools WebFetch, WebSearch and AskUserQuestion, the model, the session id on the first call and resume on the others, the per-call budget of D6, and on every call the design's appended system prompt line, word for word: "When you need the user, end your turn. When the whole task is finished, end with a line `DONE`." A dry-run option prints the exact argv of the first call and the environment names (never values) and starts nothing. The spike confirms: that skills load from the isolated HOME, the setting sources, the init event's skill field, how auth works, whether each call's cost is that call's alone, and whether it includes subagents (source: agent, design section 4 and "Open items"; advisor review 2026-12-05)
- D4: How is the arm proved? -> From the first init event: the names in its skill list that are among the eight factory skills must equal the staged names (none for the none arm). Other names, such as built-in skills, are ignored. A missing skill list makes the run void as init-no-skills, and a different set as arm-mismatch (source: agent, design section 4 step 4; advisor review 2026-12-05)
- D5: Cost? -> The sum over the session's calls of each result event's total cost in USD and its input, output and cache token counts. A result event with no cost makes the cost null and stops the session, because the cap can no longer be held (end error, void no-cost) (source: agent, design section 3; advisor review 2026-12-05)
- D6: Spend caps? -> The run command needs a session budget above 0 and at most $10, the owner's cap. Each call gets the budget minus the cost spent so far as its own per-call budget. When nothing is left before a reply, the session ends with end budget and is graded as it stands; that is not void. The $200 total is the operator's: collect prints the total cost of the records it reads (source: owner, caps of 2026-12-04; advisor review 2026-12-05)
- D7: Isolation? -> The design's host fallback: HOME and the Claude config folder under the run folder, the staged skills copied into that home's skills folder, an environment allowlist (the API key passed through from the environment only when it is set), the shims folder first on PATH, and a hash of the real home's skills listings and settings files before and after the session; a change makes the run void. A container is the spike's question (source: agent, design section 4 step 2; probe of 2026-12-05)
- D8: Replies? -> When a call's last result text does not end with a last non-empty line DONE, the scripted user answers and the session resumes with the same session id. The eighth reply ends the session with end reply-cap and outcome 0, as the design's reply cap says. Interventions are the replies minus the task's gate floor, at least 0 (source: design section 3)
- D9: Monitoring? -> As the last run: after each merge the conductor runs a frozen copy of scripts/ab_monitor.py from the run base on a saved full ab-validate output and a saved spec survey; a new WORSE or UNPROVEN row or a new survey line pauses the run (source: owner, 2026-12-04, "Check + pause on regress"; agent)
- D10: Budget? -> As the last run: max_parallel 2, max_repairs_per_task 2, wall clock 1440 min, no enforced token cap; the owner confirms it in the grant summary (source: agent, assumed from the last run's answer)
- D11: Base branch and copies? -> factory/launcher-work, cut from main at 63d734f, with this spec, the decision-log commits and the owner patch; the plan runs on the copies installed from main (factory-conductor 1.10.0, spec-first-planning 2.15.0), not reinstalled during the run (source: agent)
- D12: The skill gate in the loop? -> An owner patch before the grant: a skill-gate feature in the verify skill, anchored at every top-level skill folder, whose recipe runs make gate-skill for each skill folder the diff touches and fails on a PP-5 line at the head whose text, after the file and line number, is not at the base. The evidence gate derives the feature for every task that touches a skill, so its verifier runs it. No task of this run touches a skill, so the probe on real lines proves the recipe, not the run: T7's head 07c9dc0 fails it and the T10 repair e2b25ba passes it (source: owner, 2026-12-05, "Build launcher, then spike", option text; agent, probe of 2026-12-05)
- D13: Feature for the launcher? -> The bench-harness feature, anchored at scripts/bench, gets a Part E for the run and collect commands, an owner edit before the grant (source: agent)
- D14: Session errors? -> Each call has a timeout (1800 s by default, set with an option). A call that times out is killed and the session ends with end error, void turn-timeout. A non-zero exit or a result event marked as an error ends it with end error, void session-error. A call with no result event ends it with end error, void no-result (source: advisor review 2026-12-05)
- D15: OPT-A or OPT-C, which tie on complexity and reversibility? -> OPT-A: two modules let R3 and R4 run in parallel, and a failed task parks one part of the launcher, not all of it (source: agent, advisor review 2026-12-05, which asked to split the launcher)

## Ontology

- TERM ArmKind: whether a benchmark session has skills installed (identity: the arm's staged skills folder, or none; values: skills | none; standard: the benchmark design, section 1)
- VARSET ArmKind: skills, none over isolate, run
- INV1: A run whose first init event does not show exactly its arm's factory skills is void (terms: ArmKind; kind: completeness; reqs: R4)

## Requirements

- R1: `scripts/bench/fake_claude.py` must act as the `claude` program for tests: it must accept every option the session driver passes, append its argv as one JSON line to `calls.jsonl` beside the script file named by `BENCH_FAKE_SCRIPT`, and play that script's next turn, keeping its turn counter in a file beside the script: print a stream-json `system` init event whose skill list is the folder names under `$CLAUDE_CONFIG_DIR/skills` (or the list the turn names, or no list when the turn says so), run the turn's shell commands in the working folder, print an `assistant` event and a `result` event with the turn's text, `total_cost_usd` (left out when the turn says so), `usage` and `is_error`, sleep for the turn's seconds, and exit with the turn's exit code (0 by default); it must exit 2 naming the script for a script that cannot be read or has no turn left. [where: scripts/bench/fake_claude.py, scripts/bench/test_fake_claude.py] [feature: bench-harness] [proof: an agent writes a two-turn script, runs fake_claude.py with -p and then with --resume, and sees an init event listing the skill folders of a scratch CLAUDE_CONFIG_DIR, each turn's text and cost, a file the first turn's command wrote, and two lines in calls.jsonl; a third call exits 2 naming the script] [parallel-safe]
- R2: `scripts/bench/shims/gh` must be an executable stdlib Python `gh` stand-in that, for `gh pr create` with `--title` and `--body` or `--body-file`, takes the head from `--head` or else the current branch of the working folder and the base from `--base` or else the branch that origin's HEAD names or else `main`, appends one JSON record with `base`, `head`, `title` and `body` to the file named by `BENCH_PR_LOG`, and prints a PR URL; that answers `gh pr list` and `gh pr view` from that log; and that exits 1 with a line naming the subcommand for anything else, so a session cannot reach the network through it. [where: scripts/bench/shims/gh, scripts/bench/test_gh_shim.py] [feature: bench-harness] [proof: an agent runs the shim's pr create with only --title, --base and --body-file in a scratch git repository on a branch and sees one record with that branch as head and a URL, runs pr list and sees it, and runs gh api and sees exit 1 naming api] [parallel-safe]
- R3: `scripts/bench/session.py` must give a function that drives one session: it starts the program with the flags of D3 from one constant, the prompt, a new session id and a per-call budget, then while the last result text of a call does not end with a last non-empty line `DONE`, gets a reply from `scripted_user.py` with the task's answers and resumes the session with it, up to 8 replies; it must sum each call's `total_cost_usd` and token counts, give each call the budget minus the cost spent so far, and end the session before a reply when nothing is left; it must save each call's stream-json lines to `turn-<n>.jsonl` in the out folder; and it must return the end (`done`, `reply-cap`, `budget` or `error`), the void reason for an error end (`turn-timeout`, `session-error`, `no-result` or `no-cost`, as D5 and D14 say), the replies, the summed cost and tokens, the session id and the first init event's skill list (or a mark that it had none). [where: scripts/bench/session.py, scripts/bench/test_session.py] [feature: bench-harness] [proof: an agent drives the fake claude with a script that asks once and then ends with DONE and sees end done, 1 reply, the summed cost of both turns, a second call whose argv holds --resume, the session id and a budget lower by the first turn's cost, and the appended system prompt line on both calls; drives a script that never says DONE and sees end reply-cap after 8 replies; drives one whose first turn costs the whole budget and sees end budget with no second call; drives one that sleeps past a 2 s timeout and sees end error, turn-timeout; and drives one with exit 1, one with no result event and one with no cost and sees session-error, no-result and no-cost] [after: R1]
- R4: `scripts/bench/isolate.py` must give functions that make an isolated home in a run folder with a staged skills folder copied into `<home>/.claude/skills/` (nothing for none); build the session environment from an allowlist (PATH with the shims folder first, LANG, LC_ALL, TERM, TMPDIR, and the API key only when the caller's environment sets it) plus HOME and CLAUDE_CONFIG_DIR set to the isolated home and `BENCH_PR_LOG`; hash the real home (the caller's HOME, or `BENCH_REAL_HOME` when it is set) as the depth-2 listing of `.claude/skills` and `.agents/skills` plus the contents of `.claude/settings.json`, `.claude/CLAUDE.md` and `.agents/.skill-lock.json`; and check an arm as D4 says, giving `arm-mismatch`, `init-no-skills` or none; and the API key's value must never be written to a file or printed. [where: scripts/bench/isolate.py, scripts/bench/test_isolate.py] [feature: bench-harness] [covers: ArmKind.skills x isolate, ArmKind.none x isolate] [proof: an agent makes a home from a staged folder and sees the eight skills under its .claude/skills, makes one for none and sees no skills; builds an environment with a planted key and a planted other variable and sees the key passed and the other variable gone, and no file in the run folder holding the key; changes a skill listing under a scratch BENCH_REAL_HOME and sees the hash change, and touches its history.jsonl and sees it unchanged; and checks an init list of the eight names plus a built-in, one of seven names, and no list, and sees none, arm-mismatch and init-no-skills] [parallel-safe]
- R5: `scripts/bench/bench.py run <task> --arm <name> --skills <staged folder|none> --out <run folder> --max-budget-usd <x> [--model <m>] [--claude <program>] [--turn-timeout <s>] [--dry-run]` must refuse (exit 2, naming the option) a budget that is missing, not above 0 or above 10, an out folder that is not empty, or one whose real path is inside the work tree that holds bench.py; make the isolated home with R4; prepare the task's workdir in the run folder and record the branch it is on as `working_branch`; hash the real home; drive the session with R3 in the workdir; hash the real home again; build the solution folder (`tree/` from the workdir without `.git`, and `pr.json` with `count` the number of PR log records, the `base`, `head` and `body` of the last record, and `working_branch`); grade it with `check`; and write `<run folder>/run.json` with the task, the arm, the outcome share from `CHECKS_RESULT` (0 for end reply-cap), each check line, the end, the replies, the interventions (replies minus the gate floor, at least 0), the cost and tokens, the session id, and `void`: null, or the first of the session's void reason, `init-no-skills` or `arm-mismatch` from R4, `real-home-changed`, and `check-error` when check exits 2; and print `RUN: <task> <arm> outcome=<o> end=<end> replies=<n> cost=<usd|null> void=<reason|no> <run folder>`. With `--dry-run` it must print the first call's argv and the environment names it would use and start nothing. [where: scripts/bench/bench.py, scripts/bench/test_launch.py] [feature: bench-harness] [covers: ArmKind.skills x run, ArmKind.none x run] [proof: an agent stages HEAD and runs bench.py run t1 with the fake claude and a script that asks one question, then writes the good solution's files on a new branch, opens a PR with the shim using only --title, --base and --body-file, and ends with DONE, and sees outcome=1 end=done replies=1 void=no and a run.json with the summed cost; runs it with a script whose init lists other skills and sees void=arm-mismatch; runs it with --skills none and an init with no factory skills and sees void=no; runs it with a script that writes a skill folder into BENCH_REAL_HOME and sees void=real-home-changed; runs it with a budget of 11 and sees exit 2; and runs --dry-run and sees the argv with the appended system prompt line and no session] [after: R1, R2, R3, R4]
- R6: `scripts/bench/bench.py collect <runs folder> <results file>` must read every `run.json` under the runs folder, write the non-void runs as the JSON list that `stats.py` reads (task, arm, outcome), print one `VOID: <run folder> <task> <arm> <reason>` line per void run, and print `COLLECT: <n> runs, <v> void, cost=<total usd> over <k> records with cost`; it must exit 2 naming the file for a `run.json` that cannot be read, and exit 3 when any run is void, so that a void run is never dropped silently. [where: scripts/bench/bench.py, scripts/bench/test_collect.py] [feature: bench-harness] [proof: an agent writes three run records, one void, runs bench.py collect and sees one VOID line, a COLLECT line with 3 runs and 1 void, exit 3 and a results file with two runs that stats.py reads; then runs it on the two non-void records alone and sees exit 0] [after: R5]
- R7: `scripts/gates/test_gates.sh` must run `scripts/bench/test_stats.py`, `test_scripted_user.py`, `test_bench_cli.py`, `test_fake_claude.py`, `test_gh_shim.py`, `test_session.py`, `test_isolate.py`, `test_launch.py` and `test_collect.py`, each failing the self-test when it fails, beside the `test_bench.py` run it has; the `bench.py` docstring must give every exit code of every command, including `check`'s exit 2; and `scripts/bench/README.md` must describe the run and collect commands, the run record, every end and void reason, the dry-run option, the spike checks of D3, and the scripted user's last non-empty line. [where: scripts/gates/test_gates.sh, scripts/bench/README.md, scripts/bench/bench.py] [feature: bench-harness, factory-status-gate] [proof: an agent runs make gate-selftest and sees a PASS line for each of the 10 bench suites, then breaks one assertion of test_collect.py in a scratch copy of the repository and sees the self-test fail naming that suite] [after: R6]
- R8: `scripts/ab-validate.py` must add a `SINCE_LAUNCHER` constant that names the commit that first added this spec to the base branch, and rows labelled `scripts (bench)`: the launcher runs t1 end to end with the fake claude (absent on the baseline, outcome 1 and void no on the head), collect reports a void run (absent on the baseline, exit 3 and one VOID line on the head), and the bench suites in the gate self-test (the count of bench suites that test_gates.sh runs: 1 on the baseline, 10 on the head), each with its entry in the check-label map; the sibling row tests that fix the order of the A/B checks must accept a new check at the end; and a full `make ab-validate` on the merged run branch must print `AB_RESULT: PASS`. [where: scripts/ab-validate.py, scripts/test_ab_launcher_rows.py, scripts/test_ab_pins_monitor_rows.py, scripts/test_ab_bench_briefs_rows.py] [feature: ab-validate] [proof: an agent runs make ab-validate on the merged run branch and sees three IMPROVED rows from this change, 0 UNPROVEN, 0 WORSE and AB_RESULT: PASS] [after: R7]
- R9: `CLAUDE.md`'s `scripts/bench/` paragraph must say that `bench.py run` starts one session with an isolated home and a session budget of at most $10, that every test uses the fake claude, that `collect` reports every void run, and that the first real run is the owner's spike. [where: CLAUDE.md, scripts/test_bench_guide.py] [feature: ab-validate] [proof: an agent reads the paragraph and sees each of the four facts] [after: R7]

## Acceptance criteria

- AC1 (R1): The fake claude's tests pass: turns in order, the init skills from the config folder, the turn's commands, the cost, the argv log, and exit 2 with no turn left. [cmd: {python} scripts/bench/test_fake_claude.py]
- AC2 (R2): The gh shim's tests pass: a PR record with the head from the current branch, list and view, and exit 1 for another subcommand. [cmd: {python} scripts/bench/test_gh_shim.py]
- AC3 (R3): The session driver's tests pass: one reply then DONE, the shrinking budget, the appended line on every call, the reply cap, the budget end, the timeout and the three error ends. [cmd: {python} scripts/bench/test_session.py]
- AC4 (R4): The isolation tests pass: the home for both arm kinds, the allowlist, the key never in a file, the scoped real-home hash, and the arm check. [cmd: {python} scripts/bench/test_isolate.py]
- AC5 (R5): The launcher's tests pass: an end-to-end t1 run with one reply, the arm checks, the real-home check, the budget refusals and the dry run. [cmd: {python} scripts/bench/test_launch.py]
- AC6 (R5): The bench self-test still passes. [cmd: {python} scripts/bench/test_bench.py]
- AC7 (R6): The collector's tests pass: the results file, the VOID lines, exit 3 for a void run and exit 2 for an unreadable record. [cmd: {python} scripts/bench/test_collect.py]
- AC8 (R7): The gate self-tests pass with every bench suite in them. [cmd: sh scripts/gates/test_gates.sh]
- AC9 (R8): The new rows' tests pass. [cmd: {python} scripts/test_ab_launcher_rows.py]
- AC10 (R8): The ab-validate self-test still passes. [cmd: {python} scripts/ab-validate.py --self-test]
- AC11 (R9): The repo-guide test passes. [cmd: {python} scripts/test_bench_guide.py]

## Open questions
