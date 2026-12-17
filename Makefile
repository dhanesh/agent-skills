# Skill quality gates. Run `make gate` to validate every skill in this repo.
SHELL := /bin/sh
GATES := scripts/gates
CONTRACT_REF := docs/skill-contract/reference

# Every top-level directory containing a SKILL.md is a skill.
SKILLS := $(patsubst %/SKILL.md,%,$(wildcard */SKILL.md))

# Floor for the `gate` target. An empty glob made the whole per-skill loop
# vacuous and still printed GATE_RESULT: PASS, so a sparse checkout or a wrong
# working-directory produced a green CI check that validated nothing. Raise this
# as skills are added; it only has to be a floor, not an exact count.
MIN_SKILLS ?= 15

# Sharding for CI (.github/workflows/skill-gates.yml runs the shards in parallel). The
# defaults run everything, so a plain `make gate` is unchanged. GATE_REPO=0 skips the
# repo-wide checks (gate self-tests, README catalog, factory status, skill graph, BCP 14,
# skill-contract reference); GATE_SKILLS names the skills whose checks run. A name that
# is not a skill fails the gate, so a typo in a shard cannot pass by checking nothing.
GATE_REPO ?= 1
GATE_SKILLS ?= $(SKILLS)

.PHONY: gate gate-selftest validate scan-leaks dry-run playbook ste test test-integration eval frontmatter readme factory-status bcp14 skill-graph skill-graph-check ab-validate ab-report ab-monitor-record ab-monitor contract contract-vendor list-skills clean $(addprefix gate-,$(SKILLS))

list-skills:
	@printf '%s\n' $(SKILLS)

