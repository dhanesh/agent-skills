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
