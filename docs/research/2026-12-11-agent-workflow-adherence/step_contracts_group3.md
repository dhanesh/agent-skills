# Step contracts, group 3 (Explore agent, 2026-12-11; file:line refs are under the repo root)

| skill | disk-checkable done signal | unattended? | position | portability |
|---|---|---|---|---|
| agent-ready-rails | none: scorecard is model judgment; `collect_evidence.py` exit 0/2 proves evidence only | audit yes; install (step 5) needs explicit request (SKILL:79) | beginning (readiness gate) / standalone; hands to verifier-installer, test-safety-net, crafting-self-prompting-loops | portable |
| base-in-reality | `report_lint.py ... --evidence` prints `LINT_RESULT: PASS (... grounding verified against evidence log)`; inputs are temp files, so NOT re-checkable later unless saved | yes (names report file before writing) | standalone / end (`--since <ref>`) | needs subagents + web; optional workflow.mjs is Claude Code only |
| security-posture-audit | `audit_posture.py <repo> --fail-on <sev>` exit 0/1 (2 usage); deterministic, offline, re-checkable; skill itself runs `--fail-on never` | partly: authorization ask (SKILL:54-55); fixes need user selection | end (pre-PR) / standalone | portable |
| clean-code | none (prompt-only); at most re-run the repo's tests | yes, advisory | middle / end | portable |
| ai-migration-operating-model | `PACK_RESULT: PASS`, `PARITY_RESULT: PASS (...)`, `status.json` + `SHARD_TRUST: PASS`, `MUTANT_SELECT: PASS`; qualify/economics prompt-only | judge/pack up to pilot yes; rollout approval human | beginning of a migration; hands to crafting-self-prompting-loops or spec-first-planning | portable |
| context-hygiene-kit | install prints `✓ done. Restart Claude Code ...` after its test gate; re-check `python3 test_context_ledger.py` OK + hooks in settings | no: scope question + restart | setup prerequisite / standalone | Claude Code only (hooks, /loop) |
| world-model-ledger | `✓ done ...`; re-check `python3 test_world_model.py` OK, `wm.py stats`, `wm.py contradictions --open` | partly: normative validation only from the user (SKILL:186-190) | setup; `--seed` at beginning; contradictions check at end | hooks Claude Code only; wm CLI portable |
| mockstar-mock | `smoke.sh` exit 0, `probed N/N`, no `FAIL:`; TRAP: `SKIP: docker unavailable` exits 0 (false green) | yes | middle (test double) / standalone | portable (Bun or Docker) |

Key lessons for workflow.json: (1) exit 0 is not always "done" (mockstar SKIP); (2) some machine lines are not persisted (base-in-reality), so the workflow must capture them into an evidence file at run time; (3) prompt-only skills (clean-code, agent-ready-rails scorecard) can only be "attested", not verified, and must be labelled so; (4) none of these 8 skills uses skill-contract envelopes.
