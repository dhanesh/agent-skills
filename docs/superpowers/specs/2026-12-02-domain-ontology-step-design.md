# Design: a domain-ontology step for the factory

Status: draft for owner approval. Date: 2026-12-02.
Evidence: `docs/research/2026-12-02-ontology-evidence/README.md`.
Talk: Frank Coyle, "Ontologies as Guardrails for Agents" (youtu.be/438fSpJ-FjE).

## Intent

Logic bugs in our past projects came from words that two parties read differently, and
from rules that a spec stated but nothing enforced. Examples: "insertion order" in
graph_d, "role" in phronesis, "401" in albauth, "delivery id" in mockstar, and the
capability matrix in ubilink. In all five projects, these bugs appeared when a concept got
a second variant: a second backend, proxy, principal kind, tenant or adapter.

The step makes the planner fix those words and rules *before* the factory builds, and it
ties each rule to a check. Phase 2 lets an incident autopsy name the rule that broke, or
the rule that was missing, so the ontology learns from incidents.

Success: the planted gaps from the five projects are caught at spec time (model-free A/B),
and repeated model runs of the planner name the same terms and variants more often (manual
protocol). We expect a narrow win, not a broad one: about one bug in three is of this kind.

## Goals

- G1. When a spec touches a concept with two or more variants, the spec states the terms,
  the variant set and its completeness matrix, and the invariants.
- G2. Every invariant and every cell of the matrix traces to a requirement that has a
  runnable criterion. A rule with no check fails the lint.
- G3. A term that an external standard owns cites the standard and its conformance suite,
  if one exists.
- G4. A spec with no variant set pays almost nothing: one line (`- none`).
- G5 (phase 2). Each post-mortem names the ontology rule that broke, proposes the rule that
  was missing, or says why no rule applies (category 4 or 5).
- G6 (phase 2). The repo keeps a durable `docs/ontology.md`. Specs import terms from it.
  Changes to it need the owner's approval.

## Non-goals

- OWL reasoning (transitive, inverse, `sameAs`), RDF, SHACL or SPARQL libraries. No bug in
  the evidence needed them, and they break the stdlib-only house style.
- Checks that a requirement's free text uses each term "correctly". That is a judgment.
  The gate stays model-free.
- Generated validators or property tests. The step creates verify tasks; the executor
  writes the tests.
- Domain classes in `world-model-ledger`, and term mining from `ops-intake`.

## Anti-goals (failure even if it works)

- Ceremony on single-variant specs.
- A glossary that no check enforces (phronesis and albauth already had such rules in
  their specs).
- An agent that changes the durable ontology without the owner's approval. A wrong rule
  that is enforced with confidence is worse than no rule.

## Approaches considered

1. **Variant-triggered ontology section in `spec-first-planning`, with checks.** Chosen
   (phase 1).
2. **Approach 1, plus autopsy feedback in `bug-autopsy` and a durable repo ontology.**
   Chosen as phase 2.
3. **A full ontology layer** (OWL-style reasoning, or RDF/SHACL through uv). Rejected: no
   evidence of need, and it breaks the house style.

The owner chose "1 then 2" on 2026-12-02.

## Phase 1: `spec-first-planning` (version 2.9.0)

### Spec grammar (added to `references/spec-format.md`)

A new section, `## Ontology`. It holds either the single bullet `- none`, or these bullets:

- `- TERM <Name>: <definition> (identity: <key or n/a>; values: <v1 | v2 | ...>; standard: <citation or none>)`
  `values:` is optional. When it is present, the values are disjoint: there must be two or
  more, and no value may repeat.
- `- VARSET <Name>: <variant>, <variant>[, ...] over <surface>, <surface>[, ...]`
  This declares a completeness matrix: each variant on each surface. A VARSET needs two or
  more variants and one or more surfaces. `<Name>` must be a TERM.
- `- NA <Name>.<variant> x <surface>: <reason>`. This marks a cell that does not apply, with
  a reason.