# Full gate across all skills. Runs every skill (does NOT stop at the first
# failure) and exits non-zero if any failed.
#
# On failure the captured output is PRINTED, not discarded. It used to be
# swallowed — only a one-line grep'd summary survived — so a failing unit suite
# showed up as a single line buried mid-log with no traceback, followed by more
# PASS lines. That made a real CI failure both easy to miss and impossible to
# diagnose from the log. `_fail` is the fix; keep it that way.
gate: clean
	@test -n "$(SKILLS)" || { echo "GATE_RESULT: FAIL — no skills found (wrong directory, or a sparse checkout?)"; exit 2; }
	@n=$$(printf '%s\n' $(SKILLS) | wc -l | tr -d ' '); \
	 [ "$$n" -ge $(MIN_SKILLS) ] || { printf 'GATE_RESULT: FAIL — found %s skill(s), expected at least %s\n' "$$n" "$(MIN_SKILLS)"; exit 2; }
	@for d in $(GATE_SKILLS); do [ -f "$$d/SKILL.md" ] || { echo "GATE_RESULT: FAIL — GATE_SKILLS names $$d, which is not a skill"; exit 2; }; done
	@[ "$(GATE_REPO)" = 1 ] || [ -n "$(strip $(GATE_SKILLS))" ] || { echo "GATE_RESULT: FAIL — GATE_REPO=0 and no GATE_SKILLS: this shard checks nothing"; exit 2; }
	@[ "$(GATE_REPO)" != 1 ] || { out=$$(sh $(GATES)/test_gates.sh 2>&1); st=$$?; \
	 printf '\n=== gate self-tests ===\n'; printf '%s\n' "$$out" | grep -c '^PASS:' | sed 's/^/gate self-tests passed: /'; \
	 [ $$st -eq 0 ] || { printf '%s\n' "$$out"; echo "GATE_RESULT: FAIL (the gate scripts themselves are broken)"; exit 2; } }
	@rc=0; \
	_fail() { printf '\n!!! FAILURE: %s\n' "$$1"; printf '%s\n' "$$2" | tail -40; printf '!!! end of %s failure\n\n' "$$1"; }; \
	if [ "$(GATE_REPO)" = 1 ]; then \
	printf '\n=== README catalog ===\n'; \
	out=$$(sh $(GATES)/readme-catalog.sh . 2>&1); st=$$?; printf '%s\n' "$$out" | tail -1; [ $$st -eq 0 ] || { _fail "README catalog" "$$(printf '%s\n' "$$out" | grep -v '^PASS:')"; rc=1; }; \
	printf '\n=== factory status table ===\n'; \
	out=$$(python3 -I $(GATES)/factory_status.py README.md 2>&1); st=$$?; printf '%s\n' "$$out" | tail -1; [ $$st -eq 0 ] || { _fail "factory status table" "$$out"; rc=1; }; \
	printf '\n=== skill graph ===\n'; \
	out=$$(sh $(GATES)/skill-graph.sh . 2>&1); st=$$?; printf '%s\n' "$$out" | tail -1; [ $$st -eq 0 ] || { _fail "skill graph" "$$(printf '%s\n' "$$out" | grep -v '^PASS:')"; rc=1; }; \
	printf '\n=== BCP 14 register ===\n'; \
	out=$$(sh $(GATES)/bcp14-registry.sh . 2>&1); st=$$?; printf '%s\n' "$$out" | tail -1; [ $$st -eq 0 ] || { _fail "BCP 14 register" "$$out"; rc=1; }; \
	printf '\n=== skill-contract reference ===\n'; \
	out=$$(cd $(CONTRACT_REF) && for t in test_*.py; do python3 -I "$$t" 2>&1 || exit 1; done); st=$$?; printf '%s\n' "$$out" | tail -1; [ $$st -eq 0 ] || { _fail "skill-contract reference" "$$out"; rc=1; }; \
	fi; \
	for d in $(GATE_SKILLS); do \
		printf '\n=== %s ===\n' "$$d"; \
		out=$$(sh $(GATES)/validate-skill.sh "$$d" 2>&1); st=$$?; printf '%s\n' "$$out" | tail -1; [ $$st -eq 0 ] || { _fail "$$d validate" "$$out"; rc=1; }; \
		out=$$(sh $(GATES)/scan-leaks.sh "$$d" 2>&1); st=$$?; printf '%s\n' "$$out" | tail -1; [ $$st -eq 0 ] || { _fail "$$d scan-leaks" "$$out"; rc=1; }; \
		out=$$(sh $(GATES)/prompting-playbook.sh "$$d" $(PLAYBOOK_FLAGS) 2>&1); st=$$?; printf '%s\n' "$$out" | tail -1; [ $$st -eq 0 ] || { _fail "$$d playbook" "$$out"; rc=1; }; \
		out=$$(sh $(GATES)/frontmatter-standard.sh "$$d" 2>&1); st=$$?; printf '%s\n' "$$out" | tail -1; [ $$st -eq 0 ] || { _fail "$$d frontmatter" "$$out"; rc=1; }; \
		out=$$(sh $(GATES)/asset-paths.sh "$$d" 2>&1); st=$$?; printf '%s\n' "$$out" | tail -1; [ $$st -eq 0 ] || { _fail "$$d asset-paths" "$$out"; rc=1; }; \
		out=$$(sh $(GATES)/python-interpreter.sh "$$d" 2>&1); st=$$?; printf '%s\n' "$$out" | tail -1; [ $$st -eq 0 ] || { _fail "$$d python-interpreter" "$$out"; rc=1; }; \
		out=$$(sh $(GATES)/skill-contract.sh "$$d" 2>&1); st=$$?; printf '%s\n' "$$out" | tail -1; [ $$st -eq 0 ] || { _fail "$$d skill-contract" "$$out"; rc=1; }; \
		if [ -f "$$d/PARAMETERS.md" ]; then \
			scratch=$$(mktemp -d); \
			out=$$(sh $(GATES)/dry-run-replay.sh "$$d" "$$scratch" 2>&1); st=$$?; printf '%s\n' "$$out" | tail -1; [ $$st -eq 0 ] || { _fail "$$d dry-run" "$$out"; rc=1; }; \
			rm -rf "$$scratch"; \
		fi; \
		for t in "$$d"/assets/test_*.py; do \
			[ -f "$$t" ] || continue; \
			out=$$(cd "$$d/assets" && python3 "$$(basename "$$t")" 2>&1); st=$$?; \
			printf 'UNIT %s: %s\n' "$$t" "$$(printf '%s\n' "$$out" | grep -oE 'OK( \(skipped=[0-9]+\))?|FAILED.*|Ran [0-9]+ tests' | tr '\n' ' ')"; \
			[ $$st -eq 0 ] || { _fail "$$t" "$$out"; rc=1; }; \
		done; \
		for t in "$$d"/assets/test_*.sh; do \
			[ -f "$$t" ] || continue; \
			if grep -q '^# gate: integration' "$$t"; then \
				printf 'UNIT %s: SKIP (integration — make test-integration)\n' "$$t"; \
				continue; \
			fi; \
			if ! grep -q '^# gate: offline' "$$t"; then \
				_fail "$$t marker" "shell suite carries no '# gate:' marker. Add '# gate: offline' (runs here; must be offline and deterministic) or '# gate: integration' (excluded; run by 'make test-integration'). Unmarked suites fail rather than silently skip — a test nobody runs is worse than no test."; rc=1; continue; \
			fi; \
			out=$$(sh "$$t" 2>&1); st=$$?; \
			printf 'UNIT %s: %s assertion(s) passed\n' "$$t" "$$(printf '%s\n' "$$out" | grep -cE '^PASS')"; \
			[ $$st -eq 0 ] || { _fail "$$t" "$$out"; rc=1; }; \
		done; \
		out=$$(sh $(GATES)/run-eval.sh "$$d" 2>&1); st=$$?; printf '%s\n' "$$out" | tail -1; [ $$st -eq 0 ] || { _fail "$$d eval" "$$out"; rc=1; }; \
	done; \
	if [ $$rc -ne 0 ]; then printf '\nGATE_RESULT: FAIL (search this log for "!!! FAILURE")\n'; else printf '\nGATE_RESULT: PASS\n'; fi; \
	exit $$rc

