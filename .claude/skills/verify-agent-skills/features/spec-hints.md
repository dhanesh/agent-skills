# spec-hints: lint a spec and compile it into a task plan

- id: spec-hints
- proven: a6fe65645bf97894f1bd8e7d8dbab9f5042722f2
- anchors: spec-first-planning/assets/spec_lint.py, spec-first-planning/assets/spec_to_tasks.py, spec-first-planning/references/spec-format.md, spec-first-planning/assets/schemas/task-plan.v1.json
- cells: InstalledCopy.older x lint, InstalledCopy.current x lint, InstalledCopy.unknown x lint, InstalledCopy.older x unattended, InstalledCopy.current x unattended, InstalledCopy.unknown x unattended

## What it is

A planner runs `spec_lint.py` on a spec to check that every requirement is testable and
traceable, then `spec_to_tasks.py --json` to compile it into a task plan whose tasks carry
the requirement's hints as task fields. The field names differ from the hint names:

| Hint on the requirement | Task field |
|---|---|
| `[where: ...]` | `where` (list of paths) |
| `[feature: ...]` | `features` (list of feature ids) |
| `[proof: ...]` | `predicate` (string) |
| `[after: R<n>, ...]` or `[parallel-safe]` | `independence` (list of task ids, or the string `parallel-safe`) |
| `[tier: ...]`, `[contract: ...]` (only when the spec uses them) | `min_tier`, `clauses` |

## How to reach it

`python3 spec-first-planning/assets/spec_lint.py [--converged|--unattended] <spec.md>` and
`python3 spec-first-planning/assets/spec_to_tasks.py <spec.md> [--json|--waves|--envelope <root>]`.

## Drive it

The commands below drive the repository's proof-tiers spec. To prove the feature on a
different spec, put that spec's path in place of the `docs/factory/...` path. Run from
`$WT`, because `drive.py capture` runs the command from `$WT` and the paths are relative:

```sh
python3 "$SKILL/scripts/drive.py" capture --instance "$INSTANCE" --name sh-lint -- \
  python3 spec-first-planning/assets/spec_lint.py --unattended docs/factory/2026-10-22-proof-tiered-verification-spec.md
python3 "$SKILL/scripts/drive.py" capture --instance "$INSTANCE" --name sh-plan -- \
  python3 spec-first-planning/assets/spec_to_tasks.py --json docs/factory/2026-10-22-proof-tiered-verification-spec.md
```

Expect exit 1 from `sh-lint`: the two checked-rule lines ``FAIL: D9 cites `tier-below-required`, found in tracked code (factory-conductor/assets/conductor.py), with no [checked: <argv>] hint; add one after its source: a command that shows the claim holds, run with forge.py gate-plan --time --cmd`` and ``FAIL: D11 cites `external_body`, found in tracked code (factory-conductor/assets/conductor.py), with no [checked: <argv>] hint; add one after its source: a command that shows the claim holds, run with forge.py gate-plan --time --cmd``, one
`WARN: spec has no '## Ontology' section — ...` line (the
proof-tiers spec has no such section) and `LINT_RESULT: FAIL (2 issue(s), mode=unattended)`.
Expect exit 0 from `sh-plan`: a JSON object
with `tasks`, `coverage` and `uncovered`. Every task carries `features`, `predicate` and
`independence`, `coverage` maps every requirement to a task, and `uncovered` is `[]`. No
title keeps a hint (`[where:`, `[feature:`, `[proof:`, `[after:`, `[parallel-safe]`).
A title can still contain square brackets that are part of the requirement text (in the
proof-tiers spec, T1 and T9 do), so check for the hint prefixes, not for any `[`.

### The lone-tier case

Lint refuses a `[tier: ...]` hint with no `[contract: ...]` hint, and a clause number
of 0 or with a leading zero. To drive it, copy the proof-tiers spec to a scratch file
under the instance directory, then add `[tier: property]` to the end of the R2 line.
Do not edit the tracked spec. Then lint the copy:

