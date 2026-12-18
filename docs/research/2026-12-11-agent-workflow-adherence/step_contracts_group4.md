# Step contracts, group 4 (Explore agent, 2026-12-11)

Cross-cutting: none of the 8 adopts skill-contract or dispatches subagents. Exit 0 that does NOT mean success: garden `GARDEN_RESULT: NO_BUNDLES`; verify_evidence doctor `DOCTOR: red` and record `--result fail`; jev-agent-setup `--check` with `TODO key|uv`; tmux install.sh `done.` after a settings warning; okf_site generate with `WARN:`.

| skill | done from disk | unattended? | position | side effects |
|---|---|---|---|---|
| feynman-walkthrough | `okf.py status <slug>` → `OKF_STATUS: FRESH` AND placeholder text gone from explainer.md (init pins a skeleton as FRESH); understanding is not provable | never as designed (learner loop); degraded init+write+pin only | standalone / beginning (onboarding) | bundle may be outside repo |
| knowledge-gardener | `garden.py sweep <root>` exit 0 AND `GARDEN_RESULT: FRESH|UNKNOWN`; NO_BUNDLES = skip, not pass | sweep yes; refresh only if pre-authorised | end (refresh docs) / scheduled | may trigger push for site rebuild |
| okf-site-kit | `SITE_GENERATED: <out>`; `npm run build` exit 0; `test -d <out>/dist` | generate+build yes; deploy push gated | end | npm network; `--force` overwrites |
| starlight-handbook-kit | `npm run verify` exit 0 with 9 `OK:` lines, no `FAIL:`; no `{{` left | yes with parameters | Mode A beginning (overwrites README, Makefile, workflows: gate it); Mode B middle/end | npm network; deploy workflow |
| repo2skill | `make gate-skill SKILL=<n>` → `GATE_RESULT: PASS`; no `TODO(repo2skill)` | partly (semantic review is model work) | middle of a new-skill feature | `make clean` deletes all __pycache__ |
| jev-agent-setup | `install_jev_setup.py --check` exit 0 AND no `TODO key`/`TODO uv` | never fully (key is human; CLAUDE.md write refused in auto mode) | machine setup, not a feature step | machine-wide config, network |
| tmux-agent-herdr-lite | config grep + `agent-wait ... --status done`; cockpit `done` is NOT work evidence | yes but edits dotfiles (gate it) | infrastructure before multi-agent runs | ~/.tmux.conf, ~/.zshrc, settings.json |
| verify-agent-skills (project) | evidence.json `result` + `sha == HEAD`; doctor.json `ok: true`; exit codes do not tell | yes (verifier role, never the writer) | end (verify step) | `.verify/`, `.verify-run/` gitignored |
