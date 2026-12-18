#!/usr/bin/env python3
"""conductor.py — the factory-conductor state machine.

Runs a task plan end to end: schedules tasks into waves from their
`depends_on`, records every step in an append-only autonomy log, and keeps
the run's state in one file so a stopped run can be resumed.

The run directory is <root>/.skill-contract/runs/<run-id>/, holding
state.json (rewritten atomically) and autonomy-log.jsonl (append-only, one
JSON object per line, each with `at` in RFC 3339 UTC and `event`). It is
git-ignored and never committed.

Usage:
    python3 conductor.py init --plan <task-plan envelope> [--root <repo>] [--budget JSON] [--agents <plugin>]
                                                                       # prints RUN: <id>
    python3 conductor.py gate --action <class> [--root <repo>]         # GATE: COVERED|ASK
    python3 conductor.py next [--root <repo>] [--max N]                # READY: T1 T2 | STOP:
    python3 conductor.py status [--root <repo>]                        # one STATUS: line per task
    python3 conductor.py resume [--root <repo>]                        # READY:, NEXT: lines
    python3 conductor.py start <task> [--owner ID] [--root <repo>]     # START: <task> <worktree>
    python3 conductor.py verify <task> [--root <repo>]                 # VERIFY: <task> pass <sha>|fail
    python3 conductor.py review <task> --verdict pass|fail [--detail T] [--reviewer ID]
                                                                       [--root <repo>]
    python3 conductor.py evidence <task> --verifier ID [--root <repo>]  # EVIDENCE: <task> pass <sha>
                                                                       #   | reject <reason>
    python3 conductor.py trail [--out FILE] [--root <repo>]            # TRAIL: <json> per task
    python3 conductor.py merge <task> [--root <repo>]                  # MERGE: <task> <sha>
    python3 conductor.py park <task> --reason R [--root <repo>]        # PARK: <task> <reason>
    python3 conductor.py decision <task> --question Q [--root <repo>]  # PARK: <task> new_human_decision
    python3 conductor.py usage <task> [--dispatch N] --tokens N [--usd X] [--source T] [--root <repo>]
                                                                       # USAGE: <task> dispatch=<n> ...
    python3 conductor.py usage <task> --unknown [--dispatch N] --by NAME [--root <repo>]
                                                                       # USAGE: <task> dispatch=<n> unknown by=<name>
    python3 conductor.py usage --file F [--root <repo>]                # USAGE: | PROBLEM: line <n>: ...
    python3 conductor.py finish [--root <repo>] [--push-cmd JSON] [--pr-cmd JSON] [--retry-remote]
                                                                       # FINISH: <envelope path>
    python3 conductor.py brief reviewer <task> --plan <task-plan envelope> --base <ref>
                               [--head <ref>] [--root <repo>]          # the filled reviewer brief;
                                                                       #   needs no run, writes nothing
    python3 conductor.py brief verifier <task> --plan <task-plan envelope> --base <ref>
                               [--head <ref>] [--root <repo>]          # the verifier brief, plan slots
                                                                       #   filled; a celled task's cells
                                                                       #   listed; the features slot is the
                                                                       #   declared ones, then every feature
                                                                       #   whose anchor the diff from the
                                                                       #   merge base touches (the gate's
                                                                       #   rule); needs no run, writes nothing

Gates. `init` validates the task-plan/v1 envelope with the vendored checker (C3-C7,
fresh subjects, a schedulable plan, and a runnable command on every verify step: a task
with no verify step, or a step whose command is null or empty, is refused with
FAIL: task <id> verify step <n> has no command, exit 2; a malformed `min_tier` or
`clauses`, one without the other, or either in a plan with no `verification` block is
refused first with FAIL: task <id> <field>: <why>, exit 2; so is a `cells` that is not a
non-empty list of distinct <Name>.<variant> x <surface> cells, or one in a plan with no
`verification` block: FAIL: task <id> cells: <why>, exit 2), then requires `check-grant` to cover
local_reversible for that plan (`--subject <plan envelope>`, so a grant covers only the
plan it pins) on the current branch, which must match the grant's branch_pattern and
not be the default branch. It cuts factory/<plan-slug> from the current branch (that
name must match branch_pattern too), checks it out in the root and writes the state.
`start`, `merge` and `resume` re-run check-grant before they act and proceed ONLY on
exit 0; an ASK prints GATE: ASK <reason>, stops the run with grant_ask and exits 3.
`resume` lifts a grant_ask stop once a grant covers the run again; no other stop. While
the grant still asks, resume prints NEXT: run ask (a human renews the grant, then resume
again). `finish` gates its integration re-run too (see Finish).
`verify` is gated too. Later gates ask whether *some* grant covers this plan now: they
do not pin the grant id read at `init`, so a newer grant a same-user process writes for
the same plan would cover the run (a residual under spec section 7a). A git older than
2.31 fails every gate closed (GATE: ASK reason=git-too-old).

Budgets (the grant's `budget`; --budget may only tighten a key the grant sets, or add
one it does not; unknown keys in the grant are warned about, logged and dropped):
wall_clock_min (from init; checked by next, start, verify, review and merge),
max_dispatches (one per executor start, per repair send-back after a failing verify or
review, and per reviewer after a passing verify; a task that needs a dispatch past the
cap parks with budget_dispatches; when neither the grant nor --budget sets it, init
derives n_tasks * per_attempt * (1 + max_repairs_per_task), per_attempt being 2
(executor, reviewer) or 3 under the evidence gate (plus a verifier), records it in the state and in
budget_derived, and logs derived: true on the init event, so cost is always bounded),
max_repairs_per_task (every failing verify or review
after the first is a repair; at the cap the task parks with verify_red_after_repairs, and
the run goes on;
DEFAULT_REPAIRS = 2 when neither the grant nor --budget sets it, recorded in the state)
and max_parallel (default 2; start refuses past it, next --max is clamped to it) are
enforced.
max_tokens and max_usd are recorded and reported, and enforced only when the budget's
`enforce` list names their metric ("tokens", "usd"; opt-in, init refuses a metric whose
cap is unset, and --budget may add a metric but never drop one the grant enforces). The
runtime does not expose usage to this tool, so the agent reports it: `usage <task>
[--dispatch N] --tokens N [--usd X] [--source T]` meters dispatch N, or else the latest
finished dispatch of the task that has no entry yet (trust claimed; exit 2 when there is
none, so nothing is metered twice, and for a negative, non-finite or past-the-ceiling
figure or total (10^12 tokens, 10^9 usd), or no usd while usd is enforced), and `usage
--file F` applies JSON-lines records {task, dispatch, tokens, usd, source} to exactly the
dispatch each names (trust low; a bad record, including one for a dispatch already
metered, prints PROBLEM: line <n>: <why> and is skipped, the others apply; exit 3 when
any record was a problem). `usage <task> --unknown --by NAME` is a human's attestation
that a dispatch's figures cannot be known (trust unknown, no figures): it meters the
dispatch, and the totals leave it out. On a run stopped for good (not grant_ask or
budget_unmetered), `usage` may meter a dispatch still in flight. A dispatch (one `dispatch` log event: an executor start,
a repair, a reviewer, a verifier, or a resume NEXT: line) is finished once a later
verify, review, evidence or park event names its task. Entries go to state.json
(`usage`, written only once there is one) and the log. Nothing here opens a socket.
With `enforce`, when a task is ready and nothing is in flight, `next`, `start` and
`resume` stop the run, before the other rules and in order, with budget_unmetered (a
finished dispatch has no entry, or no figure for an enforced metric), budget_tokens (the
claimed tokens reach max_tokens) or budget_usd (the claimed usd reach max_usd). While
work is in flight, next prints no READY: and start refuses (exit 2); no repair, verifier
redo or resume executor goes out (the task parks with the spend reason), and only the
current attempt's reviewer and verifier do: at most two dispatches past the stop per
in-flight task. `resume` lifts a budget_unmetered stop once every finished dispatch is
metered (until then it prints NEXT: run ask, and `watch` treats it as waiting on the
human); budget_tokens and budget_usd are never lifted. `next` stops the run (STOP:
<reason>, exit 3) on, in order, the spend stops above, budget_wall_clock,
budget_dispatches, no_ready_tasks. `decision` parks a task with new_human_decision and
the run goes on.

Each task runs in its own git worktree, <run>/wt/<task>, on the task branch
<run_branch>--<task>. (Not <run_branch>/<task>: git cannot keep a ref
refs/heads/factory/p/T1 beside the run branch refs/heads/factory/p.) `verify`
re-runs the task's verify commands there, as argv lists, never through a shell;
that re-run is the proof. The commands are re-read from the pinned plan file
(which must still match plan_sha256), never from state.json; the worktree must
be clean, and the commit proven is recorded as verified_head. The commands run
in a fresh detached checkout of that commit (<run>/verify/<task>-<sha>), removed
afterwards, so files the worktree ignores cannot make a verify pass; each
command's process group is killed when it ends (a child that calls setsid()
escapes that). A stopped run refuses start,
verify, review and merge with STOP: <reason>. `merge` merges
that pinned sha, never the branch name, and refuses if the branch has moved. `merge` needs a passing verify and a passing review,
and the run branch checked out, clean, at --root. A task with no commit of its own parks
with no-commits (exit 3): retrying could never change that. A merge of the pinned sha already on
the run branch's first-parent line (a crash between the root's fast-forward and saving state)
is recorded as proven, logged with recovered: true, and exits 0. The --no-ff merge runs in an
isolated clone (<run>/merge/<task>-<sha>, no inherited config, attributes, merge
drivers or hooks); the root then fetches that merge commit (GIT_ALLOW_PROTOCOL=file)
and fast-forwards to it, and merge_commit records that sha. A fast-forward git refuses while
the root HEAD has not moved (an untracked file in the way) exits 2 and leaves the task
reviewing, so merge can run again. It then removes the worktree and deletes
the task branch. A conflict parks the task and never touches the root; a root that
moved meanwhile, or a fast-forward that left HEAD anywhere but where it was, parks it and
stops the run. Every
conductor git call ignores hooks, fsmonitor, replace refs, grafts and the
commit-graph.

Accepted residuals (spec section 7a, a hostile executor running as the same user):
tampering with loose objects in the shared object store (N2) or planting
objects/info/alternates (N3), and committed code that reads the executor's
uncommitted files by path (N11), are not caught here; CI re-running the checks on
the pushed branch is the independent re-check.

Finish. `finish` ends a run, stopped or not. On a stopped run it first parks every
running, verifying or reviewing task with in_flight_at_stop (a stopped run takes no
further step, so they could never finish); on a run that is not stopped it refuses
while a task is in flight. Then, before the envelope and before any remote step, it
re-runs every proven task's verify commands on the run branch's head (the integration
re-run: the same isolated checkout, symlink check, env and timeout verify uses), logs an
`integration` event and prints INTEGRATION: pass <sha> or one INTEGRATION: fail <task>
<command> per failing command. A failing re-run records the stop integration_red (the
earlier reason kept as `previous`), still writes the envelope as evidence, prints
STOP: integration_red after FINISH: and exits 3: the red run branch is never pushed and no
PR is opened, and `--retry-remote` refuses it (exit 2). The re-run executes the
repository's code, so it is gated with local_reversible: on an ASK nothing runs,
INTEGRATION: skipped grant_ask is printed, the envelope records integration.skipped, and
the run stops with grant_ask (exit 3), unpushed. `finish --retry-remote` on such a run
re-gates: while the grant still asks it prints STOP: grant_ask (3); once one covers the
run it re-runs the integration on the head the skip recorded (a run branch that moved since
is refused, exit 2), writes a NEW envelope (the old path
kept as finished.superseded) and goes on to the push and the PR. Otherwise a later
`finish` reads the recorded result and never re-runs it. It writes a run-result/v1
envelope under .skill-contract/envelopes/ and prints FINISH: <path>. That local write is
deliberately not gated (no check-grant for local_reversible): a revoked or expired grant
must still let a run end and report what it did.
The envelope's subjects pin the plan envelope and the grant read at init; its payload
carries each task's status, verify re-runs (commands in the plan's {python} form),
review, merge commit and park reason, the stop, the budget (max_tokens and max_usd
recorded, and enforced only as `enforce` says), the usage totals {tokens, usd, entries,
unmetered, trust} when the budget sets enforce or an entry exists, and the worktrees a merge-conflict park kept (never deleted
here), and the integration result. Its assertions are one passed `verify:<task>` per
proven task, carrying the task's first verify command as the plan wrote it, plus one
`integration:<head, 12 chars>`, passed or failed, when the integration re-run ran anything; `init` refuses a plan whose verify
commands break the checker's C6 command rule, so that assertion is always valid.
log_sha256 is the sha256 of the log's first log_bytes bytes, which end with the `finish`
event: the log is append-only, so the gate, push and pr events after it never change
that prefix. A crash between logging `finish` and saving state leaves the run
unfinished; a re-run writes a second finish event and a second envelope (a new id,
nothing overwritten), which is harmless.
Then `gate push_branch`, and on COVERED the --push-cmd (default: git push -u origin
<run_branch>), only while the root is on the run branch. The push command must be
`git push [--set-upstream|--porcelain|--quiet|-u|-q] <remote> <run_branch>`: no force,
no refspec, no other branch or option. The conductor then rewrites the run branch to the
explicit, non-forced refspec refs/heads/<rb>:refs/heads/<rb>, so a remote.<name>.push
mapping planted in the shared .git/config cannot retarget or force it. Residual (spec
section 7a, hostile same-user config): pushurl, url.<base>.pushInsteadOf, receivepack and
core.sshCommand can redirect WHERE the push goes, but cannot force it or change which
branch it updates. It runs with GIT_ALLOW_PROTOCOL=file:git:http:https:ssh, so a planted
url.<x>.insteadOf cannot turn it into an ext:: command. Like every conductor git call it runs with core.hooksPath=/dev/null
(spec section 7a), so the user's own pre-push hooks do NOT run.
Then `gate open_pr`, and on COVERED the --pr-cmd (default: gh pr create --title <plan
title> --base <base branch> --body-file <tmp>), the body built from the payload with all
plan, park and review text inside inline code spans. The --pr-cmd is allowlisted like the
push (pr_cmd_problem): `gh pr create` with only --title {title}, --base {base_branch} and
--body-file {body_file}, each at most once; anything else exits 2 before any remote step,
and it is checked again right before the PR step runs. The commands are JSON argv lists; a
token that is exactly {run_branch}, {base_branch}, {title} or {body_file} is replaced.
The first ASK prints GATE: ASK, skips the rest and exits 3 (the run's recorded stop is
left as it was); a failed step exits 3 too. Completed steps are recorded (finished.pushed,
finished.pr, with the envelope's sha256: --retry-remote refuses, exit 2, an envelope
that changed since). A later `finish` prints the same FINISH: line; while a step is pending it
also prints REMOTE: pending push|pr and exits 3, and `finish --retry-remote` re-gates and
runs just the pending steps. When the PR command's output holds a URL
https://<host>/<owner>/<repo>/pull/<n>, finish writes a second run-result envelope (a
revision of the first: payload plus pr {number} and replaces {id, path, sha256}), prints
PR: <n> <path>, and records it as finished.envelope (the old path as finished.superseded),
so later commands read it; no URL, no second envelope. The push sends <integration head>:refs/heads/<rb>, and
refuses (exit 2) when the run branch has moved since the integration re-run verified it.
Once finished, next, start, verify, review, merge, park and decision refuse with exit 2
("run finished"); resume prints FINISH: and NEXT: run finish (a remote step is pending:
run finish --retry-remote) or NEXT: run done, exit 0.

Evidence gate (spec 5.1). A plan payload with a `verification` block ({"skill": <verify
skill dir>, "evidence_dir": ".verify"}) makes every task name `features`; `start` records
the owner (--owner, required), `review` the reviewer (--reviewer, required, never the
owner), and `evidence <task> --verifier ID` judges the verified head: verifier != owner,
every declared feature mapped at that head, and for every touched feature (declared, plus
those whose anchors the diff touches) a verify-evidence/v1 record at
<evidence_dir>/<instance>/<feature>/<head>/evidence.json with the same sha, this verifier,
a pass and intact artifacts, from an instance whose doctor.json at the head is ok. Last,
a task whose pinned plan gives it `cells` needs each cell listed in the `cells` of the
accepted record of one of its touched features: else reject cell-unproven <cell> (a new
verifier on the same head, bounded like every verifier redo), or reject cells-unreadable
(park) when the pinned value cannot be read. `merge`
needs that verdict on the pinned head and re-reads the records after its grant gate. The
independence partition (spec 5.2) is computed at init and logged on the init event; the
trail (spec 5.3) is printed by `trail` and carried in the run result. See
references/run-protocol.md, "Evidence gate".

Run id grammar: run-<yyyymmddThhmmssZ>-<6 hex>.
Exit 0 success; 2 usage or invalid input; 3 the run must stop.
"""
import sys

if sys.version_info < (3, 10):
    sys.stderr.write("conductor.py needs Python >= 3.10, found %d.%d\n"
                     % sys.version_info[:2])
    sys.exit(2)

import argparse  # noqa: E402
import contextlib  # noqa: E402
import datetime as _dt  # noqa: E402
import glob  # noqa: E402
import hashlib  # noqa: E402
import json  # noqa: E402
import math  # noqa: E402
import os  # noqa: E402
import re  # noqa: E402
import secrets  # noqa: E402
import shlex  # noqa: E402
import shutil  # noqa: E402
import signal  # noqa: E402
import subprocess  # noqa: E402
import tempfile  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import contract_check as CC  # noqa: E402  (the vendored skill-contract checker, same dir)
import reentry as R  # noqa: E402  (the run lock and the lease, same dir)

RUN_ID_RE = r"^run-[0-9]{8}T[0-9]{6}Z-[0-9a-f]{6}\Z"
STATUSES = ("pending", "running", "verifying", "reviewing", "proven", "parked", "blocked")
# verify_red_after_repairs is a park reason, not a stop: parking never stops the run.
# integration_red is recorded by finish: the merged run branch failed a proven task's
# own checks, so it is never pushed.
STOP_REASONS = ("budget_wall_clock", "budget_dispatches", "grant_ask",
                "new_human_decision", "no_ready_tasks", "integration_red",
                "reentry_exhausted", "budget_unmetered", "budget_tokens", "budget_usd")
DEFAULT_PARALLEL = 2
DEFAULT_REPAIRS = 2  # max_repairs_per_task when neither the grant nor --budget sets it
TASK_PLAN_KIND = "https://github.com/dhanesh/agent-skills/skill-contract/task-plan/v1"
RUN_RESULT_KIND = "https://github.com/dhanesh/agent-skills/skill-contract/run-result/v1"
CONDUCTOR_SKILL = "factory-conductor"
CONDUCTOR_VERSION = "1.12.0"
# The task-plan/v1 fields this conductor knows (spec-first-planning's task-plan schema
# properties, plus the top-level `critical` list). An installed conductor cannot read
# the planner's schema, so the list lives here; docs/skill-contract/task-plan-fields.md
# is the registry both sides are tested against. A field path is its name at the top
# level and tasks[].<name> for a task field. init WARNs once per unknown path and
# refuses an unknown path that the plan's `critical` list names (plan_field_problems).
KNOWN_PLAN_FIELDS = (
    "constraints", "coverage", "critical", "decisions", "ideas", "intake_items",
    "required_truths", "spec", "tasks", "title", "uncovered", "verification",
    "tasks[].cells", "tasks[].clauses", "tasks[].depends_on", "tasks[].features",
    "tasks[].id", "tasks[].independence", "tasks[].min_tier", "tasks[].predicate",
    "tasks[].requirement_ids", "tasks[].title", "tasks[].verify", "tasks[].where")
PLAN_FIELDS_URL = ("https://github.com/dhanesh/agent-skills/blob/main/docs/skill-contract/"
                   "task-plan-fields.md")
PLAN_FIELDS_HINT = ("see %s and reinstall factory-conductor from "
                    "https://github.com/dhanesh/agent-skills" % PLAN_FIELDS_URL)

ACTIVE = ("running", "verifying", "reviewing")
FINAL = ("proven", "parked", "blocked")
TASK_FIELDS = ("status", "depends_on", "verify", "repairs", "branch", "worktree",
               "verify_runs", "verified_head", "review", "merge_commit", "park_reason",
               "failures", "question", "owner", "dispatched_at", "evidence", "features",
               "serial_after", "verifier_redos")
# The evidence gate (spec 5.1). A plan whose payload carries a `verification` block
# ({"skill": <repo-relative verify-<app> skill dir>, "evidence_dir": ".verify"}) runs
# under it: every task names the feature-map ids it proves, and a head merges only
# with a passing `evidence` verdict. The records are the ones
# verification-skill-forge's verify_evidence.py writes.
EVIDENCE_SCHEMA = "verify-evidence/v1"
DEFAULT_EVIDENCE_DIR = ".verify"
FEATURE_ID_RE = r"^[a-z][a-z0-9]*(-[a-z0-9]+)*\Z"
SHA_RE = r"^[0-9a-f]{40}\Z"
# A reject the verifier can fix by recording again (a fresh verifier dispatch); the
# other rejects park the task (feature-unmapped, no-features) or send it back to its
# executor (evidence-failed: the app did the wrong thing).
# contract-changed: in a tiered plan the task's head changed a feature's `## Contract`
# against the run base (contract_changed); a human decides whether the contract moves.
# cells-unreadable: a celled task's `cells` cannot be read from the pinned plan (S1).
EVIDENCE_PARK = ("feature-unmapped", "no-features", "feature-map-unreadable",
                 "evidence-diff-unreadable", "tier-field-unreadable", "contract-changed",
                 "cells-unreadable")
# Rejects that send the task back to its executor: the app did the wrong thing
# (evidence-failed), a clause lacks a record at the plan's min_tier
# (tier-below-required), or in a tiered plan the task's diff adds a Rust escape hatch
# (escape-hatch, escape_hatch_hits): the executor can remove it, and a task that truly
# needs one spends its repair budget and parks for a human.
EVIDENCE_REPAIR = ("evidence-failed", "tier-below-required", "escape-hatch")
EVIDENCE_DIR_RE = r"^\.[A-Za-z0-9_-][A-Za-z0-9._-]*\Z"
# Proof tiers (the second slice). A task in a gated plan MAY carry `min_tier` (the
# weakest tier its clauses accept) and `clauses` (<feature>:C<n> refs, its feature among
# the task's features), always together. init refuses a malformed pair (plan_tier_problems).
TIERS = ("proved", "bounded", "property", "runtime")
CLAUSE_RE = r"[a-z][a-z0-9]*(-[a-z0-9]+)*:C[1-9][0-9]*"
# Ontology cells. A task in a gated plan MAY carry `cells`: the "<Name>.<variant> x
# <surface>" cells its requirement covers. A copy of ontology_grammar.parse_cell's form
# (NAME_RE and _CELL_RE), not an import, so this file stays self-contained;
# test_conductor_cells.py checks the two agree. init refuses a malformed list
# (plan_cell_problems); the evidence gate rejects a cell that no accepted record lists.
CELL_NAME_RE = re.compile(r"[A-Za-z][A-Za-z0-9_-]*")
CELL_RE = re.compile(r"^(\S+?)\.(.+?)\s+x\s+(.+)$")
CELL_FORM = "<Name>.<variant> x <surface>"
# The tools each recorded tier accepts (verify_evidence.py's TIER_TOOLS), and the tiers
# whose record must also hold a caught mutant. runtime has no proof record: the
# feature's accepted evidence.json meets it.
TIER_TOOLS = {"proved": ("verus",), "bounded": ("kani",),
              "property": ("proptest", "hypothesis", "fast-check", "rapid")}
MUTANT_TIERS = ("bounded", "property")
MUTANT_ARTIFACTS = ("mutant.patch", "mutant.exit", "mutant.stdout", "mutant.stderr")
# A copy of verify_evidence.py's runner rule (RUNNERS, WRAPPERS, runner_matches) and
# FAILURE_SIGNATURES. A proof record counts only when its stored argv runs its stored
# tool, so a record whose --tool labels another command never meets a tier.
# test_conductor_tiers checks that both copies are equal on one shared vector list.
RUNNERS = {"verus": (("verus",), ("cargo", "verus")),
           "kani": (("kani",), ("cargo", "kani")),
           "hypothesis": (("pytest",), ("python", "-m", "pytest"),
                          ("python3", "-m", "pytest")),
           "proptest": (("cargo", "test"),),
           "fast-check": (("vitest",), ("jest",)),
           "rapid": (("go", "test"),)}
WRAPPERS = (("uv", "run"), ("poetry", "run"), ("pdm", "run"), ("pipenv", "run"),
            ("hatch", "run"), ("pnpm", "exec"), ("yarn",), ("bunx",), ("npx",))
PYTHON_RE = re.compile(r"^python(3(\.\d+)?)?\Z")
FAILURE_SIGNATURES = {
    "kani": {"require": (r"VERIFICATION:- FAILED",),
             "reject": (r"error\[E\d+\]", r"could not compile")},
    "proptest": {"require": (r"test result: FAILED", r"minimal failing input"),
                 "reject": (r"error\[E\d+\]", r"could not compile")},
    "hypothesis": {"require": (r"Falsifying example", r"\b\d+ failed\b"),
                   "reject": (r"errors? during collection", r"ERROR collecting")},
    "fast-check": {"require": (r"Property failed after \d+ tests?",),
                   "reject": (r"Test suite failed to run", r"error TS\d+")},
    "rapid": {"require": (r"--- FAIL", r"\[rapid\] failed"),
              "reject": (r"\[build failed\]", r"\[setup failed\]")},
}


def _runner_word(word):
    """A python interpreter name counts as python (python, python3, python3.12)."""
    return "python" if PYTHON_RE.match(word) else word


def runner_matches(tool, argv):
    """True when argv runs tool: after at most one leading wrapper, argv starts with one
    of RUNNERS[tool], word for word. An argv[0] with a '/' never matches, because a path
    names a file the caller chose, not the tool on PATH. An argv that is not a list of
    strings never matches."""
    if not isinstance(argv, list) or not all(isinstance(a, str) for a in argv):
        return False
    if not argv or "/" in argv[0]:
        return False
    rests = [argv] + [argv[len(w):] for w in WRAPPERS if tuple(argv[:len(w)]) == w]
    for rest in rests:
        if not rest or "/" in rest[0]:
            continue
        for runner in RUNNERS.get(tool, ()):
            head = rest[:len(runner)]
            if len(head) == len(runner) and \
                    [_runner_word(head[0])] + head[1:] == \
                    [_runner_word(runner[0])] + list(runner[1:]):
                return True
    return False
EVIDENCE_REDO = ("verifier-missing", "writer-is-verifier", "evidence-missing",
                 "evidence-stale-sha", "evidence-sha-mismatch", "evidence-verifier-mismatch",
                 "evidence-malformed", "evidence-artifact-missing",
                 "evidence-artifact-altered", "doctor-missing", "doctor-red",
                 "cell-unproven")
# cell-unproven: no accepted record of a touched feature lists one of the task's cells.
# Cell evidence lives outside the repository, so a repair would force an empty commit; a
# new verifier drives the cell on the same head instead (a verifier that cannot drive it
# records a fail naming it, which takes the evidence-failed repair route).
# Every reason evidence_verdict can return is in exactly one of EVIDENCE_PARK,
# EVIDENCE_REDO, or EVIDENCE_REPAIR; test_conductor_evidence checks it.
# Budget keys and the values each accepts. max_tokens and max_usd are recorded and
# reported; they are enforced only for the metrics `enforce` names (opt-in: the runtime
# does not expose usage to this tool, so the agent reports it with `usage`).
BUDGET_KEYS = {"wall_clock_min": "number", "max_dispatches": "count",
               "max_repairs_per_task": "count", "max_parallel": "positive",
               "max_tokens": "count", "max_usd": "number", "enforce": "enforce"}
BUDGET_NOTE_TEXT = ("max_tokens/max_usd recorded, not enforced "
                    "(the runtime does not expose usage)")
BUDGET_NOTE = "STATUS: budget " + BUDGET_NOTE_TEXT
# Spend metering (opt-in per grant). `enforce` names the metrics whose cap stops the run;
# each needs its cap in the budget. A dispatch is finished once a later outcome event
# (verify, review, evidence or park) for its task is in the log; each finished dispatch
# needs one usage entry (`usage`), with a figure for every enforced metric.
SPEND_CAPS = {"tokens": "max_tokens", "usd": "max_usd"}
SPEND_STOPS = ("budget_unmetered", "budget_tokens", "budget_usd")
OUTCOME_EVENTS = ("verify", "review", "evidence", "park")
# finish's remote steps. Each is an argv list (never a shell); a token that is exactly
# {run_branch}, {base_branch}, {title} or {body_file} is replaced (see expand_cmd).
DEFAULT_PUSH_CMD = ["git", "push", "-u", "origin", "{run_branch}"]
DEFAULT_PR_CMD = ["gh", "pr", "create", "--title", "{title}", "--base", "{base_branch}",
                  "--body-file", "{body_file}"]
REMOTE_TIMEOUT = 300
RUNS_DIR = os.path.join(".skill-contract", "runs")
STATE_FILE = "state.json"
LOG_FILE = "autonomy-log.jsonl"
WT_DIR = "wt"
VERIFY_DIR = "verify"
MERGE_DIR = "merge"
TASK_BRANCH_SEP = "--"
TASK_ID_RE = r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}\Z"
VERIFY_TIMEOUT = 600
TAIL = 2000
GIT_SCRUB = ("GIT_DIR", "GIT_WORK_TREE", "GIT_INDEX_FILE", "GIT_COMMON_DIR",
             "GIT_CEILING_DIRECTORIES")


class PlanError(Exception):
    """The plan cannot be scheduled: a cycle, or a dependency that does not exist."""


class StateError(Exception):
    """state.json is unreadable or does not have the shape of a run's state."""


REQUIRED_KEYS = ("root", "run_id", "plan_envelope", "plan_sha256", "grant_id",
                 "run_branch", "base_branch", "created_at", "tasks", "order")


# Copied (not imported — skills stay self-contained) into
# spec-first-planning/assets/spec_to_tasks.py's own waves(), for that skill's
# --waves output. That copy sorts task ids numerically (key=lambda t: int(t[1:]),
# so T10 sorts after T2); this one still uses a plain sorted() below.
def waves(tasks):
    """Group task ids into waves. Every id in a wave is independent of the others."""
    for k, t in tasks.items():
        deps = t.get("depends_on") or []
        if not isinstance(deps, list) or not all(isinstance(d, str) for d in deps):
            raise PlanError("task %s: depends_on must be a list of task id strings" % k)
    unknown = {d for t in tasks.values() for d in t.get("depends_on") or []} - set(tasks)
    if unknown:
        raise PlanError("depends_on names unknown task(s): %s" % ", ".join(sorted(unknown)))
    left = {k: set(v.get("depends_on") or []) for k, v in tasks.items()}
    out = []
    while left:
        wave = sorted(k for k, deps in left.items() if not deps)
        if not wave:
            raise PlanError("depends_on has a cycle among: %s" % ", ".join(sorted(left)))
        out.append(wave)
        for k in wave:
            del left[k]
        for deps in left.values():
            deps.difference_update(wave)
    return out


def _now():
    return _dt.datetime.now(_dt.timezone.utc)


