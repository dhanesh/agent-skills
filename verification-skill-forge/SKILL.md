---
name: verification-skill-forge
description: >-
  Generate and maintain a project-local verify-<app> skill that drives the real running
  app the way a user does and captures SHA-bound evidence that a change works: tests
  passing is not verification. Use when the user says "make a verify skill for this
  app", "how would an agent prove this feature works", "set up runtime verification",
  "audit the verify skill" or "the feature map is stale", or when factory-conductor's
  evidence gate routes a task here because a touched feature has no map entry. Detects
  forge vs maintain mode itself. Ships a linter that rejects placeholder skills, a
  Manifold join that names every anchored constraint with no observable proof, a
  vendored evidence recorder with per-instance port claims, proof-tier records for a
  feature's contract clauses (Verus, Kani, property tests with a caught mutant), and a
  maintain-mode guard that fails a map edited to match buggy behaviour. Not the verifier itself (the
  generated skill is), not a test-suite generator (test-safety-net).
license: MIT
compatibility: Requires Python 3.10+ (`python3`, `python`, `py -3` or `$SKILL_PYTHON`), stdlib only, and git; offline. The generated skill runs whatever the target app needs (a browser driver, a PTY, curl).
metadata:
  author: dhanesh
  version: "1.5.0"
  tags: "verification,runtime-evidence,feature-map,manifold,factory"
---

# Verification Skill Forge

The key words MUST, MUST NOT, SHOULD, SHOULD NOT and MAY in this skill are to be interpreted as described in BCP 14 (RFC 2119, RFC 8174) when, and only when, they appear in all capitals.

A change is verified when an agent has driven the running application the way a user
would and captured proof of what happened, on a named commit. This skill does not verify
anything. It **writes the skill that does**: a project-local `verify-<app>` skill inside
the target repo, read cold, mid-task, by an agent that has never seen the app. Then it
keeps that skill honest as the app changes.

**Locating this skill's helpers (do this first).** The steps below run bundled
scripts. You execute from the *target repo*, not from this skill's directory, so a
path written relative to this skill will not resolve. Resolve the base directory once and use it
everywhere — including in any subagent prompt, which MUST receive the literal absolute
path:

```sh
SKILL_DIR="<this skill's base directory>"   # your harness provides it when the skill loads
# If you don't have it, discover it:
SKILL_DIR=$(find ~/.claude ~/.config ~/.agents -type d -name 'verification-skill-forge' 2>/dev/null | head -1)
test -d "$SKILL_DIR/assets" || test -d "$SKILL_DIR/scripts"   # verify before proceeding
```

**Python interpreter.** Most commands in this skill and its references are written with `python3`.
Find the interpreter once, before the first of them. If `$SKILL_PYTHON` is set, use it. Otherwise,
on macOS, if `command -v python3` prints `/usr/bin/python3` and `xcode-select -p` fails, that
`python3` is the install stub: skip it without running it. Use the first of `python3`, `python` and
`py -3` that is not skipped and for which
`<interpreter> -c 'import sys; sys.exit(sys.version_info < (3, 10))'` exits 0. Write the interpreter
you found in place of `python3` in every command, and in any `Bash(...)` permission rule you
suggest. Commands that start with `uv run` or `{python}` keep their own form. In a session resumed
under a `Bash(...)` allowlist, skip this lookup and use the interpreter that the allowlist names. If
none passes, follow this skill's own fallback for running without Python where it gives one;
otherwise stop and tell the user that this skill needs Python 3.10 or newer.

`forge` below means `python3 "$SKILL_DIR/assets/forge.py"`.

## Pick the mode

Run `forge detect --root <repo>` and do not ask the user which mode to use:

- `MODE: forge`: no verify skill exists. Go to **Forge**.
- `MODE: maintain <dir>`: one exists. Go to **Maintain**.
- `CANDIDATE:` lines and `MODE: ask` (exit 3): several exist. Ask the user which one.

In a monorepo, generate one verify skill per *runnable app*, never one per repo, at
`<app>/.claude/skills/verify-<app>/`, because launch, doctor, drive and evidence each
address a single app.

