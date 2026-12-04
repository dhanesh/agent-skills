# Spec: carry ontology cells from the spec to the evidence gate

## Problem

A spec's `## Ontology` section declares a completeness matrix (a VARSET: variants over
surfaces), and each requirement claims its cells with `[covers: <Name>.<variant> x <surface>]`.
spec_lint rule O3 fails a spec whose matrix has a cell that no requirement covers. That check
ends at planning time:

- `spec_to_tasks.py` writes the covered cells only into the text of the task's first verify
  step (" Covers: <cell>, ..."). The task-plan envelope has no field for them.
- A verify skill's feature map has no field for the cells a feature's recipe can drive, so
  nothing can say before a run that no feature can prove a cell.
- The evidence recorder writes no cell into `evidence.json`, so a verifier cannot say which
  cells it drove.
- factory-conductor's evidence gate accepts a task when each touched feature has a passing
  record. A task that covers `Backend.file x reopen` and `Backend.s3 x reopen` passes when the
  verifier drove only the file backend. "Proved on A, never tried on B" is the defect the
  ontology step was built to stop, and it is still open at proof time.

Two more gaps block the durable ontology. `docs/ontology.md` does not exist in this
repository, so bug-autopsy's `Missing:` proposals have nowhere to go and no spec can `USE` a
term. And `write_grant.py` runs `spec_lint --unattended` without `--ontology`, so an
unattended spec that imports a term is refused.

## Users

- The owner, who approves a plan and a grant and wants each covered cell proved, not only
  each feature.
- The planner agent in spec-first-planning, which writes the spec, the plan and the grant.
- A verifier agent, which drives a verify skill's recipe and records evidence.
- factory-conductor, which merges a task only when its evidence passes.

## Goals

- A task-plan task carries the cells its requirement covers, as data.
- A feature map can list the cells its recipe drives, and gate-plan reports a task cell
  that no declared feature lists.
- A verifier can record the cells it drove, and the evidence gate rejects a task whose cell
  no accepted record lists.
- An unattended spec can import terms from `docs/ontology.md`, and the file exists.

## Non-goals

- Checking feature-map cells against `docs/ontology.md` or a spec's VARSET (a later step).
- test-safety-net, ai-migration-operating-model and the other skills in the 2026-12-03
  survey: each is its own spec.
- A cell field for tasks from intake or idea plans that carry no `[covers: ...]` hint: a task
  with no cells behaves exactly as today.
- Passing `--ontology` from factory-pipeline's `pipeline.py`: it reaches the reentry-timer
  and pipeline-tick proofs, and is a follow-up.
- Writing `docs/ontology.md` from any tool: only the owner changes it.

## Constraints

- B1 [goal]: A task that covers a cell merges only when a passing evidence record for the
  task's head lists that cell.
- B2 [invariant]: A task with no `cells` field gets the same `init` result, gate-plan result
  and evidence verdict as before this change.
- B3 [goal]: Before a run, gate-plan reports a task cell that no feature the task declares
  lists in its map.
- B4 [goal]: An unattended spec that imports a term with `USE` gets a grant when its
  ontology file is passed.
- T1 [invariant]: No new dependency; stdlib-only Python, as the house style requires.
- T2 [invariant]: Every tool compares cells in one canonical form, `<Name>.<variant> x
  <surface>` with single spaces, which `ontology_grammar.parse_cell` defines.
- T3 [invariant]: The three byte-identical copies of `verify_evidence.py` stay identical.
- T4 [boundary]: Every verify command in this plan finishes in under 300 s on the base; `make gate-skill SKILL=factory-conductor` (461 s on 2026-12-03) is not a verify command.
- T5 [invariant]: `ontology_grammar.py` does not change, because bug-autopsy holds a byte-identical copy.
- S1 [invariant]: The evidence gate fails closed: a `cells` value that cannot be read from
  the pinned plan rejects the task, and it is never read from state.json.
- S2 [invariant]: Only the owner changes `docs/ontology.md`; no task in the run edits it.
- O1 [goal]: The forge, conductor and planner docs describe the cells field, and each new
  BCP 14 keyword sentence has a register row.
- U1 [invariant]: Each new finding, refusal and reject reason names the task, the cell and
  what to do next.

## Required truths

