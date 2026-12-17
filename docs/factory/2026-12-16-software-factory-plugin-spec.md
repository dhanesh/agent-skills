# Spec: Package the software factory as one Claude Code plugin

## Problem
The factory skills work together, but a user installs them one at a time with
`npx skills add`. A user must know which of the 30 skills belong to the factory
and which skill starts each job. `factory-pipeline` reports a missing sibling as
`unavailable`, so a partial install does less work and does not stop. The
builder and reviewer briefs live inside the 1,018-line `factory-conductor`
SKILL.md, and nothing stops a subagent from using a tool that its brief forbids.

## Users
- The owner, who wants one install and one command that starts the right part of
  the factory.
- A teammate, who wants to use the factory without learning the names and order
  of its skills.

## Goals
- One install command gives a user every factory skill, so no sibling is
  `unavailable` because it was not installed.
- One command, `/software-factory:build <request>`, starts the correct first
  skill for the request.
- The executor and reviewer roles have tool limits that the harness enforces, not
  only text in a brief.

## Non-goals
- No change to how any skill works. This change only packages and routes.
- No move of skill directories. `npx skills add` keeps working.
- No new human gate is removed. Merge, deploy, spend, grants and external
  messages stay with the owner.
- No hosted scheduler in this change. Cloud scheduling is an open question.
- The non-factory skills (for example `okf-site-kit`, `jev-agent-setup`,
  `tmux-agent-herdr-lite`) are not in the plugin.

## Constraints
- T1 [invariant]: Every skill stays a top-level directory with its own SKILL.md, so `npx skills add dhanesh/agent-skills --skill <name>` keeps working.
- T2 [boundary]: Shipped tooling uses the Python standard library only.
- S1 [invariant]: The plugin adds no authority. Every human gate in the packaged skills stays as it is.
- S2 [goal]: A role that its brief forbids to edit or to dispatch subagents cannot get those tools from its agent definition.
- O1 [boundary]: `make gate` stays green on the branch.
- U1 [goal]: A user starts any factory job from one command, without naming a skill.

## Ontology
- none

## Required truths
- RT1 [SPECIFICATION_READY]: The plugin manifest lists every factory skill and only factory skills (parent: OUTCOME; maps_to: T1, O1; reqs: R1, R6; confidence: 0.9; check: python3 -I scripts/test_plugin_manifest.py)
- RT2 [SPECIFICATION_READY]: Every sibling that factory-pipeline calls is in the plugin, so a plugin install finds it beside the pipeline skill (parent: RT1; maps_to: T1; reqs: R6; confidence: 0.85; check: python3 -I scripts/test_plugin_manifest.py)
- RT3 [SPECIFICATION_READY]: Claude Code accepts the manifest and the marketplace file (parent: OUTCOME; maps_to: O1; reqs: R2, R3; confidence: 0.8; check: claude plugin validate .)
- RT4 [SPECIFICATION_READY]: One command routes a request to one starting skill and keeps every human gate (parent: OUTCOME; maps_to: U1, S1; reqs: R4; confidence: 0.7; check: python3 -I scripts/test_plugin_manifest.py)
- RT5 [SPECIFICATION_READY]: The executor and reviewer agents cannot load the tools their briefs forbid (parent: OUTCOME; maps_to: S2, T2; reqs: R5, R7; confidence: 0.8; check: python3 -I scripts/test_plugin_manifest.py)

