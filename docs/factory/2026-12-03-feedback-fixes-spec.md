# Spec: guardrails from the ontology-chain run

## Problem

The ontology-chain run (PR #140) finished green, but its feedback log
(`docs/factory/feedback/2026-12-03-ontology-chain-run-log.md`) shows four gaps that an unattended
run cannot see for itself.

1. Installed skills go stale. On 2026-12-03 the installed planner was 2.8.1 and forge 1.1.1
   while `main` had 2.10.0 and 1.2.0. An unattended plan would have skipped gate-plan, and no
   tool said so. Installed skills are plain copies in `~/.agents/skills`, and nothing compares
   them with the repository that holds their source.
2. Spec decisions and requirements made claims about existing code that nobody ran. D15 stated
   the cell form wrongly, D14 named the wrong redo bound, the chain's R6 assumed a command that did not
   exist, and its R8 asked for a version that three pinned files contradicted. Executors and
   reviewers caught each one, at the cost of a decision round or a repair.
3. A version bump leaves pins behind. The chain's R8 bumped factory-conductor to 1.8.0, but
   `test_conductor_docs.py`, `conductor.py` and `ledger.py` pin the version and were not in the
   where list, so the task could not pass as written.
4. A planner cannot time one candidate command. gate-plan's `--time` needs a plan, so the 461 s
   whole-skill conductor gate was found only by timing it by hand.

## Users

- The owner, who approves a plan and a grant and must not get a plan built on stale tools.
- The planner agent in spec-first-planning, which writes the spec, the plan and the grant.
- An executor or reviewer, who today finds the planner's wrong claims the hard way.

## Goals

- The planner warns, and unattended mode refuses, when it runs in a repository whose default
  branch holds a newer version of an installed skill.
- An unattended decision that cites an existing repository file names the command that shows
  its claim.
- An unattended requirement that bumps a skill's version lists every file that pins the old
  version.
- gate-plan times one or more commands with no plan.

## Non-goals

- A staleness check for a repository that holds no skill source (an ordinary project): the
  check has nothing to compare with, and house style forbids network.
- A staleness check by an installed copy that is older than the check itself: that copy does
  not have the code.
- Running decision checks inside `spec_lint.py`: the linter stays static; gate-plan `--cmd`
  runs them.
- Feature-file (recipe) fixes and the `drive.py` task-plan fixture: they go in the attended
  prep commit the owner reviews (D3).
- Catching a requirement that assumes a command or surface that does not exist: it stays a reviewer check (D12).
- Changing what conductor `init` reports: only its docs change (D4).
- The other ranked fixes in the feedback report (cells union, `brief verifier` slots, the
  table gate, faster conductor suites): each is its own change.

## Constraints

- B1 [goal]: An unattended spec or grant is refused while an installed skill whose source the
  repository holds is older than that skill on the default branch.
- B2 [invariant]: A spec with no stale skill, no cited path and no version bump gets the same
  lint result as before this change.
- B3 [goal]: Before a run, every decision's claim about existing code has a command an agent
  can run, and every pin of a bumped version is in a where list.
- T1 [invariant]: No new dependency; stdlib-only Python, offline, as the house style requires.
- T2 [invariant]: The installed-skill check reads only local files and local git refs; with no
  default-branch ref it prints a NOTE and never refuses.
- T3 [boundary]: Every verify command in this plan finishes in under 300 s on the base; `make
  gate-skill SKILL=factory-conductor` (461 s) is not a verify command.
- T4 [invariant]: The `contract_check.py` copies stay byte-identical to the reference.
- S1 [invariant]: No task in the run edits a file under `.claude/skills/verify-agent-skills/features/`.
- O1 [goal]: The planner, forge and conductor docs describe the new checks, and each new BCP 14
  keyword sentence has a register row.
- U1 [invariant]: Each new finding names the skill, file or decision, and says what to do next.

## Required truths

- RT1 [SPECIFICATION_READY]: spec_lint compares each installed skill whose source the repo holds with the default branch, warns when the installed copy is older, refuses in unattended mode, and skips with a NOTE when there is no ref. (parent: OUTCOME; maps_to: B1, B2, T1, T2, U1; reqs: R1, R2; confidence: 0.8; check: {python} spec-first-planning/assets/test_installed_check.py)
- RT2 [SPECIFICATION_READY]: spec_lint fails an unattended decision that cites an existing repo file without a `[checked: ...]` command, and checks the command's form. (parent: OUTCOME; maps_to: B2, B3, U1; reqs: R3; confidence: 0.8; check: {python} spec-first-planning/assets/test_spec_checked.py)
- RT3 [SPECIFICATION_READY]: spec_lint fails an unattended version bump whose old-version pins are outside every where list. (parent: OUTCOME; maps_to: B2, B3, U1; reqs: R4; confidence: 0.75; check: {python} spec-first-planning/assets/test_spec_pins.py)
- RT4 [SPECIFICATION_READY]: gate-plan `--cmd` times commands with no plan, under the same command rule and cap. (parent: OUTCOME; maps_to: B3, T1, T3; reqs: R5; confidence: 0.85; check: {python} verification-skill-forge/assets/test_gate_plan_cmd.py)
- RT5 [SPECIFICATION_READY]: The docs describe the new checks and the conductor's one-problem-per-task init report, and the new guardrails have A/B rows that move. (parent: OUTCOME; maps_to: O1, S1, T4; reqs: R6, R7, R8, R9; confidence: 0.75; check: {python} scripts/ab-validate.py --self-test)

## Tensions

- TN1 [trade_off]: Comparing with the working tree catches more, but refuses every run on an unmerged branch whose skills are newer than the installed copies. (between: B1, B2; status: resolved; strategy: Accept; decision: D2)
- TN2 [trade_off]: Running decision checks in the linter proves claims at lint time, but makes a static linter run code. (between: B3, T1; status: resolved; strategy: Partition; decision: D6)
- TN3 [resource_tension]: The three skills' docs, the BCP 14 register and `scripts/ab-validate.py` are edited by several tasks. (between: O1, T3; status: resolved; strategy: Partition)

## Solution options

- OPT-A: Three static spec_lint checks (installed staleness, decision checks, version pins), one gate-plan `--cmd` mode, and docs; the run edits code only. (complexity: Medium; reversibility: TWO_WAY; satisfies: RT1, RT2, RT3, RT4, RT5)
- OPT-B: A `make installed-check` target and planner guidance in prose. (complexity: Low; reversibility: TWO_WAY; satisfies: RT5)
- OPT-C: A new "spec-audit" tool that runs every claim's command before a grant. (complexity: High; reversibility: TWO_WAY; satisfies: RT1, RT2, RT3, RT4, RT5)

Recommended: OPT-A. It is the lowest-complexity option that satisfies every required truth; OPT-B leaves B1 and B3 to an agent's reading, and OPT-C duplicates gate-plan's runner.

## Iterations

- I1: Drafted from the feedback report and the owner's answers; read spec_lint's decision grammar and the absence of any version or pin check, gate_plan's `timing` and `time_command`, contract_check's `skill_roots` and `iter_skills`, conductor's `plan_tier_problems` and `plan_cell_problems` (one problem per bad task; tiers stop init before cells), and `touched_features` (a declared feature needs a map entry). Grepped every pin of the current versions. Confirmed that no `make gate` check runs tests under `.claude/skills/verify-agent-skills/scripts/`, so the `drive.py` fixture moved to the prep commit.
- I2: Applied the advisor's review (and gate-plan: R2 declares pipeline-tick, whose anchors include write_grant.py; R5 names gate-plan's positional plan argument): R3 now triggers on backticked names found in tracked code, replayed on the chain spec's D14 and D15 (D12); R1 reads only user and plugin roots with an override, so repo suites stay machine-independent (D13), and names the installed path; R2 covers the grant; R4 fires only on an upward bump; the Ontology section models the comparison; D9 and D11 reworded.

