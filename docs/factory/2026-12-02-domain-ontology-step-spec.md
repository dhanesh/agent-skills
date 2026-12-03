# Spec: Domain-ontology step in planning and autopsy, then a documentation audit (run 2)

## Problem

Logic bugs in five past projects (graph_d, phronesis, ubilink, albauth, mockstar) came
from words that two parties read differently, from rules that a spec stated but nothing
enforced, and from variants that one surface did not handle. These bugs appeared when a
concept got a second variant. Today `spec-first-planning` has no place for term
definitions, variant sets or invariants tied to checks, and `bug-autopsy` cannot say
which rule broke or which rule was missing. Evidence:
`docs/research/2026-12-02-ontology-evidence/README.md`. Design:
`docs/superpowers/specs/2026-12-02-domain-ontology-step-design.md`.

The owner also asked for a final audit: every SKILL.md, every skill README and the root
README, to check that each skill calls the skills it needs and that the mermaid call
graphs are up to date.

## Users

- The owner, who plans work with spec-first-planning and runs it through the factory.
- The planner agent that writes specs, interactive or in a factory-pipeline tick.
- An agent that runs bug-autopsy after an incident.
- Readers of the skill READMEs and the root README.

## Goals

- A spec can declare terms, variant sets, invariants and standard bindings, and the lint
  fails each gap that a machine can see.
- A post-mortem names the rule that broke, proposes the missing rule, or says why no rule
  applies.
- The skill docs and call graphs match what the skills do.

## Non-goals

- OWL reasoning (transitive, inverse, `sameAs`), RDF, SHACL or SPARQL libraries.
- Checks that free text uses a term in its defined sense.
- Generated validators or property tests.
- Domain classes in world-model-ledger, and term mining from ops-intake.
- The manual model eval of the planner prompt (5 requests, 2 arms, 3 runs, 2 tiers). A
  machine cannot prove it inside a run. It runs after the run (D20), and the PR body says
  that it is outstanding.

## Constraints

- B1 [invariant]: A spec or post-mortem that has no ontology section MUST still pass the lint, with a WARN line only.
- B2 [goal]: The five historical gaps, declared as fixtures, are caught by the lint at spec time.
- B3 [invariant]: Only the owner changes a durable `docs/ontology.md`; no tool in this run writes to it.
- T1 [invariant]: No new dependency; stdlib-only Python.
- T2 [invariant]: The task-plan envelope schema does not change.
- T3 [invariant]: The grammar parser in bug-autopsy is byte-identical to the one in spec-first-planning.
- T4 [invariant]: `make gate` passes at the end of the run.
- T5 [boundary]: Each changed skill gets a version bump: spec-first-planning 2.9.0, bug-autopsy 1.2.0, factory-pipeline 0.2.0.
- O1 [invariant]: Every new BCP 14 keyword sentence has a row in the register.
- O2 [goal]: Each changed skill has an A/B row that moves, and the run writes an A/B report.
- U1 [goal]: The skill docs and call graphs match the real calls after the audit.

## Required truths

- RT1 [SPECIFICATION_READY]: The ontology grammar parses and the lint rules O1 to O5 fail each gap and pass a complete section. (parent: OUTCOME; maps_to: B1, B2, T1, T2; reqs: R1, R2, R3, R4, R5, R7; confidence: 0.85; check: {python} spec-first-planning/assets/test_spec_ontology.py)
- RT2 [SPECIFICATION_READY]: The planner is told to write the section, both interactively and in the factory. (parent: RT1; maps_to: B2, T5, O1; reqs: R6, R8; confidence: 0.8; check: {python} spec-first-planning/assets/test_spec_ontology_docs.py)
- RT3 [SPECIFICATION_READY]: A post-mortem carries one ontology verdict, and proposals are listed but never written to the ontology. (parent: OUTCOME; maps_to: B1, B3, T3, T5; reqs: R9, R10, R11; confidence: 0.8; check: {python} bug-autopsy/assets/test_postmortem_ontology.py)
- RT4 [SPECIFICATION_READY]: A spec can import from a durable ontology file, and O3 applies to the imported subset only. (parent: RT1; maps_to: B3; reqs: R12; confidence: 0.75; check: {python} spec-first-planning/assets/test_spec_ontology_import.py)
- RT5 [SPECIFICATION_READY]: The change is measured, and the call graph shows the new edge. (parent: OUTCOME; maps_to: O2, U1; reqs: R13, R14; confidence: 0.8; check: make ab-validate)
- RT6 [SPECIFICATION_READY]: Every skill has an audit verdict, every non-ok verdict is fixed, and the gate passes. (parent: OUTCOME; maps_to: U1, T4; reqs: R15, R16; confidence: 0.7; check: {python} scripts/test_skill_audit.py)

