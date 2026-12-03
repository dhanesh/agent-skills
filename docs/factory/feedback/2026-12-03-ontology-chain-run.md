# Feedback report: the ontology-chain run (2026-12-03)

Run `run-20261203T062102Z-38c92c`, PR #140. This was the first run on the skills that were
reinstalled from `main` on 2026-12-03 (spec-first-planning 2.10.0, verification-skill-forge
1.2.0, factory-conductor 1.7.1).

## Result

- 9 of 9 tasks proven and merged. Integration passed at `6a5cd71`.
- 29 of 81 dispatches used. One repair (T8, a broken Markdown table found by review).
- Every verify step passed on its first run.
- `make ab-validate`: 4 IMPROVED, 111 held, 286 HELD*, 0 UNPROVEN, 0 WORSE, against the run
  base and against `main`.

## How the feedback was collected

Each verifier brief asked for one "Friction:" line. Executor concerns, reviewer findings and
the conductor's own notes were added to the same log. The log has 35 entries: 6 from planning,
28 from the run and 1 after `finish`. The full log is `2026-12-03-ontology-chain-run-log.md`. The fixes below group them by the change that would remove them.

## Ranked fixes

Rank is by how much harm the gap can do in an unattended run, then by how many entries the fix
removes.

| Rank | Fix | Skill | Entries | Why it ranks here |
|---|---|---|---|---|
| 1 | Detect stale installed skills | spec-first-planning (or the release docs) | 1 | The installed planner was 2.8.1 and forge 1.1.1, while `main` had 2.10.0 and 1.2.0. An unattended plan would have skipped gate-plan with no warning. |
| 2 | "Checked against code" rule for spec decisions and requirements | spec-first-planning | 7 | D15 (cell format), D14 (redo bound), R6 (a command that did not exist) and R8 (version pins outside the where list) were all wrong about existing code. Each cost an executor a decision or a repair. |
| 3 | Where-list completeness: version pins and format docs | spec-first-planning | 3 | R8 was not satisfiable as written. T2 and T7 left the README and `references/evidence.md` behind. A lint can find pins of the old version outside the where list. |
| 4 | A task-plan fixture helper and a recipe refresh | verify-agent-skills, verification-skill-forge | 11 | Every gate-plan verifier read `load_plan` to build an envelope. Several recipes are stale (`Status: planned`, the ASSURANCE line, the schema-identical claim). The pipeline-tick fixtures have no `git init`, so git reaches the checkout under test. |
| 5 | Guidance for staged recipe steps | verification-skill-forge (prep guidance) | 4 | My staged steps read "Until R<n> merges", named no fixture and listed more cases than captures. Four verifiers had to work around this. |
| 6 | `gate-plan --cmd` to time one command while writing a spec | verification-skill-forge | 1 | The conductor's whole-skill gate takes 461 s (77% of the cap). I found this only because I timed it by hand. |
| 7 | Finish `brief verifier` | factory-conductor | 2 | The new command leaves the worktree, root and id slots for the conductor. It fills declared features, not touched ones. |
| 8 | Union cells across all passing records of a feature | factory-conductor | 1 | A variant that needs its own instance (file and s3 backends) cannot be proven today. |
| 9 | Report every `cells` problem at `init`, or say "the first problem" | factory-conductor | 1 | `init` reports one problem for each bad task, the same as the tier check, and a bad tier field stops it before cells are checked. The docs say "one line each". The owner chose to fix the docs. |
| 10 | Pin the `--ontology` file as a grant subject | spec-first-planning | 1 | An edit to `docs/ontology.md` does not make the grant stale. |
| 11 | A repo-wide gate check that each Markdown table is one block | scripts/gates | 1 | Doc tests check words, not rendering. Review found the split table, no test did. |
| 12 | Speed up the conductor suites | factory-conductor | 1 | `test_conductor_tiers` (45 s), `evidence` (26 s) and `reentry` (23 s) make the whole-skill gate too slow to use as a verify step. |

The owner asked to spec four fixes next: 1, 2, 4 and 6. Adding fix 3 to fix 2 is the agent's proposal, not the owner's decision.

## Smaller items

- `conductor finish` does not remove the run's re-entry timer; the next `watch` tick does.
  It was removed by hand before that tick.
- The recorder reserves the `proof-` prefix, but a recipe capture is named `proof-red`.
- The reentry recipe writes its grant through a test helper, against the "no internal
  setters" rule.
- `cells-unreadable` cannot be driven on the user path; the recipe does not say so.
- Recipe commands use unquoted variables that fail under zsh.
- `conductor.py` and `ledger.py` have no `--version` flag.
- A pinned "schema unchanged" test was reversed with no note in the spec.

## What went well

- gate-plan's static pass and `--time` pass ran before the run and found 0 problems in 20
  commands.
- Executors used Jev for small design choices and recorded the score (exit 2 for a malformed
  `cells` value, 0.98).
- Executors caught two spec errors (D15, the R8 version pins). Reviewers caught one spec error
  (D14) and one rendering bug (the split table). All four were fixed before merge.
- Verifiers drove the real tools on scratch fixtures. No real timer, envelope or branch was
  changed.
