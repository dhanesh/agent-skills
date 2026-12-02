#!/usr/bin/env python3
"""Deterministic structural linter for bug-autopsy post-mortems.

Usage: python3 postmortem_lint.py <postmortem.md>

Structural checks (any failure -> non-zero exit):
  - every required section is present as a `## ` heading and non-empty.
    Heading match is a case-insensitive prefix, so "## Root cause (the whys
    chain)" satisfies the required "Root cause" section.
  - Timeline: at least one entry, and every entry carries a timestamp
    (a YYYY-MM-DD date, optionally with HH:MM[:SS], or a bare HH:MM time).
    Entries are bullet lines; a markdown table is also accepted (the header
    row and separator row are not counted as entries).
  - Root cause: the whys chain is at least 3 "Why ...?" levels deep.
  - Prevention: at least one `- [ ]` / `- [x]` checkbox item, and every
    bullet in the section is checkbox-style — an item you cannot phrase as
    a tickable box is not actionable and checkable.
  - Ontology (only when a `## Ontology` section exists): exactly one bullet,
    one of `- Broke: <INV id or TERM name> (<path>)`, `- Missing: <a TERM,
    VARSET or INV bullet that ontology_grammar.py parses>` or `- None: <4|5>
    — <reason>` (an ASCII "-" or "--" also works as the dash). Form only:
    the lint does not open the file that a Broke: bullet names.

Warnings (reported, never fail the run):
  - blame-y phrasing ("human error", "should have known", ...). A blameless
    post-mortem names systemic causes, not people; each warning is a prompt
    to reframe, left to judgment because quoted text can be legitimate.
  - no `## Ontology` section: one WARN line. A post-mortem written before
    the section existed still passes.

Fenced code blocks are ignored entirely, so example snippets can contain
headings or bullets without confusing the linter.

Output protocol: one `LINT: <name> - PASS|FAIL (<detail>)` line per check,
`WARN: ...` lines for advisories, and a final
`POSTMORTEM_LINT: PASS (n/n checks)` or `POSTMORTEM_LINT: FAIL (k/n checks)`.
Exit 0 iff every structural check passed. Stdlib-only, offline, deterministic.
"""

import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ontology_grammar  # noqa: E402  (vendored byte-for-byte from spec-first-planning)

REQUIRED_SECTIONS = (
    "Summary",
    "Impact",
    "Timeline",
    "Root cause",
    "Contributing factors",
    "Fix",
    "Prevention",
    "Links",
)

HEADING_RE = re.compile(r"^##\s+(.+?)\s*$")
FENCE_RE = re.compile(r"^\s*(```|~~~)")
TIMESTAMP_RE = re.compile(
    r"\d{4}-\d{2}-\d{2}(?:[ T]\d{1,2}:\d{2}(?::\d{2})?)?"  # date [+ time]
    r"|(?<![\d:])\d{1,2}:\d{2}(?::\d{2})?(?![\d:])"  # bare clock time
)
WHY_RE = re.compile(r"^\s*(?:[-*+]\s+|\d+[.)]\s+)?[*_]*\s*why\b", re.IGNORECASE)
BULLET_RE = re.compile(r"^\s*[-*+]\s+\S")
CHECKBOX_RE = re.compile(r"^\s*[-*+]\s+\[(?: |x|X)\]\s+\S")
TABLE_ROW_RE = re.compile(r"^\s*\|.+\|\s*$")
TABLE_SEP_RE = re.compile(r"^\s*\|[\s:|-]+\|\s*$")
# Evidence markers. SKILL.md's deliverable promises an "evidence-cited" write-up
# where every timeline entry and every why cites `file:line`, a commit sha, a CI
# run or an issue link — but the linter only ever checked that the sections were
# present and non-empty, so a post-mortem whose every why read "Because of a
# thing." scored a clean 11/11. These are what make the claim checkable.
EVIDENCE_RE = re.compile(
    r"(?:[\w./+-]+\.[A-Za-z0-9]{1,8}:\d+"      # path/to/file.py:14
    r"|\b[0-9a-f]{7,40}\b"                       # commit sha
    r"|https?://\S+"                              # CI run, issue, dashboard
    r"|#\d+"                                      # issue / PR reference
    r"|\bPR\s*#?\d+|\bissue\s*#?\d+"
    r"|\b(?:run|build|job|pipeline)\s*#?\d+)",
    re.IGNORECASE)
