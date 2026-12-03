# Spec: <feature name — one line>

## Problem
<Two to four sentences: who hurts today, how, and why now. Describe the pain,
not the solution.>

## Users
- <user class and what they are trying to accomplish>

## Goals
- <observable outcome that would count as success>

## Non-goals
- <adjacent thing this feature deliberately will not do — naming it here is
  what keeps the plan small>

## Constraints
<!-- The Constrain step (always on, even in a light attended pass). One
     bullet per constraint: "- <ID> [<type>]: <statement>". <ID> is a
     category prefix (B business, T technical, U UX, S security,
     O operational) plus a number, e.g. B1, T2. <type> is invariant, goal or
     boundary. No pre-mortem is required for the light pass — see
     references/unattended.md for the full-loop Tension/Choose steps and
     references/spec-format.md for their grammar. -->
- B1 [invariant]: <business/technical/UX/security/operational constraint>
- T1 [boundary]: <another constraint>

## Ontology
<!-- Also the Constrain step. Ask: does this change add or touch a concept
     with two or more kinds? (backends, adapters, proxies, principal kinds,
     tenants, providers, entry points, config surfaces). If no, keep the
     single bullet "- none". If yes, replace it with TERM, VARSET, NA, INV<n>
     and STD bullets, and add a "[covers: <Name>.<variant> x <surface>, ...]"
     hint to each requirement that proves a cell. Every VARSET cell needs a
     covering requirement or one NA line (rule O3); every INV names its
     requirements in reqs: (rule O4). Example (put "- " before each line;
     the lines here have none, so the linter does not read them):
       TERM Backend: a storage engine that holds the graph (identity: backend id; values: memory | file; standard: none)
       VARSET Backend: memory, file over reopen, query
       NA Backend.memory x reopen: a memory backend has no state to reopen
       INV1: Node order is the same on every backend (terms: Backend; kind: order; reqs: R1)
       STD Backend: <standard the term follows> (suite: <conformance suite or none>)
     With that example, a requirement carries a hint such as
     "[covers: Backend.file x reopen, Backend.memory x query, Backend.file x query]".
     Grammar and rules O1 to O6: references/spec-format.md, "Ontology
     section". To import terms from the repo's docs/ontology.md, use
     "- USE <Name>" bullets and lint with --ontology docs/ontology.md (rule
     O6; see "Importing from a durable ontology" there). -->
- none

## Required truths
<!-- The Anchor step: work backwards from the outcome asking "what must be
     TRUE?". One bullet per required truth: "- RT<n> [<status>]: <statement>
     (parent: <OUTCOME|RT<k>>; maps_to: <constraint ids>; reqs: <R ids>;
     confidence: <0..1>; check: <runnable check>)". IDs run RT1..RTn in
     order. <status> is SATISFIED, PARTIAL, NOT_SATISFIED or
     SPECIFICATION_READY. Every RT must reach OUTCOME by following parent
     links (no dangling parent, no cycle). Every constraint above must be
     named in some RT's maps_to; every RT must name at least one
     requirement below in reqs. check: MUST be the last field. -->
- RT1 [SPECIFICATION_READY]: <what must be true> (parent: OUTCOME; maps_to: B1; reqs: R1; confidence: 0.8; check: <runnable check>)
- RT2 [SPECIFICATION_READY]: <what must be true> (parent: RT1; maps_to: T1; reqs: R1; confidence: 0.7; check: <runnable check>)

## Requirements
<!-- One bullet per requirement, numbered R1..Rn with no gaps. Each is a
     SINGLE testable statement containing "must" (or "shall"). No vague
     terms (fast, robust, user-friendly, ...) unless a number or checkable
     bound follows in the same statement. Optional: append a
     "[where: path/or/area]" hint so the task planner can pre-fill the
     task's Where field. Unattended mode requires three more hints on every
     requirement: "[feature: <id>, ...]" (the verify skill's feature-map ids
     it proves), "[proof: <what an agent can drive and see>]" (never "tests
     pass" or "builds clean") and an independence marker, "[parallel-safe]"
     or "[after: R<n>, ...]". A requirement with no observable proof is not
     ready to run unattended: plan it attended. Optional:
     "[covers: <Name>.<variant> x <surface>, ...]" names the ## Ontology
     cells this requirement proves. -->
- R1: <single testable "must" statement>
- R2: <single testable "must" statement>

## Acceptance criteria
<!-- At least one per requirement, prefixed with its id. Write each as a
     runnable check: a command plus its expected exit code or output, or a
     concrete observation an outside party could make without asking you.
     If you cannot write one, the requirement is not ready — move it to
     Open questions. Optional: end the criterion with "[cmd: <argv>]", the
     command that proves it ({python} rather than python3, a bare program
     name, no absolute paths); it becomes the task's verify command.
     Unattended mode requires one on every criterion. -->
- R1: <runnable check that proves R1> [cmd: <argv that runs the check>]
- R2: <runnable check that proves R2>

## Verification
<!-- Needed whenever a requirement carries [feature: ...], and always in
     unattended mode: the verify skill factory-conductor's evidence gate drives
     (verification-skill-forge generates it). -->
Verify skill: `<app>/.claude/skills/verify-<app>`

## Open questions
- <unknown that could still change the requirements — list may be empty>

<!-- Full loop only (go deeper, or unattended mode): add ## Tensions,
     ## Solution options and ## Iterations here; unattended mode also adds
     ## Decisions. Grammar: references/spec-format.md. How to run the loop:
     references/unattended.md. A decision that cites a code-shaped name from
     tracked code ends with [checked: <argv>] after its (source: ...): the
     command that shows the claim holds. Run it with forge.py gate-plan --time
     --cmd and record its exit code in the grant summary. -->
