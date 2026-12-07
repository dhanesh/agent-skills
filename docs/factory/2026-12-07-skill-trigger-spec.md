# Spec: skill triggering as the first benchmark target

## Problem

In the pilot (2026-12-07), three t1 sessions had all eight factory skills loaded, and no
session called one. A person who installs the skills and types a normal request gets
plain Claude Code. The benchmark cannot show an improvement in skills that never run, and
it does not record whether a skill ran.

## Users

- The owner, who reads the benchmark and decides what ships.
- A first-time user of the skills, who types a normal request and never names a skill.

## Goals

- Every run record says which skills the session called.
- A cheap probe measures, per arm, how often a natural prompt calls the right skill, and
  how often a prompt that needs no skill calls one.
- spec-first-planning's description names the "ask me first, then I step away" request.

## Non-goals

- A change to t1's prompt. The owner did not choose that (option B).
- Tasks t2 to t6 (option C).
- A claim that the trigger change improves outcomes. Only a full pass can show that.

## Constraints

- T1 [invariant]: no test and no gate runs a model or opens a network connection.
- T2 [invariant]: the `api-key` and `subscription` modes keep their isolation; a probe
  uses the same session environment as a run.
- B1 [boundary]: a probe session has a turn cap and a budget cap, so a probe pass costs
  much less than a run pass.
- U1 [goal]: a prompt that needs no skill calls no factory skill (no over-triggering).

## Ontology

- none

## Required truths

- RT1 [SPECIFICATION_READY]: A run record holds the skills that the session called, and no test runs a model. (parent: OUTCOME; maps_to: T1; reqs: R1, R2; confidence: 0.8; check: {python} scripts/bench/test_launch.py)
- RT2 [SPECIFICATION_READY]: A probe pass uses the run's session environment, caps each probe session, and reports hits per probe and per arm, with negative probes for over-triggering. (parent: OUTCOME; maps_to: T2, B1, U1; reqs: R3, R4; confidence: 0.7; check: {python} scripts/bench/test_probe.py)
- RT3 [SPECIFICATION_READY]: spec-first-planning's description names the ask-first, step-away request. (parent: OUTCOME; maps_to: U1; reqs: R5, R6; confidence: 0.7; check: {python} scripts/ab-validate.py --only spec-first-planning)

## Requirements

- R1: The fake claude must emit one assistant `tool_use` event named `Skill` for each name
  in a turn's `skill_calls` list.
- R2: `bench.py run` must write `skills_called`, the ordered skill names of every `Skill`
  tool_use event of all the session's calls, into `run.json`.
- R3: `bench.py probe` must run each probe of a probes file as one capped session in a
  fresh t1 workdir and write one `probe.json` per probe with `expect`, `skills_called` and
  `hit`.
- R4: `bench.py probe` must print one `PROBE:` line per probe and one
  `PROBES: <arm> hits=<h>/<n>` line.
- R5: spec-first-planning's description must name the request that asks for questions
  first and then work while the user is away.
- R6: An A/B row must show that the R5 phrase is in the head's description and not in the
  baseline's.

## Acceptance criteria

- R1: `test_launch.py` plays a turn with `skill_calls` and finds the events. [cmd: {python} scripts/bench/test_launch.py]
- R2: the same suite finds `skills_called` in `run.json`, in order. [cmd: {python} scripts/bench/test_launch.py]
- R3: `test_probe.py` runs a two-probe file with the fake claude. [cmd: {python} scripts/bench/test_probe.py]
- R4: the same suite checks the `PROBE:` and `PROBES:` lines. [cmd: {python} scripts/bench/test_probe.py]
- R5: `make gate` passes with the new description. [cmd: make gate]
- R6: `ab-validate.py --only spec-first-planning` shows the row IMPROVED. [cmd: {python} scripts/ab-validate.py --only spec-first-planning]

## Open questions

- none

## Decisions

- D1 (owner, 2026-12-07 ~23:36 IST): "go with A". Skill triggering is the first target.
- D2 (advisor review, accepted by the owner's "go ahead" at ~23:41 IST): build R1, R2 and
  R5 first. The owner runs t1 three times in an arm named `trial` with the new
  description. Build R3 and R4 (`bench.py probe`) only if the trial shows that the
  description changes triggering. The probes then use wording that the description was
  not written against, about three sessions per probe per arm, and negative probes.
- D3: t1 has one check that can separate the arms (`pr_command`, reached only through the
  words "body" or "description"). So t1 can show at most +0.2 in outcome.