# A DECLARED BASIS also counts. The requirement is that the author says what
# backs the statement — not that a commit sha exists for every line. An entry
# reconstructed rather than recorded may say so, and a systemic conclusion may
# name itself as one; both are honest, and both beat tempting an author to
# invent a plausible sha to satisfy a linter. What fails is an assertion with
# no stated basis at all ("Because of a thing.") — and, per the null-value
# guard below, an assertion wearing an `evidence:`/`systemic:` label with
# nothing behind it ("evidence: none"). A PASS here means a basis was
# *stated*, never that it is *true* — a free-text "evidence: trust me" still
# passes, by design (see SKILL.md).
#
# Null/placeholder values that must NOT satisfy the label below. Matching is
# case-insensitive and ignores whitespace and punctuation: "N/A", "n / a.",
# "(none)" and "---" all normalize the same way (stripped to letters/digits,
# or to nothing at all for a bare "-"/"?"). An unfilled template placeholder
# ("<commit sha / file:line>") is checked separately, before that stripping,
# since its angle brackets are what identify it.
#
# Two shapes of null word, checked differently (review round 1, I2):
#   - DEFERRAL words (tbd/todo/unknown/na/-/?) are rejected as the FIRST
#     normalized token, filler or not: "tbd — later" and "unknown yet" are
#     still a deferred answer with padding on it, not a citation.
#   - ABSENCE words (none/null/nil/missing/empty) are rejected only as the
#     WHOLE value, because they can legitimately start a real, checkable
#     claim: "none found in logs after grep of app.log" is evidence of an
#     absence, not an unstated basis, and "Nonesuch.py:12" merely starts
#     with those letters.
#   - "n" is a deferral token because the captured value stops at the first
#     ".", so "n.a." / "N. A." reach this check as a bare "n" (final review).
#     Dropping "." as a terminator instead would let "none. Later text"
#     through as a non-null whole value, so the token list is the fix.
_NULL_FIRST_TOKENS = frozenset(("tbd", "todo", "unknown", "na", "n"))
_NULL_WHOLE_VALUES = frozenset(("none", "null", "nil", "missing", "empty"))

# Text captured after an `evidence:`/`systemic:` label, up to the next
# closing punctuation or end of line.
_LABELED_VALUE_RE = re.compile(
    r"\b(?:evidence|systemic)\s*[:=]\s*(?P<value>.*?)(?=[).;,]|$)",
    re.IGNORECASE)


def _normalize_token(s):
    """Lowercase, then drop everything but letters and digits."""
    return re.sub(r"[^a-z0-9]+", "", s.lower())


def _is_stated_value(value):
    """True if `value` (text captured after an evidence:/systemic: label) is
    a real, stated basis — not empty, not a null word (deferral as its
    first token, or absence as the whole value — see the comment above
    _NULL_FIRST_TOKENS), and not an unfilled `<...>` template placeholder."""
    v = value.strip()
    if not v:
        return False
    if v.startswith("<") and v.endswith(">"):
        return False  # unfilled template placeholder
    first_norm = _normalize_token(v.split(None, 1)[0])
    if not first_norm or first_norm in _NULL_FIRST_TOKENS:
        return False  # bare "-"/"?"/"--", or a deferral word with filler
    if _normalize_token(v) in _NULL_WHOLE_VALUES:
        return False  # the ENTIRE value is an absence word, no real claim
    return True


def _has_labeled_basis(line):
    """True if `line` carries an evidence:/systemic: label whose value is
    real, stated text. `evidence: none`/`TBD`/an unfilled `<...>` no longer
    counts — see _is_stated_value."""
    return any(_is_stated_value(m.group("value"))
               for m in _LABELED_VALUE_RE.finditer(line))


# The rest of the "declared basis" escape hatch: markers that don't carry a
# label/value pair, so the null-value guard above doesn't apply to them.
OTHER_INFERENCE_RE = re.compile(
    r"(?:\binferen(?:ce|ces)\b|\binferred\b"
    r"|\bno artifact\b|\bunrecorded\b"
    r"|\bper\s+(?:the\s+)?(?:log|logs|transcript|report)\b)",
    re.IGNORECASE)


def _has_basis(line):
    """True if `line` cites an artifact (EVIDENCE_RE), a real evidence:/
    systemic: value, or an inference/unrecorded marker."""
    return bool(EVIDENCE_RE.search(line) or _has_labeled_basis(line)
                or OTHER_INFERENCE_RE.search(line))


