# Pins-and-monitor run: feedback report

Run `run-20261204T082544Z-3d5169`, spec `docs/factory/2026-12-04-pins-and-monitor-spec.md`,
PR #146. The full step log is in `2026-12-04-pins-and-monitor-run-log.md`.

## Result

- 9 of 9 tasks proven and merged. 31 of 81 dispatches. One repair (T1).
- Integration passed at f0b29e5.
- A full `make ab-validate` on the merged head:
  `6 improved · 111 guards held · 300 landed · 0 unproven · 0 worse`, `AB_RESULT: PASS`.
  This is the first literal PASS on a run branch since the gate-plan row went WORSE.
- The spec survey prints `14 spec(s), 0 with findings, 0 line(s)` after commit e74ca27.
- The monitor ran after each of the 9 merges. It found no new WORSE or UNPROVEN row.
- The monitor did not find the D6 survey line. A survey on T5's head found it before the
  merge, and the run paused for the owner. The owner accepted the line, so it went into the
  monitor's baseline, and the after-T5 monitor printed "new survey lines: none".

## What went wrong

1. **Spec wording needed rulings in 4 of 9 tasks** (T1, T3, T4, T5). Each rule in the spec
   was written without a test against the real line or mode that motivated it. The first
   three rulings were made without Jev or the advisor. From T5 on, each ruling went
   through them first. The PR body lists all five departures with the cost to undo.
2. **A decision named code that the run would build** (D6). Once T5 added the Makefile
   targets, D6 failed the `[checked: ...]` rule, and the run paused for the owner.
3. **The verifier brief named only the declared features.** The evidence gate checks every
   feature that the touched paths map to. T5 needed a second verifier pass. T6 and T9
   named every feature in their briefs and passed first time.
4. **Recipes lacked steps**, so most verifiers built their own drives: no `--survey` step,
   no eval-proof step, no docs proof for a docs-only task, and a conflict between "do not
   run a full ab-validate" and the recipe's full run.
5. **One sequencing slip.** T5 merged about one minute before the after-T8 monitor
   reported. That monitor was clean.

## Next-run candidates

The benchmark harness comes first: the stop rule cannot be judged without it (see
"Benchmark status"). Its model-free parts (fixtures, scratch-project setup, the Jev judge
calls, the permutation test) can be built before the spend caps arrive.

Jev ranked the fix candidates in one Score call (0 = little effect, 2 = clear reduction in
first-run interventions or defects at modest effort).

| Rank | Candidate | Score | Confidence |
|---|---|---|---|
| 1 | Verifier brief lists every feature that the touched paths map to | 1.88 | 0.84 |
| 2 | Test each new output rule in a spec against its real line and mode before the grant | 1.83 | 0.73 |
| 3 | Planner flags a decision that names code the run will build (a `NOTE:`, not a `FAIL:`) | 1.70 | 0.56 |

Rank 3 is below the 0.6 confidence bar. It stays, because it caused the only owner pause
of this run.

Three small cleanups go into one task (Jev confidence was below 0.6 on each, so they are
not ranked):

- remove the hard-coded check count in `scripts/test_ab_only.py`;
- fix `references/unattended.md` line 103 and rename `test_skill_version_is_2_13_0`;
- make `ab_monitor.py` report a row whose mark changes under the same key.

Also: the leak-scan gate covers skill directories only, so `docs/` files are checked by
hand. Consider a `docs/` scan.

### For the owner, not a run task

- **Recipe patch** (recipes are owner edits): spec-hints gains `--survey`, PIN-RECIPE,
  prose and own-where drives, an eval-proof step and a docs-only proof; the ab-validate
  recipe handles concurrent worktrees, gets a row-level proof entry, and states when a full
  run is allowed; the `proven:` step conflicts with the no-edit verifier rule. Jev scored
  it 1.80 (confidence 0.70).
- **Ossie importer** (your request): import NVIDIA auto-ontology's certified terms into
  `docs/ontology.md` under `## Proposed`. It does not serve the first-run goal (Jev 0.67),
  so it is your option at the next grant ask, not a ranked fix.
- **PinForm**: promote it to `docs/ontology.md` `## Proposed` (Jev 0.39).

## Benchmark status

Three runs are done, and there is still no benchmark data. The A/B rows measure code
behaviour, not first-run outcomes, so they cannot satisfy the stop rule. No paid session
has run. The owner chose "Spike + pilot" but has not named the caps: up to 21 sessions
(1-3 spike, 18 pilot), each with a per-session `--max-budget-usd` and a total cap. The key
is not placed.
