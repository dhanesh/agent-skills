# t1g review fixture

A fixed spec and plan envelope for the t1g bench task, so every review pass can run lint,
plan and gate-plan on the same input.

- `spec.md`: a light spec for the `--json` flag. It passes `spec_lint.py` (light mode).
  Its test `[cmd:]` hints are the direct rail `{python} -m unittest discover`.
- `envelope.json`: `spec_to_tasks.py spec.md --envelope <root>` output, built in a git copy
  of `scripts/bench/tasks/t1g/fixture/` with `spec.md` at the root.

To use it: copy the fixture files and `spec.md` into a new git repo, commit, and place
`envelope.json` under `.skill-contract/envelopes/`. It is a review aid, not a test, and the
gate does not run it.
