# Step contracts, group 1: factory core (Explore agent, 2026-12-11)

Cross-cutting: `contract_check.py` byte-identical in idea-validation, spec-first-planning, factory-conductor, release-conductor. Machine-line prefixes collide across tools (`LINT_RESULT:` spec_lint and forge; `RESULT:` ideas and release; `STAGE:` pipeline and release): key evidence by (tool, prefix). Envelopes in `.skill-contract/envelopes/` except idea-brief (`.skill-contract/ideas/envelopes/`). Fences: idea-validation, spec-first-planning, factory-conductor, release-conductor only.

| skill | done from disk | human gates (never unattended) | position | contract |
|---|---|---|---|---|
| idea-validation | envelope + `check-envelope` PASS + latest decision `go`; `ideas status <slug>` VERDICT | register, record experiments, decide, handoff, any outward action | beginning | provides idea-brief |
| requirements-review | `req_review.py check-report <r> --source <s>` → `REPORT_RESULT: PASS` (deterministic) | none inside; stakeholders answer after | beginning, before spec | none (report path) |
| spec-first-planning | rerun `spec_lint.py` (`LINT_RESULT: PASS`), `spec_to_tasks.py` (`TASKS_RESULT: PASS`), `check-envelope` plan, `check-grant --subject <plan>` exit 0 | elicitation; 5-iteration stop; grant yes + own name; handoff yes when not COVERED; CHECK_COMMAND show for intake/idea | beginning/middle | provides task-plan, autonomy-grant; consumes intake-item, idea-brief |
| verification-skill-forge | `forge lint` PASS / `check-maintain` MAINTAIN_RESULT PASS + `proven: <sha>` + evidence.json sha; lint alone = draft | `MODE: ask`; never hand over an unrun skill | before first gated run; mid-run on feature-unmapped; gate-plan | none (verify-skill path) |
| factory-conductor | `conductor status`/`resume` → `NEXT: run done`; run-result `check-envelope --rerun` | NEEDS_DECISION answers, spend, usage --unknown, PR merge, ci-config push | middle | provides run-result; consumes task-plan, autonomy-grant |
| factory-pipeline | per tick: `TICK: done`, digest.md, tamper.json absent | everything in the digest; schedule install; after STOP: cap | orchestrator: overlaps workflow next | none |
| release-conductor | `release status` → verified/rolled_back + release-result `check-envelope` | prep (writes grant), PR merge, deploy, rollback, abandon | end (after merge) | provides release-result; consumes autonomy-grant |

Notes: factory-pipeline is a competing sequencer (10 fixed stages per tick); workflow.json should not duplicate it but can treat a tick as one step or defer to it. Grants can only be checked by the workflow, never created by it.
