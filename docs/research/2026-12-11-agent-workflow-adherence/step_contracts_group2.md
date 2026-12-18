# Step contracts, group 2 (Explore agent, 2026-12-11)

Shared: none of the 7 dispatches subagents; all need Python 3.10+; `contract_check.py` is byte-identical across adopters (`check-grant` 0 COVERED / 3 ASK|NONE / 2 INVALID / 1 usage; `check-envelope` ends `CONTRACT_RESULT: PASS|FAIL (C<n>)`). Exit 3 is ambiguous in ops-intake, growth-review and incident-watch (breach, failed probe, problem records or a held lock): the workflow must read the machine line, not the exit code. Their state under `.skill-contract/{intake,growth,incidents}/` is git-ignored, so a fresh clone or worktree lacks it.

| skill | disk-checkable done signal | unattended? | position | contract |
|---|---|---|---|---|
| ops-intake | `intake status` (`SYNC:` summary), `check-envelope` on `.skill-contract/intake/envelopes/<id>.json`; `pick` prints `NEXT: run spec-first-planning with <envelope>` | partly: pick only by human or a registered pick policy (`autopick`, `STOP: policy-unregistered`) | beginning; loop-closer at end via `sync` | provides intake-item/v1; consumes release-result, run-result, task-plan |
| growth-review | `REVIEW: ok= warn= breach= no_data= stale=`; plan.json/log.jsonl stable; re-run can differ by period | partly: after human `register` and `watch`; `auto` pipe into intake | standalone (growth stage), feeds ops-intake | none (intake-signals-jsonl) |
| incident-watch | `PROBE_RESULT: pass|fail ...`; `INCIDENT: opened <id> <path>`; records/<id>.json status open/closed | probing mechanical; rollback and close are owner-only (MUST NOT) | after release / watch | none; reads release-result |
| test-safety-net | none final (prose report with `Gate:` line); suite green + `git diff --stat` only tests; go/rust guard exits 0..5 | yes with `check-grant local_reversible` exit 0, else one confirmation | beginning/middle (after verifier-installer, before refactor) | consumes autonomy-grant |
| verifier-installer | none (prose); re-run `detect_stack.py` (missing empty), run the verify entrypoint | partly: local install under grant; pushing CI config asks (`ci-config`) | beginning | consumes autonomy-grant |
| crafting-self-prompting-loops | none (prose design); input envelope `CONTRACT_RESULT: PASS` | not stated; design is interactive | middle (consumes task-plan) | consumes task-plan, autonomy-grant |
| bug-autopsy | `POSTMORTEM_LINT: PASS (n/n checks)` on postmortem.md (re-checkable) | not stated; scope round may need answers | end / after incident close | none; reads incident record |
