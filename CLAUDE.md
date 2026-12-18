# Working in this repo (agent guide)

This is a personal collection of **Agent Skills** — self-contained capability packs installed
into Claude Code / compatible agents via the [`skills`](https://www.npmjs.com/package/skills)
CLI (`npx skills add dhanesh/agent-skills --skill <name>`). Each skill is one top-level
directory containing a `SKILL.md`. This file tells an agent how to work here safely.

## The one command that matters: `make gate`

`make gate` is the verify→repair loop for this repo. **Run it before committing** and expect it
green. It runs every check against every skill and reports at the end — it does
**not** stop at the first failure, so one broken skill still tells you about the
others. (`make gate-skill SKILL=<dir>` *is* fail-fast: it stops at the first
failing check for that one skill.) The checks:

| Check | Script | Enforces |
|---|---|---|
| Structure/frontmatter | `scripts/gates/validate-skill.sh` | `SKILL.md`+`README.md` exist; `name` (kebab-case, ≤64) + `description` (≤1024); **no dangling** `references/`,`assets/`,`scripts/` paths; template↔`PARAMETERS.md` bijection |
| Metadata standard | `scripts/gates/frontmatter-standard.sh` | frontmatter carries `license`, `compatibility`, and `metadata` (`author`/`version`/`tags`) |
| Secrets/leaks | `scripts/gates/scan-leaks.sh` | no secrets, keys, or denylisted content |
| Prompt quality | `scripts/gates/prompting-playbook.sh` | "The Prompting Playbook" conventions (see `docs/prompting-playbook.md`), including **PP-5** (advisory; hard under `--strict`): every `never`/`always`/`MUST NOT` directive states its reason in its sentence or the next, hedges no longer count; and **PP-7**: every SKILL.md declares BCP 14 (RFC 2119/8174) and uses only `MUST`/`MUST NOT`/`SHOULD`/`SHOULD NOT`/`MAY` in capitals (whether keywords sit only on hard rules is item 7 of the agent review checklist in `docs/prompting-playbook.md`) |
| Install replay | `scripts/gates/dry-run-replay.sh` | for skills with a `PARAMETERS.md` |
| Asset paths | `scripts/gates/asset-paths.sh` | no skill-relative helper invocation in `SKILL.md` — agents run from the *target repo*, so `python3 assets/x.py` never resolves for them; use `"$SKILL_DIR/assets/x.py"` |
| Python interpreter | `scripts/gates/python-interpreter.sh` | every SKILL.md that runs Python (in its body or `references/`) carries the shared 'Python interpreter' rule byte-for-byte (whitespace-insensitive), placed before the first command in SKILL.md, so every skill finds Python the same way |
| skill-contract | `scripts/gates/skill-contract.sh` | commandments 1–2 of [`docs/skill-contract/SPEC.md`](docs/skill-contract/SPEC.md) on **every** skill: frontmatter keys stay inside the Agent Skills allowed set, the `skill-contract` opt-in and the `## Contract` block come together or not at all, and an adopter's `assets/contract_check.py` is byte-identical to the reference (fix drift with `make contract-vendor`). `make contract` runs the reference checker's conformance vectors and the end-to-end handoff once per `make gate` |
| README catalog | `scripts/gates/readme-catalog.sh` | the root `README.md` lists **every** skill (an `npx skills add … --skill <name>` install line **and** a Skills-table row) and nothing that isn't one — runs once per `make gate`, `make readme` alone. A new skill isn't shipped until it's in the catalog |
| Skill graph | `scripts/gates/skill-graph.sh` | the "who calls whom" mermaid diagrams in the root `README.md` and in every `<skill>/README.md` (between `<!-- skill-graph:start -->` and `<!-- skill-graph:end -->`) match what `scripts/gates/skill_graph.py` renders from `docs/skill-graph/graph.json`; every skill dir is a graph node and every node is a skill; every edge's evidence `quote` occurs exactly once in its `file`, on a line that names the other skill, and every node's `use_when` quote occurs exactly once in its SKILL.md, on a line that says "use when" (a line that moves or is rewrapped still passes); the contract edges equal the skills' `json skill-contract` provides/consumes pairs — runs once per `make gate`, `make skill-graph-check` alone. Change who calls whom in `graph.json`, then run `make skill-graph` to regenerate the blocks |
| Factory status table | `scripts/gates/factory_status.py` | the root `README.md` stage table ("Which skills cover which stage") uses only the five statuses of its rubric, and every row that is not `covered` names its limits after "Limits:". Each limit item (items are separated by `;`) starts with exactly one tag, `[decision]`, `[trust]` or `[open]`, and a row whose items are all `[decision]` must be `covered`. It fails when it cannot find the table — runs once per `make gate`, `make factory-status` alone |
| BCP 14 register | `scripts/gates/bcp14-registry.sh` | every capitalised MUST/SHOULD/MAY in a `SKILL.md` has a row in `docs/rfc2119/2026-09-19-classification.md` at the level the text uses (rows match on sentence text, not line number), every skill has a register section, and no `SKILL.md` prose uses a lowercase "must" or "shall" — runs once per `make gate`, `make bcp14` alone. Changing a keyword sentence means changing its row |
| Gate self-tests | `scripts/gates/test_gates.sh` | the gate scripts themselves: a planted secret per `scan-leaks` detector, the description-length check, `run-eval`'s verdict/exit agreement, `dry-run-replay`, bijection, dangling paths, the `factory_status.py` refusals, the `ab-validate` row lifecycle, the `ab-report` unit suite (`scripts/test_ab_report.py`), the `check_dropped_rows.py` suite and the `install-factory.sh` suite |
| **Unit tests** | `*/assets/test_*.py` | each skill's stdlib test suite (offline, deterministic) |
| **Shell suites** | `*/assets/test_*.sh` | each shell suite marked `# gate: offline`. Every `test_*.sh` **must** carry a `# gate:` marker — `offline` (runs here) or `integration` (excluded); an unmarked suite **fails** the gate rather than silently skipping |
| **Outcome eval** | `scripts/gates/run-eval.sh` → `*/eval/run_eval.py` | each skill ships an eval per `docs/eval-standard.md`. The gate mechanically enforces the parts it can: the eval **exists**, its final `EVAL_RESULT:` line and its exit status **agree**, and it finishes inside `EVAL_TIMEOUT` (120s). The rest of the standard — stdlib-only, offline, no repo writes, and **negative fixtures** — is a contract you uphold in review, not something the gate can see. **Missing eval fails the gate.** |

CI (`.github/workflows/skill-gates.yml`) runs `make gate` on every PR and push to `main`, so a
green PR check means all of the above passed.

CI runs the gate as parallel shards with the same checks: the repo-wide checks
(`make gate GATE_SKILLS=`), one shard for each heavy skill, and one for every other skill
(`make gate GATE_REPO=0 GATE_SKILLS="<names>"`). A plain `make gate` still runs everything.
A name in `GATE_SKILLS` that is not a skill fails the gate.

Handy targets:

```bash
make gate                       # everything, all skills (what CI runs)
make gate-skill SKILL=<dir>     # one skill, all checks incl. its unit tests + eval
make test                       # just the unit suites (Python + offline shell)
make test-integration           # the `# gate: integration` shell suites (needs bunx/network, optional docker)
make eval                       # just the outcome evals (docs/eval-standard.md)
make frontmatter                # just the metadata-standard check
make bcp14                      # just the BCP 14 register check
make factory-status             # just the README stage-table check
make skill-graph                # regenerate the README call-graph diagrams from docs/skill-graph/graph.json
make skill-graph-check          # just the call-graph check
make ste                        # advisory 80% STE hints on changed .md files (docs/writing-style.md); never fails
make contract                   # skill-contract: reference checker vectors + end-to-end handoff
make contract-vendor            # copy the reference checker into every adopting skill
make playbook PLAYBOOK_FLAGS=--strict   # promote the advisories (PP-5, PP-6, PP-7 unused-declaration) to hard failures; fails a fresh repo2skill scaffold by design
make ab-validate [BASE=<ref>]   # behavioural A/B vs a baseline commit (see below)
make ab-validate ONLY=<skill>   # only the checks and rows of one skill: a quick look, not the full gate
make ab-report [BASE=<ref>]     # the same A/B, plus a per-skill improvement report in docs/ab-reports/
make ab-monitor-record          # save the A/B WORSE/UNPROVEN rows and spec-survey lines (run start)
make ab-monitor                 # report only rows and survey lines that are new since then (see below)
make list-skills
```

## Proving a change is an *improvement*: `make ab-validate`

`make gate` proves the tree is self-consistent. It cannot prove a change made anything
**better** — a green gate is equally consistent with a no-op. `scripts/ab-validate.py`
closes that: it checks a baseline ref into a temp worktree and runs identical fixtures
through both trees, classifying each dimension as **IMPROVED** (a claimed delta that
actually moved), **HELD** (behaviour deliberately unchanged — a regression guard),
**HELD\*** (a delta proven in an earlier change and still intact), **WORSE**, or
**UNPROVEN** (a claimed delta whose numbers did *not* move). `WORSE` and `UNPROVEN`
both fail. `UNPROVEN` exists so a held guard can never be counted as a win, and so a
"fix" that changes no measurement is caught rather than celebrated.

**The baseline is the merge base with `origin/main`** (or `main`), so a bare
`make ab-validate` always measures *the branch under review*. Override it with
`make ab-validate BASE=<ref>`.

**Adding a row:** pass `since=<a commit in the change that introduces it>` — use one of
the `SINCE_*` constants at the top of the script, adding a new one per campaign. While
that commit is outside the baseline your row is a live claim and must move the numbers.
Once it merges it becomes `HELD*`: a standing regression guard that fails if the
measurement moves at all. That is what lets one corpus accumulate across campaigns
without either re-litigating settled work or silently dropping it — and it is why the
merge-base default does not break the command the moment a change lands.

It is **not** part of `make gate` (it needs a baseline commit in the clone, and SKIPs
cleanly without one — including when there is no `main` to merge-base against). Run it
before merging a behavioural change, and **add rows when you add a guardrail** — a new
rule with no A/B row is a claim nobody measured.

Two honest limits, both worth respecting:

- It measures *code* behaviour. For a **prompt-only** skill it can only check artifacts
  (does the template carry the slot?), never whether guidance changes what a model
  builds. That needs model runs, which per `docs/eval-standard.md` stay a **manual,
  documented protocol** (gate evals are model-free) — recorded under
  `docs/<skill>/<date>-*.md`. See
  `docs/crafting-self-prompting-loops/2026-07-27-typed-state-model-eval.md` for the
  shape: blinded arms, fresh-context judge, delta **and** regression assertions.
- A fixture only proves what it actually exercises. When a probe shows no delta,
  suspect the probe before crediting the change — one row in the corpus is labelled
  `NOT a win` precisely because the baseline already handled that case.

### One skill only: `--only <skill>`

A full run takes minutes. `scripts/ab-validate.py --only <skill>` (or
`make ab-validate ONLY=<skill>`) runs only the check functions that the
`CHECK_LABELS` constant in the script maps to that skill. It prints only the rows
labelled with that skill, or with that skill and a bracketed qualifier. Its output
ends with the usual summary line, then `AB_SUBSET: <skill> (not the full gate)`, then
`AB_RESULT:`. It is a quick look, not the gate: `make ab-monitor` refuses its output.

- An unknown skill exits 2 with a usage line and the list of valid names.
- `--only` with `--report-dir` exits 2: a report needs every row.
- When you add a check function, add its entry to `CHECK_LABELS` with every row label
  it emits. `scripts/test_ab_only.py` fails when a `row(` label in a function's source
  is not in its entry. A full run prints
  `MAP: <check function> emits <label>, which its map entry lacks; add it to the map`
  for each label a function emits that its entry lacks, and ends with `AB_RESULT: FAIL`.

### Recording the result: `make ab-report`

`make ab-validate` prints its verdicts and forgets them. `make ab-report` runs the same
A/B and writes a report for the skills that the branch changes, to
`docs/ab-reports/<date>-<branch>.md`. For each changed skill the report gives:

- every A/B row that names the skill, with the base and head values and the mark;
- the skill's outcome eval on both arms (`EVAL_RESULT: ... (k/n checks)`);
- one verdict: `improved`, `held`, `not measured` or `worse`.

`not measured` means that the branch changed the skill, but no A/B row names it. That is
a gap: add a row, or say in the PR body why the change has no behaviour to measure (a
docs-only change, for example). A report also counts the marks of every other row, so a
regression outside the changed skills is visible. The command rebuilds
`docs/ab-reports/README.md`, which lists every report per skill: the history of how each
skill changed. Run it before you merge a behavioural change, and commit the report with
the change. A second run on the same branch and day replaces that report.

The row label is the first argument of `row(...)`. Use the skill's directory name, so
that the report can find the row. Put a qualifier in brackets after it when you need one
(`skill-contract (release)`).

### Watching a run: `make ab-monitor`

A long run merges many changes. `make ab-monitor-record` saves a start state: the
WORSE and UNPROVEN rows of one ab-validate output, the five counts of its summary line,
and the `SURVEY:` lines of the spec survey (`spec_lint.py --survey --unattended .`).
After each merge, `make ab-monitor` compares a new pair of outputs with that state.
It prints `MONITOR: new <WORSE|UNPROVEN> <label> :: <row name>` for each new row and
`MONITOR: new survey <line>` for each new survey line. A row that the state holds with a
different mark prints the same line, ending in `(was <old mark>)`, and counts as new.
Then it prints
`MONITOR_RESULT: <n> new (<summary line>)`. A row is keyed by its section label and its
row name. The counts come from the summary line, not from words in the notes.

- Exit 0: nothing is new. Exit 3: something is new; fix it or ask the owner before the
  next merge.
- Exit 2: a usage error, a missing state file, an output with no summary line, or the
  output of an `--only` run (it has an `AB_SUBSET:` line). Run a full ab-validate.
- Without `AB_OUTPUT=<file>` the target runs a full ab-validate, which takes minutes.
  Pass a saved output with `AB_OUTPUT=<file>` and `SURVEY_OUTPUT=<file>`. The state file
  is `AB_MONITOR_STATE` (default `.skill-contract/runs/ab-monitor-state.json`).

## The benchmark harness: `scripts/bench/`

`scripts/bench/` is the first-run benchmark harness. Every script in it uses only the Python
standard library. `stats.py` computes the stop-rule statistic: the task-stratified
difference between two arms and its permutation p-value. `scripted_user.py` answers an
agent's questions from fixed rules. `bench.py stage` writes the factory skills at a ref
into a blind variant folder. `bench.py prepare` makes a task's workdir outside the
repository, and `bench.py check` grades a solution. Each task is a folder
`tasks/<id>/`: its prompt, a fixture, hidden checks, and a good and a bad solution.
`bench.py run` starts one session of a task in one arm. It gives the session an isolated
home and a session budget of at most $10 (`--max-budget-usd`), then grades the solution
and writes one `run.json`. `bench.py collect` turns the run records into the results file
that `stats.py` reads. It reports every void run, and it exits 3 when a run is void.
`bench.py elicit` scores only the first question round of a task with a `gaps.json`: the
share of planted gaps that the agent's questions ask for (`elicit.py`).

No test and no gate runs a model or opens a network connection. Every test that starts a
session uses the fake claude (`fake_claude.py`) and the `gh` shim. No test runs the real
`claude` or `gh`.
`scripts/gates/test_gates.sh` runs the fourteen bench suites, `scripts/bench/test_bench.py`
included, so `make gate` fails when a hidden check stops telling the good solution from
the bad one. The first real run uses the real `claude` and spends money, so it is the
owner's spike: only the owner starts it. The owner works through the "Spike checks" list
in the README first. Read `scripts/bench/README.md` for the detail.

## Anatomy of a skill

```
<skill>/
  SKILL.md         # the agent-facing prompt: frontmatter (name, description, license,
                   #   compatibility, metadata) + body
  README.md        # human-facing overview (required)
  references/      # progressive-disclosure detail the SKILL.md links to
  assets/          # scripts, templates, test suites the skill ships
  eval/            # run_eval.py — the skill's outcome eval (required, hard gate;
                   #   contract in docs/eval-standard.md)
  scripts/         # installer / tooling (e.g. install.sh)
```

Conventions worth honoring (the gate enforces the mechanical ones; these are the intent):

- **SKILL.md is a reusable prompt.** Keep it a structured, debuggable control surface: labeled
  `## ` sections, ordered steps, a named output/deliverable, and a verify step. Offload detail
  to `references/` rather than bloating the body. See `docs/prompting-playbook.md`.
- **Every `references/`/`assets/`/`scripts/` path you mention in SKILL.md must exist** — the
  validate gate fails on dangling references.
- **`PARAMETERS.md` is reserved** for template-placeholder bijection (a `PARAMETERS.md` with no
  `assets/templates/` fails the gate). To document a skill's flags/parameters, use a
  `references/parameters.md` instead.
- **No secrets** anywhere; **stdlib-only** Python is the house style for shipped tooling (no
  pip, no network at install time) — mirror the surrounding skill's idioms.

## Adding or changing a skill

1. Create/edit under `<skill>/` following the anatomy above (the `repo2skill` skill
   scaffolds a gate-passing skeleton for you).
2. If it ships code, add a `assets/test_*.py` stdlib suite (it becomes part of `make gate`).
   A shell suite (`assets/test_*.sh`) works too, but must declare `# gate: offline` or
   `# gate: integration` on its own line — the gate fails an unmarked one, so a suite can
   never end up shipped-but-never-run.
3. Add/update the skill's `eval/run_eval.py` outcome eval per `docs/eval-standard.md`
   (required for every skill; negative fixtures mandatory).
4. Update the "who calls whom" diagrams, every time. Do this when you add a skill, and
   when a change alters what the diagrams show: a call, handoff, contract envelope or
   optional use that is new or removed, a different "when" trigger or "why" reason, or a
   different entry-point role or stage. Edit `docs/skill-graph/graph.json` (the edge with
   its evidence, and the node's role, stage, "Start here if" and `use_when`), then run
   `make skill-graph` and `make skill-graph-check`. Each evidence item is a `file` and a
   short verbatim `quote` (6 to 15 words) from a line that names the other skill. A
   node's `use_when` is a `file` (its own SKILL.md) and a `quote` from the line that
   says "Use when". Each quote must occur only once in its file, and it must start and
   end on whole words. A line that only moves or is rewrapped needs no change. The gate
   catches only drift between `graph.json` and the READMEs, and quotes that were
   removed, edited or no longer name the other skill or say "use when". It cannot see a new call that
   nobody added to `graph.json`. A new quote is not enough when the meaning changed. If
   the diagrams do not change, say so in the PR body.
5. `make gate-skill SKILL=<dir>` until green, then `make gate` for the whole repo.
6. Commit on a branch and open a PR (CI runs `make gate`). Fill in the PR template,
   including the semantic-review checklist for any SKILL.md you touched.

## Writing for humans: 80% STE

Write all text for people about 80% of the way to ASD-STE100 Simplified Technical
English. This covers specs, plans, PR bodies, reports, READMEs and `references/` files
that you write or change. Use short sentences, common words and active voice. Put one
action in each instruction. Do not use Latin abbreviations. The rules, scope and
cautions are in [`docs/writing-style.md`](docs/writing-style.md).

Do not rewrite SKILL.md prompt bodies into STE. Capitalised BCP 14 keywords stay as
defined terms. Run `make ste` for advisory hints on the Markdown files that you changed.

## Sibling skills for auditing this kind of work

- `agent-ready-rails` — is a repo ready for coding agents?
- `base-in-reality` — are the codebase's claims true against authoritative sources?
- `crafting-self-prompting-loops` — is a single agent loop sound?