OWNER_RE = re.compile(r"(?:@[\w.-]+|\bowner\s*[:=]|\bowned by\b)", re.IGNORECASE)
BLAME_RE = re.compile(
    r"human error|should have known|careless|negligen\w*|operator error"
    r"|to blame|at fault|fault of",
    re.IGNORECASE,
)


def _visible_lines(text):
    """(lineno, line) pairs with fenced code blocks removed."""
    out = []
    in_fence = False
    for lineno, line in enumerate(text.splitlines(), 1):
        if FENCE_RE.match(line):
            in_fence = not in_fence
            continue
        if not in_fence:
            out.append((lineno, line))
    return out


def _sections(vlines):
    """Ordered (title, body) pairs; body is a list of (lineno, line)."""
    sections = []
    body = None
    for lineno, line in vlines:
        m = HEADING_RE.match(line)
        if m:
            body = []
            sections.append((m.group(1), body))
        elif body is not None:
            body.append((lineno, line))
    return sections


def _find(sections, name):
    want = name.lower()
    for title, body in sections:
        if title.lower().startswith(want):
            return body
    return None


ONTOLOGY_SECTION = ontology_grammar.SECTION  # "Ontology"
ONTOLOGY_CHECK = "ontology: one Broke/Missing/None bullet in `## Ontology`"
_VERDICT_RE = re.compile(r"^(broke|missing|none)\s*:\s*(.*)$", re.IGNORECASE)
_BROKE_RE = re.compile(r"^(\S+)\s*\(\s*(.*?)\s*\)$")
_INV_ID_RE = re.compile(r"INV[1-9][0-9]*")
# "<4|5> <dash> <reason>": an em dash, an en dash, "--" or "-" all separate.
_NONE_RE = re.compile(r"^(\S+?)\s*(?:\u2014|\u2013|--|-)\s*(.*)$")
_MISSING_KINDS = ("term", "varset", "inv")
_ONTOLOGY_FORMS = ("`- Broke: <INV id or TERM name> (<spec or docs/ontology.md path>)`, "
                   "`- Missing: <a TERM, VARSET or INV bullet>` or "
                   "`- None: <4|5> \u2014 <reason>`")


def _placeholder(text):
    """True if `text` is still an unfilled `<...>` template placeholder."""
    t = text.strip()
    return t.startswith("<") and t.endswith(">")


def _check_broke(rest):
    m = _BROKE_RE.match(rest)
    if not m or not m.group(2):
        return ("Broke: bullet is malformed: write `- Broke: <INV id or TERM "
                "name> (<spec or docs/ontology.md path>)`")
    name = m.group(1)
    if not (_INV_ID_RE.fullmatch(name) or ontology_grammar.NAME_RE.fullmatch(name)):
        return ("Broke: names %r, which is not an INV<n> id or a TERM name "
                "(a letter, then letters, digits, '_' or '-')" % name)
    if _placeholder(m.group(2)):
        return "Broke: path is an unfilled placeholder: name the spec or docs/ontology.md file"
    return None


def _check_missing(rest):
    if not rest.strip():
        return "Missing: bullet is empty: write a TERM, VARSET or INV bullet after `Missing: `"
    entry, errors = ontology_grammar.parse_bullet(rest)
    if errors:
        return ("Missing: bullet does not parse with the ontology grammar: %s "
                "(keep the whole bullet on one line: the lint reads only the bullet "
                "line, so a wrapped bullet loses its end)" % errors[0])
    if entry is None or entry["kind"] not in _MISSING_KINDS:
        return ("Missing: proposes a %s bullet; propose a TERM, VARSET or INV bullet "
                "instead" % (entry["kind"].upper() if entry else "unknown"))
    return None


def _check_none(rest):
    m = _NONE_RE.match(rest)
    if not m:
        return ("None: bullet is malformed: write `- None: <4|5> \u2014 <reason>` "
                "(4 = external standard or third-party contract, 5 = ordinary bug; "
                "see references/five-whys.md)")
    category, reason = m.group(1), m.group(2).strip()
    if category not in ("4", "5"):
        return ("None: names category %r; only 4 (external standard or third-party "
                "contract) or 5 (ordinary bug) mean no ontology rule applies; for "
                "categories 1-3 write a Broke: or Missing: bullet instead" % category)
    if not reason or _placeholder(reason):
        return "None: %s has no reason: say in one line why no ontology rule applies" % category
    return None