- `- INV<n>: <statement> (terms: <Name>, ...; kind: <identity|cardinality|disjoint|order|ownership|completeness>; reqs: R<k>, ...)`
- `- STD <Name>: <standard> (suite: <conformance suite or none>)`. `<Name>` must be a TERM.

A requirement covers matrix cells with a new hint:
`[covers: <Name>.<variant> x <surface>, ...]`. The hint is stripped from the task title,
like `[where: ...]`.

### Lint rules (`assets/spec_lint.py`)

| # | Rule | Failure it catches |
|---|---|---|
| O1 | Bullet grammar as above. IDs `INV1..INVn` with no gaps. Names are unique. | An ontology that the tools cannot parse |
| O2 | Every name in `terms:`, `VARSET`, `STD`, `NA` and `[covers: ...]` is a TERM. Every variant and surface named in a hint or `NA` is in its VARSET. | Undefined term (category 1) |
| O3 | Every matrix cell is covered by one or more `[covers: ...]` hints, or has exactly one `NA` line. No cell is both covered and `NA`. | Completeness gap (category 3) |
| O4 | Every INV names one or more known requirements in `reqs:`. Rule 5 already forces a criterion on each of them. | A rule with no check (the phronesis/albauth pattern) |
| O5 | A TERM with `values:` has two or more distinct values. | Overlapping values (mockstar `success` versus "will retry") |

When it applies: a spec with no `## Ontology` section gets a `WARN` line in every mode,
including `--unattended`. A section that exists but breaks O1 to O5 fails in every mode.
The reason: no lint can see whether a change has a second variant, so the planner prompt
carries the trigger, and a hard fail on a missing section would break every factory run
and fixture that exists today. Phase 1 therefore also updates the planner prompt in
`factory-pipeline/assets/pipeline.py` (`PLANNER_PROMPT`) to ask for the section. The
pipeline fixtures stay valid, because a missing section is only a warning.

The planner step: in **Constrain**, the planner asks "does this change add or touch a
concept with two or more kinds? (backends, adapters, proxies, principal kinds, tenants,
providers, entry points, config surfaces)". If no, it writes `- none`. If yes, it writes
the TERM, VARSET, INV and STD bullets, and then the requirements that cover them.

### Task derivation (`assets/spec_to_tasks.py`)

- `[covers: ...]` is stripped from the title. The covered cells are added to the task's
  verify text, so the reviewer sees which cells the task must prove.
- No change to the task-plan envelope schema in phase 1. The covered cells go only into the
  `verify` text.

### Eval and A/B

- `eval/run_eval.py`: positive and negative fixtures for O1 to O5. Required negative
  fixtures: a missing cell, a cell that is both covered and `NA`, an INV with no `reqs:`,
  an undefined term in `[covers:]`, a single-value `values:`, and an unattended spec with
  no `## Ontology` section.
- `make ab-validate`: one row per historical gap. Each fixture is a small spec that
  reproduces the gap before the fix:
  1. graph_d: per-node order on two backends, with no cell for the file backend after reopen.
  2. phronesis: Principal kinds (session, key) over surfaces (`/mcp`, `/api/pages`), with
     one cell missing.
  3. ubilink: Capability over Adapter, claimed with no adapter.
  4. albauth: Proxy kinds over "no-session answer" and "session cookie", ALB only.
  5. mockstar: Delivery identity, with an INV that has no `reqs:`.

  Every row runs in light mode with the section present. A row tests the *check*, given
  the declaration: no lint can see a variant that nobody declared. So the albauth case
  ("ALB was the only proxy") is not an A/B row; only the manual model eval can measure
  whether the planner notices the second proxy. Rows 1-3 and 5 trip O3 (a missing cell)
  or O4 (an INV with no `reqs:`). Row 4 becomes: albauth with two proxy kinds declared and
  the oauth2-proxy "session cookie" cell missing (O3).

  Baseline (no rule): the lint passes all five. Head: the lint fails each one with the
  expected rule, and the corrected fixtures pass. Use a new `SINCE_ONTOLOGY_STEP` constant.
