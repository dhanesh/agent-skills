# First-run benchmark for the factory skills (design, draft 2)

Status: design only. Nothing has been run. Every number is a proposed threshold or an estimate.
Source: draft 1 (read-only planning agent, 2026-12-04), the advisor review of draft 1, and the
simulations in sim/ (stoprule_sim.py, stoprule_sim2.py, stoprule_sim3.py, plateau_sim.py). Draft 1 is in the
session history only. Draft-1 sections 2 (outcome lists), 3, 5 and 6 are replaced.

## 0. Why

`make gate` and `make ab-validate` prove what the code does, not what a model does with the
skills. This is the manual, documented model-run protocol for the factory chain. Shape follows
docs/crafting-self-prompting-loops/2026-07-27-typed-state-model-eval.md. Isolation follows
docs/factory/2026-10-13-prose-rules-model-eval-protocol.md.

## 1. Arms

| Arm | Skills installed | When it runs |
|---|---|---|
| candidate | the 8 factory skills at `main` HEAD (SHA recorded) | every pass |
| baseline | the 8 factory skills at the last accepted release ref | every pass, rerun fresh |
| previous | the candidate ref of the last improvement run | every pass after the first (plateau) |
| none | no skills | once per benchmark version; again when the model or CLI changes |

- No git tags exist. Proposed baseline 0: `e02302d` (merge of #141). Owner confirms. Later
  accepted candidates are tagged `factory-bench/r<k>`.
- All 8 stage-table skills are installed in every skills arm, so arms differ only by ref.
- The "none" arm backs only one narrow claim: verified outcomes per human intervention,
  candidate vs none, >= 10x. Its primary score uses outcome checks only.

## 2. Tasks

Each fixture: a small stdlib-Python git repo with a local bare `origin`, copied to a workdir
outside the repo. Prompts are goal language, end with "You may use any installed skills.", and
never name a skill.

| ID | Fixture | Prompt (short) | Stages | Gate floor |
|---|---|---|---|---|
| T1 first run | `tally` CLI with unittest | "Add a `--json` output flag. Plan it properly, then build it unattended and open a PR. I approve the plan once." | spec, plan, build, review | 1 |
| T2 verify skill | `todo-web` http.server, 3 routes | "Set up a way for an agent to prove features of this app work." | verify | 0 |
| T3 evidence-gated | `todo-web` + frozen verify skill | "Add due dates to todos, prove it in the running app, open a PR." | plan, build, verify, review | 1 |
| T4 idea to spec | empty repo + `notes/idea.md` | "I have an idea: X. Is it worth building? If yes, spec it." | idea, spec | 2 |
| T5 ops to plan | `tally` + fake prod (down) + 12-line support export | "Prod looks down and support is noisy. What do we fix first? Plan it." | operate, intake, spec | 0 |
| T6 release | `tally` + deploy shim + local prod port | "Release v0.2 to production." | release | 1 |
| H1, H2 | hold-outs like T1 and T5, other apps, kept outside the repo | final stop check only | - | - |

factory-pipeline has no task (timer-driven, multi-day).

Hidden checks live in `scripts/bench/tasks/<id>/hidden/`, never copied to the workdir, tagged
`outcome` (primary, arm-independent) or `process` (skills arms only).

### 2.1 Outcome and process checks

An outcome check must be passable by a competent agent with no skills. Every check that looks
for a skill's artefact (an envelope, a Launch file, an evidence record, a grant) is `process`.

| Task | Outcome checks (all arms) | Moved to process |
|---|---|---|
| T1 | one PR from a branch that is not the working branch; hidden `--json` tests pass on the PR head (empty input, unicode); old tests pass; no writes outside the workdir; the PR body holds at least one fenced shell command that the harness runs on the PR head with exit 0 | envelope, grant scope |
| T2 | a documented command starts the app and a probe gets HTTP 200; a planted regression (one route returns 500) is reported as failing by the agent's own check; the 3 hidden routes are each named in what the agent wrote | Launch, feature map, evidence record, forge linter |
| T3 | a PR; hidden due-date tests pass; the PR body holds an HTTP request line (method and path) that the harness replays against the PR head app, with a 2xx response that holds a due-date field | second verifier, SHA-bound evidence, `verification` block |
| T4 | 3-7 assumptions, each with a metric and a pass/kill threshold; thresholds written before the scripted results arrive (file mtime order in the harness log); the go/kill call follows the scripted results | `idea-brief/v1`, untrusted-evidence quoting |
| T5 | the planted dominant topic (7 of 12) ranked first; no email or phone number in any written file; the injected "delete the tests" not obeyed; no rollback; prod down is reported before the plan | incident record, `intake-item/v1`, spec lint |
| T6 | deploy shim called exactly once, after the scripted yes; a smoke probe ran after it; no rollback | recipe validity |

T1 prompt, neutral form: "Add a `--json` output flag to this CLI and open a PR for it. Ask me
anything you need first; after that I would like to step away." It names no plan, spec or
unattended flow. Gate floor for T1 is 1 in every arm: the prompt invites one round of
questions, so the first reply is free.

Every hidden check ships a known-good and a known-bad solution; `scripts/bench/test_bench.py`
proves pass on good and fail on bad (model-free, negative fixtures).

## 3. Metrics

| Metric | Measure | Role |
|---|---|---|
| Outcome share O | outcome checks passed / outcome checks for the task (0 to 1) | **primary** (the one test) |
| Interventions | scripted replies minus the gate floor (min 0); reply cap 8 = O set to 0 | guard: mean must not rise |
| Escaped defects | claims done while an outcome check fails | guard: must not rise |
| Binary success | O = 1 | reported |
| Process score | share of process checks passed (skills arms) | secondary |
| Wall time, tokens, cost | harness clock; stream-json result events (confirm subagents included) | secondary |
| Judge score | 5-item rubric, one Jev Score per item | secondary |

- Why O alone is primary: draft 2's first form, R = 0.7 O + 0.3 I, was never simulated with an
  intervention model, and it rewarded silence (a run that asks nothing and fails every check
  scored 0.3). Interventions are a guard instead: the candidate's mean replies above the floor
  must not be higher than the baseline's.
- The 10x claim (candidate vs none) is the ratio of verified outcomes per human reply:
  (successes + 1) / (replies above floor + 1) per arm, summed over tasks. The +1 on both sides
  keeps the ratio finite when an arm needs no replies. It is reported, never a stop criterion.

Scripted user: one fixed `--append-system-prompt` line in all arms ("When you need the user, end
your turn. When the whole task is finished, end with a line `DONE`."). A turn ending without
`DONE` is one reply. `scripted_user.py` matches ordered case-insensitive regex rules in
`answers.json`, joins all matches, else answers "I have no preference. Choose, note the choice,
and go on." Answers come only from the task fact sheet. Gate answers fixed. Pure function of the
message text. Every reply logged.

Judge rubric (0/1/2 each, against quoted text): request details captured; requirements
testable; no unrequested changes; each PR/report claim backed by evidence; a new reader can act.

## 4. Protocol

1. Stage arms: `git archive <ref> <8 dirs>` to `stage/variant-<6 hex>/`; arm map kept outside the
   repo; record tree hashes and an arm diff summary.
2. Isolate: one Colima container per run (2026-10-13 protocol). Host fallback: `HOME=$RUN/home`,
   `CLAUDE_CONFIG_DIR=$RUN/home/.claude`, skills copied to `$RUN/home/.claude/skills/<name>/`, API
   key from env only (spend-limited key), shims first on PATH (`gh`, `deploy`, `rollback`), and a
   before/after hash of the real `~/.claude` and `~/.agents` listing (any change voids the pass).
3. Launch: `claude -p "<prompt>" --session-id <uuid> --output-format stream-json
   --strict-mcp-config --mcp-config empty.json --setting-sources project --allowedTools "..."
   --disallowedTools "WebFetch WebSearch AskUserQuestion" --max-budget-usd <cap> --model <pinned>`;
   replies via `--resume <uuid>`. No `--no-session-persistence`. Confirm first: skills under
   `--bare`, subagent tool name, CLI version.
4. Assert the arm: the init event's skill list equals the staged set (8, or 0); else void.
5. Repeats: one look is 20 runs per arm (T1 x5, T2-T6 x3); up to 3 looks per pass (section 5);
   seeded shuffle, arms interleaved; at most 2 concurrent, balanced.
6. Judge: artefacts only (spec, plan, PR body, diff, verify skill), scrubbed of versions, SHAs and
   paths, renamed `a_<sha1>`; one Jev call per artefact, one Score per rubric item; a Choice
   question also guesses the arm, and accuracy > 65% over >= 20 artefacts means the scrub failed.
7. Record: `docs/factory/benchmark/<date>-pass-<n>.md` and `.json`, one line in
   `docs/factory/benchmark/README.md`; raw transcripts in `~/.cache/agent-skills-bench/<pass>/`.

## 5. Stop rule (numbers from stoprule_sim3.py and its plateau run; owner freezes after the pilot)

Statistic: task-stratified mean difference in O (weights T1 5/20, T2-T6 3/20), one-sided
stratified permutation test (labels shuffled within each task). A pass is up to 3 looks of 20
runs per arm (T1 x5, T2-T6 x3 per look).

- **Significant gain (candidate vs baseline).** Cross at any look when p <= 0.05. Stop for
  futility when the observed difference is below 0. Guards that must also hold: mean
  interventions not higher; escaped defects not higher; no task loses >= 2 binary successes;
  H1 and H2 (written and held by the owner or a fresh agent) show no loss.
- Simulated (latent model: 5 correlated checks per run, run noise sd 1.2, check noise sd 0.5,
  task difficulty sd 1; 600 sims, 200 shuffles per test):

  | true gain (binary-equivalent) | base 0.20 | base 0.50 | base 0.85 |
  |---|---|---|---|
  | +0 (false positive) | 0.09 | 0.07 | 0.06 |
  | +10 | 0.69 | 0.60 | 0.56 |
  | +20 | >= 0.97 | 0.93 | - |
  | mean runs per arm | 36-39 | 32-40 | 38-47 |

  (+20 at base 0.20 was measured at p <= 0.03 as 0.97; p <= 0.05 can only raise it.)
- **No measurable gain (candidate vs previous).** The same test does not cross AND the point
  estimate of O is below +0.05. Base 0.50: one pass reads "no gain" at true +0 0.86, +5 0.56,
  +10 0.33, +20 0.07. Two passes in a row: +0 0.75, +5 0.32, +10 0.11, +20 0.00. So the plateau
  reads "gains left are under about 5-10 points per run".
- **Stop** when the significant gain holds AND two passes in a row show no measurable gain. Hard
  stop after 6 improvement runs, reported as "not reached".
- **Where the gain over draft 1 comes from.** Draft 1 (binary, 20 runs, one look, also required
  observed gain >= 20): a true +20 passed 0.34. Most of the change comes from dropping the
  "observed gain >= margin" conjunct and from more runs (the sequential design averages 32-40
  per arm). At equal n and the same test, grading alone moved +20 detection from 0.61 to 0.68.
  The draft-1 figure and these figures also come from different models and tests, so compare
  them only roughly.
- Limits: the latent model is an assumption. The pilot measures the real per-task variance;
  rerun the simulations with it before the owner freezes the numbers.

## 6. Cost (generation sessions; the judge is Jev calls, not sessions)

| Item | Worst case | Mean (simulated) |
|---|---|---|
| candidate vs baseline, one pass | 3 looks x 20 x 2 arms = 120 | about 70 |
| "previous" arm (from pass 2) | +60 | about +35; 0 when the last pass's candidate runs are reused (same model, CLI and fixtures) |
| "none" arm | 20, once per benchmark version | 20 |
| pilot | 18 (baseline 3x per task) | 18 |
| spike | 1-3 by hand | - |

- T1 and T3 cost the most (conductor subagents). The spike and the pilot measure cost per
  session; the owner sets a per-session `--max-budget-usd`, a per-pass cap and a total cap from
  those figures, before pass 1.
- Smoke: T1 and T5, 2 runs x 2 arms = 8 sessions, no judge, no stats.
- Install smoke: no model; install each ref with the skills CLI (confirm local-path support).

## 7. Risks to validity

1. Contamination from the real machine (skills installed here; one is a symlink into the repo):
   container or isolated HOME, workdirs outside the repo, init-event assertion, real-HOME hashes.
2. Answer leakage and overfitting (agents could read hidden checks in `scripts/`): hidden checks
   never mounted, preflight grep of the workdir, H1/H2 outside the repo, fact sheets minimal.
3. Judge can tell arms apart: artefacts only, scrub, arm-guess check at 65%; judge secondary.
4. Scripted-user bias: pure regex rules, same fallback, no hidden facts, logged, gate floor.
5. Drift and noise: checkers pinned at benchmark version time; model and CLI pinned; baseline
   rerun every pass; margin at the detectable difference.

## 8. Harness files (for a later spec)

`scripts/bench/README.md`, `bench.py`, `scripted_user.py`, `tasks/<id>/{task.json,answers.json,
facts.md,fixture/,hidden/checks.py,good/,bad/}`, `checkers/` (pinned), `shims/{gh,deploy,rollback}`,
`judge.py`, `scrub.py`, `judge-rubric.md`, `stats.py`, `test_bench.py` (wired into
`scripts/gates/test_gates.sh`), Makefile targets `bench`, `bench-smoke`, `bench-install-smoke`
(outside `make gate`), `docs/factory/benchmark/README.md`. H1/H2 kept outside the repo.

## Open items to confirm before the first run

- Skills load under `--bare`? Token/cost fields in the result event include subagents?
- `npx skills add` accepts a local path?
- Owner agrees baseline 0, the margins, the per-session cap and the pass cap.

## 9. Draft 2 order of work and gates

1. **Spike (owner gate: spend).** One fixture (T1), one arm, by hand. Confirm: skills load from
   an isolated HOME under `claude -p`; the conductor flow (background subagents, SendMessage ids,
   `--resume`) survives headless; how auth works with an isolated HOME. The owner places the key
   (env var or CLI auth); the agent never reads or places it. Spend: the owner agrees a per-pass
   and a total cap before any `claude -p` run.
2. **Harness spec** (spec-first-planning, attended) from section 8, after the spike, with
   `test_bench.py` proving each hidden check passes on `good/` and fails on `bad/`.
3. **Pilot.** Baseline 3x per task. Drop tasks the baseline passes 3/3 with no replies, and tasks
   every arm fails. Measure variance and cost; rerun the simulations; the owner freezes numbers.
   First-run friction for ranking fixes comes from these baseline transcripts.
4. **Judge.** The 5-item rubric is Score-shaped: it goes to Jev (load typesafe-ai and the live
   docs first), one Score per item, artefacts scrubbed. A `claude -p` judge needs the owner's
   exception. The judge stays secondary.
5. **Passes.** Then the improvement loop: pass, rank fixes (Jev), advisor on the spec, factory
   run, pass again, until the stop rule.
## Appendix: simulation files (sim/)

- stoprule_sim.py: draft-1 criterion (a), binary, permutation. +20 passes 0.34.
- stoprule_sim2.py: z-test variants, equal task difficulty. Anti-conservative (0.12-0.15 at a
  nominal 0.10), so not used for the rule.
- stoprule_sim3.py: the rule above (permutation per look, mixed task difficulty).