## Requirements
- R1: The file `.claude-plugin/plugin.json` must name the plugin `software-factory` and must list, in its `skills` array, exactly the factory skill directories in the "Factory set" section below. [where: .claude-plugin/plugin.json]
- R2: The file `.claude-plugin/marketplace.json` must list the `software-factory` plugin with source `./`, so that `claude plugin marketplace add dhanesh/agent-skills` makes it installable. [where: .claude-plugin/marketplace.json]
- R3: `claude plugin validate .` must exit 0 and report no errors. [after: R1, R2]
- R4: The command file `commands/build.md` must route each request class in its routing table to exactly one starting skill, and must state that it skips no human gate. [where: commands/build.md]
- R5: The agent `agents/factory-executor.md` must not list the `Agent` tool, and the agent `agents/factory-reviewer.md` must not list the `Agent`, `Edit`, `Write` or `NotebookEdit` tools. [where: agents/]
- R6: The suite `scripts/test_plugin_manifest.py` must fail when a listed skill directory has no SKILL.md, when a factory-pipeline sibling or `factory-conductor` is missing from the manifest, or when a non-factory skill is in the manifest. [where: scripts/test_plugin_manifest.py] [after: R1]
- R7: The suite `scripts/test_plugin_manifest.py` must fail when an agent tool list breaks R5, and `scripts/gates/test_gates.sh` must run the suite so that `make gate` fails with it. [where: scripts/gates/test_gates.sh] [after: R5, R6]
- R8: `factory-conductor` must dispatch the executor as `software-factory:factory-executor` and the reviewer as `software-factory:factory-reviewer` when those agent types exist, and must keep its current dispatch when they do not. [where: factory-conductor/SKILL.md] [after: R5]

## Acceptance criteria
- R1: The manifest test reads the `skills` array and compares it with the factory set. [cmd: {python} -I scripts/test_plugin_manifest.py]
- R2: The manifest test finds one plugin entry named `software-factory` whose source is `./`. [cmd: {python} -I scripts/test_plugin_manifest.py]
- R3: `claude plugin validate .` exits 0 and prints a line that starts with `Validation passed`. On 2026-12-16 (Claude Code 2.1.348) it passed with two advisory warnings: the repo's own CLAUDE.md is not plugin context, and the plugin has no icon. [cmd: claude plugin validate .]
- R4: The manifest test finds the routing table in `commands/build.md`, finds one skill per row, and finds that every named skill is in the manifest. [cmd: {python} -I scripts/test_plugin_manifest.py]
- R5: The manifest test reads each agent's `tools` line and finds no forbidden tool. [cmd: {python} -I scripts/test_plugin_manifest.py]
- R6: The manifest test has one negative case for each failure in R6, and each negative case fails as expected. [cmd: {python} -I scripts/test_plugin_manifest.py]
- R7: `sh scripts/gates/test_gates.sh` prints a PASS line for the plugin manifest suite. [cmd: sh scripts/gates/test_gates.sh]
- R8: A conductor run in a session with the plugin enabled records the executor and reviewer agent types in its trail; a run without the plugin records the current dispatch. This is a model run, so it follows the manual protocol in `docs/eval-standard.md`.

## Factory set
These 17 skills are the factory. The README stage table names each of them.

- Plan: `idea-validation`, `requirements-review`, `spec-first-planning`, `clean-code`
- Build: `factory-conductor`, `factory-pipeline`, `crafting-self-prompting-loops`
- Verify: `verifier-installer`, `test-safety-net`, `verification-skill-forge`, `agent-ready-rails`, `security-posture-audit`
- Ship and operate: `release-conductor`, `incident-watch`, `ops-intake`, `bug-autopsy`, `growth-review`

## Phases
- Phase 1 (this branch): R1 to R7. Packaging, the router command, the two agents and the test. No SKILL.md changes.
- Phase 2: R8. It changes `factory-conductor/SKILL.md`, so it needs BCP 14 register rows, an A/B row and a model-run record.

## Open questions
- Is a Stop hook for attended sessions worth it? It would block the end of a turn while `conductor status` shows a task in flight. The OS timers already cover unattended runs, so the gain is only for attended runs.
- Should scheduled runs move from OS timers (machine on, user logged in) to Claude Code cloud scheduled tasks? That makes the factory run while the laptop sleeps, but the timer code in `factory-conductor/assets/reentry_timer.py` assumes a local machine.
- The reviewer keeps the `Bash` tool so that it can build and run code. `Bash` can still change files. Is a `PreToolUse` hook that refuses writes from the reviewer worth its cost?
- Should `base-in-reality`, `world-model-ledger` and `context-hygiene-kit` join the factory set?
- The plugin source is the repo root, so an install copies the whole repo (about 18 MB) but loads only the 17 listed skills. Is a `git-subdir` or a slimmer source worth the extra build step?
