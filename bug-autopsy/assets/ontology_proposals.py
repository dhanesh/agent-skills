#!/usr/bin/env python3
"""List the open ontology proposals in a folder of bug-autopsy post-mortems.

Usage: python3 ontology_proposals.py <dir>

A post-mortem proposes a new ontology rule with a `- Missing: <TERM, VARSET or
INV bullet>` line in its `## Ontology` section. bug-autopsy does not write to
docs/ontology.md: the proposal stays in the post-mortem, and only the ontology
owner copies it into docs/ontology.md. This tool is how the owner finds them.

It walks <dir> recursively for `*.md` files, in sorted path order, and prints:

  PROPOSAL: <path>: <bullet text>   one line per Missing: bullet that parses
  SKIP: <path>: <reason>            a Missing: bullet that does not parse, or a
                                    .md file that cannot be read, so that
                                    nothing is lost without a word

<path> is the file path relative to <dir>, with `/` separators. A file with no
`## Ontology` section, or with no Missing: bullet in it, prints nothing. The
section and bullet parsing are postmortem_lint.py's own, so the two tools
cannot disagree on what a Missing: bullet is.

Read-only: files are opened for reading, nothing is written, and bytecode
writes are off so that importing the sibling modules leaves no __pycache__.
Exit 0 when the walk finishes (zero proposals is still 0); exit 2 on a bad
argument. Stdlib-only, offline, deterministic.
"""

import sys

sys.dont_write_bytecode = True  # before the sibling imports: write no __pycache__

import os  # noqa: E402
import re  # noqa: E402

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import postmortem_lint as pml  # noqa: E402

USAGE = "usage: ontology_proposals.py <dir>"


def _markdown_files(root):
    """Sorted paths (relative to root, '/' separators) of every *.md under root."""
    found = []
    for dirpath, dirnames, filenames in os.walk(root):
        dirnames.sort()
        for name in filenames:
            if name.lower().endswith(".md"):
                rel = os.path.relpath(os.path.join(dirpath, name), root)
                found.append(rel.replace(os.sep, "/"))
    return sorted(found)


def proposals_in_text(text):
    """(kind, text) pairs for each Missing: bullet in the `## Ontology` section.

    kind is "PROPOSAL" (text = the bullet after `Missing: `) or "SKIP"
    (text = why the bullet does not parse)."""
    body = pml._find(pml._sections(pml._visible_lines(text)), pml.ONTOLOGY_SECTION)
    if body is None:
        return []
    out = []
    for n, line in body:
        if not pml.BULLET_RE.match(line):
            continue
        bullet = " ".join(re.sub(r"^\s*[-*+]\s+", "", line).split())
        m = pml._VERDICT_RE.match(bullet)
        if not m or m.group(1).lower() != "missing":
            continue
        rest = m.group(2).strip()
        error = pml._check_missing(rest)
        if error:
            out.append(("SKIP", "line %d: %s" % (n, error)))
        else:
            out.append(("PROPOSAL", rest))
    return out


def run(root):
    for rel in _markdown_files(root):
        try:
            with open(os.path.join(root, rel), encoding="utf-8") as f:
                text = f.read()
        except (OSError, UnicodeDecodeError) as exc:
            print("SKIP: %s: cannot read it as UTF-8 text (%s); fix or remove the "
                  "file, then run again" % (rel, exc))
            continue
        for kind, detail in proposals_in_text(text):
            print("%s: %s: %s" % (kind, rel, detail))
    return 0


def main(argv):
    if len(argv) != 2:
        print("%s\nGive one folder of post-mortems to search." % USAGE, file=sys.stderr)
        return 2
    root = argv[1]
    if not os.path.isdir(root):
        print("ontology_proposals: %r is not a directory. Give the folder that holds "
              "the post-mortems (for example docs/knowledge)." % root, file=sys.stderr)
        return 2
    return run(root)


if __name__ == "__main__":
    sys.exit(main(sys.argv))
