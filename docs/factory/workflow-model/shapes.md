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
| `rail-flag` | a recorded rail with a flag outside the accepted grammar (`-k`, `-f`, `--test-name-pattern`, `--test-shard` and others) | record the rail without the flag with `set-rail` |
| `no-rail` | a stack with units and no test command after verifier-installer has run once | `set-rail` |
| `nested-dependencies` | a monorepo subfolder with its own `node_modules` | build the feature without a grant |

## Attack ledger

A pass's zero counts only for what it attacked. A pass that repeats the previous pass's
prompt with no new target is the one that can end the loop. Each row says what has been
attacked on real tools, and what is still open.

| Area | Attacked by | Still open |
|---|---|---|
| verify-loop rail grammar, harness ids, plant | reviews 21-28 | `-p` patterns that exclude the plant file |
| safety-net | reviews 20-28 | none known |
| security-baseline | review 25 (trees) | `--write-baseline` and `--baseline` (R22, not built) |
| CI rule (`ci_diff_dryrun.py`) | reviews 26-28 | shallow clones (scope proposal) |
| detached runs (`detached_run_dryrun.py`) | reviews 26-28 | real machine sleep |
| conductor and the `no-commits` re-run | reviews 22, 27, 28 | the re-run with the evidence gate on |
| finish: protected files and test ids | reviews 16-28 | none known |
| R8, R19 and R27 read in full | none | all |
| grant, push, retarget, merge on real tools | read only so far | all (needs workflow.py, write_grant changes and the gh shim's `pr edit`) |

## gh pr view shapes (captured 2026-12-12, gh read-only)

Captured with `gh pr view <n> --json number,state,headRefOid,baseRefName,mergeCommit` on a
merged PR of this repository and on a closed and an open PR of a public repository. Only
keys, types and state values were kept.

- Every state returns all five keys. `number` is an int; `headRefOid` and `baseRefName`
  are strings.
- `state` is `MERGED`, `CLOSED` or `OPEN`.
- `mergeCommit` is `{"oid": "<sha>"}` for `MERGED`, and `null` for `CLOSED` and `OPEN`.
- A branch with no PR: exit 1, stderr `no pull requests found for branch "<branch>"`.
- For an open PR, gh also writes `hint:` lines to stderr (a suggestion to use
  `gh event listen`). A rule that reads stderr must search for its text, and must not
  take the first or last line as the message.
- Not checked offline, and on the owner's spike list: whether the host returns a PR body
  byte for byte (CRLF, trailing newline) after `gh pr edit --body-file`.