- Manual model protocol, written to `docs/spec-first-planning/<date>-ontology-model-eval.md`,
  in the shape of the LSC-4 typed-state eval: five fuzzy requests rebuilt from the five
  projects, two blinded arms (2.8.1 and 2.9.0), three runs per arm, two model tiers, and a
  fresh blind judge for each artifact. Measure: (a) whether the spec surfaces the historical
  gap, (b) agreement between runs on TERM and VARSET names and variants (Jaccard), and (c)
  cost (spec length). Regression: the existing planning assertions still hold.

## Phase 2: `bug-autopsy` and a durable ontology

- `references/postmortem-template.md` gets a `## Ontology` section with exactly one of:
  - `- Broke: <INV id or TERM name> (<spec or docs/ontology.md path>)`
  - `- Missing: <a proposed TERM, VARSET or INV bullet in the phase 1 grammar>`
  - `- None: <4|5> — <reason>`, where 4 is "an external standard or third-party
    contract" and 5 is "an ordinary bug". `references/five-whys.md` defines the two.
- `assets/postmortem_lint.py` enforces that the section exists, holds exactly one of the
  three forms, that a `Missing:` bullet parses with the phase 1 grammar (shared code,
  vendored like `contract_check.py`), and that `None:` names 4 or 5. It checks the form
  only: it does not open the file that a `Broke:` bullet names.
- Durable ontology: `docs/ontology.md` in the target repo, with the phase 1 bullets. The
  autopsy does not write to it: the `Missing:` proposal stays in the post-mortem. A small
  stdlib tool lists the open proposals from the post-mortems, and only the owner copies a
  proposal into `docs/ontology.md`. So bug-autopsy still writes only its own report.
- `spec_lint.py --ontology <file>`: a spec may write `- USE <Name>` to import a TERM, or
  `- USE <Name>: <variants> over <surfaces>` to import a subset of a VARSET. O3 applies
  only to the cells of that subset, so a large durable matrix does not force every cell
  on every spec. `## Proposed` bullets cannot be imported.
- This reverses the "bug-autopsy stays unguarded" verdict in `docs/ontology-guardrails.md`.
  The reason: an autopsy's conclusion now feeds state that later specs rely on. Phase 2
  updates that doc.
- Phase 2 gets its own A/B rows and eval fixtures, and an update to the skill graph (a new
  edge from bug-autopsy to spec-first-planning through `docs/ontology.md`).

## Final step: documentation audit (after phase 2)

The owner asked for this on 2026-12-02 as the last activity of this work.

- Read every `<skill>/SKILL.md`, every `<skill>/README.md` and the root `README.md`.
- For each skill, check that it calls or hands off to the skills it needs to succeed. For
  example, a planner that hands off to an executor, or an autopsy that feeds the ontology.
  Report each missing call, and each call to a skill that does not exist.
- Check that the "who calls whom" mermaid diagrams match the real calls. The
  `skill-graph` gate checks drift between `docs/skill-graph/graph.json` and the READMEs.
  It cannot see a call that nobody added to `graph.json`, so a human-style read is needed.
- Fix what is wrong: edit `graph.json` and run `make skill-graph`, and fix the SKILL.md or
  README text. Then run `make skill-graph-check` and `make gate`.
- Write the findings to `docs/skill-graph/<date>-audit.md`.

## Calls the builder may make

- The exact wording of messages, helper names, and how the grammar parser is organised.
- Fixture file layout under each skill's `eval/` and `assets/`.
- Whether the shared grammar parser for phase 2 is vendored or imported, if `make gate`
  stays green.

## Calls made by the designer (the owner can override)

- The section is required only under `--unattended`, and gives a WARN otherwise.
- The phase 1 grammar lives inside the spec. The durable repo file comes in phase 2.
- No change to the envelope schema in phase 1.
- The version is 2.9.0, a minor bump, because older specs still pass outside unattended mode.
