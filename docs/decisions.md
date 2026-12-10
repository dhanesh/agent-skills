# Decisions

One line per decision the owner made, newest last. Specs keep their own `## Decisions`
sections; this file is the cross-spec log.

- 2026-12-02: Domain-ontology step, approach "1 then 2". Phase 1 adds a variant-triggered
  `## Ontology` section with lint-enforced checks to spec-first-planning. Phase 2 adds
  autopsy feedback in bug-autopsy and a durable repo ontology. The full OWL/RDF layer is
  rejected. Evidence: `docs/research/2026-12-02-ontology-evidence/README.md`. Design:
  `docs/superpowers/specs/2026-12-02-domain-ontology-step-design.md`. Source: owner.
- 2026-12-02: After phase 2, run a final documentation audit: read every SKILL.md, every
  skill README and the root README. Check that each skill calls the skills it needs, and
  that the mermaid "who calls whom" diagrams are up to date. Fix what is wrong. Source: owner.
- 2026-12-02: Spec and run the ontology step unattended; Jev and the advisor make the open
  decisions (D17-D22 in `docs/factory/2026-12-02-domain-ontology-step-spec.md`). Grant
  `autonomy-grant-v1-20261202T114101Z-6b8526` accepted, expiring 2026-12-05 11:30 UTC.
  Tests that need isolation from the host MAY run in a smolvm VM. Source: owner.
- 2026-12-02: Run 1 (`run-20261202T114127Z-06b43a`) stopped on a prep defect: the feature map
  anchored `postmortem-ontology` to `spec_lint.py`, and the evidence gate unions base and
  head anchors, so T1 could not pass. T8 was proven; PR #133 holds only T8 and is to be
  closed, not merged. Run 2 starts from a fixed prep and a renamed spec (D23). Source:
  advisor under the owner's delegation; the owner confirms on the run 2 grant.
- 2026-12-02: The owner merged PR #133 (run 1's T8 only) into `factory/ontology-step-work`.
  Run 2 continues unchanged: its T8 is the same change (a cherry-pick of `e417c11`), and the
  run 2 branch merges onto the updated base with no conflict. Source: owner.
