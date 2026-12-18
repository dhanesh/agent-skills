# Placement map: every skill as a workflow step (2026-12-11)

Sources: step_contracts_group1..4.md, cross_harness_portability.md, Jev batch of 2026-12-11 (results below).

## Classes

- **verified**: `workflow.py` runs a fixed, built-in checker from its own registry, or reads an
  evidence file that it captured itself. The checker comes from the code, never from the workflow file.
- **attested**: the output is prose. The tool records that the agent says it is done and labels
  it `attested` in every report. An attested step never counts as proof for a later gate.
- **human**: the step needs a human inside it. In unattended mode the template must place it
  before the grant or after the PR, and `next` prints `STOP: human <step>`.
- **setup**: machine-wide or dotfile installer. It never runs as an automatic workflow step, in
  any mode, because it writes outside the repo. `next` prints only a suggestion line.

## Map

| skill | class | done check (registry key: tool + line) | exit-0 trap | positions | unattended |
|---|---|---|---|---|---|
| idea-validation | human | `ideas status` VERDICT + envelope `check-envelope` PASS + decision go | `RESULT:` collides with release.py | beginning | no (register, decide, handoff are human) |
| requirements-review | verified | `req_review.py check-report` → `REPORT_RESULT: PASS` | none | beginning | yes |
| spec-first-planning | verified + human (grant) | `spec_lint.py` `LINT_RESULT: PASS`; `spec_to_tasks.py` `TASKS_RESULT: PASS`; plan `check-envelope`; `check-grant` exit 0 | `LINT_RESULT:` collides with forge | beginning, middle | planning yes; grant yes is human |
| verification-skill-forge | verified | `forge lint` PASS + evidence.json sha (lint alone is a draft); `gate_plan` `GATE_PLAN: PASS` captured | lint PASS without live run | before gated run; middle on `feature-unmapped` | mostly |
| factory-conductor | verified | run-result `check-envelope --rerun`; `conductor resume` → `NEXT: run done` | exit 3 = stop or park | middle | yes, to the PR |
| factory-pipeline | opaque tick | `TICK: done`; `tamper.json` absent | exit 0 after `STOP: cap` | not a step: a tick is one opaque step or excluded | yes (it is a sequencer) |
| release-conductor | human + verified | `release status` = verified/rolled_back + release-result `check-envelope` | `STAGE:` collides with pipeline | end, after merge | stage only |
| ops-intake | verified + human (pick) | `intake status` `SYNC:`; envelope `check-envelope` | exit 3 = problems or lock | beginning; loop-close at end | with a registered pick policy |
| growth-review | verified + human (register) | `growth review` `REVIEW:` line (captured: re-run can differ) | `auto` exits 0 on breach | standalone, feeds intake | after register and watch |
| incident-watch | verified | `PROBE_RESULT:`; record status | exit 3 = fail or lock | after release | probe yes (Jev 0.72); close/rollback human |
| test-safety-net | verified | repo suite green + `git diff --stat` tests only | python/node have no line | beginning, middle | with grant |
| verifier-installer | verified | `detect_stack.py` `missing` empty + verify entrypoint exit 0 | placeholder rails stay red | beginning | local install with grant; CI push asks |
| crafting-self-prompting-loops | attested | none (prose) | template `DONE` markers are not evidence | middle | no (Jev 0.32: needs the user's done-definition) |
| bug-autopsy | verified | `postmortem_lint.py` `POSTMORTEM_LINT: PASS` (Jev verified 0.94) | WARN lines do not fail | end | yes when the record answers scope (Jev 0.84) |
| agent-ready-rails | attested | scorecard prose; `collect_evidence.py` proves evidence only | — | beginning | audit yes |
| base-in-reality | verified (captured) | `report_lint.py --evidence` `LINT_RESULT: PASS`, captured into evidence | inputs are temp files | standalone, end | yes |
| security-posture-audit | verified | `audit_posture.py --fail-on <sev>` exit 0 | skill runs `--fail-on never` | end (pre-PR) | audit yes; authorization asked |
| clean-code | attested | none; at most the repo tests | — | middle, end | yes, advisory |
| ai-migration-operating-model | verified | `PACK_RESULT: PASS`, `PARITY_RESULT: PASS` | — | beginning of a migration | to pilot |
| mockstar-mock | verified | `smoke.sh` `probed N/N`, no `FAIL:`, and no `SKIP:` | `SKIP: docker unavailable` exits 0 | middle | yes |
| feynman-walkthrough | human | `okf.py status` FRESH + placeholder text gone | init pins a skeleton as FRESH | beginning (onboarding) | no |
| knowledge-gardener | verified | `garden.py sweep` exit 0 AND `GARDEN_RESULT: FRESH|UNKNOWN` | `NO_BUNDLES` exits 0 (= skip) | end | sweep yes; refresh if pre-authorised |
| okf-site-kit | verified | `SITE_GENERATED:` + `npm run build` exit 0 + `dist/` | `WARN:` with exit 0 | end | generate/build yes; deploy push gated |
| starlight-handbook-kit | verified | `npm run verify` exit 0, 9 `OK:`, no `FAIL:` | — | Mode A beginning (overwrites root files: gate); Mode B middle/end | with parameters |
| repo2skill | verified | `make gate-skill` `GATE_RESULT: PASS` + no `TODO(repo2skill)` | — | middle | partly |
| verify-agent-skills (project) | verified | evidence.json `result` + `sha == HEAD`; doctor.json `ok` | record/doctor exit 0 on fail | end (verify step) | yes (never the writer) |
| context-hygiene-kit | setup | test suite OK + hooks present | needs restart | setup | never auto |
| world-model-ledger | setup | test suite OK + `wm.py stats` | needs restart | setup; `--seed` beginning | never auto |
| jev-agent-setup | setup | `--check` exit 0 AND no `TODO key|uv` | exit 0 with TODO | setup | never auto |
| tmux-agent-herdr-lite | setup | config grep + `agent-wait` | `done.` after a settings warning | setup | never auto |

Counts: 20 verified (19 skills plus the project verify skill; some have a human sub-gate), 2 human-led (idea-validation, feynman-walkthrough), 3 attested, 4 setup, 1 opaque (factory-pipeline). 30 rows: the 29 skills of `make list-skills` plus the project verify skill.

## Rules the map implies (inputs to the spec)

1. The registry keys a check by (tool, line prefix), never by prefix alone: four prefixes collide.
2. An exit code is never the done signal alone. Ten skills have an exit-0 trap.
3. Lines that are only printed (gate-plan, base-in-reality, growth review) are captured by
   `workflow.py` into `.skill-contract/workflow/evidence/<step>.txt` with the sha256 and the
   commit, at the time the step runs. A later `next` re-runs the checker when the checker is
   offline and deterministic, and reads the capture otherwise.
4. Attested steps never satisfy a gate. Setup skills are never steps.
5. In unattended mode a step that writes the repo sits after the grant (advisor item 2).
6. Git-ignored state (`.skill-contract/*`) does not exist in a fresh clone or worktree: the
   workflow file and its evidence live in the main checkout, and `next` refuses to run inside
   a conductor task worktree.

## Jev batch (2026-12-11), exit 0

| question | answer | use |
|---|---|---|
| crafting-self-prompting-loops unattended under a grant | noul 0.32 (uncertain band) | treated as attended: escalated by rule 6, resolved by the skill text (step 1 needs the user's "done") |
| bug-autopsy unattended when the record answers scope | noul 0.84 | yes |
| incident-watch probe as a scheduled unattended step | noul 0.72 | yes (probe only) |
| bug-autopsy class | verified, 0.94 | verified |
| crafting-self-prompting-loops class | attested, 0.72 | attested |