def _check_ontology(body):
    """(ok, detail) for a present `## Ontology` section body."""
    bullets = [(n, line) for n, line in body if BULLET_RE.match(line)]
    if len(bullets) != 1:
        return False, ("`## %s` holds %d bullets; keep exactly one of %s"
                       % (ONTOLOGY_SECTION, len(bullets), _ONTOLOGY_FORMS))
    n, line = bullets[0]
    text = " ".join(re.sub(r"^\s*[-*+]\s+", "", line).split())
    m = _VERDICT_RE.match(text)
    if not m:
        return False, ("`## %s` bullet on line %d is not Broke:, Missing: or None:; "
                       "write one of %s" % (ONTOLOGY_SECTION, n, _ONTOLOGY_FORMS))
    label, rest = m.group(1).lower(), m.group(2).strip()
    error = {"broke": _check_broke, "missing": _check_missing,
             "none": _check_none}[label](rest)
    if error:
        return False, "`## %s` line %d: %s" % (ONTOLOGY_SECTION, n, error)
    return True, "%s: verdict on line %d" % (label.capitalize(), n)


def ontology_warnings(text):
    """Advisory WARN lines, never a lint failure: exactly one when the
    post-mortem has no `## Ontology` section. A hard fail would break every
    post-mortem written before the section existed."""
    if _find(_sections(_visible_lines(text)), ONTOLOGY_SECTION) is not None:
        return []
    return ["post-mortem has no `## %s` section - add one bullet: %s"
            % (ONTOLOGY_SECTION, _ONTOLOGY_FORMS)]