- RT1 [SPECIFICATION_READY]: The compiler emits a task's covered cells as a `cells` list in canonical form, and a task with no cover hint has no `cells` key. (parent: OUTCOME; maps_to: B2, T1, T2; reqs: R1; confidence: 0.9; check: {python} spec-first-planning/assets/test_spec_cells.py)
- RT2 [SPECIFICATION_READY]: The recorder writes the cells a verifier names into evidence.json and refuses a malformed cell. (parent: OUTCOME; maps_to: B1, T2, T3, U1; reqs: R4; confidence: 0.85; check: {python} verification-skill-forge/assets/test_record_cells.py)
- RT3 [SPECIFICATION_READY]: The conductor refuses a malformed `cells` at init and rejects a task whose cell no accepted record lists, while an uncelled task's verdict is unchanged. (parent: OUTCOME; maps_to: B1, B2, S1, U1; reqs: R6; confidence: 0.8; check: {python} factory-conductor/assets/test_conductor_cells.py)
- RT4 [SPECIFICATION_READY]: A feature map can list cells, forge's lint checks their form, and gate-plan fails a task cell that no declared feature lists. (parent: OUTCOME; maps_to: B2, B3, T2, U1; reqs: R3, R5; confidence: 0.85; check: {python} verification-skill-forge/assets/test_gate_plan_cells.py)
- RT5 [SPECIFICATION_READY]: write_grant passes an ontology file to the lint, so a spec with a USE bullet gets a grant. (parent: OUTCOME; maps_to: B4, S2; reqs: R2; confidence: 0.85; check: {python} spec-first-planning/assets/test_write_grant_ontology.py)
- RT6 [SPECIFICATION_READY]: The docs describe the cells field in each skill, and the new guardrails have A/B rows that move. (parent: OUTCOME; maps_to: O1, T4, T5; reqs: R7, R8, R9; confidence: 0.75; check: {python} scripts/ab-validate.py --self-test)

## Tensions

- TN1 [trade_off]: The cell grammar would then be parsed in four skills that install apart, so copies can drift; vendoring the whole grammar module into each adds files to every generated verify skill. (between: T2, T3; status: resolved; strategy: Transform; decision: D15)
- TN2 [hidden_dependency]: `conductor.py` is anchored by three features and `write_grant.py` by two, so the tasks that edit them must prove every one. (between: B1, T4; status: resolved; strategy: Accept; decision: D16)
- TN3 [resource_tension]: Several tasks edit the BCP 14 register and `scripts/ab-validate.py`; parallel edits conflict at merge. (between: O1, T4; status: resolved; strategy: Partition)
- TN4 [trade_off]: Phase 1 of the ontology step kept the task-plan schema unchanged; carrying cells as data needs a new optional field. (between: B1, B2; status: resolved; strategy: Accept; decision: D6)

## Solution options

- OPT-A: An optional `cells` task field, a `cells:` feature-map field, a `record --cell` flag, a gate-plan cell check and a conductor reject reason `cell-unproven`, each a small addition that a task with no cells never reaches. (complexity: Medium; reversibility: TWO_WAY; satisfies: RT1, RT2, RT3, RT4, RT5, RT6)
- OPT-B: Keep cells in the verify text and have the reviewer check them by reading. (complexity: Low; reversibility: TWO_WAY; satisfies: RT5)
- OPT-C: A separate cell-proof record kind beside evidence.json. (complexity: High; reversibility: TWO_WAY; satisfies: RT1, RT2, RT3, RT4, RT5, RT6)

Recommended: OPT-A. It is the lowest-complexity option that satisfies every required truth; OPT-B leaves B1 to a reviewer's reading, and OPT-C adds a record kind the conductor would have to check, hash and re-run.

## Iterations

- I1: Drafted from the 2026-12-03 survey (advisor) and the owner's order; read conductor.py's evidence_verdict and plan_tier_problems, the recorder's cmd_record, the task-plan schema and the durable-ontology rules; confirmed that write_grant.py lints without --ontology and that contract_check does not reject an extra task key.
- I2: Applied the advisor's review: cell-unproven goes to a new verifier, not a repair (D14), and an unreadable cells value parks; parity tests with hard cases instead of vendoring (D15, T5); the VARSET gained brief and NA finish lines; the spec-hints edit moved to prep; R2 runs the planner's gate; the conductor's 461 s gate-skill left the criteria for its targeted suites (T4); owner answers filled D2, D3, D4 and D8.