## Tensions

- TN1 [trade_off]: Requiring the section under `--unattended` would enforce the step, but would break every existing factory run and fixture. (between: B1, B2; status: resolved; strategy: Partition; decision: D17)
- TN2 [hidden_dependency]: Phase 2 builds on the phase 1 grammar before the model eval measures the planner prompt. (between: B2, O2; status: accepted; strategy: Accept; decision: D19)
- TN3 [trade_off]: A proposals list inside `docs/ontology.md` is convenient, but it lets a tool write to the durable file. (between: B3, B2; status: resolved; strategy: Transform; decision: D18)
- TN4 [resource_tension]: Several tasks edit `spec_lint.py`, `scripts/ab-validate.py`, the BCP 14 register and `docs/skill-graph/graph.json`. Parallel edits conflict at merge. (between: T4, O2; status: resolved; strategy: Partition)

## Solution options

- OPT-A: Ontology section with grammar and lint in spec-first-planning, vendored grammar in bug-autopsy, proposals listed by a read-only tool, then the audit. (complexity: Medium; reversibility: TWO_WAY; satisfies: RT1, RT2, RT3, RT4, RT5, RT6)
- OPT-B: Full ontology layer with OWL-style reasoning through uv-run RDF libraries. (complexity: High; reversibility: REVERSIBLE_WITH_COST; satisfies: RT1, RT3, RT4)
- OPT-C: Free-text glossary section with no lint. (complexity: Low; reversibility: TWO_WAY; satisfies: RT2)

Recommended: OPT-A — it is the only option that satisfies every required truth; OPT-B breaks T1 and has no evidence of need, and OPT-C leaves the rules unenforced, which is the failure the evidence shows.

## Iterations

- I1: Drafted from the approved design; the builder check settled the warning-only rule, the import subset, the read-only proposals, the autopsy categories and the A/B fixture honesty; sequencing decided by the advisor (D19).
- I2: Loosened the order: R8 runs in parallel, R9 needs only the lint rules, and the tasks that share spec_lint.py, the grammar or the register stay serial.
- I3: Run 1 stopped: the prep feature map anchored postmortem-ontology to spec_lint.py, and the evidence gate unions base and head anchors, so T1 could not pass. Fixed the anchor, staged both recipes by requirement, declared every touched feature, widened R1's where, and renamed the spec for run 2 (D23).

## Verification

Verify skill: .claude/skills/verify-agent-skills

## Decisions