def lint_text(text):
    """Return (checks, warnings).

    checks   -> list of (name, ok, detail) structural results
    warnings -> list of (lineno, phrase) blame-y phrasing advisories
    """
    checks = []
    warnings = []
    vlines = _visible_lines(text)
    sections = _sections(vlines)

    found = {}
    for name in REQUIRED_SECTIONS:
        body = _find(sections, name)
        if body is None:
            checks.append(("section: %s" % name, False,
                           "missing `## %s` heading" % name))
            continue
        found[name] = body
        nonempty = any(line.strip() for _, line in body)
        checks.append(("section: %s" % name, nonempty,
                       "" if nonempty else "heading present but body is empty"))

    # Timeline: entries exist and every entry carries a timestamp.
    tl_name = "timeline: every entry timestamped"
    if "Timeline" not in found:
        checks.append((tl_name, False, "no Timeline section to check"))
    else:
        body = found["Timeline"]
        entries = [(n, line) for n, line in body if BULLET_RE.match(line)]
        if not entries:
            rows = [(n, line) for n, line in body
                    if TABLE_ROW_RE.match(line) and not TABLE_SEP_RE.match(line)]
            entries = rows[1:]  # first data-less row is the table header
        if not entries:
            checks.append((tl_name, False,
                           "no entries (use `- <timestamp> - <event>` bullets)"))
        else:
            missing = [n for n, line in entries if not TIMESTAMP_RE.search(line)]
            detail = "%d/%d entries timestamped" % (
                len(entries) - len(missing), len(entries))
            if missing:
                detail += "; missing on line(s) %s" % ", ".join(
                    str(n) for n in missing)
            checks.append((tl_name, not missing, detail))

    # Root cause: the whys chain is at least 3 levels deep.
    why_name = "root cause: why chain >= 3 levels"
    if "Root cause" not in found:
        checks.append((why_name, False, "no Root cause section to check"))
    else:
        whys = [n for n, line in found["Root cause"] if WHY_RE.match(line)]
        checks.append((why_name, len(whys) >= 3,
                       "%d why level(s) found" % len(whys)))

    # Prevention: checkbox-style actionable items only.
    prev_name = "prevention: checkbox-style actionable items"
    if "Prevention" not in found:
        checks.append((prev_name, False, "no Prevention section to check"))
    else:
        bullets = [(n, line) for n, line in found["Prevention"]
                   if BULLET_RE.match(line)]
        boxes = [n for n, line in bullets if CHECKBOX_RE.match(line)]
        plain = [n for n, line in bullets if not CHECKBOX_RE.match(line)]
        if not boxes:
            checks.append((prev_name, False,
                           "no checkbox items (use `- [ ] <action>`)"))
        elif plain:
            checks.append((prev_name, False,
                           "non-checkbox bullet(s) on line(s) %s" % ", ".join(
                               str(n) for n in plain)))
        else:
            checks.append((prev_name, True, "%d actionable item(s)" % len(boxes)))

    # Evidence: every timeline entry cites an artifact (or is marked an inference).
    ev_name = "timeline: every entry cites evidence"
    if "Timeline" not in found:
        checks.append((ev_name, False, "no Timeline section to check"))
    else:
        body = found["Timeline"]
        entries = [(n, line) for n, line in body if BULLET_RE.match(line)]
        if not entries:
            rows = [(n, line) for n, line in body
                    if TABLE_ROW_RE.match(line) and not TABLE_SEP_RE.match(line)]
            entries = rows[1:]
        if not entries:
            checks.append((ev_name, False, "no entries to check"))
        else:
            bare = [n for n, line in entries
                    if not _has_basis(line)]
            detail = "%d/%d entries cite evidence" % (
                len(entries) - len(bare), len(entries))
            if bare:
                detail += ("; uncited on line(s) %s (add file:line, a commit sha, "
                           "a CI/issue link, or mark it `(inference)`)"
                           % ", ".join(str(n) for n in bare))
            checks.append((ev_name, not bare, detail))

    # Evidence: each why level is backed, not just asserted.
    wev_name = "root cause: every why cites evidence"
    if "Root cause" not in found:
        checks.append((wev_name, False, "no Root cause section to check"))
    else:
        whys = [(n, line) for n, line in found["Root cause"] if WHY_RE.match(line)]
        if not whys:
            checks.append((wev_name, False, "no why levels to check"))
        else:
            bare = [n for n, line in whys
                    if not _has_basis(line)]
            detail = "%d/%d why levels cite evidence" % (len(whys) - len(bare), len(whys))
            if bare:
                detail += ("; uncited on line(s) %s"
                           % ", ".join(str(n) for n in bare))
            checks.append((wev_name, not bare, detail))

    # Fix: names the commit / test / CI run that verifies it (SKILL.md step 5).
    fix_name = "fix: names a verifying commit, test, or CI run"
    if "Fix" not in found:
        checks.append((fix_name, False, "no Fix section to check"))
    else:
        joined = " ".join(line for _, line in found["Fix"])
        ok = bool(EVIDENCE_RE.search(joined))
        checks.append((fix_name, ok,
                       "" if ok else "no commit sha, file:line, test id or CI link found"))

    # Prevention: each item carries an owner AND a completion check.
    own_name = "prevention: every item has an owner"
    if "Prevention" not in found:
        checks.append((own_name, False, "no Prevention section to check"))
    else:
        boxes = [(n, line) for n, line in found["Prevention"]
                 if CHECKBOX_RE.match(line)]
        if not boxes:
            checks.append((own_name, False, "no checkbox items to check"))
        else:
            bare = [n for n, line in boxes if not OWNER_RE.search(line)]
            detail = "%d/%d items have an owner" % (len(boxes) - len(bare), len(boxes))
            if bare:
                detail += ("; missing on line(s) %s (add `@owner` or `owner:`)"
                           % ", ".join(str(n) for n in bare))
            checks.append((own_name, not bare, detail))

    # Ontology: checked only when the section exists (absent -> one WARN,
    # see ontology_warnings).
    onto = _find(sections, ONTOLOGY_SECTION)
    if onto is not None:
        ok, detail = _check_ontology(onto)
        checks.append((ONTOLOGY_CHECK, ok, detail))

    # Blameless advisory: warn, never fail.
    for lineno, line in vlines:
        m = BLAME_RE.search(line)
        if m:
            warnings.append((lineno, m.group(0)))

    return checks, warnings


def run(path):
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
    except OSError as exc:
        print("POSTMORTEM_LINT: FAIL (cannot read %s: %s)" % (path, exc))
        return 2
    checks, warnings = lint_text(text)
    for name, ok, detail in checks:
        suffix = " (%s)" % detail if detail else ""
        print("LINT: %s - %s%s" % (name, "PASS" if ok else "FAIL", suffix))
    for lineno, phrase in warnings:
        print("WARN: blame-y phrasing on line %d: %r "
              "- name the systemic cause, not a person" % (lineno, phrase))
    for warn in ontology_warnings(text):
        print("WARN: %s" % warn)
    passed = sum(1 for _, ok, _ in checks if ok)
    total = len(checks)
    verdict = "PASS" if passed == total else "FAIL"
    print("POSTMORTEM_LINT: %s (%d/%d checks)" % (verdict, passed, total))
    return 0 if passed == total else 1


def main(argv):
    if len(argv) != 2:
        print("usage: postmortem_lint.py <postmortem.md>", file=sys.stderr)
        return 2
    return run(argv[1])


if __name__ == "__main__":
    sys.exit(main(sys.argv))
