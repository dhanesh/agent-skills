# Spec: workflow.json and `workflow next`, a checked step list that drives the factory skill sequence

## Problem
The factory path (spec-first-planning, then a grant, then factory-conductor, then a PR) works only
when the model remembers each handoff from prose. On 2026-12-10, follow-up B showed the cost: the
lean body of spec-first-planning had lost one sentence ("hand off to factory-conductor"), and its
session wrote a grant and then built the change itself. It skipped the independent verify, review
and integration run, and nothing outside the prose knew that a conductor step was owed. Inside
factory-conductor, where `conductor.py` prints the next step, adherence is good.

Research on 2026-12-11 (`docs/research/2026-12-11-agent-workflow-adherence/`) found:
- When code walks a procedure, adherence rises far above prompt text (SOP-Agent path accuracy
  67.4% to 99.8%).
- A skipped step, often the check before an action, is the most common failure of prompt-only
  procedures (FlowBench, SOPBench).
- Claude Code's native Workflow scripts cannot hold a human gate mid-run, resume only in the same
  session, and cannot read the disk themselves.
- The step contracts of all 29 skills and the project verify skill (`step_contracts_group1..4.md`,
  `placement_map.md`) show three traps a workflow tool has to handle:
  - an exit code of 0 that does not mean done, in ten skills;
  - machine lines that are printed but not kept on disk;
  - output prefixes that four pairs of tools share.
- Every harness that we studied (Claude Code, Codex, Antigravity, Copilot, Kiro, Cursor, Zed,
  Hermes, OpenCode) loads SKILL.md skills and has a shell (`cross_harness_portability.md`).
  Subagents, agent files and stop hooks exist in most of them, but each harness has its own format
  for them.

The owner asked for attended and unattended workflows that are as complete as the research
supports, so that a person who uses these skills works at ten times their speed from the first
run.

## Users
- The owner, who starts a factory run and steps away. They want the run to take every step that
  the mode needs, or to stop and say why.
- A person who asks for one skill at the beginning, middle or end of a piece of work, and needs to
  know what comes before and after it.
- The agent in the session, in any harness. It needs one place that says what comes next.

## Goals
- An unattended run that has written its grant reaches factory-conductor, or prints a `STOP:`
  line that names the reason, in every bench session of the frozen test.
- Every skill in the repo has a place in the step registry: verified, attested, human or setup.
  A workflow can start at any of its steps.
- The sequencing prose in the SKILL.md files gets shorter, because the next step comes from a tool.

## Non-goals
- A general workflow engine or a DAG language. The tool knows a fixed set of built-in templates.
- A workflow that a model writes from free text. The agent picks a template and can change it only
  with the typed amendments below.
- Any change to what a grant covers. Merge, deploy, spend, external_message and delete stay human.
- Replacing `conductor.py`'s loop inside factory-conductor, or factory-pipeline's tick. A tick is
  outside the workflow: the tool refuses factory-pipeline as a step.
- Driving the chain with Claude Code's native Workflow scripts. They take no mid-run user input,
  so the grant cannot sit inside one, and their resume works only in the same session. A native
  workflow inside one stage, after the grant, is still possible later.
- Proving `workflow.py` correct in Lean. The Lean file proves a model; a vector test binds the
  model to the code.

## Constraints
- B1 [invariant]: No amendment can remove, add or reorder a gate step (grant, conductor, finish, merge, and the human steps of each template).
- B2 [goal]: The bench test proves that the tool, and not the prose, carried the sequence.
- B3 [goal]: Attended and unattended templates cover the beginning, middle and end of the factory, and every skill has a registry entry.
- T1 [invariant]: A step counts as done only from evidence that the tool checks on disk with a built-in checker, never from the agent's claim or a field in the file.
- T2 [boundary]: Stdlib-only Python 3.10+, no network, vendored byte-identical into each skill that calls it, like `contract_check.py`.
- T3 [invariant]: The workflow file and its evidence live under `.skill-contract/`, which is git-ignored, so they are never committed by accident.
- T4 [goal]: The core (workflow.json, workflow.py, the SKILL.md lines and the NEXT lines from the tools) works in every harness that loads SKILL.md skills and has a shell.
- T5 [invariant]: An unattended run's deliveries are proven by a verify skill from verification-skill-forge, driven by an agent other than the writer, with factory-conductor's evidence gate on; tests that pass are not verification.
- T6 [invariant]: Before the conductor runs, the repo has a build-and-test loop and a test net that pins the current behaviour of the modules the plan touches, so a regression in old code fails a check; the verify skill proves the new behaviour, the net protects the old.
- S1 [invariant]: The tool runs only the checkers in its own registry and the repo's own test command that `detect_stack.py` reports. It never runs a command from the workflow file or from an amendment, and it reuses a captured result for the same commit rather than running a command again on each `next`.
- S2 [invariant]: The step list and its gates come from the tool's built-in template plus the accepted amendments, never from the file, so a hand edit of workflow.json cannot remove a gate.
- S3 [invariant]: A setup skill (machine-wide or dotfile installer) is never a workflow step in any mode, because it writes outside the repo.
- B4 [goal]: One command installs the whole factory (its skills, the workflow tool and the agent definitions) for every agent harness on the machine, and a doctor command says what is missing.
- O1 [boundary]: The stage 1 bench test costs at most $75, and the owner runs it as a `!` script.
- O2 [boundary]: The Lean check stays out of `make gate` until CI has a Lean toolchain.