```sh
cp docs/factory/2026-10-22-proof-tiered-verification-spec.md "$WT/.verify-run/$INSTANCE/lone-tier.md"
python3 - "$WT/.verify-run/$INSTANCE/lone-tier.md" <<'PY'
import re, sys
p = sys.argv[1]
s = open(p, encoding="utf-8").read()
s = re.sub(r"(?m)^(- R2: .*)$", r"\1 [tier: property]", s, count=1)
open(p, "w", encoding="utf-8").write(s)
PY
python3 "$SKILL/scripts/drive.py" capture --instance "$INSTANCE" --name sh-lone-tier -- \
  python3 spec-first-planning/assets/spec_lint.py --unattended ".verify-run/$INSTANCE/lone-tier.md"
```

Expect exit 1, the line `FAIL: R2 has a [tier: ...] hint but no [contract: ...] hint`
and `LINT_RESULT: FAIL`. Add ` [contract: notes-create:C0]` after the tier and lint
again: expect exit 1 and `FAIL: R2 [contract: ...] has a malformed entry
'notes-create:C0'`. Change `C0` to `C1` (`sh-lone-tier-c1`): expect exit 1, only the same two checked-rule
lines as `sh-lint` and `LINT_RESULT: FAIL (2 issue(s), mode=unattended)`. If R2
already has a tier or contract hint, pick a requirement that has neither.

### The ontology section and its cells

`spec_lint.py` checks a `## Ontology` section (rules O1 to O6, grammar in
`spec-first-planning/references/spec-format.md`), and `spec_to_tasks.py` gives each task
whose requirement carries `[covers: ...]` a `cells` list. Copy the ontology step's own
spec to the instance folder as `onto.md` and build four fixture specs from it:
`onto-gap.md`, `onto-na.md`, `onto-none.md` and `onto-bad.md`. Do not edit the tracked
spec. The script puts a `## Ontology` section just before `## Requirements` and, for the
gap and NA specs, appends the covers hint to the end of the `- R1:` line:

```sh
I="$WT/.verify-run/$INSTANCE"
cp docs/factory/2026-12-02-domain-ontology-step-spec.md "$I/onto.md"
grep -c '^## Ontology$' "$I/onto.md"
python3 - "$I" <<'PY'
import re, sys
d = sys.argv[1]
base = open(d + "/onto.md", encoding="utf-8").read()
def make(name, section, covers):
    s = base.replace("\n## Requirements\n", "\n## Ontology\n\n" + section + "\n## Requirements\n", 1)
    if covers:
        s = re.sub(r"(?m)^(- R1: .*)$", lambda m: m.group(1) + " " + covers, s, count=1)
    open("%s/%s" % (d, name), "w", encoding="utf-8").write(s)
gap = ("- TERM Backend: a storage engine (identity: n/a)\n"
       "- TERM Surface: where order is observed (identity: n/a)\n"
       "- VARSET Backend: memory, file over listing, reopen\n")
cov = "[covers: Backend.memory x listing, Backend.memory x reopen, Backend.file x listing]"
make("onto-gap.md", gap, cov)                                  # Backend.file x reopen left out
make("onto-na.md", gap + "- NA Backend.file x reopen: reason\n", cov)
make("onto-none.md", "- none\n", "")
make("onto-bad.md", "- TERM Backend a storage engine\n", "")   # no ':' and no identity field
PY
for c in gap na bad; do
  python3 "$SKILL/scripts/drive.py" capture --instance "$INSTANCE" --name "sh-onto-$c" -- \
    python3 spec-first-planning/assets/spec_lint.py "$I/onto-$c.md"
done
python3 "$SKILL/scripts/drive.py" capture --instance "$INSTANCE" --name sh-onto-none -- \
  python3 spec-first-planning/assets/spec_lint.py --unattended "$I/onto-none.md"
python3 "$SKILL/scripts/drive.py" capture --instance "$INSTANCE" --name sh-onto-absent -- \
  python3 spec-first-planning/assets/spec_lint.py --unattended "$I/onto.md"
python3 "$SKILL/scripts/drive.py" capture --instance "$INSTANCE" --name sh-onto-plan -- \
  python3 spec-first-planning/assets/spec_to_tasks.py --json "$I/onto-na.md"
python3 - "$I/captures/sh-onto-plan.json" <<'PY'
import json, sys
plan = json.loads(json.load(open(sys.argv[1]))["stdout"])
for t in plan["tasks"]:
    if "cells" in t:
        print(t["id"], t["cells"], "[covers:" in t["title"], t["verify"][-80:])
PY
```

