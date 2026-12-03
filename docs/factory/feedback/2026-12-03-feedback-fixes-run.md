# Feedback report: the feedback-fixes run (2026-12-03)

Run `run-20261203T143646Z-df6163`, PR #142. This was the first run on the skills that were
reinstalled from `main` after #141 merged (spec-first-planning 2.11.0, verification-skill-forge
1.3.0, factory-conductor 1.8.0). It built the four fixes that the owner chose from the
ontology-chain run's report.

## Result

- 9 of 9 tasks proven and merged. Integration passed at `c039dd8`.
- 30 of 81 dispatches used. There was one repair (T3). It followed an owner ruling in the middle of the run.
- The evidence gate rejected one task: T3, as `evidence-failed`. Every other evidence check passed on its first run.
- The cells gate had its first real use. T1 proved 6 cells and T2 proved 3 cells, each on the first try.
- `make ab-validate` at T9: 4 IMPROVED, 111 held, 290 HELD*, 0 UNPROVEN, 0 WORSE.

## How the feedback was collected

Each brief asked for one "Friction:" line. The log also holds executor concerns, reviewer
findings and the conductor's own notes. It has 47 entries: 4 from planning, 42 from the run
and 1 after `finish`. The full log is `2026-12-03-feedback-fixes-run-log.md`.

## The owner gate

T3's verifier failed the "checked against code" rule as the spec wrote it. Under
`--unattended` the rule failed every real spec, this run's own spec included (6 FAILs). It
matched plain words (`main`, `where`), substrings (`fail` inside `evidence-failed`) and names
that this plan itself adds. Four spec-hints recipe steps that lint tracked specs broke.

The conductor stopped the re-entry timer and asked the owner. The owner made two rulings:

- **Narrow the rule.** It now matches whole words only, and only names that look like code. A replay over the 12 tracked specs that have a Decisions section gives 20 hits, and each one is a real code name.
- **One recipe exception.** T3's repair could change the expected results of those four steps only.

The repair passed verify, review and evidence on its first try.

## Ranked fixes

Rank is by how much harm the gap can do in an unattended run, then by how many entries the fix
removes.

| Rank | Fix | Skill | Entries | Why it ranks here |
|---|---|---|---|---|
| 1 | Replay a new lint rule over every tracked spec and count the false hits before the rule goes into a spec | spec-first-planning (planning guidance) | 3 | R3 as written failed every spec. The replay behind D12 checked only that D14 and D15 failed. This caused the run's only owner gate. |
| 2 | Use `[checked: ...]` on every decision that makes a claim about code (dogfood) | spec-first-planning | 3 | R8, I1 and D4 said "one problem per bad task", but the code reports one per bad field. This spec still fails its own rule 3 times (D6, D12, D13). |
| 3 | The pin check also matches escaped versions (`2\.11\.0`) and scans `features/` recipes | spec-first-planning | 2 | T6 had to edit a file outside its where list. A recipe still pins conductor 1.8.0. |
| 4 | `write_grant` passes the spec path to `lint()`, so the checked rule also runs at grant time | spec-first-planning | 1 | Today a grant skips the rule that the lint enforces. |
| 5 | `conductor hold` and `conductor note --owner` | factory-conductor | 2 | During the owner gate the timer had to be removed by hand. The owner's ruling had to be pasted into every brief by hand. |
| 6 | `conductor brief executor`, with what merged dependencies provide; fill the slots of `brief verifier` | factory-conductor | 4 | Every executor brief was built by a script in the scratchpad. Dependency notes from the conductor were incomplete (T2). |
| 7 | Join wrapped constraint lines in the plan envelope | spec-first-planning | 2 | Constraint texts are cut off at their first line. Two subagents could not read them. |
| 8 | Recipe refresh after the run: set `SPEC_LINT_SKILL_ROOTS=` in Launch, make steps zsh-safe, un-stage merged steps, add the missing captures | verify-agent-skills (owner edit) | 12 | Four verifiers set the variable themselves. Staged "Before R<n>" text outlives its requirement. |
| 9 | `pipeline_testkit` copies the whole planner assets folder | factory-pipeline | 1 | A new planner module broke more than 40 pipeline tests until the import was made tolerant. |
| 10 | `next` says why it holds a task back, and `--waves` uses the same overlap rule | factory-conductor, spec-first-planning | 1 | T3 waited for T1 with no message, and the plan's waves did not match the run. |
| 11 | `finish` removes the run's re-entry timer | factory-conductor | 1 | This is the second run where it was removed by hand. |
| 12 | A/B `SINCE_*` rows survive a squash merge | scripts | 1 | The rows pin a merge sha on the run branch. |

## Smaller items

- The flaky `test_conductor_reentry` pid race appeared once under parallel suites.
- The installed check still reads a single skill folder that is a symlink into the repository.
- `write_grant` prints no NOTE when the staleness comparison is unknown.
- The line numbers in the BCP 14 register are stale.
- Decision-log entries from different runs read alike. Label each entry with its run id.
- Correction to the chain run's report, fix 9: `init` reports one tier line for each bad field (`min_tier`, `clauses`), not one for each task. Cells give one line for each bad task. T8 found this, and the conductor docs now say it.

## What went well

- The new skills caught their own defects in this run. The verifier found the broad rule before merge, and integration passed.
- The cells gate worked on its first real run.
- Briefs that carried merged-task facts and earlier verifier friction made T7 and T8 quick.
- Asking T8 to show that its new tests fail on the base produced 7 real assertions, including a comparison with real `init` output.
- Verifiers drove the real tools on scratch fixtures. No real timer, install or grant was changed.