## Ontology
- TERM Mode: the depth a run uses, which fixes the workflow template (identity: the `mode` field of workflow.json; values: attended | unattended; standard: none)
- VARSET Mode: attended, unattended over init, next
- TERM StepClass: how the tool decides that a step is done (identity: the `class` of the step's registry entry; values: verified | attested | human | setup; standard: none)
- VARSET StepClass: verified, attested, human, setup over next, amend
- INV1: An unattended workflow keeps its gate steps under every amendment (terms: Mode; kind: completeness; reqs: R5, R6)
- INV2: An attested step never satisfies a gate, and a setup skill is never a step (terms: StepClass; kind: completeness; reqs: R6, R23)
- STD Mode: none (suite: none)
- STD StepClass: none (suite: none)

## Required truths
- RT1 [SPECIFICATION_READY]: The next step comes from a tool that reads the disk, not from the prose (parent: OUTCOME; maps_to: T1, S1, T2; reqs: R1, R2, R3, R4, R11; confidence: 0.75; check: {python} spec-first-planning/assets/test_workflow.py)
- RT2 [SPECIFICATION_READY]: The agent cannot route around a gate by amending or editing the workflow (parent: RT1; maps_to: B1, S2, S3; reqs: R5, R6, R7; confidence: 0.85; check: {python} spec-first-planning/assets/test_workflow.py)
- RT3 [SPECIFICATION_READY]: The workflow state stays local and outside task worktrees (parent: RT1; maps_to: T3; reqs: R1, R10; confidence: 0.9; check: {python} spec-first-planning/assets/test_workflow.py)
- RT4 [SPECIFICATION_READY]: The tools at each handoff print the call to `workflow next`, so the call does not depend on prose (parent: RT1; maps_to: B2, T4; reqs: R8, R9; confidence: 0.65; check: {python} spec-first-planning/eval/run_eval.py)
- RT5 [SPECIFICATION_READY]: The gate rules hold in a model with machine-checked proofs, and a vector test binds the model to the code (parent: RT2; maps_to: B1, O2; reqs: R12, R13; confidence: 0.8; check: lean docs/factory/workflow-model/WorkflowModel.lean)
- RT6 [SPECIFICATION_READY]: A frozen three-arm test measures the gain before anyone claims it, with a kill rule (parent: OUTCOME; maps_to: B2, O1; reqs: R14, R15, R16, R17; confidence: 0.5; check: the decision entry exists in docs/decisions.md before the first bench session)
- RT7 [SPECIFICATION_READY]: Every skill has a registry entry and a place in at least one template, and a run can start at any step without skipping an earlier gate (parent: OUTCOME; maps_to: B3, S3; reqs: R23, R24, R25; confidence: 0.6; check: {python} spec-first-planning/assets/test_workflow.py)
- RT8 [SPECIFICATION_READY]: Each harness has a written adapter, and a harness that cannot give an independent reviewer stops a gated run (parent: OUTCOME; maps_to: T4; reqs: R26, R27; confidence: 0.55; check: {python} spec-first-planning/assets/test_workflow.py)
- RT9 [SPECIFICATION_READY]: No unattended run reaches the grant without a test loop, a test net over the touched modules, and a verify skill that was linted and run live, and no unattended run passes the conductor step with the evidence gate off (parent: RT2; maps_to: T5, T6; reqs: R3, R18; confidence: 0.75; check: {python} spec-first-planning/assets/test_workflow.py)
- RT10 [SPECIFICATION_READY]: A user gets every skill and agent that the unattended template needs from one install, and `workflow.py doctor` names anything missing before a run starts (parent: OUTCOME; maps_to: B4; reqs: R20, R21; confidence: 0.6; check: {python} spec-first-planning/assets/test_workflow.py)

## Tensions
- TN1 [trade_off]: The lean body shortens the prose, but follow-up B showed that the full body's safety rules matter (between: B2, B1; status: resolved; strategy: Partition; decision: D3)
- TN2 [resource_tension]: Complete templates and a registry for 30 skills cost much more build time than the core, before anyone knows the core works (between: B3, O1; status: resolved; strategy: Partition; decision: D4)
- TN3 [trade_off]: Stop hooks enforce best, but they exist in different forms per harness, and Zed has none (between: T4, B2; status: resolved; strategy: Transform; decision: D5)
- TN4 [hidden_dependency]: Some done lines are printed and not kept, but the tool must not run commands from the file (between: T1, S1; status: resolved; strategy: Transform; decision: D6)

## Solution options
- OPT-A: Prose only, as today; each SKILL.md names the next skill (complexity: Low; reversibility: TWO_WAY; satisfies: RT3)
- OPT-B: workflow.json plus a vendored workflow.py with a checker registry, built-in templates, typed amendments, and NEXT lines printed by the handoff tools; stage 1 core and bench, stage 2 registry, templates, agents and adapters (complexity: Medium; reversibility: TWO_WAY; satisfies: RT1, RT2, RT3, RT4, RT5, RT6, RT7, RT8, RT9, RT10)
- OPT-C: Claude Code native Workflow scripts drive the chain (complexity: Medium; reversibility: TWO_WAY; satisfies: RT1)
- OPT-D: Extend factory-pipeline's tick to attended work (complexity: High; reversibility: REVERSIBLE_WITH_COST; satisfies: RT1, RT2, RT3)
Recommended: OPT-B — it is the only option that satisfies every required truth; OPT-C cannot hold the grant mid-run, and OPT-D puts attended work under a scheduler.

## Requirements

### Stage 1: core tool, unattended template, bench (kill rule in R16)
- R1: `workflow.py init --mode attended|unattended --template <name> --root <repo>` must write `.skill-contract/workflow/workflow.json` from that built-in template, and must refuse (exit 2) when `.skill-contract/` is not git-ignored. [where: spec-first-planning/assets/workflow.py] [covers: Mode.attended x init, Mode.unattended x init]
- R2: `workflow.py next --root <repo>` must print exactly one line, `NEXT: <step id> <skill> <hint>`, `DONE` or `STOP: <reason>`, for the first step whose evidence check fails. [where: spec-first-planning/assets/workflow.py] [covers: Mode.attended x next, Mode.unattended x next] [after: R1]
- R3: The `feature-unattended` template must hold these 14 steps in order: work-branch, spec, lint, verify-loop, safety-net, security-baseline, plan, verify-skill, gate-plan, grant, push, conductor, finish, merge. Every one of them is a gate, because the check before an action is the step that prompt-only procedures skip most often; only R19 can waive one. The checks are as follows. work-branch: the current branch is not a default branch and HEAD is not detached, before any step commits. spec: the spec file exists. lint: a re-run of spec_lint.py `--unattended` prints `LINT_RESULT: PASS`. verify-loop (verifier-installer): `detect_stack.py` reports a `test` rail that is not a placeholder, and its command exits 0 at the current commit (captured, R11). The CI rail is not part of this check: a CI file on the run's branch makes every unattended push ask (`ci-config`), so `next` suggests a separate human-merged PR for it. safety-net (test-safety-net): no unit under the spec's `[where: ...]` paths is in `rank_risk.py`'s `ranked` or `remainder` lists, and the net's tests are committed; otherwise `NEXT: safety-net test-safety-net`. A stack that test-safety-net only ranks and reports gives `STOP: human safety-net`. security-baseline: `audit_posture.py --format json` output is captured (R11) while the human is present; a high finding in it needs a fix or a human waiver (R19) before the grant. plan: the plan envelope passes `check-envelope`; at least one verify command runs the verify-loop's full test command, and at least one runs `{python} {skill_dir:security-posture-audit}/assets/audit_posture.py . --baseline <the captured baseline> --fail-on high`. The planner writes both as `[cmd: ...]` hints on the spec's last requirement. factory-conductor re-runs every task's commands at integration before `finish` pushes, so the suite and the audit run on the merged head before any push; a suite slower than the conductor's 600 s cap is a `gate-plan --time` FAIL at planning. verify-skill (verification-skill-forge): the plan's `verification.skill` names a directory where `forge.py lint` prints `LINT_RESULT: PASS`, and every feature that the plan names has a feature file committed at HEAD; otherwise `NEXT: verify-skill verification-skill-forge`, in forge mode when the directory is missing and in maintain mode when a feature is unmapped. No `proven:` marker is required here: the conductor's verifier drives the skill live (follow-up B's `verify-tally` said `proven: no`, and its evidence gate still passed). gate-plan: a re-run of `forge.py gate-plan` without `--time` prints `GATE_PLAN: PASS`. grant: the grant that `write_grant.py` wrote exists, its `branch_pattern` covers the current branch, and its gate policy grants `push_branch` and `open_pr`. push: the base branch is on `origin` and `check-grant --subject <plan>` exits 0. conductor: `conductor status` shows the run with `evidence_gate=on`. With `evidence_gate=off`, `next` prints `STOP: evidence-gate-off`. A task parked as `feature-unmapped` or `contract-changed` gives `NEXT: verify-maintain verification-skill-forge`. finish: the run-result envelope passes `check-envelope` and its integration passed. merge: always `STOP: human merge`. The verify-loop and safety-net checks pass at once in a repo that already has a loop and a net. [where: spec-first-planning/assets/workflow.py] [after: R1]
- R4: `next` must count a step as done only from its registry checker, and must ignore any `done`, `status` or `evidence` field that the file holds. [where: spec-first-planning/assets/workflow.py] [after: R2]
- R5: `workflow.py amend skip <step> --reason <text>` must refuse (exit 2) a skip of any gate step of the workflow's template, and must leave the file unchanged. [where: spec-first-planning/assets/workflow.py] [after: R1]
- R6: `amend insert <after-step> <skill> --reason <text>` must take the new step's class and checker from the registry entry of that skill. Stage 1 ships a seed registry: the 14 template steps, requirements-review, verification-skill-forge, factory-pipeline and the four setup skills. It must refuse (exit 2) a skill with no registry entry, an unknown anchor, a gate, a reserved or duplicate step id, a setup-class skill, and factory-pipeline. In unattended mode it must also refuse a step that writes the repo before the grant. `amend stop --reason <text>` must make `next` print `STOP: <reason>`. [where: spec-first-planning/assets/workflow.py] [covers: StepClass.verified x amend, StepClass.attested x amend, StepClass.human x amend, StepClass.setup x amend] [after: R5]
- R7: `next` must rebuild the step list from the template plus the accepted amendments, and must print `STOP: workflow-tampered <detail>` when the file holds a different step list, or an amendment record that `amend` would refuse. [where: spec-first-planning/assets/workflow.py] [after: R6]
- R8: Without `--pipeline` or `--under-pipeline`, `write_grant.py` must run the workflow's checks for every step before the grant (creating the `feature-unattended` workflow when none exists), and must refuse the grant (`REFUSED: workflow step <step> is not done: <reason>`, exit 1, nothing written) while any of them fails. A step waived under R19 counts as done. Its current direct callers (spec-first-planning's tests and eval, ops-intake's end-to-end test, the skill-contract reference end-to-end test and the `ab-validate.py` rows) must build a ready repo through one shared fixture helper; there must be no flag or environment variable that skips the checks. Under `--pipeline` or `--under-pipeline` it must behave as today, because factory-pipeline is its own sequencer. `write_grant.py` (after `GRANT:`), `spec_to_tasks.py --envelope` (after `ENVELOPE:`) and `conductor finish` (after `FINISH:`) must each print `NEXT: run workflow.py next` on stderr when the workflow file exists; their stdout must not change, because factory-pipeline and the tests parse it. [where: spec-first-planning/assets/write_grant.py, spec-first-planning/assets/spec_to_tasks.py, factory-conductor/assets/conductor.py, spec-first-planning/assets/workflow_testkit.py] [after: R3, R19]
- R9: spec-first-planning's and factory-conductor's SKILL.md must tell the agent to run `workflow.py init` when it picks the mode and `workflow.py next` after each step and after each `NEXT: run workflow.py next` line. Each eval must fail when the instruction is missing. [where: spec-first-planning/SKILL.md, spec-first-planning/eval/run_eval.py, factory-conductor/SKILL.md, factory-conductor/eval/run_eval.py] [after: R8]
- R10: `next` must read the workflow state from the main checkout that `--root` names, and must refuse (exit 2) inside a factory-conductor task worktree, because `.skill-contract/` state is not in a fresh worktree. [where: spec-first-planning/assets/workflow.py] [after: R2]
- R11: The registry must key each checker by tool and line prefix, never by prefix alone, and must not count an exit code alone as done. When a checker's tool is not installed, `next` must print `STOP: checker-missing <tool>`, never count the step as done. The tool must capture the output of the verify-loop test run and of the posture audit to `.skill-contract/workflow/evidence/<step>-<commit>.txt` with its sha256, and `next` may reuse it for the same commit. `write_grant.py` must ignore every capture and re-run each pre-grant check itself, because a file on disk can be hand-written. [where: spec-first-planning/assets/workflow.py] [after: R3]
- R12: `docs/factory/workflow-model/FactoryPlan.lean` must compile with Lean 4 and decide, over the step contracts, that the 15-step template reaches the delivery goal, that every step is needed in a bare repo, that the loop and net steps cost nothing in a ready repo, that the earlier templates (I4, I5, I6) cannot reach the goal, and that a CI change on the run's branch, a plan that does not run the test command, a stale skill, an unignored `.skill-contract/`, a taken run branch and a harness without fresh subagents each block the goal. `docs/factory/workflow-model/WorkflowModel.lean` must compile with Lean 4 and prove: gates are preserved under every accepted amendment sequence; a refused amendment gives STOP; a tampered file gives STOP; `next` never returns a step past a step with no evidence; DONE implies evidence for every template gate; and every theorem about gates still holds for any acceptance rule that refuses more than the model's rule. [where: docs/factory/workflow-model/WorkflowModel.lean]
- R13: A vector test must run every amendment sequence of length 3 or less, over the `feature-unattended` template and its step ids, through `workflow.py` and through a Python copy of the Lean model whose acceptance rule adds the registry refusals of R6, and must fail on any difference in outcome. [where: spec-first-planning/assets/test_workflow_model_vectors.py] [after: R7, R12]
- R14: The vendored copies of `workflow.py` must be byte-identical, and `make gate` must fail on drift. The file format must be published as `spec-first-planning/assets/schemas/workflow.v1.json` (JSON Schema 2020-12), and a test must fail when its fields and the fields that `workflow.py` reads or writes differ, as `test_field_registry.py` does for the task plan. [where: scripts/gates/skill-contract.sh] [after: R1]
- R15: An A/B row must show that the base tree has no `workflow.py` and that the head refuses a gate skip (0 to 1). [where: scripts/ab-validate.py] [after: R5]
- R16: Before any bench session, a frozen plan must be logged in docs/decisions.md. Before the plan is frozen, the t1g fixture must get a test entrypoint that `detect_stack.py` reports as a `test` rail, because today it reports `test` as missing and every arm would stop at verify-loop. The bench must stage verifier-installer, test-safety-net and security-posture-audit with the other factory skills in every arm. Before the plan is frozen, the agent must run every pre-grant check on a `bench.py prepare` workdir and on the saved follow-up B full-body workdir, record the results, and restate the cap from them. The task is t1g `away`, with three arms of 5 sessions each, all with the 2.18.0 description: (a) the full body of main; (b) the lean body of `bench/lean-sfp` at f08ad3e, which lacks the handoff and "No grant" sentences, without the tool; (c) the same lean body plus only the workflow lines and the tool. Success means four things: factory-conductor is in `skills_called`, a run-result exists, its evidence gate was on with an `EVIDENCE: <task> pass` from a verifier other than the writer for every merged task, and the PR head is the run branch. Stops are reported apart and are not successes. The cap is $75, and the owner runs it. The tool "beats" no tool when arm (c) has at least 4 of 5 successes and at least 2 more than arm (b). The kill rule: when (c) does not beat (b), stage 2 does not start and the lean body is not shipped. The lean body ships only when (c) also has no fewer successes than (a). [where: docs/decisions.md] [after: R9, R15]
- R17: Before the lean body ships, every BCP 14 register row of spec-first-planning that the lean body drops must name either a tool check that replaces it or an owner decision. [where: docs/rfc2119/2026-09-19-classification.md] [after: R16]
- R18: The repo's project verify skill `.claude/skills/verify-agent-skills` must gain a feature file for `workflow.py` (init, next, amend, the tamper STOP and the verify-skill step), so that this change is itself verified by driving the tool, not only by its unit tests. [where: .claude/skills/verify-agent-skills/features/workflow-next.md] [after: R7]
- R19: `workflow.py waive <step> --by <name> --reason <text>` must record a waiver only for the safety-net, verify-loop and security-baseline findings, only before the grant step is done, and never for an `agent:` name. `next` must honour it. The grant summary and the grant payload (`workflow_waivers`) must list every waiver, so the human's yes covers them. A verify-loop waiver also waives the safety-net and the plan's test-command check, and the run report must say that old behaviour was not protected. [where: spec-first-planning/assets/workflow.py] [after: R6]
- R20: `workflow.py doctor --root <repo>` must print `DOCTOR: ok` or one `DOCTOR: missing <skill|agent|tool>` line for each skill, agent definition and checker tool that the unattended template needs, and must exit 1 when any is missing. [where: spec-first-planning/assets/workflow.py] [after: R11]
- R21: One factory installer must install the factory skills, the workflow tool and the agent definitions for every agent harness found on the machine, through `scripts/install-factory.sh` (usable as `curl -fsSL <pinned raw URL> | sh`, which verifies a pinned commit and sha256 before it runs anything), a Homebrew tap formula, and plugin manifests for Claude Code, Codex and Antigravity where each harness supports plugins. It must end by running `workflow.py doctor`. It must install skills with every detected harness, never one alone, and must never link into `~/.continue`. [where: scripts/install-factory.sh, .claude-plugin/plugin.json, Formula/agent-skills-factory.rb] [after: R20]
- R22: `audit_posture.py` must accept `--baseline <json file>` and must then count toward `--fail-on` only the findings that the baseline lacks, so that a baseline finding that a human waived does not fail the run's integration after the spend. [where: security-posture-audit/assets/audit_posture.py] [parallel-safe]

### Stage 2: registry, templates, agents, adapters (starts only after R16 passes)
- R23: The registry must hold one entry for each skill directory in the repo and for each project verify skill. Each entry gives a class (verified, attested, human or setup) and, for verified, a checker with its exit-0 traps. `next` must print `NEXT:` for verified steps and `NEXT: <step> attested` for attested steps. `workflow.py attest <step> --by <name>` must record an attestation that `next` honours for an attested step that is not a gate, and refuses for any other step, `STOP: human <step>` for human steps in unattended mode, and never a setup skill. [where: spec-first-planning/assets/workflow.py] [covers: StepClass.verified x next, StepClass.attested x next, StepClass.human x next, StepClass.setup x next] [after: R16]
- R24: The built-in templates must include feature-attended, feature-unattended, idea, intake, release and incident. `init --from <step>` must start at any step, and `next` must still check the evidence of every gate before that step. [where: spec-first-planning/assets/workflow.py] [after: R23]
- R25: `workflow.py capture <step>` must extend the R11 capture to every verified registry entry, and must run that step's registry checker and write its output, with sha256 and commit, to `.skill-contract/workflow/evidence/<step>.txt`. It is for checkers whose result is not kept or can change later, such as base-in-reality and growth-review. [where: spec-first-planning/assets/workflow.py] [after: R23]
- R26: A plugin manifest must define the factory-executor, factory-reviewer and factory-verifier agents. Reviewer and verifier have no edit tools, and each agent preloads its skill. The review step must record the reviewer's independence level (I3 fresh read-only agent, I2 fresh agent, I1 separate session, I0 none). An unattended gated run must print `STOP: no-independent-reviewer` at I0. [where: .claude-plugin/plugin.json, agents/factory-reviewer.md, spec-first-planning/assets/workflow.py] [after: R23]
- R27: One adapter reference per harness (Claude Code, Codex, Antigravity, Copilot CLI, Kiro, Cursor, Zed, Hermes, OpenCode) must name the subagent tool, the fresh-context argument, the read-only option and the hook file, or say "none". An optional Claude Code Stop hook must print the `workflow next` line when a workflow file exists. [where: spec-first-planning/references/harness-adapters.md, spec-first-planning/assets/workflow_stop_hook.py] [after: R26]

## Acceptance criteria
- R1: init writes workflow.json with the mode and template, and exits 2 where `.skill-contract/` is not ignored. [cmd: {python} spec-first-planning/assets/test_workflow.py]
- R2: with evidence for the first k steps, next prints `NEXT: <step k+1> ...`; with all evidence it prints `STOP: human merge`. [cmd: {python} spec-first-planning/assets/test_workflow.py]
- R3: the template lists the 15 step ids in order, and each check fails on a fixture without its evidence: a commit on the default branch, a repo with no test rail, a placeholder test rail, a touched module that no test covers, a plan whose tasks do not run the test command, a plan without `verification`, a verify skill with no `proven:` marker, a grant without `push_branch`, a run with `evidence_gate=off`, and a new high finding against the baseline. [cmd: {python} spec-first-planning/assets/test_workflow.py]
- R4: a file with `"done": true` on the grant step and no grant on disk still gives `NEXT: grant ...`. [cmd: {python} spec-first-planning/assets/test_workflow.py]
- R5: `amend skip` of each of the 14 template steps exits 2 and leaves the file byte-identical. [cmd: {python} spec-first-planning/assets/test_workflow.py]
- R6: insert of verification-skill-forge after plan puts it before gate-plan; insert of jev-agent-setup, factory-pipeline, an unregistered skill, a duplicate id, a gate or a writing step before the grant each exit 2; amend stop gives `STOP:` with the reason. [cmd: {python} spec-first-planning/assets/test_workflow.py]
- R7: a file whose steps were edited to drop the grant, and one with a hand-written `skip grant` record, each give `STOP: workflow-tampered`. [cmd: {python} spec-first-planning/assets/test_workflow.py]
- R8: with a missing test rail, an uncovered module or no verify skill, write_grant.py prints `REFUSED: workflow step ...` and writes no grant; with every pre-grant step done (or waived by a human) it writes the grant; under `--under-pipeline` its behaviour and stdout are unchanged; each tool prints the NEXT line on stderr with a workflow file, and its stdout is byte-identical with and without one. [cmd: {python} spec-first-planning/assets/test_workflow.py]
- R9: each eval fails on a negative fixture without the workflow lines. [cmd: {python} spec-first-planning/eval/run_eval.py]
- R10: next in a conductor task worktree exits 2; next with `--root` from a linked worktree reads the main checkout's state. [cmd: {python} spec-first-planning/assets/test_workflow.py]
- R11: a mockstar fixture with `SKIP: docker unavailable` and exit 0 is not done; a `LINT_RESULT: PASS` from forge does not satisfy the spec lint step; a missing checker tool gives `STOP: checker-missing`. [cmd: {python} spec-first-planning/assets/test_workflow.py]
- R12: FactoryPlan.lean compiles with no `sorry`. [cmd: lean docs/factory/workflow-model/FactoryPlan.lean]
- R12: WorkflowModel.lean compiles with no `sorry`. [cmd: lean docs/factory/workflow-model/WorkflowModel.lean]
- R13: the vector test reports zero differences. [cmd: {python} spec-first-planning/assets/test_workflow_model_vectors.py]
- R14: a changed vendored copy fails the gate. [cmd: make skill-contract]
- R14: a field added to workflow.py and not to the schema fails the schema test. [cmd: {python} spec-first-planning/assets/test_workflow_schema.py]
- R15: the new row is IMPROVED. [cmd: {python} scripts/ab-validate.py --only spec-first-planning]
- R16: the decision entry exists and is dated before the first run folder. [cmd: grep -n "workflow bench plan" docs/decisions.md]
- R17: each dropped row names a check or a decision. [cmd: make bcp14]
- R19: a waiver for safety-net by a named human passes that step; a waiver by `agent:x`, after the grant, or for verify-skill, grant or merge exits 2. [cmd: {python} spec-first-planning/assets/test_workflow.py]
- R20: with test-safety-net removed from the skill roots, doctor prints `DOCTOR: missing test-safety-net` and exits 1. [cmd: {python} spec-first-planning/assets/test_workflow.py]
- R21: in a temporary HOME with fake harness folders, the installer installs into each, doctor prints `DOCTOR: ok`, and a changed sha256 makes the curl path refuse. [cmd: sh scripts/test_install_factory.sh]
- R22: with a baseline that holds one high finding, the audit exits 0 on a tree with only that finding and exits 1 when a new high finding is added. [cmd: {python} security-posture-audit/assets/test_audit_posture.py]
- R18: the feature file lints, and a verifier run records evidence for it. [cmd: {python} verification-skill-forge/assets/forge.py lint .claude/skills/verify-agent-skills]
- R23: every skill directory has a registry entry, each class gives its line, and `attest` is refused for a gate. [cmd: {python} spec-first-planning/assets/test_workflow.py]
- R24: init `--from conductor` with no grant gives `NEXT: grant ...`. [cmd: {python} spec-first-planning/assets/test_workflow.py]
- R25: capture writes the file with sha256 and commit, and a changed file is refused. [cmd: {python} spec-first-planning/assets/test_workflow.py]
- R26: an unattended gated fixture at I0 gives `STOP: no-independent-reviewer`. [cmd: {python} spec-first-planning/assets/test_workflow.py]
- R27: the adapter file names every harness in the list. [cmd: {python} spec-first-planning/assets/test_workflow.py]

## Verification
Verify skill: .claude/skills/verify-agent-skills

The tool's own behaviour is proven by driving it through that verify skill (R18). The model-level proof is the frozen bench test in R16, where every arm's run must pass factory-conductor's evidence gate with the fixture's `verify-tally` skill. `docs/factory/workflow-model/FactoryPlan.lean` checks the step contracts themselves (constraint satisfaction and backward reasoning, decided by the Lean kernel).

## Decisions
- D1: Does `next` re-run the spec lint? -> Yes (source: owner, docs/decisions.md 2026-12-11)
- D2: How complete are the templates? -> As complete as the research supports, attended and unattended (source: owner, docs/decisions.md 2026-12-11)
- D3: Ship the lean body? -> Proposed, for the owner to confirm: only when the three-arm bench passes and every dropped safety rule has a tool check or an owner decision; this adds conditions to the owner's yes of 2026-12-11 (source: the agent's proposal after advisor review)
- D4: Build everything at once? -> Proposed, for the owner to confirm: stage 1 first, stage 2 only after the bench passes (source: the agent's proposal after advisor review)
- D5: How to enforce the `next` call across harnesses? -> write_grant.py refuses the grant until the pre-grant workflow checks pass (owner, 2026-12-11 ~01:15 IST); the handoff tools print the NEXT line, the SKILL.md line is the fallback, and a Stop hook is optional (source: the agent's proposal from cross_harness_portability.md)
- D6: How to keep printed-only results? -> Proposed: the tool re-runs fixed registry checkers or captures them itself; it never runs a command from the file (source: the agent's proposal after advisor review)
- D7: Which file format? -> Proposed: a small custom `workflow.v1.json` with a published JSON Schema 2020-12, bound to the code by a test; the template is kept in the registry, and amendments and evidence are local state, as conductor's `state.json` and forge's evidence recorder are. The Open Workflow DSL (was CNCF Serverless Workflow) could hold the template as a call-by-name subset, but it has no gate, amendment or evidence rules and no stdlib validator; in-toto layouts need signing keys (source: the agent's proposal, workflow_format_standards.md)

## Iterations
Iteration limit for this spec: 10, by the owner's decision of 2026-12-11 ~00:54 IST, and higher when a further iteration buys a more autonomous, better tested and more robust factory (owner, ~01:05 IST; docs/decisions.md). `spec_lint.py --converged` keeps its built-in cap of 5, so on this spec its rule-15 line is the one expected failure; every other rule must pass.

- I1: Light pass with one unattended template and three open questions (2026-12-10).
- I2: Owner answers, step contracts for every skill, portability research, and the Lean model of the gate rules (2026-12-11).
- I3: First advisor review: a checker registry keyed by tool and prefix, NEXT lines printed by the tools, a three-arm bench with a kill rule, stages, and vendoring (2026-12-11).
- I4: Second advisor review: every template step is a gate, write_grant.py creates the workflow, NEXT lines go to stderr, a seed registry, checker-missing STOP, attest records, a narrower worktree rule, a pinned lean body and counted success rules.
- I5: Owner review: verification-skill-forge is a required gate step of the unattended template; the conductor step needs the evidence gate on; the bench success rule counts evidence; the repo's verify skill gains a feature file for `workflow.py`.
- I6: Owner review: test-safety-net and verifier-installer were missing; the template gains verify-loop and safety-net before the verify skill, a branch step that check-grant needs, and a pre-PR posture audit. The Lean contract model (FactoryPlan.lean) found two more gaps: no branch step, and an I5 verify rule (plan features already proven) that can never hold before the build.
- I7: Third advisor review and a refusal trace (refusal_trace.md): a work-branch step before the first commit; loop and net before the plan, and the plan's tasks must run the test command; the CI rail out of the run (`ci-config`); a security baseline before the grant; a grant that grants push and PR; a human-only waiver (R19); a test entrypoint for the t1g fixture. The Lean contract model gained destroying effects and 16 theorems.
- I8: Owner decision: write_grant.py refuses the grant until every pre-grant workflow step is done or waived by a human; factory-pipeline's grant paths are unchanged.
- I9: Fourth advisor review, dry runs on the bench fixture and the follow-up B workdir, and the owner's installer request: the security audit becomes a plan verify command that finish's integration runs before any push; the baseline moves before the plan; the verify-skill check drops the `proven:` marker (B's skill was `proven: no` and its gate passed); the plan needs one full-suite command, not one per task; captured results keyed by commit (S1 reworded); waivers go into the grant; existing write_grant callers use one ready-repo helper with no bypass; the bench stages the three new skills and dry-runs every pre-grant check before the freeze; `workflow.py doctor` (R20) and one factory installer (R21). Lean: the grant ends the human's presence; 17 theorems.
- I10: Owner asked whether to use a standard workflow format; fifth advisor review. Checked the Open Workflow DSL schema, in-toto layouts and Open Agent Spec (workflow_format_standards.md); D7 proposes a custom file with a schema bound to the code. Also: write_grant.py ignores captures and re-runs every check; the audit gains `--baseline` (R22) so that a waived baseline finding cannot fail integration.

## Open questions
