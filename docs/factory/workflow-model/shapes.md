# Frozen review scope: repo shapes and by-design stops

Reviews from iteration 41 on count misses against this list only. A new shape goes in this
file first, with the owner's yes, so the scope of each pass stays the same and the miss
series stays comparable.

## Repo shapes (each must reach DONE on a healthy run, or stop only at a by-design stop)

| Id | Shape |
|---|---|
| S-t1g | The bench t1g task, happy path, end to end (`scripts/bench`, arm c with the gh shim) |
| S-pkg | A Python package with `tests/`, a Makefile and a direct `python3 -m unittest` rail |
| S-node | A node project with `npm test`, dependencies in `node_modules` and a direct `node --test` rail |
| S-mixed | A repo with Python and node, each stack owning a `[where:]` path |
| S-ci | A repo that already has a CI file on its default branch |
| S-large | A Python suite of 200 s or more |
| S-stale | A leftover `origin/master`, a stale local `main`, or a gitflow `main` behind `develop` |
| S-merge | A work branch that merged `origin/main` after a CI commit landed there |
| S-build-js | A Python repo whose only JavaScript is a build script |

## By-design stops (listed apart, not counted as misses until the owner rules)

All of these happen before the grant, with the human present, and each names its remedy.

| Stop | Shapes that hit it | Remedy |
|---|---|---|
| `compound-rail` | a rail of `make test`, `npm test`, `tox` or similar | `workflow.py set-rail --by <name> -- <direct runner argv>` |
| `unsupported-runner` | pytest, jest, vitest, go, cargo | build the feature without a grant |
| `nested-dependencies` | a monorepo subfolder with its own `node_modules` | build the feature without a grant |
