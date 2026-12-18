# Pre-grant fixtures (from the eighth and ninth reviews, 2026-12-11)

These fixtures were built by hand in a scratch folder and are not committed. Each row says
what the fixture holds and what the real tools showed. The build of R3 turns each row into a
test fixture in `spec-first-planning/assets/test_workflow.py`.

| Fixture | Holds | What the tools showed | Spec rule it drives |
|---|---|---|---|
| f1 | Python package, tests with no `__init__.py`, no pyproject | detect_stack reports no `test` rail | verify-loop NEXT |
| f2 | f1 plus pyproject.toml | `python3 -m unittest discover` prints `NO TESTS RAN`, exit 5 on Python 3.12 | zero-tests STOP, both exit codes |
| f3, f4, f7 | pyproject, tests with `__init__.py` | `Ran 1 test`, `OK` | verify-loop passes |
| f5 | committed Makefile `test` target | detect_stack reports `make test` | rail from a Makefile |
| f6 | package.json `test` = `node --test` | `# pass 1` (no R3 pattern matched it then) | node:test row |
| f8 | Makefile and `tests/__init__.py` untracked | passes on disk; `make: No rule to make target 'test'` in a clone | clean-clone rule |
| f9 | `.mocharc.json`, node_modules | a rank-and-report stack; rank_risk has no field for it | workflow.py detects it |
| f10 | in-scope `feature/x.py`, larger `app/core.py` | the in-scope unit is in `remainder`; `ranked` is all `app/` | hint lists in-scope ids |
| f11 | f10 plus `web/app.js` | detection picks python; `web/app.js::h` is in no list | rank once per stack |
| f12 | Makefile runs `-python3 -m unittest` with a failing test | exit 0, prints `FAILED (failures=1)` | failure line fails the step |
| ff | a FIFO in the tree | `audit_posture.py` hangs (timeout 124) | R22 skips non-regular files; R11 timeout |
| fp | three `--envelope` runs of one spec | three envelopes, same subject, all pass check-envelope | plan pinned by spec digest |
| fv | verify skill with only `features/` committed | `forge.py lint` passes on disk | lint in a clean clone |

Runner output for the summary table is captured in `runner_outputs/`, and
`summary_parse_dryrun.py` checks the table on it. `probe_wallclock.py` (from the eighth
review) shows that `check_stop` records `budget_wall_clock` on a run whose tasks are all
`proven`.
