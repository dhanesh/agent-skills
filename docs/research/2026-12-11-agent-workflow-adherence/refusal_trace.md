# Refusal trace: every refusal and ASK reason, mapped to the contract model (2026-12-11)

The Lean contract model (`docs/factory/workflow-model/FactoryPlan.lean`) can show that a
template is enough for the facts it holds. It cannot show that a fact is missing. This
trace goes the other way: it lists each reason that a shipped tool refuses or asks, and
maps it to a fact in the model, or to a named list of reasons outside the model.

## check-grant ASK reasons (`spec-first-planning/assets/contract_check.py`)

| Reason | Model fact | Note |
|---|---|---|
| `branch`, `default-branch`, `detached`, `branch-unknown` | `onWorkBranch`, `onPatternBranch` | The work branch comes first, before any commit. |
| `ci-config` | `noCiChange` | Any CI file in the branch diff against the default branch makes push and PR ask. So the CI rail of verifier-installer goes in its own PR. |
| `gate-ask` | `pushGranted` | The grant's answers must grant `push_branch` and `open_pr`. |
| `tracked` | `gitignored` | A committed grant covers nothing. |
| `subject`, `stale` | `planEnv` with `grantCovered` | The grant pins the plan, and the plan must still match the spec. |
| `ci-tag` | release model (outside the feature template) | Release-conductor owns tags. |
| `expired`, `lifetime`, `revoked`, `superseded` | outside: time and owner actions | At run time `next` prints the ASK as a STOP. |
| `worktree`, `pipeline` | outside: run context | Covered by R10 (worktree) and the factory-pipeline non-goal. |

## write_grant.py refusals

| Refusal | Model fact |
|---|---|
| `--accepted-by must name the human who said yes` | `humanStart` (grant is a human step) |
| `spec is not decision-closed` | `specLinted` (the `--unattended` lint) |
| `an installed skill is older than the repository's default` | `skillsCurrent` |
| `--plan ... is stale`, `does not pin the spec`, `fails the reference checker` | `planEnv` |
| `expires_at must be in the future` | outside: time |
| reentry allowlist violations | outside: re-entry is optional |
| answers format errors | outside: input format |

## factory-conductor init and finish

| Refusal or stop | Model fact |
|---|---|
| plan fails `check-envelope`, C6 commands, cycles, tier fields | `planEnv` |
| grant does not cover the plan | `grantCovered` |
| branch does not match, or is the default branch | `onPatternBranch` |
| base branch not on origin (warning) | `basePushed` |
| run branch `factory/<plan-slug>` exists | `runBranchFree` |
| no harness subagent ids, writer equals verifier | `freshSubagents` |
| evidence gate off | `verifySkillLive`, `featuresMapped` (plan carries `verification`) |
| `STOP: integration_red` | outside: outcome of the run; `next` prints it as a STOP |
| `GATE: ASK` for push or PR | `pushGranted`, `noCiChange` |
| budget stops, `grant_ask`, `new_human_decision` | outside: run-time stops; `next` prints the conductor's STOP |
| git < 2.31, Windows | outside: platform |

## What the trace added to the model (iteration 7)

- `noCiChange` with a destroying effect: the CI rail on the run's branch blocks every
  unattended push (`ci_rail_blocks_unattended`).
- `pushGranted`: a grant without `push_branch` and `open_pr` ends at ASK.
- `runBranchFree`: a leftover run branch blocks init.
- `onWorkBranch` before the first commit: the loop, net and feature-map commits must not
  land on the default branch.
- `suiteInPlan`: the conductor runs only the plan's verify commands, so the net catches a
  regression only when every task's verify runs the repo's test command
  (`net_needs_suite_in_plan`).

## Offline checks on the bench fixture (t1g)

- `detect_stack.py`: `missing: build, ci, format, test`. There is no test entrypoint, though
  `test_tally.py` exists. With a "test rail present" check, every arm would stop at
  verify-loop. The bench fixture needs a test entrypoint before the plan is frozen.
- `rank_risk.py`: all four units are in `covered`. The net check passes.
- `audit_posture.py --fail-on high`: exit 0.
- Follow-up B, the full body: the plan carried `verification`, and all four tasks have an
  evidence verdict `pass`. Arm (a) is a real baseline under the four-part success rule.
