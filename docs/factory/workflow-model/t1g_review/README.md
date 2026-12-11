# t1g review fixture

A fixed spec and plan envelope for the t1g bench task, so every review pass can run the
pre-grant steps on the same input.

- `spec.md`: the `--json` flag spec. It passes `spec_lint.py --unattended`. Its test
  `[cmd:]` hints are the direct rail `{python} -m unittest discover`, and R3 carries the
  audit command that the plan step requires. Every requirement names the fixture's one
  feature, `tally-output`.
- `envelope.json`: `spec_to_tasks.py spec.md --envelope <root>` output, built in a git copy
  of the whole `scripts/bench/tasks/t1g/fixture/` folder (hidden `.claude/` included) with
  `spec.md` at the root. On that copy, `forge.py gate-plan --time` prints
  `GATE_PLAN: PASS (1 findings)`, the one finding being the audit command's
  `{skill_dir}` WARN line.

To use it: copy the fixture folder with `cp -R fixture/. <dir>`, add `spec.md`, commit, and
place `envelope.json` under `.skill-contract/envelopes/`. It is a review aid, not a test,
and the gate does not run it. The security baseline (`--write-baseline`, R22) is not built
yet, so the audit command's `--baseline` file does not exist.
