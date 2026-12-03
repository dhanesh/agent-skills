# Feedback report: the replay, pin and plan-field run (2026-12-04)

Run `run-20261203T190346Z-c50ecb`, PR #144. It built the three fixes the owner chose from the
feedback-fixes run (replay a rule over every spec, dogfood `[checked: ...]`, the escaped and
recipe pin forms). It also built the two coupling fixes the owner added during the run: the
default-branch lookup and the plan-field registry with a `critical` list.

## Result

- 10 of 10 tasks proven and merged. No task needed a repair.
- 30 of 90 dispatches used: one executor, one reviewer and one verifier for each task.
- Every evidence check passed on its first run.
- New versions: spec-first-planning 2.13.0, factory-conductor 1.9.0.
- `make ab-validate` on the run head: 6 IMPROVED (the new `SINCE_REPLAY_PINS` rows), 111 held,
  293 HELD*, 0 UNPROVEN, 1 WORSE. The WORSE row is older than this run (see "For the owner").
- The spec survey over the 13 tracked specs gave 0 findings at the start and after each merge.

## How the run was monitored

After each merge, a monitor ran `make ab-validate` and the spec survey in a detached worktree.
It compared the results with the run-start baseline. It paused on a new WORSE or UNPROVEN row
or a new survey line. It never paused. Eight monitor runs were clean: after T1, T6 and T4, T5,
T2 and T7, T3, T8, T9 and T10. The run after T6 broke, because the conductor edited the
monitor script while it ran. T4 merged before the re-run, which then covered T6 and T4
together and was clean.

One monitor defect: its grep counted "HELD" inside ab-validate's summary text, so it reported
112 held guards where ab-validate's own line says 111. A reviewer caught the false "lost
guard". The files confirmed that no row changed. The monitor now has to read ab-validate's
summary line.

## How Jev and the advisor were used

- Jev checked whether a reviewer's report supports its verdict before the verdict was recorded
  (T3: 0.78, T8: 0.71). The T8 call sent the reviewer's report word for word.
- Jev classified and scored the 26 log entries in one call. The kinds came back with high
  confidence, but the "first-run impact" scores had low confidence (23 of 26 below 0.6). That
  is a true result: this log records factory-internal friction, not a new user's first run.
- Jev ranked the 12 fix candidates below in one call. The top two came back below 0.6
  confidence. The ranking keeps them on top for the reason given in the table.
- Two verifiers escalated uncertain Jev results (0.41 and 0.61) to the advisor and decided
  from the spec text.
- The advisor reviewed the first-run benchmark design. It found 3 blockers (see
  "Next: the first-run benchmark").

## For the owner

1. **R10's proof text.** R10 says "AB_RESULT: PASS". That cannot hold while the older WORSE row
   "gate-plan --time --cmd times commands with no plan" stays on main, because that row formats
   the base and head values differently. T10 was recorded as a pass on this reading: its six
   rows are IMPROVED, 0 UNPROVEN, and no other row is WORSE. You decide at merge. Fix 3 below
   removes the cause.
2. **Recipe edits (owner only).** These are listed as fix 5.
   `.claude/skills/verify-agent-skills/features/conductor-evidence-gate.md` line 403 still says
   "carries version 1.8.1".
3. **Merge with a merge commit, not a squash,** on both hops to `main`. `SINCE_REPLAY_PINS`
   is a merge commit on the run branch. A squash drops it, and the six rows would then turn
   UNPROVEN on main.
4. **Reinstall after the merge to `main`.** spec-first-planning 2.13.0 and factory-conductor
   1.9.0, with every agent's `-a`.

## Ranked fixes

Rank is by harm in an unattended run, scored by Jev and checked by the conductor. A gap that
lets a wrong result reach a merge ranks above a gap that causes friction.

| Rank | Fix | Target | Jev score (conf) | Why it ranks here |
|---|---|---|---|---|
| 1 | Skip a pinned file only when the *bumping* requirement's where list names it | spec-first-planning | 2.51 (0.51) | Today any requirement's where list hides a stale pin. Jev rated the gap real at 0.81. |
| 2 | PIN-RECIPE also sees a version in prose, and a recipe in the bumped skill's own folder counts as naming it | spec-first-planning | 2.34 (0.55) | Both cases stay silent, and the recipe goes stale (line 403 is a live case). |
| 3 | Fix the WORSE row's format so `make ab-validate` can pass on main | scripts | 1.91 (0.83) | A gate that always says FAIL teaches everyone to ignore FAIL. It forced the R10 reading above. |
| 4 | `make ab-monitor`: a repo target that reads ab-validate's summary line and the survey against a baseline | scripts | 2.04 (0.90) | The run used a scratch script. It broke once when edited mid-run, and it raised one false alarm. |
| 5 | Recipe refresh: survey, PinForm and PlanField cases, envelope payload, a docs-only step, the default-branch wording, line 403, isolate HOME, zsh-safe steps | verify-agent-skills (owner edit) | 2.07 (0.77) | 9 verifier entries. Each verifier built these cases by hand. |
| 6 | drive.py and verify_evidence.py: compare with base, refuse cut-off capture names, allow the same file name from two folders, fail cleanup outside the worktree | verification-skill-forge | 2.16 (0.77) | 4 verifier entries, each a retry or a silent no-op. |
| 7 | A register helper that inserts a row into a named skill's section | scripts (bcp14) | 2.05 (0.74) | Row ids repeat across sections. One executor first wrote into another skill's row. |
| 8 | The planner and the conductor agree on an empty `critical` list | spec-first-planning, factory-conductor | 1.91 (0.79) | The planner rejects `[]`, and the conductor accepts it. |
| 9 | A per-skill ab-validate subset that fits an executor's time limit | scripts | 1.91 (0.86) | A full run takes about 8 minutes, so executors cannot check their own rows. |
| 10 | The registry names the non-list `critical` FAIL and the refusal with no field at the path; a test checks that FAIL line's fixed prefix | docs/skill-contract, factory-conductor | 1.79 (0.63) | The docs shorten that line with "…", and no test reads it. |
| 11 | `next` says why a task waits | factory-conductor | 1.68 (0.67) | Carried over from the last run. |
| 12 | The survey prints each STALE line once | spec-first-planning | 1.35 (0.52) | Noise only. |

## What went well

- No repairs in 10 tasks. Briefs that carried what the merged tasks provide, and a "review
  focus" on the riskiest point, gave first-try passes.
- Reviewers and verifiers checked the review focus against files, not against the report. One
  caught the conductor's own counting error.
- The new rules ran on this run's own spec: the version-pin lint passed for both bumps, and
  the survey stayed at 0 findings.

## Next: the first-run benchmark

The owner asked for an improvement loop that stops on evidence. A first-run benchmark design is
drafted (a fresh agent, fixed tasks, hidden checks, a scripted user, a blinded judge). The
advisor found 3 blockers before it can become a spec:

1. Run a spike first. It must show that skills load from an isolated HOME under `claude -p`,
   that the conductor flow works headless, and how the run authenticates. Model spend and the
   API key are owner decisions.
2. Make the outcome checks fair to every arm. Several drafted checks test the skills' own files,
   so a no-skills arm would fail them by design.
3. Simulate the stop rule before agreeing the margins. As drafted, it mostly measures noise.

The full log is `2026-12-04-replay-and-pins-run-log.md`.
