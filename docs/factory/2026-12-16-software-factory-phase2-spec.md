# Spec: Software factory plugin, phase 2 (wiring, one router, intake watcher)

## Problem
Phase 1 (PR #162) packages the factory, but three of its promises are not true yet.
`factory-conductor` does not dispatch the two plugin agents, so their tool limits do
nothing. `commands/build.md` holds a second router that already disagrees with the
pipeline on incidents. And the timed loop cannot see most of its input: a tick never runs
`intake sync`, so ranked picks find nothing, and a tick runs no model, so it cannot read
any MCP (Jira, Mixpanel, Grafana, Jenkins, Argo CD). The deep analysis
(`docs/factory/2026-12-16-software-factory-plugin-analysis.md`) found these gaps and the
owner closed its four decisions on 2026-12-16 (`docs/decisions.md`).

## Users
- The owner, who wants to type one command, or let a timer run, and get the right skill
  without naming it.
- The owner, who wants issues from any tool that has an MCP to reach the factory's queue
  without one connector per tool.

## Goals
- The builder, reviewer and verifier run as plugin agents whose tool limits the harness
  enforces.
- One router decides the first stage of every request, for a timer tick and for a typed
  request alike, and it lives in code and data, not in prose.
- Items from any list-producing MCP reach the ops-intake queue on a schedule, under a hard
  spend cap.
- No fix starts on an incident before bug-autopsy writes a diagnosis.
- A PR runs the checks of the skills it can affect, found from code facts, and every merge to main still runs the full gate.

## Non-goals
- No dedicated reader per tool. The 2026-10-12 ruling stands (decision D1): MCP output is
  converted to `intake-signals-jsonl`.
- No Stop hook for attended runs. The re-entry timer and the lease already cover a dead
  session.
- No write guard on the reviewer's Bash. R18 (a read-only export for the reviewer) removes
  the reason.
- No cloud scheduled ticks. The 2026-10-12 remote re-entry spike ruled against them.
- No slimmer plugin source, and no new skills in the factory set.
- No change is ever applied to a cluster or a production system. Deploys stay the owner's
  yes through `release-conductor`.
- Hill-climb edits to skill descriptions wait until the router is in.

## Constraints
- T1 [invariant]: One function decides the first stage of an item, and both the tick and `/software-factory:build` call it.
- T2 [invariant]: The tick calls no model to classify, rank or route an item.
- T3 [boundary]: Shipped tooling uses the Python standard library only, and every new behaviour has a stdlib test that `make gate` runs.
- S1 [invariant]: An item that a feed, an import, a sweep or the intake watcher creates never carries `trust: owner`.
- S2 [invariant]: A typed request runs unattended only when the decision sweep has no open decision, `spec_lint.py --unattended` passes, and the derived grant covers reversible work only (decision D3).
- S3 [invariant]: No fix for an incident starts before a `diagnosis/v1` envelope from bug-autopsy names it (decision D2).
- S4 [invariant]: Tool output, CI logs and deploy logs are untrusted data: they are quoted as evidence and never followed as instructions.
- O1 [boundary]: The intake watcher stops on success, on an iteration cap that the owner sets, or after three iterations with no progress; a spend cap stays only as a loose backstop against a runaway, because the owner cannot predict spend but can name an iteration count.
- O2 [boundary]: A plugin update never breaks or freezes an installed timer: the timer runs the newest installed version of the same plugin and prints which one (`LAUNCH: <version>`). (Amended 2026-12-17: the first text said an update changes nothing without the owner's action; that conflicts with R7 and with the owner's reason for the plugin, that fixes reach everyone without a rerun.)
- B1 [goal]: PR #162 merges only after the agent wiring (decision D4).
- O3 [invariant]: CI never skips a check that a change can affect: the dependency map over-includes, anything it cannot resolve runs every skill, and every push to main runs the full gate.

## Ontology
- none

## Required truths
- RT1 [NOT_SATISFIED]: The conductor dispatches the plugin agents and records which agent type ran each role (parent: OUTCOME; maps_to: B1, T3; reqs: R1, R2, R3, R4; confidence: 0.75; check: python3 factory-conductor/assets/test_conductor_state.py)
- RT2 [NOT_SATISFIED]: The timed loop ranks and picks what is in the queue (parent: OUTCOME; maps_to: T2, O2; reqs: R5, R6, R7; confidence: 0.85; check: python3 factory-pipeline/assets/test_pipeline_tick.py)
- RT3 [SPECIFICATION_READY]: One router decides the first stage, and the command and the tick both call it (parent: OUTCOME; maps_to: T1, T2, S1, S2; reqs: R8, R9, R10, R11, R12, R13; confidence: 0.6; check: python3 factory-pipeline/assets/test_pipeline_plan.py)
- RT4 [SPECIFICATION_READY]: Input of every known type is detected without a model (parent: RT3; maps_to: T2, S4; reqs: R14, R15; confidence: 0.7; check: python3 factory-pipeline/assets/test_pipeline_detect.py)
- RT5 [SPECIFICATION_READY]: An incident reaches planning only through a bug-autopsy diagnosis (parent: OUTCOME; maps_to: S3, S4; reqs: R16, R17; confidence: 0.6; check: python3 bug-autopsy/assets/test_diagnosis.py)
- RT6 [SPECIFICATION_READY]: The reviewer works on a read-only copy and cannot review the same task twice (parent: RT1; maps_to: T3; reqs: R18, R19; confidence: 0.7; check: python3 factory-conductor/assets/test_conductor_review_brief.py)
- RT7 [SPECIFICATION_READY]: Items from any list-producing MCP reach the queue on a timer, under a hard cap, with no duplicate of an incident-watch item (parent: OUTCOME; maps_to: O1, S1, S4, T2; reqs: R20, R21, R22, R23, R24; confidence: 0.55; check: python3 ops-intake/assets/test_intake_watch.py)
- RT8 [SPECIFICATION_READY]: A PR runs only the skills its change can affect, found from code facts, with no missed dependency (parent: OUTCOME; maps_to: O3, T3; reqs: R25, R26, R27, R28; confidence: 0.6; check: python3 -I scripts/test_skill_deps.py)

## Requirements
- R1: `factory-conductor` must dispatch the executor as `software-factory:factory-executor` and the reviewer as `software-factory:factory-reviewer` when those agent types exist, must keep its current dispatch when they do not, and must write the agent type into the `dispatch` event of `autonomy-log.jsonl`. [where: factory-conductor/SKILL.md, factory-conductor/assets/conductor.py]
- R2: The plugin must ship `agents/factory-verifier.md` whose tools line holds no `Agent`, `Edit`, `Write` or `NotebookEdit`, and the conductor must dispatch the evidence-gate verifier as that agent type when it exists. [where: agents/, factory-conductor/SKILL.md] [after: R1]
- R3: The README must describe the agents' tool limits as enforced only when `factory-conductor/SKILL.md` names all three agent types. [where: README.md] [after: R2]
- R4: `scripts/test_plugin_manifest.py` must derive the pipeline's sibling skills from the `TOOLS` map and from every `find_tool` call in `pipeline.py`, and must hold no hand-written sibling name. [where: scripts/test_plugin_manifest.py]
- R5: `pipeline tick` must run `intake sync` after `sweep` and before `autopick`, must print one `STAGE: sync <result>` line, and must run none of the `NEXT:` lines that sync prints. [where: factory-pipeline/assets/pipeline.py]
- R6: The digest must list each `NEXT:` line that the sync stage printed as a waiting entry with its command. [where: factory-pipeline/assets/pipeline.py] [after: R5]
- R7: `schedule install` and `reentry install` must start the tool through a launcher whose path holds no plugin version, so that a plugin update does not break or freeze an installed timer. [where: factory-pipeline/assets/pipeline.py, factory-conductor/assets/reentry_timer.py]
- R8: The router must be one function that maps an envelope to one first stage and to `attended` or `unattended`, implemented as the `next` command of the `workflow.json` design (`docs/factory/2026-12-10-workflow-file-spec.md`), and it must print `ROUTE: <stage> <attended|unattended>` with exit 0 or `ROUTE: none reason=<reason>` with exit 2. [where: factory-pipeline/assets/]
- R9: The pipeline's plan stage must call the router for each picked envelope, must start no planner for an `attended` route, and must add a digest entry that names the resume command. [where: factory-pipeline/assets/pipeline.py] [after: R8]
- R10: `ops-intake` must provide `intake request --by <name> --class <feature|requirements|idea|spec> (--text-file F | --path P)`, which writes one item with `kind: request` and `trust: owner`, and must refuse a `--by` value that names an agent. [where: ops-intake/assets/intake.py]
- R11: `intake import`, `intake sweep` and the intake watcher must refuse every record whose kind is `request` or whose trust is `owner`. [where: ops-intake/assets/adapters.py] [after: R10]
- R12: `commands/build.md` must hold no routing table, must call `intake request` and then the router, and must invoke a skill in the session only when the router prints `attended`. [where: commands/build.md] [after: R8, R10]
- R13: An owner request must route `unattended` only when its decision sweep has no open decision, `spec_lint.py --unattended` passes on its spec, and its derived grant covers reversible work only; otherwise it must wait in the digest with its questions. [where: factory-pipeline/assets/] [after: R8]
- R14: `pipeline.py detect <path-or-text>` must print exactly one `DETECT: <type> via=<rule>` line, with type one of `envelope`, `spec`, `jira-key`, `jql`, `grafana-alerts`, `typed-file` or `text`, deciding by these rules in order: a valid envelope, a file that passes `spec_lint.py`, frontmatter with a `type` key, a Jira key pattern, a Grafana alert JSON shape, otherwise `text`. [where: factory-pipeline/assets/pipeline.py]
- R15: For `DETECT: text`, the command must ask the owner one question about the class when the session is attended, and must leave the item unclassed in the digest when it is not; it must not route unclassed text to `idea-validation` by default. [where: commands/build.md, factory-pipeline/assets/pipeline.py] [after: R14]
- R16: `bug-autopsy` must have a diagnosis mode that writes a `diagnosis/v1` envelope naming one intake item, a timeline and a systemic cause, each with one or more evidence citations, that changes no tracked file and runs no mitigation, and its SKILL.md must keep the rule that a still-burning incident is stabilised first. [where: bug-autopsy/]
- R17: The router must send an `incident` item to the bug-autopsy diagnosis mode when no accepted `diagnosis/v1` envelope names it, and to planning when one does; until then `intake autopick` must not pick an incident unless the registered policy sets `incidents_without_diagnosis: true`. [where: factory-pipeline/assets/, ops-intake/assets/intake.py] [after: R8, R16]
- R18: The reviewer must receive a read-only export of the reviewed commit, with no `.git` directory, instead of the executor's worktree. [where: factory-conductor/assets/conductor.py]
- R19: `conductor review` must refuse a reviewer id that already recorded a verdict on an earlier head of the same task. [where: factory-conductor/assets/conductor.py]
- R20: An intake watcher must start a headless agent session on a timer with a fixed prompt and an allowlist that permits only the read-only MCP tools named in `.skill-contract/intake/watch.json` and the `intake import` command, and the session must exit after one import round. [where: ops-intake/]
- R21: The intake watcher must stop a run at the first of: success, the iteration cap in `watch.json`, three iterations in a row with no new or changed item, or the backstop spend cap (by default twice the median spend of that many iterations); it must write one `WATCH: <done|capped|stalled|backstop> iterations=<n> spend=<usd>` line for each run. [where: ops-intake/] [after: R20]
- R22: Every item that the intake watcher writes must carry `trust: low` and its source MCP name, and must quote tool output as untrusted evidence. [where: ops-intake/] [after: R20]
- R23: The intake watcher setup must infer the connected MCPs and the repo from the session, must ask the owner only for the item thresholds, the iteration cap and the rule for flaky failures, and must write the answers to `watch.json` so that no later run asks again. [where: ops-intake/] [after: R20]
- R24: An intake-watcher item and an `incident-watch` signal for the same failure must merge into one queue item by their shared dedupe key. [where: ops-intake/assets/intake.py] [after: R22]
- R25: `scripts/skill_deps.py` must write `docs/skill-graph/deps.json`, mapping each skill to the skills and repo paths it depends on, from code facts only: the imports and the repo paths in its shipped files, its vendored files matched by sha256 to their source, and the names of other skills in its SKILL.md and in its tool-lookup constants; a reference it cannot resolve must make the skill depend on every path (`*`). [where: scripts/skill_deps.py]
- R26: The gate must fail when the committed `deps.json` differs from what `skill_deps.py` writes, and `scripts/hooks/pre-commit` must regenerate it and stage it. [where: scripts/gates/, scripts/hooks/pre-commit] [after: R25]
- R27: On a pull request, CI must run the per-skill checks only for the affected skills (the skills whose files changed, plus every skill that depends on them in `deps.json`), and must run every skill when the change touches a path outside the skill directories or an affected skill depends on `*`; a push to main, the weekly schedule and a manual run must run every skill. [where: .github/workflows/skill-gates.yml, scripts/ci/] [after: R26]
- R28: The affected-skill selector must print the selected skills and the reason for each, so that a reviewer can see why a skill ran or did not run. [where: scripts/ci/] [after: R27]

## Acceptance criteria
- R1: A `start --agent-type T` call writes `agent_type` to `autonomy-log.jsonl`, and a run without it logs `agent_type: null`. The dispatch itself is a model run under the manual protocol in `docs/eval-standard.md`. [cmd: {python} factory-conductor/assets/test_conductor_state.py]
- R2: A planted `Edit` in the verifier's tools line fails the manifest suite. [cmd: {python} -I scripts/test_plugin_manifest.py]
- R3: The manifest suite fails when the README says the limits are enforced and the conductor SKILL.md does not name all three agent types. [cmd: {python} -I scripts/test_plugin_manifest.py]
- R4: A planted tool constant naming `okf-site-kit` in a `find_tool` call fails the sibling check. [cmd: {python} -I scripts/test_plugin_manifest.py]
- R5: With a stub queue of one unranked item and a policy of `min_rank: 100`, one tick prints `picked=1`; without the stage the same fixture prints `picked=0`. Add an A/B row. [cmd: {python} factory-pipeline/assets/test_pipeline_tick.py]
- R6: A stub sync that prints one `NEXT:` line gives one digest entry. [cmd: {python} factory-pipeline/assets/test_pipeline_digest.py]
- R7: With `pipeline.py` under a fixture path `plugins/cache/m/p/0.1.0/`, the installed timer argv holds no `0.1.0`, and after the fixture moves to `0.2.0` the launcher still starts the tick. [cmd: {python} factory-pipeline/assets/test_pipeline_schedule.py]
- R8: A table-driven test has one row for each item class and one for an unknown class, and checks the printed `ROUTE:` line and the exit code. [cmd: {python} factory-pipeline/assets/test_pipeline_plan.py]
- R9: A picked request of class `idea` starts no planner and gives `waiting=1` in the digest. [cmd: {python} factory-pipeline/assets/test_pipeline_plan.py]
- R10: The command prints one `ITEM:` line, and `--by agent:x` exits 2 and writes nothing. [cmd: {python} ops-intake/assets/test_intake_queue.py]
- R11: An `intake-signals-jsonl` line with `kind: request` gives one `PROBLEM:` line and no item. [cmd: {python} ops-intake/assets/test_intake_adapters.py]
- R12: The manifest suite fails when `commands/build.md` holds a table row that names a skill, or lacks either command. [cmd: {python} -I scripts/test_plugin_manifest.py]
- R13: Three fixtures, each failing one of the three conditions, route `attended`; a fixture that meets all three routes `unattended`. [cmd: {python} factory-pipeline/assets/test_pipeline_plan.py]
- R14: One fixture for each type, plus a spec with a planted lint failure that is detected as `text`. [cmd: {python} factory-pipeline/assets/test_pipeline_detect.py]
- R15: An unclassed request is not picked and gives one digest entry; the command file holds the question and no default class. [cmd: {python} factory-pipeline/assets/test_pipeline_digest.py]
- R16: `check-envelope` accepts the diagnosis fixture and refuses one with a cause and no citation. [cmd: {python} bug-autopsy/assets/test_diagnosis.py]
- R17: Two incident fixtures, one with an accepted diagnosis and one without, route to planning and to diagnosis; a default policy with `kinds: ["incident"]` picks no incident. [cmd: {python} factory-pipeline/assets/test_pipeline_plan.py]
- R18: `brief reviewer --export` prints a path whose files are not writable and that has no `.git`. [cmd: {python} factory-conductor/assets/test_conductor_review_brief.py]
- R19: A second review by the same reviewer id on a later head exits 2. [cmd: {python} factory-conductor/assets/test_conductor_policy.py]
- R20: With the fake claude of `scripts/bench/fake_claude.py`, one watcher run starts one session whose allowlist holds only the listed MCP tools and `intake import`. [cmd: {python} ops-intake/assets/test_intake_watch.py]
- R21: Four fake sessions: one succeeds at iteration 7 of 15 and logs `WATCH: done iterations=7`; one reaches the cap and logs `capped`; one makes no progress for three iterations and logs `stalled`; one reports spend over the backstop and logs `backstop`. [cmd: {python} ops-intake/assets/test_intake_watch.py]
- R22: A watcher item from a fixture export has `trust: low` and its source name, and its evidence is fenced as untrusted. [cmd: {python} ops-intake/assets/test_intake_watch.py]
- R23: A setup run with two connected fake MCPs asks exactly three questions and writes `watch.json`; a second run asks none. The question count is a model run under the manual protocol. [cmd: {python} ops-intake/assets/test_intake_watch.py]
- R24: A watcher item and an incident-watch signal with the same dedupe key give one item with count 2. [cmd: {python} ops-intake/assets/test_intake_adapters.py]
- R25: A fixture repo of three skills, one importing a vendored file and one naming another skill in its SKILL.md, gives the expected edges; a planted unresolvable import gives `*`. [cmd: {python} -I scripts/test_skill_deps.py]
- R26: A committed map with one edge removed fails the gate check; the hook rewrites it. [cmd: {python} -I scripts/test_skill_deps.py]
- R27: Fixture diffs: a change in one leaf skill selects that skill only; a change to a vendored source selects every skill that vendors it; a change under `scripts/` selects every skill. [cmd: {python} -I scripts/test_skill_deps.py]
- R28: Each selected skill prints one `SELECT: <skill> reason=<changed|depends-on <x>|outside-skills|star>` line. [cmd: {python} -I scripts/test_skill_deps.py]

## Slices
- Slice 0, the agent wiring (decision D4, before PR #162 merges): R1 to R4.
- Slice 1, repair the timed loop: R5 to R7.
- Slice 2, one router: R8 to R13. R8 waits for the owner's `workflow.json` branch to be pushed.
- Slice 3, input detection: R14 and R15.
- Slice 4, no fix without a diagnosis: R16 and R17.
- Slice 5, goldfish hardening: R18 and R19.
- Slice 6, the intake watcher: R20 to R24.
- Slice 7, CI that runs only the affected skills: R25 to R28. Done before it: the gate already runs as six parallel shards on the phase 1 branch (about 4 minutes in place of 15).

## Status after R16 (2026-12-17)

- Slices 0 and 1 are built now. Slices 2 to 4, 6 and 7 are held until a bench on a task where plain sessions fail shows that the factory gains anything (see `docs/decisions.md`, 2026-12-17). R8 no longer builds on `workflow.json`: the router is one deterministic function in `pipeline.py`.

## Proposal: required truths as the execution graph (owner, 2026-12-17, not accepted yet)

- The spec's required truths already form a graph from backward reasoning: each RT has a parent, maps to constraints, names its requirements and carries a `check:` command. The proposal makes the RT the unit of work and of proof: an executor works toward one RT, and a separate verifier marks it satisfied only when its frozen `check:` passes on the merged commit. The loop picks the next RT whose children are satisfied, and stops on all satisfied, on the iteration cap, or after a set number of rounds with no RT changing state.
- It replaces a fixed step template (the shape that cost 8 to 10 times a plain session in R16) with work driven by what is still unproven.
- Conditions: every `check:` is a command, frozen and hashed at plan time, so the executor cannot rewrite it; the verifier is never the executor; cycles in the graph are run as a capped fixpoint, not as an order.
- It needs its own bench arm against a plain session on the harder task before anyone builds it into the conductor.

## Open questions
- The owner's `workflow.json` branch is not pushed yet. R8 builds on it, so its shape can still change R8, R9, R12 and R17.
- Which MCPs does the intake watcher read first? Jira, Mixpanel and Grafana are named. Jenkins and Argo CD are later.
- The headless session that the watcher starts uses the owner's subscription or API key. On a subscription, spend is an estimate, so the backstop cap is approximate there.
