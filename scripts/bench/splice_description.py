#!/usr/bin/env python3
"""Replace the frontmatter description of a SKILL.md with new text.

    splice_description.py <SKILL.md> <description file>   rewrite the file in place
    splice_description.py --get <SKILL.md>                print the current description

The description is written back as a folded block (`description: >-`, two-space indent,
lines of at most 96 characters), the form the repo's skills use. The new text must be
plain prose of 1 to 1024 characters (the Agent Skills limit) with no blank line, no `---`
line and no HTML comment. Stdlib only. Exit 0 on success, 1 when the text is refused, 2
when the file has no frontmatter description.
"""
import re
import sys
import textwrap

LIMIT = 1024
BLOCK_RE = re.compile(r"(?ms)\A(---\n.*?^)(description:[^\n]*\n(?:[ \t]+[^\n]*\n|\n(?=[ \t]))*)(.*?^---\n)")


class Refused(Exception):
    pass


def current(text):
    m = BLOCK_RE.match(text)
    if not m:
        raise LookupError("no frontmatter description")
    block = m.group(2)
    head, _, rest = block.partition("\n")
    value = head.split(":", 1)[1].strip()
    if value in (">-", ">", "|", "|-"):
        return " ".join(line.strip() for line in rest.splitlines() if line.strip())
    return value.strip("\"'")


def check(desc):
    desc = " ".join(desc.split())
    if not desc:
        raise Refused("the description is empty")
    if len(desc) > LIMIT:
        raise Refused("the description has %d characters; the limit is %d" % (len(desc), LIMIT))
    if "<!--" in desc or "---" in desc.split():
        raise Refused("the description holds an HTML comment or a `---` line")
    return desc


def splice(text, desc):
    m = BLOCK_RE.match(text)
    if not m:
        raise LookupError("no frontmatter description")
    desc = check(desc)
    lines = textwrap.wrap(desc, width=94, break_long_words=False, break_on_hyphens=False)
    block = "description: >-\n" + "".join("  %s\n" % line for line in lines)
    return m.group(1) + block + m.group(3) + text[m.end():]


def main(argv):
    try:
        if len(argv) == 2 and argv[0] == "--get":
            print(current(open(argv[1], encoding="utf-8").read()))
            return 0
        if len(argv) != 2:
            print(__doc__.strip().splitlines()[2], file=sys.stderr)
            return 2
        path, src = argv
        text = open(path, encoding="utf-8").read()
        new = splice(text, open(src, encoding="utf-8").read())
        if current(new) != check(open(src, encoding="utf-8").read()):
            raise Refused("the spliced description does not read back the same")
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(new)
        print("SPLICE: %s %d characters" % (path, len(current(new))))
        return 0
    except Refused as exc:
        print("SPLICE_REFUSED: %s" % exc)
        return 1
    except (LookupError, OSError) as exc:
        print("SPLICE_ERROR: %s" % exc, file=sys.stderr)
        return 2


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