The `grep -c` prints `0`: the step's spec names `## Ontology` only inside its prose, so
check for the heading with `^## Ontology$`, never with a substring match. Then:

- `sh-onto-gap`: exit 1, `FAIL: O3: cell 'Backend.file x reopen' is not covered and not
  marked NA — ...` and `LINT_RESULT: FAIL (1 issue(s), mode=light)`.
- `sh-onto-na`: exit 0 and `LINT_RESULT: PASS (16 requirement(s), 20 acceptance criteria, mode=light)`.
- `sh-onto-bad`: exit 1, `FAIL: O1: Ontology bullet 'TERM Backend a storage engine': is
  malformed ...` and `LINT_RESULT: FAIL (1 issue(s), mode=light)`.
- `sh-onto-none`: exit 1, the two checked-rule lines ``FAIL: D18 cites `ontology_proposals.py`, found in tracked code (bug-autopsy/assets/ontology_proposals.py), with no [checked: <argv>] hint; add one after its source: a command that shows the claim holds, run with forge.py gate-plan --time --cmd`` and ``FAIL: D22 cites `missing-call`, `phantom-call`, `diagram-drift`, `readme-drift`, found in tracked code (scripts/test_skill_audit.py), with no [checked: <argv>] hint; add one after its source: a command that shows the claim holds, run with forge.py gate-plan --time --cmd``, and
  `LINT_RESULT: FAIL (2 issue(s), mode=unattended)`, with no `WARN` line.
- `sh-onto-absent`: exit 1, the same two checked-rule lines, one
  `WARN: spec has no '## Ontology' section — ...` line and
  `LINT_RESULT: FAIL (2 issue(s), mode=unattended)`.
- `sh-onto-plan`: exit 0. The script after it prints one line only, for `T1`: its
  `cells` are `['Backend.memory x listing', 'Backend.memory x reopen', 'Backend.file x listing']`
  (canonical cells, single spaces, hint order), `False` (its title holds no `[covers:`),
  and its `verify` text ends with
  `Covers: Backend.memory x listing, Backend.memory x reopen, Backend.file x listing.`
  No other task has a `cells` key. Do not check every title for `[covers:`: the titles of
  T2, T3, T5, T6 and T7 hold that text because those requirements quote the hint.

`--ontology` and `- USE` imports are driven in `grant-check.md` ("Ontology import").

### Installed-skill staleness (staged: feedback-fixes R1)

`spec_lint.py` compares each installed skill whose frontmatter name matches a top-level
skill directory of the spec's repository on its default branch (`origin/main`, else
`main`). It reads installed skills from `SPEC_LINT_SKILL_ROOTS` when that variable is
set. Build the fixture repository `sf`: one `main` commit with `demo-skill/SKILL.md` at
2.10.0, a tracked `demo-skill/assets/tool.py` that defines `parse_cell`, a test file that
pins `"2.10.0"` and the proof-tiers spec as `docs/spec.md`. Then put an installed copy at
2.9.0 under `$I/installed`. The R3 and R4 steps below reuse this fixture:

```sh
I="$WT/.verify-run/$INSTANCE"; S="$I/sf"
mkdir -p "$S/demo-skill/assets" "$S/docs" "$I/installed/demo-skill"
printf -- '---\nname: demo-skill\ndescription: fixture\nmetadata:\n  version: 2.10.0\n---\n' > "$S/demo-skill/SKILL.md"
printf 'def parse_cell(text):\n    return text\n' > "$S/demo-skill/assets/tool.py"
printf 'assert "2.10.0" == "2.10.0"\n' > "$S/demo-skill/assets/test_tool.py"
printf -- '---\nname: demo-skill\ndescription: fixture\nmetadata:\n  version: 2.9.0\n---\n' > "$I/installed/demo-skill/SKILL.md"
cp docs/factory/2026-10-22-proof-tiered-verification-spec.md "$S/docs/spec.md"
git -C "$S" init -q -b main
git -C "$S" -c user.name=fx -c user.email=fx@example.invalid add -A
git -C "$S" -c user.name=fx -c user.email=fx@example.invalid -c commit.gpgsign=false commit -qm base
git -C "$S" checkout -q -b factory/run
python3 "$SKILL/scripts/drive.py" capture --instance "$INSTANCE" --name sf-stale-lint -- \
  env SPEC_LINT_SKILL_ROOTS="$I/installed" \
  python3 spec-first-planning/assets/spec_lint.py --unattended "$S/docs/spec.md"
```

`sf-stale-lint` exits 1 with a FAIL that holds `STALE: demo-skill installed 2.9.0 at
<path under $I/installed> is older than main 2.10.0; reinstall it from the repository`.
Run the same lint without `--unattended` (`sf-stale-light`): the `STALE:` line prints and
the exit is 0. With `SPEC_LINT_SKILL_ROOTS=""` (`sf-stale-off`, `--unattended`) the check
is off. Then the unknown case: build `sf-nomain`, a copy of `sf` with one commit on
`factory/run` and no `main` branch, and lint it with the 2.9.0 copy still installed:

```sh
N="$I/sf-nomain"
mkdir -p "$N/demo-skill" "$N/docs"
cp "$S/demo-skill/SKILL.md" "$N/demo-skill/SKILL.md"; cp "$S/docs/spec.md" "$N/docs/spec.md"
git -C "$N" init -q -b factory/run
git -C "$N" -c user.name=fx -c user.email=fx@example.invalid add -A
git -C "$N" -c user.name=fx -c user.email=fx@example.invalid -c commit.gpgsign=false commit -qm base
python3 "$SKILL/scripts/drive.py" capture --instance "$INSTANCE" --name sf-stale-noref -- \
  env SPEC_LINT_SKILL_ROOTS="$I/installed" \
  python3 spec-first-planning/assets/spec_lint.py --unattended "$N/docs/spec.md"
```

`sf-stale-noref` exits 0 with one `NOTE:` line for the unknown comparison, no `STALE:`
line and no finding: an unknown comparison never refuses. Last, copy a 2.10.0
`SKILL.md` into `$I/installed/demo-skill` and lint `sf` again with `--unattended`
(`sf-stale-current`): no `STALE:` line and `LINT_RESULT: PASS`. Before R1: `sf-stale-lint`
and `sf-stale-noref` each exit 0 with no `STALE:` and no `NOTE:` line, only the
`## Ontology` WARN and `LINT_RESULT: PASS (12 requirement(s), 17 acceptance criteria,
mode=unattended)`.

### A decision that cites code (staged: feedback-fixes R3)

On the `sf` fixture, write two copies of its spec, `checked-none.md` and
`checked-cmd.md`, each with one extra decision just before `- D2:` that cites the
tracked function `parse_cell`. The second copy ends the decision with
`[checked: {python} demo-skill/assets/tool.py]` after its source:

```sh
python3 - "$S/docs" <<'PY'
import sys
d = sys.argv[1]
base = open(d + "/spec.md", encoding="utf-8").read()
for name, tail in (("checked-none.md", ""),
                   ("checked-cmd.md", " [checked: {python} demo-skill/assets/tool.py]")):
    i = base.index("\n- D2: ")
    s = base[:i] + "\n- D99: Which parser reads a cell? -> `parse_cell` reads it as written. (source: agent)" + tail + base[i:]
    open("%s/%s" % (d, name), "w", encoding="utf-8").write(s)
PY
for c in none cmd; do
  python3 "$SKILL/scripts/drive.py" capture --instance "$INSTANCE" --name "sf-checked-$c" -- \
    python3 spec-first-planning/assets/spec_lint.py --unattended "$S/docs/checked-$c.md"
done
```