validate:
	@rc=0; for d in $(SKILLS); do \
		out=$$(sh $(GATES)/validate-skill.sh "$$d" 2>&1); st=$$?; printf '%s\n' "$$out" | tail -1; [ $$st -eq 0 ] || rc=1; \
	done; exit $$rc

scan-leaks: clean
	@rc=0; for d in $(SKILLS); do \
		out=$$(sh $(GATES)/scan-leaks.sh "$$d" 2>&1); st=$$?; printf '%s\n' "$$out" | tail -1; [ $$st -eq 0 ] || rc=1; \
	done; exit $$rc

# The gates themselves. scan-leaks.sh is the security gate and had no positive
# test at all: a broken detector regex would have reported PASS forever.
gate-selftest:
	@sh $(GATES)/test_gates.sh

dry-run:
	@rc=0; for d in $(SKILLS); do \
		if [ -f "$$d/PARAMETERS.md" ]; then \
			scratch=$$(mktemp -d); \
			out=$$(sh $(GATES)/dry-run-replay.sh "$$d" "$$scratch" 2>&1); st=$$?; printf '%s\n' "$$out" | tail -1; [ $$st -eq 0 ] || rc=1; \
			rm -rf "$$scratch"; \
		fi; \
	done; exit $$rc

# Run every skill's stdlib unit test suite (offline, deterministic — no pip, no network).
# Covers the Python suites and the shell suites marked `# gate: offline`.
test: clean gate-selftest contract
	@rc=0; for d in $(SKILLS); do \
		for t in "$$d"/assets/test_*.py; do \
			[ -f "$$t" ] || continue; \
			printf '\n=== %s ===\n' "$$t"; \
			out=$$(cd "$$d/assets" && python3 "$$(basename "$$t")" 2>&1); st=$$?; \
			printf '%s\n' "$$out" | tail -3; [ $$st -eq 0 ] || rc=1; \
		done; \
		for t in "$$d"/assets/test_*.sh; do \
			[ -f "$$t" ] || continue; \
			grep -q '^# gate: offline' "$$t" || continue; \
			printf '\n=== %s ===\n' "$$t"; \
			out=$$(sh "$$t" 2>&1); st=$$?; \
			printf '%s\n' "$$out" | tail -3; [ $$st -eq 0 ] || rc=1; \
		done; \
	done; exit $$rc

# Integration suites: the shell tests marked `# gate: integration`. These need the
# real mockstar CLI (network via bunx) and optionally a docker daemon, so they are
# deliberately OUT of `make gate` — CI must stay offline and deterministic. Run them
# by hand before releasing a change that touches the live CLI surface.
test-integration: clean
	@rc=0; found=0; for d in $(SKILLS); do \
		for t in "$$d"/assets/test_*.sh; do \
			[ -f "$$t" ] || continue; \
			grep -q '^# gate: integration' "$$t" || continue; \
			found=1; printf '\n=== %s ===\n' "$$t"; \
			sh "$$t" || rc=1; \
		done; \
	done; \
	[ "$$found" -eq 1 ] || printf 'no integration suites found\n'; \
	exit $$rc

# Run every skill's outcome eval (docs/eval-standard.md): deterministic
# harness -> skill tooling -> model-free grader. Hard gate: missing eval fails.
eval: clean
	@rc=0; for d in $(SKILLS); do \
		printf '\n=== %s ===\n' "$$d"; \
		sh $(GATES)/run-eval.sh "$$d" || rc=1; \
	done; exit $$rc

