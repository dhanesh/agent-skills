# postmortem-ontology: a post-mortem names the ontology rule that broke or was missing

- id: postmortem-ontology
- proven: no
- anchors: bug-autopsy/assets/postmortem_lint.py, bug-autopsy/references/postmortem-template.md, bug-autopsy/references/five-whys.md, spec-first-planning/assets/spec_lint.py

## What it is

**Status: planned (ontology-step run).** After the change, a post-mortem has a
`## Ontology` section with exactly one bullet:

- `- Broke: <INV id or TERM name> (<path>)`: the rule that the incident broke;
- `- Missing: <a TERM, VARSET or INV bullet>`: a proposed rule, in the spec-first-planning
  ontology grammar;
- `- None: <4|5> — <reason>`: no rule applies, because the cause was an external standard
  or contract (4) or an ordinary bug (5).

`postmortem_lint.py` checks the form. A post-mortem with no `## Ontology` section gets a
`WARN` line and still passes. `ontology_proposals.py <dir>` lists each `Missing:` bullet
with its post-mortem path, and writes nothing. The grammar module in bug-autopsy is a
byte-identical copy of the one in spec-first-planning.

## How to reach it

- `python3 bug-autopsy/assets/postmortem_lint.py <file>`. Last line:
  `POSTMORTEM_LINT: PASS|FAIL (<k>/<n> checks)`.
- `python3 bug-autopsy/assets/ontology_proposals.py <dir>`. One `PROPOSAL: <path>: <bullet>`
  line per `Missing:` bullet.

## Drive it

Build each fixture from a post-mortem that passes the lint today: the bug-autopsy eval
and tests hold such fixtures. Copy one to `$I/pm-base.md`, then make one copy per case:

```sh
I="$WT/.verify-run/$INSTANCE"; mkdir -p "$I/pm"
# pm/valid.md      : base + "## Ontology" + "- Missing: INV1: a delivery id is unique per delivery (terms: Delivery; kind: identity; reqs: R1)"
# pm/bad-missing.md: base + "## Ontology" + "- Missing: this is not a bullet in the grammar"
# pm/bad-none.md   : base + "## Ontology" + "- None: 3 — reason"
# pm/two.md        : base + "## Ontology" + a Broke bullet and a None: 5 bullet
# pm/absent.md     : base, unchanged
for f in valid bad-missing bad-none two absent; do
  python3 "$SKILL/scripts/drive.py" capture --instance "$INSTANCE" --name pm-$f -- \
    python3 bug-autopsy/assets/postmortem_lint.py "$I/pm/$f.md"
done
python3 "$SKILL/scripts/drive.py" capture --instance "$INSTANCE" --name pm-proposals -- \
  python3 bug-autopsy/assets/ontology_proposals.py "$I/pm"
python3 "$SKILL/scripts/drive.py" capture --instance "$INSTANCE" --name pm-vendored -- \
  cmp bug-autopsy/assets/ontology_grammar.py spec-first-planning/assets/ontology_grammar.py
```

Expected observations:

- `pm-valid`: exit 0, PASS. `pm-bad-missing`, `pm-bad-none`, `pm-two`: exit non-zero,
  FAIL, with a line that names the Ontology section.
- `pm-absent`: exit 0, PASS, and a `WARN` line that names the missing Ontology section.
- `pm-proposals`: exactly one `PROPOSAL:` line, naming `valid.md`. A hash of every file
  under `$I/pm` before and after the run is the same.
- `pm-vendored`: exit 0 and no output.

Before the change (dry run on `0ca31a8`): `postmortem_lint.py` has no Ontology check.
A post-mortem with `- None: 3` in an Ontology section gets no Ontology line, and the
verdict depends only on the other sections. `ontology_proposals.py` and the bug-autopsy
grammar copy do not exist.

## Proof

The five lint captures show that the form is enforced and that a missing section only
warns. The proposals capture shows that the tool lists proposals and writes nothing. The
`cmp` capture shows that the two grammar copies are the same.

## Gotchas

- The base post-mortem MUST pass the lint before the Ontology section is added, or a FAIL
  can come from another section. Check `pm-absent` first.
- `proven: no` stays until the recipe is driven with SHA-bound evidence.
