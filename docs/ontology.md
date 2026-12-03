# Ontology

The durable ontology for this repository. Only the owner changes this file. A spec imports
a term from it with `- USE <Name>` and `spec_lint.py --ontology docs/ontology.md`. The
grammar is in `spec-first-planning/references/spec-format.md` ("Ontology section").

- TERM PlanKind: where a task plan came from, which decides whether gate-plan may run its commands (identity: n/a; values: plain | intake | idea; standard: none)
- VARSET PlanKind: plain, intake, idea over static, timed
- TERM ProofTier: the strength of a proof record for a contract clause (identity: n/a; values: proved | bounded | property | runtime; standard: none)

## Proposed

bug-autopsy `Missing:` proposals wait here until the owner accepts one. A name under this
heading cannot be imported.
