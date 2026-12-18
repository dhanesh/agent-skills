# Workflow file format: standards checked (2026-12-11)

The question: should `workflow.json` use an established workflow format, the way a form uses
react-json-schema? This note records what was checked, and how.

## Three artifacts, not one

The tool keeps three things. A workflow standard covers only the first.

1. **The template definition**: the ordered steps and the checker of each step.
2. **The amendment log**: the skips, inserts and waivers, with who and why.
3. **The step evidence**: what each checker saw, at which commit.

## Candidates

| Format | Checked how | Finding | Fit |
|---|---|---|---|
| Open Workflow DSL (was CNCF Serverless Workflow) | Read the raw schema, `schema/workflow.yaml` on the `main` branch of the specification repo (`$id` .../schemas/1.1.0/workflow.yaml, 1998 lines, JSON Schema 2020-12) | Tasks: call, do, fork, emit, for, listen, raise, run, set, switch, try, wait. A `CallFunction` task is `call: <name>` with a `with` map, and the name can resolve to a catalog entry, so the file need hold no command. Every task has free-form `metadata`, and `use.extensions` exists. `call` also has `mcp` and `a2a` kinds. | A restricted subset could hold the template (call by name only; no `run` task, no `use.functions`). It has no rules for gates, amendments or evidence, and the schema uses `oneOf`, `unevaluatedProperties` and many `$ref`s, which a stdlib-only validator cannot check cheaply. |
| in-toto layout (spec v1.0.0) | in-toto-spec.md, sections 1.6, 1.7, 2.3 and 4.3 (partly from a summary, not verbatim) | A layout lists ordered steps with expected materials and products, the functionary keys and a threshold, plus inspections. A layout "is a signed file", and each link is "signed by the functionary that performed the step". | The closest model of "each step must leave proof". But it needs signing keys, and this repo's envelopes are unsigned. Not adopted. |
| Oracle Open Agent Spec | Project docs and arXiv 2510.04173 | Declarative JSON or YAML for agents and flows. The reference runtime is WayFlow, the tooling is a pip SDK, and it has one main backer. | Young; no gate or evidence model. |
| Amazon States Language, XState or SCXML, BPMN 2.0 | Known formats; not re-read | State machines or process models with no evidence model. ASL is tied to AWS. BPMN is heavy XML. | Weak fit. |

## In-repo precedent (preferred for artifacts 2 and 3)

- `factory-conductor` keeps its run state in a local `state.json` and its log, not in a standard format.
- `verification-skill-forge` records evidence with `verify_evidence.py record`, bound to a commit.
- `test_field_registry.py` binds `task-plan.v1.json` to the planner's code, so the schema and the code cannot drift.

A new skill-contract predicateType would bring in the skill-contract gate, a `## Contract`
block and new `graph.json` edges. The workflow file is local state, not a handoff, so it does
not need one.

## Recommendation (the agent's proposal, D7)

- A small custom `workflow.v1.json` (JSON Schema 2020-12), bound to `workflow.py` by a test in
  the same way as `test_field_registry.py`.
- The template is kept in the registry inside `workflow.py`; amendments and evidence are local state.
- An optional read-only export to an Open Workflow DSL subset, for diagrams and portability.
  This is the owner's choice: no offline check can prove that the export conforms.

Jev scored the options (custom 2.88/3, confidence 0.9; Serverless Workflow 1.12, confidence
0.47). The question text came from the agent and leaned toward custom, so the score is one
input only.