# Check the standard frontmatter metadata (license/compatibility/author/version/tags).
frontmatter:
	@rc=0; for d in $(SKILLS); do \
		out=$$(sh $(GATES)/frontmatter-standard.sh "$$d" 2>&1); st=$$?; \
		printf '%s: %s\n' "$$d" "$$(printf '%s\n' "$$out" | tail -1)"; [ $$st -eq 0 ] || rc=1; \
	done; exit $$rc

# The root README's skill catalog: every skill has an install line and a table
# row, and no entry names a directory that is not a skill. Also runs in `gate`.
readme:
	@sh $(GATES)/readme-catalog.sh .

# The README stage table ("Which skills cover which stage"): every status is one
# of the rubric's five values, and every row that is not `covered` names its
# limits after "Limits:". Fails closed when the table is gone. Also runs in `gate`.
factory-status:
	@python3 -I $(GATES)/factory_status.py README.md

# The "who calls whom" diagrams: docs/skill-graph/graph.json is the source of
# truth; scripts/gates/skill_graph.py renders it into README.md and every
# <skill>/README.md between <!-- skill-graph:start/end --> markers.
# `skill-graph` regenerates the blocks, then checks; `skill-graph-check` only
# checks (what `gate` runs once per run).
skill-graph:
	@python3 -I $(GATES)/skill_graph.py --write --root . | grep -v '^PASS:'
	@sh $(GATES)/skill-graph.sh . | tail -1

skill-graph-check:
	@sh $(GATES)/skill-graph.sh .

# The BCP 14 register: every capitalised keyword in a SKILL.md has a row in
# docs/rfc2119/2026-09-19-classification.md at its level, no SKILL.md prose uses a
# lowercase must/shall, and every skill has a register section. Also runs in `gate`.
bcp14:
	@sh $(GATES)/bcp14-registry.sh .

# Lint every skill against "The Prompting Playbook" conventions (full output).
# Promote the advisories (PP-5, PP-6, PP-7 unused-declaration) to hard failures:
# make playbook PLAYBOOK_FLAGS=--strict. This fails a fresh repo2skill scaffold
# by design: its TODO body carries no keyword.
playbook:
	@rc=0; for d in $(SKILLS); do \
		printf '\n=== %s ===\n' "$$d"; \
		sh $(GATES)/prompting-playbook.sh "$$d" $(PLAYBOOK_FLAGS) || rc=1; \
	done; exit $$rc

# Advisory "80% STE" hints (docs/writing-style.md) on the Markdown files this
# branch changes vs $(STE_BASE). */SKILL.md is out of scope (prompt bodies are not
# rewritten into STE). Always exits 0 and is NOT part of `make gate`; the gate
# runs only its unit tests (through gate-selftest). Commit first: the diff is
# against HEAD, so it does not see uncommitted edits.
STE_BASE ?= origin/main
ste:
	@files=$$(git diff --name-only --diff-filter=d $(STE_BASE)...HEAD -- '*.md' 2>/dev/null | grep -Ev '(^|/)SKILL\.md$$'); \
	 python3 $(GATES)/ste-advisory.py $$files

# Behavioural A/B against a baseline ref: does a change make skills BEHAVE better,
# or merely still pass the gates? Deliberately NOT part of `make gate` — it needs a
# baseline commit present in the clone, and SKIPs cleanly when that is unavailable.
#   make ab-validate                 # against the default baseline in the script
#   make ab-validate BASE=<git-ref>  # against any other ref
#   make ab-validate ONLY=<skill>    # only that skill's checks and rows; NOT the full gate
ab-validate: clean
	@python3 scripts/ab-validate.py $(BASE) $(if $(ONLY),--only $(ONLY))

# The same A/B run, plus a per-skill improvement report for the skills this branch
# changes: every A/B row that names the skill, its outcome eval on both arms, and a
# verdict (improved, held, not measured, worse). It writes
# docs/ab-reports/<date>-<branch>.md and rebuilds docs/ab-reports/README.md, the
# per-skill history. Commit the report with the change.
#   make ab-report [BASE=<git-ref>] [AB_REPORT_DIR=<dir>]
AB_REPORT_DIR ?= docs/ab-reports
ab-report: clean
	@python3 scripts/ab-validate.py $(BASE) --report-dir $(AB_REPORT_DIR)

