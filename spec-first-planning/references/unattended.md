# Unattended mode: the full loop, the decision sweep, and the grant

Load this file when the user asks for the full loop (*go deeper*) or for unattended
development (*go unattended*). SKILL.md holds the rules. This file holds the detail
behind them: the loop step by step, how to tell when it has converged, the pre-mortem
prompt, the decision-sweep checklist, and a filled `answers.json` for `write_grant.py`.
The spec grammar for every section named here is in `references/spec-format.md`.

## Contents

- [The full loop](#the-full-loop)
- [Convergence](#convergence)
- [The pre-mortem prompt](#the-pre-mortem-prompt)
- [The decision sweep](#the-decision-sweep)
- [The grant summary](#the-grant-summary)
- [answers.json](#answersjson)
- [What a grant can never cover](#what-a-grant-can-never-cover)
- [The pipeline grant: `--pipeline`](#the-pipeline-grant---pipeline)
- [Per-plan grants: `--under-pipeline`](#per-plan-grants---under-pipeline)

## The full loop

The method is manifold's, and it uses manifold's terms: constrain → tension → anchor →
choose. The light pass runs Constrain and Anchor once. The full loop runs all four
steps and repeats them until the spec converges.

1. **Constrain.** Write typed constraints into `## Constraints`.
   - Each one has a type: `invariant` (must never break), `goal` (to be maximised) or
     `boundary` (a hard limit such as a time or size bound).
   - Its ID prefix gives the category: B business, T technical, U UX, S security,
     O operational.
   - Run the pre-mortem (below). Each failure story becomes a new constraint, or an
     accepted risk recorded as a Decision.
2. **Tension.** Check pairs of constraints for a `trade_off`, a `resource_tension` or a
   `hidden_dependency`, and record each one in `## Tensions`.
   - Resolve each one by Prioritize, Partition, Transform, Accept or Invalidate.
   - Then run a propagation check: does the resolution TIGHTEN, LOOSEN or VIOLATE
     another constraint? A violation reopens the tension.
   - A resolution that needs the user's judgement becomes a Decision (`decision: D<k>`).
   - When no pair is in tension, write the single bullet `- none`.
3. **Anchor.** Work backwards from the outcome, asking "what must be TRUE for this to
   work?" and then asking it again of each answer. Each required truth `RT<n>` names:
   - its `parent`, which is `OUTCOME` or another RT;
   - `maps_to`, the constraints it serves;
   - `reqs`, the requirements that deliver it;
   - its `confidence`, from 0 to 1;
   - its status: `SATISFIED`, `PARTIAL`, `NOT_SATISFIED` or `SPECIFICATION_READY`;
   - a runnable `check`.
4. **Choose.** Write 2–4 options in `## Solution options`, each with the RTs it
   satisfies, its complexity (Low, Medium or High) and its reversibility (`TWO_WAY`,
   `REVERSIBLE_WITH_COST` or `ONE_WAY`).
   - **The pragmatic rule:** among the options that satisfy every invariant and every
     RT, pick the lowest complexity, then the most reversible.
   - A tie becomes a Decision, cited on the `Recommended:` line.
   - After choosing, check that the choice reopens no resolved tension.

After each pass, add one bullet to `## Iterations` (`- I<n>: <what changed>`), then run
`python3 "$SKILL_DIR/assets/spec_lint.py" --converged <spec.md>`. If it fails, go round
again. The cap is 5 iterations. `spec_lint.py` fails a sixth bullet with "iteration cap
exceeded — stop and ask the user", and that is what the skill does: it stops and shows
the user what is still open.

## Convergence

The spec has converged when `spec_lint.py --converged` passes, which means all of these
hold:

- every tension is resolved, or accepted as a Decision;
- every RT is `SPECIFICATION_READY` or `SATISFIED`;
- every constraint maps to at least one RT, every RT maps to at least one requirement,
  and every requirement has a runnable acceptance criterion;
- `## Open questions` is empty;
- a `Recommended:` option exists, with a rationale, and it is the pragmatic choice.

For unattended mode, `spec_lint.py --unattended` adds the decision sweep: a non-empty
`## Decisions` section, and an answer on every decision. It also needs a `[cmd: <argv>]`
hint at the end of every acceptance criterion: the command a machine runs to prove it
(`{python}` rather than `python3`, a bare program name, no absolute paths; see
`references/spec-format.md`). A grant exists only for runs a machine can prove, so a
criterion only a person can check (clicking through a page) is not ready for unattended
mode: find a command that checks it, or move the requirement to attended work.

The unattended lint also fails three more things (`references/spec-format.md` has the
rules):

- a `STALE:` line from the staleness check: an installed copy of a skill is older than
  the default branch. The default branch is the target of `origin/HEAD` when it exists,
  then the first of `origin/main`, `main`, `origin/master` and `master` that resolves;
  the `STALE:` line names the ref it used;
- a decision that cites, in backticks, a code-shaped name from tracked code and has no
  `[checked: <argv>]` hint after its source (the checked rule);
- a version bump that leaves a pin of the old version in a file that no requirement's
  `[where: ...]` list names (the version-pin check). A pin is the quoted version, plain
  (`"1.4.0"`) or in the escaped pin form with each dot written as `\.` or `\\.`
  (`"1\.4\.0"`).

The checked rule sees only backticked names. Give every decision that claims something
about code a `[checked: <argv>]` command, with or without backticks, and give the argv a
pathspec (`-- <file>`) so that it cannot match the spec's own text.

**The planned-code note (2.15.0).** A decision can cite, in backticks, a name that the
plan will build: a new Makefile target or a new function. No tracked code holds that
name yet, so the checked rule does not fail it. But after the task that builds it
merges, the checked rule fails the decision. So when a decision has no
`[checked: <argv>]` hint, cites such a name, and a requirement of the same spec names it
as a whole token, `spec_lint.py --unattended` prints one line:

```
NOTE: <decision id> cites <names>, which no tracked code holds yet and <requirement ids> name; once one is built, the checked rule fails this decision: add a [checked: <argv>] that holds after the merge, or write the names without backticks
```

The note is for the CLI only. It is not a FAIL, it is not a survey line, and a grant can
still be written. It uses the same search as the checked rule, so a name gets the note or
the FAIL, never both. Before the grant, do one of the two things that the line says: add
a checked command that holds after the merge, or write the names without backticks.

A version bump also prints one `PIN-RECIPE: <file> pins "<old>" for <skill>; recipes are
owner edits: ask the owner to update it` line for each tracked recipe under
`.claude/skills/*/features/` that holds the old version and either names the skill or
sits in the skill's own folder. The recipe note has three forms:

- the pin form: the old version as a quoted string, plain (`"1.4.0"`) or escaped
  (`"1\.4\.0"`);
- the prose form: the plain dotted version, with no digit or dot before it and no digit,
  or dot and digit, after it. "carries version 1.8.1." at the end of a sentence counts,
  but "11.8.1" and "1.8.1.1" are not 1.8.1;
- the own-folder form: a recipe under `.claude/skills/<skill>/features/`, where
  `<skill>` is the bumped skill's directory name, gets the line even when its text does
  not name the skill.

The line is not a FAIL, and a grant can still be written. Do not edit the recipe,
because recipes are owner edits: put the line in the grant summary for the owner.

**Replay a lint rule first.** A new or changed lint rule can fail specs that passed
before, and in an unattended run that failure becomes an owner gate. Before a lint rule
goes into a spec, run `spec_lint.py --survey --unattended <repo-root>` (it prints
`SURVEY: <path>: <line>` per finding and a `SURVEY_RESULT:` line, and exits 0) on the base
and on the head. The replay rule: a requirement that adds or changes a lint rule carries
an acceptance criterion that compares the survey on the base and on the head, and the
planner reviews each new line. Run the survey before a release of the planner and after each change to a lint
rule. `references/spec-format.md` has the details.

The linter checks structure and traceability. It does not judge whether the reasoning
is any good. A spec can pass with weak constraints or a lazy pre-mortem, so the loop is
only as good as the thinking you put into it.

## The pre-mortem prompt

Ask this during Constrain, of yourself and then of the user:

> Imagine it is three months from now and this feature has failed. Tell three different
> stories of how it failed: one about the users, one about the system, and one about
> how it was built or run. For each story, what would have prevented it?

Each preventive answer becomes a constraint (usually an `invariant` or a `boundary`).
A failure the user chooses to live with becomes a Decision recording the accepted risk.

## The decision sweep

Unattended mode asks every question that needs a human upfront, in **one batched
round**, because nobody will be there to ask during implementation. Each answer becomes
a `D<n>` bullet in `## Decisions` or a key in `answers.json`. Go through this checklist
and skip what the conversation has already answered:

1. **Dependencies.** May the work add a dependency? Which ones are allowed or banned?
2. **Public API, schemas and migrations.** May it change a public interface, a stored
   schema or a data format? Is a migration allowed, and must it be reversible?
3. **New services and infrastructure.** May it add a service, a queue, a table, a
   cloud resource or a scheduled job?
4. **Style and naming defaults.** How should low-stakes judgement calls go (naming,
   file layout, error messages)? These become `defaults`: `{"when", "rule"}` pairs.
5. **A gate per action class.** For each class in the table below, `auto`, `grant` or
   `ask`. A class you leave out is `ask`.
6. **Expiry.** When the grant ends. It must be 7 days or less from now (see the floors
   below). One working day is a sensible default.
7. **Budget.** Ask for `wall_clock_min` (minutes from the start of the run),
   `max_dispatches` (how many agent dispatches the run may make: executors, repairs and
   reviewers, and verifiers under the evidence gate; this is the only real cost cap; when
   the user gives none, factory-conductor derives it at `init` as tasks × 2 × (1 +
   `max_repairs_per_task`), one executor and one reviewer per attempt, or tasks × 3 × (1 +
   `max_repairs_per_task`) under the evidence gate, which adds a verifier, so leaving it out
   still bounds the run), `max_repairs_per_task`
   (default 2) and
   `max_parallel` (tasks in flight at once, default 2). Tokens and dollars
   (`max_tokens`, `max_usd`) are recorded, and enforced only when the user opts in. The
   runtime does not expose usage, so ask: "Enforce the token cap? (Your agent must report
   each dispatch's usage. Claude Code shows it when a subagent finishes.)" Ask the same for
   the dollar cap when the user gives `max_usd`. Tell the user that Claude Code shows a token
   count for each subagent, not a dollar figure. So a dollar cap that is enforced needs the
   user's own transform, which writes usage records for `conductor usage --file`, or a
   harness that reports cost. Without one, the run stops at the first unmetered dispatch.
   A yes adds `"enforce": ["tokens"]` (or
   `["usd"]`, or both) to `budget`, next to the cap it names: factory-conductor then stops
   the run at the cap, and also when a finished dispatch has no usage report. Without
   `enforce` the caps are only recorded. Also ask which events should stop the run (`stop_on`): it is recorded but not
   enforced by factory-conductor 1.0.0, whose own stop rules apply.
8. **Re-entry (optional).** Ask: "If this session dies, should a timer on this machine
   resume the run? If so, give the exact agent command, as an argv list with `{prompt}`
   where the resume prompt goes." Show the argv back before the yes. It becomes
   `answers.reentry` (`agent_cmd`, optional `interval_min` 10, `stall_min` 30,
   `max_reentries` 5). `agent_cmd` carries `{prompt}` exactly once and can carry `{root}`
   (the repository root), each as a whole argument. It is a plain agent binary: a shell
   (`sh`, `bash`, `zsh`, …) or a launcher wrapping one (`env bash …`, `sudo sh …`) makes
   the checker reject the whole grant, because a shell would turn the argv back into an
   evaluated string. The ranges are `interval_min` 5–60, `stall_min` 15–240 and at least
   twice `interval_min`, and `max_reentries` 1–20; a value outside them also rejects the
   grant. Recommend the user's agent in headless mode, by absolute path (`command -v
   claude` prints it: a timer runs with the PATH captured at `reentry install`, and
   `write_grant.py` warns on a bare name), with an explicit tool allowlist that lets it
   drive the whole run: `python3 <abs>/conductor.py …`, the subagent tool (`Agent` in
   Claude Code), the plan's verify programs, git and file edits (see the example below).
   If the Python interpreter rule found an interpreter other than `python3`, write that one
   instead, here and in the grant's `Bash(...)` rule, so the two match. A resumed session does
   not run the interpreter lookup and cannot see its own allowlist. It reads the `argv` that
   `watch` logged in the last `reentry` event of the run's
   `.skill-contract/runs/<run-id>/autonomy-log.jsonl` (this `agent_cmd`), and takes the
   interpreter from its `Bash(<interpreter> <abs>/conductor.py *)` rule, as factory-conductor's
   "Scheduled re-entry" section says. If it cannot read the log, it uses `python3`.
   Warn against any permission-bypass flag, because the resumed agent acts with the
   user's own permissions and no one watches it. Without an answer, no block is written and nothing
   re-enters. When the project has a `.release/recipe.json` (release-conductor),
   `write_grant.py` also refuses an `agent_cmd` allowlist that would let the resumed
   agent run the recipe's `deploy_prod` or `rollback`, or release-conductor's own
   `release.py deploy`, `rollback` or `abandon` unprompted. It reads rules as
   release-conductor does (see the wrapper and interpreter list in its SKILL.md, honest
   limits): `Bash(python3 *)`, `Bash(uv run *)`, `Bash(sh -c *)` and a rule whose program is
   a path glob, such as `Bash(./scripts/*)` or `Bash(.venv/bin/*)`, all reach those. The
   refusal names the rule. Never put those commands, or a glob wide enough to reach them,
   in this allowlist, because a release always goes through `release prep`'s own grant, with the human present (design spec D10).
9. **System One use.** May the run consult a System One model such as Jev for
   low-stakes decisions? If so, for which kinds of decision, and what data may be sent
   to it?
10. **Runtime proof.** For each requirement: which verify-skill features prove it
    (`[feature: ...]`), what an agent will drive and see when it works (`[proof: ...]`),
    and whether it can run beside the others (`[parallel-safe]`) or after which ones
    (`[after: ...]`). Name the verify skill in `## Verification`; if the app has none,
    run verification-skill-forge first. Where Manifold has converged, its anchored
    constraints supply the predicates: `forge.py coverage` lists each one with its proof.
    A requirement with no observable predicate ("tests pass" is not one) leaves the
    unattended plan: plan it attended.
11. **Branch.** Which branches the grant covers (`branch_pattern`). It must match the
    work branch you are on and the run branch `factory/<plan-slug>`, which
    factory-conductor creates. Give a list of the work branch and `factory/*`, for
    example `["feat/export-csv", "factory/*"]`. The work branch can be any name but
    `factory/<plan-slug>`.
12. **Release defaults (optional, only when the project uses release-conductor).** Ask:
    "When this work is released, what bump level — patch, minor or major? May the run
    grant staging deploys? May it grant tag pushes?" The answer becomes
    `answers.release_defaults`: exactly `{"bump": "patch"|"minor"|"major",
    "grant_staging": bool, "grant_tag": bool}`. This interview never writes the release
    grant itself — only `release prep` does that, with the human present (design spec
    D10), because production and the recipe it reads may both be unknown or stale by
    the time the run reaches release. Its subjects are the recipe and a release intent
    file, not this spec and plan. `release prep` applies the recorded default itself
    (ruling R33/R35): it looks up the newest live grant under the repo root that is not
    revoked, not expired, passes the reference checker's own grant checks, carries
    `release_defaults`, and carries no `release` payload (a planning grant, never
    release-conductor's own release grant — that one never records defaults, and
    answers a different question: this release's scope, not a standing default) — none
    found means `release prep` falls back to the recipe's own `bump` and grants every
    class, unchanged. `bump` fills in only when `--bump` is not given on the command
    line; `grant_staging`/`grant_tag` decline `deploy_staging`/`push_tag` only when
    `--policy-file` is not given. An explicit `--bump` or `--policy-file` always wins
    outright over the recorded default. `release prep` prints and logs which grant (or
    that none applied) the defaults came from. A declined staging deploy or tag push is
    not a dead end: when the release reaches that step, `release stage` stops and asks,
    and the human's in-session yes (`release stage --approved-by <name>`) answers it.
    Nobody edits a grant to lift a decline.

### Action classes and their gates

| Class | Examples | Most permissive gate |
|---|---|---|
| `read_only` | read files, run read-only checks | `auto` |
| `local_reversible` | edit the working tree, commit on a local branch, hand an envelope to a local skill | `auto` |
| `push_branch` | push a non-default branch | `grant` |
| `open_pr` | open or update a pull request | `grant` |
| `merge` | merge to a default or protected branch | `ask` only |
| `deploy` | release, publish, deploy | `ask` only |
| `spend` | any paid API or resource beyond the budget | `ask` only |
| `external_message` | email, chat, issue comments to others | `ask` only |
| `delete` | delete branches, files outside the working tree, data | `ask` only |

`auto` means the agent goes ahead. `grant` means it goes ahead because the grant covers
the action, and it names the grant in its report. `ask` means it stops and asks. `auto`
on any class except `read_only` and `local_reversible` makes the grant invalid, and so
does anything but `ask` on the last five classes.

### The floors no grant can lower

The checker (`contract_check.py check-grant`) holds these limits, whatever the grant
says:

- **At most 7 days.** A grant whose `expires_at` is more than 7 days after it was
  written is invalid, and `write_grant.py` refuses to write one. So ask for an expiry of
  7 days or less. A short leash keeps a forgotten grant from outliving the work it was
  for.
- **Never the default branch.** A grant never covers work on the repository's default
  branch: `main` or `master`, or whatever `origin/HEAD` names. It does not cover a
  detached HEAD either (for example, mid-rebase). That is why the grant should name a
  work branch such as `factory/*`. The run happens there, and a human merges it.
- **Stale subjects.** The grant pins the spec and the plan by hash. If either file
  changes, the grant stops covering anything until a new one is written.
- **Stale installed skills.** `write_grant.py` runs the unattended lint, so it refuses
  a grant with the `STALE:` line when an installed copy of a skill that the repository
  holds is older than the default branch (the target of `origin/HEAD`, else the first of
  `origin/main`, `main`, `origin/master` and `master`). Reinstall the skill and run
  `write_grant.py` again. An unknown comparison refuses nothing.
- **Gate fields the conductor must know.** When the plan uses a gate field
  (`verification`, `tasks[].cells`, `tasks[].min_tier` or `tasks[].clauses`), the plan
  payload carries a sorted `critical` list of those paths. factory-conductor 1.9.0 and
  later refuse a plan whose `critical` list names a field that they do not know, so an
  unattended run cannot merge without its gate. Every other unknown field is a WARN. Both
  lines link the field registry,
  https://github.com/dhanesh/agent-skills/blob/main/docs/skill-contract/task-plan-fields.md,
  and say to reinstall factory-conductor. An older conductor ignores the list, so install
  factory-conductor 1.9.0 or later before a plan with a `critical` list runs unattended.

## The grant summary

**Test each new output rule first.** Before the grant, find each new output rule in the
spec: a requirement that adds or changes a line that a tool prints, or the mode that
prints it. Test each rule against the real line and the real mode that motivated it.
For example, run the lint in the mode the run uses on the spec or the output that showed
the problem, and compare the line it prints with the line the rule expects. Record the
result in the `## Iterations` section: add it to the last `I<n>` bullet (`tested <rule>
on <line> in <mode>: <result>`), so that the test does not use up one of the 5
iterations. A rule that does not match its real line goes back to
the spec before the grant.

After `TASKS_RESULT: PASS` and the plan envelope, show the user one screen:

- the decisions (D1..Dn), one line each. For a decision with a `[checked: <argv>]`
  hint, add the exit code of its command from `forge.py gate-plan --time --cmd`
  (SKILL.md, Unattended mode, gives the command), or "checked commands not run:
  verification-skill-forge is not installed";
- the gate table, with each class and its gate;
- the branch pattern and the expiry, as a date and time;
- the budget: which caps are enforced, and which parts are only recorded (`stop_on`, and
  tokens and dollars that `enforce` does not name);
- the System One setting;
- every `CHANGES_TESTS: <path>` line that `write_grant.py --check-answers` prints: the test
  files whose pinned behaviour the spec changes on purpose, which finish lets change;
- the gate-plan result: the `GATE_PLAN:` line and the slowest `TIME:` line for a plain
  plan, "not timed" for an intake or idea plan, or "gate-plan not run:
  verification-skill-forge is not installed" (SKILL.md, Unattended mode, gives the command);
- the line: "`merge`, `deploy`, `spend`, `external_message` and `delete` are never
  covered by a grant; I will always ask you before any of them";
- how to revoke it.

Then wait for an explicit yes. Only then write the answers file and run `write_grant.py`
(the exact command is in SKILL.md).

When the spec imports terms with `- USE <Name>` bullets, add `--ontology <file>` to that
command. The file is the durable ontology (the repo's `docs/ontology.md`). A relative path
is resolved against `--root`. `write_grant.py` passes the file to `spec_lint.py
--unattended`, so the import resolves and the spec can get a grant:

```sh
python3 "$SKILL_DIR/assets/write_grant.py" --root <repo> --spec <spec> --plan <envelope> \
  --answers <answers.json> --accepted-by "<user's name>" --ontology docs/ontology.md
```

Without the flag, a spec with a USE bullet is refused with the O6 message, which names
`--ontology`. An unreadable ontology file is also refused. A spec with no USE bullet does
not need the flag.

## answers.json

**The workflow checks.** Before it writes the grant, `write_grant.py` runs every step
of the feature's workflow before the grant (`workflow.py`: work-branch, spec, lint,
verify-loop, safety-net, security-baseline, plan, verify-skill, gate-plan). It runs each
check again, every time. No flag or variable skips them. While a step is not done, it
prints `REFUSED: workflow step <step> is not done: <the step's line>` and writes
no grant. It records its last `REFUSED:` line in the workflow file. A refusal that is
not a workflow step or an answer check (a stale plan, for one) makes `workflow.py next`
print `STOP: human grant <reason>`. When the feature has no workflow file, it makes one. It also refuses answers
that would stop a later step:

- `gate_policy` must give `push_branch` and `open_pr` the value `grant`.
- `gate_policy` must give `local_reversible` the value `grant` or `auto`.
- `branch_pattern` must match the work branch and the run branch `factory/<plan-slug>`:
  a list of the work branch and `factory/*`, as in the example below.
- `budget.wall_clock_min` must be a positive whole number.

Run `write_grant.py ... --check-answers` (no `--accepted-by` needed) before you show the
grant summary. It applies every refusal, the workflow checks included. It writes no grant, no
workflow file and no refusal record; its check runs keep their captures under the
git-excluded `.skill-contract/`.
It prints `CHECK_ANSWERS: PASS` when the grant would be written. The grant carries a
`workflow` block (the slug, the grant commit, the work branch, the plan and the rails),
and `workflow.py next` reads it, so the steps before the grant do not run again.

**Renew a lapsed grant mid-run.** When the grant expires or is revoked after
`conductor init`, `workflow.py next` prints `STOP: human grant`. Show the human the
summary again. After their yes, run `write_grant.py` with the same arguments and add
`--renew <old grant id>` (the old grant's file name without `.json`). It checks only the
answers and the plan pin. It runs no workflow step check, because the tree is on the run
branch with merged tasks. It copies the old grant's `workflow` block, so the grant commit
and the human records stay the same, and prints them on `RENEW:` lines. Then `next`
prints `NEXT: conductor factory-conductor resume`.

`write_grant.py` accepts exactly these 9 keys and refuses any other:
`branch_pattern` (one glob, or a list of globs), `gate_policy` and `expires_at` are
required, and `budget`,
`stop_on`, `defaults`, `system_one`, `reentry` and `release_defaults` are optional. A
filled example:

```json
{
  "branch_pattern": ["feat/export-csv", "factory/*"],
  "gate_policy": {
    "read_only": "auto",
    "local_reversible": "auto",
    "push_branch": "grant",
    "open_pr": "grant",
    "merge": "ask",
    "deploy": "ask",
    "spend": "ask",
    "external_message": "ask",
    "delete": "ask"
  },
  "expires_at": "2026-09-21T18:00:00Z",
  "budget": {
    "wall_clock_min": 240,
    "max_dispatches": 40,
    "max_tokens": 2000000,
    "max_usd": 25,
    "max_repairs_per_task": 3,
    "enforce": ["tokens"]
  },
  "stop_on": ["a verify step fails after max_repairs_per_task", "a new dependency is needed"],
  "defaults": [
    {"when": "naming a new module", "rule": "follow the nearest sibling's convention"},
    {"when": "an error message is needed", "rule": "say what failed and what to do next"}
  ],
  "system_one": {
    "allowed": true,
    "decision_kinds": ["naming", "test-case selection"],
    "data_sent": "file names and requirement text only, never source code or secrets"
  },
  "reentry": {
    "agent_cmd": ["/Users/you/.local/bin/claude", "-p", "{prompt}", "--allowedTools",
                  "Read,Edit,Write,Glob,Grep,Agent,Bash(python3 /Users/you/.claude/skills/factory-conductor/assets/conductor.py *),Bash(git *),Bash(python3 -m pytest *)"],
    "interval_min": 10
  },
  "release_defaults": {
    "bump": "patch",
    "grant_staging": true,
    "grant_tag": false
  }
}
```

`release_defaults` is omitted on a project that does not use release-conductor. When it is
given, it is exactly `bump`, `grant_staging` and `grant_tag` — no subset, no extra key.

In `reentry.agent_cmd`, replace both paths with your own (`command -v claude`, and where
the factory-conductor skill is installed) and `Bash(python3 -m pytest *)` with the plan's
own verify programs. `Agent` is Claude Code's subagent tool; another agent names its own.
If the Python interpreter rule found an interpreter other than `python3`, write that one
instead, here and in the grant's `Bash(...)` rule, so the two match. A resumed session does not
run the interpreter lookup and cannot see its own allowlist. It reads the `argv` that `watch`
logged in the last `reentry` event of the run's `.skill-contract/runs/<run-id>/autonomy-log.jsonl`
(this `agent_cmd`), and takes the interpreter from its `Bash(<interpreter> <abs>/conductor.py *)`
rule, as factory-conductor's "Scheduled re-entry" section says. If it cannot read the log, it uses
`python3`.
Claude Code matches each `Bash(...)` rule against the literal command text, before any
variable is expanded. A resumed agent therefore writes the conductor's absolute path out in
each command, as factory-conductor's "Scheduled re-entry" section says, so give the rule that
same absolute path. A rule written with `$SKILL_DIR` would never match, and every conductor
call would be refused. Under the evidence gate the resumed agent also dispatches verifiers,
which inherit this allowlist: add rules for the verify skill's Launch, Doctor and Cleanup
commands and its `verify_evidence.py record`, or every verifier the resumed agent sends is
refused and the task is parked once its redos run out (`evidence_redo_exhausted`).

`expires_at` is RFC 3339 in UTC, in the future, and no more than 7 days after the grant
is written. Set it from the user's answer, not from this example.

## What a grant can never cover

`merge`, `deploy`, `spend`, `external_message` and `delete` always ask, at the moment
they happen. No answer can change that.

A push or pull request whose commits add or change CI configuration (`.github/workflows/`,
`.github/actions/`, `.gitlab-ci.yml`, `.circleci/`, `azure-pipelines.yml`, `Jenkinsfile`,
`.buildkite/`, `bitbucket-pipelines.yml`, `.drone.yml`, `.travis.yml`) counts as `deploy`,
because CI runs that configuration with the repository's secrets. `check-grant` answers ASK
`ci-config` for it, even when the grant covers `push_branch` and `open_pr`. Workflows that
already exist and run on any push (a preview deploy, say) still run on a granted push: the
repository owner controls those, not the grant.

A committed grant covers nothing either. A grant is one person's yes, so `write_grant.py`
lists it in `.git/info/exclude`, and `check-grant` answers ASK `tracked` for a grant that
git tracks. A grant is the user's recorded yes, but an agent
with a shell on the same machine could write one itself. So a grant only ever covers
actions that can be undone, and a human still merges.

Revoke this grant at any time with
`python3 "$SKILL_DIR/assets/contract_check.py" revoke-grant --root <repo> --id <grant id>`
(the id is the grant file's name without `.json`). From then on, `check-grant` answers ASK
for it, and every step it gated asks again. The same command with no `--id` is the kill
switch: it revokes every live grant in the repo, of both kinds. That is each pipeline grant
and each autonomy grant, derived or not, an in-flight release's grant included, so that
release stops too and ends only with `release abandon`. It tries every grant and prints
`REVOKED: <id>` or `FAILED: <id> <why>` for each, exiting non-zero if any failed.

## The pipeline grant: `--pipeline`

A pipeline grant (`pipeline-grant/v1`) is a standing grant. The owner accepts it once.
Later, the pipeline derives one autonomy grant for each plan from it, inside its caps. A
pipeline grant covers no action by itself. The rules for it are in the skill-contract
SPEC, section "The pipeline grant".

Show the owner the same kind of summary as for an autonomy grant: the gate table, the
branch pattern, the expiry, the caps and the budget. Wait for an explicit yes. Then run:

```sh
python3 "$SKILL_DIR/assets/write_grant.py" --pipeline --root <repo> \
  --answers <answers.json> --accepted-by "<owner's name>"
```

`--pipeline` takes no `--spec` and no `--plan`. The grant pins two files by sha256:

- the pick policy that the owner registered with ops-intake, `.intake/pick-policy.json`;
- the command allowlist, `.factory/check-commands.txt`.

Both files must exist. If the owner changes one of them later, the grant becomes stale and
covers nothing until the owner accepts a new one.

The answers file for `--pipeline` accepts exactly these keys and refuses any other:

- `branch_pattern`, `gate_policy`, `expires_at`: the same meaning as for an autonomy grant.
- `caps`: exactly `max_plans_per_day`, `max_open_runs` and `max_dispatches_per_day`. Each
  is an integer of 1 or more.
- `budget`, `stop_on`, `reentry` (optional): the same keys as for an autonomy grant.
  The budget is the ceiling for each derived grant.
- `planner` (optional): the argv list of the agent that factory-pipeline's plan stage
  starts to draft a spec from a picked item. It holds `{prompt}` once and may hold
  `{root}`. The checker refuses a shell as the first element and a permission-bypass
  flag in any form (`--flag=value` or any letter case), because the agent reads
  untrusted text. The flag check and factory-pipeline's tamper snapshot are tripwires,
  not a sandbox: give the planner restricted tools. Without it, the pipeline plans nothing.
  A derived grant does not copy it.
- `pick_policy_path`, `allowlist_path` (optional): a different path, relative to `--root`,
  for one of the two pinned files.

A filled example:

```json
{
  "branch_pattern": "factory/*",
  "gate_policy": {"read_only": "auto", "local_reversible": "auto",
                  "push_branch": "grant", "open_pr": "grant"},
  "expires_at": "2026-11-07T18:00:00Z",
  "caps": {"max_plans_per_day": 3, "max_open_runs": 1, "max_dispatches_per_day": 40},
  "budget": {"max_parallel": 2, "max_repairs_per_task": 2, "wall_clock_min": 1440},
  "stop_on": ["a new dependency is needed"]
}
```

The tool uses the reference checker's own checks, so it refuses what
`contract_check.py check-pipeline-grant` refuses. It prints `REFUSED: <reason>` and exits 1
when, for example:

- `merge`, `deploy`, `spend`, `external_message` or `delete` has a gate other than `ask`;
- a cap is missing, extra, or not an integer of 1 or more;
- `expires_at` is in the past, or more than 7 days after now;
- a pinned file is missing or is outside `--root`.

Without `--accepted-by`, it exits 2 and writes no file. On success it lists the grant in
`.git/info/exclude`, prints a `REVOKE:` line (this grant alone) and a `KILL-SWITCH:` line
(every live grant), and ends with `GRANT: <path>`.

`revoke-grant --id <pipeline grant id>` revokes the pipeline grant. It also stops every grant
derived from it: `check-grant` answers ASK with the reason `pipeline` for a derived grant
whose pipeline grant is revoked, superseded, expired, stale, tracked or changed. The
`KILL-SWITCH:` line revokes the pipeline grant and every derived grant.

## Per-plan grants: `--under-pipeline`

The pipeline derives one autonomy grant for each plan. No human is asked, because the owner
already accepted the pipeline grant:

```sh
python3 "$SKILL_DIR/assets/write_grant.py" --under-pipeline <pipeline grant id or path> \
  --root <repo> --plan <task-plan envelope> [--ontology docs/ontology.md]
```

Add `--ontology <file>` when the plan's spec imports terms with `- USE <Name>` bullets. The
tool passes the file to the spec lint, as for a grant that a human accepts.

The derived grant copies the pipeline grant's branch pattern, gate policy, budget, stop
rules, expiry and re-entry block. Its `derived_from` field names the pipeline grant by id
and sha256. Its `grant-accepted` assertion names the owner who accepted the pipeline grant.

The tool prints `REFUSED: <reason>`, exits 1 and writes nothing when one of these is true:

- `check-pipeline-grant` does not answer VALID for the pipeline grant.
- The allowlist file changed since the pipeline grant pinned it.
- The plan is not a fresh task-plan envelope, or its spec fails
  `spec_lint.py --unattended` (with `--ontology` when given). A derived grant runs unattended, so the light lint is not
  enough. The tool prints each lint issue on a `FAIL:` line.
- The plan did not come from an autopicked item or a `go` idea. An autopicked item has, as
  its latest `pick` in `.skill-contract/intake/intake-log.jsonl`, `by: policy:<sha256>`
  equal to the pipeline grant's pick-policy digest. A `go` idea has an `idea-brief/v1`
  envelope with a `go` decision under `.skill-contract/ideas/envelopes/`. A hand-written
  plan and a hand-picked item wait for the owner.
- A check command does not match the allowlist, or a verify step has no command. The
  plan waits for the owner's read.
- `max_plans_per_day` grants already derive from this pipeline grant on today's UTC date.
- `max_open_runs` derived grants have no run-result envelope yet.

Every check fails closed. A file that the tool cannot read (the intake log, an idea
envelope, an envelope that it counts) is a refusal, never a pass. On success it prints the
`REVOKE:` and `KILL-SWITCH:` lines and ends with `GRANT: <path>`.
