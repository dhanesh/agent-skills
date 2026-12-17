# factory-pipeline

**Status: built.** `pipeline tick` ships with all eleven stages.

This skill is the scheduled driver of the software factory. One `pipeline tick` runs each
factory stage in order: sweep, incident probe, growth review, idea follow-up, sync, autopick,
plan, derive grant, build, release stage and digest. It prints one `STAGE: <name> <result>` line for
each stage. Each stage calls the tool of the skill that owns it. The tick uses no shell.

What runs today:

- Only one tick runs at a time in one repository (R14). The tick first takes a
  non-blocking lock on `.skill-contract/pipeline/.lock`. That directory is git-ignored.
  When another tick holds the lock, the tick prints `STOP: locked: ...`, changes nothing
  and exits 3. The lock stays held for the whole tick. When the tick stops or is killed,
  the system releases the lock.
- Before any stage, the tick checks the standing pipeline grant with spec-first-planning's
  `contract_check.py check-pipeline-grant` (R13). With no live grant (none, revoked,
  expired, stale or tracked by git), it runs no stage, prints
  `STOP: no-grant reason=<reason>` and exits 2.
- Before autopick, plan and derive grant, the tick checks the pipeline grant's caps
  against today's UTC counts (R15). Before build, it checks only the dispatch cap, so a
  grant that it already derived is never blocked by its own count. The
  caps are `max_plans_per_day`, `max_open_runs` and `max_dispatches_per_day`. Plans and
  open runs are counted by spec-first-planning `write_grant.py --pipeline-caps`, the same
  counter that refuses a derivation. Dispatches are counted from factory-conductor's run
  logs. At a cap, the tick prints `STOP: cap <name>`, records why in
  `.skill-contract/pipeline/cap-stops.jsonl` and skips the stages that the cap gates. A count that it cannot
  make is also a stop. The stages that only read, sweep or report still run.
- `sweep` runs ops-intake `intake sweep`.
- `incident-probe` runs incident-watch `incident probe` once, when `.release/recipe.json`
  exists. The stage line names the probe result, for example
  `STAGE: incident-probe ok probe=pass commands=4 failed=0`. With no recipe, it runs
  nothing and prints `STAGE: incident-probe skip no-recipe`. The probe runs only the
  recipe's read-only probes. It never runs a rollback, a deploy or another recipe command.
  When the probe opens an incident record, the stage imports the record's signal into
  the queue in the same tick, with ops-intake `intake import --format intake-signals-jsonl
  --source incident-watch`. The stage line then ends `incident=opened import=ok`.
- `growth-review` runs growth-review `growth auto` and imports its breaches with ops-intake
  `intake import`.
- `autopick` runs ops-intake `intake autopick`.
- `plan` drafts a spec for each picked item (R17). spec-first-planning's
  `intake_request.py` writes the spec skeleton into the git-ignored
  `.skill-contract/intake/specs/`. Then the owner's planner completes it. The planner is
  the `planner` argv in the pipeline grant, which the owner accepted. It never comes from
  the queue or the evidence. The tick hands the plan on only when `spec_lint.py
  --unattended` and `spec_to_tasks.py --allowlist` pass. Since 0.2.0, the prompt to the
  planner also asks for a `## Ontology` section in spec-first-planning's grammar, with the
  single bullet `- none` when the change adds or touches no concept that has two or more
  kinds. Otherwise it prints
  `PLAN: waiting <spec> reason=<reason>`, and the plan waits for the owner's read. The
  tick uses only the exit codes of these tools. It ignores what the planner says. A
  snapshot before and after the planner makes the plan wait when the planner changed any
  other file, the git config or hooks, or the spec-first-planning tools. Every git call of
  the tick is hardened against hooks and fsmonitor, the owner's own hooks included (also
  for sweep commands). A tamper poisons the tick: it prints `STOP: planner-tamper`, derives
  no grant, starts no build, puts every plan of the tick on the digest list and exits 4.
  Every Python tool runs as `python -I -S -B`, so no `.pth` file or `sitecustomize.py`
  loads. Before any planner runs, the tick pins every program that it or a tool runs by
  name (git included) to an absolute path, and takes a baseline of these programs, the
  interpreter and its stdlib. After the first planner, every tool runs with a private
  `PATH` that holds only wrappers to the pinned paths. A change to a pinned program
  poisons the tick before that program runs again. These guards are
  tripwires, not a sandbox: give the planner restricted tools. Shared libraries outside
  the interpreter's prefix, the OS, and files that the tick never runs are outside them. The snapshot skips `.skill-contract/runs/`, so a
  planner that forges or deletes run directories can lower the dispatch count. With no planner in the grant, the stage
  says `unavailable no-planner`.
