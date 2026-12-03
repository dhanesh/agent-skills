# forge-feature-map: lint a verify skill and read its feature map

- id: forge-feature-map
- proven: 9ebad708af9a37fdb0b81d0d0334f7de37dcc8f3
- anchors: verification-skill-forge/assets/forge.py, verification-skill-forge/references/feature-map.md

## What it is

A user runs `forge.py lint <verify dir>` to check that a generated verify skill and its
feature map are complete: every section filled, every feature file indexed, every anchor
alive. It prints one line per defect and ends with `LINT_RESULT: PASS` or
`LINT_RESULT: FAIL`.

## How to reach it

`python3 verification-skill-forge/assets/forge.py lint <verify dir>` from the repo root.
Other forge subcommands (`detect`, `scaffold`, `vendor`, `coverage`, `seed`, `finding`,
`check-maintain`, `check-proof`) share the file; drive the one a change touches.

To drive `check-proof`, build a Rust fixture with `drive.py fixture stack --lang rust`.
Commit a `src/lib.rs` that adds `#[verifier::external_body]` on one line and `assume(`
on a later line with `drive.py fixture commit --put src/lib.rs=<scratch file>`. Then run
`forge.py check-proof --root <root> --base HEAD~1 --head HEAD`. Expect two `ESCAPE:`
lines in line order, `CHECK_PROOF_RESULT: FAIL` and exit 1. Commit a head that adds only
`prop_assume(` or `kani::assume(`, or a token in a `.md` file: expect
`CHECK_PROOF_RESULT: PASS` and exit 0. The cases are in
`verification-skill-forge/assets/escape_hatch_vectors.json`.

## Drive it

```sh
python3 "$SKILL/scripts/drive.py" fixture verify-skill --instance "$INSTANCE" --name fm
python3 "$SKILL/scripts/drive.py" capture --instance "$INSTANCE" --name fm-lint-pass -- \
  python3 verification-skill-forge/assets/forge.py lint "$WT/.verify-run/$INSTANCE/fm/.claude/skills/verify-notes"
```

Expect exit 0 and stdout ending `LINT_RESULT: PASS`.

Then break the map and drive it again: write a copy of `features/README.md` that drops the
`notes-list` line into a scratch file, apply it with
`drive.py fixture commit --instance "$INSTANCE" --name fm --put .claude/skills/verify-notes/features/README.md=<scratch file>`,
and rerun the lint as `fm-lint-fail`.

```sh
python3 "$SKILL/scripts/drive.py" capture --instance "$INSTANCE" --name fm-lint-fail -- \
  python3 verification-skill-forge/assets/forge.py lint "$WT/.verify-run/$INSTANCE/fm/.claude/skills/verify-notes"
```

Expect exit 1, a line naming `notes-list.md` as not indexed, and `LINT_RESULT: FAIL`.

### Cells in a feature

`forge.py lint` checks each feature's `- cells:` line. Build a second fixture, `ffm`,
and write four copies of its feature files under the instance directory, each with a
`- cells:` line just after the `- anchors:` line. `notes-create` first repeats a cell
(after whitespace is normalised) and `notes-list` first has an entry with no
`<Name>.`. Commit the bad pair, lint, then commit the good pair and lint again:

```sh
I="$WT/.verify-run/$INSTANCE"
python3 "$SKILL/scripts/drive.py" fixture verify-skill --instance "$INSTANCE" --name ffm
F="$I/ffm/.claude/skills/verify-notes/features"; P=.claude/skills/verify-notes/features
sed 's/^- anchors: \(.*\)$/- anchors: \1\n- cells: Backend.file x reopen, Backend.file  x reopen/' "$F/notes-create.md" > "$I/create-cells-bad.md"
sed 's/^- anchors: \(.*\)$/- anchors: \1\n- cells: backend x reopen/' "$F/notes-list.md" > "$I/list-cells-bad.md"
sed 's/^- anchors: \(.*\)$/- anchors: \1\n- cells: Backend.file x reopen/' "$F/notes-create.md" > "$I/create-cells-good.md"
sed 's/^- anchors: \(.*\)$/- anchors: \1\n- cells: Backend.s3 x reopen/' "$F/notes-list.md" > "$I/list-cells-good.md"
python3 "$SKILL/scripts/drive.py" fixture commit --instance "$INSTANCE" --name ffm \
  --put "$P/notes-create.md=$I/create-cells-bad.md" --put "$P/notes-list.md=$I/list-cells-bad.md"
python3 "$SKILL/scripts/drive.py" capture --instance "$INSTANCE" --name ffm-cells-bad -- \
  python3 verification-skill-forge/assets/forge.py lint "$I/ffm/.claude/skills/verify-notes"
python3 "$SKILL/scripts/drive.py" fixture commit --instance "$INSTANCE" --name ffm \
  --put "$P/notes-create.md=$I/create-cells-good.md" --put "$P/notes-list.md=$I/list-cells-good.md"
python3 "$SKILL/scripts/drive.py" capture --instance "$INSTANCE" --name ffm-cells-good -- \
  python3 verification-skill-forge/assets/forge.py lint "$I/ffm/.claude/skills/verify-notes"
```

The `sed` commands use macOS (BSD) `sed`, which writes `\n` in the replacement as a
newline; check with `grep -n cells "$I"/*-cells-*.md` that each file has the line as
line 6. Then:

- `ffm-cells-bad`: exit 1, `FAIL: features/notes-create.md: cells entry 'Backend.file  x
  reopen' is listed twice (as Backend.file x reopen): remove the repeat`, `FAIL:
  features/notes-list.md: cells entry 'backend x reopen' is not a cell: write it as
  '<Name>.<variant> x <surface>'` and `LINT_RESULT: FAIL (2)`.
- `ffm-cells-good`: exit 0 and `LINT_RESULT: PASS`.

## Proof

Both captures: the passing lint on the untouched fixture and the failing lint naming the
defect after one commit. The side effect is the fixture commit (`git -C <fixture> log`
shows two commits); lint itself writes nothing (`git -C <fixture> status --short` is empty
after it).

## Gotchas

- Drive `$WT/verification-skill-forge/assets/forge.py`, never the installed copy under
  `~/.claude/skills`, which is not the code under test.
- The fixture is a copy of the notes-app eval fixture; its vendored `verify_evidence.py`
  must equal the forge's, or lint fails on drift before it reaches your defect.
