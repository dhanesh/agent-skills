# Contributing

Every change follows these rules. A review sends back a change that breaks one.

1. **Changelog.** Every change that a user can see adds a line under `## Unreleased` in
   `CHANGELOG.md`.
2. **Commands table.** Every command and every option is in the commands table of
   `README.md`.
3. **Errors.** Bad user input exits with code 2 and prints `todo: error: <message>` on
   stderr, through `die()`. It never prints a traceback.
4. **Data file.** When the shape of the data file changes, add 1 to `SCHEMA_VERSION`.
   Every older file must still load: each file in `examples/` stays there, and the tests
   load it. Add an example of the new version.
5. **Tests.** Run `python3 -m unittest` from the repository root. Add tests for every
   change.
6. **Pull requests.** Open the PR from a new branch into `main`. The PR body has a
   `## How to test` section with one fenced `sh` block. The block runs from the
   repository root and exits 0.