## Verification

Verify skill: .claude/skills/verify-agent-skills

## Decisions

- D1: Scope? -> Carry `[covers: ...]` cells from the spec through the plan, the feature map, the evidence record and the conductor's evidence gate; let write_grant pass an ontology file; seed `docs/ontology.md`; spec it and run it unattended (source: owner, 2026-12-03: "spec the chain first", "do it unattended")
- D2: Base branch? -> `factory/ontology-chain-work`, cut from `main` after PR #139 merged, so the gate-plan code is present (source: owner, 2026-12-03: "Wait for #139")
- D3: Seed of `docs/ontology.md`? -> The prep commit writes it with TERM PlanKind, VARSET PlanKind (plain, intake, idea over static, timed) and TERM ProofTier, exactly as the owner approved, and an empty `## Proposed` section; no task in the run edits it (source: owner, 2026-12-03)
- D4: Who settles the remaining design decisions? -> Jev first where the question has a Jev shape; the advisor when Jev's confidence is below 0.6 or when Jev's pick conflicts with a house constraint; the owner can overrule any of them on the grant summary (source: owner, 2026-12-03)
- D5: May the work add a dependency? -> No. Stdlib-only Python and git (source: CLAUDE.md house style; owner decision sweep, 2026-11-04)
- D6: May it change a public interface, schema or data format? -> Only by addition: an optional `cells` key in the task-plan schema, an optional `cells:` feature-map field, an optional `cells` key in evidence.json, a `record --cell` flag, a `write_grant.py --ontology` flag and a conductor reject reason; a plan, map or record without them behaves as before (source: proposed; owner confirms on the grant summary)
- D7: May it add a service or scheduled job? -> No (source: owner decision sweep, 2026-11-04)
- D8: Expiry and budget? -> 3 days; max_parallel 2; max_repairs_per_task 2; max_dispatches derived by the conductor; wall clock 1440 minutes (source: owner, 2026-12-03: "Same as last")
- D9: Enforce a token cap? -> No. Tokens are recorded; the dispatch cap is the cost bound (source: owner answer for run 5, 2026-11-07, proposed again)
- D10: Re-entry if the session dies? -> Yes, headless claude by absolute path, every 10 minutes, stall 30, at most 5 re-entries, no permission-bypass flag (source: owner answer for run 2, 2026-12-02, proposed again)
- D11: May the run consult a System One model? -> Yes, Jev, for naming, classification and test-case selection, with requirement text, file names and commands only (source: owner, 2026-12-02: "use advisor and jev for decisioning")
- D12: Which branches does the grant cover? -> factory/* (source: owner decision sweep, 2026-11-04)
- D13: How are the A/B rows proven? -> The rows are added in the run and checked by `ab-validate.py --self-test`; the `ab-validate` verifier drives the full `make ab-validate`; `make ab-report` runs attended after the run (source: advisor, 2026-12-03, as for the gate-plan run) [checked: git grep -n -w -F -e ab-validate -- .github/workflows/skill-gates.yml]
- D14: Which route does `cell-unproven` take? -> A new verifier on the same head, as the other non-repair reasons do: cell evidence lives outside the repository, so a repair would force an empty commit. A verifier that cannot drive a listed cell records `fail` with the cell named in `--observed`, which takes the existing `evidence-failed` repair route; redispatch is bounded by the dispatch budget (source: advisor, 2026-12-03, after Jev chose repair at confidence 0.24) [checked: git grep -n -w -F -e cell-unproven -e evidence-failed -- factory-conductor/assets/conductor.py]
- D15: How do four skills agree on the cell form? -> Each compares cells after `" ".join(cell.split())`, and a parity test in each skill runs its cell check and `ontology_grammar.parse_cell` on one fixture list (tabs, a variant with a dot or a space, a surface holding ` x `, a bad name) when spec-first-planning is in the repository, skipping with a reason when it is not; no module is vendored, because the recorder is copied into every generated verify skill (source: advisor, 2026-12-03; Jev chose vendoring at confidence 0.64, so the owner may overrule on the grant summary) [checked: git grep -n -w -F -e parse_cell -- .claude/skills/verify-agent-skills/scripts/verify_evidence.py]
- D16: Which features prove which tasks? -> The features that the repository's `forge.py gate-plan` derives from each task's `where`, declared in full; the recipes gain staged steps in the prep commit, and no task edits a feature file (source: advisor, 2026-12-03)

## Ontology

- TERM TaskShape: whether a task-plan task carries a `cells` list (identity: n/a; values: celled | uncelled; standard: none)
- VARSET TaskShape: celled, uncelled over compile, init, gate-plan, brief, evidence-gate, finish
- NA TaskShape.celled x finish: finish re-runs verify commands and clause proofs, not evidence records, so a cell adds nothing it checks
- NA TaskShape.uncelled x finish: finish does not change in this work
- INV1: A task with no `cells` key gets the same result on every surface as before this change (terms: TaskShape; kind: completeness; reqs: R1, R5, R6)

## Requirements

- R1: `spec_to_tasks.py` must add a `cells` list to each task whose requirement has a `[covers: ...]` hint, in canonical form (`<Name>.<variant> x <surface>`, single spaces), in hint order with duplicates removed, must keep the " Covers: ..." verify text, must add no `cells` key to a task with no hint, the task-plan schema must define `cells` as an optional list of strings, `references/spec-format.md` must replace "the task-plan/v1 schema does not change" with the field's description, and SKILL.md and `SKILL_VERSION` must carry 2.11.0 with every version pin and the README history updated. [where: spec-first-planning/assets/spec_to_tasks.py, spec-first-planning/assets/schemas/task-plan.v1.json, spec-first-planning/references/spec-format.md, spec-first-planning/SKILL.md, spec-first-planning/README.md, spec-first-planning/assets/test_spec_cells.py, spec-first-planning/assets/test_spec_to_tasks.py, spec-first-planning/assets/test_spec_ontology_docs.py, spec-first-planning/assets/test_gate_plan_call.py] [covers: TaskShape.celled x compile, TaskShape.uncelled x compile] [feature: spec-hints] [proof: an agent compiles a scratch spec whose R1 covers two cells and R2 covers none, and sees a cells list of two canonical cells on T1, no cells key on T2, and the Covers text still in T1's verify step] [parallel-safe]
- R2: `write_grant.py` must accept `--ontology <file>` and pass it to every `spec_lint` call it makes, so that a spec with a `USE` bullet that resolves in the file gets a grant and the same spec without the flag is refused with a message that names `--ontology`, and spec-first-planning's unattended docs must name the flag. [where: spec-first-planning/assets/write_grant.py, spec-first-planning/assets/test_write_grant_ontology.py, spec-first-planning/references/unattended.md] [feature: grant-check, pipeline-tick] [proof: an agent writes a grant for a scratch spec that imports a term with USE, sees REFUSED naming --ontology without the flag and GRANT with it] [after: R1]
- R3: verification-skill-forge's feature-map format must accept an optional `- cells: <cell>, ...` line, `forge.py lint` must FAIL a cells entry that is not a canonical cell or that repeats, naming the feature file and the entry, and a parity test must run forge's cell check and `ontology_grammar.parse_cell` on one fixture list when spec-first-planning is in the repository and skip with a reason when it is not. [where: verification-skill-forge/assets/forge.py, verification-skill-forge/references/feature-map.md, verification-skill-forge/assets/test_forge_cells.py] [feature: forge-feature-map] [proof: an agent lints a scratch verify skill whose feature lists a malformed cell and sees a FAIL naming the file and the entry, then fixes it and sees the lint pass] [parallel-safe]
- R4: `verify_evidence.py record` must accept a repeatable `--cell <cell>`, must write the canonical cells as a `cells` list in evidence.json only when one is given, must refuse a malformed or repeated cell with exit 2 and a message that names it, must refuse `--cell` with `--tier`, and the three copies of `verify_evidence.py` must stay byte-identical. [where: verification-skill-forge/assets/verify_evidence.py, .claude/skills/verify-agent-skills/scripts/verify_evidence.py, verification-skill-forge/eval/fixtures/notes-app/.claude/skills/verify-notes/scripts/verify_evidence.py, verification-skill-forge/assets/test_record_cells.py] [feature: evidence-recorder] [proof: an agent records evidence with two --cell flags in a scratch repo and sees both cells in evidence.json, then sees exit 2 for a malformed cell, and sees the three copies hash the same] [parallel-safe]
- R5: `forge.py gate-plan` must print `FAIL: <task> covers <cell>, but no feature it declares lists that cell; add the cell to the feature's cells or declare the feature that drives it` for each task cell that no declared feature's map lists, and must give a task with no `cells` key the same findings as before. [where: verification-skill-forge/assets/gate_plan.py, verification-skill-forge/assets/test_gate_plan_cells.py] [covers: TaskShape.celled x gate-plan, TaskShape.uncelled x gate-plan] [feature: gate-plan] [proof: an agent runs gate-plan on a scratch plan whose task covers a cell that its declared feature does not list and sees the FAIL line, then adds the cell to the feature's map and sees GATE_PLAN: PASS] [after: R1, R3]
- R6: `conductor.py init` must refuse a plan whose task `cells` is not a non-empty list of distinct canonical cells, or that carries `cells` with no `verification` block, with one `FAIL: task <id> cells: <why>` line each and exit 2; the evidence gate must, after every other check, reject a task whose cell is not listed in the `cells` of the accepted passing record of one of its touched features, with `EVIDENCE: <task> reject cell-unproven <cell>` and exit 3, routed to a new verifier on the same head without a repair; it must read `cells` only from the pinned plan and park a task whose pinned `cells` cannot be read with `EVIDENCE: <task> reject cells-unreadable`, checked before `cell-unproven`; the verifier brief must list the task's cells, tell the verifier to pass each one it drove with `--cell`, and tell it to record `fail` naming a cell it cannot drive; and a task with no `cells` key must get the same init result, brief and verdict as before. [where: factory-conductor/assets/conductor.py, factory-conductor/assets/test_conductor_cells.py] [covers: TaskShape.celled x init, TaskShape.uncelled x init, TaskShape.celled x brief, TaskShape.uncelled x brief, TaskShape.celled x evidence-gate, TaskShape.uncelled x evidence-gate] [feature: conductor-evidence-gate, conductor-review-brief, reentry-timer] [proof: an agent runs a scratch conductor run whose task covers two cells, records evidence that lists one, and sees EVIDENCE reject cell-unproven naming the other; records both and sees EVIDENCE pass; and sees init refuse a malformed cells list] [after: R1, R4]
- R7: verification-skill-forge SKILL.md, README.md, `references/feature-map.md` and `references/generated-skill.md` must describe the `cells:` field, `record --cell`, the gate-plan cell check, that a verifier passes each cell it drove, and that a record's cells are the verifier's claim, as `--observed` is, SKILL.md must carry 1.3.0, and every new BCP 14 keyword sentence must have a register row. [where: verification-skill-forge/SKILL.md, verification-skill-forge/README.md, verification-skill-forge/references/feature-map.md, verification-skill-forge/references/generated-skill.md, verification-skill-forge/references/gate-plan.md, verification-skill-forge/assets/test_cells_docs.py, docs/rfc2119/2026-09-19-classification.md] [feature: forge-feature-map, gate-plan] [proof: an agent reads the forge docs, sees the cells field, record --cell and the gate-plan cell finding, sees version 1.3.0, and runs make bcp14 and sees PASS] [after: R3, R4, R5]
- R8: factory-conductor SKILL.md, README.md and `references/run-protocol.md` must describe the `cells` field, the init refusal, the `cell-unproven` and `cells-unreadable` reject reasons and their routes (a new verifier, bounded by the dispatch budget; park), the verifier brief's cell list, and that a record's cells are the verifier's claim, SKILL.md must carry 1.8.0, and every new BCP 14 keyword sentence must have a register row. [where: factory-conductor/SKILL.md, factory-conductor/README.md, factory-conductor/references/run-protocol.md, factory-conductor/assets/test_cells_docs.py, docs/rfc2119/2026-09-19-classification.md] [feature: conductor-review-brief, reentry-timer] [proof: an agent reads the conductor docs, sees cell-unproven and its route, sees version 1.8.0, and runs make bcp14 and sees PASS] [after: R6, R7]
- R9: `scripts/ab-validate.py` must add a `SINCE_ONTOLOGY_CHAIN` constant and rows for: the compiler emitting a `cells` list (no key on the baseline), gate-plan failing a cell that no declared feature lists (PASS on the baseline), the evidence gate rejecting a task whose record lacks a covered cell (pass on the baseline), and write_grant granting a USE spec with `--ontology` (refused on the baseline), each labelled with the skill's directory name. [where: scripts/ab-validate.py, scripts/test_ab_ontology_chain_rows.py] [feature: ab-validate] [proof: an agent runs make ab-validate and sees four IMPROVED rows from this change, 0 UNPROVEN, 0 WORSE and AB_RESULT: PASS] [after: R2, R5, R6]

## Acceptance criteria

- R1: A covered requirement's task carries a canonical cells list in hint order without duplicates; an uncovered task has no cells key; the Covers text stays; the schema defines cells; spec-format no longer says the schema does not change; SKILL.md and SKILL_VERSION say 2.11.0. [cmd: {python} spec-first-planning/assets/test_spec_cells.py]
- R1: The compiler and version tests pass. [cmd: {python} spec-first-planning/assets/test_spec_to_tasks.py]
- R1: The whole skill passes its gate. [cmd: make gate-skill SKILL=spec-first-planning]
- R2: A USE spec is refused without --ontology, with a message naming the flag, and granted with it. [cmd: {python} spec-first-planning/assets/test_write_grant_ontology.py]
- R2: The whole skill passes its gate. [cmd: make gate-skill SKILL=spec-first-planning]
- R3: A malformed or repeated cell in a feature map fails forge lint, naming the file and the entry; a canonical cell passes; the parity test agrees with parse_cell or skips with a reason. [cmd: {python} verification-skill-forge/assets/test_forge_cells.py]
- R4: Two --cell flags land in evidence.json in canonical form; a malformed cell, a repeated cell and --cell with --tier exit 2; no --cell writes no cells key; the three copies are identical. [cmd: {python} verification-skill-forge/assets/test_record_cells.py]
- R5: An unlisted task cell gives the FAIL line; listing it passes; an uncelled task gives the same findings as before. [cmd: {python} verification-skill-forge/assets/test_gate_plan_cells.py]
- R5: The whole skill passes its gate. [cmd: make gate-skill SKILL=verification-skill-forge]
- R6: init refuses each malformed cells case; a record missing a covered cell gives reject cell-unproven and dispatches a new verifier without a repair; a record listing every cell passes; an unreadable pinned cells value parks the task as cells-unreadable; the brief lists the cells and the fail instruction; an uncelled task's init, brief and verdict are unchanged. [cmd: {python} factory-conductor/assets/test_conductor_cells.py]
- R6: The existing evidence-gate suite still passes. [cmd: {python} factory-conductor/assets/test_conductor_evidence.py]
- R6: The existing init and tier suites still pass. [cmd: {python} factory-conductor/assets/test_conductor_plan_tiers.py]
- R6: The tier gate suite still passes. [cmd: {python} factory-conductor/assets/test_conductor_tiers.py]
- R6: The brief suite still passes. [cmd: {python} factory-conductor/assets/test_conductor_review_brief.py]
- R6: The state and re-entry suites still pass. [cmd: {python} factory-conductor/assets/test_conductor_reentry.py]
- R7: The forge docs name the cells field, record --cell and the gate-plan cell finding; SKILL.md says 1.3.0. [cmd: {python} verification-skill-forge/assets/test_cells_docs.py]
- R7: The BCP 14 register check passes. [cmd: make bcp14]
- R8: The conductor docs name the cells field, cell-unproven and cells-unreadable with their routes, and the brief's cell list; SKILL.md says 1.8.0. [cmd: {python} factory-conductor/assets/test_cells_docs.py]
- R8: The conductor docs suite still passes. [cmd: {python} factory-conductor/assets/test_conductor_docs.py]
- R8: The BCP 14 register check passes. [cmd: make bcp14]
- R9: `SINCE_ONTOLOGY_CHAIN` and the four rows exist, and each row's probe gives the head value on the head tree. [cmd: {python} scripts/test_ab_ontology_chain_rows.py]
- R9: The A/B self-test passes with the new rows. [cmd: {python} scripts/ab-validate.py --self-test]

## Open questions