`sf-checked-none` exits 1 with a FAIL that names `D99` and `parse_cell`. `sf-checked-cmd`
exits 0 with `LINT_RESULT: PASS`. Before R3: `sf-checked-none` exits 0
(`LINT_RESULT: PASS`), and `sf-checked-cmd` exits 1 with `FAIL: Decisions bullet is not
'- D<n>: <question> -> <answer> (source: <where>)': 'D99: ...'`, because the hint is not
yet part of the decision grammar.

### A version bump with a pin outside every where list (staged: feedback-fixes R4)

On the `sf` fixture, write `bump.md`: the spec with a requirement R13 that bumps
`demo-skill` to 2.11.0, and its criterion. `demo-skill/assets/test_tool.py` still pins
`"2.10.0"` and is in no where list:

```sh
python3 - "$S/docs/spec.md" "$S/docs/bump.md" <<'PY'
import re, sys
s = open(sys.argv[1], encoding="utf-8").read()
s = s.replace("\n## Acceptance criteria\n", "\n- R13: `demo-skill/SKILL.md` must carry version 2.11.0. [where: demo-skill/SKILL.md] [feature: spec-hints] [proof: an agent reads demo-skill/SKILL.md and sees 2.11.0] [parallel-safe]\n\n## Acceptance criteria\n", 1)
s = re.sub(r"(?m)^(- R12: .*\[cmd: make ab-validate\])$", lambda m: m.group(1) + "\n- R13: SKILL.md says 2.11.0. [cmd: {python} demo-skill/assets/test_tool.py]", s, count=1)
open(sys.argv[2], "w", encoding="utf-8").write(s)
PY
python3 "$SKILL/scripts/drive.py" capture --instance "$INSTANCE" --name sf-bump -- \
  python3 spec-first-planning/assets/spec_lint.py --unattended "$S/docs/bump.md"
```

`sf-bump` exits 1 with a FAIL that names `R13`, `2.10.0` and
`demo-skill/assets/test_tool.py`. Add that file to R13's where list and lint again
(`sf-bump-listed`): exit 0. Set `demo-skill/SKILL.md` to 2.11.0 and lint the first
`bump.md` again (`sf-bump-done`): no version-pin finding. Before R4: `sf-bump` exits 0
with `LINT_RESULT: PASS (13 requirement(s), 18 acceptance criteria, mode=unattended)`.

Expected results of sh-lint, sh-lone-tier-c1, sh-onto-none and sh-onto-absent changed for the checked rule (owner ruling 2026-12-03, feedback-fixes run, T3).

## Proof

The lint capture's result line and the plan capture's task fields. Neither command writes
a tracked or untracked project file; `--envelope <root>` is the one form that writes,
under `<root>/.skill-contract/envelopes/`. Python can write ignored `__pycache__/` files.

Do not use `git status --short` alone as the side-effect proof. An envelope from an
earlier `--envelope` run, or a change to `.git/info/exclude`, changes its output without
any action from these commands. Instead, touch a marker file, run both commands again,
and list the files that are newer than the marker:

```sh
touch "$WT/.verify-run/$INSTANCE/marker"
python3 spec-first-planning/assets/spec_lint.py --unattended docs/factory/2026-10-22-proof-tiered-verification-spec.md
python3 spec-first-planning/assets/spec_to_tasks.py --json docs/factory/2026-10-22-proof-tiered-verification-spec.md >/dev/null
find "$WT" -path "$WT/.git" -prune -o -newer "$WT/.verify-run/$INSTANCE/marker" -print \
  | grep -v "/.verify-run/" > "$WT/.verify-run/$INSTANCE/newer-files.txt"
```

Expect only `__pycache__` entries. Give `newer-files.txt` to `record` as an extra
`--artifact` (the flag can be repeated), together with both captures.

## Gotchas

- `spec_to_tasks.py` prints `TASKS_RESULT:` and exits non-zero when a requirement has no
  criterion; read the coverage lines, not just the exit code.
- A spec with no new hints must compile byte-identically before and after a change (O1).