- D1: Approach? -> "1 then 2": the ontology section in spec-first-planning, then autopsy feedback and a durable ontology; the full OWL/RDF layer is rejected (source: owner, 2026-12-02)
- D2: Final documentation audit? -> Yes, after phase 2: every SKILL.md, every skill README and the root README; check skill calls and mermaid diagrams; fix what is wrong (source: owner, 2026-12-02)
- D7: May the work add a dependency? -> No. Stdlib-only Python and POSIX shell (source: CLAUDE.md house style; owner decision sweep, 2026-11-04)
- D8: May it change a public interface, schema or data format? -> Only by addition: a new spec section, a new hint, a new post-mortem section and a new `--ontology` option; the task-plan envelope schema does not change (source: design, approved by owner delegation 2026-12-02)
- D9: May it add a service or scheduled job? -> No (source: owner decision sweep, 2026-11-04)
- D10: Expiry and budget? -> 3 days; max_parallel 2; max_repairs_per_task 2; max_dispatches derived by the conductor; wall clock 1440 minutes (source: owner answer for run 5, 2026-11-07, proposed again; owner confirms on the grant summary)
- D11: Enforce a token cap? -> No. Tokens are recorded; the dispatch cap is the cost bound (source: owner answer for run 5, 2026-11-07, proposed again)
- D12: Re-entry if the session dies? -> Yes, headless claude by absolute path, every 10 minutes, stall 30, at most 5 re-entries, no permission-bypass flag (source: owner answer for run 5, 2026-11-07, proposed again)
- D13: May the run consult a System One model? -> Yes, Jev, for naming, classification and test-case selection, with requirement text, file names and commands only (source: owner, 2026-12-02: "use advisor and jev for decisioning")
- D14: Which branches does the grant cover? -> factory/* (source: owner decision sweep, 2026-11-04)
- D16: Who owns `.factory/check-commands.txt`? -> The owner. A run task may read it but MUST NOT edit it (source: owner answer, 2026-11-04)
- D17: When is a missing ontology section a failure? -> Never. A missing section prints a WARN line in every mode, in spec_lint and postmortem_lint; a section that exists but breaks a rule fails in every mode; the planner prompt carries the trigger (source: builder check, settled by the designer under the owner's delegation, 2026-12-02)
- D18: Where do autopsy proposals go? -> They stay in the post-mortem; `ontology_proposals.py` lists them and writes nothing; only the owner copies a proposal into `docs/ontology.md` (source: builder check, settled by the designer under the owner's delegation, 2026-12-02) [checked: git grep -n -w -F -e ontology_proposals.py -- bug-autopsy/assets/ontology_proposals.py]
- D19: Does phase 2 wait for the model eval? -> No. One run: phase 1, then phase 2, then the audit. The model eval measures the planner prompt, while phase 2 depends on the grammar and lint, which in-run A/B rows prove; merge stays the owner's (source: advisor, after Jev gave no verdict at confidence 0.28, under the owner's delegation, 2026-12-02)
- D20: When does the manual model eval run? -> After the run, on the run branch, as a documented protocol in `docs/spec-first-planning/`; it is not a merge blocker for this run's PR, and the PR body says it is outstanding (source: advisor under the owner's delegation, 2026-12-02)
- D21: Which A/B fixtures? -> One per project gap, each declared with its variants: graph_d per-node order (O3), phronesis principal kinds over surfaces (O3), ubilink capability over adapter (O3), albauth with both proxy kinds declared and one cell missing (O3), mockstar delivery identity with an INV that has no `reqs:` (O4); the undeclared-variant case is left to the model eval (source: builder check, settled by the designer, 2026-12-02)
- D22: Audit verdict values? -> Exactly one of `ok`, `missing-call`, `phantom-call`, `diagram-drift`, `readme-drift` per skill directory in the findings table; after the fix task every row reads `ok` or `fixed` (source: advisor, 2026-12-02) [checked: git grep -n -w -F -e missing-call -e phantom-call -e diagram-drift -e readme-drift -- scripts/test_skill_audit.py]

- D23: How to recover from the run 1 prep defect? -> End run 1 by protocol (PR #133 holds only T8 and is closed, not merged), fix the prep, and start run 2 from a renamed spec; run 2's T1 and T8 executors start from the kept commits 79cd52f and e417c11 and go through verify, review and evidence again (source: advisor under the owner's delegation, 2026-12-02; owner confirms on the new grant)

## Requirements

- R1: `spec_lint.py` must parse a `## Ontology` section of `- none` or TERM, VARSET, NA, INV and STD bullets through a new `spec-first-planning/assets/ontology_grammar.py`, must fail a malformed bullet, an INV id gap or a repeated name (rule O1), and must print a WARN line, not a failure, for a spec with no `## Ontology` section in every mode. [where: spec-first-planning/assets/ontology_grammar.py, spec-first-planning/assets/spec_lint.py, spec-first-planning/assets/test_spec_ontology.py, factory-pipeline/assets/pipeline_testkit.py, spec-first-planning/assets/test_intake_request.py, spec-first-planning/assets/test_idea_request.py] [feature: spec-hints] [proof: an agent lints a spec with a malformed TERM bullet and sees an O1 FAIL, lints the same spec with `- none` and sees LINT_RESULT: PASS, and lints a spec with no Ontology section under --unattended and sees a WARN line and PASS] [parallel-safe]
- R2: `spec_lint.py` must fail every name in `terms:`, VARSET, STD, NA or a `[covers: ...]` hint that is not a TERM, and every variant or surface in a hint or NA line that is not in its VARSET (rule O2). [where: spec-first-planning/assets/spec_lint.py, spec-first-planning/assets/ontology_grammar.py, spec-first-planning/assets/test_spec_ontology.py] [feature: spec-hints] [proof: an agent lints a spec whose `[covers: ...]` names an undefined term and sees an O2 FAIL naming that term] [after: R1]
- R3: `spec_lint.py` must fail every VARSET cell that no `[covers: ...]` hint covers and no NA line marks, and every cell that is both covered and marked NA (rule O3). [where: spec-first-planning/assets/spec_lint.py, spec-first-planning/assets/test_spec_ontology.py] [feature: spec-hints] [proof: an agent lints a two-variant, two-surface spec with one uncovered cell and sees an O3 FAIL naming the cell, then adds an NA line for it and sees PASS] [after: R2]
- R4: `spec_lint.py` must fail an INV whose `reqs:` is empty or names an unknown requirement (rule O4), and a TERM whose `values:` holds fewer than two distinct values (rule O5). [where: spec-first-planning/assets/spec_lint.py, spec-first-planning/assets/test_spec_ontology.py] [feature: spec-hints] [proof: an agent lints a spec with an INV that has no reqs and a TERM with one value and sees an O4 FAIL and an O5 FAIL] [after: R3]
- R5: `spec_to_tasks.py` must strip `[covers: ...]` from each task title and must add the covered cells to that task's verify text, and its `--json` output must still validate against `assets/schemas/task-plan.v1.json` unchanged. [where: spec-first-planning/assets/spec_to_tasks.py, spec-first-planning/assets/test_spec_to_tasks.py] [feature: spec-hints] [proof: an agent compiles a spec with a covers hint and sees no covers hint left in any title, the cells in the verify text, and the schema file byte-identical to main] [after: R4]
- R6: `references/spec-format.md`, `references/spec-template.md` and SKILL.md must document the `## Ontology` grammar, the rules O1 to O5, the `[covers: ...]` hint and the Constrain-step question about concepts with two or more kinds, SKILL.md must carry version 2.9.0, and every new BCP 14 keyword sentence must have a register row. [where: spec-first-planning/SKILL.md, spec-first-planning/references/spec-format.md, spec-first-planning/references/spec-template.md, docs/rfc2119/2026-09-19-classification.md, spec-first-planning/assets/test_spec_ontology_docs.py] [feature: spec-hints] [proof: an agent reads the Ontology section in spec-format.md and the template, sees version 2.9.0 in SKILL.md, and runs make bcp14 and sees PASS] [after: R5]
- R7: The spec-first-planning eval must grade the ontology rules with a passing complete fixture and one negative fixture each for a missing cell, a cell both covered and NA, an INV with no reqs, an undefined term in `[covers: ...]`, a single-value TERM and an unattended spec with no Ontology section that still passes with a WARN. [where: spec-first-planning/eval/run_eval.py] [feature: spec-hints] [proof: an agent runs the eval and sees one CHECK line per ontology fixture and EVAL_RESULT: PASS] [after: R6]
- R8: factory-pipeline's planner prompt must ask the planner to write a `## Ontology` section, `- none` when no concept has two or more kinds, and factory-pipeline SKILL.md must carry version 0.2.0. [where: factory-pipeline/assets/pipeline.py, factory-pipeline/SKILL.md, factory-pipeline/assets/test_pipeline_ontology_prompt.py] [feature: pipeline-tick, reentry-timer] [proof: an agent prints the planner prompt from pipeline.py and sees the Ontology instruction and the `- none` rule, and the pipeline test suites pass] [parallel-safe]
- R9: `bug-autopsy/assets/ontology_grammar.py` must be byte-identical to `spec-first-planning/assets/ontology_grammar.py`, and a bug-autopsy test must fail when the two differ. [where: bug-autopsy/assets/ontology_grammar.py, bug-autopsy/assets/test_ontology_grammar_vendored.py] [feature: postmortem-ontology] [proof: an agent runs the identity test and sees it pass, then appends one byte to a scratch copy and sees the comparison fail] [after: R4]
- R10: The post-mortem template must carry a `## Ontology` section, and `postmortem_lint.py` must accept exactly one bullet of `Broke:`, `Missing:` or `None:`, must fail a `Missing:` bullet that does not parse with the ontology grammar and a `None:` bullet that does not name 4 or 5, must print a WARN line for a post-mortem with no Ontology section, and bug-autopsy SKILL.md must carry version 1.2.0 and define categories 4 and 5 in `references/five-whys.md`. [where: bug-autopsy/assets/postmortem_lint.py, bug-autopsy/references/postmortem-template.md, bug-autopsy/references/five-whys.md, bug-autopsy/SKILL.md, bug-autopsy/assets/test_postmortem_ontology.py, bug-autopsy/eval/run_eval.py, docs/rfc2119/2026-09-19-classification.md] [feature: postmortem-ontology] [proof: an agent lints post-mortems with a valid Missing bullet, a malformed Missing bullet, `None: 3`, two verdict bullets and no Ontology section, and sees PASS, FAIL, FAIL, FAIL and a WARN with PASS] [after: R9, R6]
- R11: `bug-autopsy/assets/ontology_proposals.py <dir>` must list every `Missing:` proposal under the directory with its post-mortem path, and must write no file. [where: bug-autopsy/assets/ontology_proposals.py, bug-autopsy/assets/test_postmortem_ontology.py, bug-autopsy/SKILL.md] [feature: postmortem-ontology] [proof: an agent runs the tool on a folder with two post-mortems, one with a Missing bullet, and sees one PROPOSAL line with its path, and the folder's file hashes unchanged] [after: R10]
- R12: `spec_lint.py --ontology <file>` must resolve `- USE <Name>` and `- USE <Name>: <variants> over <surfaces>` against the TERM and VARSET bullets of that file, must fail an unknown name or a variant or surface outside the imported VARSET, and must apply O3 only to the cells of the imported subset. [where: spec-first-planning/assets/spec_lint.py, spec-first-planning/assets/ontology_grammar.py, bug-autopsy/assets/ontology_grammar.py, spec-first-planning/assets/test_spec_ontology_import.py, spec-first-planning/references/spec-format.md] [feature: spec-hints] [proof: an agent lints a spec that imports a two-by-two subset of a three-by-three VARSET and covers its four cells, and sees PASS; then it imports an unknown name and sees a FAIL] [after: R7, R11]
- R13: `docs/ontology-guardrails.md` must record that bug-autopsy is no longer unguarded and why, and `docs/skill-graph/graph.json` must hold an edge from bug-autopsy to spec-first-planning through `docs/ontology.md`, with the README diagrams regenerated by `make skill-graph`. [where: docs/ontology-guardrails.md, docs/skill-graph/graph.json, README.md, bug-autopsy/README.md, spec-first-planning/README.md] [feature: skill-catalog, factory-status-gate] [proof: an agent runs make skill-graph-check and sees PASS, and sees the new edge in the bug-autopsy README diagram] [after: R12, R8]
- R14: `scripts/ab-validate.py` must gain a `SINCE_ONTOLOGY_STEP` constant set to the commit that adds this spec, five spec-first-planning rows (one per D21 fixture), one bug-autopsy row and one factory-pipeline row, `make ab-validate` must print each new row as IMPROVED and AB_RESULT: PASS, and `make ab-report` must write a report under `docs/ab-reports/`. [where: scripts/ab-validate.py, docs/ab-reports] [feature: ab-validate] [proof: an agent runs make ab-validate in the task worktree and sees seven IMPROVED rows and AB_RESULT: PASS, then runs make ab-report and sees the new report file] [after: R13]
- R15: `docs/skill-graph/2026-12-02-audit.md` must hold a findings table with exactly one row per skill directory and one verdict from `ok`, `missing-call`, `phantom-call`, `diagram-drift` or `readme-drift`, each non-ok row naming the file and the call, and `scripts/test_skill_audit.py` must check that table against the skill directories. [where: docs/skill-graph/2026-12-02-audit.md, scripts/test_skill_audit.py] [feature: skill-catalog] [proof: an agent runs the audit test and sees one row per skill directory with a verdict from the closed set, and a FAIL when a scratch copy drops a row] [after: R14]
- R16: Every non-ok row of the audit table must be fixed and marked `fixed`, `make skill-graph-check` and `make readme` must pass, and `make gate` must pass. [where: docs/skill-graph/2026-12-02-audit.md, docs/skill-graph/graph.json, README.md, scripts/test_skill_audit.py] [feature: skill-catalog, factory-status-gate] [proof: an agent runs the audit test with the final flag and sees no open row, then runs make gate and sees every check pass] [after: R15]

## Acceptance criteria

- R1: A malformed TERM bullet gives an O1 FAIL; `- none` passes; an unattended spec with no Ontology section gives a WARN line and PASS; an INV id gap and a repeated name fail. [cmd: {python} spec-first-planning/assets/test_spec_ontology.py]
- R2: An undefined term in `[covers: ...]`, `terms:`, VARSET, STD or NA gives an O2 FAIL naming it; an unknown variant or surface fails. [cmd: {python} spec-first-planning/assets/test_spec_ontology.py]
- R3: An uncovered cell gives an O3 FAIL naming the cell; an NA line clears it; a cell both covered and NA fails. [cmd: {python} spec-first-planning/assets/test_spec_ontology.py]
- R4: An INV with no reqs or an unknown requirement gives an O4 FAIL; a single-value TERM gives an O5 FAIL. [cmd: {python} spec-first-planning/assets/test_spec_ontology.py]
- R5: No compiled title holds `[covers:`, the verify text names the covered cells, the JSON plan validates, and the schema file is unchanged. [cmd: {python} spec-first-planning/assets/test_spec_to_tasks.py]
- R6: The docs name the section, the five rules, the hint and the Constrain question, SKILL.md says 2.9.0, and the BCP 14 register check passes. [cmd: {python} spec-first-planning/assets/test_spec_ontology_docs.py]
- R6: The BCP 14 register has a row for every keyword sentence. [cmd: make bcp14]
- R7: The eval prints a CHECK line for each ontology fixture and EVAL_RESULT: PASS. [cmd: {python} spec-first-planning/eval/run_eval.py]
- R8: The planner prompt holds the Ontology instruction and the `- none` rule, and SKILL.md says 0.2.0. [cmd: {python} factory-pipeline/assets/test_pipeline_ontology_prompt.py]
- R8: The factory-pipeline gate passes with its existing suites. [cmd: make gate-skill SKILL=factory-pipeline]
- R9: The vendored grammar is byte-identical and the identity test fails on a changed copy. [cmd: {python} bug-autopsy/assets/test_ontology_grammar_vendored.py]
- R10: Valid Missing passes; malformed Missing, `None: 3` and two verdict bullets fail; a post-mortem with no Ontology section gives WARN and PASS; SKILL.md says 1.2.0. [cmd: {python} bug-autopsy/assets/test_postmortem_ontology.py]
- R10: The bug-autopsy gate passes, including its eval. [cmd: make gate-skill SKILL=bug-autopsy]
- R11: The tool prints one PROPOSAL line per Missing bullet with its path, and no file under the folder changes. [cmd: {python} bug-autopsy/assets/test_postmortem_ontology.py]
- R12: A covered imported subset passes; an unknown imported name fails; an import outside the VARSET fails; cells outside the subset are not required. [cmd: {python} spec-first-planning/assets/test_spec_ontology_import.py]
- R13: The call-graph check passes with the new edge. [cmd: make skill-graph-check]
- R14: Seven new rows are IMPROVED and AB_RESULT is PASS. [cmd: make ab-validate]
- R15: The audit test finds one row per skill directory, each with a verdict from the closed set. [cmd: {python} scripts/test_skill_audit.py]
- R16: The audit test with the final flag finds no open row. [cmd: {python} scripts/test_skill_audit.py --final]
- R16: The whole gate passes. [cmd: make gate]

## Open questions
