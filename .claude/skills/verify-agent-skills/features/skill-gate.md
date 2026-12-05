# skill-gate: run a touched skill's own gate and the PP-5 check before its merge

- id: skill-gate
- proven: no
- anchors: agent-ready-rails, ai-migration-operating-model, base-in-reality, bug-autopsy, clean-code, context-hygiene-kit, crafting-self-prompting-loops, factory-conductor, factory-pipeline, feynman-walkthrough, growth-review, idea-validation, incident-watch, jev-agent-setup, knowledge-gardener, mockstar-mock, okf-site-kit, ops-intake, release-conductor, repo2skill, security-posture-audit, spec-first-planning, starlight-handbook-kit, test-safety-net, tmux-agent-herdr-lite, verification-skill-forge, verifier-installer, world-model-ledger

## What it is

Every top-level folder with a `SKILL.md` is a skill. `make gate-skill SKILL=<dir>` runs
that skill's checks: structure, leaks, the playbook, the metadata standard, asset paths,
its unit suites and its outcome eval. The playbook's PP-5 check only advises, so
`gate-skill` passes with a new unreasoned absolute in it, while `make ab-validate` marks
the same sentence WORSE after the merge. This feature closes both gaps before a merge.
It is anchored at every skill folder, so the evidence gate derives it for any task whose
diff touches a skill.

## How to reach it

From the repo root at the head under test: `make gate-skill SKILL=<dir>` and
`sh scripts/gates/prompting-playbook.sh <dir>`.

## Drive it

Set the base first: the base ref your brief names (the run branch).

```sh
I="$WT/.verify-run/$INSTANCE"; mkdir -p "$I"
BASE="<the base ref of your brief>"
MB=$(git merge-base "$BASE" HEAD)
SKILLS=$(git diff --name-only "$MB" HEAD | cut -d/ -f1 | sort -u | while read d; do [ -f "$d/SKILL.md" ] && echo "$d"; done)
echo "touched skills: $SKILLS"
```

For each skill `S` in `$SKILLS`:

```sh
python3 "$SKILL/scripts/drive.py" capture --instance "$INSTANCE" --name gate-skill-$S -- make gate-skill SKILL=$S
mkdir -p "$I/base-$S"; git archive "$MB" "$S" scripts/gates | tar -x -C "$I/base-$S"
(cd "$I/base-$S" && sh scripts/gates/prompting-playbook.sh "$S" 2>&1) | grep 'PP-5 unreasoned' | sed 's/^.*SKILL\.md:[0-9]*: //' | sort > "$I/pp5-base-$S.txt"
sh scripts/gates/prompting-playbook.sh "$S" 2>&1 | grep 'PP-5 unreasoned' | sed 's/^.*SKILL\.md:[0-9]*: //' | sort > "$I/pp5-head-$S.txt"
python3 "$SKILL/scripts/drive.py" capture --instance "$INSTANCE" --name pp5-new-$S -- sh -c 'n=$(comm -13 "$1" "$2" | tee /dev/stderr | wc -l); [ "$n" -eq 0 ]' _ "$I/pp5-base-$S.txt" "$I/pp5-head-$S.txt"
```

Expect exit 0 from `gate-skill-<S>` and from `pp5-new-<S>`; exit 1 from `pp5-new-<S>`
means a new PP-5 line, and it prints that line.

A skill folder that the base does not hold (a new skill) has an empty base file, so every
PP-5 line at its head counts as new.

## Proof

- `gate-skill-<S>` exits 0 and prints `GATE_RESULT: PASS` for each touched skill.
- `pp5-new-<S>` exits 0 for each touched skill: no PP-5 line at the head whose text, after
  the file and line number, is missing at the base. A non-zero exit fails the task; quote
  the new lines it printed.
- When `$SKILLS` is empty, record `skipped: skill-gate, no skill folder touched`.

## Gotchas

- Compare the text without the line number: an edit above a PP-5 line moves its number,
  and the line is not new.
- `make gate-skill` runs the skill's eval, which can take a minute or two.
- Probe of 2026-12-05: T7's head 07c9dc0 of the bench-and-briefs run has one new PP-5 line
  against its parent a1107bb, and the T10 repair e2b25ba has none against dfd16d0.
