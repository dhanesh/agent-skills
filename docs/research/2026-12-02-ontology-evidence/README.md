# Would a domain-ontology step have caught our past bugs? (2026-12-02)

Question: before the factory builds, should a spec fix a domain ontology (term
definitions, typed relations, invariants) and enforce it in planning, build checks and
incident analysis? This note records the evidence from five past projects.

Input: Frank Coyle, "Ontologies as Guardrails for Agents" (AI Engineer, 2026,
youtu.be/438fSpJ-FjE). It is the second talk by Coyle that this repo uses. The first one is
in `docs/ontology-guardrails.md`.

## Method

- graph_d: the lead read the session transcript, the run 2 spec and `docs/decisions.md`.
- phronesis, ubilink, albauth, mockstar: one read-only subagent each, with the same brief.
  Sources were git history, fix commits, PRs and issues, decision docs and, for phronesis,
  the session transcript.
- Each bug goes into one category:
  1. Undefined or ambiguous term
  2. Relation or invariant violated, or checked in the wrong order
  3. Completeness gap ("every kind of X has a Y" does not hold)
  4. Nonconformance to an external standard or third-party contract
  5. Ordinary bug (platform, CI, concurrency, config): an ontology does not help
- Limits: the agents picked the *most informative* bugs, so categories 1-3 are
  over-represented. Categories come from commit and PR text. Nobody reproduced a bug.
  Where Jev classified, confidence was often below 0.6.

## Counts (selected bugs)

| Project | Bugs | Cat 1 | Cat 2 | Cat 3 | Cat 4 | Cat 5 |
|---|---|---|---|---|---|---|
| graph_d | 5 | 2 | 1 | 1 | 1 | 0 |
| phronesis | 10 | 2 | 2 | 2 | 2 | 2 |
| ubilink | 17 | 2 | 4 | 4 | 2 | 5 |
| albauth | 12 | 3 | 1 | 2 | 1 | 5 |
| mockstar (+ consumer) | 11 | 3 | 3 | 1 | 1 | 3 |
| **Total** | **55** | **12** | **11** | **10** | **7** | **15** |

Unselected base rate, from mockstar's 26 issues classified by title: cat 1-3 = 9,
cat 4 = 5, cat 5 = 12. So in an ordinary history, about one bug in three fits.

## Strongest example per project

- **graph_d:** "insertion order" had no definition that held on every backend. A parity
  test found three differences during build. Decision D14 defined the order afterwards.
- **phronesis:** three role vocabularies for one concept (`users.role`, key scope, docs).
  A viewer could write pages. `docs/roles.md` lines 97-106 rebuilt the ontology after the fact.
- **ubilink:** the hand-written capability matrix drifted from the adapter registry in
  both directions (PR #11). The regression test is the invariant "nothing is claimed
  without an adapter".
- **albauth:** "401" and "session cookie" had no definition per proxy kind. ALB was the
  hidden default. Two fixes went in opposite directions (`7c919af`, then D3).
- **mockstar:** "delivery id" had no identity rule. All webhooks from one request had the
  same id, so receivers that dedupe dropped them (#59).

## Patterns

1. **Completeness over a set of variants is the most frequent fit** (all five projects).
   Examples: every backend, adapter, proxy kind, principal kind, tenant, entry point or
   config surface. A build check can test this mechanically.
2. **Identity and disjoint values.** Examples: delivery id, Bear note id, session-cookie
   family, `success` versus "will retry", what a 401 means.
3. **The value starts at the second variant.** Each category 1-3 bug appeared when a
   second backend, proxy, principal kind or tenant was added. A spec for one variant
   encodes the hidden default (albauth).
4. **Invariants that a spec stated but nothing enforced** (phronesis, albauth). A glossary
   alone does not help. Each rule needs a check that enforces it.
5. **External standards beat a home-made vocabulary** (OAuth 2.1, RFC 6749, RFC 8089, the
   openCypher TCK, the webhook specs of each provider). Bind the term to the standard and
   reuse the conformance suite of that standard.
6. **Facts about the other side** (an export that does not exist, CLI parsing) are caught
   by type checks, contract tests and smoke runs, not by a glossary.
7. **Most category 1-3 bugs were found by driving the real app.** An ontology can tell the
   verifier which matrix to probe (variant x surface).

## No evidence found for

OWL transitive, inverse or `sameAs` reasoning. ubilink already enforces backlink symmetry
with a UNIQUE pair constraint. No project had a bug that these features would catch.