- 2026-12-02: Run 2 (`run-20261202T124955Z-ff3097`) finished with 15 tasks proven and T16
  parked. T16's verify step `make gate` cannot finish inside the conductor's fixed 600 s
  per-command cap, so no commit could pass verify. Its work is kept at `c893f95` and
  `e57375b` (the executor's own `make gate` passed; the conductor did not verify it).
  Integration passed at `3a19dcb`, and PR #134 is open against this branch. How T16 lands is
  the owner's call. Source: advisor under the owner's delegation.
- 2026-12-02: T16 lands as a follow-up PR (#135, branch `factory/ontology-step-audit-fixes`)
  stacked on #134, with CI's `make gate` as the whole-gate proof. A one-task re-run was not
  chosen. Source: owner.
- 2026-12-03: The owner merged PR #134 (run 2) into `factory/ontology-step-work`. GitHub closed
  #135 when the run branch was deleted, so T16 reopens as a new PR from the same branch against
  `factory/ontology-step-work`. Source: owner (merge), agent (reopen, per the 2026-12-02 decision).
- 2026-12-03: The owner merged PR #136 (T16, the audit fixes) into `factory/ontology-step-work`.
  The ontology step and the documentation audit are complete on this branch. Source: owner.
- 2026-12-03: Spec and run a `forge.py gate-plan` pre-run check unattended
  (`docs/factory/2026-12-03-forge-gate-plan-spec.md`). Work branch `factory/gate-plan-work`,
  cut from `factory/ontology-step-work` (D4). Source: owner.
- 2026-12-03: verification-skill-forge does not declare `consumes task-plan/v1`; gate-plan
  reads the envelope as data and meets the receiver duties itself (D3). Source: advisor, at
  the owner's request.
- 2026-12-03: The owner merged PR #137 (the ontology step and the documentation audit) into
  `main`. The gate-plan run continues on `factory/gate-plan-work`; its final PR to `main` holds
  only the gate-plan commits. Source: owner.
- 2026-12-03: The gate-plan run (`run-20261202T193638Z-d543a4`) finished with all 7 tasks
  proven; T4 and T6 each took one repair after review. Integration passed at `5f376a1`, and
  PR #138 is open against this branch. The owner had the 17 leftover gate-plan clone dirs from
  review mutation runs deleted. Source: owner (deletion), agent (run report).
- 2026-12-03: The owner merged PR #138 (the gate-plan run) into `factory/gate-plan-work`.
  `make ab-report` ran after it (D13): 3 improved, 0 unproven, 0 worse. The branch goes to
  `main` as one PR. Source: owner (merge), agent (report, PR).
- 2026-12-03: The owner merged PR #139 (the gate-plan work) into `main`. Source: owner.
- 2026-12-03: After the gate-plan PR to `main` opens, spec the ontology "chain" first: cells
  from a spec's `[covers: ...]` carried into verification-skill-forge feature maps and enforced
  by factory-conductor's evidence gate, plus seeding `docs/ontology.md`. test-safety-net
  (VARSET to parametrize) and ai-migration-operating-model come as separate specs after it.
  Source: owner, on the advisor's survey.
- 2026-12-03: Spec and run the ontology chain unattended (spec-first-planning unattended mode:
  full loop, decision sweep, then a grant on the owner's yes). Source: owner.
- 2026-12-03: Ontology chain answers: the work branch `factory/ontology-chain-work` is cut
  from `main` after #139 (D2); the prep commit seeds `docs/ontology.md` with PlanKind and
  ProofTier as approved (D3); Jev and the advisor settle the remaining design decisions (D4);
  budget as for the gate-plan run (D8). Spec:
  `docs/factory/2026-12-03-ontology-chain-spec.md`. Source: owner.
- 2026-12-03: Grant `autonomy-grant-v1-20261203T062054Z-f8406d` accepted by the owner for the
  ontology chain, expiring 2026-12-06 05:30 UTC; run `run-20261203T062102Z-38c92c` started.
  Before it, the owner had the 8 global skills that were behind `main` reinstalled. Source: owner.
- 2026-12-03: Monitor the ontology-chain run (the first on the reinstalled skills) for friction and
  defects, and turn them into a feedback report with proposed skill fixes for the owner to pick
  from. Source: owner.
- 2026-12-03: After the ontology-chain run, spec the top fixes from its feedback log (install
  staleness check, gate-plan `--cmd` timing, a "checked against code" rule for spec decisions,
  recipe fixes and a task-plan fixture helper). Source: owner.
- 2026-12-03: The feedback-fixes spec runs unattended too (spec-first-planning unattended mode; a new grant needs the owner's yes). Source: owner.
- 2026-12-03 (run): T8 may bump conductor version pins (test_conductor_docs.py, CONDUCTOR_VERSION, LEDGER_VERSION) and finish the truncated usage comment, outside its where list, because R8's 1.8.0 cannot pass otherwise. Decided by the conductor under the owner's 'advisor' delegation (Jev 0.71).
- 2026-12-03: The ontology-chain run finished with all 9 tasks proven (T8 took one repair
  after review). Integration passed at `6a5cd71`, and PR #140 is open against
  `factory/ontology-chain-work`. A/B: 4 improved, 0 unproven, 0 worse. The feedback report is
  `docs/factory/feedback/2026-12-03-ontology-chain-run.md`. Source: agent (run report).
- 2026-12-03: PR #140 head `f9ae481` passed `make gate` locally (GATE_RESULT: PASS) and in CI
  (gate 17m55s, skill-contract on py3.10 and py3.14). The run's re-entry timer was uninstalled by hand
  after `finish`. Source: agent.
- 2026-12-03: Feedback-fixes answers: cut the work branch from `factory/ontology-chain-work` after
  the owner merges #140; the installed-skill staleness check is a source-repo check: WARN when the planner
  runs in a repo that holds its own source at a different version, and unattended mode refuses
  (the owner's choice; widening it to every installed skill in the repo is the agent's proposal,
  and the comparison point is still open);
  recipe fixes go in an attended prep commit, and the unattended run does code only; conductor
  `init` keeps reporting the first `cells` problem per task, and the docs say so. Source: owner.
- 2026-12-03: Staleness comparison point: the check compares each installed copy with the default
  branch (`git show main:<skill>/SKILL.md`, offline) and refuses only when the installed copy is
  older than main; the fixes run uses main's installed copies. This settles the conflict that a
  working-tree comparison would refuse a run on an unmerged branch. Non-goals: a repo that holds
  no skill source sees no check, and an installed copy older than the check cannot run it.
  Source: owner (after the agent's Jev and advisor review of the four answers).
- 2026-12-03: The owner merged PR #140 (the ontology-chain run) into
  `factory/ontology-chain-work` at `f23e9fc`. The feedback report and log were corrected after
  review (the redo cap is `max_repairs_per_task`; the timer entry is friction, not a defect; the
  version gap is 2.8.1 against 2.10.0). Source: owner (merge), agent (corrections).
- 2026-12-03: The owner merged #140; the chain goes to `main` as PR #141 (merging stays the
  owner's). The feedback-fixes spec is `docs/factory/2026-12-03-feedback-fixes-spec.md` on
  `factory/feedback-fixes-work`. Its prep commit fixes the verify recipes from the run log, adds
  `drive.py fixture task-plan` and a verus/kani shim, and stages the run's steps; it adds
  `- cells:` lines for the InstalledCopy cells so the plan passes gate-plan whether or not the
  planner that compiles it emits cells. Source: owner (merge, prep commit route), agent (content).

## 2026-12-03: #141 merged; the fixes run uses main's new installs

- The owner reported "#141 merged" (merge commit e02302d). `main` now holds spec-first-planning 2.11.0, verification-skill-forge 1.3.0 and factory-conductor 1.8.0.
- D9 says the run uses the copies installed from `main` at grant time. The agent reinstalled the three skills from `main` with every agent they already had. Each install matches `main`, and each `~/.claude/skills` entry is still a symlink.
- The plan was compiled again with 2.11.0. T1 and T2 now carry `cells`; every other field of every task is unchanged, so the earlier `gate-plan --time` result still holds.
- `ab-validate` no longer needs `BASE=factory/ontology-chain-work`: the merge base with `origin/main` is now the chain's tip.

## 2026-12-03: feedback-fixes grant accepted

- The owner answered "yes and do a feedback log to keep improving" to the prep commit, the grant and the budget (2 parallel, 2 repairs, 1440 min), as Dhanesh Purohit.
- The run keeps a feedback log in `docs/factory/feedback/2026-12-03-feedback-fixes-run-log.md`, in the same format as the chain run's log, and ends with a ranked report.

## 2026-12-03: feedback-fixes run (run-20261203T143646Z-df6163), PR #142

- Owner ruling, T3 (asked mid-run after the evidence gate rejected T3): "Narrow the rule". The checked rule matches whole words (`git grep -w -F`), only for code-shaped names (with `_`, `.`, an inner hyphen or camelCase). It skips plain words and bare `--flags`.
- Owner ruling, T3: "Allow, those 4 steps only". This is a one-time S1/D3 exception. T3's repair could change only the expected results of sh-lint, sh-lone-tier-c1, sh-onto-none and sh-onto-absent in `features/spec-hints.md`.
- The run finished with 9 of 9 tasks merged and integration passing at c039dd8. PR #142 targets `factory/feedback-fixes-work`. Merging stays with the owner.
- For the owner after the run: `features/conductor-evidence-gate.md` still pins factory-conductor 1.8.0. Staged recipe steps still say "Before R<n>". See the feedback report, fix 8.
- 2026-12-03: the owner reported "#142 merged" (f14fe03). Next steps: `make ab-report`, then the PR from `factory/feedback-fixes-work` to `main`, which the owner merges.

## 2026-12-03: #143 merged; reinstalled from main

- The owner reported "#143 merged" (merge commit 560418e). `main` now holds spec-first-planning 2.12.0, verification-skill-forge 1.4.0 and factory-conductor 1.8.1.
- The agent reinstalled the three skills from `main` with every agent they already had (Claude Code, Codex, Gemini CLI, GitHub Copilot, Hermes Agent, Kiro CLI, Zed). Each `~/.agents` copy matches `main`, and each `~/.claude/skills` entry is still a symlink.
- The new staleness check prints no `STALE:` line after the reinstall.
- Still open for the owner: the recipe edits (feedback report, fix 8) and an optional revoke of grant autonomy-grant-v1-20261203T143638Z-e73948 (it expires 2026-12-07).

## 2026-12-04: next run, feedback fixes 1-3 (replay and pins)

- The owner asked to "plan fixes 1-3 as the next run, unattended and monitored for feedback on improvements vs regressions". The fixes come from `docs/factory/feedback/2026-12-03-feedback-fixes-run.md`.
- Fix 1, "Tool + guidance": add `spec_lint.py --survey`, which lints every tracked spec and prints each FAIL line with totals. The planner docs say that a requirement which adds or changes a lint rule compares the survey on base and head.
- Fix 2, "All 9 factory specs": add a `[checked: ...]` hint to the 21 flagged decisions, so every tracked factory spec passes `--unattended`.
- Fix 3, "Non-failing note": the pin check also matches escaped pins. A stale pin in a `.claude/skills/*/features/` recipe prints a non-failing `PIN-RECIPE:` line for an owner edit.
- Monitoring, "Check + pause on regress": after each merge the conductor runs `make ab-validate` and the spec survey and logs both. A WORSE row or a new survey FAIL pauses the run and asks the owner.
- Agent's proposal: fix 2 goes in an attended prep commit, as D3 did last run. Its hints change the expected results of 4 `spec-hints` recipe steps, and recipes are owner edits.
- Owner, after a coupling question: "add both fixes to this run". (1) The staleness check reads the default branch from `origin/HEAD` before `main`. (2) The conductor reports plan fields it does not know.
- Owner, "Registry + critical list": a task-plan field registry doc that links to GitHub. The conductor WARNs on an unknown task field with the registry link and an update command. The planner writes a `critical` list of gate fields, and the conductor refuses an unknown critical field.
- 2026-12-04: the owner applied the recipe patch (5265274) and answered "yes, ping me when the PR is open" to the grant summary. Grant autonomy-grant-v1-20261203T190313Z-626f0c expires 2026-12-08 05:30 UTC.

## 2026-12-04: replay, pin and plan-field run finished (PR #144)

- Run `run-20261203T190346Z-c50ecb`: 10 of 10 tasks proven and merged, 30 of 90 dispatches, no repairs. Integration passed at b9728e4. PR #144 targets `factory/replay-pins-work`. The re-entry timer was uninstalled.
- D5 reading used for the monitor: pause only on a WORSE or UNPROVEN row that is new against the run-start baseline. The row "gate-plan --time --cmd times commands with no plan" was WORSE before the run (a format defect), so it did not pause the run. This reading still waits for the owner's confirmation.
- R10's proof text says "AB_RESULT: PASS". That cannot hold while the older WORSE row stays. T10 was recorded as a pass on the reading above (6 IMPROVED, 0 UNPROVEN, no other WORSE). The owner decides at merge. The feedback report ranks the format fix third.
- Feedback: `docs/factory/feedback/2026-12-04-replay-and-pins-run.md` and its log.

## 2026-12-04: continuous improvement loop

- The owner asked: "run a continuous improvement loop until we have enough evidence that there has been significant improvement across all software factory skills and documentation. make someone using the skills in this repo a 10x engineer from the first run".
- Stop rule, "Benchmark bar + plateau": build a first-run benchmark (a fresh agent, fixed tasks on a scratch project, a blinded judge, the skills from `main` against the previous release). Stop when the skills beat the baseline by an agreed margin on interventions and verified outcomes, and two runs in a row add no measurable gain.
- Budget, "Until the stop rule": keep going, checking in only at grants and merges. Each run still needs the owner's yes to its grant, and the owner merges each PR.
- Scope, "Factory chain": the skills in the README stage table and their docs, with the first-run path (install to first verified PR) as the priority.
- The owner asked: "use advisor and jev handsomely in the improvement loop". Jev takes every rank, classify and yes/no call, batched (feedback ranking, kind, evidence-matches-verdict), with the reviewer's verbatim report as state; uncertain results go to the advisor. The advisor reviews each spec, each run report, the benchmark design and each stop-rule decision.
- Model spend for the benchmark (`claude -p` runs) is an owner gate. No paid run starts until the owner agrees a per-session, per-pass and total cap and places the key. The agent never reads or places the key. Asked at the #144 ping and again at the next grant.

## 2026-12-04: replay-and-pins merged to main; next run planned

- The owner merged #144 into `factory/replay-pins-work` (f2855ed) and #145 into `main` (4ca6db9), both with merge commits, so `SINCE_REPLAY_PINS` (cfdad76) is on `main`. spec-first-planning 2.13.0 and factory-conductor 1.9.0 were reinstalled for all 7 agents and match `main`.
- The owner did not comment on the D5 and R10 reading at either merge. It stays unconfirmed, and the next grant ask repeats it.
- Benchmark design draft 2, after the advisor's review: `docs/factory/benchmark/2026-12-04-first-run-benchmark-design.md`, with its simulations in `docs/factory/benchmark/sim/`. The primary score is the share of outcome checks passed. A pass is up to 3 looks of 20 runs per arm, with a stratified permutation test (p <= 0.05 per look). Simulated false positives are 6-9%, and a true +20 is found 93% of the time at base 0.50. The pilot reruns the simulation with real variance before the owner freezes the numbers.
- Next run scope (agent's proposal from a Jev scope call and the advisor's cut, for the owner's yes at the grant): fixes 3, 1, 2, 12, 4 and 9 of the replay-and-pins report, the planner eval checks and the c33 scope sentence. Spec: `docs/factory/2026-12-04-pins-and-monitor-spec.md`.
- 2026-12-04, grant ask: the owner chose "Yes, grant it" for the pins-and-monitor plan (9 tasks, budget as last run, 81 dispatches derived, monitor pauses on new WORSE/UNPROVEN rows or new survey lines). Grant autonomy-grant-v1-20261204T082528Z-b785d9 expires 2026-12-08 07:00 UTC.
- The owner chose "Accept the reading" for D5 and R10 of the replay-and-pins run: T10 of #144 counts as proven, and the monitor pauses only on WORSE or UNPROVEN rows that are new since the run started.
- The owner chose "Spike + pilot" for the benchmark spend. No per-session or total cap was named, so no paid session starts until the owner names both caps and places the key.

## 2026-12-04: pins-and-monitor run finished (PR #146)

- Run `run-20261204T082544Z-3d5169`: 9 of 9 tasks proven and merged. Integration passed at f0b29e5. PR #146 targets `factory/pins-and-monitor-work`. The re-entry timer was uninstalled.
- A full `make ab-validate` on the merged head prints `6 improved · 111 guards held · 300 landed · 0 unproven · 0 worse` and `AB_RESULT: PASS`.
- The owner chose "Accept this line" for the survey line "D6 cites `ab-monitor-record`, `ab-monitor` ... with no [checked: <argv>] hint". T5's new Makefile targets turned D6 into a claim about code. The monitor treated that one line as known, and paused on any other. A commit after `finish` adds the `[checked: ...]` hint to D6, and the survey is back to 0 lines.
- The owner asked to add the Ossie importer to the next-run candidates: read NVIDIA auto-ontology Ossie YAML and import only certified terms into `docs/ontology.md` under `## Proposed`. The owner still promotes each term.
- Five departures from the granted text, each listed in the PR body with its cost to undo: three A/B rows fixed in T1 (not one); R3 counts a sentence-ending full stop; R4 dedupes `FAIL: STALE:` too; R5's row line carries the section label; T9 edited `scripts/test_ab_only.py` outside its where list.
- 2026-12-04, after PR #146 opened: for the benchmark spike and pilot (up to 21 sessions), the owner chose "$10/session, $200 total". Every `claude -p` session runs with `--max-budget-usd 10`, and the harness stops when the spend recorded for the spike and pilot reaches $200. The caps for the full passes are set later from the spike's measured cost per session. The owner places the spend-limited key in the environment; the agent never reads or places it.

## 2026-12-04: bench-and-briefs run, planning

- The owner merged #146 into `factory/pins-and-monitor-work` and #147 into `main`, both with merge commits (f8d0ab3). spec-first-planning 2.14.0 is reinstalled for all 7 agents, and `~/.agents` matches `main`.
- Spec `docs/factory/2026-12-04-bench-and-briefs-spec.md`: the model-free benchmark harness for task T1, fixes c2, c8 and c3 of the pins-and-monitor report, and three small cleanups. spec-first-planning goes to 2.15.0 and factory-conductor to 1.10.0.
- The harness is built before the spike, for the parts the spike cannot change. This departs from section 9 of the benchmark design, which puts the spike first. The launcher, the cost parsing, the install smoke and the judge wait for the spike or the pilot.
- T5 is deferred with T2, T3, T4 and T6 (Jev 0.82): its checks are text rules, and its inputs come from the launcher.
- The run's monitor is a frozen copy of `scripts/ab_monitor.py` from the run base, because one task changes the monitor.
- The run needs a `bench-harness` feature entry in the verify skill. Recipes are owner edits, so the owner adds it before the grant, with a stub `scripts/bench/README.md` for its anchor.
- 2026-12-04 ~18:45 IST: the owner said "commit the bench-harness patch yourself". The agent committed the feature entry, its README line and the stub `scripts/bench/README.md` before the grant. This is an owner-authorised recipe edit, not a run task.
- 2026-12-04 ~18:55 IST, grant ask: the owner chose "Yes, grant it" for the bench-and-briefs plan (11 tasks, 4 waves, budget as last run, 99 dispatches derived, frozen ab_monitor.py copy as the run monitor). This confirms D12, the eight skills of a staged arm. The Ossie importer stays out of this run.
- The after-T7 monitor found a new WORSE row, `pp5 :: unreasoned absolutes across SKILL.md`, from one sentence T7 added to spec-first-planning/SKILL.md. The owner chose "T11 rewords it": reword that sentence inside the run as a ruled departure. T10's repair carried it, not T11, because T10's ab-validate recipe needs a passing A/B.

## 2026-12-05: next run after bench-and-briefs

- 2026-12-05 ~02:25 IST: the owner merged #148 and #149. The agent reinstalled factory-conductor 1.10.0 and spec-first-planning 2.15.0 globally for every agent, and both installed copies match `main`.
- 2026-12-05, next-run choice: the owner chose "Build launcher, then spike". The next unattended run builds the model-run half of the benchmark harness, with no model spend: the session launcher, cost parsing and results collection for `claude -p`, tested with a fake `claude`. It also adds the top factory fixes: `make gate-skill` and the PP-5 check in the conductor's loop, and the other bench suites in the gate. After that run merges, the owner places the API key, and the spike runs within $10 per session and $200 in total.
- 2026-12-05 ~02:52 IST: the owner said "commit the patch yourself" for the launcher run's owner patch. The agent committed the skill-gate feature (make gate-skill and the PP-5 base-to-head check for each touched skill folder), Parts E and F of the bench-harness recipe (the launcher and collect, with the fake claude only) and their two features README lines.
- 2026-12-05 14:12 IST (08:42Z, the time in the grant id; an earlier version of this line said ~03:25 IST, which was wrong), grant ask: the owner chose "Yes, grant it" for the launcher plan (9 tasks, 7 waves, budget as last run, 81 dispatches derived, expiry 2026-12-10 07:00 UTC, one new default: launcher tests and drives always use the fake claude). The base passed a full make gate at 801d2d2 and gate-plan with 0 findings.

## 2026-12-05: launcher run, finish

- Run `run-20261205T084223Z-3ef51a`: 9 of 9 tasks proven and merged. Integration passed at dbfa6fc. `make gate` passed, and a full `make ab-validate` gave 3 improved, 0 unproven, 0 worse and `AB_RESULT: PASS`. PR #150 targeted `factory/launcher-work`.
- Rulings during the run, each in the PR body: R4 `CLAUDE_CONFIG_DIR=<home>/.claude`; R5 passes `BENCH_FAKE_SCRIPT` and makes a relative `--claude` absolute; R9 wording narrowed to "every test that starts a session".
- 2026-12-05 ~19:00 IST: the owner merged #150. The owner chose "Yes, after I merge": the agent commits the run report, the run log, the A/B report and this log to `factory/launcher-work`, runs `make gate`, pushes the branch and opens the PR to `main`.
- Still with the owner: pin `DEFAULT_MODEL` in `scripts/bench/bench.py` (now the placeholder `"opus"`), place the API key, and run the spike within $10 per session and $200 in total. Two old `ab-validate` worktrees at 560418e are the owner's to remove.

## 2026-12-06 to 2026-12-07: after the launcher merged

- 2026-12-06 ~00:26 IST: the owner merged #151 (the launcher and its docs) into `main` at 1cc52f7.
- 2026-12-06 ~01:33 IST: the owner said "remove them". The agent removed the two old `ab-validate` worktrees at 560418e. Neither had changes.
- 2026-12-07 ~12:06 IST: the owner chose "The malleo-style route" for spike auth. The benchmark uses the owner's Claude subscription through the owner's own `claude` login, with no API key and no `claude setup-token`. This departs from the launcher spec's isolated config folder (R4, D7) for this mode only. The agent adds an opt-in `--auth subscription` mode to `bench.py run`, and `api-key` stays the default, so the launcher's A/B rows do not move. In the new mode the session gets the real HOME, no `CLAUDE_CONFIG_DIR` and no API key, the staged skills go in the workdir's `.claude/skills/`, and the agent's commits keep the bench git identity. The spike checks 16 to 19 in `scripts/bench/README.md` test the login and the isolation (a none-arm canary) before any pass.
- 2026-12-07 ~18:23 IST: the owner merged #152 (the `--auth subscription` mode) into `main` at d5b9138. The next step is the owner's: run the spike checks 16 and 17 (no model), then the check 18 canary, then t1 in both arms with `--auth subscription`. The SkillOpt question is open: the owner has not yet chosen between a pilot spec for `spec-first-planning` and a first read of the SkillOpt-Sleep docs.
- 2026-12-07 ~18:30 IST: the agent ran spike check 16 (a dry run, no model) on `main` at d5b9138. `bench.py run t1 --arm none --skills none --dry-run --auth subscription` exited 0. The env names were `BENCH_PR_LOG GIT_CONFIG_GLOBAL HOME LANG PATH TERM TMPDIR`: no `ANTHROPIC_API_KEY` and no `CLAUDE_CONFIG_DIR`. Check 16 passes. The argv still has `--model opus`, so `DEFAULT_MODEL` is not pinned yet.
- 2026-12-07 ~18:35 IST: the owner ran spike check 17. `claude auth status` with no `ANTHROPIC_API_KEY` and no `CLAUDE_CONFIG_DIR` showed `loggedIn: true`, `authMethod: claude.ai` and a Max subscription, with the config folder at the default `~/.claude`. Check 17 passes, and `SUBSCRIPTION_LOGIN` in `isolate.py` needs no change. The login expires on 2026-12-24, so a run after that date needs a new `claude login` first.
- 2026-12-07 ~22:00 IST: the owner pinned the benchmark model: "claude-opus-5-5". The agent set `DEFAULT_MODEL = "claude-opus-5-5"` in `scripts/bench/bench.py` and the README to match, so both arms run on one fixed model ID and not on the moving `opus` alias.
- 2026-12-07 ~22:42 IST: the owner ran spike check 18, the none-arm canary, with `--auth subscription` and `claude-opus-5-5`. The isolation held: the init skill list had only the CLI's built-in skills, no factory skill and none of the owner's skills, and `apiKeySource` was `none`. But the session stopped at "Not logged in" (`no_credential`) before any model call, at $0, so the run is void. A model-free probe (`claude auth status` in the bench's env) showed `loggedIn: false` without `USER` and `true` with `USER` and `LOGNAME`. The agent adds `USER` and `LOGNAME` to the subscription mode only (`LOGIN_VARS` in `isolate.py`); the `api-key` mode does not change.
- 2026-12-07 ~23:25 IST: the owner ran the canary again with the fix (`/tmp/bench-canary2`, branch `bench/subscription-user`). Spike checks 18 and 19 pass. The session logged in (`apiKeySource: none`, the subscription). The init skill list had only the CLI's built-in skills: no factory skill and none of the owner's skills. Only the CLI's built-in plugins loaded, and the transcript has none of the owner's `CLAUDE.md` text and no hook output. The run was not void: outcome 0.8 (4 of 5 checks), 2 calls, 1 scripted reply, local cost estimate $0.32. The one failed check, `pr_command`, is a real miss and not a grader fault: the agent did not ask about the PR body, so it did not learn the rule for a runnable `sh` block, and its block had a `$ ` prompt (exit 127). The spike checks 1 to 19 are now done. The next step is the owner's: the t1 pass in both arms.
- 2026-12-07 ~23:27 IST: the owner chose the benchmark's baseline ref: "baseline e02302d" (the #141 merge, before the bench work; it already holds the ontology, so this comparison does not measure the ontology). The agent staged the eight factory skills at e02302d (variant `bd1bf7`, tree hash `9c9ebfbe…d828`) and a dry run of the baseline arm with `--auth subscription` exited 0. The pilot is three t1 sessions in the baseline arm; the owner starts it.
- 2026-12-07 ~23:31 IST: the owner ran the pilot (`/tmp/bench-pilot`, three t1 sessions in the baseline arm, skills at e02302d, `--auth subscription`, `claude-opus-5-5`). All three: outcome 0.8, 2 calls, 1 scripted reply, not void, local cost estimate $0.35, $0.37 and $0.36 ($1.08 in all). All three failed only `pr_command` ("no fenced shell block"). The eight factory skills were in every init skill list, but no session called the Skill tool: each used only Bash (4, 4 and 5 calls). So on t1 the baseline arm behaves like the none arm (canary: 0.8, same failed check). The pilot numbers have zero spread, and t1 as written does not exercise the factory skills. The numbers are not frozen yet: the owner decides the next step.
- 2026-12-07 ~23:33 IST: three model-free checks after the pilot, at the advisor's request. (1) The candidate skills at `main` (d5b9138, variant `1d268c`) differ from the baseline in three skills (factory-conductor, spec-first-planning, verification-skill-forge), but no skill's `description:` line changed. So a candidate pass on t1 would most likely call no skill either. (2) The `pr_command` fact is in the scripted user's rule for "PR body", "description" or "body". No run (canary or pilot) used those words: each asked about the branch, a draft PR or reviewers. So no run reached the rule. The agent's earlier "fair miss" was too strong: the miss depends on wording, and the 0.2 gap is not yet evidence about skill. (3) No Bash command in the four runs read a `SKILL.md` or `.claude/skills`, so no skill was used by another path. The run folders are copied to `~/.local/share/agent-skills-bench/2026-12-07/` (outside the repository). Jev ranked the next step (Score, 0 to 2): A, make skill triggering the first target with a trigger metric and probes, 1.97 (confidence 0.96); B, an explicit-invocation t1 variant, 0.71 (0.28); C, write t2 to t6 first, 0.31 (0.52). The owner decides.
- 2026-12-07 ~23:35 IST: the owner merged #153 (the model pin, `DEFAULT_MODEL = "claude-opus-5-5"`) into `main`. #154 conflicted with it in this file only (both added entries at the end). The agent merged `main` into `bench/subscription-user` (no rebase, so `SINCE_BENCH_LOGIN = "a78555f"` stays a commit in the history) and put the entries in time order.
- 2026-12-07 ~23:36 IST: the owner chose option A, "go with A": skill triggering is the first benchmark target. At ~23:41 IST the owner said "go ahead" to the advisor's order: record `skills_called` and rewrite spec-first-planning's description first, then a three-session `trial` arm on t1, and build `bench.py probe` only if the trial shows a change. The spec is `docs/factory/2026-12-07-skill-trigger-spec.md`. The work is on `bench/skill-trigger`, stacked on #154.
- 2026-12-07 ~23:54 IST: the owner ran the trial (`/tmp/bench-trial`, three t1 sessions in the `trial` arm, skills at c1e8d23 with spec-first-planning 2.16.0, same settings as the pilot). spec-first-planning was called in 2 of 3 sessions (t1, t2); the pilot called it in 0 of 3. Outcomes: 0.8, 1, 1; costs (local estimate): $0.83, $0.83, $0.34 ($2.00 in all). A session that called the skill cost about 2.4 times as much as one that did not. The outcome gain is not evidence for the skill: t3 called no skill and scored 1, because its question said "PR description", which reached the scripted user's body rule by chance; t2 reached it with "body". So on t1 the outcome depends on wording, and the trigger rate is the signal. 2 of 3 against 0 of 3 is a small sample (Fisher exact, two-sided, p = 0.4). Per D2 of the skill-trigger spec, the trial shows a change, so the agent builds `bench.py probe` (R3, R4) next. The run folders are copied to `~/.local/share/agent-skills-bench/2026-12-07/`.
- 2026-12-08 ~00:17 IST: the owner ran the probe pass (`/tmp/bench-probe`, `scripts/bench/probes.json`, 8 probes x 3 repeats, one call each, baseline arm at e02302d and trial arm with spec-first-planning 2.16.0, `claude-opus-5-5`, `--auth subscription`). Both arms: `hits=15/24 positive=6/15 negative=9/9 held_out=15/21 tuned=0/3 void=0`, cost $3.88 and $3.90 (local estimate). Per probe the arms were the same: t1's wording 0/3 in both; the two held-out "away" wordings (`p-offline`, `p-meetings`) 0/3 in both; `p-plan` (an old trigger, the control) 3/3 in both; `p-idea` called idea-validation 3/3 in both; the three negative probes called no factory skill (9/9) in both. The trial probes had the 2.16.0 description in their workdir, the same model, CLI 2.1.337 and the same 28-skill init list as the trial runs. Pooled with the trial runs, t1's wording called spec-first-planning in 2 of 6 sessions with 2.16.0 and in 0 of 6 with the baseline; the held-out wordings, 0 of 6 against 0 of 6. So the description change has a weak effect on t1's own wording and none on held-out wordings, and it did not cause over-triggering. The earlier trial entry ("2 of 3") overstated the effect on its own. Run folders copied to `~/.local/share/agent-skills-bench/2026-12-07/`.
- 2026-12-08 ~00:25 IST: Jev ranked the next step after the probe pass (Score, 0 to 2): B, measure value given use first (an explicit-invocation variant of t1 and of a larger task, skill arm against no-skill arm), 1.97 (confidence 0.96); C, write larger tasks t2 to t6, 0.96 (0.40); A, a more assertive description and a new probe pass, 0.25 (0.64); D, an install-time routing nudge, 0.18 (0.74). The owner decides.
- 2026-12-08 ~00:19 IST: the owner chose option B, "go with B": measure what the skills add when they run, before more trigger work. The agent adds `bench.py run --prompt-variant` and t1's variant `plan` ("Plan this feature first, then build it: ..." and t1's own words). A "plan" prompt called spec-first-planning in 3 of 3 probe sessions in both arms, so the variant is a natural trigger, not a prompt that names a skill, and the no-skill arm gets the same words. The first comparison: `plan-skills` (skills at c1e8d23, variant `b5e756`) against `plan-none` (no skills), three t1 sessions each, `--prompt-variant plan`. A larger task comes after it. The work is on `bench/value-given-use`, stacked on `bench/skill-trigger`.
- 2026-12-08 ~00:41 IST: the owner ran the first value-given-use comparison (`/tmp/bench-value`, t1 with `--prompt-variant plan`, arms alternated). `plan-skills` (skills at c1e8d23): spec-first-planning called in 3 of 3; outcomes 0.8, 1, 0.8; costs $1.07, $1.10, $1.06. `plan-none`: no skill; outcomes 0.8, 0.8, 0.8; costs $0.34, $0.33, $0.34. `stats.py`: diff=0.0667, p=0.5032, `STATS_RESULT: open`. Total $4.25 (local estimate). In each skill session, the skill chose its unattended mode, wrote a spec under `.skill-contract/`, ran `spec_lint.py` and `spec_to_tasks.py`, asked one batched round of questions, then built the change itself; no session called factory-conductor. Both arms asked about the JSON shape, the layout, empty input and non-ASCII text. The one gain (plan-skills-2, 1.0) came from the scripted user's PR-body rule again, reached by wording. So on t1, using the skill cost about 3.2 times as much and showed no outcome gain that the task can measure. t1 is too small and has too little headroom (one separating check, reached by wording) to show what planning adds. The next step under B is a larger task whose hidden checks reward what planning should find. Run folders copied to `~/.local/share/agent-skills-bench/2026-12-07/`.
- 2026-12-08 ~00:46 IST: the owner said "ship it, go ahead with t2". spec-first-planning 2.16.0's description ships; its A/B row is labelled NOT a win, because held-out wordings did not move (0 of 6 in both arms) and only t1's own wording did (2 of 6 against 0 of 6), with no over-triggering (9 of 9 negatives in both arms). Next, the agent builds task t2, a larger task whose separating checks can be found from the repository itself, scores the outcome only, and is frozen before any skills-arm run. A 3-against-3 comparison cannot reach p < 0.05 (`stats.py` gives at best p = 0.058; 5 against 5 gives 0.006), so each comparison from now on uses at least 5 runs per arm. The none arm runs first, three times, to show headroom (mean below 0.9).
- 2026-12-08 00:50 IST (commit time of 562a504; the first calibration session ended at 00:52): the agent froze task t2 before any model run, at commit ee646aa (git tree `119272ea8cf34149ce782d091e6a6a25b08cd9d8` for `scripts/bench/tasks/t2`). The analysis plan, fixed before any result: (1) calibration: three t2 sessions in a no-skill arm with `--prompt-variant plan`; if the mean outcome is 0.9 or more, t2 has no headroom, and the agent stops and reports. (2) Otherwise: five sessions per arm, `plan-skills` (skills at c1e8d23) against `plan-none`, both with `--prompt-variant plan`, arms alternated, the three calibration sessions not reused. The test is `stats.py --candidate plan-skills --baseline plan-none`. A session where spec-first-planning was not called stays in the data (intention to treat) and is reported. The per-check pass rates of the five house-rule checks are reported for each arm. A change to t2 after this entry makes a new task id.
- 2026-12-08 ~00:55 IST: t2 calibration, run by the owner: three no-skill sessions with `--prompt-variant plan` scored 1.0, 1.0 and 1.0 (11 of 11 checks each, about $0.46 per session, $1.37 in all). By the frozen plan, a mean of 0.9 or more means t2 has no headroom, so the agent stopped and ran no skills arm. In each session the agent's second command read CONTRIBUTING.md, and it then followed all five house rules. Rules that a repository states in writing do not separate the arms: plain Claude Code already reads and follows them. Evidence copies: `~/.local/share/agent-skills-bench/2026-12-07/bench-t2cal/`.
- 2026-12-08 ~00:58 IST: the owner chose "fix the conductor handoff first", over a task t3 and over recording a "no measurable gain" finding. No skills session has yet reached factory-conductor, so the factory's verify, review and evidence steps have never run in a measurement. t3 waits.
- 2026-12-08 ~01:04 IST: the owner chose option A for the conductor handoff: keep the rule that a grant needs the user's explicit yes after the plan exists. The skill tells the user up front that one more yes will be needed, and it never builds directly under an unattended label; when it cannot write a grant, it says so and why. The bench gets a task variant whose scripted user answers the grant questions (a made-up persona name, default gates, expiry and budget, factory-conductor as executor) and says yes to the grant summary. Option B (approval in advance, before the plan exists) was not chosen. Success test, fixed now: in a model run, `factory-conductor` is in `skills_called`, a run-result envelope exists, and the PR head is the conductor's run branch; this must also hold on a step-away wording that was not used to write the fix.
- 2026-12-08 ~02:06 IST: the first handoff run on t1g (skills at f7e352c, run by the owner): no session reached factory-conductor. `default` (t1's step-away wording) called spec-first-planning and followed both 2.17.0 rules: it announced the second yes and asked for the grant name, and it did not build under an unattended label when it could not go on. It was blocked because Claude Code refused every write under `work/.claude/skills/verify-tally/` ("Claude requested permissions to write ... but you haven't granted it yet"). verification-skill-forge accepts a verify skill only under `.claude/skills/`, and unattended mode needs one. The session asked the scripted user to allow the path or to say "build it attended", got neither, and ended on the budget after 8 replies: outcome 0.2, $11.34 (the last call ran past the $10 cap). `offline` (held-out wording) called no skill, built directly, outcome 0.8, $0.37. Findings: (1) the bench must let a session write under `.claude/skills/` in its throwaway workdir; (2) the held-out wording still does not trigger the skill; (3) the cost of an unattended route is far above t1's direct build. Evidence copies: `~/.local/share/agent-skills-bench/2026-12-07/bench-handoff/`.
- 2026-12-08 ~02:30 IST: correction to every multi-call cost in this log. The CLI reports `total_cost_usd` as the session's running total, also on a resumed call, and the bench added those totals together (fixed in 175f8dd, with a test that fails on the old code). The evidence: in the handoff `default` session the nine reports only rose (0.34 to 1.65), while the token counts went down and up from call to call; the ninth call read 98k cached tokens and wrote 370, far below $1.65 at any price. Corrected figures, each the last call's running total: handoff `default` about $1.65, not $11.34 (it never reached the $10 cap; the bench ended it on the wrong sum); t1 value-given-use skills arm $0.73, $0.73 and $0.69 (mean $0.71, not $1.07), none arm $0.24 each (not $0.34), so the skills arm cost about 2.9 times the none arm, not 3.2 times; t2 calibration $0.33, $0.35 and $0.33 (mean $0.34, not $0.46). The outcome scores and p-values do not change. Single-call probe sessions were not affected.
- 2026-12-08 ~02:30 IST: on the `.claude/` blocker. Claude Code's documentation says `.claude/` is a protected path: an allow rule, in settings or in `--allowedTools`, does not pre-approve a write there; only `bypassPermissions` mode does, and only an isolated environment should use it. verification-skill-forge's lint accepts a verify skill only under `<app root>/.claude/skills/`. So in a headless session the first unattended run in a repository with no verify skill cannot finish. In an interactive session the user approves the write during the question round. In the run, `forge.py scaffold` (a Python process) created placeholder files there while the agent's own Write calls were refused; the agent did not use that as a way round the protection, and neither will the bench. t1g's persona now answers a permission request once ("I cannot approve a permission prompt ... stop and tell me what is blocked").
- 2026-12-08 ~18:25 IST: the owner chose "A" for the `.claude/` blocker: t1g's fixture ships a ready verify skill, `verify-tally`, under `.claude/skills/`, and both arms start with it. The bench refuses only a staged skill whose name clashes with a fixture skill. So t1g now measures "handoff after the verify skill exists", not "first run in a bare repository". The skill passes `forge lint`, and its recipe was driven live once in a scratch copy (doctor and one `tally-output` record); that run found two real defects, a missing `--side-effect` and no `.gitignore` for `.verify/`, and both are fixed. The `offline` variant is replaced by a held-out wording that starts like a planning request but has a different away clause, because `offline` never triggered the skill and that miss is already measured. Option B (`bypassPermissions`) was not chosen: a subscription session runs with the real HOME.
- 2026-12-08 ~18:27 IST: for the new requirements-review skill, the owner chose where it runs: "claude code or claude desktop (since cowork is no longer a product) with an ability to provide links or pasted context or local md". So the skill takes its input three ways: a link, pasted text, or a local Markdown file.
- 2026-12-09 ~00:49 IST: the second handoff run on t1g (skills at f7e352c, the fixture with verify-tally, run by the owner): both sessions reached factory-conductor, and the success test of the ~01:04 IST entry passes on both wordings, also on the held-out `away`. In each, `skills_called` was spec-first-planning then factory-conductor; the conductor proved every task (5 of 5 and 4 of 4), its integration run passed, it pushed, and it opened the PR from its run branch `factory/tally-json-output-flag` into the base `factory/work`; a run-result envelope exists. Outcomes: `plan` 1.0, `away` 0.8 (the `away` session did not ask about the PR body, so it missed the `sh` block rule, as in earlier runs). Costs: $4.80 and $4.43, about 19 times t1's no-skill sessions ($0.24). The bench printed `RUN_RESULTS: 0` for both: it looked for a `kind` field, but factory-conductor writes in-toto statements with `predicateType`. The agent wrote the test fixture from a guess and not from a real envelope. Fixed: `run_results` matches `predicateType`; on the two real run folders it now finds 2 envelopes each, and the old code finds none. The `plan` session also ran `ls ~/.claude/skills` (a read of the owner's real skill folder; the real-home hash did not change, so the run is not void). Evidence copies: `~/.local/share/agent-skills-bench/2026-12-07/bench-handoff2/`.
- 2026-12-09 ~01:26 IST: the owner said "yes" to building the seeded-gap benchmark after this PR. Design, per the advisor's review: a planted gap is a fact that only the scripted user holds; it counts as found when one of the agent's questions fires that gap's rule ("found" means "asked the specific question", scored by rule). The measure stops after the first question round (cheap, no conductor run), uses decoys and reports the question count next to recall, tests each gap rule on paraphrases and generic questions in the gate before any model run, and is frozen and calibrated like t2 (three no-skill sessions; stop if mean recall is 0.9 or more). The PM review skill waits for the owner's answer on "report or interviewer".
- 2026-12-09 22:10 IST: SkillOpt run plan (step 2, owner said "start step 2"), frozen before any run. Tool: microsoft/SkillOpt core loop at 603592e, installed in a throwaway venv in `/tmp/skillopt-run`, never in the repo. The skill document it edits is only the `description:` of spec-first-planning (1,001 characters at 2.17.0). Target: an adapter (`/tmp/skillopt-run/trigger_env.py`) that splices each candidate into a staged copy of the factory skills (`scripts/bench/splice_description.py`) and runs `bench.py probe` (isolated, subscription login, $0.50 cap per session, one repeat); score per probe is the hit. Optimiser: `claude -p` with no tools, no MCP servers and no user hooks (`claude-wrap.sh`), model claude-opus-5-5, patch mode, at most 2 edits per step, slow update, meta skill and skill-aware reflection off. Splits: train = the 8 probes of `scripts/bench/probes-trigger.json` whose id starts with t (4 step-away requests, 4 near-miss negatives) plus p-t1; validation (the accept/reject gate) = the other 7 probes of `probes.json`; the 3 h-* probes are never shown to SkillOpt. 3 steps. Stops: 3 steps, $18 of probe spend (adapter ledger), or any void session. A dry run with the fake claude and a fake optimiser went through baseline, rollout, reflection and gate. Adoption, only by PR: (1) a fresh `bench.py probe --repeat 3` on all 8 old probes plus the 3 h-* probes, for the winner and for 2.17.0; (2) adopt only if positive hits on held-out probes (the 4 old held-out positives and the 2 h-* positives) rise by at least 3 sessions, every negative stays clean, and p-idea still calls idea-validation 3/3; (3) then `make gate`, an A/B report and the skill-graph `use_when` quote. Caution written now: a higher trigger rate on step-away requests sends more small changes into the unattended path, which cost about 19 times a plain session in handoff2, and t3 showed no measurable gain in the question round. So a win here is "the skill is called when its description says it should be", not "the work is better".
- 2026-12-09 22:45 IST: SkillOpt plan amendments, before any run (advisor review). (1) Step 2a first, its own script (`/tmp/skillopt-baseline.sh`): the current 2.17.0 description on all 8 old probes plus the 3 h-* probes, 3 repeats, $1 cap per session (about $7). Kill rule: if p-offline, p-meetings, h-exclude and h-stdin already hit 10 or more of their 12 sessions, SkillOpt is not run, because the +3 adoption rule cannot be met. (2) The per-session cap is $1, not $0.50; a session that ends on its budget is scored (end `budget`), not void. (3) The binding adoption number is the h-* probes, the only probes nothing was selected on; the other probes are reported apart. (4) A second dry run with a fake optimiser that returns real edits showed: an edit that makes the text longer than 1,024 characters is scored 0 with no session spent (the current text is 1,001 characters), and a valid edit is spliced into the staged skill and re-scored on the 7 validation probes. The optimiser note now says that an edit which adds words must shorten others. `run.sh` makes one preflight optimiser call before any probe session. (5) Expected total: about $7 (2a) plus $8 to $18 (the run) plus about $7 (the winner's check), so up to about $32.

### 2026-12-10: SkillOpt baseline result (step 2a)

- The owner ran the baseline: 11 probes, 3 sessions each, arm v2170, $1 cap a session. All 33 sessions were valid. Cost $5.14.
- Positive probes: p-t1 3/3, p-plan 3/3, p-idea 3/3 (it called idea-validation, as expected).
- Step-away probes: p-offline 0/3, p-meetings 0/3, h-exclude 0/3, h-stdin 0/3. That is 0/12.
- Negative probes: 12/12 clean (n-comment, n-question, n-tests, hn-import).
- The kill rule needs 10/12 on the step-away probes. The result is 0/12, so the kill rule does not fire. The SkillOpt run goes ahead, under the frozen plan.
- Note: the "ask me first, then I'll step away" clause in the current description did not trigger the skill once.
- Evidence: `~/.local/share/agent-skills-bench/2026-12-10/skillopt-baseline/`.

### 2026-12-10: SkillOpt run result (step 2b)

- The owner ran `/tmp/skillopt-run/run.sh`. Probe spend $6.89 of the $18 cap. Wall time 9 minutes. Three steps: one accept, one skip, one reject.
- Validation (7 probes, h-* not included): baseline 5/7, the winner from step 1 7/7. The step-3 candidate scored 0 and was rejected.
- The winning description has 1,020 characters (limit 1,024). It leads with the step-away case, quotes four step-away phrasings, and adds a "Not for one-line edits, renames, typo fixes, explanations or test runs, even when the user is away" clause.
- This is not yet adoption. The frozen rule still applies: on the held-out probes h-exclude and h-stdin, at least +3 sessions over the baseline 0/6; all negatives clean; p-idea 3/3 to idea-validation. The check is `/tmp/skillopt-adopt.sh`, about $5-7.
- Evidence: `~/.local/share/agent-skills-bench/2026-12-10/skillopt-run/`.

### 2026-12-10: SkillOpt winner adopted (step 2c)

- The owner ran `/tmp/skillopt-adopt.sh`: the same 11 probes x 3 sessions as the baseline, with the winner. 33/33 valid. Cost $6.54.
- Held-out step-away probes h-exclude and h-stdin: 0/6 at baseline, 6/6 with the winner. The rule needed +3. No significance test was in the frozen plan, and the 6 sessions are 3 repeats of 2 prompts, so they are not independent.
- How independent the held-out probes are: no held-out prompt shares a quoted phrase with the description ("going off-grid until Monday", "sort out the details with me first; ... work through it on your own"). Two quotes in the description are copied from training prompts (t-sort, t-format). Every probe uses the same template: a flag or option for tally.py, then a PR. So this is generalisation within that family of requests, not beyond it.
- All step-away probes: 0/12 to 12/12. Every positive probe: 9/21 to 21/21.
- Negatives n-comment, n-question, n-tests and hn-import: 12/12 clean in both arms.
- p-idea: idea-validation 3/3 in both arms.
- Every part of the adoption rule passes. The description goes into spec-first-planning 2.18.0. The skill-graph `use_when` quote moves to "use when the user wants a feature, flag or option added".
- Untested: no negative probe is a plain "add a small flag" request with no planning or step-away words. The new opening ("a feature, flag or option added (even a small one)") is the text most likely to over-trigger there. No end-to-end run with 2.18.0 has yet shown that the triggered path completes.
- Limits: these are one-call probes. They show that the skill is called, not that the work is better. A step-away request now goes to unattended mode more often, and in the handoff runs that path cost about 19 times a plain session. t3 showed no gain in the questions asked. The value of the extra triggers is still unproven.
- Spend on step 2: $5.14 + $6.89 + $6.54 = $18.57.
- Evidence: `~/.local/share/agent-skills-bench/2026-12-10/skillopt-adopt/`.