## Change the verify skill's files with forge

The verify skill lives under a `.claude/` folder. Claude Code asks before its Edit and
Write tools change any file under a `.claude/` folder, at any depth, task worktrees
included, and an unattended run has nobody to answer, so the change is refused. You MUST
NOT use the Edit or Write tool on a file of the verify skill, because in an unattended run
that edit is refused and the task stalls. Change those files with forge instead, from the
shell:

- `forge write <verify dir> <path> [--from <file>]` replaces `<path>` (relative to the
  verify skill) with its stdin, or with the file `--from` names. Pass the whole new file,
  for example with a quoted heredoc: `<<'EOF'`.
- `forge replace <verify dir> <path> --old '<text>' --new '<text>'` changes one exact
  occurrence of `--old`, and refuses (exit 2) when it occurs zero times or more than once.

Both print `WRITTEN: <path>`. For a feature file they also print its lint findings and
`FEATURE_LINT: PASS` or `FEATURE_LINT: FAIL (<n>)`; fix those and write again. Both exit 2,
and change nothing, for a path outside the verify skill and for the vendored recorder
(`verify_evidence.py` in the verify skill's scripts folder), which `forge vendor` owns. Steps 3, 4 and 7 below and
every fix in **Maintain** use them.

## Forge

1. **Interview the repo, not the user.** From the code, answer: the surface a user
   touches (web UI, CLI, API, mobile), how the app starts locally (the repo's own dev
   command first), how an agent can drive it (existing Playwright specs, a CLI, HTTP
   routes), what it can observe (responses, DOM, logs, rows, files), and how two
   instances can run side by side. Ask the user only what the code cannot tell you. If
   the checkout does not start, fix that or report it precisely before generating.
2. **Scaffold.** `forge scaffold --app-root <app> --app <name>` writes the skeleton with
   `FILL:` markers, the `features/` index and a copy of `assets/verify_evidence.py` in the
   generated skill's own scripts directory.
3. **Fill the five sections** with real commands and selectors read from this repo. The
   contract for each section is in `references/generated-skill.md`:
   - **Launch** takes an instance name in every command. Each instance gets its own port
     (`verify_evidence.py port`), data store and auth session, even when you only plan
     one instance, because factory-conductor runs owners side by side. State how to tell
     the instance is ready and when to stop waiting.
   - **Doctor** is one read-only check (process up, right build, port owned by this
     instance, auth valid), recorded with `verify_evidence.py doctor`.
   - **Drive** uses stable handles: ARIA labels, `data-*` attributes, route paths,
     prompt strings. You MUST NOT address the screen by coordinates or tab order, because
     both change with layout and the recipe then drives the wrong control.
   - **Evidence** carries the proof standards block from `references/generated-skill.md`
     verbatim and records each proof with `verify_evidence.py record`.
   - **Cleanup** kills what the instance started, by pid or port. It MUST NOT delete
     anything under `.verify/`, because the evidence gate reads those records after
     cleanup has run.
4. **Seed the feature map.** One file per user-facing feature, in the shape in
   `references/feature-map.md`: what it is, how to reach it, how to drive it (exact
   commands, expected output, exit codes), what proves it worked, gotchas, source anchors
   and a `proven` marker. Start with the top 3–5 features from routes, commands and
   menus. When the plan's spec has an ontology, add an optional `- cells:` line that
   lists the cells (`<Name>.<variant> x <surface>`) the feature's recipe can drive; see
   **Ontology cells** below.
5. **Join Manifold** when the target repo has `.manifold/`: `forge coverage <verify dir>`
   and `forge seed <verify dir>`. See **Manifold join** below.
6. **Lint and repair.** `forge lint <verify dir>` until `LINT_RESULT: PASS`. It fails
   every `FILL:` or example name left behind, a missing section, a command-less section,
   a Launch that takes no instance, a Doctor that writes, a Drive that uses coordinates,
   a reworded proof standard, a Cleanup that deletes evidence, a drifted recorder copy, a
   broken index and a dead source anchor.
7. **Prove it live.** Run the generated skill's own instructions once: launch two
   instances, doctor, drive one mapped feature, record evidence, clean up, then confirm
   the evidence still exists under `.verify/`. Set that feature's `proven` marker to the
   commit you drove it on, in a follow-up commit that touches only `features/`. You MUST NOT hand over a verify skill that was never run,
   because a recipe that was never executed teaches the next agent wrong steps.
8. **Cold run.** Start a fresh agent session that has only the repo and a feature task,
   and does not know the skill exists. It passes if it loads the verify skill on its
   own, drives the app, records evidence and adds or updates a map entry. Fold what it
   stumbled on back into the skill, and re-lint.

## Manifold join

Manifold states what the requirements were; the feature map proves they hold at runtime.
Neither says both. `forge coverage` reads `.manifold/*.json` (phase ANCHORED or later),
takes every constraint a required truth maps to, and prints `COVERED:` with the feature
files that name it in `- constraints:`, `UNCOVERED:` for the rest, and a `COVERAGE:` ratio.
Every anchored constraint SHOULD end with at least one named observable proof. The
`UNCOVERED:` list is the real verification backlog: report it rather than hiding it.
`forge seed` writes a stub feature per uncovered constraint, with `FILL:` markers that
lint refuses until you fill them from source. A malformed manifold prints
`DEGRADED: <E_PARSE|E_VALIDATE|E_LINK|E_IO|E_SCHEMA> <file>` and is skipped; with no
usable manifold the forge falls back to source-derived discovery and never aborts,
because a broken planning artifact is no reason to leave the app with no way to prove it.
Details: `references/manifold-join.md`.

## Proof tiers

A runtime drive shows that a feature worked once. Some clauses need more: that a rule
holds for every input, or for every input up to a bound. A feature can state those
clauses as a contract, and a clause can carry a stronger proof than the drive.

1. **State the contract.** Add a `## Contract` section to the feature file, one bullet
   per clause: `- C1 [pre|post|inv|trans]: <statement>`. Name each clause id in the
   feature's `## Proof` section. List what the contract takes as given in an optional
   `- trusted:` header line. The format is in `references/feature-map.md`.
2. **Read it back.** `forge contract <feature file>` prints one JSON object: `clauses`
   (`id`, `kind`, `text`), `trusted` and `sha256`, the hash of the section text.
   factory-conductor compares that section between the run base and the head, and parks
   a task whose contract changed (`contract-changed`), because a human decides whether a
   contract moves. `forge lint` fails a duplicate or skipped clause id, an empty clause,
   an unknown kind and a clause id that `## Proof` does not name.
3. **Record a tier proof.** In the generated skill's Evidence step, run
   `verify_evidence.py record --tier <proved|bounded|property> --tool <tool> --clauses C<n> --cmd "<argv>"`.
   It prints `PROOF: <tier> <path>`. Each tier accepts only the tools in its allowlist,
   and `--cmd` has to start with one of that tool's runners, because a label alone proves
   nothing. The recorder runs the command itself, in a clean checkout of HEAD. `bounded`
   and `property` also take `--mutant-patch <diff>` and `--mutant-author <verifier|forge>`:
   the mutant run has to fail with the tool's failure signature, because a check that
   tests nothing also passes. A clause with no tier record is proven at `runtime` by the
   feature's passing `evidence.json`. The tiers, the allowlist, the runners, the failure
   signatures and the exit codes are in `references/proof-tiers.md`.
4. **Scan for escape hatches.** `forge check-proof --root <repo> --base <ref> --head <ref>`
   prints `ESCAPE: <path>:<line> <token>` for each `assume(`, `admit(` or
   `#[verifier::external_body]` that the diff adds to a `.rs` file, then
   `CHECK_PROOF_RESULT: PASS` (exit 0) or `FAIL` (exit 1). Exit 2 means nothing was
   scanned. A Verus proof that leans on one of these tokens skips the hard part, so the
   evidence gate refuses it (`escape-hatch`). Run the scan before you record a `proved`
   clause.

The plan names the weakest tier each task accepts with spec-first-planning's
`[tier: ...]` and `[contract: <feature>:C<n>, ...]` hints. Under factory-conductor's
evidence gate, a clause below that tier rejects the task (`tier-below-required`), and
`conductor status` prints one `ASSURANCE:` line per feature with its weakest tier.

## Ontology cells

A spec's ontology splits a feature into cells: `<Name>.<variant> x <surface>`, such as
`Backend.s3 x reopen`. A task that covers two cells is not proven by a drive of one.

1. **Map them.** A feature file's optional `- cells: <cell>, ...` header line lists the
   cells its recipe can drive. `forge lint` fails an entry that is not a cell, a cell
   listed twice after whitespace is normalised, and a `- cells:` line with no cells,
   naming the feature file and the entry. A feature with no `- cells:` line lints as
   before. The format is in `references/feature-map.md`.
2. **Check the plan.** `forge gate-plan` compares each task's `cells` with the
   `- cells:` lines of the features the task declares, and prints
   `FAIL: <task> covers <cell>, but no feature it declares lists that cell; add the cell to the feature's cells or declare the feature that drives it`.
   A malformed `cells` value in the plan is unreadable input (exit 2). A task with no
   `cells` key gets the same findings as before.
3. **Record what was driven.** The verifier passes each cell it drove to the recorder
   with `verify_evidence.py record --cell <cell>` (repeatable); the record then carries a
   `cells` list. A cell it cannot drive gets a `--result fail` record whose `--observed`
   names that cell, so the gap shows in the record. The recorder exits 2 for a
   malformed or repeated cell, and for `--cell` with `--tier`. The generated skill's
   Evidence section says this; see `references/generated-skill.md`.

factory-conductor's evidence gate reads a record's `cells`. A record's cells are the
verifier's claim, as `--observed` is: the recorder checks their form, not that the run
drove them.

## Maintain

The full pass is in `references/maintain.md`. In short:

1. **Index hygiene.** Read `features/README.md`, glob its siblings, and fix missing,
   extra, duplicate and dead entries. `forge lint` lists each one.
2. **Source wave.** Launch one read-only subagent per feature file, concurrently. Each
   answers "how does this user-facing feature work?" from source and returns: feature
   summary / source entry points / likely drift (with citations) or none / one live
   recipe. The brief MUST forbid children to drive the app or edit files, because
   concurrent drivers corrupt shared instances and concurrent edits collide.
3. **Reconcile.** Every feature file has a returned summary before you go on. Then one
   live pass, driving every feature at least once, under the generated skill's launch
   model, with doctor before the first drive and after any failure.
4. **Triage.** Wrong description or missing entry: doc drift, fix the map. Working
   behaviour the harness cannot drive: harness gap, fix the harness. Behaviour that
   contradicts the documented intent: a product bug. Record it with
   `forge finding <verify dir> --feature <id> --expected "…" --observed "…"`. You MUST
   NOT edit the feature map to match broken behaviour, because a map rewritten to match
   a bug hides that bug from every later verifier.
5. **Guard.** `forge check-maintain <verify dir> --base <ref>` fails any feature whose
   documented behaviour (What it is, Drive it, Proof) changed while none of its source
   anchors did. Then `forge lint` again.

## Gate a plan before a run

Run this before a factory-conductor run, on the task-plan envelope, so a plan defect
shows up before any task is dispatched. `forge gate-plan <plan envelope> --root <repo>`
reads the feature map of the plan's verify skill at `--base` (default `HEAD`), uses each
task's `where` paths as its predicted diff, and prints:

- `FAIL: <task> declares <feature>, which has no feature file`;
- `FAIL: <task> will have to prove <feature> (its where touches <anchor>); declare it or narrow where`;
- `WARN: <task> has no where; touched features cannot be predicted`;
- `FAIL: <task> covers <cell>, but no feature it declares lists that cell; add the cell to the feature's cells or declare the feature that drives it`
  (see **Ontology cells**);
- a last line `GATE_PLAN: PASS (<n> findings)` or `GATE_PLAN: FAIL (<n> findings)`.

Exit 0 is PASS, 1 is FAIL, and 2 is unreadable input: a wrong `predicateType`, a stale
subject digest, a malformed task `cells` value or no feature map at `--base`. Fix every FAIL in the plan or the map, then
run it again. With `--time [--cap <s>]` it also runs each distinct verify command once,
in a temporary clone it removes afterwards, and prints a `TIME:` line per command, a
`FAIL:` for a command that does not finish inside the cap (default 600 s, the
conductor's `VERIFY_TIMEOUT`) and a `WARN:` at 80% of the cap or more. You MUST NOT
pass `--time` for a plan whose commands a human has not seen, such as an intake or idea
plan, because `--time` runs those commands on this machine. The tool refuses such a plan
with exit 2 as a backstop.

To time commands with no plan, such as the `[checked: ...]` command of a spec decision,
run `forge gate-plan --time --cmd <command>` (repeatable) in place of the plan argument.
Each command is split with shlex, as spec-first-planning splits a `[cmd: ...]` hint, and
goes through the same C6 command rule (skill-contract: `{python}` or a bare program name,
no absolute paths), `{python}` substitution, clone, cap and kill as a plan's commands.
There is no task, so the task column prints `-`: `TIME: - <seconds>s <command> (exit <n>)`.
The exit code is printed for you to read and record; a non-zero exit does not make the
run FAIL. Only a command that breaks C6 (for example `--cmd /bin/true`, an absolute
path, which is not run) or reaches the cap gives a `FAIL:` line. A `{skill_dir}` command
gets the WARN "not timed". No static check runs. `--cmd` with a plan argument, `--cmd`
without `--time`, and a `--cmd` that is empty or that shlex cannot split are unreadable
input (exit 2).

gate-plan approves nothing and blocks nothing: a PASS is no approval of the plan, and no
tool refuses a run on its result. Its limits: `where` is a prediction, anchors that a
task adds at its own head are invisible to it, and a timing is a lower bound, because the
task's own code does not exist yet. Every finding line, exit cause and limit is in
`references/gate-plan.md`.

## Deliverable

A **verify skill report**: the verify skill path, `LINT_RESULT: PASS`, the features
mapped and which are `proven` (with the commit), the live run's evidence paths, the
Manifold `COVERAGE:` line with every `UNCOVERED:` constraint listed, each contract clause
with the tier it is proven at and its record path, the cold-run result,
and, in maintain mode, the outcome (clean, changed or blocked), each drift fix and each
product-bug finding path.

**Output style.** Write reports and explanations for the user in about 80% ASD-STE100 Simplified Technical English. Use short sentences, common words, active voice and one action per step. This style is for prose to the user, not for the code, prompts or files that this skill makes.

## Verify

Before reporting, re-run `forge lint <verify dir>` (and `forge check-maintain` in
maintain mode) and confirm that each evidence path you name exists and that its
`evidence.json` records the commit you drove. A generated skill whose lint passes but
whose live run you did not perform is a draft: say so.

## What the evidence is worth

`verify_evidence.py` reads the commit from git, never from a flag, and pins every
artifact by sha256. That binds a record to a head and makes an after-the-fact edit
visible. It does not stop an agent with a shell from forging a record by hand, so
factory-conductor also requires that the recording verifier is not the agent that wrote
the code, and merging to the default branch stays with a human. The same holds for
`--cell`: a record's cells are the verifier's claim, as `--observed` is. The evidence format and
how the conductor checks it: `references/evidence.md`.
Proof tiers, tool failure signatures and mutant records: `references/proof-tiers.md`.

## Under a workflow file

When spec-first-planning's `workflow.py next` names this skill in a `NEXT:` line, the workflow line wins where it and this skill differ, because the workflow checks the repository state for the whole factory run. Its verify-skill and gate-plan steps run this skill's lint and gate-plan themselves, and
they stop with `STOP: checker-missing` when this skill is not installed.

## Boundaries

- **Not the verifier.** The generated `verify-<app>` skill drives the app; this skill
  writes and maintains it.
- **Not a test generator.** Characterisation tests are test-safety-net's job, and CI
  rails are verifier-installer's. Tests passing is not what this proves.
- **Not a planner.** Which features a task has to prove comes from spec-first-planning;
  this skill only makes sure there is a way to prove them.