- `derive-grant` runs spec-first-planning `write_grant.py --under-pipeline` for each plan
  that the plan stage hands on.
- `build` runs factory-conductor `conductor init` for one derived grant in each tick
  (R18). It picks the oldest grant that no conductor run names yet, from this tick or an
  earlier one. It starts the run only when no conductor run in the repository is
  unfinished, the work tree is clean and the grant covers the checked-out branch. The
  other grants wait, and a later tick builds them. The evidence gate is on when the plan
  names a verify skill that the repository has. When the grant has a `reentry` block,
  the stage then runs `conductor reentry install`. The stage never merges, pushes or
  changes a branch itself.
- `pipeline schedule install --every <minutes>` installs one timer that runs the tick
  (R16). The interval is 15 to 1440 minutes. Another value exits 2 and installs nothing.
  Install also needs a live pipeline grant. The timer is factory-conductor's own module
  (`reentry_timer.py`): launchd, a systemd user timer or cron, on the owner's machine.
  It runs the absolute interpreter and `pipeline.py` with the PATH that install ran with.
  `schedule status` shows the timer and `schedule uninstall` removes it.

- `release-stage` runs release-conductor `release stage` once for the release that
  `release prep` prepared (R19). It runs only after the owner merged the release pull
  request into the local default branch, and only while the owner's release grant covers
  the release. Until then it runs nothing, and the release waits for the owner
  (`release-merge` or `release-grant`) with the next command. It never writes or accepts
  a release grant, and it runs no other release command.
- `idea-follow-up` runs idea-validation's read-only `ideas list` and `ideas status <slug>`
  (R20). It lists each undecided idea with an assumption due within 3 days or expired,
  and puts it on the digest list with `ideas status <slug>` as the next command. It hands
  each `go` idea-brief envelope that `check-envelope` accepts and that has no plan yet to
  the plan stage, once. It never records a result, decides or hands off an idea.

- `digest` writes `.skill-contract/pipeline/digest.md` in the git-ignored state directory
  (R21). It lists each human gate that waits, with the command the owner runs next: a
  pull request to merge, a release grant to accept, a production deploy, a rollback, a
  plan waiting for a read, an idea decision, the planner-tamper marker and the cap stops.
  It reads state files only, and it runs none of the commands. Every value from a state
  file is shown as an escaped code span, so it cannot forge an entry.

A sibling skill that is not installed gives `unavailable`. The tick removes no human gate.

The design is in
[`docs/factory/2026-11-04-autonomous-factory-spec.md`](../docs/factory/2026-11-04-autonomous-factory-spec.md)
(requirements R12 to R21).

<!-- skill-graph:start -->
## Where it fits

<!-- Generated by scripts/gates/skill_graph.py from docs/skill-graph/graph.json. Do not edit this block by hand: edit the JSON, then run `make skill-graph`. -->

**Start here if** you want one tick to drive every factory stage and list what waits for you.