## Verification

Verify skill: .claude/skills/verify-agent-skills

## Decisions

- D1: Scope? -> The four fixes the owner chose from the feedback report: an installed-skill staleness check, a "checked against code" rule for decisions (with the version-pin lint as the agent's proposal), gate-plan `--cmd`, and recipe fixes with a task-plan fixture helper; run unattended (source: owner, 2026-12-03: "spec the top feedback fixes after this run", "do it unattended")
- D2: Staleness comparison? -> Compare each installed copy with the default branch (`origin/main`, else `main`), offline; refuse in unattended mode only when the installed copy is older; WARN otherwise; NOTE and no verdict when no such ref exists (source: owner, 2026-12-03, "Main, older only"; ref fallback: advisor)
- D3: Recipe fixes? -> An attended prep commit the owner reviews, each changed expectation taken from a fresh capture of the tool; the run edits no feature file (source: owner, 2026-12-03, "Prep commit")
- D4: Conductor init report? -> Keep one problem per bad task and document it, including that a tier problem stops init before cells are checked (source: owner, 2026-12-03, "Fix the docs")
- D5: Base branch? -> `factory/feedback-fixes-work`, cut from `factory/ontology-chain-work` after #140 merged (source: owner, 2026-12-03, "Stack on chain")
- D6: Where do decision checks run? -> `spec_lint` checks only that a `[checked: <argv>]` hint exists and parses under the `[cmd: ...]` rule; the planner runs it with `forge.py gate-plan --time --cmd` and records the exit code (source: advisor) [checked: git grep -n -w -F -e spec_lint -- .claude/skills/verify-agent-skills/scripts/drive.py]
- D7: Staleness scope? -> Every installed skill whose source directory the repository holds, matched by frontmatter name, not only the planner: a planner-only check would not have seen forge 1.1.1 against 1.2.0, and gate-plan lives in forge (source: agent, on the advisor's question)
- D8: Version compare? -> Numeric per dotted part, so 2.10.0 is newer than 2.9.0; an unparsable version gives a NOTE, not a refusal (source: advisor)
- D9: Which copies run this plan? -> The copies installed from `main` at grant time, not reinstalled during the run; the grant summary states their versions. #141 merged before the grant, so these are 2.11.0, 1.3.0 and 1.8.0, reinstalled from `main` on 2026-12-03: T1 and T2 carry `cells` from the Ontology section, and the spec uses no `[checked: ...]` hint (source: owner, 2026-12-03, "Main, older only"; wording: advisor; versions updated after the owner reported #141 merged)
- D10: Versions? -> spec-first-planning 2.12.0, verification-skill-forge 1.4.0, factory-conductor 1.8.1, each with every pin of the old version in its where list (source: agent)
- D11: Budget? -> As the ontology-chain run: max_parallel 2, max_repairs_per_task 2, wall clock 1440 min; the owner confirms it in the grant summary (source: agent, assumed from the chain run's answer)
- D12: Which decisions does the checked rule catch? -> Backticked names found in tracked non-Markdown files, so the chain spec's D14 (`evidence-failed`) and D15 (`parse_cell`) both fail without a command; a requirement that assumes a missing command (R6 in the chain spec) is not caught and stays a reviewer check (source: advisor, on replaying the rule) [checked: git grep -n -w -F -e evidence-failed -e parse_cell -- factory-conductor/assets/conductor.py .claude/skills/verify-agent-skills/scripts/verify_evidence.py]
- D13: Machine isolation? -> The installed check reads only user and plugin roots, never the repository, and `SPEC_LINT_SKILL_ROOTS` overrides them (empty turns the check off), so suites, evals and A/B probes stay independent of this machine's installs (source: advisor) [checked: git grep -n -w -F -e SPEC_LINT_SKILL_ROOTS -- scripts/ab-validate.py]

## Ontology

- TERM InstalledCopy: how an installed skill's version compares with the same skill on the repository's default branch (identity: frontmatter name; values: older | current | unknown; standard: none)
- VARSET InstalledCopy: older, current, unknown over lint, unattended, grant
- INV1: An `unknown` comparison (no default-branch ref, an unparsable version, no installed copy) never refuses on any surface (terms: InstalledCopy; kind: completeness; reqs: R1)

## Requirements

- R1: `spec_lint.py` must, when the spec sits in a git repository, compare each installed skill whose frontmatter name matches a top-level skill directory of the repository's default branch (`origin/main`, else `main`, read with `git show`) by its frontmatter `metadata.version`, numerically per dotted part, reading installed skills only from the user and plugin roots of `contract_check.skill_roots` (or the directories in `SPEC_LINT_SKILL_ROOTS` when that variable is set) and never from a directory inside the repository; it must print `STALE: <name> installed <v> at <path> is older than <ref> <v>; reinstall it from the repository` and exit 0 when the installed copy is older, fail with the same text under `--unattended`, print one `NOTE:` and no finding when the comparison is unknown, print nothing when the copy is current, and skip the whole check when `SPEC_LINT_SKILL_ROOTS` is set to the empty string. [where: spec-first-planning/assets/spec_lint.py, spec-first-planning/assets/installed_check.py, spec-first-planning/assets/test_installed_check.py] [feature: spec-hints] [covers: InstalledCopy.older x lint, InstalledCopy.current x lint, InstalledCopy.unknown x lint, InstalledCopy.older x unattended, InstalledCopy.current x unattended, InstalledCopy.unknown x unattended] [proof: an agent runs spec_lint --unattended on a spec in a scratch repo whose main holds a skill at 2.10.0 while SPEC_LINT_SKILL_ROOTS names a directory holding 2.9.0, sees the STALE FAIL with the installed path, installs 2.10.0 there and sees LINT_RESULT: PASS] [parallel-safe]
- R2: `write_grant.py` must refuse a grant with the STALE line when an installed skill is older, and grant as before when it is current or unknown, because it runs the unattended lint. [where: spec-first-planning/assets/write_grant.py, spec-first-planning/assets/test_write_grant_stale.py] [feature: grant-check, pipeline-tick] [covers: InstalledCopy.older x grant, InstalledCopy.current x grant, InstalledCopy.unknown x grant] [proof: an agent runs write_grant on a scratch spec with a stale SPEC_LINT_SKILL_ROOTS copy, sees REFUSED naming the STALE skill, updates the copy and sees GRANT:] [after: R1]
- R3: `spec_lint.py --unattended` must fail a decision that cites, in backticks, a name that occurs in a tracked file of the repository other than the spec itself and other than Markdown (found with `git grep -F`; for a dotted name, its last part), unless the decision ends with `[checked: <argv>]` after its source; it must check that command under the same rule as `[cmd: ...]`, accept the hint in every mode, and name the decision and the cited name in the FAIL line. [where: spec-first-planning/assets/spec_lint.py, spec-first-planning/assets/test_spec_checked.py] [feature: spec-hints] [proof: an agent lints an unattended spec holding the ontology-chain spec's D14 and D15 text in a scratch copy of the repository, sees one FAIL each (D14 names `evidence-failed`, D15 names `parse_cell`), adds a checked command to each and sees PASS] [parallel-safe]
- R4: `spec_lint.py --unattended` must, for a requirement that says a skill's `SKILL.md` must carry a version newer than the one that `SKILL.md` holds now, find each file under that skill's directory that holds the skill's current version as a quoted string and is not in any requirement's where list, and fail naming the requirement, the version and each file. [where: spec-first-planning/assets/spec_lint.py, spec-first-planning/assets/test_spec_pins.py] [feature: spec-hints] [proof: an agent lints an unattended spec that bumps a scratch skill whose test file pins the old version, sees the FAIL naming that file, adds it to the where list and sees PASS, then sees no finding once the scratch skill already carries the new version] [after: R3]
- R5: `forge.py gate-plan --time --cmd <command>` (repeatable, in place of the positional plan argument) must time each command in a temporary clone of the committed head under the same command rule, `{python}` substitution, cap and kill as a plan's commands, print one `TIME: - <seconds>s <command> (exit <n>)` line each and `GATE_PLAN: PASS` or `FAIL`, fail a command that breaks the command rule or reaches the cap, and refuse `--cmd` together with a plan argument, or without `--time`, with exit 2. [where: verification-skill-forge/assets/gate_plan.py, verification-skill-forge/assets/forge.py, verification-skill-forge/assets/test_gate_plan_cmd.py] [feature: gate-plan, forge-feature-map] [proof: an agent times a fast command and a sleep past a 1 s cap with --cmd and sees a TIME line each and the cap FAIL, then sees exit 2 for --cmd with a plan argument] [parallel-safe]
- R6: spec-first-planning `SKILL.md`, `README.md` and `references/spec-format.md` must describe the staleness check, the `[checked: ...]` decision hint and the version-pin check, and say to run each decision's checked command with gate-plan `--cmd`; `SKILL.md` must carry 2.12.0 and every pin of 2.11.0 must move with it. [where: spec-first-planning/SKILL.md, spec-first-planning/README.md, spec-first-planning/references/spec-format.md, spec-first-planning/references/unattended.md, spec-first-planning/references/spec-template.md, spec-first-planning/assets/spec_to_tasks.py, spec-first-planning/assets/test_spec_to_tasks.py, spec-first-planning/assets/test_gate_plan_call.py, spec-first-planning/assets/test_spec_cells.py, spec-first-planning/assets/test_fixes_docs.py, docs/rfc2119/2026-09-19-classification.md] [feature: spec-hints] [proof: an agent reads the planner docs, sees the three checks, sees version 2.12.0, and runs make bcp14 and sees PASS] [after: R1, R2, R3, R4]
- R7: verification-skill-forge `SKILL.md`, `README.md` and `references/gate-plan.md` must describe gate-plan `--cmd`; `SKILL.md` must carry 1.4.0 and every pin of 1.3.0 must move with it. [where: verification-skill-forge/SKILL.md, verification-skill-forge/README.md, verification-skill-forge/references/gate-plan.md, verification-skill-forge/assets/test_cells_docs.py, verification-skill-forge/assets/test_gate_plan_docs.py, verification-skill-forge/assets/test_cmd_docs.py, docs/rfc2119/2026-09-19-classification.md] [feature: gate-plan] [proof: an agent reads the forge docs, sees --cmd, sees version 1.4.0, and runs make bcp14 and sees PASS] [after: R5, R6]
- R8: factory-conductor `SKILL.md` and `references/run-protocol.md` must say that `init` reports one problem for each bad task and that a tier problem stops `init` before cells are checked; `SKILL.md` must carry 1.8.1 and every pin of 1.8.0 must move with it. [where: factory-conductor/SKILL.md, factory-conductor/README.md, factory-conductor/references/run-protocol.md, factory-conductor/assets/conductor.py, factory-conductor/assets/ledger.py, factory-conductor/assets/test_conductor_docs.py, factory-conductor/assets/test_cells_docs.py, docs/rfc2119/2026-09-19-classification.md] [feature: conductor-evidence-gate, reentry-timer, conductor-review-brief] [proof: an agent reads the conductor docs, sees the one-problem-per-task rule, runs init on a plan with two bad cells in one task and one bad tier field and sees exactly the documented lines] [after: R7]
- R9: `scripts/ab-validate.py` must add a `SINCE_FEEDBACK_FIXES` constant and rows for: spec_lint refusing a stale installed skill (PASS on the baseline), spec_lint failing a decision that cites a file without a checked command (PASS on the baseline), spec_lint failing an unlisted version pin (PASS on the baseline), and gate-plan timing a `--cmd` command (a usage error on the baseline), each labelled with the skill's directory name. [where: scripts/ab-validate.py, scripts/test_ab_feedback_fixes_rows.py] [feature: ab-validate] [proof: an agent runs make ab-validate and sees four IMPROVED rows from this change, 0 UNPROVEN, 0 WORSE and AB_RESULT: PASS] [after: R1, R2, R3, R4, R5]

## Acceptance criteria

- R1: A stale installed skill gives STALE and exit 0, and a FAIL under --unattended; an equal or newer one gives nothing; no ref gives one NOTE. [cmd: {python} spec-first-planning/assets/test_installed_check.py]
- R1: The existing lint suite still passes. [cmd: {python} spec-first-planning/assets/test_spec_lint.py]
- R2: write_grant refuses a stale install and grants a current or unknown one. [cmd: {python} spec-first-planning/assets/test_write_grant_stale.py]
- R2: The existing grant suite still passes. [cmd: {python} spec-first-planning/assets/test_write_grant.py]
- R3: A decision citing a name found in tracked code without [checked: ...] fails under --unattended (the D14 and D15 fixtures included), passes with it, and a bad command fails. [cmd: {python} spec-first-planning/assets/test_spec_checked.py]
- R4: A version bump with an unlisted pin fails, naming each file; with the files listed it passes; a skill that already carries the target version gives no finding. [cmd: {python} spec-first-planning/assets/test_spec_pins.py]
- R5: --cmd times each command, fails the cap and the command rule, and refuses a plan argument and a missing --time. [cmd: {python} verification-skill-forge/assets/test_gate_plan_cmd.py]
- R5: The existing gate-plan timing suite still passes. [cmd: {python} verification-skill-forge/assets/test_gate_plan_time.py]
- R6: The planner docs name the three checks and the --cmd step; SKILL.md says 2.12.0. [cmd: {python} spec-first-planning/assets/test_fixes_docs.py]
- R6: The planner's own gate passes. [cmd: make gate-skill SKILL=spec-first-planning]
- R7: The forge docs name --cmd; SKILL.md says 1.4.0. [cmd: {python} verification-skill-forge/assets/test_cmd_docs.py]
- R7: The forge's own gate passes. [cmd: make gate-skill SKILL=verification-skill-forge]
- R8: The conductor docs state the one-problem-per-task rule; the version pins say 1.8.1. [cmd: {python} factory-conductor/assets/test_conductor_docs.py]
- R8: The cells docs suite still passes. [cmd: {python} factory-conductor/assets/test_cells_docs.py]
- R8: The BCP 14 register check passes. [cmd: make bcp14]
- R9: `SINCE_FEEDBACK_FIXES` and the four rows exist, and each probe gives the head value on the head tree. [cmd: {python} scripts/test_ab_feedback_fixes_rows.py]
- R9: The A/B self-test passes with the new rows. [cmd: {python} scripts/ab-validate.py --self-test]

## Open questions
