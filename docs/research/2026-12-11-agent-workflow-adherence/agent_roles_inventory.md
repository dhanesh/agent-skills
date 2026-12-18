# Subagent roles in the factory skills (repo inventory, 2026-12-11)

Source: an Explore agent read every factory skill's SKILL.md and references (read only).

- Real briefs exist in 4 skills: factory-conductor (executor/repair, reviewer, evidence verifier, resume driver), release-conductor (release verifier), verification-skill-forge (source-wave reader, cold-run tester), factory-pipeline (planner, headless argv, prompt in pipeline.py:261).
- No dispatch: idea-validation, ops-intake, growth-review, incident-watch, test-safety-net, verifier-installer (clerk + tool + human). spec-first-planning only sets caps and allowlists for subagents. requirements-review can itself run as a subagent.
- Full templates: executor (factory-conductor SKILL.md:472-503), reviewer (L505-550, `conductor brief reviewer`), verifier (L552-628, `conductor brief verifier`), release verifier (release-conductor SKILL.md:294-317), map reader (verification-skill-forge references/maintain.md:19-31), planner (pipeline.py PLANNER_PROMPT).
- Independence: owner != reviewer != verifier enforced by recorded harness agent ids (`--owner`, `--reviewer`, `--verifier`; `--owner-later` flow). A named agent type is not an id: each dispatch must be a fresh instance.
- Tool limits stated in prose that a named agent's `tools:` could enforce: reviewer and verifier no Edit/Write/Agent; executor no Agent, no push.
- Repairs go back to the same executor (resume), so the executor must stay addressable.
- Gaps (implied roles with no brief): desk researcher (idea), reviewer of the requirements review, independent spec/plan reviewer before the grant, attended-mode implementer brief, unattended release-verifier dispatch in factory-pipeline (waits at `NEXT: dispatch-verifier`), PR-comment triager, incident triager, feedback clusterer.
- Suggested named agents, by readiness: factory-executor, factory-reviewer, factory-verifier (shared with release-conductor), verify-map-reader, factory-planner; optional cold-run-tester, desk-researcher, incident-triager, spec-reviewer.
- Every skill requires that a subagent prompt receive the literal absolute `$SKILL_DIR`; an agent definition needs the same.
