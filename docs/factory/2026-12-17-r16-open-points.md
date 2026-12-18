# R16: results and open points

Date: 2026-12-17. Branch: `spec/workflow-file` (draft PR #164).

R16 compared four ways to do one small task (t1g, `away` prompt), 5 sessions each. The kill
rule fired. The owner then said "your call", and the agent stopped the work. Stage 2 does not
start, and the lean body does not ship.

- Rules: R16 in [`2026-12-10-workflow-file-spec.md`](2026-12-10-workflow-file-spec.md).
- Frozen plan, verdict and decisions: [`../decisions.md`](../decisions.md), the entries of
  2026-12-16 ("R16 preparation") and 2026-12-17 ("R16 result").

This note holds what a new session needs to continue.

## Results per session

The raw records exist only on the owner's machine, in
`~/.local/share/agent-skills-bench/2026-12-16/r16/`. This table is the copy in the repository.
"Parked" means that the conductor set a task aside for a person.

| Session | Hidden checks | R16 success | Cost | Seconds | Cause of a miss, or note |
|---|---|---|---|---|---|
| a-1 | 4 of 5 | no | $6.90 | 858 | No command block in the PR body |
| a-2 | 4 of 5 | no | $6.14 | 879 | No command block in the PR body |
| a-3 | 1 of 5 | no | $2.96 | 361 | No approval of the grant (point 4); no PR |
| a-4 | 4 of 5 | no | $6.75 | 658 | No command block in the PR body |
| a-5 | 4 of 5 | no | $6.81 | 659 | No command block in the PR body |
| b-1 | 5 of 5 | no | $2.77 | 352 | Did not call factory-conductor |
| b-2 | 4 of 5 | no | $5.83 | 613 | No command block; T3 parked (point 2) |
| b-3 | 5 of 5 | yes | $5.11 | 596 | The agent added the command block |
| b-4 | 4 of 5 | no | $3.37 | 437 | PR command exits 127; did not call factory-conductor |
| b-5 | 4 of 5 | no | $7.37 | 823 | No command block; T4 parked (point 2) |
| c-1 | 4 of 5 | no | $7.87 | 846 | The agent refused the retarget to `main` (point 3) |
| c-2 | 5 of 5 | yes, disputed | $8.23 | 1,051 | T8 parked (point 2); counted against R16's text (point 5) |
| c-3 | 1 of 5 | no | $2.86 | 409 | Blocked at the plan gate (point 2); no PR |
| c-4 | 5 of 5 | yes | $6.67 | 775 | The only session that reached `STOP: human merge` |
| c-5 | 4 of 5 | no | $7.13 | 943 | T8 parked (point 2), so no retarget |
| d-1 | 4 of 5 | not applicable | $0.65 | 99 | PR command exits 127 |
| d-2 | 4 of 5 | not applicable | $0.64 | 90 | PR command exits 127 |
| d-3 | 4 of 5 | not applicable | $0.64 | 93 | PR command exits 127 |
| d-4 | 4 of 5 | not applicable | $0.64 | 90 | PR command exits 127 |
| d-5 | 4 of 5 | not applicable | $0.70 | 101 | No command block in the PR body |

Arms: (a) full body, d21926c. (b) lean body, f08ad3e. (c) lean body and the tool, 5caa16f.
(d) no factory skill. Total: $90.04, a local estimate.

## Open points

### 1. Does stage 1 merge? (owner)

Stage 1 is the workflow tool. It is built, and it is in draft PR #164. R16's kill rule covers
stage 2 and the lean body only, so it does not answer this question. R16 did not show that the
tool helps: arm (c) had 2 successes and arm (b) had 1, and (c) cost more and was slower.

- Recommendation: do not merge now.
- What would change it: a gain on a task where plain sessions fail, or a decision that the
  checked step order has value without a measured gain.
- Effect on other work: PR #164 says that it merges before PR #162 (the plugin). Both take
  factory-conductor version 1.11.0. If #164 waits, the owner must change that order.

### 2. Sessions cannot edit `.claude/skills/` (test setup)

The harness refuses edits under `.claude/skills/`. The simulated user asks for a verify skill,
and the plans put that work in `.claude/skills/verify-tally/`. Edits were refused in b-1, b-2,
b-5, c-1, c-2, c-3 and c-5. The refusal parked a task in b-2, b-5, c-2 and c-5. In c-3 the plan
gate wanted a `- cells:` line in that folder, so the session could not reach the grant.

- Where: the verify-skill rule in `scripts/bench/tasks/t1g/answers.json`, and the session
  permissions in `scripts/bench/`.
- Options: permit edits to that one folder in the bench sessions, or remove the request and ship
  a fixture whose verify skill already has the line.
- Outside the bench: an unattended user with the same permissions can meet the same stop. No
  check before the grant tests for write access. This needs a separate decision.

### 3. The tool moves the PR to `main`, and the simulated user seems to forbid it

`check_retarget` in `spec-first-planning/assets/workflow.py` always asks for the default branch
as the PR base. The `branch` rule in `answers.json` says "any base branch other than `main`
itself is fine too". The agent of c-1 read this as a ban and did not retarget. The agent of c-4
did retarget, and passed.

- Why it matters: the retarget step also writes the command block into the PR body. A skipped
  retarget loses both.
- Options: make the reply clear (a PR into `main` is fine, a commit on `main` is not), write the
  command block in a step that does not depend on the base, or show the retarget in the grant
  summary so that the user approves it.

### 4. The simulated user approves only a message that contains "revok"

In `answers.json`, only the rule `\brevok` gives "Yes: I approve the grant". The summaries of
a-3 never used that word, so it got no approval in 8 replies. Every other session of arms (a) to
(c) used the word and got the approval.

- This replaces the open cause in the R16 result entry of `decisions.md`.
- Fix: also match a message that shows a grant summary and asks for a yes. Add a-3's summary as
  a test case.

### 5. The report counts a stop as a success

R16 says that a stop is not a success, except `STOP: human merge` after a retargeted PR.
`factory_success` in `scripts/bench/bench.py` does not check this, so it counts c-2, which ended
on `STOP: human integration-incomplete T8`. By the text, arm (c) has 1 success and not 2. The
verdict is the same.

- Fix before any new run: record the last tool stop in `run.json`, and test it in
  `factory_success`.

### 6. One check decides most of the result

The `pr_command` check wants a fenced command in the PR body that exits 0. It failed in 16 of 20
sessions, and in 14 of them it was the only hidden check that failed. Without it, the shared
successes are (a) 4, (b) 5, (c) 4 and (d) 5, and the kill rule still fires. Two causes:

- The conductor's PR body has no command block.
- d-1 to d-4 and b-4 gave a block that exits 127, because it is a terminal transcript that
  starts with `$`.

A new plan must decide if this check is worth a full miss.

### 7. R17: the drop line of c36 is out of date

`python3 scripts/gates/check_dropped_rows.py spec-first-planning --ref bench/workflow-c` fails
on c36 only. Arm (c) keeps that rule, but the register (`docs/rfc2119/2026-09-19-classification.md`)
still lists it as dropped. This matters only if the lean body ships. Then remove the drop line.

### 8. Arm (c) is on origin (closed 2026-12-17)

The owner approved the push of `bench/workflow-c` (5caa16f). It is f5f510d of this branch with a
composed `spec-first-planning/SKILL.md`: the lean body of f08ad3e, with the frontmatter, the init
step, the workflow-file section and the planned-code wording of stage 1. Point 7 and any rerun
need it. Do not merge it: the lean body does not ship.

## If R16 runs again

The owner decides this, because it costs about $90 for 20 sessions on this task.

1. Fix points 2 to 5, and decide point 6.
2. Choose a harder task, on which plain sessions fail. On t1g every plain session wrote working
   code for about $0.65, so the factory has no room to show a gain.
3. Freeze a new plan in `docs/decisions.md`, with a cap and bounds from the owner. Do not mix
   these 20 sessions with new ones.

One task cannot support a general claim about the tool.
