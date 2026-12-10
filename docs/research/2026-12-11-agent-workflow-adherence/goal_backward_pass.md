# Backward pass from the goal (2026-12-11, iteration 12)

The owner's goal: a person who uses these skills delivers software about 10 times faster, with
about 10 times the robustness, security and quality, from the first run.

This pass asks "what must be TRUE?" for that goal, and marks each truth against the
workflow-file spec at c7fe4e3. Status: **D** delivered by a requirement, **P** partial,
**M** missing. An independent reviewer did the same pass without this file; its findings are
merged in the section "Independent review".

## Required truths

### Speed

| Id | Must be true | Status | Evidence or gap |
|---|---|---|---|
| G1 | The human spends minutes per merged change: one question round, one yes, one merge. | P | The template has these three human points (R3), but nothing measures human time. |
| G2 | A run reaches its PR without a stop that only a human can clear. | P | The refusal trace maps each known stop to a pre-grant check, but the stall rate is not measured. |
| G3 | The human does not wait while the pre-grant steps run. | M | verify-loop, safety-net and security-baseline need the human present (the grant ends that presence). Installing a test rail, writing a test net and forging a verify skill can take a long time. |
| G4 | The first run works on a bare repo in a supported stack, and an unsupported stack stops with a clear line. | P | R20 doctor and R21 installer; `STOP: human safety-net` for stacks that test-safety-net only ranks. No first-run measure. |
| G5 | Several features can run at the same time. | P | factory-pipeline exists; the workflow is one per feature, and how the two meet is not stated. |
| G6 | The cost per merged change is bounded and reported. | P | Grant budgets bound it; the bench records cost per run; no per-change report. |

### Quality, robustness and security

| Id | Must be true | Status | Evidence or gap |
|---|---|---|---|
| G7 | Every requirement is proven by runtime evidence from an agent other than the writer. | D | T5, R3 conductor step, evidence gate on. |
| G8 | A change cannot silently break old behaviour. | D | Loop, net, full suite in the plan, integration before push (R3). |
| G9 | The change itself has no new code-level vulnerability (injection, authorization, unsafe input handling, secrets in the diff, vulnerable new dependencies). | M | security-posture-audit checks configuration posture only (its own docstring). The per-task reviewer judges the diff against its requirement. Nothing checks the diff for vulnerability classes. |
| G10 | The spec builds the right thing: ambiguity is caught before the build. | P | The lint checks structure and falsifiability. requirements-review exists but is not a step. |
| G11 | The whole change is reviewed as one design, not only task by task. | P | factory-conductor reviews each task; the merged PR gets only the human's merge review. |
| G12 | The factory's own rules hold: no gate can be skipped, edited out or faked. | D | R4, R5, R7, R8, R11, the Lean models and the vector test (R12, R13). |
| G13 | A crash at any point resumes from disk. | D | `next` reads only the disk; conductor `resume`. |

### Measure

| Id | Must be true | Status | Evidence or gap |
|---|---|---|---|
| G14 | "10x" is measured against a baseline with named metrics. | M | R16 measures adherence (conductor ran, evidence on, PR). It does not compare quality (hidden-check pass), human time, wall clock or cost between arms. One task (t1g) cannot support a general claim. |

## Tensions not named in the spec

- **TN5 gates and speed.** 14 gates add wall time. The fast path (a check that already passes is done at once) and the derived waves (R24) reduce it. The pre-grant wall time is still spent with the human present.
- **TN6 human presence and walking away (G3).** Options: (a) the human waits, as today; (b) a prep grant, local and reversible only, written after the question round, so the pre-grant steps run unattended and the human returns only for the final yes; (c) the pre-grant steps run while the human reads the spec. Option (b) is not free: a grant pins a plan (`--plan`), and no plan exists at question time; R8 also refuses every grant until the pre-grant checks pass. So (b) is a new grant kind with its own trust rules. Option (c) needs nothing new: the human reads and corrects the spec while the steps run, so the wait is work they would do anyway.
- **TN7 more evidence and more cost.** Each gate and each verifier costs tokens. Budgets bound it; the bench must report cost per successful change so that the trade is visible.

## Honest limit

No offline check can prove "10x". The spec can only (1) remove the known ways a run fails or
ships bad work, and (2) measure named proxies against today's skills. The claim is then the
measured ratio, with its sample size.

## Independent review (fresh reviewer, no access to this file)

It listed 18 required truths. New rows that this pass lacked: one workflow file per repo
serializes features (T12); no repair path after a conductor stop (T13); greenfield and no-remote
repos (T5); stacks that test-safety-net only ranks stop (T6); a "14 versus 15" step-count
conflict in the spec (T18); `--baseline` lets waived findings stay forever (tension 5). It
proposed reusing hashed captures at the grant; that is rejected, because anyone can write a
file and its hash (the advisor's point in iteration 10).

## Measured, not assumed

Follow-up B (full body, t1g): questions 21 s; spec, plan and verify skill 91 s while the human
waited; grant to PR 4.6 min; cost $4.11; hidden-check outcome 0.8 (`check_exit` 1). So t1g
tells quality levels apart, and the pre-grant wait was short on this task. `run.json` has no
wall-clock field yet.

Jev (Noul, "is the gap material to the goal"): G9 security 0.92, G3 human wait 0.86, G10 spec
ambiguity 0.81, G14 measure 0.64, G11 whole-change review 0.59. G14 and G11 are in the
uncertain band and go to the owner. Both passes rank G14 first by reasoning.

## Register: every row and its disposition (iteration 12)

| Row | Disposition |
|---|---|
| G1 human minutes, G14 / T1 / T2 the 10x measure | This spec, stage 1: R16 shared outcome, arm (d), ratios, owner thresholds |
| G2 stall rate | This spec, stage 1: R16 reports interventions per arm |
| G3 / T4 / T16 human wait | Measured first (91 s on t1g); R16 records pre-grant seconds; R38 human-queue in stage 2 |
| G4 / T5 / T6 first run, greenfield, other stacks | This spec, stage 2: R37 task set and greenfield template; R20 doctor and R21 installer in stage 1 |
| G5 / T12 parallel features | This spec, stage 1: R1 feature-keyed state; one checkout interleaves, `[decision]` no concurrent runs in one checkout |
| G6 / T14 cost | This spec, stage 1: R16 cost ratio; per-change report `[open]` |
| G7, G8, G12, G13 | Delivered (T5, R3, R4 to R13, `next` reads disk) |
| G9 / T10 diff security | This spec, stage 2: R34, R35, R36, after the owner's scope yes (D8) |
| G10 / T11 spec ambiguity, abuse cases | This spec, stage 2: R33 review-spec (attested) |
| G11 whole-change review | This spec, stage 2: R39 (optional, attested); materiality to the owner |
| T13 repair path | This spec, stage 1: R27 |
| T15 performance, NFR design | `[open]` another spec (lifecycle_map.md gaps 3.3 and 4.6) |
| T17 release and observe | This spec, stage 2: R29 templates |
| T18 step-count conflict | Fixed: each count stated once (R3) |
| Tension: waived findings stay | Fixed: a waiver expires with its grant (R19) |
| Tension: safety-net size in legacy code | `[decision]` accepted; the waiver is the release valve and the report names it |

Stop rule: the loop ends when a fresh independent pass adds no new missing row.