# Run monitor: save the WORSE/UNPROVEN rows, the summary counts and the spec-survey
# lines once (ab-monitor-record), then report only what is new (ab-monitor; exit 3
# when anything is new). Without AB_OUTPUT it runs a full ab-validate (minutes).
#   make ab-monitor-record [AB_MONITOR_STATE=<file>] [AB_OUTPUT=<file>] [SURVEY_OUTPUT=<file>]
#   make ab-monitor        [AB_MONITOR_STATE=<file>] [AB_OUTPUT=<file>] [SURVEY_OUTPUT=<file>]
AB_MONITOR_STATE ?= .skill-contract/runs/ab-monitor-state.json
AB_MONITOR_ARGS = $(if $(AB_OUTPUT),--ab-output $(AB_OUTPUT)) $(if $(SURVEY_OUTPUT),--survey-output $(SURVEY_OUTPUT))
ab-monitor-record: clean
	@mkdir -p $(dir $(AB_MONITOR_STATE))
	@python3 scripts/ab_monitor.py record $(AB_MONITOR_STATE) $(AB_MONITOR_ARGS)
ab-monitor: clean
	@python3 scripts/ab_monitor.py check $(AB_MONITOR_STATE) $(AB_MONITOR_ARGS)

# skill-contract (docs/skill-contract/SPEC.md): the reference checker's
# conformance vectors and the end-to-end handoff proof. Also runs in `gate`.
contract: clean
	@cd $(CONTRACT_REF) && for t in test_*.py; do printf '\n=== %s ===\n' "$$t"; python3 -I "$$t" || exit 1; done

# Copy the reference checker into every skill that opts in to skill-contract.
# The gate fails an adopter whose copy differs; this is the fix it names.
contract-vendor:
	@for d in $(SKILLS); do \
		if grep -qE '^[[:space:]]+skill-contract:' "$$d/SKILL.md"; then \
			cp $(CONTRACT_REF)/contract_check.py "$$d/assets/contract_check.py"; \
			printf 'vendored: %s/assets/contract_check.py\n' "$$d"; \
		fi; \
	done

# Gate a single skill: make gate-skill SKILL=base-in-reality
gate-skill: clean
	@test -n "$(SKILL)" || { echo "usage: make gate-skill SKILL=<dir>"; exit 2; }
	@sh $(GATES)/validate-skill.sh "$(SKILL)"
	@sh $(GATES)/scan-leaks.sh "$(SKILL)"
	@sh $(GATES)/prompting-playbook.sh "$(SKILL)" $(PLAYBOOK_FLAGS)
	@if [ -f "$(SKILL)/PARAMETERS.md" ]; then \
		scratch=$$(mktemp -d); \
		sh $(GATES)/dry-run-replay.sh "$(SKILL)" "$$scratch"; st=$$?; \
		rm -rf "$$scratch"; \
		[ $$st -eq 0 ] || exit $$st; \
	fi
	@sh $(GATES)/frontmatter-standard.sh "$(SKILL)"
	@sh $(GATES)/asset-paths.sh "$(SKILL)"
	@sh $(GATES)/python-interpreter.sh "$(SKILL)"
	@sh $(GATES)/skill-contract.sh "$(SKILL)"
	@for t in "$(SKILL)"/assets/test_*.py; do \
		[ -f "$$t" ] || continue; \
		out=$$(cd "$(SKILL)/assets" && python3 "$$(basename "$$t")" 2>&1) || { printf '%s\n' "$$out" | tail -5; exit 1; }; \
		printf 'UNIT %s: %s\n' "$$t" "$$(printf '%s\n' "$$out" | grep -oE 'OK( \(skipped=[0-9]+\))?|Ran [0-9]+ tests' | tr '\n' ' ')"; \
	done
	@for t in "$(SKILL)"/assets/test_*.sh; do \
		[ -f "$$t" ] || continue; \
		if grep -q '^# gate: integration' "$$t"; then \
			printf 'UNIT %s: SKIP (integration — make test-integration)\n' "$$t"; \
			continue; \
		fi; \
		grep -q '^# gate: offline' "$$t" || { printf "FAIL %s: no '# gate:' marker (offline|integration)\n" "$$t"; exit 1; }; \
		out=$$(sh "$$t" 2>&1) || { printf '%s\n' "$$out" | tail -5; exit 1; }; \
		printf 'UNIT %s: %s assertion(s) passed\n' "$$t" "$$(printf '%s\n' "$$out" | grep -cE '^PASS')"; \
	done
	@sh $(GATES)/run-eval.sh "$(SKILL)"
	@printf '\nGATE_RESULT: PASS\n'

# Remove build artifacts that pollute scan-leaks (e.g. __pycache__/*.pyc).
clean:
	@find . -type d -name '__pycache__' -prune -exec rm -rf {} + 2>/dev/null || true
	@find . -type f -name '*.pyc' -delete 2>/dev/null || true