```mermaid
flowchart LR
  self_factory_pipeline["factory-pipeline"]
  subgraph callees["Calls"]
    direction TB
    out_factory_conductor["factory-conductor"]
    out_growth_review["growth-review"]
    out_idea_validation["idea-validation"]
    out_incident_watch["incident-watch"]
    out_ops_intake["ops-intake"]
    out_release_conductor["release-conductor"]
    out_spec_first_planning["spec-first-planning"]
  end
  self_factory_pipeline -->|"when: a tick has an unbuilt grant, or at schedule install<br/>why: conductor init starts one run per tick, its timer runs the tick"| out_factory_conductor
  self_factory_pipeline -->|"when: each tick, after the sweep<br/>why: its breaches go into the intake queue"| out_growth_review
  self_factory_pipeline -->|"when: each tick, before autopick<br/>why: it lists ideas due or expired and plans each go idea once"| out_idea_validation
  self_factory_pipeline -->|"when: each tick, right after the sweep, when a recipe exists<br/>why: its read-only probes find an incident, and the tick queues it"| out_incident_watch
  self_factory_pipeline -->|"when: each tick, after the grant check<br/>why: it sweeps, imports breaches and new incidents, picks queue items"| out_ops_intake
  self_factory_pipeline -->|"when: a prepped release is merged and its release grant is live<br/>why: release stage starts once, under the owner's release grant"| out_release_conductor
  self_factory_pipeline -->|"when: before any stage, and for each plan<br/>why: it checks the grant, drafts and checks specs, derives plan grants"| out_spec_first_planning
  classDef self stroke-width:4px,font-weight:bold
  class self_factory_pipeline self
```

An arrow from A to B means A sends work or data to B. `==>` contract envelope, `-->` required, `--o` handoff (you start the next skill), `-.->` optional (only when installed). The map of all skills is in the [root README](../README.md#how-the-skills-fit-together).
<!-- skill-graph:end -->

## Install

```bash
npx skills add dhanesh/agent-skills --skill factory-pipeline
```

## Usage

```sh
python3 factory-pipeline/assets/pipeline.py --root <repo> tick
python3 factory-pipeline/assets/pipeline.py --root <repo> schedule install --every 30
python3 factory-pipeline/assets/pipeline.py --root <repo> schedule status
python3 factory-pipeline/assets/pipeline.py --root <repo> schedule uninstall
```

Or ask the agent to "tick the pipeline". The stages, the result words and the way the tick
finds each skill are in [`references/overview.md`](references/overview.md).

## Layout

- `SKILL.md`: the agent-facing prompt.
- `references/overview.md`: the stages, the result words and the skill lookup.
- `assets/pipeline.py`: the `pipeline tick` and `pipeline schedule` commands.
- `assets/pipeline_testkit.py`: stub sibling skills for the tests, the eval and the
  feature-map recipe.
- `assets/test_pipeline_tick.py`: the tick's unit suite.
- `assets/test_pipeline_lock.py`: the one-tick lock's unit suite (R14).
- `assets/test_pipeline_caps.py`: the caps' unit suite (R15).
- `assets/test_pipeline_schedule.py`: the schedule's unit suite (R16). It installs only
  through the timer module's dry-run hooks.
- `assets/test_pipeline_incident.py`: the incident-probe stage's unit suite.
- `assets/test_pipeline_ideas.py`: the idea follow-up stage's unit suite (R20).
- `assets/test_pipeline_plan.py`: the plan stage's unit suite (R17).
- `assets/test_pipeline_ontology_prompt.py`: checks that the planner prompt asks for an
  Ontology section, and that SKILL.md carries 0.2.0.
- `assets/test_pipeline_build.py`: the build stage's unit suite (R18).
- `assets/test_pipeline_release.py`: the release stage's unit suite (R19).
- `assets/test_pipeline_digest.py`: the digest stage's unit suite (R21).
- `assets/test_factory_pipeline_smoke.py`: shape and status checks.
- `eval/run_eval.py`: an outcome eval that runs the tick on stub skills and grades its
  lines (see the repo's `docs/eval-standard.md`).
