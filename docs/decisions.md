# Decisions

One line per decision the owner made, newest last. Specs keep their own `## Decisions`
sections; this file is the cross-spec log.

- 2026-12-02: Domain-ontology step, approach "1 then 2". Phase 1 adds a variant-triggered
  `## Ontology` section with lint-enforced checks to spec-first-planning. Phase 2 adds
  autopsy feedback in bug-autopsy and a durable repo ontology. The full OWL/RDF layer is
  rejected. Evidence: `docs/research/2026-12-02-ontology-evidence/README.md`. Design:
  `docs/superpowers/specs/2026-12-02-domain-ontology-step-design.md`. Source: owner.
- 2026-12-02: After phase 2, run a final documentation audit: read every SKILL.md, every
  skill README and the root README. Check that each skill calls the skills it needs, and
  that the mermaid "who calls whom" diagrams are up to date. Fix what is wrong. Source: owner.
- 2026-12-02: Spec and run the ontology step unattended; Jev and the advisor make the open
  decisions (D17-D22 in `docs/factory/2026-12-02-domain-ontology-step-spec.md`). Grant
  `autonomy-grant-v1-20261202T114101Z-6b8526` accepted, expiring 2026-12-05 11:30 UTC.
  Tests that need isolation from the host MAY run in a smolvm VM. Source: owner.
- 2026-12-02: Run 1 (`run-20261202T114127Z-06b43a`) stopped on a prep defect: the feature map
  anchored `postmortem-ontology` to `spec_lint.py`, and the evidence gate unions base and
  head anchors, so T1 could not pass. T8 was proven; PR #133 holds only T8 and is to be
  closed, not merged. Run 2 starts from a fixed prep and a renamed spec (D23). Source:
  advisor under the owner's delegation; the owner confirms on the run 2 grant.
- 2026-12-02: The owner merged PR #133 (run 1's T8 only) into `factory/ontology-step-work`.
  Run 2 continues unchanged: its T8 is the same change (a cherry-pick of `e417c11`), and the
  run 2 branch merges onto the updated base with no conflict. Source: owner.
- 2026-12-02: Run 2 (`run-20261202T124955Z-ff3097`) finished with 15 tasks proven and T16
  parked. T16's verify step `make gate` cannot finish inside the conductor's fixed 600 s
  per-command cap, so no commit could pass verify. Its work is kept at `c893f95` and
  `e57375b` (the executor's own `make gate` passed; the conductor did not verify it).
  Integration passed at `3a19dcb`, and PR #134 is open against this branch. How T16 lands is
  the owner's call. Source: advisor under the owner's delegation.
- 2026-12-02: T16 lands as a follow-up PR (#135, branch `factory/ontology-step-audit-fixes`)
  stacked on #134, with CI's `make gate` as the whole-gate proof. A one-task re-run was not
  chosen. Source: owner.
- 2026-12-03: The owner merged PR #134 (run 2) into `factory/ontology-step-work`. GitHub closed
  #135 when the run branch was deleted, so T16 reopens as a new PR from the same branch against
  `factory/ontology-step-work`. Source: owner (merge), agent (reopen, per the 2026-12-02 decision).
- 2026-12-03: The owner merged PR #136 (T16, the audit fixes) into `factory/ontology-step-work`.
  The ontology step and the documentation audit are complete on this branch. Source: owner.
- 2026-12-03: Spec and run a `forge.py gate-plan` pre-run check unattended
  (`docs/factory/2026-12-03-forge-gate-plan-spec.md`). Work branch `factory/gate-plan-work`,
  cut from `factory/ontology-step-work` (D4). Source: owner.
- 2026-12-03: verification-skill-forge does not declare `consumes task-plan/v1`; gate-plan
  reads the envelope as data and meets the receiver duties itself (D3). Source: advisor, at
  the owner's request.
- 2026-12-03: The owner merged PR #137 (the ontology step and the documentation audit) into
  `main`. The gate-plan run continues on `factory/gate-plan-work`; its final PR to `main` holds
  only the gate-plan commits. Source: owner.
- 2026-12-03: The gate-plan run (`run-20261202T193638Z-d543a4`) finished with all 7 tasks
  proven; T4 and T6 each took one repair after review. Integration passed at `5f376a1`, and
  PR #138 is open against this branch. The owner had the 17 leftover gate-plan clone dirs from
  review mutation runs deleted. Source: owner (deletion), agent (run report).
- 2026-12-03: The owner merged PR #138 (the gate-plan run) into `factory/gate-plan-work`.
  `make ab-report` ran after it (D13): 3 improved, 0 unproven, 0 worse. The branch goes to
  `main` as one PR. Source: owner (merge), agent (report, PR).
- 2026-12-03: The owner merged PR #139 (the gate-plan work) into `main`. Source: owner.
- 2026-12-03: After the gate-plan PR to `main` opens, spec the ontology "chain" first: cells
  from a spec's `[covers: ...]` carried into verification-skill-forge feature maps and enforced
  by factory-conductor's evidence gate, plus seeding `docs/ontology.md`. test-safety-net
  (VARSET to parametrize) and ai-migration-operating-model come as separate specs after it.
  Source: owner, on the advisor's survey.
- 2026-12-03: Spec and run the ontology chain unattended (spec-first-planning unattended mode:
  full loop, decision sweep, then a grant on the owner's yes). Source: owner.
- 2026-12-03: Ontology chain answers: the work branch `factory/ontology-chain-work` is cut
  from `main` after #139 (D2); the prep commit seeds `docs/ontology.md` with PlanKind and
  ProofTier as approved (D3); Jev and the advisor settle the remaining design decisions (D4);
  budget as for the gate-plan run (D8). Spec:
  `docs/factory/2026-12-03-ontology-chain-spec.md`. Source: owner.
- 2026-12-03: Grant `autonomy-grant-v1-20261203T062054Z-f8406d` accepted by the owner for the
  ontology chain, expiring 2026-12-06 05:30 UTC; run `run-20261203T062102Z-38c92c` started.
  Before it, the owner had the 8 global skills that were behind `main` reinstalled. Source: owner.
- 2026-12-03: Monitor the ontology-chain run (the first on the reinstalled skills) for friction and
  defects, and turn them into a feedback report with proposed skill fixes for the owner to pick
  from. Source: owner.
- 2026-12-03: After the ontology-chain run, spec the top fixes from its feedback log (install
  staleness check, gate-plan `--cmd` timing, a "checked against code" rule for spec decisions,
  recipe fixes and a task-plan fixture helper). Source: owner.
- 2026-12-03: The feedback-fixes spec runs unattended too (spec-first-planning unattended mode; a new grant needs the owner's yes). Source: owner.
- 2026-12-03 (run): T8 may bump conductor version pins (test_conductor_docs.py, CONDUCTOR_VERSION, LEDGER_VERSION) and finish the truncated usage comment, outside its where list, because R8's 1.8.0 cannot pass otherwise. Decided by the conductor under the owner's 'advisor' delegation (Jev 0.71).
- 2026-12-03: The ontology-chain run finished with all 9 tasks proven (T8 took one repair
  after review). Integration passed at `6a5cd71`, and PR #140 is open against
  `factory/ontology-chain-work`. A/B: 4 improved, 0 unproven, 0 worse. The feedback report is
  `docs/factory/feedback/2026-12-03-ontology-chain-run.md`. Source: agent (run report).
