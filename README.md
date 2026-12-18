# Agent Skills

Personal Agent Skills repository for installation through the open [`skills`](https://www.npmjs.com/package/skills) CLI.

## Install

### The whole software factory, as one Claude Code plugin

The `software-factory` plugin installs the 17 factory skills together, so no stage is
missing. It adds one command, `/software-factory:build <request>`, that picks the first
skill for you, and three agents for the builder, the reviewer and the verifier. When a run
starts with `conductor init --agents software-factory`, the conductor dispatches each role
as its agent, so the limits in the agent files apply: the builder cannot dispatch
subagents, and the reviewer and the verifier cannot edit files.

#### Install the plugin

In a Claude Code session, run:

```text
/plugin install software-factory --marketplace dhanesh/agent-skills
```

That one step works on Claude Code 2.1.275 or later. On an older version, do it in two steps:

```text
/plugin marketplace add dhanesh/agent-skills
/plugin install software-factory@dhanesh-agent-skills
```

From a terminal, the same two steps are:

```bash
claude plugin marketplace add dhanesh/agent-skills
claude plugin install software-factory@dhanesh-agent-skills
```

To check the install, run `/plugin` and look for `software-factory` on the Installed tab, or
type `/software-factory:` and look for `build` in the command list. To get a newer version,
run `/plugin marketplace update dhanesh-agent-skills`.

If you already installed some factory skills with `npx skills add`, remove those copies
(`npx skills remove <name>`) so that each skill loads only once.

#### Start the factory: `/software-factory:build`

Give the command what you have. It decides which skill starts the work, tells you which
skill it picked and why, and then runs that skill.

```text
/software-factory:build add a CSV export to the orders report
/software-factory:build review docs/prd/saved-searches.md
/software-factory:build I have an idea: let users share a reading list with a friend
/software-factory:build run the plan in .skill-contract/runs/<run-id>
/software-factory:build release the merged factory PR
/software-factory:build what broke in production this week?
```

| You give it | It starts with |
|---|---|
| An idea with no proof of demand | `idea-validation` |
| A PRD, user stories or a feature brief to review | `requirements-review` |
| A build request in a repo with no tests or CI | `agent-ready-rails` |
| A feature to plan, or "write a spec" | `spec-first-planning` |
| An approved task plan with an autonomy grant | `factory-conductor` |
| "Run the factory on a schedule" | `factory-pipeline` |
| A merged change to ship | `release-conductor` |
| Failures or issues to triage | `ops-intake` |
| A request to watch production | `incident-watch` |
| A closed incident to learn from | `bug-autopsy` |

The command skips no human gate. You still answer the planning questions, accept each
autonomy grant, merge each PR, say yes to each production deploy and approve each spend.

To run the whole factory unattended, start it once and let its timer drive it:

```text
/software-factory:build run the factory on this repo every 60 minutes
```

The timer runs on your own machine (launchd on macOS, a systemd user timer or cron on
Linux), so the machine must be on and you must be logged in.

The spec is [docs/factory/2026-12-16-software-factory-plugin-spec.md](docs/factory/2026-12-16-software-factory-plugin-spec.md).

### One skill at a time

Each skill installs independently. Use the `--skill` flag with the skill's directory name:

```bash
npx skills add dhanesh/agent-skills --skill <skill-name>
```

For example:

```bash
npx skills add dhanesh/agent-skills --skill agent-ready-rails
npx skills add dhanesh/agent-skills --skill ai-migration-operating-model
npx skills add dhanesh/agent-skills --skill base-in-reality
npx skills add dhanesh/agent-skills --skill bug-autopsy
npx skills add dhanesh/agent-skills --skill clean-code
npx skills add dhanesh/agent-skills --skill context-hygiene-kit
npx skills add dhanesh/agent-skills --skill crafting-self-prompting-loops
npx skills add dhanesh/agent-skills --skill factory-conductor
npx skills add dhanesh/agent-skills --skill factory-pipeline
npx skills add dhanesh/agent-skills --skill feynman-walkthrough
npx skills add dhanesh/agent-skills --skill growth-review
npx skills add dhanesh/agent-skills --skill idea-validation
npx skills add dhanesh/agent-skills --skill incident-watch
npx skills add dhanesh/agent-skills --skill jev-agent-setup
npx skills add dhanesh/agent-skills --skill knowledge-gardener
npx skills add dhanesh/agent-skills --skill okf-site-kit
npx skills add dhanesh/agent-skills --skill ops-intake
npx skills add dhanesh/agent-skills --skill release-conductor
npx skills add dhanesh/agent-skills --skill repo2skill
npx skills add dhanesh/agent-skills --skill requirements-review
npx skills add dhanesh/agent-skills --skill security-posture-audit
npx skills add dhanesh/agent-skills --skill spec-first-planning
npx skills add dhanesh/agent-skills --skill starlight-handbook-kit
npx skills add dhanesh/agent-skills --skill test-safety-net
npx skills add dhanesh/agent-skills --skill tmux-agent-herdr-lite
npx skills add dhanesh/agent-skills --skill mockstar-mock
npx skills add dhanesh/agent-skills --skill verification-skill-forge
npx skills add dhanesh/agent-skills --skill verifier-installer
npx skills add dhanesh/agent-skills --skill world-model-ledger
```

To install every skill in this repo, omit the `--skill` flag:

```bash
npx skills add dhanesh/agent-skills
```

<!-- skill-graph:start -->
## How the skills fit together

<!-- Generated by scripts/gates/skill_graph.py from docs/skill-graph/graph.json. Do not edit this block by hand: edit the JSON, then run `make skill-graph`. -->

Start with the skill that matches your question. For a new product idea, start with `idea-validation`. For a feature request, start with `spec-first-planning`. To check a PRD or user stories before engineering, start with `requirements-review`. To find what broke, start with `ops-intake`. To check product metrics, start with `growth-review`.

Outside the factory path, start with `agent-ready-rails` to make a repo safe for agents, or with `feynman-walkthrough` to learn a codebase.

You start each next skill yourself. The one exception is an approved grant: with it, `factory-conductor` takes a plan to an open PR without stopping.

```mermaid
flowchart TB
  subgraph st_find["1. Find work"]
    direction TB
    s_factory_pipeline["factory-pipeline"]
    s_growth_review["growth-review"]
    s_idea_validation["idea-validation"]
    s_incident_watch["incident-watch"]
    s_ops_intake["ops-intake"]
  end
  subgraph st_plan["2. Plan"]
    direction TB
    s_ai_migration_operating_model["ai-migration-operating-model"]
    s_requirements_review["requirements-review"]
    s_spec_first_planning["spec-first-planning"]
  end
  subgraph st_build["3. Build and verify"]
    direction TB
    s_crafting_self_prompting_loops["crafting-self-prompting-loops"]
    s_factory_conductor["factory-conductor"]
    s_verification_skill_forge["verification-skill-forge"]
  end
  subgraph st_ship["4. Ship"]
    direction TB
    s_release_conductor["release-conductor"]
  end
  subgraph st_rails["Make a repo safe for agents"]
    direction TB
    s_agent_ready_rails["agent-ready-rails"]
    s_clean_code["clean-code"]
    s_mockstar_mock["mockstar-mock"]
    s_security_posture_audit["security-posture-audit"]
    s_test_safety_net["test-safety-net"]
    s_verifier_installer["verifier-installer"]
  end
  subgraph st_knowledge["Learn and keep knowledge"]
    direction TB
    s_bug_autopsy["bug-autopsy"]
    s_feynman_walkthrough["feynman-walkthrough"]
    s_knowledge_gardener["knowledge-gardener"]
    s_okf_site_kit["okf-site-kit"]
  end
  s_factory_conductor ==>|"run result"| s_ops_intake
  s_idea_validation ==>|"go: idea brief"| s_spec_first_planning
  s_ops_intake ==>|"picked item"| s_spec_first_planning
  s_release_conductor ==>|"release result"| s_ops_intake
  s_spec_first_planning ==>|"plan for a loop"| s_crafting_self_prompting_loops
  s_spec_first_planning ==>|"plan + grant"| s_factory_conductor
  s_spec_first_planning ==>|"plan names the item"| s_ops_intake
  s_spec_first_planning ==>|"release defaults"| s_release_conductor
  s_spec_first_planning ==>|"grant"| s_test_safety_net
  s_spec_first_planning ==>|"grant"| s_verifier_installer
  s_agent_ready_rails -->|"loop rails"| s_crafting_self_prompting_loops
  s_factory_conductor -->|"no grant, or workflow next"| s_spec_first_planning
  s_factory_conductor -->|"feature not mapped"| s_verification_skill_forge
  s_factory_pipeline -->|"build and schedule"| s_factory_conductor
  s_factory_pipeline -->|"growth review"| s_growth_review
  s_factory_pipeline -->|"idea follow-up"| s_idea_validation
  s_factory_pipeline -->|"incident probe"| s_incident_watch
  s_factory_pipeline -->|"sweep and autopick"| s_ops_intake
  s_factory_pipeline -->|"release stage"| s_release_conductor
  s_factory_pipeline -->|"grant check"| s_spec_first_planning
  s_growth_review -->|"metric breach"| s_ops_intake
  s_incident_watch -->|"recipe probes"| s_release_conductor
  s_release_conductor -->|"no verify skill"| s_verification_skill_forge
  s_spec_first_planning -->|"security baseline"| s_security_posture_audit
  s_spec_first_planning -->|"gate-plan, verify, contract"| s_verification_skill_forge
  s_agent_ready_rails --o|"hollow test rail"| s_test_safety_net
  s_agent_ready_rails --o|"weak R1 or R2"| s_verifier_installer
  s_ai_migration_operating_model --o|"pack ready"| s_crafting_self_prompting_loops
  s_ai_migration_operating_model --o|"new behaviour"| s_spec_first_planning
  s_bug_autopsy --o|"ontology proposal"| s_spec_first_planning
  s_factory_conductor --o|"PR merged"| s_release_conductor
  s_incident_watch --o|"closed incident"| s_bug_autopsy
  s_incident_watch --o|"incident signal"| s_ops_intake
  s_requirements_review --o|"reviewed requirements"| s_spec_first_planning
  s_test_safety_net --o|"seam list"| s_clean_code
  s_verifier_installer --o|"only a smoke test"| s_test_safety_net
  s_bug_autopsy -.->|"re-pin bundle"| s_feynman_walkthrough
  s_feynman_walkthrough -.->|"many bundles"| s_knowledge_gardener
  s_feynman_walkthrough -.->|"website"| s_okf_site_kit
  s_growth_review -.->|"spend check"| s_factory_conductor
  s_idea_validation -.->|"spend check"| s_factory_conductor
  s_knowledge_gardener -.->|"re-pin subject"| s_feynman_walkthrough
  s_knowledge_gardener -.->|"rebuild site"| s_okf_site_kit
  s_test_safety_net -.->|"HTTP boundary"| s_mockstar_mock
  classDef entry stroke-width:3px
  class s_agent_ready_rails,s_ai_migration_operating_model,s_bug_autopsy,s_clean_code,s_crafting_self_prompting_loops,s_factory_pipeline,s_feynman_walkthrough,s_growth_review,s_idea_validation,s_incident_watch,s_mockstar_mock,s_ops_intake,s_requirements_review,s_security_posture_audit,s_spec_first_planning,s_test_safety_net entry
```

How to read it. An arrow from A to B means A sends work or data to B.

- `==>` thick arrow, **contract**: a skill-contract envelope (a typed, checked file) goes to the next skill.
- `-->` solid arrow, **required**: a step runs the next skill, or needs it first.
- `--o` circle end, **handoff**: the result goes to the next skill, and you start that skill.
- `-.->` dashed arrow, **optional**: used only when you install the next skill.
- A thick border marks a good place to start.

The diagram shows the 22 linked skills and all 44 links. It leaves out 7 skills that work alone: `base-in-reality`, `context-hygiene-kit`, `jev-agent-setup`, `repo2skill`, `starlight-handbook-kit`, `tmux-agent-herdr-lite` and `world-model-ledger`. They call no skill, and no skill calls them.

Each skill's README has a smaller diagram with its own callers and callees, and the full when and why of each link.
<!-- skill-graph:end -->

## Software factory

The long-term aim of this collection is an autonomous software factory for an indie developer:
idea → spec → build → verify → review → release → operate → support → growth. **Today it is a
set of skills a human orchestrates, not yet autonomous.** You choose the next skill and confirm
each handoff. The build step can now run unattended from an approved plan to an open PR (see
[Unattended mode](#unattended-mode-partial)), and a merged change can be carried to verified
production with your single production yes (see [Release](#release-merged-change-to-production)).
Operational signals (failed releases, red CI, issues) can be ranked into a local queue and carried
back into planning when you pick an item (see [Operate → planning](#operate--planning)). An idea
can be tested against pre-registered pass and kill thresholds before it is planned, and a `go`
hands it to planning (see [Idea → plan](#idea--plan)); you run the experiments yourself.
Product metrics can be checked against thresholds you register first, and a breach goes into
the same queue (see [Growth → queue](#growth--queue)).
Incident response, support, launch and pricing stay with you. Launch and pricing are outside what the factory automates, by design: the agent never publishes, changes a price or spends. The evidence behind this section, and the gaps, are
in the dated [readiness assessment](docs/factory/2026-09-19-assessment.md).

### Which skills cover which stage

Each status is the most conservative of three blinded answers under the status rubric below: Claude, and two runs of Jev (2026-11-06, after the autonomous-factory runs; method and verdicts in the [stage re-judgment](docs/factory/2026-11-06-stage-rejudgment.md); the first one, before those runs, is [2026-11-03](docs/factory/2026-11-03-stage-rejudgment.md)). Earlier, Jev re-judged the whole repo after the portability retrofit and spend requests (AC10, 2026-10-13, at `859eb0c`). Q1 is yes: the repo can act as a factory for whoever installs all or a subset of the skills, with launch and pricing out of scope by design (0.88, confident; 0.70 with the earlier method, which showed Jev its past scores). Unattended mode stays partial (Q3 leans yes, 0.71, uncertain). The factory is not complete (0.22).

**Status rubric.** A row's status judges the stage's core job only. How work passes from one stage to the next is judged in the Stage handoffs row.

- `covered`: one or more skills do the stage's core job, and no limit weakens it.
- `covered, with limits`: the skills do the core job. The row names each limit that weakens the proof or leaves a step to you. A limit that you chose (launch, pricing, spend, merge, deploy, external messages) does not lower a row.
- `partly`: part of the core job has no skill. The row names that part after "Limits:".
- `missing`: no skill does the core job.
- `out of scope, by design`: the owner decided that the factory does not do this stage.

**Limit tags.** The text after "Limits:" is a list of items separated by `;`. Each item starts with exactly one tag: `[decision]` (a limit that you chose), `[trust]` (a limit on how far the proof can be trusted, for example a claim that no tool checks) or `[open]` (a gap that the factory still has). A row whose items are all `[decision]` is `covered`.

| Stage | Skills | Status |
|---|---|---|
| Idea validation | `idea-validation` turns an idea into a brief whose riskiest assumptions each carry a test, a metric, pass and kill thresholds and a deadline, registers it before any result, computes GO, KILL, STALLED or PENDING from the results you report, flags a critical assumption you drop later, and hands a `go` to `spec-first-planning` as an `idea-brief/v1` envelope; `factory-pipeline` lists each idea with an assumption due within 3 days or expired, and plans each `go` idea once. Limits: [decision] you run every experiment (the agent never publishes, sends or spends); [decision] you record each experiment result and make each decision, so the stage cannot run unattended; [trust] results are claimed, not proven | covered, with limits |
| Requirements / spec | `spec-first-planning`; `requirements-review` reviews a PM's PRD or user stories before planning and lists the questions for the stakeholders | covered |
| Design / plan | `spec-first-planning` compares 2 to 4 solution options under typed constraints and compiles the plan into dependency waves with a critical path; `clean-code` (architecture), `ai-migration-operating-model` (migrations). Limits: [trust] architecture is advice, not a checked design artifact; [open] the migration control pack covers migrations only | covered, with limits |
| Build / execute | `factory-conductor` runs an approved plan to an open PR under a grant; `factory-pipeline` starts `conductor init` for each plan whose grant it derived, one plan at a time; `crafting-self-prompting-loops` designs a loop but does not run it; `tmux-agent-herdr-lite` supervises agents; `mockstar-mock` mocks dependencies. Limits: [decision] you merge the PR; [decision] a crashed run resumes on its own only on an always-on host; [decision] at most one build starts per tick, so plans reach a PR one at a time; [trust] the proof is as strong as each task's verify commands | covered, with limits |
| Test / verify | `verifier-installer`, `test-safety-net`; `verification-skill-forge` generates a verify skill that drives the running app and records SHA-bound evidence, which `factory-conductor`'s evidence gate requires before a merge. A feature can also state a contract whose clauses carry a stronger proof: `proved` (Verus), `bounded` (Kani) or `property` (proptest, Hypothesis, fast-check, rapid), with a caught mutant for the last two. A plan's `[tier: ...]` hint sets the weakest tier the gate accepts, and `verifier-installer` prints one `BACKEND:` line for each of these proof tools it finds. Limits: [trust] no `proved` or `bounded` backend for Python, TypeScript or Go yet | covered, with limits |
| Review | `factory-conductor` dispatches a fresh reviewer that judges each task's diff against its requirement and acceptance criteria, and `conductor brief reviewer` prints the same filled brief for any task of a plan envelope and a base ref, with no run; `clean-code`, `security-posture-audit`, `base-in-reality`. Limits: [trust] a PR written in an attended session gets a review against its spec only when it has a plan envelope and you ask for the brief | covered, with limits |
| Release / deploy | `release-conductor` preps the release PR, stages the merged commit behind an independent verifier's evidence, deploys to production only on your explicit yes, proves production runs it, and rolls back only on your yes; `factory-pipeline` runs `release stage` once after you merge the release PR, under the release grant you accepted. Limits: [trust] the yes is claimed, not proven; [trust] production checks are only as good as your `prod_smoke` list; [trust] with a rebuild, staging verified the same source, not the same bytes; [open] the pipeline sees your merge only after the default branch is pulled into the clone | covered, with limits |
| Operate → planning | `ops-intake` reads failed releases, failing CI on the default branch, GitHub issues and (through a JSON-lines transform) Jira or Linear, ranks them into a local queue, and hands each picked item to `spec-first-planning` as an `intake-item/v1` envelope; a verified release that holds the fix marks it resolved. `intake sweep` runs the read-only sources you committed, and `intake autopick` picks items that match the pick policy you registered; `factory-pipeline` runs both on a schedule. A squash merge resolves its item when the run opens its PR with `gh pr create`, because `factory-conductor` then writes the PR number in the run-result. Limits: [trust] it cannot enforce that MCP calls are read-only; [decision] rebase merges and partial runs need your `resolve`; [decision] items outside your pick policy wait for you; [decision] Jira and Linear come in through documented conversion recipes, not dedicated readers | covered, with limits |
| Operate / incident | `incident-watch` runs only the recipe's read-only production checks, opens one incident record after 2 failed probes in a row with the probe output, the last release and the recent CI runs, sends it to `ops-intake` as an `incident` signal, shows the recipe's rollback command and the `release-conductor` command that asks you, and `incident close` hands the record to `bug-autopsy`; `agent-ready-rails` Tier 2 (audit). `factory-pipeline` runs `incident probe` on each tick, on the timer you install, and sends a new incident to `ops-intake` when you enable that source. Limits: [decision] the factory detects and triages, and you mitigate: a rollback or deploy is never granted; [trust] detection is only as good as the recipe's checks; [decision] detection runs only as often as your tick timer, so an incident opens after 2 failed ticks in a row | covered, with limits |
| Support / feedback | `ops-intake` reads support messages, app reviews and feedback-form answers through `feedback-jsonl`, groups them by topic into one counted item each, redacts email addresses and phone numbers, and hands the item you pick to `spec-first-planning` like any other. Limits: [decision] you export the messages and the agent transforms the export; [trust] the agent chooses the topics; [trust] redaction is a safety net, not a guarantee; [decision] nobody replies to a customer through the factory (the agent can draft a reply for you) | covered, with limits |
| Growth / monetise | `growth-review` checks the metrics you export against warn and breach thresholds you register before the data comes in, reports OK, WARN, BREACH or NO_DATA per metric for the last complete UTC period, keeps judging on the registered thresholds when the plan is edited afterwards (`+stale`), and sends each breach to `ops-intake` through `intake-signals-jsonl`; `growth auto` reviews on its own when the export you registered changed, and `factory-pipeline` runs it each tick. Limits: [decision] you export the data and set the thresholds; [decision] launch and pricing stay manual (the agent never publishes, emails, changes a price or spends); [decision] the money ledger is in `factory-conductor`; [open] no forecasts or statistics | covered, with limits |
| Knowledge / docs | `feynman-walkthrough`, `okf-site-kit`, `knowledge-gardener`, `starlight-handbook-kit`, `bug-autopsy`; agent memory: `world-model-ledger`, `context-hygiene-kit` | covered |
| Stage handoffs | skill-contract envelopes carry work from one stage to the next (`idea-brief`, `task-plan`, `intake-item`, `autonomy-grant`, `pipeline-grant`, `run-result`); `factory-pipeline`'s `pipeline tick` moves work through the stages on its own under one pipeline grant (sweep, growth review, idea follow-up, sync, autopick, plan, derive grant, build, release stage, digest), on a timer you install, and writes each human gate that waits to one digest file with the exact command you run next. Limits: [decision] every merge, deploy, rollback, spend, external message, delete, idea experiment and idea decision waits for you; [decision] a plan from an untrusted item runs unattended only when every check command matches your committed allowlist; [trust] the guard against a planner that edits the tick's own tools is a tripwire, not a sandbox | covered, with limits |
| Governance | `security-posture-audit`, `base-in-reality`, `agent-ready-rails` (audit), `crafting-self-prompting-loops` (per-loop budget), `factory-conductor` (run token and dollar caps, enforced when the grant opts in, metered from the usage the agent claims from its harness; a project money ledger whose check only refuses a spend over the human's monthly caps and never approves one, so every spend stays the human's decision and recorded spend is a claim). The autonomy grant is the gate policy of skill-contract commandment 10, and six skills check it before they act. A pipeline grant (7 days at most) caps plans per day, open runs and dispatches per day, every grant derived from it names it, and the kill switch revokes them all. Limits: [trust] token and dollar caps are metered from usage that the agent claims; [trust] the pipeline's own state folder, which holds the cap counts, is outside the tamper check | covered, with limits |

### Recipes that work today

Each recipe is one install command. A human drives the steps between skills.

**Plan → loop.** Turn a fuzzy request into a spec and task plan, then design the loop that
executes it, handing off a `task-plan/v1` envelope.

```bash
npx skills add dhanesh/agent-skills --skill spec-first-planning --skill crafting-self-prompting-loops
```

**Idea → plan.** Test an idea against pre-registered pass and kill thresholds, then plan it
after your `go`. You run the experiments; the agent records what you report.

```bash
npx skills add dhanesh/agent-skills --skill idea-validation --skill spec-first-planning
```

**Growth → queue.** Check your exported metrics against thresholds you registered first, and
send each breach into the ops-intake queue. You export the data and set the thresholds.

```bash
npx skills add dhanesh/agent-skills --skill growth-review --skill ops-intake
```

**Make a repo agent-ready.** Audit the repo's rails, install the format/build/test loop and CI,
add characterisation tests, then act on the seam list. Run them in that order.

```bash
npx skills add dhanesh/agent-skills --skill agent-ready-rails --skill verifier-installer --skill test-safety-net --skill clean-code
```

**Audit claims and security.** Check the codebase's algorithms and business rules against cited
sources, and its security hygiene, with design review alongside.

```bash
npx skills add dhanesh/agent-skills --skill base-in-reality --skill security-posture-audit --skill clean-code
```

**Knowledge loop.** Explain a codebase or subject into an OKF bundle, publish it as a site, keep
it fresh, and file post-mortems into the same bundle.

```bash
npx skills add dhanesh/agent-skills --skill feynman-walkthrough --skill okf-site-kit --skill knowledge-gardener --skill bug-autopsy
```

### Unattended: plan to PR

Two skills take an approved plan to an open pull request without you: `spec-first-planning`
writes the plan and the grant, and `factory-conductor` runs it. Nothing else is required.
`verifier-installer` and `test-safety-net` are optional extras that honour the same grant.

```bash
npx skills add dhanesh/agent-skills --skill spec-first-planning --skill factory-conductor
```

You need macOS or Linux (the conductor does not start on Windows), Python 3.10 or newer, git
2.31 or newer, an agent harness that can dispatch subagents (Claude Code can), and the `gh` CLI
for the PR step (see "Without `gh`" below).

**Start the factory.** Say "unattended" in so many words: `spec-first-planning` runs a light,
attended pass by default and never escalates by itself, and only the unattended mode ends in
a grant the conductor can run under. On a working branch (step 1), ask:

```text
Use spec-first-planning in unattended mode to plan: <your feature, in a sentence or two>.
When the grant is written, hand the plan to factory-conductor and run it.
```

0. **(Evidence-gated runs only) Generate the verify skill first.** Before planning, ask
   `verification-skill-forge` to "make a verify skill for this app" and let it finish its live
   run. The plan's `[feature: …]` hints name entries in that skill's feature map, so the map
   has to exist before the spec does.
1. **Plan unattended and approve the grant.** On a working branch that is not your default
   branch (for example `git switch -c factory/work`; any name but `factory/<plan-slug>`, which
   the conductor creates as its run branch), give the prompt above. The skill runs the full
   planning loop, asks every decision up front in one batched round, writes the plan as a
   `task-plan/v1` envelope, and shows you the grant: the action classes it covers, the branch
   pattern, the expiry (7 days at most) and the budget. Say yes, and it writes the grant. Push
   that working branch (`git push -u origin <branch>`): the PR targets it.
2. **`conductor init`.** `spec-first-planning` hands the plan to `factory-conductor`, or you
   say "run the plan". The conductor checks the plan, the grant and the branch, then runs
   `conductor init --plan <envelope>`, which creates the run branch `factory/<plan-slug>`.
3. **Hand off.** Walk away. For each task the conductor dispatches a fresh executor in its own
   worktree, re-runs the task's verify commands itself, has a fresh reviewer judge the diff
   against the requirement, and merges only what passed both. If the session dies, a new one
   picks the run up with `conductor resume`.
4. **(Optional) re-entry.** Consent to re-entry in the grant (the planner asks for your agent
   command); the conductor installs a timer that resumes the run with that command if the
   session dies.

**What you get back:** one open PR from `factory/<plan-slug>` against your working branch,
holding every task that passed verify and review, re-verified together on the merged branch
before the push. The PR body and a `run-result/v1` envelope list each task's proof, and every
parked task with its reason or its open question. If proven tasks break each other once merged,
nothing is pushed and the run says which checks failed.

**Evidence-gated runs (optional, recommended).** Tests passing is not verification. Add
`verification-skill-forge`, let it generate a `verify-<app>` skill for your app, and plan
unattended with `[feature: …]` and `[proof: …]` on every requirement. The plan then carries a
`verification` block and the conductor merges a task only after a verifier other than its
writer has driven the running app and recorded evidence bound to that exact commit, for
every feature the diff touches. Without the block the conductor runs as before and says
`evidence_gate=off`. A requirement with `[tier: ...]` and `[contract: <feature>:C<n>]` hints
also needs a proof record at that tier or stronger for each clause; the gate refuses a
changed contract and an added Rust escape hatch (`assume(`, `admit(`, `external_body`), and
`conductor status` prints one `ASSURANCE:` line per feature.

```bash
npx skills add dhanesh/agent-skills --skill spec-first-planning --skill factory-conductor --skill verification-skill-forge
```

**What stays with you:** merging the PR; answering parked questions; renewing the grant if it
lapses mid-run; and every merge, deploy, spend, external message, delete, or change to CI
configuration, which no grant covers and which always asks you.

**One limit:** re-entry runs on this machine and needs it on, with you logged in. It is not
a hosted service.

**Without `gh`.** The conductor pushes the run branch and then runs `gh pr create`. With no
`gh` on the machine, `finish` prints `REMOTE: pending pr` and stops there: the run is complete
and the branch is pushed. Open the PR yourself from `factory/<plan-slug>` against your working
branch, using the run report the agent gives you (or `conductor trail` and the `run-result/v1`
envelope it names) as the body. A grant whose `open_pr` gate is `ask` stops at the same point
by design, so the agent asks you before any PR is opened.

**Harness notes.**

- **Keep the run state out of commits.** The spec, the plan envelope and the run's state live
  under your working tree but are never committed, and the grant is listed in
  `.git/info/exclude` so a commit cannot carry it. `conductor init` also writes a `*`
  `.gitignore` into `.skill-contract/`, so its files do not show in `git status`. A harness
  hook that insists on a clean tree (some "commit before you stop" hooks do) can still ask
  about your spec directory. Add that directory to `.git/info/exclude` yourself rather than
  committing it, since a committed grant covers nothing. Do not ask an unattended agent to
  do it: Claude Code refuses a write under `.git/` when nobody can approve it.
- **Unattended sessions cannot write under `.claude/` or `.git/`.** Claude Code asks before
  any write there, and with nobody to answer, it refuses. The factory's own scripts do those
  writes. A verify skill's files change through `forge.py write` and `forge.py replace`.
- **Permission classifiers may refuse a step.** An auto-approval mode can decline something
  the factory would otherwise do, such as running an installer that edits your agent's global
  instructions. The agent then stops and tells you; it does not route around the refusal, and
  you decide whether to allow it.
- **Agent ids at spawn.** Harnesses that only assign a subagent's id when it starts (Claude
  Code does) use `conductor start <task> --owner-later` and then `conductor owner <task>
  --owner <id>`; the agent does this for you, and verify refuses a task until its owner is
  recorded.

### What happens when you install a subset

- **Skills that adopt [skill-contract](docs/skill-contract/SPEC.md)** find each other at handoff
  time and hand off a validated envelope, after asking you first unless a grant covers it. Today
  eight skills adopt it, and the handoffs are `spec-first-planning` → `crafting-self-prompting-loops`
  and `spec-first-planning` → `factory-conductor` (a `task-plan/v1` envelope, with its
  `autonomy-grant/v1`), which returns a `run-result/v1` envelope. `release-conductor` consumes
  its own release grant (and a planning grant's release defaults) and provides a
  `release-result/v1` envelope. `ops-intake` provides an `intake-item/v1` envelope that
  `spec-first-planning` reads as a request, and consumes the task-plan, run-result and
  release-result envelopes to follow the item to resolved. `idea-validation` provides an
  `idea-brief/v1` envelope that `spec-first-planning` reads as a request.
- **A missing consumer is not an error.** The producer reports `NO_CONSUMER`, gives you the
  envelope path, and finishes normally.
- **Every other link between skills is prose.** A skill says "use X next". If X is not installed,
  the step is skipped, and nothing tells you what you lose.
- **Reinstall copies installed before the contract merged.** They carry no contract block, so
  discovery cannot see them.

### Release: merged change to production

`release-conductor` carries what you merged to verified production. Once per project it writes
a release recipe (`.release/recipe.json`: your build, staging and production deploy, rollback,
health, version probe, staging checks and read-only production smoke checks), which you merge
like any other change. Then, per release:

1. `prep`, with your yes to a release grant (staging deploys and tag pushes for this version
   only, 7 days), bumps the version, writes the changelog and opens the release PR. You merge it.
2. `stage` builds the merged commit, waits for a verifier other than the agent to record
   evidence for every feature of your verify skill (from `verification-skill-forge`) at exactly
   that commit, deploys to staging, checks the version there, runs the staging checks and tags.
3. `deploy` shows you the version, commit, evidence, recipe digest and the exact deploy and
   rollback commands, and deploys only after your explicit yes for this release.
4. `verify-prod` proves production reports the release and runs only the smoke checks; a
   failure asks you before `rollback` runs.

No grant ever covers a production deploy or a rollback, and the tool refuses to release while
any grant's headless allowlist could reach them. A deploy whose outcome is unknown is never
re-run. Your yes is recorded as claimed, because an agent with a shell could forge it.

```bash
npx skills add dhanesh/agent-skills --skill verification-skill-forge --skill release-conductor
```

### Operate → planning

`ops-intake` answers "what broke?". The agent runs your read-only sources (`gh issue list`,
`gh run list`, release-conductor's `release status`, or a Jira or Linear MCP search through a
JSON-lines transform) and pipes each output into `intake.py`, which runs no command and opens
no socket. It dedupes and ranks the signals into a git-ignored local queue. You pick an item;
the tool writes an `intake-item/v1` envelope, and `spec-first-planning` drafts a spec that keeps
the evidence in an "External evidence (untrusted)" section and shows you every check command
word for word before you approve the plan. A later sync marks the item planned, then resolved
when a verified release contains every merge of the plan's run. Intake never writes to a
tracker and never picks or dismisses for you. Support messages, app reviews and form answers
come in the same way: you export them, the agent transforms the export to one line per
message with a topic, and intake groups each topic into one counted item, with email
addresses and phone numbers redacted. Nobody replies to a customer through the factory.

```bash
npx skills add dhanesh/agent-skills --skill ops-intake --skill spec-first-planning
```

### Idea → plan

`idea-validation` answers "is this worth building?". You and the agent write
a brief: the problem, the user, the value, and the riskiest assumptions, each with a test, a
metric, a pass and a kill threshold and a deadline. You confirm it, and the tool registers it
before any result comes in, so a later threshold change makes the earlier results stale. You
run the experiments (interviews, a landing page, a price test) and report each result; the
agent never publishes, sends or spends. The tool computes the verdict, and desk research alone
never passes a critical assumption. When you decide `go`, `spec-first-planning` starts a spec
from the `idea-brief/v1` envelope, with any override or dropped critical assumption shown at
the top and the evidence quoted as untrusted. Results are claimed, not proven: the tool cannot
see your experiment.

```bash
npx skills add dhanesh/agent-skills --skill idea-validation --skill spec-first-planning
```

### Growth → queue

`growth-review` answers "are our numbers where we said they would be?". You and the agent
write a metrics plan: for each metric a direction, a period, a warn line and a breach line.
You register it before the data comes in; the agent cannot. You export the numbers, and the
tool reviews the last complete period of each metric. A threshold edit after registration
does not hide a breach: the review keeps the registered thresholds, marks every line
`+stale` and still sends the breach on. Each breach becomes one `ops-intake` item, ranked
with failed releases and red CI. The data stays in a git-ignored directory and goes to no
model. Launch and pricing stay manual.

```bash
npx skills add dhanesh/agent-skills --skill growth-review --skill ops-intake
```

### Unattended mode: partial

`spec-first-planning` 2.x can plan unattended, and — after you say yes — write a
skill-contract [autonomy grant](docs/skill-contract/SPEC.md): a spec-linked envelope that
covers chosen action classes, on branches matching a pattern, for at most 7 days. Six skills honour it:
`spec-first-planning`, `crafting-self-prompting-loops`, `verifier-installer` and
`test-safety-net` each call `check-grant` before falling back to their own ask, and
`factory-conductor` and `release-conductor` call it before every consequential step.

What a grant can and cannot do:

- it covers only reversible work: local edits and commits, pushing a branch, opening a PR, and,
  in a release grant, a staging deploy and a tag push your CI does not deploy from;
- merge, deploy, spending money, sending an external message, and deleting always ask you —
  no grant can change that;
- there is no signing: no `require_signature`, no `.sig`, no signature levels;
- a grant lives at most 7 days, and it never covers your repo's default branch (`main`/`master`),
  no matter what its branch pattern says;
- a grant is yours alone: it is kept out of commits, and a committed grant covers nothing;
- a push or PR whose commits change CI configuration (`.github/workflows/` and the like) asks
  you, because CI runs with the repository's secrets.

**Unattended runs now reach an open PR.** `factory-conductor` runs a whole plan inside that
grant (roadmap step 4). It gives each task its own worktree and a fresh executor, re-runs the
task's own verify commands itself, has a fresh reviewer judge the diff against the requirement,
merges only what passed both into one `factory/<plan-slug>` run branch, and ends by pushing
that branch and opening one PR. A failing or undecidable task is parked with its reason and the
rest of the plan goes on. Its limits:

- the proof is only as strong as each task's verify commands; before the push the conductor
  re-runs every proven task's checks on the merged run branch, so tasks that each pass alone
  but break each other once merged stop the run and are never pushed; the push is exactly the
  commit that re-run verified, and a branch that moved after it is not pushed; CI on the pushed branch
  is still the independent check outside your machine, and the reviewer is the one check that
  looks past weak verify commands;
- cost is always bounded, by dispatches and by wall clock: when the grant sets no dispatch cap
  the conductor derives one from the plan's size (each dispatch a resume asks for counts too),
  and the grant's expiry caps a run at 7 days from the newest grant;
  repairs per task and parallelism are enforced too (2 each by default); tokens and dollars
  are recorded, and enforced only when the grant opts in (`budget.enforce`): the runtime does
  not expose usage, so the agent reports each dispatch's usage from its harness, and the run
  stops at the cap or when a finished dispatch has no report;
- a crashed or interrupted run is resumable by a fresh session with no memory of it:
  `conductor resume` prints the exact next step for every task in flight; if the grant has
  lapsed, the run waits for you to renew it rather than ending itself;
- a question the grant does not answer parks that task for you: the conductor does not answer it
  itself;
- to anyone receiving the run result, its per-task proofs read as claims until they re-run them
  or CI on the pushed branch reports them;
- an executor running as your OS user could forge the run's local state; the reviewer, CI on
  the pushed branch and your merge are the defence, so merging the PR is always yours.

```bash
npx skills add dhanesh/agent-skills --skill spec-first-planning --skill factory-conductor --skill verifier-installer --skill test-safety-net
```

The design and the gap analysis are in
[the assessment's unattended-mode section](docs/factory/2026-09-19-assessment.md#6-unattended-mode-q3-gap-analysis).

## Skills

| Skill | Description |
|-------|-------------|
| [`agent-ready-rails`](agent-ready-rails/) | Read-only audit scoring how ready a repository is for coding agents — grades six rails (runnable verifiers / the format·build·test feedback loop, green-CI ground truth, a copyable house style, navigable context, scoped trusted tools, and human checkpoints with reversibility) from observed repo evidence and emits a severity-ranked readiness scorecard with a leverage-ordered fix list. Optionally installs the missing rails. Grounded in Spotify's Honk case; audits the engineering *system* agents run inside, not code correctness. |
| [`ai-migration-operating-model`](ai-migration-operating-model/) | Run a code migration (language port, framework/SDK upgrade, service rewrite) as an operating model — rulebook + queues + reviewers + objective verification — instead of a pile of agent edits. Builds the judge first (golden scenarios + a shipped parity differ), then a lint-clean Migration Control Pack (rulebook, dependency map, gap inventory, portability test plan, parity script, work queue, reviewer prompts, phase gates). Four standalone invocations mirror the model's parts: `economics`, `judge`, `pack`, `qualify` — and "don't migrate yet" is a first-class verdict. Complements `spec-first-planning` and `crafting-self-prompting-loops`. |
| [`base-in-reality`](base-in-reality/) | Read-only, research-grounded repo audit — extracts falsifiable claims across algorithm/architecture/business-logic layers, routes each to authoritative sources (arxiv, PubMed, Scholar, JSTOR, OpenAlex, Crossref, Semantic Scholar + NIST/RFC/OWASP/ISO/regulators), verifies against fetched evidence, and adversarially refutes before emitting a severity-graded cited report. No fabricated citations: ungrounded claims are reported as `UNCONFIRMED`. |
| [`clean-code`](clean-code/) | Applies Robert C. Martin's Clean Code, Clean Architecture and Clean Craftsmanship principles when writing, reviewing, refactoring or designing software — meaningful names, small single-purpose functions, SOLID, simple design, component cohesion and the Dependency Rule, testability, concurrency and cross-cutting concerns. Triggers on ordinary phrasing ("review this PR", "this class is doing too much") rather than requiring the term, and right-sizes: it pushes the simplest design that fits instead of imposing layers everywhere. Progressive disclosure — an always-on L1 with eight L2 references loaded per decision. |
| [`context-hygiene-kit`](context-hygiene-kit/) | Install a bounded, scored, tiered context cache into a Claude Code project — keeps working memory lean (anti-bloat) and rot-proof across compactions (anti-rot) via a stdlib Python ledger, a deterministic per-turn transcript harvester, and Stop/PreCompact/SessionStart hooks. Replaces lossy local-model session-summarisers with a lossless one; ships with a 27-test install gate. |
| [`crafting-self-prompting-loops`](crafting-self-prompting-loops/) | Design and build sound self-prompting loops — draft→critique→revise, autonomous task loops, multi-agent orchestration, and human-checkpointed loops. Produces a filled loop spec, a runnable scaffold, and bakes in the mandatory safety properties (hard-stop backstop, trusted/untrusted two-channel boundary, and a typed loop boundary validating carried state before it feeds the next iteration). |
| [`feynman-walkthrough`](feynman-walkthrough/) | Understanding-first walkthrough guide (formerly `desirable-difficulty`) — walks a learner through any subject, codebase, or whitepaper with Feynman-grade simplicity and research-backed structure (map → segments → concrete examples), checks understanding only *after* the walkthrough to steer re-coaching, and delivers a standalone reference explainer persisted as a Google Open Knowledge Format (OKF v0.1) bundle with source fingerprints pinned, so later sessions can detect drift and refresh diff-aware. Spaced-retrieval recall tooling included but strictly opt-in. |
| [`okf-site-kit`](okf-site-kit/) | Turn any Open Knowledge Format (OKF v0.1) bundle into a beautiful browsable static website — a stdlib generator emits a complete Astro + Starlight project with a hero landing page, per-concept pages carrying OKF metadata panels (type badge, tags, resource, producer keys), rewritten internal links, a changelog from `log.md`, and full-text search. Covers every bundle dialect published so far (Google's ga4/stackoverflow/crypto_bitcoin samples, spec-canonical, producer-extended) with graceful `WARN:`-reported degradation; deploy-ready for GitHub Pages. |
| [`starlight-handbook-kit`](starlight-handbook-kit/) | Scaffold or extend a decision-oriented Astro + Starlight documentation handbook — every topic follows a fixed nine-section skeleton, diagrams and widgets render without JavaScript, and nine CI gates fail the build the moment a page drifts from the contract, making agent-authored content safe. |
| [`tmux-agent-herdr-lite`](tmux-agent-herdr-lite/) | tmux cockpit with Zellij-like human ergonomics and Herdr-like agent supervision — menus, dashboard, pane navigation, blocked/working/done status detection, and jump-to-status navigation. |
| [`mockstar-mock`](mockstar-mock/) | Generate a runnable mockstar mock server from a service's specs/docs — OpenAPI, Postman, HAR, curl, GraphQL, and prose docs (md/pdf/docx/url) — normalized into one Endpoint Inventory, full-fidelity (scenarios/handlers/webhooks), Tier 2-enhanced, boot-and-smoke verified, with a provenance + coverage report. |
| [`repo2skill`](repo2skill/) | The skill-authoring skill: scaffolds a new gate-passing Agent Skill (standard frontmatter, PP-conformant SKILL.md skeleton, README, test stub, outcome-eval stub) and walks the semantic review checklist the mechanical gates can't judge. The source of this repo's vendored gate scripts, now shipped. |
| [`verification-skill-forge`](verification-skill-forge/) | Generates and maintains a project-local `verify-<app>` skill that drives the real running app the way a user does and records SHA-bound evidence (tests passing is not verification): Launch/Doctor/Drive/Evidence/Cleanup filled from the repo, per-instance ports so owners run side by side, a feature map with source anchors, a linter that rejects placeholder skills, a Manifold join that names every anchored constraint with no observable proof, and a maintain guard that fails a map rewritten to match a bug, and proof-tier records (Verus, Kani, property tests with a caught mutant) for feature contract clauses. factory-conductor's evidence gate reads its records. |
| [`verifier-installer`](verifier-installer/) | Action-taking sibling of `agent-ready-rails`: detects a repo's stack(s) with a deterministic collector, then installs the missing runnable-verifier loop — format/build/test commands plus a CI workflow that runs them — and proves the loop red→green before handing back. |
| [`test-safety-net`](test-safety-net/) | Authors unit tests into a Python, node/TypeScript, Go or Rust codebase that has none, so an agent can change it safely — each stack end to end on the last five versions of its language, proven in CI. Ranks units by blast radius and churn, then writes characterization tests that pin current behaviour — each one proved able to FAIL before it is kept, so the suite is a real change-detector, not green noise — and proves every test under a per-stack runtime guard that fails it on any real I/O. Code that dials out (network/DB/filesystem in the constructor) is triaged, never netted with a mocked test; it becomes a ranked seam list for `clean-code`. Fills the loop `verifier-installer` installs. |
| [`knowledge-gardener`](knowledge-gardener/) | Completes the knowledge trilogy (`feynman-walkthrough` creates, `okf-site-kit` publishes, this maintains): sweeps Open Knowledge Format bundles, reports per-subject FRESH/STALE/UNKNOWN drift against pinned source fingerprints, drives diff-aware refreshes and re-pins, and regenerates any published site. |
| [`bug-autopsy`](bug-autopsy/) | `feynman-walkthrough`'s sibling for failures: reconstructs a defect end-to-end (evidence-cited timeline, blameless ≥3-deep 5-Whys root cause), writes a lint-checked post-mortem whose Ontology bullet names the rule that broke, or proposes a Missing rule for the ontology owner to promote to `docs/ontology.md`, and persists it into the same OKF knowledge bundle so the failure teaches the next engineer. |
| [`security-posture-audit`](security-posture-audit/) | Read-only, offline security *hygiene* audit — dependency pinning, committed env/key files, debug/permissive flags, insecure transports, risky CI patterns — severity-graded with file:line evidence and honest not-covered boundaries. Not a CVE scanner or SAST; completes the trust family alongside `scan-leaks` and `base-in-reality`. |
| [`requirements-review`](requirements-review/) | Reviews a PRD, user stories or a feature brief for a product manager before engineering starts. Input is a link, pasted text or a local Markdown file. It runs research-grounded sweeps (goals and fit criteria, stakeholders, failure and abuse cases, quality categories, two readings of each unclear sentence, conflicts, scope, TBDs) and a stdlib scanner for vague and loophole words, then writes a review report: findings that quote the input, questions for the stakeholders and scenarios to play back. A checker rejects a report whose quotes are not in the input or that calls the requirements complete. It does not rewrite the requirements. |
| [`spec-first-planning`](spec-first-planning/) | Fills the plan band: turns a fuzzy feature request into a lint-clean spec of numbered, testable requirements, then derives a task plan where every task names the check that proves it done — with a total requirement↔task coverage map, optional `[tier: ...]` and `[contract: ...]` hints that set the proof each feature clause needs, and an `## Ontology` section that names each concept with two or more kinds and checks that requirements cover every variant (terms can be imported from `docs/ontology.md` with `USE`), before handoff to an implementer or a `crafting-self-prompting-loops` loop. |
| [`factory-conductor`](factory-conductor/) | Runs an approved task plan unattended, from its first task to an open PR, inside a user-approved autonomy grant. The session dispatches a fresh executor per task and a fresh reviewer per finished task; a stdlib state tool schedules waves from `depends_on`, re-runs each task's own verify commands as the proof, merges only what passed both into one run branch, enforces wall-clock, dispatch, repair and parallel budgets (token and dollar caps only when the grant opts in, from the usage the agent reports), parks what fails, and ends with a `run-result/v1` envelope, a pushed branch and a PR. An optional evidence gate holds each merge for SHA-bound runtime evidence from a verifier other than the writer and, in a tiered plan, for a proof at the plan's tier for each contract clause. Merging the PR stays with the human. A separate money ledger refuses a proposed spend that would break the human's monthly budget; it never approves one. |
| [`factory-pipeline`](factory-pipeline/) | The scheduled driver of the factory: one `pipeline tick` runs sweep, incident probe, growth review, idea follow-up, sync, autopick, plan, derive grant, build, release stage and digest in order, and prints one `STAGE:` line per stage. Before any stage, the tick checks the standing pipeline grant with spec-first-planning's checker: with no live grant (none, revoked, expired, stale or tracked by git) it runs no stage, prints `STOP: no-grant` and exits 2. Only one tick runs at a time: a tick that finds the repo's pipeline lock held changes nothing, prints `STOP: locked` and exits 3. Before each stage that would start a plan or run, the tick checks the grant's caps (plans per day, open runs, dispatches per day): at a cap, or when it cannot count, it prints `STOP: cap <name>`, records why and starts no new plan (a grant derived before the stop still reaches build, which checks only the dispatch cap). Sweep, growth review and autopick call ops-intake and growth-review today. Incident probe runs incident-watch's `incident probe` once when `.release/recipe.json` exists (it runs only the recipe's read-only probes, never a rollback or a deploy), and imports an opened incident into ops-intake in the same tick. The plan stage starts the owner's planner (the grant's `planner` argv, never a command from the queue) on a git-ignored spec skeleton, with a prompt that also asks for an `## Ontology` section, and hands the plan on only when `spec_lint.py --unattended` and `spec_to_tasks.py --allowlist` pass; any other plan waits for the owner's read. Derive grant calls spec-first-planning for each plan handed on. Build starts one factory-conductor run per tick (`conductor init`) for the oldest derived grant that no run names, only while no other run in the repo is unfinished, with the evidence gate on when the plan names the repo's verify skill. Release stage runs release-conductor's `release stage` once per release, only after the owner merged the release PR and while the owner's release grant covers it; until then the release waits for the owner. Idea follow-up runs idea-validation's read-only `ideas list` and `ideas status`: it lists each idea with an assumption due within 3 days or expired, with `ideas status <slug>` as the owner's next command, and hands each `go` idea-brief envelope with no plan yet to the plan stage once; it never records, decides or hands off an idea. `pipeline schedule install --every <15-1440>` puts the tick on a timer with factory-conductor's timer module (launchd, systemd or cron on the owner's machine), only under a live pipeline grant; another interval exits 2 and installs nothing, and `schedule status` and `schedule uninstall` show and remove it. The digest stage writes `.skill-contract/pipeline/digest.md`, which lists each human gate that waits (a pull request to merge, a release grant, a production deploy, a rollback, a plan to read, an idea decision, a tamper or a cap stop) with the command the owner runs next; it runs none of them. Design: `docs/factory/2026-11-04-autonomous-factory-spec.md`. |
| [`idea-validation`](idea-validation/) | Tests a product idea before it is planned. You and the agent write a validation brief whose riskiest assumptions each carry a test, a metric, pass and kill thresholds and a deadline; a stdlib tool that runs no command and opens no socket lints it, registers it before any result, records the results you report, computes GO/KILL/STALLED/PENDING (desk research alone never passes a critical assumption), flags a critical assumption dropped after registration, and after your `go` writes an `idea-brief/v1` envelope that `spec-first-planning` turns into a spec. You run every experiment. |
| [`incident-watch`](incident-watch/) | It finds and triages live incidents. `incident probe` ships: it loads the release recipe with `release-conductor`'s own loader, runs only the recipe's read-only `health`, `version_probe` and `prod_smoke` commands (argv lists, no shell, a timeout each), records each result in a git-ignored state directory and counts consecutive failed probes. It refuses any other command with exit 2 and runs nothing. After 2 or more consecutive failed probes, it opens one incident record with the probe output, the last release record and the recent CI runs, and writes one `incident` signal that `ops-intake` imports. The record shows the recipe's rollback command word for word and the `release-conductor` command that asks the owner. `incident close --by <name>` closes the record as a human step (it refuses an agent name) and hands it to `bug-autopsy`. It never runs a rollback or deploy: the owner fixes the problem through `release-conductor`. Design: `docs/factory/2026-11-04-autonomous-factory-spec.md`. |
| [`growth-review`](growth-review/) | Checks product metrics against thresholds you register before the data comes in. You write a metrics plan (metric, direction, period, warn, breach); a stdlib tool that runs no command, opens no socket and calls no model imports the data you export, reports OK/WARN/BREACH/NO_DATA for each metric's last complete UTC period, keeps judging on the registered thresholds when the plan is edited later (`+stale`, exit 3), prints `CORRECTED:` when a fix moves a period out of breach, and turns each breach into an `intake-signals-jsonl` line for `ops-intake`. It never publishes, emails, changes a price or spends. |
| [`ops-intake`](ops-intake/) | Brings operational signals back into planning. The agent pipes read-only CLI output (gh issues, failing CI on the default branch, release-conductor status, a JSON-lines transform for Jira or Linear, a transform of support and review exports grouped by topic) into a stdlib importer that runs no command and opens no socket; it dedupes and ranks a local queue, writes an `intake-item/v1` envelope for the item you pick so `spec-first-planning` drafts the spec with the evidence quoted as untrusted, and marks the item resolved when a verified release contains the fix. |
| [`release-conductor`](release-conductor/) | Carries a merged change to verified production. A stdlib state tool drives a per-project release recipe: prep bumps the version and opens the release PR under a release grant you accept; after your merge, stage builds the merged commit, holds it for an independent verifier's SHA-bound evidence, deploys to staging and checks it; deploy runs the production deploy only with your explicit yes for this release; verify-prod proves production runs the commit with read-only smoke checks; rollback asks too. Ends with a `release-result/v1` envelope. |
| [`jev-agent-setup`](jev-agent-setup/) | Machine-wide Jev (TypeSafe System One) setup for every coding agent: installs the `jev` CLI (JSON in, typed Noul/Choice/Score out) and a managed BCP 14 instruction block into the global files of Claude Code, Codex, Gemini CLI and `~/.agents/AGENTS.md`, so agents offload rank/classify/yes-no decisions to Jev. Idempotent, marker-bounded, backs up before first touch, `--check` for drift, optional mirror mode that copies CLAUDE.md to the other agents. Complements `typesafe-ai`, which covers building Jev into applications. |
| [`world-model-ledger`](world-model-ledger/) | Install a persistent, SQLite-backed world model for a coding agent — entities (symbols/files/modules/real-world referents), interactions, and constraints, each with two confidence axes (observed vs normative), a validation status, and PROV-style evidence. Code-observed relationships are never treated as ground truth: only oracle evidence (tests/CI/docs/human) raises normative confidence. Four lifecycle hooks retrieve validated/unverified/contradicted items before edits, update records without inventing facts, and consolidate on Stop; detects contradictions, proposes located fixes, and improves normative correctness over time. Every triple is validated against a predicate ontology (RDFS-style domain/range) before it enters the ledger — hallucinated verbs and semantically impossible pairings are rejected, not stored. Ships a 116-test install gate. |

See each skill directory's `SKILL.md` for usage and prerequisites.

## Related projects

[**Manifold**](https://github.com/dhanesh/manifold) — a constraint-first development
framework that makes a feature's constraints explicit and machine-checkable *before* code
is written, and keeps them checkable afterwards. Two skills here sit next to it:

- [`spec-first-planning`](spec-first-planning/) does the same job inside one session — a
  falsifiable spec, then tasks that each name their own verification. Manifold persists
  that structure across sessions and enforces it with a CLI (`manifold validate`,
  `manifold verify --verify-evidence`) and CI.
- [`agent-ready-rails`](agent-ready-rails/) grades whether a repo gives agents a real
  feedback loop. A Manifold-managed repo is one way to supply the R1/R2 rails it scores.
