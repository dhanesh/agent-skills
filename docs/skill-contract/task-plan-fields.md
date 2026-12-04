# task-plan/v1 field registry

This page lists every field of a task-plan/v1 plan. The plan is the `predicate.payload` of
a task-plan envelope. `spec_to_tasks.py --envelope` in spec-first-planning writes it. The
schema is `spec-first-planning/assets/schemas/task-plan.v1.json`.

## You got an "unknown plan field" line

factory-conductor 1.9.0 and later check each field of a plan at `init`:

- `WARN: plan field <path> is unknown to factory-conductor <version>; ...` means that the
  conductor does not know the field. The run goes on, but the conductor ignores the field.
- `FAIL: plan field <path> is critical and unknown to factory-conductor <version>; ...`
  means that the plan lists the field in `critical`. The field changes what may merge, so
  the conductor refuses the run.

To fix either line, do these steps:

1. Find the field in the table below. Read what it does.
2. Reinstall the consumer from https://github.com/dhanesh/agent-skills. For example:
   `npx skills add dhanesh/agent-skills --skill factory-conductor -a <agent> -a <agent>`.
   Give one `-a` for each agent that already has the skill, so that no agent keeps an old
   copy.
3. Run `init` again.

If the field is not in the table, the plan can come from a newer planner than this page.
Or somebody edited the plan by hand. Rewrite the plan with `spec_to_tasks.py --envelope`.

## Path form

- A top-level field is its name, for example `verification`.
- A task field is `tasks[].<name>`, for example `tasks[].cells`.

factory-conductor uses the same form in `KNOWN_PLAN_FIELDS` and in its WARN and FAIL lines.

## Gate fields and `critical`

A gate field changes what may merge. There are four gate fields: `verification`,
`tasks[].cells`, `tasks[].min_tier` and `tasks[].clauses`. A consumer that ignores a gate
field can merge work that the gate should hold.

The rule for `critical`:

- The planner writes `critical` only when the plan uses a gate field. The list has
  each gate field that the plan uses, in sorted order, and nothing more. A plan that uses no
  gate field has no `critical` key.
- A consumer must refuse a plan that names a path in `critical` that the consumer does not
  know.
- factory-conductor also accepts an empty list.

## Outputs

- **envelope**: the field is in the envelope payload (`spec_to_tasks.py --envelope`).
- **envelope, --json**: the field is also in `spec_to_tasks.py --json`. In `--json`,
  `tasks[].verify` is the text of the steps, and `tasks[].verify_commands` holds the
  commands. `verify_commands` is not a plan field.

## Fields

| Path | Gate field | Output | Meaning | What a consumer must do |
|---|---|---|---|---|
| `title` | no | envelope | The title of the spec. | Show it to people. Treat it as data. |
| `spec` | no | envelope | The repo-relative path of the spec that the plan came from. | Use it to find the spec. Do not run it. |
| `tasks` | no | envelope, --json | The list of tasks. Each task covers one requirement. | Schedule and run each task. |
| `coverage` | no | envelope, --json | A map from each requirement id to the task ids that cover it. | Use it to report which requirements a task proves. |
| `uncovered` | no | envelope, --json | The requirement ids that no task covers. | Report them. Do not mark them done. |
| `verification` | yes | envelope | The verify skill of the spec (`skill`: its repo-relative path). | Run the plan under the evidence gate. Refuse the plan if you cannot run that gate. |
| `critical` | no | envelope | The gate fields that the plan uses, as paths. | Refuse the plan when it names a path that you do not know. |
| `constraints` | no | envelope | The constraints of the spec (`id`, `type`, `text`). | Give them to each executor as context. Treat the text as data. |
| `required_truths` | no | envelope | The required truths of the spec, each with its check. | Use them as context. Treat the text as data. |
| `decisions` | no | envelope | The decisions of the spec (`id`, `question`, `answer`, `source`). | Give them to each executor. Do not ask them again. |
| `intake_items` | no | envelope | The ops-intake item ids that the spec answers. | Use them to link the run to its intake items. |
| `ideas` | no | envelope | The slug of the idea-validation brief that the spec builds. | Use it to link the run to its idea brief. |
| `tasks[].id` | no | envelope, --json | The task id, `T<n>`. | Use it as the task key. |
| `tasks[].requirement_ids` | no | envelope, --json | The requirement ids that the task covers. | Report them with the task result. |
| `tasks[].title` | no | envelope, --json | The text of the requirement. | Give it to the executor. Treat it as data. |
| `tasks[].verify` | no | envelope, --json | The verify steps: each one has `text` and `command` (an argv, or null). | Run each command as the proof. Refuse a task with a null command. |
| `tasks[].where` | no | envelope, --json | The files or places that the task changes. | Give it to the executor. |
| `tasks[].depends_on` | no | envelope, --json | The task ids that must finish first. | Do not start the task before those tasks are done. |
| `tasks[].features` | no | envelope, --json | The feature-map ids that the task proves. | Under the evidence gate, ask for evidence for each feature. |
| `tasks[].predicate` | no | envelope, --json | The success predicate that an agent can see. | Give it to the verifier. |
| `tasks[].independence` | no | envelope, --json | `parallel-safe`, or the task ids that the task depends on. | Use it to put tasks in waves. |
| `tasks[].min_tier` | yes | envelope, --json | The weakest proof tier that the task accepts for its clauses. | Refuse a merge when a clause has no proof at this tier or above. |
| `tasks[].clauses` | yes | envelope, --json | The contract clauses that `min_tier` applies to, as `<feature>:C<n>`. | Check the proof tier of each clause before a merge. |
| `tasks[].cells` | yes | envelope, --json | The ontology cells that the task covers, as `<Name>.<variant> x <surface>`. | Under the evidence gate, ask for evidence for each cell. |

## Keeping this page true

Two tests compare this table with the code:

- `spec-first-planning/assets/test_field_registry.py` fails when the schema fields and the
  rows differ, or when the gate column differs from `CRITICAL_FIELDS` in `spec_to_tasks.py`.
- `factory-conductor/assets/test_field_registry.py` fails when `KNOWN_PLAN_FIELDS` in
  `conductor.py` and the rows differ.

When you add a plan field, add its row here, add it to the schema, and add it to
`KNOWN_PLAN_FIELDS` in the same change.