def _rfc3339(when):
    return when.astimezone(_dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def new_run_id(now=None):
    """A fresh run id: run-<yyyymmddThhmmssZ>-<6 hex>."""
    when = now or _now()
    if when.tzinfo is None:  # a naive datetime is taken as UTC, not local time
        when = when.replace(tzinfo=_dt.timezone.utc)
    when = when.astimezone(_dt.timezone.utc)
    return "run-%s-%s" % (when.strftime("%Y%m%dT%H%M%SZ"), secrets.token_hex(3))


def run_dir(root, run_id):
    """The run directory for run_id under root."""
    if not re.match(RUN_ID_RE, run_id):
        raise ValueError("not a run id: %r" % run_id)
    return os.path.join(root, RUNS_DIR, run_id)


def current_run(root):
    """The newest run directory under root that holds a state.json, or None.

    Run ids start with their UTC creation time, so the newest sorts last."""
    base = os.path.join(root, RUNS_DIR)
    try:
        names = os.listdir(base)
    except FileNotFoundError:
        return None
    runs = sorted(n for n in names if re.match(RUN_ID_RE, n)
                  and os.path.isfile(os.path.join(base, n, STATE_FILE)))
    return os.path.join(base, runs[-1]) if runs else None


# Plugin agent types (software-factory plugin, phase 2 spec R1-R2). `init --agents <prefix>`
# records the prefix; each dispatch then logs the agent type its role maps to, so the trail
# shows which agent definition, with which tool limits, ran each executor, repair, reviewer
# and verifier. A run without --agents logs agent_type null and keeps its old state shape.
AGENT_PREFIX_RE = r"^[a-z0-9][a-z0-9-]{0,63}$"
AGENT_ROLES = {"executor": "factory-executor", "repair": "factory-executor",
               "reviewer": "factory-reviewer", "verifier": "factory-verifier"}


def agent_type(st, kind):
    """The plugin agent type for a dispatch kind, or None when the run has no --agents."""
    prefix = (st.agents or {}).get("prefix")
    if not prefix or kind not in AGENT_ROLES:
        return None
    return "%s:%s" % (prefix, AGENT_ROLES[kind])


class State:
    """One run's state. `save()` rewrites state.json atomically; `log()` only appends."""

    def __init__(self, data, directory):
        self.dir = directory
        self.root = data["root"]
        self.run_id = data["run_id"]
        self.plan_envelope = data["plan_envelope"]
        self.plan_sha256 = data["plan_sha256"]
        self.grant_id = data["grant_id"]
        self.run_branch = data["run_branch"]
        self.base_branch = data["base_branch"]
        self.created_at = data["created_at"]
        self.budget = dict(data.get("budget") or {})
        # Budget keys init derived rather than read from the grant or --budget.
        self.budget_derived = list(data.get("budget_derived") or [])
        self.dispatches = data.get("dispatches", 0)
        # Usage entries (`usage`); the key is written only once there is one, so a run
        # that never meters keeps the state it had before spend metering.
        self.usage = list(data.get("usage") or [])
        self.stopped = data.get("stopped")
        self.finished = data.get("finished")
        self.tasks = data["tasks"]
        self.order = list(data["order"])
        self.verification = data.get("verification")
        self.partition = data.get("partition") or {}
        # Written only when init got --agents, so a run without it keeps its old state.
        self.agents = data.get("agents")

    @property
    def state_path(self):
        return os.path.join(self.dir, STATE_FILE)

    @property
    def log_path(self):
        return os.path.join(self.dir, LOG_FILE)

    @classmethod
    def new(cls, root, run_id, plan, plan_envelope, plan_sha256, grant_id,
            run_branch, base_branch, budget, budget_derived=(), verification=None,
            agents=None):
        """Validate the plan, create the run directory, write state.json and log `init`.

        Raises PlanError on a malformed plan, before anything is written."""
        order, plan_tasks = _plan_tasks(plan)
        schedule = waves({k: {"depends_on": t["depends_on"]} for k, t in plan_tasks.items()})
        budget = dict(budget or {})
        check_budget(budget)
        check_enforce_caps(budget)
        part = partition(order, plan_tasks, gated=bool(verification))
        tasks = {}
        for tid in order:
            t = plan_tasks[tid]
            feats = t.get("features") if isinstance(t.get("features"), list) else []
            tasks[tid] = {"status": "pending", "depends_on": list(t["depends_on"]),
                          "verify": t.get("verify"), "repairs": 0, "branch": None,
                          "worktree": None, "verify_runs": [], "review": None,
                          "verified_head": None, "merge_commit": None, "park_reason": None,
                          "features": [f for f in feats if isinstance(f, str)],
                          "serial_after": sorted({x["after"] for x in part["serialized"]
                                                  if x["task"] == tid}),
                          "owner": None, "dispatched_at": None, "evidence": None}
        root = os.path.abspath(root)
        directory = run_dir(root, run_id)
        os.makedirs(directory, exist_ok=False)
        _ignore_runs_dir(os.path.dirname(directory))
        # The whole .skill-contract/ is local state (plan and grant envelopes, the ledger,
        # workflow state). Left untracked, it dirties `git status`, and an agent then tries
        # to append it to .git/info/exclude, which Claude Code refuses in an unattended run
        # (bench run R16). A `*` .gitignore inside it keeps it out with no .git write.
        _ignore_runs_dir(os.path.dirname(os.path.dirname(directory)))
        st = cls({"root": root, "run_id": run_id, "plan_envelope": plan_envelope,
                  "plan_sha256": plan_sha256, "grant_id": grant_id,
                  "run_branch": run_branch, "base_branch": base_branch,
                  "created_at": _rfc3339(_now()), "budget": budget,
                  "budget_derived": list(budget_derived), "dispatches": 0,
                  "stopped": None, "tasks": tasks, "order": order,
                  "verification": verification, "partition": part,
                  "agents": agents}, directory)
        st.save()
        st.log("init", run=run_id, plan=plan_envelope, plan_sha256=plan_sha256,
               waves=schedule, max_dispatches=budget.get("max_dispatches"),
               derived="max_dispatches" in st.budget_derived,
               evidence_gate=bool(verification), partition=part,
               agents=agents.get("prefix") if agents else None)
        # The partition rides on the init event, so it is recorded before any owner is
        # dispatched (spec 5.2): which tasks may run side by side, and which were
        # serialized because they may share files or features.
        return st

    @classmethod
    def load(cls, path):
        """Rebuild a State from its state.json. Raises StateError on any bad shape."""
        try:
            with open(path, "rb") as f:
                data = json.loads(f.read().decode("utf-8"))
        except (OSError, ValueError) as e:  # ValueError covers JSON and UTF-8 errors
            raise StateError(str(e)) from e
        if not isinstance(data, dict):
            raise StateError("top level is %s, not an object" % type(data).__name__)
        missing = [k for k in REQUIRED_KEYS if k not in data]
        if missing:
            raise StateError("missing key(s): %s" % ", ".join(missing))
        if not isinstance(data["run_id"], str) or not re.match(RUN_ID_RE, data["run_id"]):
            raise StateError("run_id is not a run id: %r" % (data["run_id"],))
        tasks, order = data["tasks"], data["order"]
        if not isinstance(tasks, dict):
            raise StateError("tasks is %s, not an object" % type(tasks).__name__)
        if not isinstance(order, list) or sorted(order, key=str) != sorted(tasks):
            raise StateError("order does not list exactly the task ids")
        for tid, t in tasks.items():
            if not isinstance(t, dict) or t.get("status") not in STATUSES:
                raise StateError("task %s has no valid status" % tid)
            deps = t.get("depends_on")
            if not isinstance(deps, list) or any(d not in tasks for d in deps):
                raise StateError("task %s has an invalid depends_on" % tid)
        if data.get("budget") is not None and not isinstance(data["budget"], dict):
            raise StateError("budget is not an object")
        if data.get("budget_derived") is not None and not isinstance(
                data["budget_derived"], list):
            raise StateError("budget_derived is not a list")
        if data.get("usage") is not None and not (
                isinstance(data["usage"], list)
                and all(isinstance(e, dict) for e in data["usage"])):
            raise StateError("usage is not a list of objects")
        agents = data.get("agents")
        if agents is not None and not (
                isinstance(agents, dict) and isinstance(agents.get("prefix"), str)
                and re.match(AGENT_PREFIX_RE, agents["prefix"])):
            raise StateError("agents is not an object with a valid prefix")
        return cls(data, os.path.dirname(os.path.abspath(path)))

    def to_dict(self):
        out = {"root": self.root, "run_id": self.run_id,
               "plan_envelope": self.plan_envelope, "plan_sha256": self.plan_sha256,
               "grant_id": self.grant_id, "run_branch": self.run_branch,
               "base_branch": self.base_branch, "created_at": self.created_at,
               "budget": self.budget, "budget_derived": self.budget_derived,
               "dispatches": self.dispatches, "stopped": self.stopped, "finished": self.finished, "tasks": self.tasks,
               "order": self.order, "verification": self.verification,
               "partition": self.partition}
        if self.usage:
            out["usage"] = self.usage
        if self.agents:
            out["agents"] = self.agents
        return out

    def save(self):
        """Write state.json atomically: a temp file in the same directory, then os.replace."""
        fd, tmp = tempfile.mkstemp(dir=self.dir, prefix=".state.", suffix=".tmp")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                json.dump(self.to_dict(), f, indent=2, sort_keys=True)
                f.write("\n")
                f.flush()
                os.fsync(f.fileno())
            os.replace(tmp, self.state_path)
        except BaseException:
            try:
                os.unlink(tmp)
            except FileNotFoundError:
                pass
            raise
        _fsync_dir(self.dir)

    def log(self, event, **fields):
        """Append one event to autonomy-log.jsonl. The log is never rewritten."""
        if "at" in fields or "event" in fields:
            raise ValueError("log fields must not override 'at' or 'event'")
        record = {"at": _rfc3339(_now()), "event": event}
        record.update(fields)
        line = json.dumps(record, sort_keys=True, allow_nan=False) + "\n"
        with open(self.log_path, "a+b") as f:
            # A torn last line (a crash mid-write) is closed off, never rewritten,
            # so it cannot swallow this event.
            if f.seek(0, os.SEEK_END) > 0:
                f.seek(-1, os.SEEK_END)
                if f.read(1) != b"\n":
                    f.write(b"\n")
            f.write(line.encode("utf-8"))
            f.flush()
            os.fsync(f.fileno())
        return record

    def last_event(self):
        """The last complete event in the log, or None. A torn line, or one that is not
        a JSON object, is skipped."""
        try:
            with open(self.log_path, encoding="utf-8") as f:
                lines = f.read().splitlines()
        except FileNotFoundError:
            return None
        for line in reversed(lines):
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            if isinstance(rec, dict):
                return rec
        return None

    def events(self):
        """Every complete event in the log, oldest first. A torn line, or one that is
        not a JSON object, is skipped."""
        try:
            with open(self.log_path, encoding="utf-8") as f:
                lines = f.read().splitlines()
        except FileNotFoundError:
            return []
        out = []
        for line in lines:
            try:
                rec = json.loads(line)
            except ValueError:
                continue
            if isinstance(rec, dict):
                out.append(rec)
        return out

    def set_status(self, task, status, **fields):
        """Set a task's status and fields. Parking a task blocks every transitive dependent."""
        if task not in self.tasks:
            raise KeyError("unknown task: %s" % task)
        if status not in STATUSES:
            raise ValueError("unknown status: %s" % status)
        bad = set(fields) - set(TASK_FIELDS) - {"status"}
        if bad or "status" in fields:
            raise ValueError("unknown task field(s): %s" % ", ".join(sorted(bad or {"status"})))
        self.tasks[task]["status"] = status
        self.tasks[task].update(fields)
        if status == "parked":
            for dep in self._dependents(task):
                if self.tasks[dep]["status"] != "proven":
                    self.tasks[dep]["status"] = "blocked"

    def _dependents(self, task):
        out, frontier = set(), [task]
        while frontier:
            cur = frontier.pop()
            for tid in self.order:
                if cur in self.tasks[tid]["depends_on"] and tid not in out:
                    out.add(tid)
                    frontier.append(tid)
        return out

    def ready(self, max_parallel):
        """Pending tasks whose dependencies are all proven, capped so that
        running + verifying + reviewing + returned <= max_parallel. Plan order."""
        active = sum(1 for t in self.tasks.values() if t["status"] in ACTIVE)
        slots = max(0, max_parallel - active)
        out = []
        for tid in self.order:
            t = self.tasks[tid]
            if len(out) >= slots:
                break
            if t["status"] == "pending" and all(
                    self.tasks[d]["status"] == "proven" for d in t.get("depends_on") or []) \
                    and all(self.tasks[d]["status"] in FINAL
                            for d in t.get("serial_after") or [] if d in self.tasks):
                out.append(tid)
        return out

    def max_parallel(self):
        mp = self.budget.get("max_parallel")
        return DEFAULT_PARALLEL if mp is None else int(mp)

    def max_repairs(self):
        """max_repairs_per_task, or DEFAULT_REPAIRS when the budget does not set it
        (init records the effective value; this covers a state built without init)."""
        cap = self.budget.get("max_repairs_per_task")
        return DEFAULT_REPAIRS if cap is None else int(cap)


# The run branch's merge commit for a task. Conventional Commits form, because a repository
# that lints commit messages (commitlint in CI) lints these too, and a bare "conductor: T1"
# fails its type rule.
MERGE_MESSAGE = "chore(factory): merge task %s"


def derived_max_dispatches(n_tasks, max_repairs, per_attempt=2):
    """The dispatch cap init sets when neither the grant nor --budget does:
    n_tasks * per_attempt * (1 + max_repairs_per_task): one executor and one reviewer per
    attempt, plus one verifier under the evidence gate (per_attempt 3)."""
    return n_tasks * per_attempt * (1 + max_repairs)


def _where_paths(where):
    """The paths a task's `where` names: comma- or whitespace-separated, backticks and a
    trailing `:symbol` or `/` dropped. A glob is cut back to the directory before its
    first wildcard segment (`src/*.py` -> `src`), so it overlaps every path it could
    match; a glob with no literal prefix (`*.py`) becomes the whole tree, `.`."""
    out = []
    for part in re.split(r"[,\s]+", where or ""):
        part = part.strip("`'\"()").split(":")[0].rstrip("/")
        if not part:
            continue
        segs = part.split("/")
        wild = [i for i, seg in enumerate(segs) if re.search(r"[*?\[]", seg)]
        if wild:
            part = "/".join(segs[:wild[0]]) or "."
        out.append(part)
    return out


def _overlap(a, b):
    """True when a path in a and a path in b are equal or one contains the other; `.`
    (the whole tree) overlaps everything."""
    return any(x == y or "." in (x, y) or x.startswith(y + "/") or y.startswith(x + "/")
               for x in a for y in b)


def partition(order, plan_tasks, gated=False):
    """The independence partition, computed before any dispatch (spec 5.2).

    Two tasks with no dependency path between them are serialized (the later one in plan
    order waits until the earlier one is final: proven, parked or blocked) when their
    `where` paths overlap, or when they prove a shared feature. Under the evidence gate a
    task that names no `where` and is not marked `independence: "parallel-safe"` cannot be
    shown disjoint, so it is serialized too. Returns {mode, waves, serialized}."""
    deps = {k: set(t.get("depends_on") or []) for k, t in plan_tasks.items()}
    reach = {}

    def ancestors(k, seen=None):
        if k in reach:
            return reach[k]
        seen = seen or set()
        out = set()
        for d in deps.get(k, ()):
            if d not in seen and d in deps:
                out |= {d} | ancestors(d, seen | {k})
        reach[k] = out
        return out

    info = {}
    for k in order:
        t = plan_tasks[k]
        feats = t.get("features") if isinstance(t.get("features"), list) else []
        info[k] = (_where_paths(t.get("where") if isinstance(t.get("where"), str) else ""),
                   set(f for f in feats if isinstance(f, str)),
                   t.get("independence") == "parallel-safe")
    try:
        schedule = waves({k: {"depends_on": list(deps[k])} for k in order})
    except PlanError:
        schedule = []
    # Pairs are compared in topological order (wave by wave, plan order within a wave),
    # so a serial edge always points the same way as the dependency edges: a task never
    # waits on one that transitively waits on it. Plan order alone could close a cycle
    # when a task depends on one listed after it.
    pos = {k: i for i, k in enumerate(order)}
    topo = [k for w in schedule for k in sorted(w, key=pos.get)] or list(order)
    serialized = []
    for j, b in enumerate(topo):
        for a in topo[:j]:
            if a in ancestors(b) or b in ancestors(a):
                continue
            (wa, fa, sa), (wb, fb, sb) = info[a], info[b]
            if wa and wb and _overlap(wa, wb):
                why = "shared files"
            elif fa & fb:
                why = "shared feature %s" % ", ".join(sorted(fa & fb))
            elif gated and ((not wa and not sa) or (not wb and not sb)):
                why = "files unknown"
            else:
                continue
            serialized.append({"task": b, "after": a, "reason": why})
    return {"mode": "evidence" if gated else "legacy", "waves": schedule,
            "serialized": serialized}


def check_budget(budget):
    """Raise PlanError unless budget is an object of known keys with sane values.

    An unknown key fails rather than being ignored: a misspelled budget would
    otherwise silently go unenforced."""
    if not isinstance(budget, dict):
        raise PlanError("budget must be a JSON object, got %s" % type(budget).__name__)
    unknown = sorted(set(budget) - set(BUDGET_KEYS))
    if unknown:
        raise PlanError("budget has unknown key(s): %s (known: %s)"
                        % (", ".join(unknown), ", ".join(sorted(BUDGET_KEYS))))
    for key, value in budget.items():
        kind = BUDGET_KEYS[key]
        is_int = isinstance(value, int) and not isinstance(value, bool)
        if kind == "enforce":
            if not isinstance(value, list) or not value or any(
                    m not in SPEND_CAPS for m in value) or len(set(value)) != len(value):
                raise PlanError("budget.enforce must be a list of one or both of "
                                "\"tokens\" and \"usd\", without repeats, got %r" % (value,))
        elif kind == "positive":
            if not is_int or value < 1:
                raise PlanError("budget.%s must be an integer >= 1, got %r" % (key, value))
        elif kind == "count":
            if not is_int or value < 0:
                raise PlanError("budget.%s must be an integer >= 0, got %r" % (key, value))
        elif not ((is_int or isinstance(value, float)) and math.isfinite(value)
                  and value >= 0):
            raise PlanError("budget.%s must be a number >= 0, got %r" % (key, value))


def check_enforce_caps(budget):
    """Raise PlanError when `enforce` names a metric whose cap the budget does not set."""
    for metric in budget.get("enforce") or []:
        if budget.get(SPEND_CAPS[metric]) is None:
            raise PlanError("budget.enforce names %s but the budget sets no %s"
                            % (metric, SPEND_CAPS[metric]))


def _plan_tasks(plan):
    """Check a plan payload's tasks; return (ids in plan order, {id: task}).

    Raises PlanError on a non-object task, a non-string id, a duplicate id, or a
    depends_on that is not a list of strings."""
    if not isinstance(plan, dict) or not isinstance(plan.get("tasks"), list):
        raise PlanError("plan has no tasks list")
    order, seen, dup = [], {}, []
    for i, t in enumerate(plan["tasks"]):
        if not isinstance(t, dict):
            raise PlanError("task #%d is not an object" % (i + 1))
        tid = t.get("id")
        if not isinstance(tid, str) or not tid:
            raise PlanError("task #%d has no string id" % (i + 1))
        deps = t.get("depends_on", [])
        if deps is None:
            deps = []
        if not isinstance(deps, list) or not all(isinstance(d, str) for d in deps):
            raise PlanError("task %s: depends_on must be a list of task id strings" % tid)
        if tid in seen:
            dup.append(tid)
            continue
        seen[tid] = dict(t, depends_on=deps)
        order.append(tid)
    if dup:
        raise PlanError("duplicate task id(s): %s" % ", ".join(sorted(set(dup))))
    folded = {}
    for tid in order:
        folded.setdefault(tid.casefold(), []).append(tid)
    clash = [ids for ids in folded.values() if len(ids) > 1]
    if clash:
        # Each id names a worktree directory and a branch ref, and both live on
        # case-insensitive filesystems (macOS, Windows) where T1 and t1 are one path.
        raise PlanError("task ids collide case-insensitively: %s"
                        % "; ".join(", ".join(ids) for ids in clash))
    return order, seen


def _ignore_runs_dir(base):
    """Make the runs directory ignore itself, so a run (and its worktrees) never
    dirties the repository even where the repo's .gitignore does not list it."""
    path = os.path.join(base, ".gitignore")
    if not os.path.exists(path):
        with open(path, "w", encoding="utf-8") as f:
            f.write("# written by factory-conductor: run state is local, never committed\n*\n")


def git_env():
    """os.environ without the variables that point git at another repository, and with
    replace objects and grafts switched off (see GIT_SAFE)."""
    env = dict(os.environ)
    for k in GIT_SCRUB:
        env.pop(k, None)
    # /dev/null/none, not /dev/null: git >= 2.54 prints a deprecation hint about
    # info/grafts when GIT_GRAFT_FILE names a file that exists; a missing one is silent
    # and still names no graft.
    env.update(GIT_NO_REPLACE_OBJECTS="1", GIT_GRAFT_FILE=os.path.join(os.devnull, "none"))
    return env


def verify_env():
    """The environment a verify command runs in: os.environ without the variables that
    point git at another repository. Not git_env(): GIT_NO_REPLACE_OBJECTS and
    GIT_GRAFT_FILE are the conductor's own switches, and the verify clone copies no
    replace refs or grafts for them to guard against."""
    env = dict(os.environ)
    for k in GIT_SCRUB:
        env.pop(k, None)
    return env


# Transports a conductor git call that reaches another repository may use. A url.<x>.
# insteadOf planted in the shared .git/config (with protocol.ext.allow=always) could
# otherwise turn the fetch or the push into an ext:: command.
FETCH_PROTOCOLS = "file"
PUSH_PROTOCOLS = "file:git:http:https:ssh"


# The shared git dir is writable by the executor, so it is hostile: every conductor
# git call switches off hooks and fsmonitor, the two config keys that run a program
# on an ordinary status/merge/worktree call. It also ignores the commit-graph, and
# (through git_env) replace refs and info/grafts: each of those can make git see a
# commit other than the one a sha names (refs/replace/<P> -> E merges E's tree under
# P's name; a graft or a forged commit-graph moves the merge base).
GIT_SAFE = ("-c", "core.fsmonitor=false", "-c", "core.hooksPath=/dev/null",
            "-c", "core.commitGraph=false")


def safe_config_env():
    """git_env() that also carries GIT_SAFE as GIT_CONFIG_COUNT/KEY/VALUE (git >= 2.31), so
    git calls the conductor does not spell itself (the vendored checker's) ignore hooks,
    fsmonitor and the commit-graph too. Environment config ranks with `-c`, above the
    repository's own config."""
    env = git_env()
    pairs = [GIT_SAFE[i + 1].split("=", 1) for i in range(0, len(GIT_SAFE), 2)]
    env["GIT_CONFIG_COUNT"] = str(len(pairs))
    for i, (key, value) in enumerate(pairs):
        env["GIT_CONFIG_KEY_%d" % i] = key
        env["GIT_CONFIG_VALUE_%d" % i] = value
    return env


def isolated_env(**extra):
    """git_env() that also ignores the global and system config (for the verify clone)."""
    env = git_env()
    env.update(GIT_CONFIG_GLOBAL=os.devnull, GIT_CONFIG_NOSYSTEM="1", **extra)
    return env


def git(root, *args, check=False, env=None):
    """Run git in `root` with hooks and fsmonitor off. Returns the CompletedProcess,
    or None when git is unusable."""
    try:
        r = subprocess.run(["git", "-C", root, *GIT_SAFE, *args], capture_output=True,
                           text=True, timeout=300, env=env or git_env())
    except (OSError, subprocess.SubprocessError):
        return None
    if check and r.returncode != 0:
        raise RuntimeError("git %s failed: %s" % (" ".join(args), r.stderr.strip()))
    return r


def _git_ok(root, *args, env=None):
    r = git(root, *args, env=env)
    return r is not None and r.returncode == 0, r


def _git_err(r):
    return "git is not runnable" if r is None else (r.stderr or r.stdout).strip()


def _fsync_dir(path):
    """Make a rename in path durable. Best effort where directories cannot be opened."""
    try:
        fd = os.open(path, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)


def _positive_int(text):
    try:
        n = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError("not an integer: %r" % text)
    if n < 1:
        raise argparse.ArgumentTypeError("must be >= 1, got %d" % n)
    return n


def state_path(root):
    """The newest run's state.json under root, or None when there is no run."""
    d = current_run(root)
    return None if d is None else os.path.join(d, STATE_FILE)


def _slug(text):
    s = re.sub(r"[^a-z0-9]+", "-", (text or "").lower()).strip("-")
    return s or "plan"


def _load_current(root):
    d = current_run(root)
    if d is None:
        sys.stderr.write("no run found under %s\n" % os.path.join(root, RUNS_DIR))
        return None
    path = os.path.join(d, STATE_FILE)
    try:
        return State.load(path)
    except StateError as e:
        sys.stderr.write("cannot load run state %s: %s\n" % (path, e))
        return None


# ── Gates: every consequential action asks the vendored checker first ───────
MIN_GIT = (2, 31)  # GIT_CONFIG_COUNT, which carries the hardening into the checker's git
_GIT_VERSION = []


def parse_git_version(text):
    """(major, minor, patch) from `git --version` output, or None."""
    m = re.search(r"\bgit version (\d+)\.(\d+)(?:\.(\d+))?", text or "")
    return None if not m else (int(m.group(1)), int(m.group(2)), int(m.group(3) or 0))


def git_version():
    """The installed git's version, read once per process; None when unknown."""
    if not _GIT_VERSION:
        try:
            r = subprocess.run(["git", "--version"], capture_output=True, text=True,
                               timeout=30, env=git_env())
            _GIT_VERSION.append(parse_git_version(r.stdout))
        except (OSError, subprocess.SubprocessError):
            _GIT_VERSION.append(None)
    return _GIT_VERSION[0]


def gate(root, action, subject=None):
    """Run the vendored `contract_check.py check-grant --root <root> --action <action>`
    (and `--subject <subject>` when given). Returns (exit code, last stdout line).

    A caller proceeds ONLY on exit 0. A checker that cannot run is an ASK, and so is a
    git older than 2.31 (or of unknown version): it would silently ignore the
    GIT_CONFIG_COUNT hardening the checker's own git calls rely on."""
    v = git_version()
    if v is None or v < MIN_GIT:
        return 3, "GRANT: ASK reason=git-too-old (need git >= %d.%d, found %s)" % (
            MIN_GIT + (".".join(map(str, v)) if v else "unknown",))
    checker = os.path.join(os.path.dirname(os.path.abspath(__file__)), "contract_check.py")
    argv = [sys.executable, "-I", checker, "check-grant", "--root", root, "--action", action]
    if subject is not None:
        argv += ["--subject", subject]
    try:
        # The checker's own git calls (branch, tracked-grant and CI-config probes) run in
        # the executor-writable repository: give them the same hardening as ours.
        r = subprocess.run(argv, capture_output=True, text=True, timeout=120,
                           env=safe_config_env())
    except (OSError, subprocess.SubprocessError) as exc:
        return 3, "GRANT: ASK reason=checker-unavailable (%s)" % exc
    last = (r.stdout.strip().splitlines() or [""])[-1]
    return r.returncode, last


def gate_line(rc, last):
    """(covered?, the GATE: line) for a gate() result. Covered needs exit 0 AND the
    checker's COVERED line; anything else (ASK, NONE, INVALID, an error) is an ASK."""
    body = last[len("GRANT: "):] if last.startswith("GRANT: ") else last
    if rc == 0 and body.startswith("COVERED "):
        return True, "GATE: " + body
    if body.startswith("ASK "):
        rest = body[len("ASK "):]
    elif body == "NONE":
        rest = "reason=no-grant"
    elif body.startswith("INVALID"):
        rest = ("reason=invalid " + body[len("INVALID"):].strip()).strip()
    else:
        rest = "reason=checker-error (exit %d) %s" % (rc, body)
    return False, ("GATE: ASK " + rest).strip()


def plan_subject(st):
    """The run's plan envelope as a path relative to its root, for check-grant --subject:
    a grant covers only the plan it pins."""
    p = st.plan_envelope
    if not os.path.isabs(p):
        return p
    rel = os.path.relpath(os.path.realpath(p), os.path.realpath(st.root))
    return rel.replace(os.sep, "/")


def _gated(st, action):
    """True when the grant covers `action` for this run. Every decision is logged as
    `gate`. On ASK: print the GATE: line and stop the run with grant_ask (resume lifts
    that stop once a grant covers the run again)."""
    ok, line = _gate_logged(st, action)
    if ok:
        return True
    _record_stop(st, "grant_ask", detail=line)
    return False


def _gate_logged(st, action):
    """(covered?, the GATE: line) for `action` on this run; the decision is logged as
    `gate` and an ASK line is printed. It records no stop (finish uses it directly)."""
    rc, last = gate(st.root, action, plan_subject(st))
    ok, line = gate_line(rc, last)
    st.log("gate", action=action, ok=ok, result=last, exit=rc)
    if not ok:
        print(line)
    return ok, line


def cmd_gate(args):
    """Print GATE: COVERED … (exit 0) or GATE: ASK <reason> (exit 3) for one action class.
    With a run under --root, its plan envelope is the subject the grant must pin."""
    root = os.path.abspath(args.root)
    subject = None
    path = state_path(root)
    if path is not None:
        try:
            subject = plan_subject(State.load(path))
        except StateError as e:
            sys.stderr.write("cannot load run state %s: %s\n" % (path, e))
            return 2
    ok, line = gate_line(*gate(root, args.action, subject))
    print(line)
    return 0 if ok else 3


# ── Stop rules ──────────────────────────────────────────────────────────────
def _wall_clock_stop(st):
    """budget_wall_clock once wall_clock_min minutes have passed since init, else None.
    An unreadable created_at counts as exhausted (fail closed)."""
    limit = st.budget.get("wall_clock_min")
    if limit is None:
        return None
    try:
        created = _dt.datetime.strptime(st.created_at, "%Y-%m-%dT%H:%M:%SZ").replace(
            tzinfo=_dt.timezone.utc)
    except (TypeError, ValueError):
        return "budget_wall_clock"
    if (_now() - created).total_seconds() >= limit * 60:
        return "budget_wall_clock"
    return None


def _in_flight(st):
    return any(t["status"] in ACTIVE for t in st.tasks.values())


def _dispatches_left(st):
    """How many more tasks may be dispatched, or None when max_dispatches is unset."""
    cap = st.budget.get("max_dispatches")
    return None if cap is None else max(0, cap - st.dispatches)


# ── spend metering (opt-in: budget.enforce) ─────────────────────────────────
def _enforced(st):
    return list(st.budget.get("enforce") or [])


def dispatch_ledger(st, events=None):
    """[{n, task, kind, finished, finished_by}] for every dispatch the log records, oldest
    first.

    n is the run's dispatch ordinal (the `dispatches` count the dispatch event carries).
    A dispatch is finished once a later verify, review, evidence or park event names its
    task: the conductor recorded the outcome of that work. finished_by is that event's
    index in the log (None while in flight)."""
    out = []
    for i, e in enumerate(st.events() if events is None else events):
        ev = e.get("event")
        if ev == "dispatch" and isinstance(e.get("dispatches"), int) \
                and not isinstance(e.get("dispatches"), bool):
            out.append({"n": e["dispatches"], "task": e.get("task"), "kind": e.get("kind"),
                        "finished": False, "finished_by": None})
        elif ev in OUTCOME_EVENTS:
            for d in out:
                if d["task"] == e.get("task") and not d["finished"]:
                    d["finished"] = True
                    d["finished_by"] = i
    return out


def unmetered(st, ledger=None, settling=None):
    """The finished dispatches with no usage entry, or with an entry that lacks a figure
    for an enforced metric (tokens always has one; an `unknown` entry a human attested
    meters its dispatch with no figure).

    settling: a task whose outcome is the log's newest event. The dispatches that outcome
    just finished are left out: the agent can record their usage only now, so they do not
    stop the next step of that same task (review fix M1's grace rule)."""
    entries = {e.get("dispatch"): e for e in st.usage}
    need_usd = "usd" in _enforced(st)
    last = None
    if settling is not None and ledger is None:
        events = st.events()
        last = len(events) - 1
        ledger = dispatch_ledger(st, events)
    out = []
    for d in dispatch_ledger(st) if ledger is None else ledger:
        if not d["finished"]:
            continue
        if last is not None and d["task"] == settling and d["finished_by"] == last:
            continue
        e = entries.get(d["n"])
        if e is None or (need_usd and e.get("usd") is None
                         and e.get("trust") != "unknown"):
            out.append(d)
    return out


def usage_summary(st):
    """{tokens, usd, entries, unmetered, unknown, trust}: the claimed totals. entries
    counts the entries with figures; unknown counts the dispatches a human attested as
    unknown (no figures, so the totals leave them out). usd is None while no entry carries
    one; trust is the weakest figure entry's (low < claimed), None with none."""
    figured = [e for e in st.usage if e.get("trust") != "unknown"]
    usds = [e["usd"] for e in figured if e.get("usd") is not None]
    trusts = {e.get("trust") for e in figured}
    return {"tokens": sum(int(e.get("tokens") or 0) for e in figured),
            "usd": sum(usds) if usds else None, "entries": len(figured),
            "unmetered": len(unmetered(st)), "unknown": len(st.usage) - len(figured),
            "trust": None if not figured else ("low" if "low" in trusts else "claimed")}


def spend_stop(st, settling=None):
    """budget_unmetered, budget_tokens or budget_usd (in that order) when the run's
    `enforce` makes one fire now, else None. Always None without `enforce`. settling:
    see unmetered()."""
    enforce = _enforced(st)
    if not enforce:
        return None
    if unmetered(st, settling=settling):
        return "budget_unmetered"
    total = usage_summary(st)
    if "tokens" in enforce and total["tokens"] >= st.budget["max_tokens"]:
        return "budget_tokens"
    if "usd" in enforce and (total["usd"] or 0) >= st.budget["max_usd"]:
        return "budget_usd"
    return None


def budget_note_text(budget):
    """BUDGET_NOTE_TEXT without `enforce`; else which caps are enforced, and which only
    recorded."""
    enforce = budget.get("enforce") or []
    if not enforce:
        return BUDGET_NOTE_TEXT
    on = [SPEND_CAPS[m] for m in SPEND_CAPS if m in enforce]
    off = [SPEND_CAPS[m] for m in SPEND_CAPS if m not in enforce]
    text = "%s enforced from claimed usage reports" % "/".join(on)
    if off:
        text += "; %s recorded, not enforced" % "/".join(off)
    return text


def check_stop(st):
    """The stop reason that ends the run now, or None. In order:

    budget_unmetered,  (only with budget.enforce) a task is ready, nothing is in flight,
    budget_tokens,     and spend_stop fires: a finished dispatch has no usage, or the
    budget_usd         claimed total reached an enforced cap (in-flight work may still
                       verify, review and merge, as under budget_dispatches);
    budget_wall_clock  wall_clock_min has passed since init (in-flight work included);
    budget_dispatches  max_dispatches is spent, a task is ready, and nothing is in
                       flight (in-flight work may still verify, review and merge);
    no_ready_tasks     nothing is ready and nothing is in flight."""
    spend = spend_stop(st)
    if spend and not _in_flight(st) and st.ready(len(st.tasks)):
        return spend
    reason = _wall_clock_stop(st)
    if reason:
        return reason
    ready = st.ready(len(st.tasks))
    busy = _in_flight(st)
    if ready and not busy and _dispatches_left(st) == 0:
        return "budget_dispatches"
    if not ready and not busy:
        return "no_ready_tasks"
    return None


def under_workflow(root, run_id, plan_envelope):
    """True when a spec-first-planning workflow file under the root
    (.skill-contract/workflow/<slug>/workflow.json) claims this run: its identity names the
    run id, or the plan envelope this run was started from (the grant step records it
    before init). Then that file's `workflow.py next`, not this tool, says what comes after
    a stop. A leftover workflow file for another plan claims nothing."""
    base = os.path.join(root, ".skill-contract", "workflow")
    plan_id = os.path.basename(str(plan_envelope or ""))
    plan_id = plan_id[:-len(".json")] if plan_id.endswith(".json") else plan_id
    try:
        names = sorted(os.listdir(base))
    except OSError:
        return False
    for d in names:
        try:
            with open(os.path.join(base, d, "workflow.json"), encoding="utf-8") as f:
                ident = json.load(f).get("identity") or {}
        except (OSError, ValueError, AttributeError):
            continue
        if not isinstance(ident, dict):
            continue
        if (run_id and ident.get("run_id") == run_id) or (
                plan_id and ident.get("plan_envelope") == plan_id):
            return True
    return False


def _print_stop(st, reason):
    """Print STOP: <reason>, then, under a workflow file that claims this run, NEXT: run
    workflow.py next: the workflow re-runs no-commits tasks and judges the stop before
    conductor finish."""
    print("STOP: %s" % reason)
    if under_workflow(st.root, st.run_id, st.plan_envelope):
        print("NEXT: run workflow.py next")


def _record_stop(st, reason, quiet=False, **detail):
    """Record the run as stopped, log `stop`, print STOP: <reason> (unless quiet, for a
    command whose output contract is one line of its own). Returns 3."""
    st.stopped = dict(detail, reason=reason, at=_rfc3339(_now()))
    st.save()
    st.log("stop", reason=reason, **detail)
    if not quiet:
        _print_stop(st, reason)
    return 3


def _init_fail(message, code=2):
    sys.stderr.write(message.rstrip("\n") + "\n")
    return code


def plan_verification(plan, root):
    """(verification block or None, None) or (None, why). A plan that declares
    `verification` runs under the evidence gate: its skill is a verify-<app> directory in
    the repo, and every task names at least one feature-map id. A plan that names features
    without declaring the block is refused, so a gate cannot be dropped by omission."""
    v = plan.get("verification")
    named = [t.get("id") for t in plan.get("tasks") or []
             if isinstance(t, dict) and t.get("features")]
    if v is None:
        if named:
            return None, ("task(s) %s name features but the plan declares no verification "
                          "block; the evidence gate cannot run without the verify skill"
                          % ", ".join(str(x) for x in named))
        return None, None
    if not isinstance(v, dict) or not isinstance(v.get("skill"), str):
        return None, "verification must be an object with a string `skill`"
    skill = v["skill"].strip().rstrip("/")
    evdir = v.get("evidence_dir", DEFAULT_EVIDENCE_DIR)
    # init makes it ignore itself (a `*` .gitignore inside it), and the recorder keeps its
    # run state in .verify-run beside it: so one dot-directory at the root, never `.`, a
    # source directory, or a directory the tooling already owns.
    if not isinstance(evdir, str) or not re.match(EVIDENCE_DIR_RE, evdir) or evdir in (
            ".git", ".skill-contract", ".verify-run", ".claude"):
        return None, ("verification.evidence_dir must be one dot-directory at the repo root "
                      "such as .verify, got %r" % (evdir,))
    for label, rel in (("verification.skill", skill), ("verification.evidence_dir", evdir)):
        if not isinstance(rel, str) or not rel or os.path.isabs(rel) \
                or ".." in rel.replace("\\", "/").split("/"):
            return None, "%s must be a repo-relative path, got %r" % (label, rel)
    if not os.path.basename(skill).startswith("verify-") or not os.path.isfile(
            os.path.join(root, skill, "SKILL.md")) or not os.path.isdir(
            os.path.join(root, skill, "features")):
        return None, ("verification.skill %s is not a verify-<app> skill with SKILL.md and "
                      "features/ (verification-skill-forge generates one)" % skill)
    for t in plan.get("tasks") or []:
        feats = t.get("features") if isinstance(t, dict) else None
        if not isinstance(feats, list) or not feats or not all(
                isinstance(f, str) and re.match(FEATURE_ID_RE, f) for f in feats):
            return None, ("task %s: under the evidence gate every task needs `features`, a "
                          "list of feature-map ids it will prove" % (t.get("id")
                                                                      if isinstance(t, dict)
                                                                      else "?"))
    return {"skill": skill, "evidence_dir": evdir.rstrip("/")}, None


def cmd_init(args):
    """Start a run from a task-plan/v1 envelope under a covering grant; print RUN: <id>.

    Validates the envelope (C3-C7, fresh subjects, the task-plan kind, a schedulable
    plan), requires check-grant to cover local_reversible for this plan on the current
    branch, then cuts factory/<plan-slug> from the current branch, checks it out in the
    root and writes the run state. Exit 2 on invalid input, 3 when the grant asks."""
    root = os.path.abspath(args.root)
    if not os.path.isdir(root):
        return _init_fail("root %s is not a directory" % root)
    prefix = getattr(args, "agents", None)
    if prefix is not None and not re.match(AGENT_PREFIX_RE, prefix):
        return _init_fail("invalid --agents %r: give the plugin name, such as "
                          "software-factory" % prefix)
    try:
        extra = json.loads(args.budget) if args.budget is not None else {}
        check_budget(extra)
    except ValueError as e:  # JSONDecodeError is a ValueError
        return _init_fail("invalid --budget: %s" % e)
    except PlanError as e:
        return _init_fail("invalid --budget: %s" % e)
    plan_path = os.path.abspath(args.plan)
    try:
        with open(plan_path, "rb") as f:
            raw = f.read()
    except OSError as e:
        return _init_fail("cannot read plan %s: %s" % (plan_path, e))
    rep = CC.check_envelope(plan_path, root=root)
    if rep["violations"]:
        for n, detail in rep["violations"]:
            sys.stderr.write("FAIL: C%d: %s\n" % (n, detail))
        return _init_fail("invalid plan envelope %s" % plan_path)
    if rep["stale"]:
        return _init_fail("the plan %s is stale: %s changed since it was written"
                          % (plan_path, ", ".join(rep["stale"])))
    doc = json.loads(raw)
    if doc.get("predicateType") != TASK_PLAN_KIND:
        return _init_fail("%s is a %s envelope, not task-plan/v1 (%s)"
                          % (plan_path, doc.get("predicateType"), TASK_PLAN_KIND))
    plan = doc["predicate"]["payload"]
    # Unknown plan fields (R6), before any other plan check: a WARN goes on, a critical
    # unknown field (or a malformed `critical`) refuses with no run directory or branch.
    field_warns, field_fails = plan_field_problems(plan)
    for why in field_warns:
        sys.stderr.write("WARN: %s\n" % why)
    if field_fails:
        for why in field_fails:
            sys.stderr.write("FAIL: %s\n" % why)
        return _init_fail("invalid plan: a field the plan marks critical is unknown to "
                          "this conductor, or `critical` is not a list of strings; see "
                          "the lines above")
    try:
        _, plan_tasks = _plan_tasks(plan)
        waves({k: {"depends_on": t["depends_on"]} for k, t in plan_tasks.items()})
    except PlanError as e:
        return _init_fail("invalid plan: %s" % e)
    tier_bad = plan_tier_problems(plan)
    if tier_bad:
        for why in tier_bad:
            sys.stderr.write("FAIL: %s\n" % why)
        return _init_fail("invalid plan: a task's min_tier and clauses must come together, "
                          "in a plan with a verification block, min_tier one of %s and "
                          "clauses distinct <feature>:C<n> refs to the task's features; "
                          "see the lines above" % ", ".join(TIERS))
    cell_bad = plan_cell_problems(plan)
    if cell_bad:
        for why in cell_bad:
            sys.stderr.write("FAIL: %s\n" % why)
        return _init_fail("invalid plan: a task's cells must be a non-empty list of "
                          "distinct %s cells, in a plan with a verification block; see "
                          "the lines above" % CELL_FORM)
    missing = missing_commands(plan)
    if missing:
        for why in missing:
            sys.stderr.write("FAIL: %s\n" % why)
        return _init_fail("invalid plan: every task needs at least one verify step, and every "
                          "verify step a command the conductor can run (a spec criterion's "
                          "[cmd: ...] hint); see the lines above")
    bad = verify_command_problems(plan)
    if bad:
        for tid, cmd, why in bad:
            sys.stderr.write("FAIL: C6: task %s verify %s: %s\n" % (tid, json.dumps(cmd), why))
        return _init_fail("invalid plan: every verify command must follow the skill-contract "
                          "command rule: start with {python} (not python3) or a bare program "
                          "name, and use no absolute paths; see the lines above")
    verification, why = plan_verification(plan, root)
    if why:
        return _init_fail("invalid plan: %s" % why)
    base = CC.current_branch(root)
    if base is None:
        return _init_fail("%s is not a git work tree, or git cannot say which branch is "
                          "checked out" % root)
    subject = os.path.relpath(os.path.realpath(plan_path), os.path.realpath(root))
    rc, last = gate(root, "local_reversible", subject.replace(os.sep, "/"))
    ok, line = gate_line(rc, last)
    if not ok:
        print(line)
        return 3
    m = re.search(r"\bid=(\S+)", last)
    gid = m.group(1) if m else None
    gdoc, err = (CC.load_envelope(os.path.join(CC.envelope_dir(root), gid + ".json"))
                 if gid and CC.ID_RE.match(gid) else (None, ["no grant id"]))
    if err or not isinstance(gdoc, dict):
        print("GATE: ASK reason=grant-unreadable")
        return _init_fail("cannot read the covering grant %s" % gid, 3)
    grant = gdoc["predicate"]["payload"]
    run_branch = "factory/%s" % _slug(plan.get("title"))
    pattern = grant["scope"]["branch_pattern"]
    if not CC.branch_matches(pattern, run_branch):  # one glob, or a list of which any matches
        print("GATE: ASK id=%s reason=run-branch" % gid)
        return _init_fail("the run branch %s would not match the grant's branch_pattern %r;"
                          " the grant does not cover this run" % (run_branch, pattern), 3)
    granted = grant.get("budget") or {}
    if not isinstance(granted, dict):
        return _init_fail("invalid budget: the grant's budget is not an object")
    # An unknown key in the human-approved grant is warned about, logged and dropped (a
    # grant written by another tool may carry more); a known key with a bad value fails.
    unknown = sorted(set(granted) - set(BUDGET_KEYS))
    granted = {k: v for k, v in granted.items() if k in BUDGET_KEYS}
    if unknown:
        sys.stderr.write("warning: the grant's budget has unknown key(s) %s; they are ignored\n"
                         % ", ".join(unknown))
    try:
        check_budget(granted)  # before comparing: a bad grant value fails, never raises
        looser = sorted(k for k in extra if k in granted and k != "enforce"
                        and extra[k] > granted[k])
        if looser:
            raise PlanError("--budget cannot loosen the grant's budget: %s" % ", ".join(
                "%s %r > %r" % (k, extra[k], granted[k]) for k in looser))
        if "enforce" in extra and "enforce" in granted and not set(
                extra["enforce"]) >= set(granted["enforce"]):
            # enforce only tightens: --budget may add a metric, never drop one
            raise PlanError("--budget cannot loosen the grant's budget: enforce %r drops "
                            "a metric of %r" % (extra["enforce"], granted["enforce"]))
    except PlanError as e:
        return _init_fail("invalid budget: %s" % e)
    budget = {"max_parallel": DEFAULT_PARALLEL, "max_repairs_per_task": DEFAULT_REPAIRS}
    budget.update(granted)
    budget.update(extra)  # only ever tighter than the grant, or a key it does not set
    try:
        check_enforce_caps(budget)
    except PlanError as e:
        return _init_fail("invalid budget: %s" % e)
    derived = []
    if budget.get("max_dispatches") is None:
        # Cost is always bounded: one executor and one reviewer per attempt, for the first
        # attempt and every repair the budget allows.
        budget["max_dispatches"] = derived_max_dispatches(
            len(plan_tasks), budget["max_repairs_per_task"], 3 if verification else 2)
        derived.append("max_dispatches")
    exists, _ = _git_ok(root, "rev-parse", "-q", "--verify", "refs/heads/%s" % run_branch)
    if exists:
        return _init_fail("the run branch %s already exists; finish or delete it first"
                          % run_branch)
    ok, r = _git_ok(root, "checkout", "-q", "-b", run_branch)
    if not ok:
        return _init_fail("cannot create the run branch %s: %s" % (run_branch, _git_err(r)))
    try:
        st = State.new(root=root, run_id=new_run_id(), plan=plan, plan_envelope=plan_path,
                       plan_sha256=hashlib.sha256(raw).hexdigest(), grant_id=gid,
                       run_branch=run_branch, base_branch=base, budget=budget,
                       budget_derived=derived, verification=verification,
                       agents={"prefix": prefix} if prefix else None)
        if verification:
            for d in (verification["evidence_dir"], ".verify-run"):
                os.makedirs(os.path.join(root, d), exist_ok=True)
                _ignore_runs_dir(os.path.join(root, d))
    except (PlanError, OSError) as e:
        _git_ok(root, "checkout", "-q", base)
        _git_ok(root, "branch", "-D", run_branch)
        return _init_fail("cannot create the run under %s: %s" % (root, e))
    _renew_lease(st.dir)
    st.log("gate", action="local_reversible", ok=True, result=last, exit=rc)
    if unknown:
        st.log("budget_warning", grant=gid, unknown_keys=unknown)
    has_base, _ = _git_ok(root, "rev-parse", "-q", "--verify", "refs/remotes/origin/%s" % base)
    if not has_base:
        # finish's default PR names the base branch as --base, and the conductor never
        # pushes it: a PR against a branch the remote lacks fails.
        sys.stderr.write("warning: refs/remotes/origin/%s is absent: the pull request finish "
                         "opens targets %s, which the conductor never pushes; push it first "
                         "(git push -u origin %s)\n" % (base, base, base))
    print("RUN: %s" % st.run_id)
    return 0


def cmd_next(args):
    """Print READY: <ids> for the tasks that can start now (nothing when none can), or
    STOP: <reason> (exit 3) when a stop rule fires; the stop is recorded."""
    st = _load_current(args.root)
    if st is None:
        return 2
    if _finished(st):
        return 2
    if _stopped(st):
        return 3
    reason = check_stop(st)
    if reason:
        return _record_stop(st, reason)
    cap = st.max_parallel() if args.max is None else min(args.max, st.max_parallel())
    ready = st.ready(cap)
    left = _dispatches_left(st)
    if left is not None:
        ready = ready[:left]
    spend = spend_stop(st)
    if spend and ready:
        # Work is in flight (else check_stop fired): it goes on, nothing new starts.
        sys.stderr.write("%s: no new task is handed out; the work in flight goes on\n"
                         % spend)
        ready = []
    if ready:
        print("READY: %s" % " ".join(ready))
    return 0


def cmd_status(args):
    """Print one STATUS: line per task, then the budget and the max_tokens/max_usd note."""
    st = _load_current(args.root)
    if st is None:
        return 2
    for tid in st.order:
        t = st.tasks[tid]
        line = "STATUS: %s %s" % (tid, t["status"])
        # Only the commit awaiting review: a rejected or parked sha is not shown.
        if t.get("verified_head") and t["status"] == "reviewing":
            line += " verified_head=%s" % t["verified_head"]
        if isinstance(t.get("review"), dict):
            line += " review=%s" % t["review"].get("verdict")
        if isinstance(t.get("evidence"), dict):
            ev = t["evidence"]
            line += " evidence=%s" % ev.get("verdict")
            if ev.get("reason"):
                line += ":%s" % ev["reason"]
        if t.get("owner"):
            line += " owner=%s" % json.dumps(t["owner"])
        if t.get("park_reason"):
            line += " reason=%s" % json.dumps(t["park_reason"])
        if t.get("question"):
            line += " question=%s" % json.dumps(t["question"])
        print(line)
    derived = (" derived=%s" % ",".join(st.budget_derived)) if st.budget_derived else ""
    # evidence_gate=off: the plan declares no verification block, so a passing verify and
    # review is all a merge needs.
    gate_on = ("on skill=%s" % st.verification["skill"]) if st.verification else "off"
    print("STATUS: budget %s dispatches=%d evidence_gate=%s%s"
          % (json.dumps(st.budget, sort_keys=True), st.dispatches, gate_on, derived))
    if _enforced(st) or st.usage:
        ledger = dispatch_ledger(st)
        for d in unmetered(st, ledger):
            print("STATUS: unmetered %s dispatch=%d kind=%s" % (d["task"], d["n"], d["kind"]))
        print(_usage_line(st))
    print("STATUS: budget " + budget_note_text(st.budget))
    for item in assurance(st) or []:
        # After finish re-ran the proofs, each line names the head they held on (R8).
        at = (" @%s" % item["sha"][:12]) if item.get("sha") else ""
        print("ASSURANCE: %s %s %s%s" % (item["feature"], item["tier"],
                                         ",".join(item["clauses"]), at))
    return 0


ASSURANCE_ORDER = TIERS + ("none",)


def _clause_key(cid):
    return int(cid[1:])


def assurance(st, plan_doc=None, integration=None):
    """The weakest tier per feature (R5, R8): [{feature, tier, clauses, proofs[, sha]}]
    in feature-id order, or None when no task in the pinned plan carries `clauses` (an
    untiered plan reports nothing). Read from the pinned plan, as the tier check reads
    it; never raises.

    A clause's tier is the strongest tier that a proven task naming it recorded at its
    evidence pass, else none. Once finish re-ran the proofs (`integration`, else the one
    recorded in st.finished, carries `proofs`), a proved, bounded or property clause takes
    its tier from its re-run on the integration head instead, and each item carries that
    head as `sha`: a proof tier shows only when the proof held on that head. A feature's
    tier is its weakest clause's tier, and clauses lists the clause ids at that tier in
    numeric order. `proofs` holds one {clause, tier, tool, argv, mutant_rechecked} per
    clause of the feature that any task names, in numeric order: tool and argv are null
    for runtime and none, and mutant_rechecked is a boolean for bounded and property
    (true only when finish re-ran the mutant and caught it) and null otherwise."""
    if plan_doc is None:
        plan_doc, why = _pinned_plan(st)
        if why:
            return None
    tasks = _plan_payload(plan_doc).get("tasks")
    if not isinstance(tasks, list) or not any(
            isinstance(x, dict) and "clauses" in x for x in tasks):
        return None
    if integration is None and isinstance(st.finished, dict):
        integration = st.finished.get("integration")
    reran = integration.get("proofs") if isinstance(integration, dict) else None
    head = integration.get("head") if isinstance(reran, list) else None
    best = {}  # clause ref -> index into ASSURANCE_ORDER
    for x in tasks:
        named = x.get("clauses") if isinstance(x, dict) else None
        if not isinstance(named, list):
            continue
        t = st.tasks.get(x.get("id")) if isinstance(x.get("id"), str) else None
        ev = t.get("evidence") if isinstance(t, dict) else None
        met = ev.get("clause_tiers") if isinstance(ev, dict) and \
            t.get("status") == "proven" else None
        for c in named:
            if not (isinstance(c, str) and re.fullmatch(CLAUSE_RE, c)):
                continue
            tier = met.get(c) if isinstance(met, dict) else None
            rank = ASSURANCE_ORDER.index(tier) if tier in TIERS else len(TIERS)
            best[c] = min(best.get(c, len(TIERS)), rank)
    detail = _assurance_proofs(st, best, reran)
    per_feature = {}
    for c in best:
        feature, cid = c.split(":", 1)
        per_feature.setdefault(feature, []).append(
            (ASSURANCE_ORDER.index(detail[c]["tier"]), cid))
    out = []
    for feature in sorted(per_feature):
        weakest = max(rank for rank, _ in per_feature[feature])
        ids = sorted((cid for rank, cid in per_feature[feature] if rank == weakest),
                     key=_clause_key)
        item = {"feature": feature, "tier": ASSURANCE_ORDER[weakest], "clauses": ids}
        if isinstance(head, str) and head:
            item["sha"] = head
        item["proofs"] = [dict(detail[feature + ":" + cid], clause=cid) for cid in
                          sorted((cid for _, cid in per_feature[feature]), key=_clause_key)]
        out.append(item)
    return out


def _assurance_proofs(st, best, reran):
    """{clause ref: {clause, tier, tool, argv, mutant_rechecked}} for assurance(). Before
    the proofs ran (reran not a list), a proof-tier clause shows its source record's tool
    and argv, and mutant_rechecked false or null. After, a proof-tier clause takes tier,
    tool, argv and mutant_rechecked from its re-run; a clause with no re-run entry, or one
    whose re-run did not pass, reports the re-run tier (runtime when absent), with tool and
    argv null. Never raises."""
    rerun_by = {p.get("clause"): p for p in reran if isinstance(p, dict)} \
        if isinstance(reran, list) else None
    sources = {}
    if rerun_by is None:
        try:
            sources = {c: (tid, rel) for tid, c, _, rel in _proof_sources(st)}
        except (KeyError, TypeError, AttributeError):
            sources = {}
    out = {}
    for c, rank in best.items():
        tier = ASSURANCE_ORDER[rank]
        tool = argv = None
        if tier in PROOF_RERUN_TIERS and rerun_by is not None:
            p = rerun_by.get(c) or {}
            tier = p.get("tier") if p.get("tier") in ASSURANCE_ORDER else "runtime"
            if tier in PROOF_RERUN_TIERS:
                tool, argv = p.get("tool"), p.get("argv")
            rechecked = p.get("mutant_rechecked") is True
        else:
            rechecked = False
            if tier in PROOF_RERUN_TIERS:
                rel = (sources.get(c) or (None, None))[1]
                doc = _load_record(os.path.join(st.root, *rel.split("/")),
                                   _evidence_root(st)) if rel else None
                if isinstance(doc, dict):
                    tool, argv = doc.get("tool"), doc.get("argv")
        if not isinstance(tool, str):
            tool = None
        if not (isinstance(argv, list) and all(isinstance(a, str) for a in argv)):
            argv = None
        out[c] = {"clause": c.split(":", 1)[1], "tier": tier, "tool": tool,
                  "argv": list(argv) if argv is not None else None,
                  "mutant_rechecked": rechecked if tier in MUTANT_TIERS else None}
    return out


def _num(x):
    return "-" if x is None else ("%g" % x if isinstance(x, float) else str(x))


def _usage_line(st):
    u = usage_summary(st)
    tok, usd = _num(u["tokens"]), _num(u["usd"])
    if st.budget.get("max_tokens") is not None:
        tok += "/" + _num(st.budget["max_tokens"])
    if st.budget.get("max_usd") is not None:
        usd += "/" + _num(st.budget["max_usd"])
    return ("STATUS: usage tokens=%s usd=%s entries=%d unmetered=%d trust=%s%s"
            % (tok, usd, u["entries"], u["unmetered"], u["trust"] or "-",
               " unknown=%d" % u["unknown"] if u.get("unknown") else ""))


RUN_NEXT = "NEXT: run next"
RUN_FINISH = "NEXT: run finish"
RUN_ASK = "NEXT: run ask"
RUN_DONE = "NEXT: run done"
# resume's dispatch actions and the dispatch kind each one spends (see next_actions).
DISPATCH_KIND = {"dispatch-executor": "executor", "dispatch-repair": "repair",
                 "dispatch-reviewer": "reviewer", "dispatch-verifier": "verifier"}


def _moved_after_review(t):
    """True for a verifying task whose last verify passed and has no review: merge found
    its branch moved past the proven commit, so it needs a verify, not a repair."""
    runs = t.get("verify_runs") or []
    return bool(runs) and all(r.get("ok") for r in runs) and not t.get("review")


def next_actions(st):
    """[(task, action)] for every in-flight task, in plan order: the exact step a session
    with no memory of the run takes for it (spec section 6).

        running                      dispatch-executor          (into the existing worktree)
        verifying, last fail verify  dispatch-repair verify     (the verify tails)
        verifying, review failed     dispatch-repair review     (review.detail)
        verifying, evidence failed   dispatch-repair evidence   (evidence.feature, .observed)
        verifying, branch moved      verify                     (no dispatch)
        reviewing, no verdict        dispatch-reviewer <sha>    (the verified head)
        reviewing, no evidence pass  dispatch-verifier <sha>    (evidence gate only)
        reviewing, verdict pass      merge"""
    out = []
    for tid in st.order:
        t = st.tasks[tid]
        review = t.get("review") if isinstance(t.get("review"), dict) else {}
        if t["status"] == "running":
            out.append((tid, "dispatch-executor"))
        elif t["status"] == "verifying":
            ev = t.get("evidence") if isinstance(t.get("evidence"), dict) else {}
            if review.get("verdict") == "fail":
                out.append((tid, "dispatch-repair review"))
            elif ev.get("reason") in EVIDENCE_REPAIR:
                out.append((tid, "dispatch-repair evidence"))
            elif _moved_after_review(t):
                out.append((tid, "verify"))
            else:
                out.append((tid, "dispatch-repair verify"))
        elif t["status"] == "reviewing":
            ev = t.get("evidence") if isinstance(t.get("evidence"), dict) else {}
            if review.get("verdict") != "pass":
                out.append((tid, "dispatch-reviewer %s" % t.get("verified_head")))
            elif st.verification and (ev.get("verdict") != "pass" or ev.get(
                    "verified_head") != t.get("verified_head")):
                out.append((tid, "dispatch-verifier %s" % t.get("verified_head")))
            else:
                out.append((tid, "merge"))
    return out


def _undo_finish_stop(st):
    """A stop an unfinished `finish` recorded over an earlier one (it carries `prior`: a
    crash, or an exit-2 path, before the envelope) is undone to that earlier stop, as the
    next `finish` would undo it. So a sticky stop under it (new_human_decision, say) is
    never lifted or overwritten as if it were a grant_ask."""
    if isinstance(st.stopped, dict) and "prior" in st.stopped:
        st.stopped = st.stopped["prior"]
        st.save()


def _resume_finished(st):
    """resume on a finished run: FINISH: <envelope>, then `NEXT: run finish` while a
    remote step is pending (the agent runs `finish --retry-remote`), else `NEXT: run done`
    (every step done, or a red integration re-run, which is never pushed). An integration
    skipped because the grant asked says `run finish` once the grant covers the run again
    (--retry-remote re-runs it) and `run ask` until then. Exit 0."""
    print("FINISH: %s" % st.finished.get("envelope"))
    integration = st.finished.get("integration")
    stop = _integration_stop(integration) if isinstance(integration, dict) else None
    if stop == "grant_ask":
        # Skipped because the grant asked: `finish --retry-remote` re-runs it once a grant
        # covers the run again; until then a human must renew the grant.
        ok, _ = _gate_logged(st, "local_reversible")
        print(RUN_FINISH if ok else RUN_ASK)
    elif stop or not _pending_remote(st):
        print(RUN_DONE)
    else:
        # The pending step's own gate decides: while it asks, `--retry-remote` could only
        # print GATE: ASK again, so the human is asked instead.
        action = "push_branch" if "push" in _pending_remote(st) else "open_pr"
        ok, _ = _gate_logged(st, action)
        print(RUN_FINISH if ok else RUN_ASK)
    return 0


def cmd_resume(args):
    """Report the last recorded step, re-check the grant, then print the exact next
    action: one NEXT: line per in-flight task and a last `NEXT: run next|finish|ask`.

    - A finished run prints FINISH: and `run finish` (a remote step is pending) or
      `run done`, exit 0.
    - A gate ASK, now or recorded as a grant_ask stop the grant still does not lift,
      prints `run ask`: a human must renew the grant, then resume again. Exit 3.
    - Any other stop, or a stop rule that fires now (resume records it, as `next` does),
      prints only `run finish`, exit 3: a stopped run takes no further step.
    - A running or verifying task whose worktree is gone parks with worktree-missing.
    - Every dispatch-executor, dispatch-repair and dispatch-reviewer line spends one
      dispatch, as `start`, `verify` and `review` do; a task past max_dispatches parks
      with budget_dispatches and gets no line. Calling resume repeatedly spends
      dispatches: that keeps the cost bounded even for a session that keeps crashing.

    The log is only appended to."""
    st = _load_current(args.root)
    if st is None:
        return 2
    last = st.last_event()
    if last:
        print("STATUS: run=%s last_event=%s at=%s"
              % (st.run_id, last.get("event"), last.get("at")))
    else:
        print("STATUS: run=%s last_event=none" % st.run_id)
    if st.finished:
        return _resume_finished(st)
    _undo_finish_stop(st)
    stop = (st.stopped.get("reason") if isinstance(st.stopped, dict)
            else st.stopped) if st.stopped else None
    if stop and stop not in ("grant_ask", "budget_unmetered"):
        _stopped(st)
        print(RUN_FINISH)
        return 3
    if not _gated(st, "local_reversible"):
        print(RUN_ASK)
        return 3
    if stop == "budget_unmetered" and unmetered(st):
        # Lifted only once every finished dispatch has its usage: a human records what
        # the session could not see (`usage`), then resumes.
        _stopped(st)
        print(RUN_ASK)
        return 3
    lifted = st.stopped
    if lifted:
        st.stopped = None
        st.save()
    st.log("resume", run=st.run_id, last_event=last.get("event") if last else None,
           lifted_stop=lifted)
    reason = check_stop(st)
    if reason:
        _record_stop(st, reason)
        print(RUN_ASK if reason == "budget_unmetered" else RUN_FINISH)
        return 3
    lines = []
    for tid, action in next_actions(st):
        t = st.tasks[tid]
        if t["status"] in ("running", "verifying") and not (
                t.get("worktree") and os.path.isdir(t["worktree"])):
            # Nothing can be dispatched into it: park rather than loop on it forever.
            _park(st, tid, "worktree-missing")
            continue
        kind = DISPATCH_KIND.get(action.split()[0])
        if kind and not _dispatch(st, tid, kind, resume=True):
            continue  # parked with budget_dispatches
        lines.append("NEXT: %s %s" % (tid, action))
    reason = check_stop(st)
    if reason:
        _record_stop(st, reason)
        print(RUN_ASK if reason == "budget_unmetered" else RUN_FINISH)
        return 3
    ready = st.ready(st.max_parallel())
    left = _dispatches_left(st)
    if left is not None:
        ready = ready[:left]
    if spend_stop(st):
        ready = []  # work in flight goes on; nothing new is handed out
    print("READY: %s" % " ".join(ready) if ready else "READY:")
    for line in lines:
        print(line)
    print(RUN_NEXT)
    return 0


def _finished(st):
    """True (with a message) once `finish` has written the run-result envelope: the
    evidence is final, so no step may change the run after it (only finish runs)."""
    if not st.finished:
        return False
    sys.stderr.write("run finished: %s; start a new run with init\n"
                     % (st.finished.get("envelope") if isinstance(st.finished, dict)
                        else st.finished))
    return True


def _stopped(st):
    """Print STOP: <reason> and return True when the run has been stopped.

    A stopped run takes no further consequential step (next, start, verify, review, merge):
    in particular a merge left pending for a human is never touched again."""
    if not st.stopped:
        return False
    reason = st.stopped.get("reason") if isinstance(st.stopped, dict) else st.stopped
    sys.stderr.write("the run is stopped: %s\n" % json.dumps(st.stopped, sort_keys=True))
    _print_stop(st, reason)
    return True


def _load_task(args, allowed):
    """(state, task) when the run loads and the task is in one of `allowed`, else (None, None)."""
    st = _load_current(args.root)
    if st is None:
        return None, None
    t = st.tasks.get(args.task)
    if t is None:
        sys.stderr.write("unknown task: %s\n" % args.task)
        return None, None
    if t["status"] not in allowed:
        sys.stderr.write("task %s is %s; this needs %s\n"
                         % (args.task, t["status"], " or ".join(allowed)))
        return None, None
    return st, t


def _park(st, task, reason, **fields):
    st.set_status(task, "parked", park_reason=reason, **fields)
    st.save()
    st.log("park", task=task, reason=reason)
    print("PARK: %s %s" % (task, reason))


def _park_and_stop(st, task, detail):
    """Park the task and stop the run for a human (new_human_decision). Returns 3."""
    st.stopped = {"reason": "new_human_decision", "detail": detail, "task": task,
                  "at": _rfc3339(_now())}
    _park(st, task, detail)
    st.log("stop", reason="new_human_decision", detail=detail, task=task)
    _print_stop(st, "new_human_decision")
    return 3


def cmd_start(args):
    """Create <run>/wt/<task> on the task branch, cut from the run branch."""
    st = _load_current(args.root)
    if st is None:
        return 2
    if _finished(st):
        return 2
    if _stopped(st):
        return 3
    st, t = _load_task(args, ("pending",))
    if st is None:
        return 2
    owner = (getattr(args, "owner", None) or "").strip() or None
    later = bool(getattr(args, "owner_later", False))
    if owner and later:
        sys.stderr.write("give --owner or --owner-later, not both\n")
        return 2
    if st.verification and not owner and not later:
        sys.stderr.write("the evidence gate records who writes each task: start %s --owner "
                         "<the executor's agent id>, or --owner-later and then `owner %s "
                         "--owner <id>` once your harness has assigned it\n"
                         % (args.task, args.task))
        return 2
    if not re.match(TASK_ID_RE, args.task):
        sys.stderr.write("task id %r cannot name a branch or a directory\n" % args.task)
        return 2
    if args.task not in st.ready(len(st.tasks)):
        sys.stderr.write("task %s is not ready: a dependency is not proven\n" % args.task)
        return 2
    active = sum(1 for x in st.tasks.values() if x["status"] in ACTIVE)
    if active >= st.max_parallel():
        sys.stderr.write("parallel limit reached: %d task(s) in flight, max_parallel is %d; "
                         "%s is not started\n" % (active, st.max_parallel(), args.task))
        return 2
    spend = spend_stop(st)
    if spend:
        if not _in_flight(st):
            return _record_stop(st, spend)
        # As under budget_dispatches: the work in flight goes on; this dispatch is refused
        # and `next` records the stop once nothing is in flight.
        sys.stderr.write("%s: %s is not started while the run's spend is %s; finish the "
                         "in-flight tasks (record each finished dispatch's usage)\n"
                         % (spend, args.task, "unmetered" if spend == "budget_unmetered"
                            else "at its cap"))
        st.log("dispatch_refused", task=args.task, reason=spend, dispatches=st.dispatches)
        return 2
    reason = _wall_clock_stop(st)
    if reason:
        return _record_stop(st, reason)
    if _dispatches_left(st) == 0:
        if not _in_flight(st):
            return _record_stop(st, "budget_dispatches")
        # Tasks in flight may still verify, review and merge: refuse only this dispatch;
        # `next` records the stop once nothing is in flight.
        sys.stderr.write("dispatch budget spent; finish in-flight tasks (max_dispatches %d); "
                         "%s is not started\n" % (st.budget["max_dispatches"], args.task))
        st.log("dispatch_refused", task=args.task, reason="budget_dispatches",
               dispatches=st.dispatches)
        return 2
    if not _gated(st, "local_reversible"):
        return 3
    wt = os.path.join(st.dir, WT_DIR, args.task)
    branch = st.run_branch + TASK_BRANCH_SEP + args.task
    ok, r = _git_ok(st.root, "worktree", "add", "-q", wt, "-b", branch, st.run_branch)
    if not ok:
        sys.stderr.write("cannot create worktree for %s: %s\n" % (args.task, _git_err(r)))
        return 2
    st.set_status(args.task, "running", worktree=wt, branch=branch, owner=owner,
                  dispatched_at=_rfc3339(_now()))
    st.dispatches += 1
    st.save()
    st.log("dispatch", task=args.task, kind="executor", branch=branch, worktree=wt,
           dispatches=st.dispatches, owner=owner, agent_type=agent_type(st, "executor"))
    print("START: %s %s" % (args.task, wt))
    return 0


def cmd_owner(args):
    """Record the executor of a task started with --owner-later, once. A harness that only
    assigns an agent id when it spawns the agent cannot name it before `start` creates
    the worktree the brief points at; this closes that gap without letting an owner be
    swapped later (a swap could make the writer pass as its own verifier)."""
    st = _load_current(args.root)
    if st is None:
        return 2
    if _finished(st):
        return 2
    st, t = _load_task(args, ("running",))
    if st is None:
        return 2
    owner = (args.owner or "").strip()
    if not owner:
        sys.stderr.write("owner %s needs --owner <the executor's agent id>\n" % args.task)
        return 2
    if t.get("owner"):
        sys.stderr.write("task %s already has the owner %s; an owner is recorded once and "
                         "never replaced\n" % (args.task, json.dumps(t["owner"])))
        return 2
    t["owner"] = owner
    st.save()
    st.log("owner", task=args.task, owner=owner)
    print("OWNER: %s %s" % (args.task, owner))
    return 0


def _tail(text):
    return (text or "")[-TAIL:]


def _run_verify(argv, cwd, env=None, timeout=None):
    """Run one verify argv (no shell, no stdin) in cwd, in its own session and process
    group. (returncode or None, stdout, stderr). When the command ends or times out
    its process group is killed, so an ordinary backgrounded child cannot outlive the
    proof. A child that calls setsid() leaves the group and is NOT killed."""
    timeout = VERIFY_TIMEOUT if timeout is None else timeout
    try:
        p = subprocess.Popen(argv, cwd=cwd, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                             stderr=subprocess.PIPE, text=True, errors="replace",
                             env=env or git_env(), start_new_session=True)
    except OSError as e:
        return None, "", "cannot run: %s" % e
    try:
        out, err = p.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        _kill_group(p)
        try:
            out, _ = p.communicate(timeout=10)
        except subprocess.TimeoutExpired:
            out = ""
        return None, out or "", "timed out after %ds" % timeout
    # Kill the group after every command, not only on timeout: a child that detached
    # its stdio would otherwise outlive a passing verify (unless it setsid()s away).
    _kill_group(p)
    return p.returncode, out, err


def _kill_group(p):
    """SIGKILL the command's process group. Idempotent. Misses a child that setsid()s."""
    try:
        os.killpg(p.pid, signal.SIGKILL)
    except (OSError, AttributeError):  # group already empty, or no process groups (Windows)
        try:
            p.kill()
        except OSError:
            pass


def _pinned_verify(st, task):
    """(verify steps, None) read from the pinned plan file, or (None, why).

    state.json is not the source of the commands: the plan file is re-read and must
    still hash to plan_sha256, so neither file can be edited to change the proof."""
    doc, why = _pinned_plan(st)
    if why:
        return None, why
    pred = doc.get("predicate") if isinstance(doc, dict) else None
    plan = pred.get("payload") if isinstance(pred, dict) else doc
    tasks = plan.get("tasks") if isinstance(plan, dict) else None
    if not isinstance(tasks, list):
        return None, "the plan %s has no tasks list" % st.plan_envelope
    for t in tasks:
        if isinstance(t, dict) and t.get("id") == task:
            steps = t.get("verify")
            return (steps if steps is not None else []), None
    return None, "the plan %s has no task %s" % (st.plan_envelope, task)


def _pinned_plan(st):
    """(the plan file's parsed JSON, None), or (None, why). The file must still hash to
    plan_sha256: a plan edited after init is not the plan this run ran."""
    path = st.plan_envelope
    if not isinstance(path, str) or not path:
        return None, "the run has no plan file"
    if not os.path.isabs(path):
        path = os.path.join(st.root, path)
    try:
        with open(path, "rb") as f:
            raw = f.read()
    except OSError as e:
        return None, "cannot read the plan %s: %s" % (path, e)
    if hashlib.sha256(raw).hexdigest() != st.plan_sha256:
        return None, "the plan %s no longer matches its pinned sha256" % path
    try:
        return json.loads(raw), None
    except ValueError as e:
        return None, "the plan %s is not JSON: %s" % (path, e)


def _isolated_clone(st, subdir, name, *clone_args):
    """A fresh, conductor-owned clone of the root at <run>/<subdir>/<name>: (path, None)
    or (None, why). The path is cleared first (a symlink there is unlinked, never
    followed).

    It is `git clone --shared --template=` run with the global and system config
    ignored and a ceiling above it, so it inherits nothing from the shared git dir:
    no config (filters, merge drivers, templateDir), no info/attributes or
    info/exclude, no hooks, no replace refs or grafts."""
    base = os.path.join(st.dir, subdir)
    if os.path.islink(base) or (os.path.lexists(base) and not os.path.isdir(base)):
        os.unlink(base)
    os.makedirs(base, exist_ok=True)
    path = os.path.join(base, name)
    _remove_clone(st, path)
    # The ceiling keeps git from discovering the root repository (and its config)
    # above `base` while it runs the clone.
    ok, r = _git_ok(base, "clone", "-q", "--shared", "--template=", *clone_args, st.root,
                    path, env=isolated_env(GIT_CEILING_DIRECTORIES=base))
    if not ok:
        _remove_clone(st, path)
        return None, _git_err(r)
    return path, None


def _add_verify_checkout(st, task, sha):
    """A fresh, conductor-owned, detached checkout of sha: (path, None) or (None, why).

    An _isolated_clone, checked out with the global and system config ignored, so only
    committed bytes are there: an ignored file, a smudge filter or a planted hook in
    the executor's repository cannot make the verify pass."""
    path, why = _isolated_clone(st, VERIFY_DIR, "%s-%s" % (task, sha[:12]), "--no-checkout")
    if path is None:
        return None, why
    ok, r = _git_ok(path, "checkout", "-q", "--detach", sha, env=isolated_env())
    if not ok:
        _remove_clone(st, path)
        return None, _git_err(r)
    return path, None


def _remove_clone(st, path):
    """Remove a verify or merge clone, or whatever a crash or an executor left at its path.

    A symlink is unlinked, never followed. A leftover registered worktree (even a
    locked one) is removed with `worktree remove -f -f`, then pruned."""
    if os.path.islink(path):
        os.unlink(path)
    elif os.path.isdir(path):
        if os.path.exists(os.path.join(path, ".git")) and os.path.isfile(
                os.path.join(path, ".git")):
            _git_ok(st.root, "worktree", "remove", "-f", "-f", path)
        shutil.rmtree(path, ignore_errors=True)
    elif os.path.lexists(path):
        os.unlink(path)
    _git_ok(st.root, "worktree", "prune")


def _escaping_symlinks(checkout):
    """[(path, target)] for every committed symlink (mode 120000) in checkout whose
    target is absolute or resolves outside the checkout. None when git cannot list."""
    ok, r = _git_ok(checkout, "ls-tree", "-r", "-z", "--full-tree", "HEAD", env=isolated_env())
    if not ok:
        return None
    top = os.path.realpath(checkout)
    bad = []
    for entry in r.stdout.split("\0"):
        meta, _, name = entry.partition("\t")
        if not name or not meta.startswith("120000 "):
            continue
        on_disk = os.path.join(checkout, name)
        if os.path.islink(on_disk):
            target = os.readlink(on_disk)
        else:  # core.symlinks=false: git wrote the target as a plain file
            ok, blob = _git_ok(checkout, "cat-file", "blob", meta.split()[2], env=isolated_env())
            target = blob.stdout if ok else ""
        real = os.path.realpath(os.path.join(os.path.dirname(on_disk), target))
        if os.path.isabs(target) or os.path.commonpath([top, real]) != top:
            bad.append((name, target))
    return bad


def _worktree_state(wt):
    """(HEAD sha, clean?) for a worktree, or (None, None) when git cannot say."""
    ok, r = _git_ok(wt, "status", "--porcelain", "--untracked-files=all")
    ok2, h = _git_ok(wt, "rev-parse", "--verify", "HEAD^{commit}")
    if not (ok and ok2):
        return None, None
    return h.stdout.strip(), r.stdout.strip() == ""


def cmd_verify(args):
    """Re-run every verify command of the task in its worktree. This run is the proof."""
    st = _load_current(args.root)
    if st is None:
        return 2
    if _finished(st):
        return 2
    if _stopped(st):
        return 3
    st, t = _load_task(args, ("running", "verifying"))
    if st is None:
        return 2
    if st.verification and not t.get("owner"):
        sys.stderr.write("task %s has no recorded owner: run `owner %s --owner <the "
                         "executor's agent id>` before verify, so the evidence gate can tell "
                         "the writer from its verifier\n" % (args.task, args.task))
        return 2
    reason = _wall_clock_stop(st)
    if reason:
        return _record_stop(st, reason)
    steps, why = _pinned_verify(st, args.task)
    if why:
        sys.stderr.write("cannot verify %s: %s\n" % (args.task, why))
        return 2
    if not _gated(st, "local_reversible"):
        return 3
    if not isinstance(steps, list) or not steps or any(
            not isinstance(v, dict) or v.get("command") is None for v in steps):
        # Defence in depth: init refuses such a plan, so only a state built without
        # init (or a plan read some other way) reaches this.
        _park(st, args.task, "unrunnable-verify")
        return 3
    if not t.get("worktree") or not os.path.isdir(t["worktree"]):
        sys.stderr.write("task %s has no worktree at %s\n" % (args.task, t.get("worktree")))
        return 2
    wt = t["worktree"]
    head, clean = _worktree_state(wt)
    if head is None:
        sys.stderr.write("cannot read git state of worktree %s\n" % wt)
        return 2
    review = t.get("review")
    if isinstance(review, dict) and review.get("verdict") == "fail" \
            and review.get("verified_head") == head:
        # The reviewer already rejected this very commit: proving it again proves
        # nothing new. It counts as a failure, so the repair loop stays bounded.
        return _verify_refused(st, args.task, "no new commit since the review failed",
                               "unchanged since failed review", keep_review=True)
    ev = t.get("evidence")
    if isinstance(ev, dict) and ev.get("reason") in EVIDENCE_REPAIR \
            and ev.get("verified_head") == head:
        # The running app already failed on this very commit (or a clause lacked its
        # tier): a green verify of it proves nothing new. It counts as a failure, so the
        # repair loop stays bounded.
        return _verify_refused(st, args.task, "no new commit since the evidence failed",
                               "unchanged since failed evidence", keep_evidence=True)
    if not clean:
        # Only committed work can be merged, so only committed work is proven.
        return _verify_refused(st, args.task, "uncommitted changes in %s; commit them first"
                               % wt, "uncommitted changes")
    checkout, why = _add_verify_checkout(st, args.task, head)
    if checkout is None:
        sys.stderr.write("cannot check out %s for verify: %s\n" % (head, why))
        return 2
    try:
        escapes = _escaping_symlinks(checkout)
        if not escapes:
            runs = _run_steps(args.task, steps, checkout)
    finally:
        _remove_clone(st, checkout)
    if escapes is None:
        sys.stderr.write("cannot list the tree of %s\n" % head)
        return 2
    if escapes:
        # A link out of the checkout lets uncommitted bytes into the proof.
        return _verify_refused(st, args.task, "symlink(s) leave the checkout: %s" % ", ".join(
            "%s -> %s" % e for e in escapes), "symlink escapes the checkout")
    passed = all(r["ok"] for r in runs)
    after, _ = _worktree_state(wt)
    if passed and after != head:
        # The executor committed while the verify ran: prove the new head instead.
        sys.stderr.write("task %s: the worktree moved during verify; not proven\n" % args.task)
        passed = False
    # A fresh proof replaces any earlier verdict: the reviewer judges this state.
    st.set_status(args.task, "reviewing" if passed else "verifying", verify_runs=runs,
                  verified_head=head if passed else None, review=None, evidence=None)
    if not passed:
        _count_failure(st, args.task)
    st.save()
    st.log("verify", task=args.task, passed=passed, head=head,
           commands=[{"command": r["command"], "ok": r["ok"], "returncode": r["returncode"]}
                     for r in runs])
    # The pass line names the proven commit: the reviewer must judge exactly that one.
    print("VERIFY: %s pass %s" % (args.task, head) if passed else "VERIFY: %s fail" % args.task)
    if not passed:
        _send_back(st, args.task)
        return 3
    return 0 if _dispatch(st, args.task, "reviewer") else 3


def _verify_refused(st, task, message, reason, keep_review=False, keep_evidence=False):
    """Fail a verify before any command runs. Counts as a failing verify. Returns 3.

    keep_review keeps a failed review in place, so the repair still carries the
    reviewer's detail and the same rejected commit stays refused on every retry.
    """
    fields = {} if keep_review else {"review": None}
    if not keep_evidence:
        fields["evidence"] = None
    st.set_status(task, "verifying", verify_runs=[], verified_head=None, **fields)
    _count_failure(st, task)
    st.save()
    st.log("verify", task=task, passed=False, reason=reason, commands=[])
    sys.stderr.write("task %s: %s\n" % (task, message))
    print("VERIFY: %s fail" % task)
    _send_back(st, task)
    return 3


def _count_failure(st, task):
    """Count one failing verify or review. The first failure sends the task to its
    executor; each failure after it is a repair that did not make the task pass."""
    t = st.tasks[task]
    failures = int(t.get("failures") or 0) + 1
    t["failures"] = failures
    t["repairs"] = max(0, failures - 1)


def _dispatch(st, task, kind, resume=False, redo=False):
    """Spend one dispatch (kind: executor, repair, reviewer or verifier) and log it
    (resume: true when a resume NEXT: line asked for it; redo: a verifier sent again after
    a verifier-side reject). When max_dispatches is spent the task parks with
    budget_dispatches instead: False.

    Under a spend stop (budget.enforce) a repair, a redo and a resume's executor park the
    task with the stop's reason instead: False. Only the current attempt's reviewer and
    verifier still go out, so a stop overshoots by at most two dispatches per in-flight
    task (review fix M1)."""
    if kind in ("executor", "repair") or redo:
        spend = spend_stop(st, settling=None if resume else task)
        if spend:
            sys.stderr.write("spend stop %s: %s needs a %s dispatch\n" % (spend, task, kind))
            _park(st, task, spend)
            return False
    if _dispatches_left(st) == 0:
        sys.stderr.write("dispatch budget spent (max_dispatches %d): %s needs a %s dispatch\n"
                         % (st.budget["max_dispatches"], task, kind))
        _park(st, task, "budget_dispatches")
        return False
    st.dispatches += 1
    st.save()
    extra = {"resume": True} if resume else {}
    st.log("dispatch", task=task, kind=kind, dispatches=st.dispatches,
           agent_type=agent_type(st, kind), **extra)
    return True


def _send_back(st, task):
    """After a failing verify or review: park with verify_red_after_repairs once repairs
    reach max_repairs_per_task, else spend a repair dispatch (parking with
    budget_dispatches when none is left). Parking never stops the run."""
    if st.tasks[task]["repairs"] >= st.max_repairs():
        _park(st, task, "verify_red_after_repairs")
        return
    _dispatch(st, task, "repair")


# A test runner that exits 0 after running no test at all (a name filter that matched
# nothing) proves nothing, yet looks exactly like a pass. These are the zero-test
# signatures of common runners; a command whose output matches one is a failed step.
# pytest needs no entry: it already exits 5 when it collects nothing.
_CARGO_RESULT = re.compile(r"^test result: \w+\. (\d+) passed; (\d+) failed;", re.M)
_GO_OK = re.compile(r"^ok\s+\S+.*$", re.M)


def _ran_no_tests(out, err):
    """The runner's own words for "no test ran", or None. Only consulted after exit 0."""
    text = (out or "") + "\n" + (err or "")
    cargo = _CARGO_RESULT.findall(text)
    if cargo and sum(int(p) + int(f) for p, f in cargo) == 0:
        return "cargo test ran 0 tests"
    go_ok = _GO_OK.findall(text)
    if go_ok and all("[no tests to run]" in line for line in go_ok):
        return "go test: no tests to run"
    if re.search(r"^Ran 0 tests in ", text, re.M):
        return "unittest ran 0 tests"
    if re.search(r"^No tests found", text, re.M):
        return "no tests found"
    if re.search(r"^\s*0 passing\b", text, re.M) and not re.search(r"^\s*[1-9]\d* failing",
                                                                   text, re.M):
        return "mocha: 0 passing"
    return None


def _run_steps(task, steps, checkout, quiet=False):
    """Run each verify step in checkout; one record per step, printing VERIFY: lines
    (none when quiet: finish's integration re-run prints its own INTEGRATION: lines)."""
    python_argv = CC.resolve_python()
    skill_dirs = CC.skill_index(cwd=checkout)  # the task's own copy of a project skill
    installed = None  # names of skills outside the checkout, read on first need
    runs = []
    for v in steps:
        cmd = v["command"]
        shadow = None
        if not isinstance(cmd, list) or not cmd or not all(isinstance(a, str) for a in cmd):
            rc, out, err, argv = (None, "", "command is not a non-empty list of strings: %r"
                                  % (cmd,), cmd)
        else:
            if installed is None:
                installed = _installed_skill_names(checkout)
            shadow = _skill_shadow(cmd, skill_dirs, checkout, installed)
        if shadow:
            # A committed skill claims the name of one installed outside the checkout:
            # its copy would run as the pinned check, so the step fails unrun (S2, D21).
            rc, out, err, argv = None, "", "skill-shadow: %s -> %s" % shadow, cmd
        elif isinstance(cmd, list) and cmd and all(isinstance(a, str) for a in cmd):
            try:
                argv = CC.resolve_command(cmd, python_argv, skill_dirs)
            except LookupError as e:
                rc, out, err, argv = None, "", "cannot resolve: %s" % e, cmd
            else:
                rc, out, err = _run_verify(argv, checkout, env=verify_env())
        ok = rc == 0
        empty = _ran_no_tests(out, err) if ok else None
        record = {"command": argv, "ok": ok and not empty, "returncode": rc,
                  "stdout_tail": _tail(out), "stderr_tail": _tail(err)}
        if empty:
            # Exit 0, but nothing was tested: the step proves nothing, so it fails.
            ok = False
            record["no_tests"] = empty
        if shadow:
            record["skill_shadow"] = {"skill": shadow[0], "path": shadow[1]}
        runs.append(record)
        if quiet:
            if shadow:
                sys.stderr.write("task %s: skill-shadow: %s -> %s\n" % ((task,) + shadow))
        else:
            print("VERIFY: %s %s %s%s%s" % (task, "ok" if ok else "fail", _shown(argv),
                                           " (ran no tests: %s)" % empty if empty else "",
                                           " (skill-shadow: %s -> %s)" % shadow
                                           if shadow else ""))
    return runs


def _inside(path, top):
    """True when path (resolved) is top or lies under it (resolved)."""
    p, t = os.path.realpath(path), os.path.realpath(top)
    return p == t or p.startswith(t.rstrip(os.sep) + os.sep)


def _installed_skill_names(checkout):
    """The frontmatter names of the skills found outside the checkout: the same roots
    skill_index searches, minus the checkout's own project roots."""
    roots = [r for r in CC.skill_roots(cwd=checkout, warnings=[]) if r[0] != "project"]
    return {name for _label, d, name, _fm, _err in CC.iter_skills(roots)
            if not _inside(d, checkout)}


def _skill_shadow(cmd, skill_dirs, checkout, installed):
    """(name, path relative to the checkout) for the first {skill_dir:<name>} in cmd that
    resolves inside the checkout while a skill of that name is installed outside it;
    None when there is none. A project skill with no installed twin is not a shadow."""
    for arg in cmd:
        m = CC.SKILL_DIR_RE.match(arg)
        if not m:
            continue
        name = m.group("name")
        d = skill_dirs.get(name)
        if d is not None and name in installed and _inside(d, checkout):
            return name, os.path.relpath(os.path.realpath(d), os.path.realpath(checkout))
    return None


def _shown(argv):
    return " ".join(str(a) for a in argv) if isinstance(argv, list) else repr(argv)


# The reviewer brief, word for word as the ```text block under "## The reviewer brief" in
# SKILL.md (test_conductor_review_brief.py compares the two, so they cannot drift).
REVIEWER_BRIEF = """\
You are reviewing task <id> of an approved plan. You did not write this code. You MUST NOT
dispatch subagents or edit any file.

Task: <title>; requirement: <requirement text>
Acceptance criteria, each with the command the plan pins as its proof: <each verify step's
text and command>. A pinned command proves its criterion only if what it runs asserts that
behaviour; a test filter that names no existing test proves nothing.
Constraints: <the plan's constraints; the grant's decisions and defaults>
Diff: <output of git --no-replace-objects -C <worktree> -c core.fsmonitor=false -c core.hooksPath=/dev/null diff --no-ext-diff --no-textconv --text --no-color <run_branch>...<sha>, or that exact command for you to run>

Building or running the code to check a claim is fine; leave every tracked file as it is.

Escape hatches: when the diff touches a Rust (.rs) file, search its added lines for
`assume(`, `admit(` and `external_body`. Each one tells a prover to trust a claim without
proof, so a proof of that code proves less than it says. Name each hit as <path>:<line>.
The answer to 1 is no for a diff that adds one, unless the requirement asks for it.

Answer two questions about the diff:
1. Does it satisfy the requirement?
2. Does it do anything the task did not ask for?
Verdict: pass only if the answer to 1 is yes and to 2 is no; otherwise fail.
Report: Verdict: pass | fail, then one line of detail.
"""

# The slots of REVIEWER_BRIEF that `brief reviewer` fills, in the order it fills them.
BRIEF_SLOT_ID = "<id>"
BRIEF_SLOT_TITLE = "<title>"
BRIEF_SLOT_REQUIREMENT = "<requirement text>"
BRIEF_SLOT_STEPS = "<each verify step's\ntext and command>"
BRIEF_SLOT_CONSTRAINTS = "<the plan's constraints; the grant's decisions and defaults>"
BRIEF_SLOT_DIFF = ("<output of git --no-replace-objects -C <worktree> -c core.fsmonitor=false "
                   "-c core.hooksPath=/dev/null diff --no-ext-diff --no-textconv --text "
                   "--no-color <run_branch>...<sha>, or that exact command for you to run>")


def review_diff_argv(worktree, base, head):
    """The hardened, read-only diff command of the reviewer brief, as an argv."""
    return ["git", "--no-replace-objects", "-C", worktree, "-c", "core.fsmonitor=false",
            "-c", "core.hooksPath=/dev/null", "diff", "--no-ext-diff", "--no-textconv",
            "--text", "--no-color", "%s...%s" % (base, head)]


def _brief_text(value):
    """Plan text for the reviewer brief: one inline code span (code()), with every control
    character left after one_line() written as an \\xNN escape. Plans made from intake
    items are untrusted, so no value can start a line of its own or a fake verdict."""
    s = re.sub(r"[\x00-\x1f\x7f-\x9f]", lambda m: "\\x%02x" % ord(m.group()),
               one_line(value))
    return code(s)


def _brief_command(argv):
    """A pinned command as one fenced JSON list: every argument keeps its bounds, and a
    newline inside one stays the two characters \\n."""
    return code(json.dumps(argv))


def _brief_constraints(plan):
    """The plan's constraints and decisions, one fenced item per line, or 'none in the plan'."""
    lines = []
    for c in plan.get("constraints") or []:
        if isinstance(c, dict):
            lines.append("%s %s: %s" % (_brief_text(c.get("id")), _brief_text(c.get("type")),
                                        _brief_text(c.get("text"))))
    for d in plan.get("decisions") or []:
        if isinstance(d, dict):
            src = (" (source: %s)" % _brief_text(d.get("source"))) if d.get("source") else ""
            lines.append("%s: %s -> %s%s" % (_brief_text(d.get("id")),
                                              _brief_text(d.get("question")),
                                              _brief_text(d.get("answer")), src))
    if not lines:
        return "none in the plan"
    return "\n" + "\n".join("- " + ln for ln in lines)


def fill_reviewer_brief(task, worktree, base, head, constraints):
    """REVIEWER_BRIEF with every slot filled from one plan task, in one pass: a value is
    never searched for slots, so plan text that names a slot cannot take its place."""
    steps = task.get("verify") if isinstance(task.get("verify"), list) else []
    shown = []
    for n, step in enumerate(steps, 1):
        step = step if isinstance(step, dict) else {}
        shown.append("\n  %d. %s\n     command: %s"
                     % (n, _brief_text(step.get("text")), _brief_command(step.get("command"))))
    rids = task.get("requirement_ids") or []
    requirement = _brief_text("%s: %s" % (", ".join(str(r) for r in rids),
                                          one_line(task.get("title"))))
    diff = shlex.join(review_diff_argv(worktree, base, head))
    values = {BRIEF_SLOT_ID: _brief_text(task.get("id")),
              BRIEF_SLOT_TITLE: _brief_text(task.get("title")),
              BRIEF_SLOT_REQUIREMENT: requirement,
              BRIEF_SLOT_STEPS: "".join(shown) + "\n",
              BRIEF_SLOT_CONSTRAINTS: constraints,
              BRIEF_SLOT_DIFF: "run this exact command; it only reads:\n" + diff}
    slots = re.compile("|".join(re.escape(k) for k in sorted(values, key=len, reverse=True)))
    text = slots.sub(lambda m: values[m.group(0)], REVIEWER_BRIEF)
    return "".join(ln.rstrip() + "\n" for ln in text.splitlines())


# The verifier brief, as the ```text block under "## The verifier brief" in SKILL.md
# stood when `brief verifier` was added. `brief verifier` fills the slots the plan and
# --head give; the run-time slots (the worktree, the root, the verifier's id) stay for the
# session that dispatches the verifier. A task with `cells` gets VERIFIER_CELLS before
# the Cleanup line; a task with none gets the template unchanged.
VERIFIER_BRIEF = """\
You are verifying task <id> of an approved plan at commit <sha>. You did not write this
code. You MUST NOT edit or commit files, or dispatch subagents. You MUST NOT use test-only
endpoints or internal setters.

Worktree: <absolute worktree path> (its HEAD is <sha>). Verify skill: <worktree>/<skill>.
Export VERIFY_EVIDENCE_DIR=<absolute root>/<evidence_dir> and use an instance name of
your own.
For each feature in <features>: follow the verify skill's Launch and Doctor, drive the
feature's recipe in features/<id>.md, capture the action, the resulting state and its side
effects, and record it with the skill's verify_evidence.py record, --verifier <your id>.
The approved proof for this task is: <predicate>. Drive it yourself through the same
harness even where the recipe does not, capture it as an artifact of the task's first
feature, and record that feature as a fail if the running app does not show it.
Proof tiers: the task needs tier <min_tier> on clauses <clauses> (none: skip this
paragraph). For each clause <feature>:C<n> in <clauses> you MUST run
verify_evidence.py record --tier <tier> --tool <tool> --clauses C<n> --cmd <argv>
once, from the verify skill, with your instance, --feature <feature> and
--verifier <your id>, at <min_tier> or a stronger tier, because the gate sends the task
back as tier-below-required for a clause with no record. Order: proved (tool verus) >
bounded (kani) > property (proptest, hypothesis, fast-check or rapid) > runtime. For
bounded and property, also pass --mutant-patch <diff> --mutant-author verifier.
runtime needs no proof record: the feature's passing evidence.json meets it.
Then run the skill's Cleanup. Evidence stays.

Report: Verdict: pass | fail, then one line per feature: <id> <evidence path> <observed>,
and one line per clause: <feature>:C<n> <tier> <proof path>.
"""
VERIFIER_CLEANUP = "Then run the skill's Cleanup. Evidence stays.\n"
VERIFIER_CELLS = """\
Cells: this task covers the cells below, each a <Name>.<variant> x <surface> cell of the
spec's ontology.<cells>
When you record a feature's evidence (not a --tier record), pass --cell <cell> once for
each of these cells that you drove on that feature, because the gate rejects the task as
cell-unproven for a cell that no passing record of its features lists. If you cannot
drive a cell, record the feature that ought to drive it as a fail, with --observed naming
the cell.
"""


def fill_verifier_brief(task, sha, verification, features=None):
    """VERIFIER_BRIEF filled from one plan task, its plan's verification block and the
    resolved head sha, in one pass (plan text that names a slot cannot take its place).
    `features` fills the features slot (brief_features gives it); None lists only the
    task's declared features. Only "task <id>" is the task's id: the other <id> slots
    name a feature."""
    v = verification if isinstance(verification, dict) else {}
    feats = features if features is not None else (
        task.get("features") if isinstance(task.get("features"), list) else [])
    has_tier = "min_tier" in task or "clauses" in task
    clauses = task.get("clauses") if isinstance(task.get("clauses"), list) else []
    values = {"task <id>": "task " + _brief_text(task.get("id")),
              "<sha>": sha,
              "<skill>": _brief_text(v.get("skill")),
              "<evidence_dir>": _brief_text(v.get("evidence_dir") or DEFAULT_EVIDENCE_DIR),
              "<features>": ", ".join(_brief_text(f) for f in feats) or "none",
              "<predicate>": (_brief_text(task.get("predicate"))
                              if task.get("predicate") else "none in the plan"),
              "<min_tier>": _brief_text(task.get("min_tier")) if has_tier else "none",
              "<clauses>": (", ".join(_brief_text(c) for c in clauses) or "none")
                           if has_tier else "none"}
    slots = re.compile("|".join(re.escape(k) for k in sorted(values, key=len, reverse=True)))
    text = slots.sub(lambda m: values[m.group(0)], VERIFIER_BRIEF)
    if "cells" in task:
        cells = "".join("\n- " + _brief_text(canonical_cell(c)) for c in task["cells"])
        text = text.replace(VERIFIER_CLEANUP,
                            VERIFIER_CELLS.replace("<cells>", cells) + VERIFIER_CLEANUP, 1)
    return "".join(ln.rstrip() + "\n" for ln in text.splitlines())


def _brief_fail(message):
    sys.stderr.write("brief: %s\n" % message)
    return 2


def cmd_brief(args):
    """Print the reviewer brief for one task of a plan envelope, filled from the plan,
    with the diff command against --base. Needs no run, takes no lock and writes no file.
    Exit 2 for an unreadable or invalid plan, a stale plan, an unknown task or a base or
    head ref that git cannot resolve; for `verifier`, also for a feature map that git
    cannot read at the head or a diff it cannot read."""
    root = os.path.abspath(args.root)
    if not os.path.isdir(root):
        return _brief_fail("root %s is not a directory" % root)
    plan_path = os.path.abspath(args.plan)
    if not os.path.isfile(plan_path):
        return _brief_fail("cannot read plan %s" % plan_path)
    rep = CC.check_envelope(plan_path, root=root)
    if rep["violations"]:
        for n, detail in rep["violations"]:
            sys.stderr.write("FAIL: C%d: %s\n" % (n, detail))
        return _brief_fail("invalid plan envelope %s" % plan_path)
    if rep["stale"]:
        return _brief_fail("the plan %s is stale: %s changed since it was written"
                           % (plan_path, ", ".join(rep["stale"])))
    with open(plan_path, "rb") as f:
        doc = json.loads(f.read())
    if doc.get("predicateType") != TASK_PLAN_KIND:
        return _brief_fail("%s is a %s envelope, not task-plan/v1"
                           % (plan_path, doc.get("predicateType")))
    plan = doc["predicate"]["payload"]
    try:
        _, tasks = _plan_tasks(plan)
    except PlanError as e:
        return _brief_fail("invalid plan: %s" % e)
    task = tasks.get(args.task)
    if task is None:
        return _brief_fail("unknown task %s: the plan has %s"
                           % (args.task, ", ".join(sorted(tasks)) or "no tasks"))
    for ref in (args.base, args.head):
        r = None if ref.startswith("-") else subprocess.run(
            ["git", "-C", root, "rev-parse", "--verify", "--quiet", "%s^{commit}" % ref],
            capture_output=True, text=True)
        if r is None or r.returncode != 0:
            return _brief_fail("git cannot resolve %r to a commit in %s" % (ref, root))
    if args.kind == "verifier":
        if not isinstance(plan.get("verification"), dict):
            return _brief_fail("the plan declares no verification block: it has no "
                               "evidence gate, so no verifier is dispatched")
        if "cells" in task:
            why = _cells_problem(task["cells"])
            if why:
                return _brief_fail("task %s cells: %s" % (args.task, why))
        _, r = _git_ok(root, "rev-parse", "--verify", "%s^{commit}" % args.head)
        sha = r.stdout.strip()
        skill = plan["verification"].get("skill")
        if not isinstance(skill, str) or not skill:
            return _brief_fail("the plan's verification block names no skill")
        declared = task.get("features") if isinstance(task.get("features"), list) else []
        feats, err = brief_features(root, skill, args.base, sha, declared)
        if err:
            what = ("cannot read %s/features at --head %r (%s)" % (skill, args.head, sha)
                    if err[0] == "feature-map-unreadable" else
                    "cannot diff --base %r against --head %r: %s"
                    % (args.base, args.head, err[1]))
            return _brief_fail("%s; commit the verify skill's feature map at that ref "
                               "or pass refs that git can read" % what)
        sys.stdout.write(fill_verifier_brief(task, sha, plan["verification"], feats))
        return 0
    sys.stdout.write(fill_reviewer_brief(task, root, args.base, args.head,
                                         _brief_constraints(plan)))
    return 0


def cmd_review(args):
    """Record the reviewer's verdict. A fail sends the task back for repair and re-verify."""
    st = _load_current(args.root)
    if st is None:
        return 2
    if _finished(st):
        return 2
    if _stopped(st):
        return 3
    st, t = _load_task(args, ("reviewing",))
    if st is None:
        return 2
    reason = _wall_clock_stop(st)
    if reason:
        return _record_stop(st, reason)
    reviewer = (getattr(args, "reviewer", None) or "").strip() or None
    if st.verification and not reviewer:
        sys.stderr.write("the evidence gate records who reviews: review %s --reviewer "
                         "<the reviewer's agent id>\n" % args.task)
        return 2
    if reviewer and reviewer == t.get("owner"):
        # Writer != reviewer, by recorded identity (spec 5.1 clause 4).
        sys.stderr.write("task %s: %s wrote this task and cannot review it; dispatch a "
                         "fresh reviewer\n" % (args.task, reviewer))
        st.log("review_refused", task=args.task, reviewer=reviewer, reason="writer")
        return 2
    review = {"verdict": args.verdict, "detail": args.detail, "at": _rfc3339(_now()),
              "verified_head": t.get("verified_head"), "reviewer": reviewer}
    st.set_status(args.task, "reviewing" if args.verdict == "pass" else "verifying",
                  review=review)
    if args.verdict != "pass":
        _count_failure(st, args.task)  # spec section 2.5: the same repair budget
    st.save()
    st.log("review", task=args.task, verdict=args.verdict, detail=args.detail,
           verified_head=t.get("verified_head"), reviewer=reviewer)
    print("REVIEW: %s %s" % (args.task, args.verdict))
    if args.verdict != "pass":
        _send_back(st, args.task)
        return 3
    if st.verification:
        # The runtime verdict comes from a verifier the conductor dispatches next.
        return 0 if _dispatch(st, args.task, "verifier") else 3
    return 0


# ── the evidence gate (spec 5.1) ─────────────────────────────────────────────
def _evidence_root(st):
    return os.path.join(st.root, (st.verification or {}).get("evidence_dir")
                        or DEFAULT_EVIDENCE_DIR)


def _blob(st, sha, path):
    return _blob_at(st.root, sha, path)


def _blob_at(root, sha, path):
    ok, r = _git_ok(root, "cat-file", "blob", "%s:%s" % (sha, path))
    return r.stdout if ok else None


def feature_map_at(st, sha):
    """{feature id: [anchor paths, repo-relative]} for the run's verify skill at sha, or
    None when git cannot list them (see _feature_map)."""
    return _feature_map(st.root, st.verification["skill"], sha)


def _feature_map(root, skill, sha):
    """{feature id: [anchor paths, repo-relative]} for the verify skill's features/ as
    committed at sha, or None when git cannot list them. Read from the commit, never from
    a working tree, so the map judged is the one that head carries."""
    ok, r = _git_ok(root, "ls-tree", "--name-only", "%s:%s/features" % (sha, skill))
    if not ok:
        return None
    app = os.path.dirname(os.path.dirname(os.path.dirname(skill)))
    out = {}
    for name in r.stdout.split():
        if not name.endswith(".md") or name == "README.md":
            continue
        text = _blob_at(root, sha, "%s/features/%s" % (skill, name)) or ""
        fid, anchors = None, []
        for line in text.splitlines():
            if line.startswith("## "):
                break
            m = re.match(r"^- (id|anchors):\s*(.*)$", line.strip())
            if m and m.group(1) == "id":
                fid = m.group(2).strip()
            elif m:
                for a in m.group(2).split(","):
                    a = a.strip().strip("`").split(":")[0].strip().rstrip("/")
                    if a:
                        anchors.append("%s/%s" % (app, a) if app else a)
        if fid == name[:-3]:
            out[fid] = anchors
    return out


def _touched(root, skill, base_ref, sha, declared):
    """(derived feature ids, sorted, unmapped declared ids, (reason, detail) or None): the
    one rule the evidence gate and `brief verifier` share. A feature is derived when the
    diff from the merge base of base_ref and sha to sha touches one of its anchors, read
    from the map at sha AND at that merge base: the head is the writer's, and a writer who
    re-anchors a feature away from the files it changed must not shrink its own proof
    obligation. A map that cannot be read at the merge base counts as empty; a map at sha
    or a diff that cannot be read fails closed."""
    fmap = _feature_map(root, skill, sha)
    if fmap is None:
        return None, None, ("feature-map-unreadable", "cannot read %s/features at %s"
                            % (skill, sha))
    ok, r = _git_ok(root, "merge-base", base_ref, sha)
    base = r.stdout.strip() if ok else None
    if not base:
        return None, None, ("evidence-diff-unreadable", "no merge base of %s and %s"
                            % (base_ref, sha))
    anchors = {f: set(a) for f, a in fmap.items()}
    for f, a in (_feature_map(root, skill, base) or {}).items():
        anchors.setdefault(f, set()).update(a)
    unmapped = [f for f in declared if f not in anchors]
    ok, r = _git_ok(root, "diff", "--no-ext-diff", "--no-renames", "--name-only",
                    base, sha)
    if not ok:
        return None, None, ("evidence-diff-unreadable", "cannot diff %s..%s: %s"
                            % (base[:12], sha[:12], _git_err(r)))
    changed = r.stdout.split()
    derived = {f for f, a in anchors.items()
               if any(c == x or c.startswith(x + "/") for c in changed for x in a)}
    return sorted(derived), unmapped, None


def touched_features(st, t, sha):
    """(sorted feature ids the task has to prove, unmapped declared ids, (reason, detail)
    or None). The task declares `features`; the diff from the merge base of the run branch
    and sha adds every feature whose anchor it touches (the rule is _touched)."""
    declared = list(t.get("features") or [])
    derived, unmapped, err = _touched(st.root, st.verification["skill"], st.run_branch,
                                      sha, declared)
    if err:
        return None, None, err
    return sorted(set(declared) | set(derived)), unmapped, None


def brief_features(root, skill, base_ref, head_sha, declared):
    """(feature ids for the verifier brief, (reason, detail) or None): the declared ones
    first, in the plan's order, then the derived ones the gate adds, sorted, because the
    verifier records the task's proof under the first feature. The set equals the one
    touched_features gives the gate for the same base and head."""
    declared = [f for i, f in enumerate(declared) if f not in declared[:i]]
    derived, _, err = _touched(root, skill, base_ref, head_sha, declared)
    if err:
        return None, err
    return declared + [f for f in derived if f not in declared], None


def _inside(path, base):
    real, rb = os.path.realpath(path), os.path.realpath(base)
    return real == rb or real.startswith(rb + os.sep)


def _load_record(path, base):
    if not _inside(path, base) or not os.path.isfile(path):
        return None
    try:
        with open(path, encoding="utf-8") as f:
            doc = json.load(f)
    except (OSError, ValueError):
        return "malformed"
    return doc if isinstance(doc, dict) else "malformed"


def _check_record(doc, feature, sha, verifier, directory, base):
    """None when an evidence.json proves feature at sha for verifier, else a reason."""
    if not isinstance(doc, dict) or doc.get("schema") != EVIDENCE_SCHEMA \
            or doc.get("kind") != "evidence" or doc.get("feature") != feature:
        return "evidence-malformed"
    if doc.get("sha") != sha:
        return "evidence-sha-mismatch"
    arts = doc.get("artifacts")
    if not isinstance(arts, list) or not arts:
        return "evidence-malformed"
    for a in arts:
        rel = a.get("path") if isinstance(a, dict) else None
        if not isinstance(rel, str) or not rel or os.path.isabs(rel) or ".." in rel.split("/"):
            return "evidence-malformed"
        path = os.path.join(directory, rel)
        if not _inside(path, base) or not os.path.isfile(path):
            return "evidence-artifact-missing"
        if CC.sha256_file(path) != a.get("sha256"):
            return "evidence-artifact-altered"
    # A well-formed failure on this head counts whoever recorded it: the app failed on
    # this commit, and another verifier's pass must not paper over it.
    if doc.get("result") != "pass":
        return "evidence-failed"
    if doc.get("verifier") != verifier:
        return "evidence-verifier-mismatch"
    return None


def evidence_verdict(st, t, sha, verifier, task_id=None):
    """The evidence predicate for a task's verified head. Returns
    {ok, reason, feature, features, paths, doctor}: ok only when the verifier is not the
    task's owner, every touched feature has a map entry, and each touched feature has a
    passing evidence.json recorded by this verifier at exactly sha (directory name and
    `sha` field), with every artifact present and unaltered, from an instance whose
    doctor.json at sha is ok. Check order is fixed, so a probe sees one reason."""
    out = {"ok": False, "reason": None, "feature": None, "features": [], "paths": [],
           "doctor": [], "observed": None}
    if not verifier:
        out["reason"] = "verifier-missing"
        return out
    if verifier == t.get("owner"):
        out["reason"] = "writer-is-verifier"
        return out
    feats, unmapped, err = touched_features(st, t, sha)
    if err:
        out["reason"], out["feature"] = err
        return out
    out["features"] = feats
    if unmapped:
        out["reason"], out["feature"] = "feature-unmapped", unmapped[0]
        return out
    if not feats:
        out["reason"] = "no-features"
        return out
    base = _evidence_root(st)
    recorded = set()  # the cells the accepted records list, in canonical form
    for f in feats:
        dirs = sorted(glob.glob(os.path.join(base, "*", f, "*")))
        here = [d for d in dirs if os.path.basename(d) == sha and os.path.isdir(d)]
        if not here:
            out["reason"] = "evidence-stale-sha" if dirs else "evidence-missing"
            out["feature"] = f
            return out
        # Every record at this head is judged: any failure blocks the head (and carries
        # what its verifier saw, for the executor's repair); otherwise the first passing
        # record by this verifier proves the feature; otherwise the first reason, in
        # instance-name order, is reported.
        verdicts = []
        for d in here:
            doc = _load_record(os.path.join(d, "evidence.json"), base)
            why = "evidence-missing" if doc is None else \
                _check_record(doc, f, sha, verifier, d, base)
            verdicts.append((d, doc, why))
        failed = [(d, doc) for d, doc, why in verdicts if why == "evidence-failed"]
        if failed:
            out["reason"], out["feature"] = "evidence-failed", f
            out["observed"] = str(failed[0][1].get("observed") or "")[:TAIL]
            return out
        chosen, chosen_doc = next(((d, doc) for d, doc, why in verdicts if why is None),
                                  (None, None))
        if chosen is None:
            out["reason"], out["feature"] = verdicts[0][2], f
            return out
        inst = os.path.basename(os.path.dirname(os.path.dirname(chosen)))
        dpath = os.path.join(base, inst, "doctor", sha, "doctor.json")
        doc = _load_record(dpath, base)
        if doc is None:
            out["reason"], out["feature"] = "doctor-missing", f
            return out
        if not isinstance(doc, dict) or doc.get("kind") != "doctor" \
                or doc.get("sha") != sha or doc.get("ok") is not True:
            out["reason"], out["feature"] = "doctor-red", f
            return out
        out["paths"].append(_rel(st, os.path.join(chosen, "evidence.json")))
        if _rel(st, dpath) not in out["doctor"]:
            out["doctor"].append(_rel(st, dpath))
        cells = chosen_doc.get("cells")
        if isinstance(cells, list):  # a missing or non-list `cells` lists no cell
            recorded.update(c for c in map(canonical_cell, cells) if c)
    # Proof tiers, last: only a head that passes every check above is judged for them.
    if task_id is None:
        task_id = next((k for k, v in st.tasks.items() if v is t), None)
    fields, unreadable = _pinned_tier_fields(st, task_id)
    if unreadable:
        out["reason"], out["feature"] = "tier-field-unreadable", unreadable
        return out
    if fields:
        min_tier, clauses = fields
        met, sources = {}, {}
        for clause in clauses:
            met[clause], path = _clause_proof(st, clause, sha, verifier, feats)
            if not _meets(met[clause], min_tier):
                out["reason"], out["feature"] = "tier-below-required", clause
                return out
            if path is not None:
                sources[clause] = _rel(st, path)
        # The tier each clause met, for the run's ASSURANCE report (R5), and the record
        # that gave each proof tier, for finish's re-run on the integration head (R7).
        # Only a tiered task carries the keys, so an untiered verdict is unchanged.
        out["clause_tiers"] = met
        out["clause_records"] = sources
    # Ontology cells, after every other check: each cell the pinned plan gives the task
    # must be listed by the accepted record of one of its touched features. A record's
    # cells are its verifier's claim, as its observed text is.
    cells, unreadable = _pinned_cells(st, task_id)
    if unreadable:
        out["reason"] = "cells-unreadable"
        return out
    for cell in cells or []:
        if cell not in recorded:
            out["reason"], out["feature"] = "cell-unproven", cell
            return out
    out["ok"] = True
    return out


def _pinned_cells(st, task_id):
    """(canonical cells, None) for a celled task, (None, None) for a task with no `cells`
    key, or (None, why) when the value cannot be read.

    Read only from the pinned plan file, never from state.json, as _pinned_tier_fields
    reads the tier fields. init refuses a malformed list (plan_cell_problems), but a plan
    pinned some other way may still carry one, so it is checked again here and a bad one
    fails closed. Never raises."""
    doc, why = _pinned_plan(st)
    if why:
        return None, why
    pred = doc.get("predicate") if isinstance(doc, dict) else None
    plan = pred.get("payload") if isinstance(pred, dict) else doc
    tasks = plan.get("tasks") if isinstance(plan, dict) else None
    task = None
    if isinstance(tasks, list):
        task = next((x for x in tasks if isinstance(x, dict) and x.get("id") == task_id),
                    None)
    if task is None:
        return None, "task %s is not in the pinned plan" % task_id
    if "cells" not in task:
        return None, None
    why = _cells_problem(task["cells"])
    if why:
        return None, why
    return [canonical_cell(c) for c in task["cells"]], None


def _pinned_tier_fields(st, task_id):
    """((min_tier, clauses), None) for a tiered task, (None, None) for a task with
    neither key, or (None, "min_tier" | "clauses") when a value cannot be read.

    Read only from the pinned plan file, never from state.json, as _pinned_verify reads
    the verify commands. init refuses malformed fields (plan_tier_problems), but a plan
    pinned some other way may still carry them, so every value is checked again here
    and a bad one fails closed. Never raises."""
    doc, why = _pinned_plan(st)
    if why:
        return None, "min_tier"
    pred = doc.get("predicate") if isinstance(doc, dict) else None
    plan = pred.get("payload") if isinstance(pred, dict) else doc
    tasks = plan.get("tasks") if isinstance(plan, dict) else None
    task = None
    if isinstance(tasks, list):
        task = next((x for x in tasks if isinstance(x, dict) and x.get("id") == task_id),
                    None)
    if task is None:
        return None, "min_tier"
    if "min_tier" not in task and "clauses" not in task:
        return None, None
    tier = task.get("min_tier")
    if not (isinstance(tier, str) and tier in TIERS):
        return None, "min_tier"
    if "clauses" not in task or _clauses_problem(task["clauses"], task.get("features")):
        return None, "clauses"
    return (tier, list(task["clauses"])), None


def _meets(tier, min_tier):
    """True when tier (one of TIERS, or None for no tier) is at or above min_tier."""
    return tier is not None and TIERS.index(tier) <= TIERS.index(min_tier)


def _clause_tier(st, clause, sha, verifier, accepted):
    """The strongest tier clause (<feature>:C<n>) meets for sha, or None: the strongest
    proof record by verifier that passes the record check and the tier rules, else
    runtime when the feature's evidence.json was accepted (`accepted`). A clause that
    the feature's `## Contract` at sha does not define meets no tier (R6), so no record
    is read for it."""
    return _clause_proof(st, clause, sha, verifier, accepted)[0]


def _copied_artifacts(directory, base):
    """The artifact paths that the directory's evidence.json lists: files a verifier
    copied in with --artifact. An empty set when there is no readable evidence.json."""
    doc = _load_record(os.path.join(directory, "evidence.json"), base)
    arts = doc.get("artifacts") if isinstance(doc, dict) else None
    return {a.get("path") for a in arts if isinstance(a, dict)} \
        if isinstance(arts, list) else set()


def _clause_proof(st, clause, sha, verifier, accepted):
    """(_clause_tier's tier, the path of the proof record that gives it, or None for
    runtime and no tier). finish re-runs that record on the integration head (R7)."""
    feature, cid = clause.split(":", 1)
    if cid not in _defined_clauses(st, feature, sha):
        return None, None
    best, source = None, None
    base = _evidence_root(st)
    name_re = r"proof-(%s)-(.+)-%s\.json" % ("|".join(TIER_TOOLS), re.escape(cid))
    for path in sorted(glob.glob(os.path.join(base, "*", feature, sha,
                                              "proof-*-%s.json" % cid))):
        m = re.fullmatch(name_re, os.path.basename(path))
        if not m or (best is not None and TIERS.index(m.group(1)) >= best):
            continue
        tier, tool = m.group(1), m.group(2)
        if os.path.basename(path) in _copied_artifacts(os.path.dirname(path), base):
            # A file that runtime evidence lists as an artifact the verifier copied in:
            # an older recorder put an --artifact named proof-*.json here, not a proof.
            continue
        doc = _load_record(path, base)
        if not isinstance(doc, dict) or _check_record(
                doc, feature, sha, verifier, os.path.dirname(path), base) is not None:
            continue
        if doc.get("tier") != tier or doc.get("tool") != tool \
                or tool not in TIER_TOOLS[tier] or doc.get("clauses") != [cid]:
            continue
        # The stored argv must run the stored tool (R2): a record whose --tool names a
        # tool the command never ran does not count.
        if not runner_matches(tool, doc.get("argv")):
            continue
        if tier in MUTANT_TIERS:
            status = doc.get("mutant_exit_status")
            if not isinstance(status, int) or isinstance(status, bool) or status == 0:
                continue
            listed = {a.get("path") for a in doc["artifacts"] if isinstance(a, dict)}
            stem = "proof-%s-%s-%s" % (tier, tool, cid)
            if any("%s.%s" % (stem, ext) not in listed for ext in MUTANT_ARTIFACTS):
                continue
        best, source = TIERS.index(tier), path
    if best is not None:
        return TIERS[best], source
    return ("runtime" if feature in accepted else None), None


# A clause bullet of a `## Contract` section: verification-skill-forge's forge.py CLAUSE_RE
# without its text group, matched on the stripped line. test_conductor_tiers checks that
# defined_clauses agrees with forge's parse_contract on shared texts.
CONTRACT_BULLET_RE = re.compile(r"^- (C\d+)\s*\[([^\]]*)\]:")


def defined_clauses(text):
    """The clause ids that the `## Contract` section of a feature file's text defines, in
    file order: each line of the section (after its heading) that, stripped, matches
    CONTRACT_BULLET_RE. An empty list when the text has no section."""
    section = contract_section(text)
    out = []
    for line in (section or "").splitlines()[1:]:
        m = CONTRACT_BULLET_RE.match(line.strip())
        if m:
            out.append(m.group(1))
    return out


def _defined_clauses(st, feature, sha):
    """The clause ids that <verification skill>/features/<feature>.md defines as committed
    at sha. A missing file, or one git cannot read, defines none."""
    text = _blob(st, sha, "%s/features/%s.md" % (st.verification["skill"], feature))
    return [] if text is None else defined_clauses(text)


def _tiered_plan(st):
    """True when the pinned plan is a tiered plan: at least one task carries `min_tier`.
    Read only from the pinned plan, as _pinned_tier_fields reads it. A plan that cannot
    be read is not judged here: evidence_verdict fails closed on it for a tiered task."""
    doc, why = _pinned_plan(st)
    if why:
        return False
    pred = doc.get("predicate") if isinstance(doc, dict) else None
    plan = pred.get("payload") if isinstance(pred, dict) else doc
    tasks = plan.get("tasks") if isinstance(plan, dict) else None
    return isinstance(tasks, list) and any(isinstance(x, dict) and "min_tier" in x
                                           for x in tasks)


def contract_section(text):
    """The `## Contract` section of a feature file, or None when it has none: the same
    definition as verification-skill-forge's forge.py contract_section (feature-map.md).
    It runs from the `## Contract` line up to, not including, the next line that starts
    with `## `, each line right-stripped, joined with a newline."""
    out = None
    for line in text.splitlines():
        line = line.rstrip()
        if out is None:
            if line == "## Contract":
                out = [line]
        elif line.startswith("## "):
            break
        else:
            out.append(line)
    return None if out is None else "\n".join(out)


def _contracts_at(st, sha):
    """{feature id: contract text or None} for each features/<id>.md other than README.md
    in the verify skill as committed at sha, or None when git cannot list the directory.
    A file git lists but cannot read maps to a value no real text equals."""
    skill = st.verification["skill"]
    ok, r = _git_ok(st.root, "ls-tree", "--name-only", "%s:%s/features" % (sha, skill))
    if not ok:
        return None
    out = {}
    for name in r.stdout.split():
        if not name.endswith(".md") or name == "README.md":
            continue
        text = _blob(st, sha, "%s/features/%s" % (skill, name))
        out[name[:-3]] = object() if text is None else contract_section(text)
    return out


def contract_changed(st, sha):
    """The first feature id, in sorted order, whose `## Contract` text differs between the
    run base (git merge-base <run branch> sha) and sha, or None. A feature file on one
    side only counts as changed, whatever it holds, and so does a section on one side
    only. When the head's features or the merge base
    cannot be read, None: evidence_verdict then fails closed with its own reason. A base
    whose features cannot be listed holds no contracts."""
    ok, r = _git_ok(st.root, "merge-base", st.run_branch, sha)
    base = r.stdout.strip() if ok else None
    if not base:
        return None
    head = _contracts_at(st, sha)
    if head is None:
        return None
    before = _contracts_at(st, base) or {}
    for fid in sorted(set(head) | set(before)):
        if (fid in head) != (fid in before) or head.get(fid) != before.get(fid):
            return fid
    return None


# The escape-hatch rule (spec Terms), the conductor's copy. verification-skill-forge's
# forge.py check-proof holds the other copy, and both pass the one shared vector list,
# verification-skill-forge/assets/escape_hatch_vectors.json (test_conductor_escape_hatch).
# On a line that a diff adds to a .rs file: `assume(` or `admit(` not preceded by an
# identifier character or by `::` (so `prop_assume(`, `my_assume(` and `kani::assume(`
# are not escapes, `x.assume(` is), or `external_body` inside `#[verifier ...]` on the
# same line. Comments and strings are not skipped: a token there is still reported.
ESCAPE_CALL_RE = re.compile(r"(?<!\w)(?<!::)(assume|admit)\(")
ESCAPE_ATTR_RE = re.compile(r"#\[verifier\b[^\]]*\bexternal_body\b")
# The diff flags. Like forge's DIFF_FLAGS: renames are off, so every line of a moved .rs
# file counts as added (the scan errs towards a reject); no external diff, no textconv,
# fixed prefixes. Unlike forge, also --text and --no-relative: a .gitattributes that the
# task itself commits (`*.rs -diff` or `binary`) cannot hide its added lines as "Binary
# files differ", and a diff.relative config cannot narrow the diff. GIT_SAFE and
# git_env() come with every call (_escape_git).
ESCAPE_DIFF = ("-c", "core.quotePath=false", "diff", "--no-color", "--no-ext-diff",
               "--no-textconv", "--no-renames", "--text", "--no-relative",
               "--src-prefix=a/", "--dst-prefix=b/")


def escape_hatches(line):
    """[(column, token)] for every escape hatch on one added source line, sorted by
    column. The token is `assume(`, `admit(` or `external_body`; the column is where the
    match starts (for external_body, the `#[verifier` that holds it)."""
    hits = [(m.start(), m.group(1) + "(") for m in ESCAPE_CALL_RE.finditer(line)]
    hits += [(m.start(), "external_body") for m in ESCAPE_ATTR_RE.finditer(line)]
    return sorted(hits)


def _added_lines(diff_text):
    """[(head line number, text)] for every line a unified diff of one file adds."""
    out, cur, in_hunk = [], 0, False
    for line in diff_text.split("\n"):
        if line.startswith("@@"):
            m = re.match(r"^@@ -\d+(?:,\d+)? \+(\d+)(?:,\d+)? @@", line)
            in_hunk, cur = bool(m), int(m.group(1)) if m else 0
        elif not in_hunk:
            continue
        elif line.startswith("+"):
            out.append((cur, line[1:]))
            cur += 1
        elif line.startswith(" "):
            cur += 1
    return out


def _escape_git(root, *args):
    """git with GIT_SAFE and git_env(), as bytes (a path need not be UTF-8), with
    pathspecs read literally. A CompletedProcess, or None when git cannot run."""
    env = git_env()
    for k in ("GIT_GLOB_PATHSPECS", "GIT_NOGLOB_PATHSPECS", "GIT_ICASE_PATHSPECS"):
        env.pop(k, None)
    env["GIT_LITERAL_PATHSPECS"] = "1"
    try:
        return subprocess.run(["git", "-C", root, *GIT_SAFE, *args], capture_output=True,
                              timeout=300, env=env)
    except (OSError, subprocess.SubprocessError):
        return None


def escape_hatch_hits(root, base, head):
    """([(path, head line, token)], None) for every escape hatch that the diff from base
    to head adds to a .rs file: files in git's path order, then line, then column. Or
    (None, why) when git cannot show the diff, so the caller fails closed."""
    def err(r):
        return "git is not runnable" if r is None else \
            r.stderr.decode("utf-8", "replace").strip()
    r = _escape_git(root, *ESCAPE_DIFF, "--name-only", "-z", base, head, "--")
    if r is None or r.returncode != 0:
        return None, "cannot diff %s..%s: %s" % (base[:12], head[:12], err(r))
    names = [n for n in r.stdout.split(b"\0") if n.endswith(b".rs")]
    hits = []
    for name in names:
        path = name.decode("utf-8", "surrogateescape")
        r = _escape_git(root, *ESCAPE_DIFF, "-U0", base, head, "--", name)
        if r is None or r.returncode != 0:
            return None, "cannot diff %s in %s..%s: %s" % (path, base[:12], head[:12],
                                                           err(r))
        for lineno, text in _added_lines(r.stdout.decode("utf-8", "replace")):
            hits += [(path, lineno, tok) for _col, tok in escape_hatches(text)]
    return hits, None


def escape_hatch_check(st, sha):
    """(None, None) when the diff from the run base (git merge-base <run branch> sha) to
    sha adds no escape hatch to a .rs file; ("escape-hatch", "<path>:<line>") for the
    first hit in git's path order; ("evidence-diff-unreadable", why) when the merge base
    or the diff cannot be read."""
    ok, r = _git_ok(st.root, "merge-base", st.run_branch, sha)
    base = r.stdout.strip() if ok else None
    if not base:
        return "evidence-diff-unreadable", "no merge base of %s and %s" % (
            st.run_branch, sha)
    hits, why = escape_hatch_hits(st.root, base, sha)
    if hits is None:
        return "evidence-diff-unreadable", why
    if hits:
        return "escape-hatch", "%s:%d" % hits[0][:2]
    return None, None


def cmd_evidence(args):
    """Judge the task's verified head against the evidence predicate (spec 5.1): the root's
    independent runtime verdict. EVIDENCE: <task> pass <sha> (exit 0), or
    EVIDENCE: <task> reject <reason> [<feature>] (exit 3)."""
    st = _load_current(args.root)
    if st is None:
        return 2
    if _finished(st):
        return 2
    if _stopped(st):
        return 3
    st, t = _load_task(args, ("reviewing",))
    if st is None:
        return 2
    if not st.verification:
        sys.stderr.write("the plan declares no verification block: this run has no "
                         "evidence gate\n")
        return 2
    reason = _wall_clock_stop(st)
    if reason:
        return _record_stop(st, reason)
    pinned = t.get("verified_head")
    review = t.get("review") if isinstance(t.get("review"), dict) else {}
    if not pinned or review.get("verdict") != "pass" or review.get("verified_head") != pinned:
        sys.stderr.write("task %s needs a passing review of its verified commit first\n"
                         % args.task)
        return 2
    if not _gated(st, "local_reversible"):  # clause 5: the grant is live at verdict time
        return 3
    verifier = (args.verifier or "").strip() or None
    # Every task in a tiered plan, before the verdict: a head that changes a contract
    # parks, whatever its records say (an ungated task too, so it cannot merge a contract
    # edit that parks later tiered tasks).
    changed = contract_changed(st, pinned) if _tiered_plan(st) else None
    if changed:
        record = {"verdict": "reject", "reason": "contract-changed", "feature": changed,
                  "observed": None, "verifier": verifier, "verified_head": pinned,
                  "features": [], "paths": [], "doctor": [], "at": _rfc3339(_now())}
        st.log("evidence", task=args.task, ok=False, reason="contract-changed",
               feature=changed, verifier=verifier, verified_head=pinned, features=[],
               paths=[])
        print("EVIDENCE: %s reject contract-changed %s" % (args.task, changed))
        st.set_status(args.task, "reviewing", evidence=record)
        _park(st, args.task, "contract-changed")
        return 3
    # Then, for every task in a tiered plan, the escape-hatch scan (spec Terms): a head
    # whose diff from the run base adds one to a .rs file goes back to its executor as a
    # repair; a diff git cannot show parks (fail closed).
    hatch, where = escape_hatch_check(st, pinned) if _tiered_plan(st) else (None, None)
    if hatch:
        record = {"verdict": "reject", "reason": hatch,
                  "feature": where if hatch == "escape-hatch" else None,
                  "observed": None, "verifier": verifier, "verified_head": pinned,
                  "features": [], "paths": [], "doctor": [], "at": _rfc3339(_now())}
        st.log("evidence", task=args.task, ok=False, reason=hatch, feature=record["feature"],
               verifier=verifier, verified_head=pinned, features=[], paths=[])
        if hatch == "escape-hatch":
            print("EVIDENCE: %s reject escape-hatch %s" % (args.task, where))
            sys.stderr.write("task %s adds a Rust escape hatch at %s (assume(, admit( or "
                             "#[verifier::external_body]): remove it and commit again\n"
                             % (args.task, where))
            st.set_status(args.task, "verifying", review=None, evidence=record)
            _count_failure(st, args.task)
            st.save()
            _send_back(st, args.task)
            return 3
        print("EVIDENCE: %s reject evidence-diff-unreadable" % args.task)
        sys.stderr.write("task %s: %s; the escape-hatch scan cannot run, so the task "
                         "parks: repair the repository and resume\n" % (args.task, where))
        st.set_status(args.task, "reviewing", evidence=record)
        _park(st, args.task, "evidence-diff-unreadable")
        return 3
    v = evidence_verdict(st, t, pinned, verifier, args.task)
    record = {"verdict": "pass" if v["ok"] else "reject", "reason": v["reason"],
              "feature": v["feature"], "observed": v["observed"], "verifier": verifier,
              "verified_head": pinned,
              "features": v["features"], "paths": v["paths"], "doctor": v["doctor"],
              "at": _rfc3339(_now())}
    if v["ok"] and "clause_tiers" in v:
        record["clause_tiers"] = v["clause_tiers"]
        record["clause_records"] = v["clause_records"]
    st.log("evidence", task=args.task, ok=v["ok"], reason=v["reason"], feature=v["feature"],
           verifier=verifier, verified_head=pinned, features=v["features"], paths=v["paths"])
    if v["ok"]:
        st.set_status(args.task, "reviewing", evidence=record)
        st.save()
        print("EVIDENCE: %s pass %s" % (args.task, pinned))
        return 0
    print("EVIDENCE: %s reject %s%s" % (args.task, v["reason"],
                                        " " + v["feature"] if v["feature"] else ""))
    if v["reason"] == "cell-unproven":
        sys.stderr.write("task %s covers cell %s, but no accepted record of its features "
                         "%s lists it: a new verifier must drive the cell and record it "
                         "with --cell %s, or record a fail with --observed naming it\n"
                         % (args.task, json.dumps(v["feature"]),
                            ", ".join(v["features"]), json.dumps(v["feature"])))
    elif v["reason"] == "cells-unreadable":
        sys.stderr.write("task %s: its cells cannot be read from the pinned plan, so the "
                         "gate cannot tell which cells to check; the task parks: fix the "
                         "plan and start a new run\n" % args.task)
    if v["reason"] in EVIDENCE_PARK:
        # Not the verifier's to fix: the feature map needs verification-skill-forge's
        # maintain mode (or the plan a feature id), or git cannot show the diff, before
        # this task can be proven. Fail closed.
        st.set_status(args.task, "reviewing", evidence=record)
        _park(st, args.task, "feature-unmapped" if v["reason"] in (
            "feature-unmapped", "no-features") else v["reason"])
        return 3
    if v["reason"] in EVIDENCE_REPAIR:
        # The app did the wrong thing on this head, or a clause has no record at its
        # min_tier: a repair, like a failing verify.
        st.set_status(args.task, "verifying", review=None, evidence=record)
        _count_failure(st, args.task)
        st.save()
        _send_back(st, args.task)
        return 3
    # A verifier-side reject (EVIDENCE_REDO): another verifier records again. Redos are
    # bounded per task by max_repairs_per_task, so one misbehaving verifier cannot drain
    # the shared dispatch budget that other tasks need.
    redos = int(t.get("verifier_redos") or 0) + 1
    st.set_status(args.task, "reviewing", evidence=record, verifier_redos=redos)
    st.save()
    if redos > st.max_repairs():
        _park(st, args.task, "evidence_redo_exhausted")
        return 3
    _dispatch(st, args.task, "verifier", redo=True)
    return 3


def cmd_trail(args):
    """Print the decision trail (spec 5.3), one TRAIL: <json> line per unit, and write it
    to --out when given (a file the human may commit; the conductor never commits it)."""
    st = _load_current(args.root)
    if st is None:
        return 2
    doc = trail(st)
    for unit in doc["units"]:
        print("TRAIL: %s" % json.dumps(unit, sort_keys=True))
    if args.out:
        path = os.path.abspath(args.out)
        with open(path, "w", encoding="utf-8") as f:
            json.dump(doc, f, indent=2, sort_keys=True)
            f.write("\n")
        print("TRAIL_FILE: %s" % path)
    return 0


def trail(st):
    """Per unit: dispatch time, owner, worktree, verified sha, reviewer, verdict agent,
    evidence paths and merge outcome. Walkable next to resume's NEXT: lines."""
    units = []
    for tid in st.order:
        t = st.tasks[tid]
        review = t.get("review") if isinstance(t.get("review"), dict) else {}
        ev = t.get("evidence") if isinstance(t.get("evidence"), dict) else {}
        units.append({"task": tid, "status": t["status"], "owner": t.get("owner"),
                      "dispatched_at": t.get("dispatched_at"), "worktree": t.get("worktree"),
                      "verified_head": t.get("verified_head"),
                      "reviewer": review.get("reviewer"),
                      "verdict_agent": ev.get("verifier"),
                      "evidence": {"verdict": ev.get("verdict"), "reason": ev.get("reason"),
                                   "paths": ev.get("paths") or [],
                                   "doctor": ev.get("doctor") or []} if ev else None,
                      "merge": ({"outcome": "merged", "commit": t.get("merge_commit")}
                                if t.get("merge_commit") else
                                {"outcome": "parked", "reason": t.get("park_reason")}
                                if t["status"] == "parked" else
                                {"outcome": t["status"]}),
                      "serial_after": list(t.get("serial_after") or [])})
    return {"run_id": st.run_id, "evidence_gate": bool(st.verification),
            "verification": st.verification, "partition": st.partition, "units": units}


def cmd_merge(args):
    """Merge the task branch into the run branch (--no-ff), then drop the worktree."""
    st = _load_current(args.root)
    if st is None:
        return 2
    if _finished(st):
        return 2
    if _stopped(st):
        return 3
    st, t = _load_task(args, ("reviewing",))
    if st is None:
        return 2
    reason = _wall_clock_stop(st)
    if reason:
        return _record_stop(st, reason)
    runs = t.get("verify_runs") or []
    if not runs or not all(r.get("ok") for r in runs):
        sys.stderr.write("task %s has no passing verify\n" % args.task)
        return 2
    if (t.get("review") or {}).get("verdict") != "pass":
        sys.stderr.write("task %s has no passing review\n" % args.task)
        return 2
    pinned = t.get("verified_head")
    if not pinned or (t.get("review") or {}).get("verified_head") != pinned:
        sys.stderr.write("task %s: the review does not cover the verified commit\n" % args.task)
        return 2
    ev = t.get("evidence") if isinstance(t.get("evidence"), dict) else {}
    if st.verification and (ev.get("verdict") != "pass" or ev.get("verified_head") != pinned):
        # Green is not safe: under the gate nothing merges before an independent verdict
        # on this exact head.
        sys.stderr.write("task %s has no passing evidence verdict for %s; run evidence\n"
                         % (args.task, pinned))
        return 2
    here = CC.current_branch(st.root)
    if here != st.run_branch:
        sys.stderr.write("%s is on %s, not the run branch %s\n" % (st.root, here, st.run_branch))
        return 2
    ok, r = _git_ok(st.root, "rev-parse", "-q", "--verify", "refs/heads/%s^{commit}" % t["branch"])
    tip = r.stdout.strip() if ok else None
    if tip != pinned:
        # Something was committed (or the branch moved) after the proof: prove it again.
        st.set_status(args.task, "verifying", review=None, evidence=None)
        st.save()
        st.log("merge", task=args.task, ok=False, reason="branch moved after verify",
               verified_head=pinned, branch_head=tip)
        sys.stderr.write("task %s: %s is at %s, but %s was verified; verify again\n"
                         % (args.task, t["branch"], tip, pinned))
        return 2
    ok, r = _git_ok(st.root, "rev-parse", "--verify", "HEAD^{commit}")
    if not ok:
        sys.stderr.write("cannot read the run branch head: %s\n" % _git_err(r))
        return 2
    before = r.stdout.strip()
    pending, _ = _git_ok(st.root, "rev-parse", "-q", "--verify", "MERGE_HEAD")
    if pending:
        # Not ours to abort: a human or a crash left it, and it has no stop record.
        sys.stderr.write("a merge is already in progress in %s; finish or abort it by hand, "
                         "then run merge again\n" % st.root)
        return 2
    ok, r = _git_ok(st.root, "status", "--porcelain", "--untracked-files=no")
    if not ok or r.stdout.strip():
        sys.stderr.write("the run branch in %s has uncommitted changes: %s\n"
                         % (st.root, _git_err(r) if not ok else r.stdout.strip()))
        return 2
    if not _gated(st, "local_reversible"):
        return 3
    if st.verification:
        # The records are re-read now: one removed or altered since the verdict blocks.
        again = evidence_verdict(st, t, pinned, ev.get("verifier"), args.task)
        if not again["ok"]:
            st.set_status(args.task, "reviewing", evidence=dict(
                ev, verdict="reject", reason=again["reason"], feature=again["feature"],
                at=_rfc3339(_now())))
            st.save()
            st.log("merge", task=args.task, ok=False, reason="evidence changed since the "
                   "verdict", evidence=again["reason"], feature=again["feature"])
            sys.stderr.write("task %s: the evidence no longer holds (%s %s); record it "
                             "again and run evidence\n" % (args.task, again["reason"],
                                                           again["feature"] or ""))
            return 2
    recovered = _existing_merge(st, before, pinned)
    if recovered:
        # A crash between the root's fast-forward and st.save() left this task's merge in
        # the run branch: record it rather than merging again (or parking no-commits).
        return _merged(st, args.task, t, recovered, pinned, recovered=True)
    # The merge itself runs in an isolated clone (no shared config, attributes, merge
    # drivers or grafts), and the root only fast-forwards to its result.
    clone, why = _isolated_clone(st, MERGE_DIR, "%s-%s" % (args.task, pinned[:12]),
                                 "--no-checkout", "-b", st.run_branch)
    if clone is None:
        sys.stderr.write("cannot clone the run branch for the merge: %s\n" % why)
        return 2
    try:
        rc, sha = _merge_in_clone(st, args.task, clone, before, pinned)
        if rc is not None:
            return rc
        # Bring the clone's merge into the root: fetch it, then fast-forward only.
        ok, r = _git_ok(st.root, "fetch", "-q", "--no-tags", clone, sha,
                        env=dict(git_env(), GIT_ALLOW_PROTOCOL=FETCH_PROTOCOLS))
        ok2, h = _git_ok(st.root, "rev-parse", "--verify", "HEAD^{commit}")
        if not (ok and ok2) or h.stdout.strip() != before:
            sys.stderr.write("task %s: the run branch moved during the merge, or the fetch "
                             "failed: %s\n" % (args.task, _git_err(r) if not ok else
                                                (h.stdout.strip() if ok2 else _git_err(h))))
            st.log("merge", task=args.task, ok=False, reason="run branch moved or fetch "
                   "failed", before=before, merge=sha)
            return _park_and_stop(st, args.task, "merge-inconsistent")
        ok, r = _git_ok(st.root, "merge", "-q", "--ff-only", sha)
        ok2, h = _git_ok(st.root, "rev-parse", "--verify", "HEAD^{commit}")
        if not (ok and ok2) or h.stdout.strip() != sha:
            if ok2 and h.stdout.strip() == before:
                # git refused and nothing moved (an untracked file in the way, say): the
                # task stays reviewing, and merge can simply run again once it is cleared.
                sys.stderr.write("task %s: the run branch did not fast-forward to %s; it is "
                                 "unchanged, so fix the cause and run merge again: %s\n"
                                 % (args.task, sha, _git_err(r)))
                st.log("merge", task=args.task, ok=False, reason="fast-forward refused",
                       before=before, merge=sha, detail=_git_err(r)[-TAIL:])
                return 2
            sys.stderr.write("task %s: the run branch did not fast-forward to %s: %s\n"
                             % (args.task, sha, _git_err(r)))
            st.log("merge", task=args.task, ok=False, reason="fast-forward failed",
                   before=before, merge=sha)
            return _park_and_stop(st, args.task, "merge-inconsistent")
    finally:
        _remove_clone(st, clone)
    return _merged(st, args.task, t, sha, pinned)


def _merged(st, task, t, sha, pinned, recovered=False):
    """Record task as proven by merge commit sha, log it, drop its worktree and branch."""
    st.set_status(task, "proven", merge_commit=sha)
    st.save()
    extra = {"recovered": True} if recovered else {}
    st.log("merge", task=task, ok=True, commit=sha, branch=t["branch"],
           verified_head=pinned, **extra)
    cleaned, r = _git_ok(st.root, "worktree", "remove", "--force", t["worktree"])
    if cleaned:
        cleaned, r = _git_ok(st.root, "branch", "-D", t["branch"])
    if not cleaned:
        sys.stderr.write("merged, but cleanup failed: %s\n" % _git_err(r))
    print("MERGE: %s %s" % (task, sha))
    return 0


def _existing_merge(st, head, pinned):
    """The merge commit on the run branch's first-parent line (from head) whose second
    parent is pinned, or None. It exists only when an earlier merge of this task reached
    the root and the conductor crashed before recording it. A task with no commits of its
    own has pinned on the first-parent line itself, never as a second parent."""
    ok, r = _git_ok(st.root, "rev-list", "--first-parent", "--merges", "--parents", head)
    if not ok:
        return None
    for line in r.stdout.splitlines():
        shas = line.split()
        if len(shas) == 3 and shas[2] == pinned:
            return shas[0]
    return None


def _merge_identity(root):
    """Author and committer env for the conductor's merge commit: the root's effective
    user.name/user.email when set, else factory-conductor."""
    ok, n = _git_ok(root, "config", "user.name")
    ok2, e = _git_ok(root, "config", "user.email")
    name = n.stdout.strip() if ok and n.stdout.strip() else "factory-conductor"
    email = e.stdout.strip() if ok2 and e.stdout.strip() else "factory-conductor@localhost"
    return {"GIT_AUTHOR_NAME": name, "GIT_AUTHOR_EMAIL": email,
            "GIT_COMMITTER_NAME": name, "GIT_COMMITTER_EMAIL": email}


def _merge_in_clone(st, task, clone, before, pinned):
    """Merge pinned into before inside the isolated merge clone.

    (None, merge sha) on success; (exit code, None) when the merge must not reach the
    root: 2 for no committed work or a git refusal, 3 for a conflict (parked) or a
    result that is not a two-parent merge of before and pinned (parked, stopped)."""
    env = isolated_env()
    ok, r = _git_ok(clone, "checkout", "-q", "--detach", before, env=env)
    if ok:
        ok, r = _git_ok(clone, "fetch", "-q", "--no-tags", st.root, pinned, env=env)
    if ok:
        ok, r = _git_ok(clone, "rev-parse", "-q", "--verify", "%s^{commit}" % pinned, env=env)
        ok = ok and r.stdout.strip() == pinned
    if not ok:
        sys.stderr.write("cannot prepare the merge clone: %s\n" % _git_err(r))
        return 2, None
    ok, r = _git_ok(clone, "rev-list", "--count", "HEAD..%s" % pinned, env=env)
    if not ok or not r.stdout.strip().isdigit():
        sys.stderr.write("cannot count the task's commits: %s\n" % _git_err(r))
        return 2, None
    if int(r.stdout.strip()) == 0:
        # Nothing to merge will never change by retrying: park it so the run goes on
        # (an exit 2 left the task reviewing and the run with no way to end).
        sys.stderr.write("task %s: no committed work to merge\n" % task)
        st.log("merge", task=task, ok=False, reason="no commits", verified_head=pinned)
        _park(st, task, "no-commits")
        return 3, None
    # Merge the pinned sha, never the branch name: exactly the commit that was proven.
    ok, r = _git_ok(clone, "merge", "--no-ff", "--no-edit", "-m", MERGE_MESSAGE % task,
                    pinned, env=isolated_env(**_merge_identity(st.root)))
    if not ok:
        detail = _git_err(r)
        started, _ = _git_ok(clone, "rev-parse", "-q", "--verify", "MERGE_HEAD", env=env)
        if not started:  # git refused before merging: not a conflict
            sys.stderr.write("git merge did not start: %s\n" % detail)
            return 2, None
        # The conflict stays in the clone, which is removed: the root is untouched.
        st.log("merge", task=task, ok=False, detail=detail[-TAIL:])
        _park(st, task, "merge-conflict")
        return 3, None
    ok, r = _git_ok(clone, "rev-list", "--parents", "-n", "1", "HEAD", env=env)
    line = r.stdout.split() if ok else []
    if len(line) != 3 or line[1] != before or line[2] != pinned:
        sys.stderr.write("task %s: the merge is not a two-parent merge of %s into %s: %s\n"
                         % (task, pinned, before, " ".join(line) or _git_err(r)))
        st.log("merge", task=task, ok=False, reason="not a two-parent merge", head=line)
        return _park_and_stop(st, task, "merge-inconsistent"), None
    return None, line[0]


def cmd_park(args):
    """Park a task with a reason. Its dependents become blocked; the run goes on."""
    st, t = _load_task(args, STATUSES)
    if st is None:
        return 2
    if _finished(st):
        return 2
    if t["status"] == "proven":
        sys.stderr.write("task %s is proven and merged; it cannot be parked\n" % args.task)
        return 2
    if not args.reason.strip():
        sys.stderr.write("--reason must not be empty\n")
        return 2
    _park(st, args.task, args.reason)
    return 0


def _reject_constant(name):
    raise ValueError("%s is not a number usage accepts" % name)


# A sane ceiling for one figure and for the run's total (review fix L1): far above any
# real run, low enough that a sum stays finite, so the envelope never holds Infinity.
MAX_TOKENS_FIGURE = 10 ** 12
MAX_USD_FIGURE = 1e9


def _usage_figures(tokens, usd):
    """None when tokens is an integer in [0, 1e12] and usd is None or a finite number in
    [0, 1e9]; else why not. A bool is not a number here."""
    if isinstance(tokens, bool) or not isinstance(tokens, int) or tokens < 0:
        return "tokens must be an integer >= 0, got %r" % (tokens,)
    if tokens > MAX_TOKENS_FIGURE:
        return "tokens above the ceiling %d, got %r" % (MAX_TOKENS_FIGURE, tokens)
    if usd is not None and (isinstance(usd, bool) or not isinstance(usd, (int, float))
                            or not math.isfinite(usd) or usd < 0):
        return "usd must be a finite number >= 0, got %r" % (usd,)
    if usd is not None and usd > MAX_USD_FIGURE:
        return "usd above the ceiling %g, got %r" % (MAX_USD_FIGURE, usd)
    return None


def _pick_dispatch(st, task, dispatch):
    """(ledger entry, None) for the dispatch a usage entry of `task` meters, or (None,
    why). With `dispatch`, exactly that one: it is the task's, unmetered, and finished
    (or the run is stopped). Without, the latest finished unmetered dispatch of the task;
    on a run stopped for good (any stop but grant_ask or budget_unmetered), then the
    latest unfinished one (in-flight work that will never report an outcome still spent
    tokens)."""
    metered = {e.get("dispatch") for e in st.usage}
    ledger = dispatch_ledger(st)
    reason = (st.stopped.get("reason") if isinstance(st.stopped, dict)
              else st.stopped) if st.stopped else None
    # Only a stop no human lifts: under grant_ask the in-flight work goes on once the grant
    # is renewed, and its own report must still be recordable then.
    stopped = reason is not None and reason not in ("grant_ask", "budget_unmetered")
    if dispatch is not None:
        if isinstance(dispatch, bool) or not isinstance(dispatch, int):
            return None, "dispatch must be a dispatch id (an integer), got %r" % (dispatch,)
        d = next((x for x in ledger if x["n"] == dispatch), None)
        if d is None:
            return None, "no dispatch %d in this run" % dispatch
        if d["task"] != task:
            return None, "dispatch %d is task %s's, not %s's" % (dispatch, d["task"], task)
        if dispatch in metered:
            return None, "dispatch %d already has a usage entry" % dispatch
        if not d["finished"] and not stopped:
            return None, ("dispatch %d is in flight (a dispatch is finished once its "
                          "verify, review, evidence or park is recorded)" % dispatch)
        return d, None
    mine = [x for x in ledger if x["task"] == task and x["n"] not in metered]
    open_ = [x for x in mine if x["finished"]] or (mine if stopped else [])
    if not open_:
        return None, ("task %s has no finished dispatch without usage (a dispatch is "
                      "finished once its verify, review, evidence or park is recorded)"
                      % task)
    return max(open_, key=lambda x: x["n"]), None


def record_usage(st, task, tokens, usd, source, trust, dispatch=None, by=None):
    """Meter one dispatch of `task` (see _pick_dispatch). trust `unknown` is a human's
    attestation that the figures cannot be known: no tokens or usd, and `by` names the
    human. Returns (entry, None), or (None, why) with nothing written."""
    if not isinstance(task, str) or task not in st.tasks:
        return None, "unknown task %r" % (task,)
    if trust == "unknown":
        if tokens is not None or usd is not None:
            return None, "an unknown entry carries no tokens or usd"
        if not isinstance(by, str) or not by.strip():
            return None, "an unknown entry names the human who attests it (--by)"
    else:
        why = _usage_figures(tokens, usd)
        if why:
            return None, why
        if usd is None and "usd" in _enforced(st):
            return None, "usd is enforced: give the dispatch's usd figure too"
    if source is not None and not isinstance(source, str):
        return None, "source must be text"
    d, why = _pick_dispatch(st, task, dispatch)
    if why:
        return None, why
    if trust != "unknown":
        total = usage_summary(st)
        if total["tokens"] + tokens > MAX_TOKENS_FIGURE:
            return None, "the run's token total would pass the ceiling %d" % MAX_TOKENS_FIGURE
        new_usd = (total["usd"] or 0) + (usd or 0)
        if not math.isfinite(new_usd) or new_usd > MAX_USD_FIGURE:
            return None, "the run's usd total would pass the ceiling %g" % MAX_USD_FIGURE
    entry = {"task": task, "dispatch": d["n"], "kind": d["kind"], "tokens": tokens,
             "usd": usd, "source": one_line(source) if source else None, "trust": trust}
    if trust == "unknown":
        entry["by"] = one_line(by.strip())
    st.usage.append(dict(entry, at=_rfc3339(_now())))
    st.save()
    st.log("usage", **entry)
    return entry, None


def _usage_out(entry):
    if entry["trust"] == "unknown":
        return "USAGE: %s dispatch=%d unknown by=%s" % (entry["task"], entry["dispatch"],
                                                       entry["by"])
    return ("USAGE: %s dispatch=%d tokens=%d usd=%s trust=%s"
            % (entry["task"], entry["dispatch"], entry["tokens"], _num(entry["usd"]),
               entry["trust"]))


def _usd_arg(text):
    try:
        value = float(text)
    except ValueError:
        raise argparse.ArgumentTypeError("not a number: %r" % text) from None
    if not math.isfinite(value) or value < 0 or value > MAX_USD_FIGURE:
        raise argparse.ArgumentTypeError("usd must be a finite number in [0, %g], got %r"
                                         % (MAX_USD_FIGURE, text))
    return value


def _tokens_arg(text):
    try:
        value = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError("not an integer: %r" % text) from None
    if value < 0 or value > MAX_TOKENS_FIGURE:
        raise argparse.ArgumentTypeError("tokens must be in [0, %d], got %r"
                                         % (MAX_TOKENS_FIGURE, text))
    return value


def _dispatch_arg(text):
    try:
        value = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError("not a dispatch id: %r" % text) from None
    if value < 1:
        raise argparse.ArgumentTypeError("a dispatch id is >= 1, got %r" % text)
    return value


def cmd_usage(args):
    """Record the usage of a finished dispatch: `usage <task> [--dispatch N] --tokens N
    [--usd X] [--source TEXT]` (trust claimed; without --dispatch, the task's latest
    finished unmetered dispatch), `usage <task> --unknown [--dispatch N] --by NAME` (a
    human attests the figures cannot be known: trust unknown, no figures), or `usage
    --file F`, one JSON object per line ({task, dispatch, tokens, usd, source}, trust low;
    dispatch is required, so a re-applied file never meters the wrong dispatch). Prints
    USAGE: per entry and PROBLEM: line <n>: <why> per bad record (the others still
    apply). Works on a stopped run (that is how a budget_unmetered stop is cleared), not
    on a finished one. Exit 0; 2 on a refused single entry or bad arguments; 3 when the
    file had a problem record."""
    st = _load_current(args.root)
    if st is None:
        return 2
    if _finished(st):
        return 2
    if args.file is not None:
        if args.task or args.tokens is not None or args.usd is not None \
                or args.dispatch is not None or args.unknown or args.by is not None:
            sys.stderr.write("usage --file takes no task, --dispatch, --tokens, --usd, "
                             "--unknown or --by\n")
            return 2
        try:
            with open(args.file, encoding="utf-8") as f:
                lines = f.read().splitlines()
        except (OSError, UnicodeDecodeError) as e:
            sys.stderr.write("cannot read %s: %s\n" % (args.file, e))
            return 2
        problems = 0
        for n, line in enumerate(lines, 1):
            if not line.strip():
                continue
            try:
                rec = json.loads(line, parse_constant=_reject_constant)
            except ValueError as e:
                rec, why = None, "not JSON: %s" % e
            else:
                why = None if isinstance(rec, dict) else "not a JSON object"
            if why is None and "dispatch" not in rec:
                why = "dispatch is required: the dispatch id `status` prints"
            if why is None:
                _, why = record_usage(st, rec.get("task"), rec.get("tokens"),
                                      rec.get("usd"), rec.get("source"), "low",
                                      dispatch=rec.get("dispatch"))
            if why:
                problems += 1
                print("PROBLEM: line %d: %s" % (n, one_line(why)))
                continue
            print(_usage_out(st.usage[-1]))
        return 3 if problems else 0
    if args.unknown:
        if not args.task or args.tokens is not None or args.usd is not None \
                or not (args.by or "").strip():
            sys.stderr.write("give usage <task> --unknown [--dispatch N] --by NAME (no "
                             "--tokens or --usd)\n")
            return 2
        entry, why = record_usage(st, args.task, None, None, args.source, "unknown",
                                  dispatch=args.dispatch, by=args.by)
    elif not args.task or args.tokens is None or args.by is not None:
        sys.stderr.write("give usage <task> [--dispatch N] --tokens N [--usd X], usage "
                         "<task> --unknown --by NAME, or usage --file F\n")
        return 2
    else:
        entry, why = record_usage(st, args.task, args.tokens, args.usd, args.source,
                                  "claimed", dispatch=args.dispatch)
    if why:
        sys.stderr.write("usage refused: %s\n" % why)
        return 2
    print(_usage_out(entry))
    return 0


def cmd_decision(args):
    """Park a task that needs a human decision the grant does not cover. The question is
    recorded; the task's dependents become blocked and the run goes on (exit 0)."""
    st, t = _load_task(args, STATUSES)
    if st is None:
        return 2
    if _finished(st):
        return 2
    if t["status"] == "proven":
        sys.stderr.write("task %s is proven and merged; it cannot be parked\n" % args.task)
        return 2
    if not args.question.strip():
        sys.stderr.write("--question must not be empty\n")
        return 2
    st.log("decision", task=args.task, question=args.question)
    _park(st, args.task, "new_human_decision", question=args.question)
    return 0


# ── finish: the run-result/v1 envelope, then push and PR ─────────────────────
def _rel(st, path):
    """path relative to the run's root, with forward slashes."""
    return os.path.relpath(os.path.realpath(path), os.path.realpath(st.root)).replace(os.sep, "/")


def _grant_rel(st):
    return ".skill-contract/envelopes/%s.json" % st.grant_id


def _plan_payload(doc):
    pred = doc.get("predicate") if isinstance(doc, dict) else None
    plan = pred.get("payload") if isinstance(pred, dict) else None
    return plan if isinstance(plan, dict) else {}


def _plan_tasks_by_id(plan):
    """{task id: the plan's task object}, as the plan wrote them."""
    return {t["id"]: t for t in plan.get("tasks") or []
            if isinstance(t, dict) and isinstance(t.get("id"), str)}


def _plan_steps(plan):
    """{task id: verify list} from a plan payload, as the plan wrote them."""
    return {tid: (t.get("verify") if isinstance(t.get("verify"), list) else [])
            for tid, t in _plan_tasks_by_id(plan).items()}


def missing_commands(plan):
    """["task <id> has no verify step" | "task <id> verify step <n> has no command"] for
    every task with no verify step, and every verify step whose command is null or empty
    (n counts from 1). Such a task could never be proven, so init refuses the plan."""
    out = []
    for tid, t in _plan_tasks_by_id(plan).items():
        steps = t.get("verify")
        if not isinstance(steps, list) or not steps:
            out.append("task %s has no verify step" % tid)
            continue
        for n, step in enumerate(steps, 1):
            cmd = step.get("command") if isinstance(step, dict) else None
            if cmd is None or cmd == []:
                out.append("task %s verify step %d has no command" % (tid, n))
    return out


def plan_field_problems(plan):
    """(warn lines, fail lines) for the plan's fields (R6). Each top-level or task field
    path not in KNOWN_PLAN_FIELDS gives one WARN line (one per distinct path, not per
    task), unless the plan's `critical` list names it. Each distinct `critical` entry not
    in KNOWN_PLAN_FIELDS gives one FAIL line, whether or not the plan carries a field at
    that path. A `critical` that is not a list of strings gives one FAIL line. A plan with
    no `critical` key and only known fields gives ([], [])."""
    if not isinstance(plan, dict):
        return [], []
    paths = set(plan)
    tasks = plan.get("tasks")
    for t in tasks if isinstance(tasks, list) else []:
        if isinstance(t, dict):
            paths.update("tasks[].%s" % k for k in t)
    unknown = sorted(p for p in paths if p not in KNOWN_PLAN_FIELDS)
    fails = []
    critical = plan.get("critical", [])
    if not isinstance(critical, list) or not all(isinstance(c, str) for c in critical):
        fails.append("plan field critical must be a list of field paths (strings) such as "
                     "[\"verification\", \"tasks[].cells\"], got %s; fix the plan or "
                     "rewrite it with spec_to_tasks.py --envelope"
                     % json.dumps(critical, sort_keys=True))
        critical = []
    # A critical path this conductor does not know refuses even when no field in the
    # plan sits at it (a nested path such as verification.mode, which the two-level scan
    # cannot see): the planner lists only gate fields the plan uses, so a valid plan
    # never names one, and a gate this conductor cannot enforce never only warns.
    for p in sorted(set(c for c in critical if c not in KNOWN_PLAN_FIELDS)):
        fails.append("plan field %s is critical and unknown to factory-conductor %s; %s"
                     % (p, CONDUCTOR_VERSION, PLAN_FIELDS_HINT))
    warns = ["plan field %s is unknown to factory-conductor %s; %s"
             % (p, CONDUCTOR_VERSION, PLAN_FIELDS_HINT) for p in unknown if p not in critical]
    return warns, fails


def plan_tier_problems(plan):
    """["task <id> <field>: <why>"] for every task whose proof-tier fields are malformed:
    a `min_tier` that is not exactly one of TIERS, a `clauses` that is not a non-empty
    list of distinct <feature>:C<n> refs whose feature the task names in `features`
    (null is malformed for both), one key without the other, or either key in a plan
    with no `verification` block. A task with neither key yields nothing. Reads only
    the plan: no feature file."""
    out = []
    gated = plan.get("verification") is not None
    for tid, t in _plan_tasks_by_id(plan).items():
        present = [k for k in ("min_tier", "clauses") if k in t]
        if not present:
            continue
        if not gated:
            for k in present:
                out.append("task %s %s: the plan declares no verification block, so no "
                           "check reads tier fields; add one or remove the field" % (tid, k))
            continue
        if len(present) == 1:
            missing = "clauses" if present[0] == "min_tier" else "min_tier"
            out.append("task %s %s: missing; %s needs %s beside it (add it or remove %s)"
                       % (tid, missing, present[0], missing, present[0]))
        if "min_tier" in t and not (isinstance(t["min_tier"], str)
                                    and t["min_tier"] in TIERS):
            out.append("task %s min_tier: %s is not one of %s"
                       % (tid, json.dumps(t["min_tier"]), ", ".join(TIERS)))
        if "clauses" in t:
            why = _clauses_problem(t["clauses"], t.get("features"))
            if why:
                out.append("task %s clauses: %s" % (tid, why))
    return out


def canonical_cell(text):
    """The canonical "<Name>.<variant> x <surface>" form of a cell (single spaces, as
    ontology_grammar.parse_cell builds it), or None when text is not a cell."""
    if not isinstance(text, str):
        return None
    m = CELL_RE.match(" ".join(text.split()))
    if not m or not CELL_NAME_RE.fullmatch(m.group(1)):
        return None
    return "%s.%s x %s" % (m.group(1), m.group(2).strip(), m.group(3).strip())


def _cells_problem(cells):
    """Why a task's `cells` is malformed, or None: it must be a non-empty list of
    distinct cells (distinct after canonical form)."""
    if not isinstance(cells, list) or not cells:
        return ("%s is not a non-empty list of %s cells; write the list the planner "
                "compiled from the requirement's [covers: ...] hint, or remove the key"
                % (_short_json(cells), CELL_FORM))
    seen = set()
    for c in cells:
        cell = canonical_cell(c)
        if cell is None:
            return ("%s is not a %s cell (the name a letter, then letters, digits, '_' or "
                    "'-'); fix it or remove it" % (_short_json(c), CELL_FORM))
        if cell in seen:
            return "%s is listed twice; remove the repeat" % json.dumps(cell)
        seen.add(cell)
    return None


def _short_json(value, limit=80):
    text = json.dumps(value)
    return text if len(text) <= limit else text[:limit - 3] + "..."


def plan_cell_problems(plan):
    """["task <id> cells: <why>"] for every task whose `cells` is malformed (see
    _cells_problem; null is malformed) or that carries `cells` in a plan with no
    `verification` block. A task with no `cells` key yields nothing. Reads only the plan."""
    out = []
    gated = plan.get("verification") is not None
    for tid, t in _plan_tasks_by_id(plan).items():
        if "cells" not in t:
            continue
        if not gated:
            out.append("task %s cells: the plan declares no verification block, so no "
                       "evidence gate checks cells; add one or remove the key" % tid)
            continue
        why = _cells_problem(t["cells"])
        if why:
            out.append("task %s cells: %s" % (tid, why))
    return out


def _clauses_problem(clauses, features):
    """Why `clauses` is malformed for a task naming `features`, or None."""
    if not isinstance(clauses, list) or not clauses:
        return ("%s is not a non-empty list of <feature>:C<n> refs"
                % json.dumps(clauses))
    named = set(f for f in features if isinstance(f, str)) if isinstance(features, list) else set()
    seen = set()
    for c in clauses:
        if not isinstance(c, str) or not re.fullmatch(CLAUSE_RE, c):
            return ("%s is not a <feature>:C<n> ref (n from 1, no leading zero)"
                    % json.dumps(c))
        if c in seen:
            return "%s is listed twice" % json.dumps(c)
        seen.add(c)
        feature = c.split(":", 1)[0]
        if feature not in named:
            return ("%s names feature %s, which is not in the task's features"
                    % (json.dumps(c), feature))
    return None


def verify_command_problems(plan):
    """[(task id, command, why)] for every non-null verify command that breaks the
    skill-contract command rule (commandment 6: {python} rather than an interpreter name,
    no absolute paths, no other placeholders). The rule is the vendored checker's own
    (`_check_command`, a private name: there is no public one for a bare command).

    A proven task's first command becomes a run-result assertion, so a plan that breaks
    C6 could never be finished; init refuses it instead."""
    out = []
    for tid, steps in _plan_steps(plan).items():
        for step in steps:
            cmd = step.get("command") if isinstance(step, dict) else None
            if cmd is None:
                continue  # missing_commands reports it (init refuses the plan first)
            viol = []
            CC._check_command(cmd, viol)
            out += [(tid, cmd, detail) for _, detail in viol]
    return out


def _leftover_worktrees(st):
    """[{task, path, reason}] for every unproven task whose worktree is still on disk
    (a merge-conflict park keeps it for a human). finish never deletes them."""
    out = []
    for tid in st.order:
        t = st.tasks[tid]
        wt = t.get("worktree")
        if t["status"] != "proven" and isinstance(wt, str) and os.path.isdir(wt):
            out.append({"task": tid, "path": _rel(st, wt), "reason": t.get("park_reason")})
    return out


def _plan_form(runs, steps):
    """The verify runs with each command in the plan's own form ({python},
    {skill_dir:…}), not the resolved absolute argv the conductor ran. verify re-reads the
    steps from the pinned plan, so run i is step i."""
    out = []
    for i, r in enumerate(runs):
        step = steps[i] if i < len(steps) and isinstance(steps[i], dict) else {}
        out.append({"command": step.get("command", r.get("command")), "ok": bool(r.get("ok")),
                    "returncode": r.get("returncode")})
    return out


def _grant_waivers(grant_path):
    """The grant's workflow_waivers (spec-first-planning's workflow.py R19): the waivers a
    human's yes covered. [] when the grant has none or cannot be read."""
    try:
        with open(grant_path, encoding="utf-8") as f:
            w = json.load(f)["predicate"]["payload"].get("workflow_waivers")
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return []
    return [r for r in w if isinstance(r, dict)] if isinstance(w, list) else []


def run_result_payload(st, plan_doc=None, integration=None):
    """The run-result/v1 payload for a run. `log_sha256` and `log_bytes` are None here:
    finish sets them once the `finish` event is the log's last line. `integration` is
    finish's re-run of the proven tasks' checks on the merged run branch
    ({head, passed, runs}); None when it has not run.

    plan_doc is the parsed plan envelope; None re-reads the pinned plan file (a plan
    that no longer matches plan_sha256 raises ValueError)."""
    if plan_doc is None:
        plan_doc, why = _pinned_plan(st)
        if why:
            raise ValueError(why)
    plan = _plan_payload(plan_doc)
    plan_tasks = _plan_tasks_by_id(plan)
    steps = _plan_steps(plan)
    pred = plan_doc.get("predicate") if isinstance(plan_doc, dict) else {}
    tasks = []
    for tid in st.order:
        t = st.tasks[tid]
        review = t.get("review")
        title = (plan_tasks.get(tid) or {}).get("title")
        tasks.append({
            "id": tid, "title": title if isinstance(title, str) else None,
            "status": t["status"],
            "verify": _plan_form(t.get("verify_runs") or [], steps.get(tid) or []),
            "verified_head": t.get("verified_head"),
            "review": ({"verdict": review.get("verdict"), "detail": review.get("detail")}
                       if isinstance(review, dict) else None),
            "merge_commit": t.get("merge_commit"), "park_reason": t.get("park_reason"),
            "question": t.get("question"), "depends_on": list(t.get("depends_on") or []),
            "owner": t.get("owner"),
            "evidence": ({k: t["evidence"].get(k) for k in
                          ("verdict", "reason", "verifier", "verified_head", "paths")}
                         if isinstance(t.get("evidence"), dict) else None)})
    stopped = None
    if st.stopped:
        s = st.stopped if isinstance(st.stopped, dict) else {"reason": st.stopped}
        stopped = {k: s[k] for k in ("reason", "at", "detail", "task", "previous") if k in s}
    grant_path = os.path.join(st.root, *_grant_rel(st).split("/")) if st.grant_id else None
    assured = assurance(st, plan_doc, integration)
    waivers = _grant_waivers(grant_path) if grant_path and os.path.isfile(grant_path) else []
    return {
        "run_id": st.run_id,
        "plan": {"id": (pred or {}).get("id"), "path": plan_subject(st),
                 "sha256": st.plan_sha256, "title": plan.get("title")},
        "grant": ({"id": st.grant_id, "path": _grant_rel(st),
                   "sha256": CC.sha256_file(grant_path)}
                  if grant_path and os.path.isfile(grant_path) else None),
        "run_branch": st.run_branch, "base_branch": st.base_branch,
        "created_at": st.created_at, "stopped": stopped,
        "log": _rel(st, st.log_path), "log_sha256": None, "log_bytes": None,
        "budget": dict(st.budget), "budget_derived": list(st.budget_derived),
        "dispatches": st.dispatches,
        "budget_note": budget_note_text(st.budget), "integration": integration,
        "tasks": tasks, "leftover_worktrees": _leftover_worktrees(st),
        "evidence_gate": bool(st.verification), "trail": trail(st)["units"],
        **({"usage": usage_summary(st)} if _enforced(st) or st.usage else {}),
        **({"assurance": assured} if assured is not None else {}),
        **({"workflow_waivers": waivers} if waivers else {})}


def _run_result_assertions(st, plan_doc, integration=None):
    """One passed `verify:<task>` assertion per proven task, carrying that task's first
    verify command exactly as the plan wrote it, its subject the plan envelope. Then, when
    the integration re-run ran any command, one `integration:<head, 12 chars>` assertion,
    passed or failed, carrying its first failing command (its first command on a pass)."""
    steps = _plan_steps(_plan_payload(plan_doc))
    plan_pin = CC.pin(st.root, plan_subject(st))
    out = []
    for tid in st.order:
        if st.tasks[tid]["status"] != "proven":
            continue
        first = (steps.get(tid) or [{}])[0]
        cmd = first.get("command") if isinstance(first, dict) else None
        out.append({"test": "verify:%s" % tid, "assertedBy": {"skill": CONDUCTOR_SKILL},
                    "result": {"outcome": "passed"}, "command": cmd,
                    "subject": [dict(plan_pin)]})
    runs = (integration or {}).get("runs") or []
    if integration and integration.get("skipped"):
        # The gate asked, so nothing ran: untested, carrying the first proven task's check.
        proven = [t for t in st.order if st.tasks[t]["status"] == "proven"]
        cmd = ((steps.get(proven[0]) or [{}])[0] or {}).get("command") if proven else None
        if cmd:
            out.append({"test": "integration:%s" % (integration["head"] or "")[:12],
                        "assertedBy": {"skill": CONDUCTOR_SKILL},
                        "result": {"outcome": "untested"}, "command": cmd,
                        "subject": [dict(plan_pin)]})
    elif runs:
        passed = bool(integration["passed"])
        first = runs[0] if passed else next((r for r in runs if not r["ok"]), None)
        if first is None:
            # Every verify run passed and a proof re-run failed (R7): that proof's task's
            # own check, as the plan wrote it (a proof argv is not a plan command).
            bad = next(p for p in integration["proofs"] if p["outcome"] == "fail")
            first = {"task": bad["task"], "command": None}
        cmd = first["command"]
        if not cmd:  # a symlink that escapes the checkout ran nothing: the task's own check
            cmd = ((steps.get(first["task"]) or [{}])[0] or {}).get("command")
        out.append({"test": "integration:%s" % integration["head"][:12],
                    "assertedBy": {"skill": CONDUCTOR_SKILL},
                    "result": {"outcome": "passed" if passed else "failed"}, "command": cmd,
                    "subject": [dict(plan_pin)]})
    return out


def _run_branch_head(st):
    """(the run branch's commit sha, None) or (None, why)."""
    ok, r = _git_ok(st.root, "rev-parse", "-q", "--verify",
                    "refs/heads/%s^{commit}" % st.run_branch)
    if not ok:
        return None, "cannot read the run branch %s: %s" % (st.run_branch, _git_err(r))
    return r.stdout.strip(), None


def _integration_stop(integration):
    """The stop an integration result records: None when it passed, grant_ask when the
    gate asked and nothing ran (skipped), else integration_red."""
    if integration.get("passed"):
        return None
    return "grant_ask" if integration.get("skipped") else "integration_red"


def _integration(st, plan_doc):
    """Re-run every proven task's verify commands on the run branch's head: ({head,
    passed, runs: [{task, command, ok, returncode}]}, None) or (None, why).

    Each task's commands run as verify runs them, and through the same functions: a
    fresh isolated detached checkout of that head (removed afterwards), the escaping-
    symlink check, verify_env() and VERIFY_TIMEOUT. Commands are recorded in the plan's
    own form. Two tasks that each pass alone can break each other once merged; this is
    where that shows, before anything is pushed."""
    head, why = _run_branch_head(st)
    if why:
        return None, why
    steps_by = _plan_steps(_plan_payload(plan_doc))
    runs = []
    for tid in st.order:
        if st.tasks[tid]["status"] != "proven":
            continue
        steps = steps_by.get(tid) or []
        checkout, why = _add_verify_checkout(st, "integration-" + tid, head)
        if checkout is None:
            return None, "cannot check out %s for the integration re-run: %s" % (head, why)
        try:
            escapes = _escaping_symlinks(checkout)
            done = [] if escapes else _run_steps(tid, steps, checkout, quiet=True)
        finally:
            _remove_clone(st, checkout)
        if escapes is None:
            return None, "cannot list the tree of %s" % head
        if escapes:
            runs.append({"task": tid, "command": None, "ok": False, "returncode": None})
            continue
        runs += [dict(task=tid, **rec) for rec in _plan_form(done, steps)]
    result = {"head": head, "passed": all(x["ok"] for x in runs), "runs": runs}
    # In a tiered plan, once every verify run passed, each proof tier is re-run on this
    # head (R7). An untiered plan's result is unchanged: it has no `proofs` key.
    if result["passed"] and _tiered_plan(st):
        result["proofs"] = _integration_proofs(st, head)
        result["passed"] = all(p["outcome"] != "fail" for p in result["proofs"])
    return result, None


PROOF_OUTCOMES = ("pass", "fail", "flaky", "unavailable", "stale-mutant", "uncaught")
PROOF_RERUN_TIERS = ("proved", "bounded", "property")


def _proof_sources(st):
    """[(task, clause, tier, record path)] for each clause whose tier is a proof tier:
    the proven task with the strongest clause_tiers value names the record (the first in
    run order on a tie), in run order then clause number."""
    chosen = {}  # clause -> (tier rank, run index, task)
    for i, tid in enumerate(st.order):
        t = st.tasks[tid]
        ev = t.get("evidence") if t.get("status") == "proven" else None
        met = ev.get("clause_tiers") if isinstance(ev, dict) else None
        if not isinstance(met, dict):
            continue
        for c, tier in met.items():
            if not (isinstance(c, str) and re.fullmatch(CLAUSE_RE, c)) or tier not in TIERS:
                continue
            if c not in chosen or TIERS.index(tier) < chosen[c][0]:
                chosen[c] = (TIERS.index(tier), i, tid)
    out = []
    for c, (rank, i, tid) in chosen.items():
        if TIERS[rank] not in PROOF_RERUN_TIERS:
            continue
        recs = st.tasks[tid]["evidence"].get("clause_records")
        rel = recs.get(c) if isinstance(recs, dict) else None
        feature, cid = c.split(":", 1)
        out.append(((i, _clause_key(cid), feature), (tid, c, TIERS[rank],
                                                     rel if isinstance(rel, str) else None)))
    return [x for _, x in sorted(out)]


def _integration_proofs(st, head):
    """Re-run the source record of each proved, bounded or property clause on head
    (_proof_sources): [{task, clause, tier, tool, argv, outcome, mutant_rechecked}].
    It writes no record. `tier` is the record's tier on `pass`, `none` on `fail`, and
    `runtime` on every other outcome: only a proof that held on head keeps its tier."""
    out = []
    for n, (tid, clause, tier, rel) in enumerate(_proof_sources(st)):
        entry = {"task": tid, "clause": clause, "tier": tier, "tool": None, "argv": None,
                 "outcome": None,
                 "mutant_rechecked": False if tier in MUTANT_TIERS else None}
        entry["outcome"] = _proof_rerun(st, head, rel, entry, "proof-%d" % n)
        if entry["outcome"] == "fail":
            entry["tier"] = "none"
        elif entry["outcome"] != "pass":
            entry["tier"] = "runtime"
        out.append(entry)
    return out


def _proof_rerun(st, head, rel, entry, name):
    """One clause's outcome (PROOF_OUTCOMES); fills entry's tool, argv and
    mutant_rechecked. The stored argv runs, with the stored timeout, at the root of a
    fresh checkout of head (as the recorder ran it, cwd "."), and once more when it
    fails. For bounded and property, the record's mutant patch must apply (git apply
    --check, then git apply) to a second fresh checkout, and the argv must fail there
    with the tool's failure signature, once in two tries."""
    base = _evidence_root(st)
    doc = _load_record(os.path.join(st.root, *rel.split("/")), base) if rel else None
    if not isinstance(doc, dict):
        return "unavailable"
    tool, argv = doc.get("tool"), doc.get("argv")
    entry["tool"], entry["argv"] = tool, argv
    if not runner_matches(tool, argv):
        return "unavailable"
    timeout = doc.get("timeout")
    if not isinstance(timeout, int) or isinstance(timeout, bool) or timeout <= 0:
        timeout = VERIFY_TIMEOUT
    if shutil.which(argv[0], path=verify_env().get("PATH")) is None:
        return "unavailable"
    rc = _proof_run(st, head, argv, timeout, name + "-head")
    if rc is not None and rc[0] != 0:
        rc = _proof_run(st, head, argv, timeout, name + "-head")
        if rc is not None and rc[0] != 0:
            return "fail"
        if rc is not None:
            return "flaky"
    if rc is None:
        return "unavailable"
    if entry["tier"] not in MUTANT_TIERS:
        return "pass"
    # The patch is the record's own mutant.patch artifact, unaltered since it was recorded.
    patch_name = os.path.splitext(os.path.basename(rel))[0] + ".mutant.patch"
    patch = os.path.join(os.path.dirname(os.path.join(st.root, *rel.split("/"))),
                         patch_name)
    listed = {a.get("path"): a.get("sha256") for a in doc.get("artifacts") or []
              if isinstance(a, dict)}
    if not _inside(patch, base) or not os.path.isfile(patch) \
            or CC.sha256_file(patch) != listed.get(patch_name):
        return "stale-mutant"
    for _ in range(2):
        rc = _proof_run(st, head, argv, timeout, name + "-mutant", patch=patch)
        if rc == "stale":
            return "stale-mutant"
        if rc is None:
            return "unavailable"
        if _mutant_caught(tool, *rc):
            entry["mutant_rechecked"] = True
            return "pass"
    return "uncaught"


def _proof_run(st, head, argv, timeout, name, patch=None):
    """Run argv at the root of a fresh checkout of head, after applying patch when given:
    (returncode or None on a timeout, stdout, stderr); None when the checkout cannot be
    made or the tool cannot start; "stale" when patch does not apply. The checkout is
    always removed."""
    checkout, _ = _add_verify_checkout(st, name, head)
    if checkout is None:
        return None
    try:
        if patch is not None:
            for args in (("apply", "--check", "--whitespace=nowarn", patch),
                         ("apply", "--whitespace=nowarn", patch)):
                if not _git_ok(checkout, *args, env=isolated_env())[0]:
                    return "stale"
        rc, out, err = _run_verify(argv, checkout, env=verify_env(), timeout=timeout)
        if rc is None and err.startswith("cannot run:"):
            return None
        return rc, out, err
    finally:
        _remove_clone(st, checkout)


def _mutant_caught(tool, rc, out, err):
    """True when the mutant run failed with the tool's failure signature, as the recorder
    requires: a mutant that only breaks the build, or a timeout, is not caught."""
    if not isinstance(rc, int) or rc == 0:
        return False
    sig = FAILURE_SIGNATURES.get(tool)
    if sig is None:
        return False
    text = (out or "") + "\n" + (err or "")
    return all(re.search(p, text) for p in sig["require"]) and \
        not any(re.search(p, text) for p in sig["reject"])


def _print_integration(integration):
    """INTEGRATION: pass <sha>, INTEGRATION: skipped grant_ask, or one
    INTEGRATION: fail <task> <command> per failing run. In a tiered plan, first one
    INTEGRATION: <outcome> <task> proof <clause> line per proof re-run that did not
    pass, in run order then clause number; INTEGRATION: pass prints last."""
    if integration.get("skipped"):
        print("INTEGRATION: skipped grant_ask")
        return
    for p in integration.get("proofs") or []:
        if p["outcome"] != "pass":
            print("INTEGRATION: %s %s proof %s" % (p["outcome"], p["task"], p["clause"]))
    if integration["passed"]:
        print("INTEGRATION: pass %s" % integration["head"])
        return
    for x in integration["runs"]:
        if not x["ok"]:
            print("INTEGRATION: fail %s %s" % (x["task"], _shown(x["command"]) if x["command"]
                                               else "symlink(s) leave the checkout"))


def one_line(text):
    """text with every run of whitespace (newlines included) collapsed to one space."""
    return " ".join(str(text if text is not None else "").split())


def code(text):
    """Untrusted text as one inline code span: newlines collapsed, and a backtick fence
    longer than any backtick run inside, so it cannot open a heading, list or link, and
    GitHub does not turn @mentions or closing keywords ("Closes #1") in it into actions."""
    s = one_line(text)
    runs = [len(m) for m in re.findall(r"`+", s)]
    fence = "`" * (max(runs) + 1 if runs else 1)
    pad = " " if s.startswith("`") or s.endswith("`") or not s else ""
    return "%s%s%s%s%s" % (fence, pad, s, pad, fence)


def pr_body(payload, envelope_rel):
    """The pull request body, built only from the run-result payload. Every string that
    came from the plan, a reviewer or a parker is untrusted and rendered through code()."""
    tasks = payload["tasks"]
    by = {s: [t for t in tasks if t["status"] == s] for s in STATUSES}
    title = payload["plan"].get("title") or payload["plan"].get("path")

    def name(t):
        return "%s %s" % (code(t["id"]), code(t["title"])) if t.get("title") else code(t["id"])

    lines = ["## factory-conductor run %s" % code(payload["run_id"]), "",
             "Plan: %s (%s), run branch %s." % (code(title), code(payload["plan"].get("path")),
                                                code(payload["run_branch"])), "",
             "Proven: %d of %d tasks." % (len(by["proven"]), len(tasks)), ""]
    stopped = payload.get("stopped") or {}
    lines += ["Stopped: %s%s." % (code(stopped["reason"]) if stopped.get("reason")
                                  else "not stopped (finished by hand)",
                                  " at %s" % code(stopped["at"]) if stopped.get("at") else ""),
              ""]
    lines.append("### Proven (%d)" % len(by["proven"]))
    for t in by["proven"]:
        ok = sum(1 for v in t["verify"] if v["ok"])
        lines.append("- %s: merged %s; verify %d/%d passed; review %s"
                     % (name(t), code((t["merge_commit"] or "")[:12]), ok, len(t["verify"]),
                        code((t["review"] or {}).get("verdict"))))
    lines += ["", "### Parked (%d)" % len(by["parked"])]
    for t in by["parked"]:
        q = " (question: %s)" % code(t["question"]) if t.get("question") else ""
        lines.append("- %s: %s%s" % (name(t), code(t["park_reason"]), q))
    lines += ["", "### Blocked (%d)" % len(by["blocked"])]
    for t in by["blocked"]:
        lines.append("- %s: depends on %s" % (
            name(t), ", ".join(code(d) for d in t["depends_on"]) or "-"))
    rest = [t for t in tasks if t["status"] not in ("proven", "parked", "blocked")]
    if rest:
        lines += ["", "### Not finished (%d)" % len(rest)]
        lines += ["- %s: %s" % (name(t), code(t["status"])) for t in rest]
    if payload["leftover_worktrees"]:
        lines += ["", "### Worktrees kept for a human (%d)" % len(payload["leftover_worktrees"])]
        lines += ["- %s: %s (%s)" % (code(w["task"]), code(w["path"]), code(w["reason"]))
                  for w in payload["leftover_worktrees"]]
    integ = payload.get("integration")
    if isinstance(integ, dict):
        lines += ["", "Integration: every proven task's verify commands re-ran on the merged "
                  "run branch %s: %s." % (code((integ.get("head") or "")[:12]),
                                          "passed" if integ.get("passed") else "failed")]
    waivers = payload.get("workflow_waivers") or []
    if waivers:
        lines += ["", "### Waivers (%d)" % len(waivers),
                  "A human waived these workflow steps before the grant; the run did not "
                  "prove what they would have checked."]
        for w in waivers:
            units = w.get("units") or []
            lines.append("- %s by %s: %s%s" % (
                code(w.get("step")), code(w.get("by")), code(w.get("reason")),
                " (units %s)" % ", ".join(code(u) for u in units) if units else ""))
    lines += ["", "### Budget",
              "Dispatches: %d; budget: %s." % (payload["dispatches"],
                                               code(json.dumps(payload["budget"],
                                                               sort_keys=True))),
              "Budget note: %s." % payload["budget_note"]]
    use = payload.get("usage")
    if isinstance(use, dict):
        lines.append("Usage: %d tokens, %s USD, from %d entries (trust %s); %d dispatches "
                     "unmetered." % (use["tokens"], _num(use["usd"]), use["entries"],
                                     code(use["trust"] or "-"), use["unmetered"]))
        if use.get("unknown"):
            lines.append("%d dispatches attested unknown by a human (no figures; the "
                         "totals leave them out)." % use["unknown"])
    lines += ["",
              "Evidence: %s (run-result/v1). Every proven task was re-run by the conductor "
              "and reviewed before it merged; a human merges this pull request."
              % code(envelope_rel), ""]
    return "\n".join(lines)


def expand_cmd(argv, values):
    """argv with each token that is exactly {name} (name in values) replaced."""
    out = []
    for a in argv:
        m = re.match(r"^\{([a-z_]+)\}\Z", a)
        out.append(str(values[m.group(1)]) if m and m.group(1) in values else a)
    return out


def _cmd_arg(text, default, flag):
    """The argv list a --push-cmd/--pr-cmd JSON names (default when None). ValueError
    when it is not a non-empty list of strings."""
    if text is None:
        return list(default)
    cmd = json.loads(text)
    if not isinstance(cmd, list) or not cmd or not all(isinstance(a, str) and a for a in cmd):
        raise ValueError("%s must be a JSON list of non-empty strings" % flag)
    return cmd


PUSH_LONG_OPTIONS = frozenset({"--set-upstream", "--porcelain", "--quiet"})
PUSH_SHORT_FLAGS = frozenset("uq")
REMOTE_NAME_RE = r"^[A-Za-z0-9][A-Za-z0-9._-]*\Z"


def push_cmd_problem(argv, run_branch):
    """None when argv (placeholders already expanded) is a push the grant can cover, else
    why not. A grant covers pushing the current branch to the remote branch of the same
    name, never a force-push (SPEC, commandment 10), so the only shape allowed is

        git push [--set-upstream|--porcelain|--quiet|-u|-q|-uq ...] <remote> <run_branch>

    with <remote> a remote name (not a URL or path) and no refspec syntax (':' or '+')."""
    if argv[:2] != ["git", "push"]:
        return "the push command must start with exactly: git push"
    positionals = []
    for a in argv[2:]:
        if a.startswith("--"):
            if a not in PUSH_LONG_OPTIONS:
                return "option %r is not allowed (allowed: %s, -u, -q)" % (
                    a, ", ".join(sorted(PUSH_LONG_OPTIONS)))
        elif a.startswith("-") and len(a) > 1:
            if not set(a[1:]) <= PUSH_SHORT_FLAGS:
                return "short option %r is not allowed (only -u and -q)" % a
        else:
            positionals.append(a)
    if len(positionals) != 2:
        return "the push must name exactly <remote> <run_branch>, got %r" % (positionals,)
    remote, ref = positionals
    if not re.match(REMOTE_NAME_RE, remote):
        return "the remote %r must be a remote name" % remote
    if ref != run_branch or ":" in ref or ref.startswith("+"):
        return "the push may only name the run branch %s, got %r" % (run_branch, ref)
    return None


# The PR command's allowlist: `gh pr create` and only the options DEFAULT_PR_CMD uses,
# each followed by the placeholder it carries there (D22).
PR_CMD_PREFIX = ["gh", "pr", "create"]
PR_OPTIONS = {DEFAULT_PR_CMD[i]: DEFAULT_PR_CMD[i + 1]
              for i in range(len(PR_CMD_PREFIX), len(DEFAULT_PR_CMD), 2)}


def pr_cmd_problem(argv):
    """None when argv (placeholders NOT yet expanded) is a PR command finish may run,
    else why not. The only shape allowed is

        gh pr create [--title {title}] [--base {base_branch}] [--body-file {body_file}]

    in any order, each option at most once and followed by exactly its placeholder: no
    other option, no --opt=value form, no `--`, no extra positional. `gh` is the bare
    program name, found on PATH."""
    if argv[:3] != PR_CMD_PREFIX:
        return "the PR command must start with exactly: gh pr create"
    rest, seen = argv[3:], set()
    if len(rest) % 2:
        return "every option must be followed by its placeholder, got %r" % (rest,)
    for opt, val in zip(rest[::2], rest[1::2]):
        if opt not in PR_OPTIONS:
            return "option %r is not allowed (allowed: %s)" % (
                opt, ", ".join("%s %s" % kv for kv in sorted(PR_OPTIONS.items())))
        if opt in seen:
            return "option %s appears more than once" % opt
        seen.add(opt)
        if val != PR_OPTIONS[opt]:
            return "option %s must carry %s, got %r" % (opt, PR_OPTIONS[opt], val)
    return None


def explicit_push(argv, run_branch, sha=None):
    """An allowlisted push argv with its run-branch positional (the last one) rewritten to
    the explicit, non-forced refspec refs/heads/<rb>:refs/heads/<rb>. A refspec with no
    ':' is mapped through remote.<name>.push, which the executor can write in the shared
    .git/config (`+refs/heads/<rb>:refs/heads/main` would force-update main); git never
    remaps a refspec that has a ':', and with no '+' the push is never forced. With sha,
    the source is that commit (the head the integration re-run verified), not the branch."""
    out = list(argv)
    for i in range(len(out) - 1, 1, -1):
        if not out[i].startswith("-"):
            if out[i] != run_branch:
                raise ValueError("the last positional is not the run branch: %r" % out[i])
            out[i] = "%s:refs/heads/%s" % (sha or "refs/heads/" + run_branch, run_branch)
            return out
    raise ValueError("the push names no run branch")


def _run_remote(st, event, argv, protocols=None):
    """Run one remote step (no shell, no stdin) in the root, in its own process group,
    killed when it ends or times out, as verify does. Log it as `event`. (ok?, stdout)

    protocols, when given, is the GIT_ALLOW_PROTOCOL list git may use (the push)."""
    env = safe_config_env()
    if protocols:
        env["GIT_ALLOW_PROTOCOL"] = protocols
    rc, out, err = _run_verify(argv, st.root, env=env, timeout=REMOTE_TIMEOUT)
    st.log(event, command=argv, returncode=rc, stdout_tail=_tail(out), stderr_tail=_tail(err))
    if rc != 0:
        sys.stderr.write("%s failed (exit %s): %s\n" % (event, rc, _tail(err).strip()))
    return rc == 0, out


def _in_flight_ids(st):
    return [tid for tid in st.order if st.tasks[tid]["status"] in ACTIVE]


def _pending_remote(st):
    """The remote steps of a finished run that have not completed: a subset of push, pr."""
    fin = st.finished if isinstance(st.finished, dict) else {}
    return [k for k, done in (("push", fin.get("pushed")), ("pr", fin.get("pr"))) if not done]


_FINISH_SAID = []


def _say_finish(path):
    """Print FINISH: <path> on stdout and remember it for the workflow hint."""
    print("FINISH: %s" % path)
    _FINISH_SAID.append(path)


def _workflow_exists(root):
    """True when spec-first-planning's workflow file exists for some feature."""
    d = os.path.join(root, ".skill-contract", "workflow")
    try:
        return any(os.path.isfile(os.path.join(d, n, "workflow.json")) for n in os.listdir(d))
    except OSError:
        return False


def cmd_finish(args):
    """`finish` (see _cmd_finish). Under a workflow file, a FINISH: line is followed by
    `NEXT: run workflow.py next` on stderr; stdout is unchanged."""
    del _FINISH_SAID[:]
    rc = _cmd_finish(args)
    if _FINISH_SAID and _workflow_exists(args.root):
        sys.stderr.write("NEXT: run workflow.py next\n")
    return rc


def _cmd_finish(args):
    """Write the run-result/v1 envelope (FINISH: <path>), then push the run branch and open
    the PR, each only when its gate is COVERED.

    Works on a stopped run: it is how a run ends, and it parks the stopped run's
    running, verifying or reviewing tasks with in_flight_at_stop first. Before the
    envelope it re-verifies the merged run branch (INTEGRATION:); a red result is written
    into the envelope, stops the run with integration_red (exit 3) and is never pushed. On a run that is
    not stopped it refuses (2) while a task is in flight. Once an envelope exists, a plain `finish` prints that FINISH:
    line and exits 0 when both remote steps completed; otherwise it also prints
    REMOTE: pending push|pr and exits 3, and `finish --retry-remote` re-gates and runs the
    steps still pending. Exit 0 when the envelope is written and both remote steps ran;
    3 when a gate asked (GATE: ASK, the remaining remote steps are skipped) or a remote
    step failed; 2 on invalid input (no envelope is written)."""
    st = _load_current(args.root)
    if st is None:
        return 2
    try:
        push_cmd = _cmd_arg(args.push_cmd, DEFAULT_PUSH_CMD, "--push-cmd")
        pr_cmd = _cmd_arg(args.pr_cmd, DEFAULT_PR_CMD, "--pr-cmd")
    except ValueError as e:  # JSONDecodeError is a ValueError
        sys.stderr.write("invalid command: %s\n" % e)
        return 2
    why = push_cmd_problem(expand_cmd(push_cmd, {"run_branch": st.run_branch}), st.run_branch)
    if why:
        sys.stderr.write("--push-cmd is not a push a grant covers: %s\n" % why)
        return 2
    why = pr_cmd_problem(pr_cmd)
    if why:
        sys.stderr.write("--pr-cmd is not a PR command finish may run: %s\n" % why)
        return 2
    if isinstance(st.finished, dict) and st.finished.get("envelope"):
        return _finish_again(st, args, push_cmd, pr_cmd)
    if args.retry_remote:
        sys.stderr.write("nothing to retry: this run has no run-result envelope; run finish\n")
        return 2
    busy = _in_flight_ids(st)
    if busy and not st.stopped:
        sys.stderr.write("cannot finish: task(s) %s are still running, verifying or reviewing;"
                         " finish them, or park them (park <task> --reason ...)\n"
                         % ", ".join(busy))
        return 2
    plan_doc, why = _pinned_plan(st)
    if why:
        sys.stderr.write("cannot finish: %s\n" % why)
        return 2
    if not (isinstance(st.grant_id, str) and CC.ID_RE.match(st.grant_id)
            and os.path.isfile(os.path.join(st.root, *_grant_rel(st).split("/")))):
        sys.stderr.write("cannot finish: the run's grant %s is not under %s\n"
                         % (st.grant_id, CC.envelope_dir(st.root)))
        return 2
    # A stopped run takes no further step, so its in-flight tasks can never finish:
    # park them (their dependents become blocked) so an unattended run can still end.
    for tid in busy:
        _park(st, tid, "in_flight_at_stop")
    rc, payload, env_rel, stop_reason = _judge_and_write(st, plan_doc)
    if rc is not None:
        return rc
    _say_finish(st.finished["envelope"])
    if stop_reason:
        # The envelope is honest evidence and is written; a merged result that is red, or
        # that could not be re-verified because the grant asked, is never pushed and no PR
        # is opened.
        _print_stop(st, stop_reason)
        return 3
    return _finish_remote(st, payload, env_rel, push_cmd, pr_cmd)


def _judge_and_write(st, plan_doc, covered=None, superseded=None):
    """finish's core: re-verify the merged run branch (gated with local_reversible unless
    `covered` says the caller already asked), record any stop, log `finish`, write the
    run-result envelope and record it in st.finished (with `superseded`, the envelope it
    replaces, when a --retry-remote re-ran a skipped integration). Returns (exit code,
    None, None, None) on a refusal, else (None, payload, env_rel, stop reason or None)."""
    gline = None
    # A stop an earlier, crashed finish recorded (integration_red, or grant_ask over another
    # stop) is undone first: this attempt judges the run branch afresh.
    if isinstance(st.stopped, dict) and "prior" in st.stopped:
        st.stopped = st.stopped["prior"]
        st.save()
    # Re-verify the merged result before the envelope and before any remote step. It runs
    # the repository's code, so it is gated like verify; on an ASK nothing runs. The
    # integration and any stop are logged before `finish`, so log_sha256 covers them.
    if covered is None:
        covered, gline = _gate_logged(st, "local_reversible")
    if covered:
        integration, why = _integration(st, plan_doc)
    else:
        head, why = _run_branch_head(st)
        integration = {"head": head, "passed": False, "skipped": gline, "runs": []}
    if why:
        sys.stderr.write("cannot finish: %s\n" % why)
        return 2, None, None, None
    st.log("integration", **integration)
    _print_integration(integration)
    stop_reason = _integration_stop(integration)
    if stop_reason:
        prior = st.stopped if isinstance(st.stopped, dict) else (
            {"reason": st.stopped} if st.stopped else None)
        if not (stop_reason == "grant_ask" and prior and prior.get("reason") == "grant_ask"):
            if integration.get("skipped"):
                detail = integration["skipped"]
            elif all(x["ok"] for x in integration["runs"]):
                # Every verify run passed, so a proof re-run failed twice (R7).
                bad = next(p for p in integration["proofs"] if p["outcome"] == "fail")
                detail = "%s proof %s" % (bad["task"], bad["clause"])
            else:
                bad = next(x for x in integration["runs"] if not x["ok"])
                detail = "%s %s" % (bad["task"], _shown(bad["command"]) if bad["command"]
                                    else "symlink(s) leave the checkout")
            previous = prior.get("reason") if prior else None
            st.stopped = {"reason": stop_reason, "at": _rfc3339(_now()), "detail": detail,
                          "previous": previous, "prior": prior}
            st.save()
            st.log("stop", reason=stop_reason, detail=detail, previous=previous)
    payload = run_result_payload(st, plan_doc, integration)
    statement = CC.build_statement(RUN_RESULT_KIND, CONDUCTOR_SKILL, CONDUCTOR_VERSION, st.root,
                                   [plan_subject(st), _grant_rel(st)], payload,
                                   _run_result_assertions(st, plan_doc, integration))
    payload["log_sha256"], payload["log_bytes"] = "0" * 64, 0  # shape only, for the check
    viol = CC.check_statement(statement)
    if viol:
        for n, detail in viol:
            sys.stderr.write("FAIL: C%d: %s\n" % (n, detail))
        return _init_fail("cannot finish: the run-result envelope would be invalid"), \
            None, None, None
    eid = statement["predicate"]["id"]
    env_rel = ".skill-contract/envelopes/%s.json" % eid
    by = {s: [t["id"] for t in payload["tasks"] if t["status"] == s]
          for s in ("proven", "parked", "blocked")}
    # The finish event is the last line the digest covers. The log is append-only, so
    # the first log_bytes bytes never change; the gate, push and pr events that follow
    # are after that prefix. A crash between this event and st.save() below leaves no
    # finished record, so a re-run writes a second finish event and a second envelope
    # (a new id, never an overwrite); that is harmless.
    record = st.log("finish", id=eid, envelope=env_rel,
                    stopped=(payload["stopped"] or {}).get("reason"), **by)
    line = (json.dumps(record, sort_keys=True, allow_nan=False) + "\n").encode("utf-8")
    with open(st.log_path, "rb") as f:
        data = f.read()
    end = data.find(line)
    if end < 0:
        return _init_fail("cannot finish: the finish event is not in %s" % st.log_path), \
            None, None, None
    prefix = data[:end + len(line)]
    payload["log_sha256"] = hashlib.sha256(prefix).hexdigest()
    payload["log_bytes"] = len(prefix)
    path = CC.write_envelope(st.root, statement)
    st.finished = dict({"envelope": path, "id": eid, "sha256": CC.sha256_file(path),
                        "at": _rfc3339(_now()), "pushed": False, "pr": False,
                        "integration": integration},
                       **({"superseded": superseded} if superseded else {}))
    st.save()
    return None, payload, env_rel, stop_reason


def _finish_again(st, args, push_cmd, pr_cmd):
    """finish on a run that already has its envelope: report it, and with --retry-remote
    re-gate and run the remote steps still pending."""
    path = st.finished["envelope"]
    integration = st.finished.get("integration")
    stop_reason = _integration_stop(integration) if isinstance(integration, dict) else None
    if isinstance(integration, dict):
        _print_integration(integration)  # the recorded result: integration never re-runs
    _say_finish(path)
    if stop_reason == "grant_ask" and args.retry_remote:
        return _retry_skipped(st, path, push_cmd, pr_cmd)
    if stop_reason:
        if args.retry_remote:
            sys.stderr.write("the merged run branch failed its integration re-run at %s; it is "
                             "never pushed and no PR is opened: a human must fix it; not "
                             "retrying\n" % integration.get("head"))
            return 2
        _print_stop(st, stop_reason)
        return 3
    pending = _pending_remote(st)
    if not pending:
        return 0
    if not args.retry_remote:
        print("REMOTE: pending %s (run finish --retry-remote)" % " ".join(pending))
        return 3
    want = st.finished.get("sha256")
    try:
        got = CC.sha256_file(path)
    except OSError as e:
        got = None
        sys.stderr.write("cannot read the run-result envelope %s: %s\n" % (path, e))
    if not want or got != want:
        sys.stderr.write("the run-result envelope %s changed since finish wrote it "
                         "(sha256 %s, recorded %s); not retrying\n" % (path, got, want))
        return 2
    doc, err = CC.load_envelope(path)
    if err or not isinstance(doc, dict) or doc.get("predicateType") != RUN_RESULT_KIND:
        sys.stderr.write("cannot read the run-result envelope %s: %s\n" % (path, err))
        return 2
    payload = doc["predicate"]["payload"]
    return _finish_remote(st, payload, _rel(st, path), push_cmd, pr_cmd)


def _retry_skipped(st, path, push_cmd, pr_cmd):
    """finish --retry-remote on a run whose integration was skipped (the grant asked at
    finish). A run branch that moved since the skip is refused (2, push_refused): the new
    commits were never reviewed. Re-gate local_reversible: while it asks, STOP: grant_ask
    (3) and nothing is written. Once covered, re-run the integration on that head, write
    a NEW envelope (a new id, its log prefix covering the new integration event), keep
    the old one as finished.superseded, and go on to push that head and open the PR. A
    red re-run stops with integration_red (3), and later retries refuse (2)."""
    want = st.finished.get("sha256")
    try:
        got = CC.sha256_file(path)
    except OSError:
        got = None
    if not want or got != want:
        sys.stderr.write("the run-result envelope %s changed since finish wrote it "
                         "(sha256 %s, recorded %s); not retrying\n" % (path, got, want))
        return 2
    plan_doc, why = _pinned_plan(st)
    if why:
        sys.stderr.write("cannot retry: %s\n" % why)
        return 2
    # Re-verify only the head the skip recorded: a commit that landed since was never
    # reviewed as any task's work, so it is neither verified nor pushed (C1).
    recorded = st.finished["integration"].get("head")
    now, _ = _run_branch_head(st)
    if now != recorded:
        sys.stderr.write("the run branch %s moved since the skipped integration recorded %s "
                         "(it is at %s); not re-verifying or pushing: a human must check the "
                         "new commits\n" % (st.run_branch, recorded, now))
        st.log("push_refused", reason="run branch moved since the skipped integration",
               verified=recorded, head=now)
        return 2
    covered, _ = _gate_logged(st, "local_reversible")
    if not covered:
        _print_stop(st, "grant_ask")
        return 3
    rc, payload, env_rel, stop_reason = _judge_and_write(st, plan_doc, covered=True,
                                                         superseded=path)
    if rc is not None:
        return rc
    _say_finish(st.finished["envelope"])
    if stop_reason:
        _print_stop(st, stop_reason)
        return 3
    return _finish_remote(st, payload, env_rel, push_cmd, pr_cmd)


def _print_pending(st):
    """After a remote step's gate asks, name every step still pending, so a bare GATE: ASK
    line is never the only clue to which of push and PR is waiting."""
    pending = _pending_remote(st)
    if pending:
        print("REMOTE: pending %s (run finish --retry-remote)" % " ".join(pending))


def _finish_remote(st, payload, env_rel, push_cmd, pr_cmd):
    """gate push_branch -> push -> gate open_pr -> PR, skipping a step already recorded
    as done in st.finished. The first ASK or failure ends it (3)."""
    values = {"run_branch": st.run_branch, "base_branch": st.base_branch,
              "title": one_line(payload["plan"].get("title") or st.run_branch)}
    if not st.finished.get("pushed"):
        ok, _ = _gate_logged(st, "push_branch")
        if not ok:
            _print_pending(st)
            return 3
        here = CC.current_branch(st.root)
        if here != st.run_branch:
            # A grant covers pushing the current branch only.
            line = "GATE: ASK reason=branch (%s is on %s, not the run branch %s)" % (
                st.root, here, st.run_branch)
            st.log("gate", action="push_branch", ok=False, result=line, exit=3)
            print(line)
            return 3
        argv = expand_cmd(push_cmd, values)
        why = push_cmd_problem(argv, st.run_branch)  # checked again, right before it runs
        if why:
            sys.stderr.write("--push-cmd is not a push a grant covers: %s\n" % why)
            return 2
        # Push exactly the commit the integration re-run verified, and only while the run
        # branch still points at it (C1): a commit added since was never re-verified.
        want = (st.finished.get("integration") or {}).get("head")
        now, _ = _run_branch_head(st)
        if want and now != want:
            sys.stderr.write("the run branch %s moved since the integration re-run verified %s "
                             "(it is at %s); not pushing: a human must check the new commits\n"
                             % (st.run_branch, want, now))
            st.log("push_refused", reason="run branch moved since integration",
                   verified=want, head=now)
            return 2
        ok, out = _run_remote(st, "push", explicit_push(argv, st.run_branch, want),
                              protocols=PUSH_PROTOCOLS)
        if not ok:
            return 3
        st.finished["pushed"] = _tail(out).strip() or True
        st.save()
    if not st.finished.get("pr"):
        ok, _ = _gate_logged(st, "open_pr")
        if not ok:
            _print_pending(st)
            return 3
        why = pr_cmd_problem(pr_cmd)  # checked again, right before it runs
        if why:
            sys.stderr.write("--pr-cmd is not a PR command finish may run: %s\n" % why)
            return 2
        fd, body_path = tempfile.mkstemp(dir=st.dir, prefix=".pr-body.", suffix=".md")
        try:
            with os.fdopen(fd, "w", encoding="utf-8") as f:
                f.write(pr_body(payload, env_rel))
            values["body_file"] = body_path
            ok, out = _run_remote(st, "pr", expand_cmd(pr_cmd, values))
        finally:
            try:
                os.unlink(body_path)
            except FileNotFoundError:
                pass
        if not ok:
            return 3
        st.finished["pr"] = _tail(out).strip() or True
        number = pr_number(out)
        if number is not None:
            _write_pr_envelope(st, number)
        st.save()
    return 0


# The PR URL the PR command prints: https://<host>/<owner>/<repo>/pull/<n>, a whole token.
PR_URL_RE = re.compile(r"(?:^|\s)https://[A-Za-z0-9.-]+(?::[0-9]+)?/[A-Za-z0-9._-]+/"
                       r"[A-Za-z0-9._-]+/pull/([1-9][0-9]{0,17})/?(?=\s|$)")


def pr_number(out):
    """The PR number in the PR command's output: the last URL of the form
    https://<host>/<owner>/<repo>/pull/<n>, or None when it prints none."""
    found = PR_URL_RE.findall(out or "")
    return int(found[-1]) if found else None


def _write_pr_envelope(st, number):
    """After the PR command printed a PR URL (D18): write a second run-result envelope, a
    revision of the recorded one. Its payload is the recorded payload plus `pr` {number}
    and `replaces` {id, path, sha256}; its subjects and assertions are the recorded ones,
    and log_sha256 still covers the same log prefix. st.finished then names the new
    envelope (the old path kept as finished.superseded), so status, resume and a later
    finish read it. Prints PR: <n> <path>. Never raises: on a problem it writes stderr
    and leaves the recorded envelope as the run's result (the caller saves st)."""
    old = st.finished.get("envelope")
    try:
        got = CC.sha256_file(old)
    except (OSError, TypeError):
        got = None
    doc, err = CC.load_envelope(old) if got else (None, ["unreadable"])
    if (got is None or got != st.finished.get("sha256") or err or not isinstance(doc, dict)
            or doc.get("predicateType") != RUN_RESULT_KIND):
        sys.stderr.write("PR #%d is open, but the run-result envelope %s cannot be revised "
                         "(changed or unreadable); it stays the run's result\n" % (number, old))
        return
    pred = doc["predicate"]
    then = _dt.datetime.strptime(pred["generatedAtTime"], "%Y-%m-%dT%H:%M:%SZ").replace(
        tzinfo=_dt.timezone.utc)
    # Strictly later than the envelope it replaces, so a reader that takes the newest
    # run-result by generatedAtTime never ties with it.
    now = max(CC.utc_now(), then + _dt.timedelta(seconds=1))
    payload = dict(pred["payload"], pr={"number": number},
                   replaces={"id": pred["id"], "path": _rel(st, old), "sha256": got})
    statement = {
        "_type": doc["_type"], "subject": doc["subject"], "predicateType": RUN_RESULT_KIND,
        "predicate": {
            "skillContract": pred["skillContract"], "id": CC.new_id(RUN_RESULT_KIND, now),
            "wasAttributedTo": {"skill": CONDUCTOR_SKILL, "version": CONDUCTOR_VERSION},
            "generatedAtTime": now.strftime("%Y-%m-%dT%H:%M:%SZ"),
            "wasRevisionOf": pred["id"], "payload": payload,
            "assertions": pred["assertions"]}}
    viol = CC.check_statement(statement)
    if viol:
        for n, detail in viol:
            sys.stderr.write("FAIL: C%d: %s\n" % (n, detail))
        sys.stderr.write("PR #%d is open, but its run-result envelope would be invalid; "
                         "%s stays the run's result\n" % (number, old))
        return
    path = CC.write_envelope(st.root, statement)
    eid = statement["predicate"]["id"]
    st.finished.update(envelope=path, id=eid, sha256=CC.sha256_file(path), superseded=old,
                       pr_number=number)
    st.log("pr_result", id=eid, envelope=_rel(st, path), pr=number, replaces=pred["id"])
    print("PR: %d %s" % (number, path))


# watch's wait for the run lock. A timer tick must never hang: a lock held longer means
# another conductor command is running right now, which is a live run.
WATCH_LOCK_TIMEOUT = 5


def _idle_min(st):
    """Minutes since the last complete log event (a huge number when there is none)."""
    last = st.last_event()
    try:
        at = _dt.datetime.strptime(last["at"], "%Y-%m-%dT%H:%M:%SZ").replace(
            tzinfo=_dt.timezone.utc)
    except (TypeError, KeyError, ValueError):
        return 10 ** 6
    idle = (_now() - at).total_seconds() / 60
    if idle < 0:
        # a stamp in the future (a clock step): judge by when the log was last written,
        # rather than suppress re-entry until the clock catches up
        try:
            idle = max(0.0, (_now().timestamp() - os.stat(st.log_path).st_mtime) / 60)
        except OSError:
            idle = 0.0
    return idle


def _reentry_block(root, plan_rel):
    """The valid reentry block, defaults filled in, of the grant that pins this run's plan
    (`plan_rel`, root-relative), or None. Grants coexist (D9): another plan's grant, or a
    release grant, never enables this run's re-entry, so there is no fallback to the
    newest grant. Whether the grant covers the run at all is the gate's call, not this one's."""
    path = CC.grant_for_subject(root, plan_rel)
    doc, err = CC.load_envelope(path) if path else (None, ["no grant"])
    pred = (doc or {}).get("predicate") if isinstance(doc, dict) else None
    pay = pred.get("payload") if isinstance(pred, dict) else None
    block = pay.get("reentry") if isinstance(pay, dict) else None
    if err or not block or CC.reentry_problems(block):
        return None
    return dict(CC.REENTRY_DEFAULTS, **block)


def cmd_watch(args):
    """One re-entry check (spec: scheduled re-entry, section 3). Prints exactly one
    REENTRY: line and exits 0 or 2, whatever goes wrong.

    watch takes the run lock itself, for at most WATCH_LOCK_TIMEOUT seconds, and never
    renews the lease: it is a timer, not a driver.

    A timer names its run (--run). When that run is missing or finished, or a newer
    run has started under the root, the run's timer is removed and watch prints
    `REENTRY: done` (missing or finished) or `REENTRY: superseded` (not the newest):
    an abandoned run's timer never outlives it. Without --run, watch checks the newest
    run, as before."""
    root = os.path.abspath(args.root)
    d = current_run(root)
    if getattr(args, "run", None) is not None:
        try:
            gone = _watch_named_run(root, args.run, d)
        except (OSError, ValueError) as e:
            sys.stderr.write("watch: %s: %s\n" % (e.__class__.__name__, e))
            print("REENTRY: failed")
            return 2
        if gone:
            print("REENTRY: %s" % gone)
            return 0
    if d is None:
        print("REENTRY: no-run")
        return 0
    try:
        with R.run_lock(d, timeout=WATCH_LOCK_TIMEOUT):
            try:
                return _watch_locked(root, d)
            except Exception as e:  # noqa: BLE001  the one-line contract is binding
                sys.stderr.write("watch: %s: %s\n" % (e.__class__.__name__, e))
                print("REENTRY: failed")
                return 2
    except R.RunLocked:
        print("REENTRY: live")  # another conductor command is running right now
        return 0
    except OSError as e:  # the lock file itself cannot be opened
        sys.stderr.write("watch: cannot take the run lock in %s: %s\n" % (d, e))
        print("REENTRY: failed")
        return 2


def _watch_named_run(root, run_id, newest):
    """None when run_id is the newest run under root (watch goes on as usual); else
    removes run_id's timer and returns the word to print: "done" for a missing or
    finished run, "superseded" for an unfinished run a newer one replaced. Raises
    ValueError for a malformed run id (nothing is touched) and OSError when the
    timer cannot be removed."""
    d = run_dir(root, run_id)  # ValueError on anything that is not a run id
    if newest is not None and os.path.realpath(newest) == os.path.realpath(d):
        return None
    word = "done"
    if os.path.isfile(os.path.join(d, STATE_FILE)):
        try:
            finished = bool(State.load(os.path.join(d, STATE_FILE)).finished)
        except StateError:
            finished = False
        word = "done" if finished else "superseded"
    import reentry_timer as T  # noqa: E402  (same dir; imported only when needed)
    T.uninstall(run_id)
    return word


def _watch_locked(root, d):
    try:
        st = State.load(os.path.join(d, STATE_FILE))
    except StateError as e:
        sys.stderr.write("cannot read the run state in %s: %s\n" % (d, e))
        print("REENTRY: failed")
        return 2
    block = _reentry_block(root, plan_subject(st))
    rc, last = gate(root, "local_reversible", plan_subject(st))
    covered, _ = gate_line(rc, last)  # the judgment every gate makes; nothing is logged
    worktrees = [t["worktree"] for t in st.tasks.values()
                 if t.get("status") in ACTIVE and t.get("worktree")]
    if st.verification and any(t.get("status") in ACTIVE for t in st.tasks.values()):
        # Under the evidence gate a verifier writes its records to the evidence dir and
        # its run state to .verify-run, both in the root, never in the worktree: a
        # session waiting on a long verifier is as live as one waiting on an executor.
        worktrees += [os.path.join(root, st.verification.get("evidence_dir")
                                   or DEFAULT_EVIDENCE_DIR),
                      os.path.join(root, ".verify-run")]
    stall =(block or CC.REENTRY_DEFAULTS)["stall_min"]
    old_lease = R.read_lease(d)
    live = R.lease_live(d, old_lease, stall, worktrees)
    # an attempt is logged before its spawn (ok null) and again with its outcome: count n
    count = len({e.get("n") for e in st.events() if e.get("event") == "reentry"})
    reason = (st.stopped or {}).get("reason")
    verdict = R.decide(bool(st.finished), reason, covered, block, live, _idle_min(st), count)
    if verdict == "done":
        import reentry_timer as T  # noqa: E402  (same dir; imported only when needed)
        T.uninstall(st.run_id)
    if verdict == "exhausted" and reason != "reentry_exhausted":
        extra = {"previous": reason} if st.stopped else {}
        _record_stop(st, "reentry_exhausted", quiet=True,
                     detail="max_reentries=%d" % block["max_reentries"], **extra)
    if verdict != "start":
        print("REENTRY: %s" % verdict)
        return 0
    return _start_agent(root, d, st, block, count + 1, old_lease)


def _start_agent(root, d, st, block, n, old_lease):
    """Log the attempt, spawn, lease, log the outcome -- in that order, so an attempt
    that cannot be counted never starts, and an agent that cannot be leased is killed.
    Either way at most one agent drives the run, and every started one counts."""
    # the log records the argv with {prompt} left unexpanded: the prompt never reaches it
    shown = [root if a == "{root}" else a for a in block["agent_cmd"]]
    try:
        st.log("reentry", n=n, ok=None, argv=shown, replaced=old_lease)
    except (OSError, ValueError) as e:
        sys.stderr.write("watch: cannot log the attempt: %s\n" % e)
        print("REENTRY: failed")
        return 2
    argv = R.expand_agent_cmd(block["agent_cmd"], root)
    try:
        pid = R.spawn(argv, root, os.path.join(d, "reentry-%d.log" % n), n)
    except (OSError, ValueError, TypeError) as e:
        st.log("reentry", n=n, ok=False, error=str(e))
        print("REENTRY: failed")
        return 2
    try:
        R.set_reentry_lease(d, n, pid)
    except Exception:  # noqa: BLE001  an unleased agent must not keep running
        with contextlib.suppress(Exception):
            os.killpg(pid, signal.SIGKILL)
        st.log("reentry", n=n, ok=False, pid=pid, error="lease write failed")
        print("REENTRY: failed")
        return 2
    st.log("reentry", n=n, ok=True, pid=pid)
    print("REENTRY: started %d pid=%d" % (n, pid))
    return 0


# Phase 2 R7 (docs/factory/2026-12-16-software-factory-phase2-spec.md): a timer must not
# pin a plugin version. A plugin install lives at <...>/plugins/cache/<marketplace>/
# <plugin>/<version>/, and an update installs a new version folder and can remove the old
# one, so a timer whose argv names the version folder breaks or keeps the old code. When
# this file runs from such a folder, the timer runs a launcher instead: `python -I -c
# TIMER_LAUNCH <plugin folder> <path inside it> <args>`. Each run it takes the newest installed
# version that holds the same file (numeric order, so 0.10.0 is newer than 0.9.0), prints
# `LAUNCH: <version>` and execs it; with none it exits non-zero with a STOP line. Outside a
# plugin install (a repo checkout or an `npx skills` copy) the argv is direct, as before.
# The launcher text has no %, quote-free shell words and no newline, so a crontab line, a
# systemd ExecStart and a launchd plist all carry it unchanged.
TIMER_PLUGIN_CACHE = re.compile(r"^(?P<base>.+[/\\]plugins[/\\]cache[/\\][^/\\]+[/\\][^/\\]+)"
                          r"[/\\](?P<ver>[^/\\]+)[/\\](?P<rel>.+)$")
TIMER_LAUNCH = ("import os,sys;b,r=sys.argv[1],sys.argv[2];"
          "c=[d for d in (os.listdir(b) if os.path.isdir(b) else []) "
          "if os.path.isfile(os.path.join(b,d,r))];"
          "k=lambda v:[int(x) if x.isdigit() else -1 for x in v.split('.')];"
          "c or sys.exit('STOP: launcher found no installed version of '+r+' under '+b);"
          "v=max(c,key=k);print('LAUNCH: '+v,flush=True);"
          "os.execv(sys.executable,[sys.executable,os.path.join(b,v,r)]+sys.argv[3:])")


def launch_argv(script, rest):
    """The argv a timer runs for `script` with `rest`: direct, or through TIMER_LAUNCH when
    `script` sits in a versioned plugin folder (R7)."""
    script = os.path.abspath(script)
    m = TIMER_PLUGIN_CACHE.match(script)
    if m is None:
        return [os.path.abspath(sys.executable), script] + list(rest)
    return [os.path.abspath(sys.executable), "-I", "-c", TIMER_LAUNCH, m.group("base"),
            m.group("rel")] + list(rest)


def watch_argv(root, run_id):
    """The absolute argv a timer runs: this interpreter, this conductor.py (or the R7
    launcher when it runs from a versioned plugin folder), watch, for run_id. A timer runs
    with no working directory to rely on, so every path in this argv is absolute; --run
    lets a superseded run's timer remove itself."""
    return launch_argv(__file__, ["watch", "--root", os.path.abspath(root), "--run", run_id])


def cmd_reentry(args):
    """reentry install|uninstall|status: the run's watch timer (install needs the grant's
    reentry block and a COVERED local_reversible gate).

    An ASK gate on install is logged and printed (_gate_logged) but never stops the
    run: only watch's own stall logic decides that. Any OSError from T.install (an
    unsupported platform, or a loader that failed) is reported as REENTRY: failed;
    T.install has already removed whatever files it wrote, and no install event is
    logged. status and uninstall report the same way on an OSError from T (a swept
    kind that failed, e.g. a cron read error) -- never a traceback."""
    import reentry_timer as T  # noqa: E402  (same dir; imported only when needed)
    root = os.path.abspath(args.root)
    st = _load_current(root)
    if st is None:
        return 2
    if args.action == "status":
        try:
            timer_line = ", ".join(T.installed(st.run_id)) or "none"
            last = next((e for e in reversed(st.events()) if e.get("event") == "reentry"), None)
        except OSError as e:
            sys.stderr.write("%s\n" % e)
            print("REENTRY: failed")
            return 2
        print("REENTRY: timer %s" % timer_line)
        print("REENTRY: lease %s" % json.dumps(R.read_lease(st.dir), sort_keys=True))
        print("REENTRY: count %d" % len({e.get("n") for e in st.events()
                                         if e.get("event") == "reentry"}))
        print("REENTRY: last %s" % (json.dumps(last, sort_keys=True, separators=(",", ":"))
                                    if last else "none"))
        return 0
    if args.action == "uninstall":
        try:
            T.uninstall(st.run_id)
        except OSError as e:
            sys.stderr.write("%s\n" % e)
            print("REENTRY: failed")
            return 2
        st.log("reentry_timer", action="uninstall")
        print("REENTRY: uninstalled")
        return 0
    block = _reentry_block(root, plan_subject(st))
    if block is None:
        print("REENTRY: disabled")
        return 3
    ok, _line = _gate_logged(st, "local_reversible")  # prints GATE: ...; never stops the run
    if not ok:
        return 3
    # the timer's own PATH is minimal (launchd: /usr/bin:/bin:/usr/sbin:/sbin, cron:
    # /usr/bin:/bin): the agent, the plan's tools and their python3 need this one
    path = os.environ.get("PATH") or os.defpath
    try:
        T.install(st.run_id, watch_argv(root, st.run_id), block["interval_min"], path=path)
    except OSError as e:
        sys.stderr.write("%s\n" % e)
        print("REENTRY: failed")
        return 2
    st.log("reentry_timer", action="install", interval_min=block["interval_min"], path=path)
    print("REENTRY: installed every %d min" % block["interval_min"])
    return 0


def main(argv=None):
    p = argparse.ArgumentParser(prog="conductor.py")
    sub = p.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("init")
    s.add_argument("--plan", required=True)
    s.add_argument("--root", default=".")
    s.add_argument("--budget", default=None)
    s.add_argument("--agents", default=None)
    s.set_defaults(fn=cmd_init)
    s = sub.add_parser("gate")
    s.add_argument("--action", required=True, choices=CC.ACTION_CLASSES)
    s.add_argument("--root", default=".")
    s.set_defaults(fn=cmd_gate)
    s = sub.add_parser("next")
    s.add_argument("--root", default=".")
    s.add_argument("--max", type=_positive_int, default=None)
    s.set_defaults(fn=cmd_next)
    for name, fn in (("status", cmd_status), ("resume", cmd_resume)):
        s = sub.add_parser(name)
        s.add_argument("--root", default=".")
        s.set_defaults(fn=fn)
    s = sub.add_parser("watch")
    s.add_argument("--root", default=".")
    s.add_argument("--run", default=None)
    s.set_defaults(fn=cmd_watch, no_lock=True)  # takes the lock itself; never renews the lease
    s = sub.add_parser("reentry")
    s.add_argument("action", choices=("install", "uninstall", "status"))
    s.add_argument("--root", default=".")
    s.set_defaults(fn=cmd_reentry)
    s = sub.add_parser("trail")
    s.add_argument("--root", default=".")
    s.add_argument("--out", default=None)
    s.set_defaults(fn=cmd_trail)
    s = sub.add_parser("finish")
    s.add_argument("--root", default=".")
    s.add_argument("--push-cmd", default=None)
    s.add_argument("--pr-cmd", default=None)
    s.add_argument("--retry-remote", action="store_true")
    s.set_defaults(fn=cmd_finish)
    s = sub.add_parser("brief")
    s.add_argument("kind", choices=("reviewer", "verifier"))
    s.add_argument("task")
    s.add_argument("--plan", required=True)
    s.add_argument("--base", required=True)
    s.add_argument("--head", default="HEAD")
    s.add_argument("--root", default=".")
    s.set_defaults(fn=cmd_brief, no_lock=True)  # reads only: no run, no lock, no lease
    s = sub.add_parser("usage")
    s.add_argument("task", nargs="?", default=None)
    s.add_argument("--root", default=".")
    s.add_argument("--tokens", type=_tokens_arg, default=None)
    s.add_argument("--usd", type=_usd_arg, default=None)
    s.add_argument("--source", default=None)
    s.add_argument("--file", default=None)
    s.add_argument("--dispatch", type=_dispatch_arg, default=None)
    s.add_argument("--unknown", action="store_true")
    s.add_argument("--by", default=None)
    s.set_defaults(fn=cmd_usage)
    s = sub.add_parser("owner")
    s.add_argument("task")
    s.add_argument("--root", default=".")
    s.add_argument("--owner", required=True)
    s.set_defaults(fn=cmd_owner)
    for name, fn in (("start", cmd_start), ("verify", cmd_verify), ("review", cmd_review),
                     ("evidence", cmd_evidence), ("merge", cmd_merge), ("park", cmd_park),
                     ("decision", cmd_decision)):
        s = sub.add_parser(name)
        s.add_argument("task")
        s.add_argument("--root", default=".")
        if name == "start":
            s.add_argument("--owner", default=None)
            s.add_argument("--owner-later", action="store_true")
        if name == "review":
            s.add_argument("--verdict", required=True, choices=("pass", "fail"))
            s.add_argument("--detail", default="")
            s.add_argument("--reviewer", default=None)
        if name == "evidence":
            s.add_argument("--verifier", default=None)
        if name == "park":
            s.add_argument("--reason", required=True)
        if name == "decision":
            s.add_argument("--question", required=True)
        s.set_defaults(fn=fn)
    try:
        args = p.parse_args(argv)
    except SystemExit as e:
        return 2 if e.code else 0
    if args.cmd == "init" or getattr(args, "no_lock", False):
        return args.fn(args)
    d = current_run(os.path.abspath(args.root))
    if d is None:
        return args.fn(args)
    # Every command on a run holds its lock, so two drivers (a session and a scheduled
    # re-entry) never interleave writes to state.json or the log, then renews the lease.
    try:
        with R.run_lock(d):
            rc = args.fn(args)
            _renew_lease(d)
            return rc
    except R.RunLocked:
        sys.stderr.write("run locked: another conductor command holds %s\n"
                         % os.path.join(d, R.LOCK_FILE))
        return 2


def _renew_lease(run_dir):
    """Renew the run's lease. A failed lease write never turns a command's outcome into
    a traceback: the lease is a liveness hint, and state.json is the record."""
    try:
        R.renew_lease(run_dir)
    except OSError as e:
        sys.stderr.write("warning: cannot renew the lease in %s: %s\n" % (run_dir, e))


if __name__ == "__main__":
    sys.exit(main())
