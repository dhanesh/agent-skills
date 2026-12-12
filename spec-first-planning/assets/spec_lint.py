#!/usr/bin/env python3
"""spec_lint.py — deterministic linter for spec-first-planning specs.

A spec is a markdown file with the sections defined in
references/spec-template.md. This linter enforces the mechanical half of
"every requirement is falsifiable":

  1. Required sections present and non-empty: Problem, Users, Goals,
     Non-goals, Requirements, Acceptance criteria, Open questions
     (Open questions is required to exist but may be an empty list).
  2. Requirements are bullets with ids R1..Rn, in order, no gaps, no
     duplicates.
  3. Every requirement contains a modal obligation ("must" or "shall").
  4. No vague term (fast, robust, user-friendly, ...) in a requirement
     unless the same requirement carries a metric (a digit, %, or a
     bound like <= / >=).
  5. Every requirement has at least one acceptance criterion referencing
     its id; criteria may not reference unknown ids.
  5a. An optional trailing `[after: Rn, ...]` hint on a requirement: every
      comma-separated token must fully match `R<n>` (no prose, no partial id
      like "R22x", no blank from an empty/trailing comma), every id named must
      be a known requirement, and the after-hints as a whole must not contain
      a cycle (message: "after: hints have a cycle"). spec_to_tasks.py turns a
      clean hint into the derived task's `depends_on`.
  5b. An optional trailing `[cmd: <argv>]` hint on an acceptance criterion
      (keyword case-insensitive): the command that proves it, split with
      shlex. It must end the criterion, parse, be non-empty, and follow the
      skill-contract command rule (C6: {python} rather than an interpreter
      name, a bare program name, no absolute paths, no other placeholders).
      spec_to_tasks.py turns it into the verify step's `command`.
  5g. An optional trailing `[checked: <argv>]` hint on a decision, after its
      `(source: ...)`: the command that shows the decision's claim about existing
      code holds. Every mode accepts it and checks it like 5b (it must end the
      decision, parse, be non-empty and follow C6); a `[checked:` elsewhere in the
      decision outside a code span fails. The checked rule (--unattended, CLI only):
      a decision with no hint that cites, in backticks, a name found with
      `git grep -w -F` in a tracked file of the spec's repository other than the spec
      and other than Markdown fails, and the FAIL line names the decision and the
      cited names. A name is code-shaped: it holds `_` or `.`, a hyphen between two
      letters or digits, or camelCase; it has no whitespace or `/`, does not start with
      `-` and has 3 or more characters. It is searched as a whole word (`git grep -w`),
      by its last dotted part, or whole when that part has fewer than 3 characters. A spec
      outside a git repository gets no finding. Run the command with forge.py
      gate-plan --time --cmd and record its exit code.
      The planned-code note (--unattended, CLI only): a decision with no hint that
      cites, in backticks, a code-shaped name whose search string (the checked rule's
      own string and search) no tracked code holds, and that the text of a requirement
      of the same spec holds as a whole token (no letter, digit, `_` or `-` touches it
      on either side, and it is not part of a dotted name), prints one
      "NOTE: <decision id> cites <names>, which no tracked code holds yet and
      <requirement ids> name; once one is built, the checked rule fails this
      decision: add a [checked: <argv>] that holds after the merge, or write the
      names without backticks" line, names in the decision's order and requirement
      ids in number order. A name never gets both this NOTE and the checked rule's
      FAIL, and the NOTE is not counted as an issue.
  5h. The version-pin rule (--unattended, CLI only): a requirement whose text says
      `SKILL.md` must carry a version, and whose [where: ...] list names a
      `<skill>/SKILL.md`, bumps that skill when the version is newer (numerically per
      dotted part) than the `metadata.version` the SKILL.md holds now. Each file under
      the skill's directory (tracked, or untracked and not ignored; binary files
      skipped) that holds the current version as a quoted string ("2.11.0" or
      '2.11.0'), or as a quoted string with each dot written as `\\.` or `\\\\.`
      ("2\\.11\\.0" or '2\\\\.11\\\\.0', as a regex pin in a test writes it), and is
      in no requirement's where list fails, and the FAIL line names the requirement,
      the version and each file. A target that is not newer, a SKILL.md with no
      version and a spec outside a git repository get no finding. A recipe (a file
      under a `.claude/skills/*/features/` directory) is an owner edit and never
      fails: for each bump, each tracked recipe that holds the current version in
      either pin form or in prose (the plain dotted version with no digit or dot
      before it and no digit, or dot and digit, after it, so 11.0.0 and 1.0.0.1 are
      not 1.0.0 but "version 1.0.0." at a sentence end is), and that contains the
      skill's directory name or sits under `.claude/skills/<skill>/features/` for
      that same directory name, prints one
      "PIN-RECIPE: <file> pins "<old>" for <skill>; recipes are owner edits: ask
      the owner to update it" line, which is not counted as an issue.
  O1. (ontology, 2.9.0) An optional `## Ontology` section holds the single
      bullet `- none`, or TERM, VARSET, NA, INV<n> and STD bullets parsed by
      ontology_grammar.py. A malformed bullet, an INV id gap or duplicate, a
      repeated TERM, VARSET or STD name, or an unknown `kind:` fails in every
      mode. A spec with no section gets one WARN line and still passes.
  O2. (ontology, 2.9.0) When the section is not `- none`, every name in an
      INV's `terms:`, a VARSET, an STD, an NA line or a requirement's
      `[covers: <Name>.<variant> x <surface>, ...]` hint must be a TERM
      (case-sensitive), and every variant and surface an NA line or a hint
      names must be in that name's VARSET. Fails in every mode.
  O3. (ontology, 2.9.0) Every cell `<Name>.<variant> x <surface>` of a VARSET
      must be covered by one or more requirement `[covers: ...]` hints, or
      marked by exactly one NA line, and no cell may be both. Cells of a
      VARSET whose name O2 already failed are skipped. Fails in every mode.
  O4. (ontology, 2.9.0) Every INV must name one or more requirements in
      `reqs: R<k>, ...`, and each id must be a known requirement. A missing or
      empty `reqs:` and an unknown id both fail in every mode.
  O5. (ontology, 2.9.0) A TERM with `values:` must hold two or more distinct
      values, and no value may repeat (values are disjoint). A TERM with no
      `values:` passes. Fails in every mode.
  O6. (ontology import, phase 2) `--ontology <file>` names a durable ontology
      file (the repo's docs/ontology.md). A spec bullet `- USE <Name>` imports
      that file's TERM <Name>; `- USE <Name>: <variants> over <surfaces>` also
      imports that subset of its VARSET <Name>, and O3 then asks only for the
      cells of the subset. An imported name counts as a TERM for O2. A USE with
      no --ontology, a name that is not a TERM in the file, a name that is only
      under the file's `## Proposed` heading, a subset of a name with no VARSET,
      and a variant or surface outside the file's VARSET each fail. A local TERM
      (or VARSET) with the name of an import is an O1 duplicate. The file's own
      bullets must pass O1, O2 and O5; their failures name the file.

  6-9. (always on, the Constrain + Anchor light pass) Constraints are typed
     bullets; every required truth has a known status, parent, constraint
     mapping, requirements and a runnable check, and traces back to OUTCOME;
     every constraint is mapped by some required truth.

  5d. (intake requests, 2.6.0) An optional `## Intake` section lists the
      intake-item ids the spec answers, one `- I<10 hex>` bullet each (a
      section with no id, a malformed id or a repeated id fails). An optional
      `## External evidence (untrusted)` section holds the quoted evidence in
      fenced blocks; a `##` line inside a fence there is evidence, not a
      heading. The copy tripwire is advisory, never a failure: a `[cmd: ...]`
      that shares 12 or more characters with the evidence block (whitespace
      normalised) prints a `NOTE:` line, and spec_to_tasks.py prints a
      `WARNING:` line after that task's `CHECK_COMMAND:` line.

  5e. (idea requests, 2.7.0) An optional `## Idea` section names the
      idea-validation brief the spec builds: exactly one bullet, a lowercase
      kebab-case slug of at most 64 characters (backticked is fine). A spec
      with `## Idea` keeps its `## External evidence (untrusted)` section, and
      an evidence section needs `## Intake` or `## Idea`.

  5f. Optional proof-tier hints on a requirement: `[tier: <t>]` with <t> one
      of proved, bounded, property, runtime, and `[contract: <feature>:C<n>, ...]`
      naming the feature-map contract clauses the tier applies to, n from 1
      with no leading zero. An unknown tier, a malformed clause entry, a
      `[contract: ...]` with no `[tier: ...]`, or a `[tier: ...]` with no
      `[contract: ...]` fails. spec_to_tasks.py emits them as `min_tier` and `clauses`.

--converged adds the Tension + Choose full-loop rules (10-16): Tensions,
Solution options and Iterations sections; tension grammar, known ids, and a
decision for an accepted tension; every required truth SATISFIED or
SPECIFICATION_READY; 2-4 options, none satisfying an unknown truth; a
Recommended option that satisfies every truth and is the pragmatic choice
(a tie needs a decision); iterations I1..In capped at 5; no open questions.
--unattended adds the decision sweep on top: a non-empty Decisions section
with every decision answered, a `[cmd: ...]` hint on every acceptance
criterion (a grant exists only for runs a machine can prove), and the checked
rule of 5g for a decision that cites existing code, and the version-pin rule of 5h
for a requirement that bumps a skill's version.

Installed-skill check (installed_check.py), every mode, CLI only: when the spec
sits in a git repository, each installed skill whose frontmatter name matches a
top-level skill directory of the default branch (the target of `origin/HEAD`,
then `origin/main`, `main`, `origin/master`, `master`) is compared by
`metadata.version`, numerically per dotted part. Installed skills are read from the user and plugin roots of contract_check.skill_roots, or from the
directories in SPEC_LINT_SKILL_ROOTS when it is set, never from inside the
repository; an empty SPEC_LINT_SKILL_ROOTS turns the check off. An older copy
prints "STALE: <name> installed <v> at <path> is older than <ref> <v>; reinstall
it from the repository" and still exits 0, except under --unattended, where it is
a FAIL. An unknown comparison (no such ref, a version that does not parse) prints
one NOTE and is never a finding; a current copy prints nothing.

Survey (--survey, a planning tool): `--survey [--converged|--unattended] <root>` lints,
in the given mode (light when neither flag is given), every tracked Markdown file of the
git repository at <root> that has each of the headings `## Requirements`,
`## Acceptance criteria`, `## Required truths` and `## Decisions` exactly once as a whole
line, in path order. It prints "SURVEY: <path>: <line>" for each FAIL: line of that
spec and for each STALE: or "FAIL: STALE:" line that no earlier spec printed (<path>
relative to the repository top; an installed-copy STALE line, with or without the
--unattended "FAIL: " prefix, is the same for every spec, so it shows once, under the
first spec), then "SURVEY_RESULT: <s> spec(s), <f> with findings, <n>
line(s)", where <f> and <n> count only the SURVEY lines printed. It exits 0 whatever the
lint results are, and 2 when <root> is not in a git repository. Run it on the base and
the head of a change to a lint rule, and review each new line.

Usage:
    python3 spec_lint.py [--converged|--unattended] [--ontology <file>] <spec.md>
    python3 spec_lint.py --survey [--converged|--unattended] [--ontology <file>] <root>
    python3 spec_lint.py -h | --help      (prints usage, exits 0)

Output: one "FAIL: ..." line per issue, one "STALE: ..." line per older installed
skill outside --unattended, one "PIN-RECIPE: ..." line per recipe pin under
--unattended (advisory; it never fails the lint), one "NOTE: ..." line per planned-code
note (--unattended), copy-tripwire hit or unknown installed-skill comparison (advisory; it never fails the lint), one "WARN: ..." line when the spec has
no ## Ontology section (advisory, every mode), then a final
"LINT_RESULT: PASS" or "LINT_RESULT: FAIL (n issue(s))" line.
Exit 0 iff the spec is clean; 1 on lint failures; 2 on a usage error or an
unreadable spec or --ontology file. Stdlib-only, offline, deterministic.
"""

import os
import re
import shlex
import subprocess
import sys
import unicodedata
from collections import OrderedDict

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import ontology_grammar  # noqa: E402  (pure parser, vendored by bug-autopsy)

REQUIRED_SECTIONS = (
    "Problem",
    "Users",
    "Goals",
    "Non-goals",
    "Constraints",
    "Required truths",
    "Requirements",
    "Acceptance criteria",
    "Open questions",
)

# Constrain step: typed constraints. Anchor step: required truths that must
# hold, each traced back to a constraint and forward to a requirement.
CONSTRAINT_TYPES = ("invariant", "goal", "boundary")
TRUTH_STATUSES = ("SATISFIED", "PARTIAL", "NOT_SATISFIED", "SPECIFICATION_READY")
_CONSTRAINT_RE = re.compile(r"^(?:\*\*)?([BTUSO][0-9]+)(?:\*\*)?\s*\[([A-Za-z_]+)\]\s*:\s*(.+)$")
# The statement (group 3) may itself contain parentheses — e.g. "The
# (parenthetical) thing happens." — so the split into statement vs. field
# list is anchored on the LAST "(parent:" in the line (greedy `.*` finds the
# rightmost match by backtracking from the end), not the first "(".  A
# bullet with no "(parent:" at all has no field list and is malformed.
_TRUTH_RE = re.compile(r"^(?:\*\*)?RT([0-9]+)(?:\*\*)?\s*\[([A-Za-z_]+)\]\s*:\s*(.*)\s*\(\s*(?i:parent)\s*:(.*)\)\s*$")
_ID_LIST_RE = re.compile(r"[A-Za-z]+[0-9]+")

# Tension step (full loop, --converged): trade-offs / resource tensions /
# hidden dependencies between constraints, and how each was resolved.
TENSION_TYPES = ("trade_off", "resource_tension", "hidden_dependency")
TENSION_STATUSES = ("resolved", "accepted")
TENSION_STRATEGIES = ("Prioritize", "Partition", "Transform", "Accept", "Invalidate")
# Same last-"(field:"-anchored split as _TRUTH_RE, anchored on "(between:".
_TENSION_RE = re.compile(r"^(?:\*\*)?TN([0-9]+)(?:\*\*)?\s*\[([A-Za-z_]+)\]\s*:\s*(.*)\s*\(\s*(?i:between)\s*:(.*)\)\s*$")

# Choose step: solution options and the pragmatic recommendation.
COMPLEXITY_RANK = {"Low": 0, "Medium": 1, "High": 2}
REVERSIBILITY_RANK = {"TWO_WAY": 0, "REVERSIBLE_WITH_COST": 1, "ONE_WAY": 2}
# Anchored on "(complexity:", same style as _TRUTH_RE / _TENSION_RE.
_OPTION_RE = re.compile(r"^(?:\*\*)?OPT-([A-Z])(?:\*\*)?\s*:\s*(.*)\s*\(\s*(?i:complexity)\s*:(.*)\)\s*$")
_RECOMMENDED_RE = re.compile(r"^Recommended:\s*(OPT-[A-Z])\b(.*)$")
_RECOMMENDED_DECISION_RE = re.compile(r"\(decision:\s*(D[0-9]+)\)")

# Iterations: one bullet per pass through the loop, I1..In, capped at 5.
ITERATION_CAP = 5
_ITERATION_RE = re.compile(r"^(?:\*\*)?I([0-9]+)(?:\*\*)?\s*:\s*(.*)$")

# Decisions: the unattended-mode sweep, D1..Dn. "->" and "→" both accepted.
_DECISION_RE = re.compile(r"^D([0-9]+)\s*:\s*(.*?)\s*(?:->|→)\s*(.*?)\s*\(source:\s*(.*)\)\s*$")
# A decision's optional trailing "[checked: <argv>]" hint, right after its source's
# closing ")": the command that shows the decision's claim about existing code holds.
# The last such hint counts; "[checked:" anywhere else outside a code span is misplaced.
_CHECKED_TAIL_RE = re.compile(r"\)\s*\[checked:", re.IGNORECASE)
_CHECKED_BODY_RE = re.compile(r"\s*(.*)\]\s*$", re.DOTALL)
_CHECKED_ANY_RE = re.compile(r"\[checked:", re.IGNORECASE)
_CODE_SPAN_RE = re.compile(r"`([^`]+)`")
# A backticked span a decision cites is a name when it is code-shaped (owner ruling
# 2026-12-03): it holds "_" or ".", a hyphen between two letters or digits, or
# camelCase (a lowercase letter then an uppercase one); it holds no whitespace and no
# "/"; it does not start with "-" (a bare --flag); and it has CITED_PART_MIN or more
# characters. Plain lowercase words (`main`, `cells`) are not names. The search string
# is the last dotted part when that part has CITED_PART_MIN or more characters, else
# the whole name, and it must match as a whole word (git grep -w), so `fail` is not
# found inside "evidence-failed".
_CODE_SHAPE_RE = re.compile(r"[_.]|[A-Za-z0-9]-[A-Za-z0-9]|[a-z][A-Z]")
CITED_PART_MIN = 3


def is_cited_name(span):
    """True when a backticked span is a code-shaped name the checked rule looks up."""
    return (len(span) >= CITED_PART_MIN and not span.startswith("-") and "/" not in span
            and not any(ch.isspace() for ch in span) and bool(_CODE_SHAPE_RE.search(span)))

# Sections that must exist but are allowed to have an empty body.
MAY_BE_EMPTY = frozenset({"Open questions"})

# A modal obligation makes the statement a requirement rather than a wish.
MODAL_RE = re.compile(r"\b(must|shall)\b", re.IGNORECASE)

# A "metric" is any digit, a percent sign, or an explicit bound. Its
# presence in the requirement text is what licenses an otherwise-vague word.
METRIC_RE = re.compile(r"[0-9%]|<=|>=|≤|≥")

# Vague terms that are opinions until a number or checkable bound follows.
VAGUE_TERMS = (
    "fast",
    "quick",
    "quickly",
    "easy",
    "simple",
    "intuitive",
    "user-friendly",
    "user friendly",
    "robust",
    "reliable",
    "scalable",
    "performant",
    "efficient",
    "seamless",
    "responsive",
    "lightweight",
)
_VAGUE_RES = tuple(
    (term, re.compile(r"\b" + re.escape(term) + r"\b", re.IGNORECASE))
    for term in VAGUE_TERMS
)

_H1_RE = re.compile(r"^#\s+(.+?)\s*$")
_H2_RE = re.compile(r"^##\s+(.+?)\s*$")
_BULLET_RE = re.compile(r"^\s*[-*]\s+(.*\S)\s*$")
_RID_PREFIX_RE = re.compile(r"^(?:\*\*)?R(\d+)(?:\*\*)?\s*[:.]\s*(.*)$")
_RID_REF_RE = re.compile(r"\bR(\d+)\b")

# A requirement's optional "[after: R2, R3]" hint: which other requirements it
# must follow. spec_to_tasks.py maps this to the derived task's depends_on.
# "after" is matched case-insensitively, same as WHERE_RE in spec_to_tasks.py.
AFTER_RE = re.compile(r"\[after:\s*([^\]]+)\]", re.IGNORECASE)
# A single after-hint token must fully match this (case-insensitive R/r, then
# digits, nothing else) — checked with .match() against an already-anchored
# pattern, i.e. equivalent to fullmatch.
_AFTER_ID_RE = re.compile(r"^[Rr](\d+)$")

# Runtime-proof hints on a requirement (spec 6 of the evidence-gated factory):
# "[feature: notes-create, notes-list]" names the verify skill's feature-map ids the
# derived task has to prove; "[proof: <observable predicate>]" is what an agent can
# drive and see when it works; "[parallel-safe]" marks it independent of every other
# task (the alternative independence marker is an "[after: ...]" hint).
FEATURE_RE = re.compile(r"\[feature:\s*([^\]]*)\]", re.IGNORECASE)
# A hint value that may hold one level of brackets ("clauses [null]", a route segment
# "[id]"): the hint ends at its own closing bracket, not at the first "]" inside it.
NESTED_VALUE = r"((?:[^\[\]]|\[[^\[\]]*\])*)"
# [changes-tests: <path>, ...] (workflow file spec R3): test files whose pinned behaviour
# the spec changes on purpose; spec_to_tasks.py strips it from titles like [where: ...],
# and workflow.py reads its paths from the spec as recorded at the grant commit.
CHANGES_TESTS_RE = re.compile(r"\s*\[changes-tests:\s*" + NESTED_VALUE + r"\]", re.IGNORECASE)
PROOF_RE = re.compile(r"\[proof:\s*" + NESTED_VALUE + r"\]", re.IGNORECASE)
PSAFE_RE = re.compile(r"\[parallel-safe\]", re.IGNORECASE)
_FEATURE_ID_RE = re.compile(r"^[a-z][a-z0-9]*(-[a-z0-9]+)*$")
# Proof-tier hints on a requirement (proof-tiered verification): "[tier: property]" is
# the weakest proof tier factory-conductor accepts for the task's clauses, and
# "[contract: notes-create:C1, notes-create:C2]" names those clauses as
# <feature id>:C<n>. spec_to_tasks.py emits them as the task's min_tier and clauses.
TIER_RE = re.compile(r"\[tier:\s*([^\]]*)\]", re.IGNORECASE)
CONTRACT_RE = re.compile(r"\[contract:\s*([^\]]*)\]", re.IGNORECASE)
TIERS = ("proved", "bounded", "property", "runtime")
# A clause number starts at 1 and has no leading zero. Callers use fullmatch(), so a
# trailing newline does not slip past the end of the pattern the way "$" lets it.
_CLAUSE_REF_RE = re.compile(r"[a-z][a-z0-9]*(-[a-z0-9]+)*:C[1-9][0-9]*")
# "Verify skill: <repo-relative verify-<app> dir>" in an optional ## Verification section.
VERIFY_SKILL_RE = re.compile(r"^\s*(?:[-*]\s*)?verify skill:\s*`?([^`\s]+)`?\s*$",
                             re.IGNORECASE)
# A predicate that is only about tests, builds, CI or lint is not a runtime observation.
NOT_OBSERVABLE_RE = re.compile(
    r"(?i)^\W*(?:(?:all|the|unit|integration|e2e)\s+)*tests?\b.*\b(?:pass|green|succeed)"
    r"|^\W*(?:the\s+)?(?:build|compile|ci|lint(?:er)?|type-?check)s?\b"
    r".*\b(?:clean|pass(?:es|ed)?|green|succeed(?:s|ed)?|ok)\b|^\W*(?:it\s+)?(?:compiles|builds)\b")


def strip_proof_hints(text):
    """A requirement's statement without its [feature:], [proof:], [parallel-safe],
    [tier:] and [contract:] hints, so a hint's words neither satisfy the modal rule nor
    trip the vague-term one."""
    text = CONTRACT_RE.sub("", TIER_RE.sub("", text))
    return PSAFE_RE.sub("", PROOF_RE.sub("", FEATURE_RE.sub("", text)))


# An acceptance criterion's optional trailing "[cmd: <argv>]" hint: the command
# that proves it. The greedy group runs to the LAST "]" so an argv may itself hold
# brackets; "[cmd:" anywhere else in the criterion is a misplaced hint.
CMD_RE = re.compile(r"\s*\[cmd:\s*(.*)\]\s*$", re.IGNORECASE)
_CMD_ANY_RE = re.compile(r"\[cmd:", re.IGNORECASE)

# Intake requests (2.6.0): the ids of the ops-intake items a spec answers, and the
# section that holds their quoted, untrusted evidence.
INTAKE_SECTION = "Intake"
EVIDENCE_SECTION = "External evidence (untrusted)"
INTAKE_ID_RE = re.compile(r"^I[0-9a-f]{10}\Z")
# Idea requests (2.7.0): the slug of the idea-validation brief a spec builds.
IDEA_SECTION = "Idea"
IDEA_SLUG_RE = re.compile(r"^[a-z0-9]+(?:-[a-z0-9]+)*\Z")
IDEA_SLUG_MAX = 64
# A fence opener and closer (CommonMark: up to 3 spaces of indent; a closer uses the
# opener's character, is at least as long, and has nothing after it but whitespace).
_FENCE_OPEN_RE = re.compile(r"^ {0,3}(`{3,}|~{3,})")
# The copy tripwire's minimum: a shared run this long is a copy, not a coincidence.
TRIPWIRE_MIN = 12


def one_line(text):
    """text with every run of whitespace collapsed to one space. Copied from
    release-conductor/assets/release.py one_line() (skills cannot import each other)."""
    return " ".join(str(text if text is not None else "").split())


def code(text):
    """Untrusted text as one inline code span. Copied from release-conductor/assets/
    release.py code() (skills cannot import each other): newlines collapsed, and a
    backtick fence longer than any backtick run inside, so it cannot open a heading,
    list or link, and GitHub does not turn @mentions or closing keywords in it into
    actions."""
    s = one_line(text)
    runs = [len(m) for m in re.findall(r"`+", s)]
    fence = "`" * (max(runs) + 1 if runs else 1)
    pad = " " if s.startswith("`") or s.endswith("`") or not s else ""
    return "%s%s%s%s%s" % (fence, pad, s, pad, fence)


# Characters that can make a command look different from what runs: controls (Cc, which
# includes NUL and ESC), format characters (Cf: bidi overrides, zero-width spaces), line
# and paragraph separators, private-use and surrogate code points, and every space
# separator but U+0020. A [cmd: ...] holding one fails the lint (rule 5b).
_HIDDEN_CATEGORIES = frozenset({"Cc", "Cf", "Zl", "Zp", "Co", "Cs"})


def is_hidden_char(ch):
    """True when ch can hide or disguise what a command line shows."""
    cat = unicodedata.category(ch)
    return cat in _HIDDEN_CATEGORIES or (cat == "Zs" and ch != " ")


def hidden_chars(text):
    """The distinct hidden characters in text as U+XXXX names, in order of appearance."""
    return list(dict.fromkeys("U+%04X" % ord(ch) for ch in text if is_hidden_char(ch)))


def _fold(text):
    """text for the copy tripwire: NFKC, case folded and whitespace normalised, so case
    and compatibility forms (fullwidth letters, ligatures) do not hide a copy."""
    return one_line(unicodedata.normalize("NFKC", str(text)).casefold())


def _visible(text):
    """text with every hidden character written as \\uXXXX, so a message can quote it."""
    return "".join("\\u%04x" % ord(ch) if is_hidden_char(ch) else ch for ch in text)


def is_idea_slug(token):
    """True when token is an idea-validation slug: lowercase kebab-case, at most
    IDEA_SLUG_MAX characters."""
    return (isinstance(token, str) and len(token) <= IDEA_SLUG_MAX
            and IDEA_SLUG_RE.match(token) is not None)


def copied_evidence(raw, argv, evidence):
    """The longest run of TRIPWIRE_MIN or more characters that a [cmd: ...] hint shares
    with the evidence block, or None. Both sides are NFKC normalised, case folded and
    whitespace normalised (_fold), and the run is returned in that folded form. The
    command is checked as written (raw) and as its argv joined with spaces, so shell
    quoting does not hide a copy; the longest run wins, and a tie goes to the raw form,
    then to the earliest position."""
    ev = _fold(evidence)
    if not ev:
        return None
    best = None
    for cand in (_fold(raw), _fold(" ".join(argv or []))):
        for i in range(len(cand) - TRIPWIRE_MIN + 1):
            j = i + TRIPWIRE_MIN
            if cand[i:j] not in ev:
                continue
            while j < len(cand) and cand[i:j + 1] in ev:
                j += 1
            if best is None or j - i > len(best):
                best = cand[i:j]
    return best


def command_argv(raw):
    """(argv, None) for a [cmd: ...] hint's raw text, split with shlex; (None, why)
    when it does not parse or is empty."""
    try:
        argv = shlex.split(raw)
    except ValueError as exc:
        return None, "does not parse (%s)" % exc
    if not argv:
        return None, "is empty"
    return argv, None


def command_rule_violations(argv):
    """The skill-contract command rule (commandment 6) violations of argv, as detail
    strings, from the vendored reference checker (contract_check, same dir). That
    checker needs Python >= 3.10; below it the rule cannot be checked, which is itself
    reported."""
    if sys.version_info < (3, 10):
        return ["cannot be checked against the command rule: Python >= 3.10 is needed"]
    here = os.path.dirname(os.path.abspath(__file__))
    if here not in sys.path:
        sys.path.insert(0, here)
    import contract_check  # lazy: needs Python >= 3.10 (guarded above)

    viol = []
    contract_check._check_command(argv, viol)
    return [detail for _, detail in viol]


def _fields(raw):
    """Split 'a: x; b: y; check: anything; even; semicolons' into a dict."""
    head, sep, check = raw.partition("check:")
    out = {"check": check.strip() if sep else ""}
    for part in head.split(";"):
        k, s, v = part.partition(":")
        if s:
            out[k.strip().lower()] = v.strip()
    return out


def _parse_constraints(sections):
    good, bad = [], []
    for b in _section_bullets(sections, "Constraints"):
        m = _CONSTRAINT_RE.match(b)
        if m:
            good.append({"id": m.group(1), "type": m.group(2).lower(), "text": m.group(3).strip()})
        else:
            bad.append(b)
    return good, bad


def _parse_truths(sections):
    good, bad = [], []
    for b in _section_bullets(sections, "Required truths"):
        m = _TRUTH_RE.match(b)
        if not m:
            bad.append(b)
            continue
        # group(4) is everything after "parent:"; put the label back so
        # _fields sees the same "parent: ...; maps_to: ...; ..." string it
        # always has.
        f = _fields("parent:" + m.group(4))
        try:
            conf = float(f.get("confidence", ""))
        except ValueError:
            conf = None
        good.append({"id": "RT%s" % m.group(1), "num": int(m.group(1)),
                     "status": m.group(2).upper(), "text": m.group(3).strip(),
                     "parent": f.get("parent", "").strip(),
                     "maps_to": _ID_LIST_RE.findall(f.get("maps_to", "")),
                     "reqs": [int(n) for n in re.findall(r"R([0-9]+)", f.get("reqs", ""))],
                     "confidence": conf, "check": f.get("check", "")})
    return good, bad


def _parse_tensions(sections):
    good, bad = [], []
    for b in _section_bullets(sections, "Tensions"):
        if b.strip().lower() == "none":
            continue
        m = _TENSION_RE.match(b)
        if not m:
            bad.append(b)
            continue
        f = _fields("between:" + m.group(4))
        good.append({
            "id": "TN%s" % m.group(1),
            "type": m.group(2).lower(),
            "text": m.group(3).strip(),
            "between": _ID_LIST_RE.findall(f.get("between", "")),
            "status": f.get("status", "").strip().lower(),
            "strategy": f.get("strategy", "").strip(),
            "decision": f.get("decision", "").strip() or None,
        })
    return good, bad


def _parse_options(sections):
    good, bad = [], []
    for b in _section_bullets(sections, "Solution options"):
        m = _OPTION_RE.match(b)
        if not m:
            bad.append(b)
            continue
        f = _fields("complexity:" + m.group(3))
        good.append({
            "id": "OPT-%s" % m.group(1),
            "text": m.group(2).strip(),
            "complexity": f.get("complexity", "").strip(),
            "reversibility": f.get("reversibility", "").strip(),
            "satisfies": _ID_LIST_RE.findall(f.get("satisfies", "")),
        })
    return good, bad


def _parse_recommended(sections):
    """The single non-bullet 'Recommended: OPT-<LETTER> — ...' line, or None."""
    for line in find_section(sections, "Solution options") or []:
        m = _RECOMMENDED_RE.match(line.strip())
        if m:
            dm = _RECOMMENDED_DECISION_RE.search(m.group(2))
            return {"id": m.group(1), "decision": dm.group(1) if dm else None}
    return None


def _parse_iterations(sections):
    return [int(m.group(1)) for m in
            (_ITERATION_RE.match(b) for b in _section_bullets(sections, "Iterations"))
            if m]


def split_checked(bullet):
    """(head, raw) for a Decisions bullet: raw is the text of its trailing
    "[checked: <argv>]" hint (the last one that follows a ")"), head the bullet without
    it; (bullet, None) when it has no such hint."""
    for m in reversed(list(_CHECKED_TAIL_RE.finditer(bullet))):
        body = _CHECKED_BODY_RE.fullmatch(bullet, m.end())
        if body:
            return bullet[:m.start() + 1], body.group(1).strip()
    return bullet, None


def _parse_decisions(sections):
    good, bad = [], []
    for b in _section_bullets(sections, "Decisions"):
        head, checked = split_checked(b)
        m = _DECISION_RE.match(head)
        if not m:
            bad.append(b)
            continue
        good.append({"id": "D%s" % m.group(1), "question": m.group(2).strip(),
                     "answer": m.group(3).strip(), "source": m.group(4).strip(),
                     "checked": checked})
    return good, bad


def cited_names(decision):
    """The names a decision cites in backticks in its question and answer (not its
    source), in order, each once, as (cited, search) pairs: search is the string the
    checked rule looks for in tracked code."""
    out = OrderedDict()
    for text in (decision["question"], decision["answer"]):
        for span in _CODE_SPAN_RE.findall(text):
            if span in out or not is_cited_name(span):
                continue
            last = span.rsplit(".", 1)[-1]
            out[span] = last if len(last) >= CITED_PART_MIN else span
    return list(out.items())


def _git_out(repo, *args):
    """stdout of a local git command as text, or None when git fails or is missing
    (exit 1 of git grep, no match, is None too)."""
    try:
        r = subprocess.run(["git", "-C", repo, *args], capture_output=True, timeout=60)
    except (OSError, subprocess.SubprocessError):
        return None
    return r.stdout.decode("utf-8", "replace") if r.returncode == 0 else None


def tracked_code_hits(path, searches):
    """{search: [file, ...]} for each search string found with `git grep -F` in a tracked
    file of the git repository that holds path, other than path itself and other than
    Markdown (.md, .markdown). {} when path is not in a git repository."""
    start = os.path.dirname(os.path.abspath(path)) or "."
    top = _git_out(start, "rev-parse", "--show-toplevel")
    if not top or not top.strip():
        return {}
    root = top.strip()
    own = os.path.relpath(os.path.realpath(path), os.path.realpath(root)).replace(os.sep, "/")
    hits = {}
    for search in dict.fromkeys(searches):
        out = _git_out(root, "grep", "-w", "-F", "-I", "-l", "-z", "-e", search)
        files = [f for f in (out or "").split("\0") if f and f != own
                 and not f.lower().endswith((".md", ".markdown"))]
        if files:
            hits[search] = files
    return hits


def _unchecked_citations(spec, path):
    """(todo, hits) for the checked rule and the planned-code note: todo is the
    (decision, cited_names) pairs of each decision with no [checked: <argv>] hint that
    cites a name, hits the tracked_code_hits() of all their search strings (one git
    grep pass per search string, shared by both rules)."""
    todo = [(d, cited_names(d)) for d in spec["decisions"] if d["checked"] is None]
    todo = [(d, names) for d, names in todo if names]
    if not todo:
        return [], {}
    return todo, tracked_code_hits(path, [s for _, names in todo for _, s in names])


def _whole_token_re(name):
    """A regex for name as a whole token: no letter, digit, `_` or `-` on either side,
    and not part of a dotted name (no word character and a dot before it, no dot and a
    word character after it)."""
    return re.compile(r"(?<![A-Za-z0-9_\-])(?<!\w\.)" + re.escape(name)
                      + r"(?![A-Za-z0-9_\-])(?!\.\w)")


def planned_code_notes(spec, todo, hits):
    """The planned-code notes (--unattended, CLI): for each decision in todo (see
    _unchecked_citations), one note when it cites names whose search string is not in
    hits (so the checked rule does not fail them) and that a requirement's text holds
    as a whole token. A note is never a FAIL and never counts as an issue."""
    notes = []
    for d, names in todo:
        cited, reqs = [], set()
        for name, search in names:
            if search in hits:
                continue
            pattern = _whole_token_re(name)
            nums = {num for num, text in spec["requirements"] if pattern.search(text)}
            if nums:
                cited.append(name)
                reqs |= nums
        if cited:
            notes.append(
                "%s cites %s, which no tracked code holds yet and %s name; once one is "
                "built, the checked rule fails this decision: add a [checked: <argv>] "
                "that holds after the merge, or write the names without backticks" % (
                    d["id"], ", ".join(code(c) for c in cited),
                    ", ".join("R%d" % n for n in sorted(reqs))))
    return notes


def checked_decision_issues(spec, path, notes=None):
    """The checked rule (--unattended, CLI): one issue per decision with no
    [checked: <argv>] hint that cites, in backticks, a name found in tracked code.
    When notes is a list, the planned-code notes (see planned_code_notes) are appended
    to it from the same git grep pass."""
    todo, hits = _unchecked_citations(spec, path)
    if notes is not None:
        notes.extend(planned_code_notes(spec, todo, hits))
    if not todo:
        return []
    issues = []
    for d, names in todo:
        found = [(cited, s) for cited, s in names if s in hits]
        if not found:
            continue
        issues.append(
            "%s cites %s, found in tracked code (%s), with no [checked: <argv>] hint; "
            "add one after its source: a command that shows the claim holds, run with "
            "forge.py gate-plan --time --cmd" % (
                d["id"], ", ".join(code(c) for c, _ in found),
                ", ".join(dict.fromkeys(hits[s][0] for _, s in found))))
    return issues


# The version-pin rule (5h): a requirement whose text says a skill's SKILL.md "must carry"
# a version, and whose [where: ...] list names that skill's SKILL.md.
_WHERE_HINT_RE = re.compile(r"\[where:\s*" + NESTED_VALUE + r"\]", re.IGNORECASE)
_BUMP_RE = re.compile(r"SKILL\.md`?\s+must\s+carry\s+(?:version\s+)?`?v?([0-9]+(?:\.[0-9]+)+)\b")
_SKILL_VERSION_RE = re.compile(r"^\s+version\s*:\s*[\"']?([^\"'\s#]+)")


def where_paths(text):
    """The repository-relative paths of a requirement's [where: ...] hints, in order."""
    out = []
    for m in _WHERE_HINT_RE.finditer(text):
        for part in m.group(1).split(","):
            p = part.strip().strip("`").strip()
            while p.startswith("./"):
                p = p[2:]
            if p:
                out.append(p)
    return out


def _dotted(text):
    """A tuple of ints for '2.10.0' (an optional leading v), else None."""
    text = (text or "").strip()
    if text[:1] in ("v", "V"):
        text = text[1:]
    if not re.fullmatch(r"[0-9]+(?:\.[0-9]+)*", text):
        return None
    return tuple(int(p) for p in text.split("."))


def _newer(a, b):
    """True when dotted version a is newer than b (missing parts count as 0)."""
    n = max(len(a), len(b))
    return a + (0,) * (n - len(a)) > b + (0,) * (n - len(b))


def skill_md_version(path):
    """The `metadata.version` string in a SKILL.md's frontmatter, or None."""
    try:
        with open(path, encoding="utf-8") as f:
            lines = f.read().splitlines()
    except (OSError, UnicodeDecodeError):
        return None
    if not lines or lines[0].strip() != "---":
        return None
    inside = False
    for ln in lines[1:]:
        if ln.strip() == "---":
            return None
        if re.match(r"^metadata\s*:\s*$", ln):
            inside = True
            continue
        if inside:
            if ln.strip() and not ln[:1].isspace():
                inside = False
                continue
            m = _SKILL_VERSION_RE.match(ln)
            if m:
                return m.group(1)
    return None


def pin_regex(version):
    """A regex that finds version as a pin: a quoted string ("2.12.0" or '2.12.0') that
    holds it, plain or with each dot written as `\\.` or `\\\\.` ("2\\.12\\.0",
    '2\\\\.12\\\\.0'), as a regex pin in a test writes it. Digits on either side
    inside the quotes do not match, so "11.2.0" is not a pin of 1.2.0."""
    dot = r"(?:\\{0,2}\.)"
    body = dot.join(re.escape(part) for part in version.split("."))
    return re.compile(r"([\"'])%s\1" % body)


def prose_regex(version):
    """A regex that finds version written in prose: the plain dotted version with no
    digit or dot before it and no digit, or dot and digit, after it, so 11.2.0 and
    1.2.0.1 are not 1.2.0, but a full stop that ends a sentence ("version 1.2.0.")
    still counts. Recipes only (rule 5h): a skill file that names its version in
    prose is documentation."""
    body = r"\.".join(re.escape(part) for part in version.split("."))
    return re.compile(r"(?<![\d.])%s(?!\.?\d)" % body)


def _version_bumps(spec):
    """[(requirement number, target version, [skill SKILL.md path, ...])] for each
    requirement that says a skill's SKILL.md must carry a version (rule 5h)."""
    bumps = []
    for num, text in spec["requirements"]:
        m = _BUMP_RE.search(strip_proof_hints(_WHERE_HINT_RE.sub("", text)))
        if not m:
            continue
        skill_mds = [p for p in where_paths(text)
                     if p == "SKILL.md" or p.endswith("/SKILL.md")]
        if skill_mds:
            bumps.append((num, m.group(1), skill_mds))
    return bumps


def _bumped_skills(spec, root):
    """[(num, skill_md, current, target)] for each bump whose target is newer than the
    version the SKILL.md under root holds now."""
    out = []
    for num, target, skill_mds in _version_bumps(spec):
        new = _dotted(target)
        for skill_md in skill_mds:
            current = skill_md_version(os.path.join(root, skill_md))
            old = _dotted(current)
            if new is None or old is None or not _newer(new, old):
                continue
            out.append((num, skill_md, current, target))
    return out


def _repo_root(path):
    """The top of the git repository that holds path, or None."""
    start = os.path.dirname(os.path.abspath(path)) or "."
    top = _git_out(start, "rev-parse", "--show-toplevel")
    return top.strip() if top and top.strip() else None


def _read_text(root, rel):
    """A repository file as text, or None when it cannot be read or is binary."""
    try:
        with open(os.path.join(root, rel), "rb") as f:
            data = f.read()
    except OSError:
        return None
    if b"\0" in data:
        return None
    return data.decode("utf-8", "replace")


# A recipe: a file under a `.claude/skills/<skill>/features/` directory. Recipes are
# owner edits, so a recipe pin is a PIN-RECIPE note, never a FAIL (R3, INV1).
_RECIPE_RE = re.compile(r"^\.claude/skills/[^/]+/features/")


def is_recipe(rel):
    return bool(_RECIPE_RE.match(rel))


def recipe_pin_notes(spec, path):
    """The recipe-pin notes (--unattended, CLI): for each requirement that bumps a
    skill's version, one PIN-RECIPE note per tracked recipe that holds the current
    version as a pin (see pin_regex) or in prose (see prose_regex), and that contains
    the skill's directory name or sits under `.claude/skills/<skill>/features/` for that
    directory name. A note is never a FAIL and never counts as an issue."""
    root = _repo_root(path)
    if root is None:
        return []
    bumped = _bumped_skills(spec, root)
    if not bumped:
        return []
    out = _git_out(root, "ls-files", "-c", "-z", "--", ".claude/skills")
    recipes = sorted(f for f in dict.fromkeys((out or "").split("\0"))
                     if f and is_recipe(f))
    notes = []
    for _num, skill_md, current, _target in bumped:
        skill = os.path.basename(os.path.dirname(skill_md)) or os.path.basename(root)
        pin, prose = pin_regex(current), prose_regex(current)
        own = ".claude/skills/%s/features/" % skill
        for rel in recipes:
            text = _read_text(root, rel)
            if text is None:
                continue
            if not (rel.startswith(own) or skill in text):
                continue
            if not (pin.search(text) or prose.search(text)):
                continue
            note = ("%s pins \"%s\" for %s; recipes are owner edits: ask the owner to "
                    "update it" % (rel, current, skill))
            if note not in notes:
                notes.append(note)
    return notes


def version_pin_issues(spec, path):
    """The version-pin rule (--unattended, CLI): for each requirement that says a skill's
    SKILL.md must carry a version newer than the one it holds now, one issue naming the
    requirement, the version and each file under the skill's directory that holds the
    current version as a quoted string (plain or with escaped dots, see pin_regex) and
    is not in that requirement's own where list. A file that only another requirement's
    where list names still counts: the bumping requirement's task moves the version, so
    its own task must move the pin with it. A recipe (see is_recipe) is never an issue:
    recipe_pin_notes reports it instead."""
    if not _version_bumps(spec):
        return []
    root = _repo_root(path)
    if root is None:
        return []
    where_of = {}
    for n, text in spec["requirements"]:
        where_of.setdefault(n, set()).update(where_paths(text))
    issues = []
    for num, skill_md, current, target in _bumped_skills(spec, root):
        listed = where_of.get(num, set())
        skill_dir = os.path.dirname(skill_md) or "."
        out = _git_out(root, "ls-files", "-c", "-o", "--exclude-standard", "-z",
                       "--", skill_dir)
        pin = pin_regex(current)
        files = []
        for rel in dict.fromkeys(f for f in (out or "").split("\0") if f):
            if rel in listed or is_recipe(rel):
                continue
            text = _read_text(root, rel)  # None: unreadable or binary
            if text is not None and pin.search(text):
                files.append(rel)
        if files:
            issues.append(
                "R%d bumps %s from %s to %s, but %d file(s) under %s/ still pin \"%s\" "
                "and are in no requirement's [where: ...] list: %s; add each to R%d's "
                "where list so its task moves the pin with the version"
                % (num, skill_md, current, target, len(files), skill_dir, current,
                   ", ".join(sorted(files)), num))
    return issues


def _reaches_outcome(start_id, parent_of):
    """Follow `parent` links from start_id; True iff they terminate at OUTCOME.

    False for a dangling parent (points outside parent_of and isn't OUTCOME)
    and for a cycle (a node is revisited before OUTCOME is reached)."""
    cur = start_id
    seen = set()
    while cur != "OUTCOME":
        if cur is None or cur in seen:
            return False
        seen.add(cur)
        cur = parent_of.get(cur)
    return True


def lint_light(spec):
    """Constrain + Anchor light-pass rules: typed constraints, required truths,
    and their traceability (constraint -> RT -> requirement). Always on."""
    issues = []
    cons, truths = spec["constraints"], spec["truths"]
    for b in spec["malformed_constraints"]:
        issues.append("Constraints bullet is not '- <B|T|U|S|O><n> [type]: ...': '%s'" % b[:60])
    for b in spec["malformed_truths"]:
        issues.append("Required truths bullet is not '- RT<n> [status]: ... (parent: ...; "
                      "maps_to: ...; reqs: ...; confidence: ...; check: ...)': '%s'" % b[:60])
    seen = set()
    for c in cons:
        if c["id"] in seen:
            issues.append("constraint %s is defined twice" % c["id"])
        seen.add(c["id"])
        if c["type"] not in CONSTRAINT_TYPES:
            issues.append("constraint %s has type '%s'; use invariant, goal or boundary"
                          % (c["id"], c["type"]))
    known_c = {c["id"] for c in cons}
    known_r = {n for n, _ in spec["requirements"]}
    nums = [t["num"] for t in truths]
    if truths and nums != list(range(1, len(nums) + 1)):
        issues.append("required truth ids must be RT1..RT%d in order" % len(nums))
    known_t = {t["id"] for t in truths}
    seen_t = set()
    for t in truths:
        if t["id"] in seen_t:
            issues.append("required truth %s is defined twice" % t["id"])
        seen_t.add(t["id"])
        if t["status"] not in TRUTH_STATUSES:
            issues.append("%s has status '%s'; use one of %s"
                          % (t["id"], t["status"], ", ".join(TRUTH_STATUSES)))
        if t["parent"] != "OUTCOME" and (t["parent"] not in known_t or t["parent"] == t["id"]):
            issues.append("%s parent '%s' must be OUTCOME or another RT" % (t["id"], t["parent"]))
        if not t["maps_to"]:
            issues.append("%s maps to no constraint" % t["id"])
        for cid in t["maps_to"]:
            if cid not in known_c:
                issues.append("%s maps to unknown constraint %s" % (t["id"], cid))
        if not t["reqs"]:
            issues.append("%s names no requirement (reqs: R<n>)" % t["id"])
        for r in t["reqs"]:
            if r not in known_r:
                issues.append("%s names unknown requirement R%d" % (t["id"], r))
        if t["confidence"] is None or not 0.0 <= t["confidence"] <= 1.0:
            issues.append("%s confidence must be a number from 0 to 1" % t["id"])
        if not t["check"]:
            issues.append("%s has no runnable check (end the fields with 'check: ...')" % t["id"])
    mapped = {cid for t in truths for cid in t["maps_to"]}
    for c in cons:
        if c["id"] not in mapped:
            issues.append("constraint %s has no required truth mapping to it" % c["id"])
    # Every RT must reach OUTCOME by following parent links — not just have a
    # non-dangling immediate parent. Catches a cycle among otherwise-valid RTs
    # (e.g. RT1 -> RT2 -> RT1) that the per-RT parent check above can't see.
    parent_of = {t["id"]: t["parent"] for t in truths}
    for t in truths:
        if not _reaches_outcome(t["id"], parent_of):
            issues.append("%s does not trace back to OUTCOME (cycle or dangling parent)" % t["id"])
    return issues


def lint_converged(spec):
    """Tension + Choose full-loop rules (design spec §4), plus convergence
    itself. Gated behind --converged (and --unattended, which implies it)."""
    issues = []
    sections = spec["sections"]

    for name in ("Tensions", "Solution options", "Iterations"):
        if find_section(sections, name) is None:
            issues.append("missing required section '## %s' for convergence" % name)

    for b in spec["malformed_tensions"]:
        issues.append("Tensions bullet is not '- TN<n> [type]: ... (between: ...; "
                      "status: ...; strategy: ...; decision: ...)': '%s'" % b[:60])
    for b in spec["malformed_options"]:
        issues.append("Solution options bullet is not '- OPT-<LETTER>: ... "
                      "(complexity: ...; reversibility: ...; satisfies: ...)': '%s'" % b[:60])

    tensions, options, decisions = spec["tensions"], spec["options"], spec["decisions"]
    known_c = {c["id"] for c in spec["constraints"]}
    known_d = {d["id"] for d in decisions}
    known_rt = {t["id"] for t in spec["truths"]}

    # (11) tension grammar, types, known between ids (>= 2), resolved or a decision.
    seen_tn = set()
    for t in tensions:
        if t["id"] in seen_tn:
            issues.append("tension %s is defined twice" % t["id"])
        seen_tn.add(t["id"])
        if t["type"] not in TENSION_TYPES:
            issues.append("%s has type '%s'; use %s" % (t["id"], t["type"], ", ".join(TENSION_TYPES)))
        if len(set(t["between"])) < 2:
            issues.append("%s must name at least 2 ids in 'between:'" % t["id"])
        for cid in t["between"]:
            if cid not in known_c:
                issues.append("%s between id '%s' is not a known constraint" % (t["id"], cid))
        if t["status"] not in TENSION_STATUSES:
            issues.append("%s has status '%s'; use resolved or accepted" % (t["id"], t["status"]))
        if t["strategy"] not in TENSION_STRATEGIES:
            issues.append("%s has strategy '%s'; use one of %s"
                          % (t["id"], t["strategy"], ", ".join(TENSION_STRATEGIES)))
        needs_decision = t["status"] == "accepted" or t["strategy"] == "Accept"
        if needs_decision and not t["decision"]:
            issues.append("%s needs a decision: status 'accepted' or strategy 'Accept' "
                          "requires a 'decision: D<k>' field" % t["id"])
        elif t["status"] != "resolved" and not t["decision"]:
            issues.append("%s must have status 'resolved' or cite a decision" % t["id"])
        if t["decision"] and t["decision"] not in known_d:
            issues.append("%s references unknown decision %s" % (t["id"], t["decision"]))

    # (12) every RT must be ready to converge.
    for t in spec["truths"]:
        if t["status"] not in ("SATISFIED", "SPECIFICATION_READY"):
            issues.append("%s must be SATISFIED or SPECIFICATION_READY to converge (is %s)"
                          % (t["id"], t["status"]))

    # (13) option grammar, 2-4 options, a Recommended line naming a known option.
    seen_opt = set()
    for o in options:
        if o["id"] in seen_opt:
            issues.append("option %s is defined twice" % o["id"])
        seen_opt.add(o["id"])
        if o["complexity"] not in COMPLEXITY_RANK:
            issues.append("%s has complexity '%s'; use Low, Medium or High" % (o["id"], o["complexity"]))
        if o["reversibility"] not in REVERSIBILITY_RANK:
            issues.append("%s has reversibility '%s'; use TWO_WAY, REVERSIBLE_WITH_COST or ONE_WAY"
                          % (o["id"], o["reversibility"]))
        if not o["satisfies"]:
            issues.append("%s satisfies no required truth" % o["id"])
        for rt in sorted(set(o["satisfies"]) - known_rt, key=lambda x: (len(x), x)):
            issues.append("%s satisfies unknown truth %s" % (o["id"], rt))
    if not 2 <= len(options) <= 4:
        issues.append("Solution options must list 2-4 options (got %d)" % len(options))

    recommended = spec["recommended"]
    known_opt = {o["id"] for o in options}
    if recommended is None:
        issues.append("Solution options has no 'Recommended: OPT-<LETTER> — ...' line")
    elif recommended["id"] not in known_opt:
        issues.append("Recommended line names unknown option %s" % recommended["id"])
    else:
        if recommended["decision"] and recommended["decision"] not in known_d:
            issues.append("Recommended line references unknown decision %s" % recommended["decision"])
        # (14) the recommendation satisfies every RT, and is the pragmatic
        # choice: among the options that satisfy every RT, the lowest
        # (complexity rank, reversibility rank). A tie needs a decision.
        rt_ids = {t["id"] for t in spec["truths"]}
        opt_by_id = {o["id"]: o for o in options}
        rec = opt_by_id[recommended["id"]]
        missing = sorted(rt_ids - set(rec["satisfies"]))
        if missing:
            issues.append("%s does not satisfy %s" % (rec["id"], ", ".join(missing)))
        else:
            def _rank(o):
                return (COMPLEXITY_RANK.get(o["complexity"], 99),
                        REVERSIBILITY_RANK.get(o["reversibility"], 99))
            candidates = [o for o in options if rt_ids <= set(o["satisfies"])]
            rec_rank = _rank(rec)
            better = [o["id"] for o in candidates if o["id"] != rec["id"] and _rank(o) < rec_rank]
            if better:
                issues.append("%s is not the pragmatic choice — %s has a lower "
                              "(complexity, reversibility) rank" % (rec["id"], ", ".join(better)))
            else:
                tied = [o["id"] for o in candidates if o["id"] != rec["id"] and _rank(o) == rec_rank]
                if tied and not recommended["decision"]:
                    issues.append("%s ties with %s on (complexity, reversibility) — the "
                                  "Recommended line needs a '(decision: D<k>)'"
                                  % (rec["id"], ", ".join(tied)))

    # (15) iterations I1..In, in order, capped at 5.
    its = spec["iterations"]
    if its and its != list(range(1, len(its) + 1)):
        issues.append("iterations must be numbered I1..I%d in order without gaps or duplicates"
                      % len(its))
    if len(its) > ITERATION_CAP:
        issues.append("iterations: iteration cap exceeded — stop and ask the user "
                      "(got %d, max %d)" % (len(its), ITERATION_CAP))

    # (16) Open questions must be empty to converge.
    if _section_bullets(sections, "Open questions"):
        issues.append("Open questions must be empty to converge")

    return issues


def lint_unattended(spec):
    """The decision sweep on top of --converged: Decisions present, non-empty,
    every decision answered; and a [cmd: ...] hint on every acceptance criterion."""
    issues = []
    body = find_section(spec["sections"], "Decisions")
    if body is None:
        issues.append("missing required section '## Decisions' for unattended mode")
    elif not any(ln.strip() for ln in body):
        issues.append("section '## Decisions' is empty; unattended mode needs at least one decision")
    for b in spec["malformed_decisions"]:
        issues.append("Decisions bullet is not '- D<n>: <question> -> <answer> "
                      "(source: <where>)': '%s'" % b[:60])
    for d in spec["decisions"]:
        if not d["answer"]:
            issues.append("%s has no answer — every decision must be answered "
                          "before unattended mode" % d["id"])
    # A grant exists only for machine-proven runs: every criterion names its command.
    for (ctext, _refs, _owner), raw in zip(spec["criteria"], spec["commands"]):
        if raw is None:
            issues.append("acceptance criterion has no [cmd: ...] hint; unattended mode "
                          "needs the command that proves every criterion: '%s'" % ctext[:60])
    # Tests are not verification: every task run unattended names what it proves at
    # runtime, how an agent sees it, and whether it can run beside the others.
    if not spec["verify_skill"]:
        issues.append("missing '## Verification' with a 'Verify skill: <path>' line; "
                      "unattended mode proves every task on the running app "
                      "(verification-skill-forge generates the skill)")
    for num, _ in spec["requirements"]:
        if not spec["features"].get(num):
            issues.append("R%d has no [feature: <id>, ...] hint naming the feature-map "
                          "entries it proves" % num)
        proof = spec["proofs"].get(num)
        if not proof:
            issues.append("R%d has no [proof: ...] observable predicate; it cannot run "
                          "unattended: state what an agent can drive and see, or plan it "
                          "attended" % num)
        elif NOT_OBSERVABLE_RE.search(proof):
            issues.append("R%d [proof: %s] is not observable at runtime (tests passing or "
                          "a clean build is not verification); state what an agent can "
                          "drive and see, or plan it attended" % (num, proof[:40]))
        if not spec["parallel_safe"].get(num) and not spec["after"].get(num):
            issues.append("R%d has no independence marker: add [parallel-safe] or "
                          "[after: R<n>, ...]" % num)
    return issues


def parse_spec(text):
    """Parse spec markdown into a structure shared with spec_to_tasks.py.

    Returns a dict:
      title                   -- H1 text with any leading "Spec:" stripped ("" if absent)
      sections                -- OrderedDict of raw heading -> list of body lines
      requirements            -- list of (number:int, text:str) in document order
      malformed_requirements  -- bullets in Requirements without an R<n> prefix
      after                   -- dict of number:int -> [number:int, ...], the
                                  well-formed requirement numbers named in that
                                  requirement's optional "[after: Rn, ...]" hint
                                  (empty list when the requirement carries no hint,
                                  or every token in it was malformed)
      malformed_after         -- list of (number:int, token:str) for each
                                  after-hint token that isn't a bare "R<n>" id
                                  (typo, blank from an empty/trailing comma, ...)
      criteria                -- list of (text:str, [referenced numbers], owner) in
                                  order; text has any trailing [cmd: ...] hint removed
      commands                -- list aligned with criteria: the raw text of each
                                  criterion's [cmd: ...] hint, or None
      misplaced_cmds          -- criteria bullets with a "[cmd:" that does not end them
      constraints             -- list of {id, type, text} from ## Constraints
      malformed_constraints   -- bullets in Constraints not matching the grammar
      truths                  -- list of {id, num, status, text, parent, maps_to,
                                  reqs, confidence, check} from ## Required truths
      malformed_truths        -- bullets in Required truths not matching the grammar
      tensions                -- list of {id, type, text, between, status, strategy,
                                  decision} from ## Tensions (full loop)
      malformed_tensions      -- bullets in Tensions not matching the grammar
      options                 -- list of {id, text, complexity, reversibility,
                                  satisfies} from ## Solution options
      malformed_options       -- bullets in Solution options not matching the grammar
      recommended             -- {id, decision} from the 'Recommended: OPT-...' line,
                                  or None
      iterations               -- list[int] of iteration numbers from ## Iterations
      decisions                -- list of {id, question, answer, source} from
                                  ## Decisions (unattended mode)
      malformed_decisions      -- bullets in Decisions not matching the grammar
      intake                   -- True when the spec has a ## Intake section
      intake_items             -- the well-formed I<10 hex> ids in ## Intake, in order
      malformed_intake         -- the ## Intake bullets that are not such an id
      idea                     -- True when the spec has a ## Idea section
      ideas                    -- the well-formed kebab-case slugs in ## Idea, in order
      malformed_ideas          -- the ## Idea bullets that are not such a slug
      evidence                 -- True when the spec has ## External evidence (untrusted)
      tripwires                -- list aligned with criteria: the text a [cmd: ...]
                                  hint copies from the evidence block, or None
      ontology                 -- None when the spec has no ## Ontology section, else
                                  ontology_grammar.parse_section() of its bullets
    """
    title = ""
    sections = OrderedDict()
    current = None
    fence = None  # (char, length) of the open fence inside the evidence section
    for line in text.splitlines():
        # Inside the untrusted evidence section a fenced block is data: a "##" line in
        # it is evidence, not a heading, so hostile text cannot open a section of its
        # own. An unclosed fence runs to the end of the file (CommonMark), which drops
        # every later section and fails the lint: closed, not open.
        if fence is not None:
            close = re.match(r"^ {0,3}(%s{%d,})\s*$" % (re.escape(fence[0]), fence[1]), line)
            if close:
                fence = None
            sections[current].append(line)
            continue
        if current is not None and current.strip().lower() == EVIDENCE_SECTION.lower():
            fm = _FENCE_OPEN_RE.match(line)
            if fm:
                fence = (fm.group(1)[0], len(fm.group(1)))
                sections[current].append(line)
                continue
        h2 = _H2_RE.match(line)
        if h2:
            current = h2.group(1)
            sections.setdefault(current, [])
            continue
        if current is None and not title:
            h1 = _H1_RE.match(line)
            if h1 and not line.startswith("##"):
                title = re.sub(r"^Spec\s*:\s*", "", h1.group(1), flags=re.IGNORECASE)
                continue
        if current is not None:
            sections[current].append(line)

    requirements = []
    malformed = []
    for bullet in _section_bullets(sections, "Requirements"):
        m = _RID_PREFIX_RE.match(bullet)
        if m:
            requirements.append((int(m.group(1)), m.group(2).strip()))
        else:
            malformed.append(bullet)

    # Each after-hint is split on commas; every resulting token must fully
    # match _AFTER_ID_RE (an id, nothing else — no prose, no partial id like
    # "R22x", no blank left by an empty or trailing comma). A token that
    # doesn't is recorded in malformed_after rather than silently dropped, so
    # a typo shows up as a lint failure instead of a hint that just does
    # nothing.
    features, proofs, parallel_safe, malformed_features = {}, {}, {}, []
    tiers, clauses, contract_hint, malformed_clauses = {}, {}, {}, []
    for num, rtext in requirements:
        fm = FEATURE_RE.search(rtext)
        ids = []
        for token in (fm.group(1).split(",") if fm else []):
            token = token.strip().strip("`")
            if _FEATURE_ID_RE.match(token):
                ids.append(token)
            else:
                malformed_features.append((num, token))
        features[num] = ids
        pm = PROOF_RE.search(rtext)
        proofs[num] = pm.group(1).strip() if pm else None
        parallel_safe[num] = bool(PSAFE_RE.search(rtext))
        tm = TIER_RE.search(rtext)
        tiers[num] = tm.group(1).strip().strip("`") if tm else None
        cm = CONTRACT_RE.search(rtext)
        refs = []
        for token in (cm.group(1).split(",") if cm else []):
            token = token.strip().strip("`")
            if _CLAUSE_REF_RE.fullmatch(token):
                refs.append(token)
            else:
                malformed_clauses.append((num, token))
        clauses[num] = list(dict.fromkeys(refs))
        contract_hint[num] = cm is not None
    verify_skill = None
    for line in find_section(sections, "Verification") or []:
        vm = VERIFY_SKILL_RE.match(line)
        if vm:
            verify_skill = vm.group(1).strip().rstrip("/")
            break

    after = {}
    malformed_after = []
    for num, rtext in requirements:
        am = AFTER_RE.search(rtext)
        ids = []
        if am:
            for token in am.group(1).split(","):
                token = token.strip()
                idm = _AFTER_ID_RE.match(token)
                if idm:
                    ids.append(int(idm.group(1)))
                else:
                    malformed_after.append((num, token))
        after[num] = ids

    # A criterion is OWNED by the requirement in its leading `R<n>:` prefix.
    # `_RID_REF_RE` matches an R<n> token anywhere — in a filename, a command,
    # or prose — so a criterion reading "R1: run `grep R2 fixtures.txt`" used to
    # be counted as covering R2 as well, reporting total coverage for a
    # requirement with no real check behind it. Mentions are still recorded
    # (deduped) for the unknown-id diagnostic; ownership is what drives
    # coverage. A criterion with no prefix falls back to its mentions, so an
    # older spec that never used the prefix form still works.
    #
    # A trailing "[cmd: ...]" hint is split off first: the criterion's text is
    # what is left, and a token inside the command (grep R9 x) is not a
    # reference to a requirement.
    criteria = []
    commands = []
    misplaced_cmds = []
    for bullet in _section_bullets(sections, "Acceptance criteria"):
        cm = CMD_RE.search(bullet)
        text = bullet[:cm.start()].rstrip() if cm else bullet
        if _CMD_ANY_RE.search(text):
            misplaced_cmds.append(bullet)
        commands.append(cm.group(1).strip() if cm else None)
        refs = list(dict.fromkeys(int(n) for n in _RID_REF_RE.findall(text)))
        pm = _RID_PREFIX_RE.match(text)
        owner = int(pm.group(1)) if pm else None
        criteria.append((text, refs, owner))

    intake_items, malformed_intake = [], []
    for b in _section_bullets(sections, INTAKE_SECTION):
        token = b.strip().strip("`").strip()
        (intake_items if INTAKE_ID_RE.match(token) else malformed_intake).append(token)
    ideas, malformed_ideas = [], []
    for b in _section_bullets(sections, IDEA_SECTION):
        token = b.strip().strip("`").strip()
        (ideas if is_idea_slug(token) else malformed_ideas).append(token)
    evidence_body = find_section(sections, EVIDENCE_SECTION)
    evidence = one_line(" ".join(evidence_body)) if evidence_body is not None else ""
    tripwires = [copied_evidence(raw, command_argv(raw)[0], evidence) if raw is not None else None
                 for raw in commands]

    constraints, bad_c = _parse_constraints(sections)
    truths, bad_t = _parse_truths(sections)
    tensions, bad_tn = _parse_tensions(sections)
    options, bad_opt = _parse_options(sections)
    recommended = _parse_recommended(sections)
    iterations = _parse_iterations(sections)
    decisions, bad_dec = _parse_decisions(sections)

    return {
        "title": title,
        "sections": sections,
        "requirements": requirements,
        "malformed_requirements": malformed,
        "after": after,
        "malformed_after": malformed_after,
        "features": features,
        "malformed_features": malformed_features,
        "proofs": proofs,
        "parallel_safe": parallel_safe,
        "tiers": tiers,
        "clauses": clauses,
        "contract_hint": contract_hint,
        "malformed_clauses": malformed_clauses,
        "verify_skill": verify_skill,
        "criteria": criteria,
        "commands": commands,
        "misplaced_cmds": misplaced_cmds,
        "intake": find_section(sections, INTAKE_SECTION) is not None,
        "intake_items": intake_items,
        "malformed_intake": malformed_intake,
        "idea": find_section(sections, IDEA_SECTION) is not None,
        "ideas": ideas,
        "malformed_ideas": malformed_ideas,
        "evidence": evidence_body is not None,
        "tripwires": tripwires,
        "constraints": constraints,
        "malformed_constraints": bad_c,
        "truths": truths,
        "malformed_truths": bad_t,
        "tensions": tensions,
        "malformed_tensions": bad_tn,
        "options": options,
        "malformed_options": bad_opt,
        "recommended": recommended,
        "iterations": iterations,
        "decisions": decisions,
        "malformed_decisions": bad_dec,
        "ontology": (ontology_grammar.parse_section(
            _section_bullets(sections, ontology_grammar.SECTION))
            if find_section(sections, ontology_grammar.SECTION) is not None else None),
    }


def find_section(sections, name):
    """Case-insensitive section lookup; returns body lines or None."""
    want = name.strip().lower()
    for raw, body in sections.items():
        if raw.strip().lower() == want:
            return body
    return None


def _section_bullets(sections, name):
    body = find_section(sections, name)
    if body is None:
        return []
    out = []
    for line in body:
        m = _BULLET_RE.match(line)
        if m:
            out.append(m.group(1))
    return out


def _after_cycle(after):
    """True iff the `after` graph (requirement number -> the numbers it must
    follow) contains a cycle. An id that is not a key of `after` (unknown to
    the spec) is skipped here — that gets its own issue from the unknown-id
    check in `lint`, not a cycle report."""
    WHITE, GRAY, BLACK = 0, 1, 2
    color = {n: WHITE for n in after}

    def visit(n):
        color[n] = GRAY
        for m in after.get(n, ()):
            if m not in color:
                continue
            if color[m] == GRAY or (color[m] == WHITE and visit(m)):
                return True
        color[n] = BLACK
        return False

    return any(color[n] == WHITE and visit(n) for n in after)


def lint(text, mode="light", durable=None, path=None, notes=None):
    """Return the (deterministic, ordered) list of issue strings; [] = clean.

    durable is None, or a parse_ontology_file() result: the durable ontology that
    the spec's USE bullets import from (rule O6). Its own issues come first.

    path is None, or the spec's file path: with it, "unattended" also runs the
    checked rule (5g) and the version-pin rule (5h) against the git repository that holds the spec. Without it
    (the default) no git command runs, so callers that pass only text get the same
    issues as before the rule existed.

    notes is None, or a list: with a path under "unattended", the planned-code notes
    (advisory, never issues) are appended to it.

    mode is one of:
      "light"      -- (default, backward compatible) Constrain + Anchor rules
                       that run on every spec, attended or unattended.
      "converged"  -- light, plus the Tension + Choose full-loop rules and
                       convergence (design spec §4).
      "unattended" -- converged, plus the decision sweep: Decisions present,
                       non-empty, every decision answered.
    """
    if mode not in ("light", "converged", "unattended"):
        raise ValueError("mode must be 'light', 'converged' or 'unattended', got %r" % (mode,))
    issues = []
    spec = parse_spec(text)
    sections = spec["sections"]

    # 1. Required sections present and non-empty.
    for name in REQUIRED_SECTIONS:
        body = find_section(sections, name)
        if body is None:
            issues.append("missing required section '## %s'" % name)
        elif name not in MAY_BE_EMPTY and not any(ln.strip() for ln in body):
            issues.append("section '## %s' is empty" % name)

    reqs = spec["requirements"]
    for bullet in spec["malformed_requirements"]:
        issues.append(
            "Requirements bullet has no R<n> id prefix: '%s'" % bullet[:60]
        )
    req_body = find_section(sections, "Requirements")
    if (
        req_body is not None
        and any(ln.strip() for ln in req_body)
        and not reqs
        and not spec["malformed_requirements"]
    ):
        issues.append("Requirements section contains no '- R<n>: ...' bullets")

    # 2. Numbering: exactly R1..Rn, in order, no gaps, no duplicates.
    nums = [n for n, _ in reqs]
    if reqs and nums != list(range(1, len(nums) + 1)):
        issues.append(
            "requirement ids must be R1..R%d in order without gaps or "
            "duplicates (got %s)"
            % (len(nums), ", ".join("R%d" % n for n in nums))
        )

    # 3 + 4. Per-requirement: modal obligation, no unmeasured vagueness.
    for num, rtext in reqs:
        rtext = strip_proof_hints(rtext)
        if not MODAL_RE.search(rtext):
            issues.append(
                "R%d lacks a modal obligation ('must' or 'shall') — every "
                "requirement is a single testable must-statement" % num
            )
        if not METRIC_RE.search(rtext):
            for term, term_re in _VAGUE_RES:
                if term_re.search(rtext):
                    issues.append(
                        "R%d uses vague term '%s' with no metric — add a "
                        "number or checkable bound" % (num, term)
                    )

    # 5. Acceptance-criteria coverage.
    known = set(nums)
    covered = set()
    for ctext, refs, _owner in spec["criteria"]:
        if not refs:
            issues.append(
                "acceptance criterion references no requirement id: '%s'"
                % ctext[:60]
            )
        for ref in refs:
            if ref in known:
                covered.add(ref)
            else:
                issues.append(
                    "acceptance criterion references unknown requirement R%d"
                    % ref
                )
    for num, _ in reqs:
        if num not in covered:
            issues.append(
                "R%d has no acceptance criterion — add at least one "
                "'- R%d: <runnable check>' line" % (num, num)
            )

    # 5a. [after: ...] hints: every token must be a well-formed id, every id
    # named must be a known requirement, and the after-graph among
    # requirements must not contain a cycle.
    for num, token in spec["malformed_after"]:
        issues.append(
            "R%d [after: ...] has a malformed id '%s'" % (num, token)
        )
    after = spec["after"]
    for num, refs in after.items():
        for ref in refs:
            if ref not in known:
                issues.append(
                    "R%d [after: ...] names unknown requirement R%d" % (num, ref)
                )
    if _after_cycle(after):
        issues.append("after: hints have a cycle")

    # 5c. Runtime-proof hints: well-formed feature ids, a verify skill whenever a
    # feature is named (factory-conductor refuses features without one), and no
    # requirement both [parallel-safe] and [after: ...].
    for num, token in spec["malformed_features"]:
        issues.append("R%d [feature: ...] has a malformed id '%s' (lowercase kebab-case)"
                      % (num, token))
    vs = spec["verify_skill"]
    if any(spec["features"].values()) and not vs:
        issues.append("a requirement names [feature: ...] but the spec has no "
                      "'## Verification' section with a 'Verify skill: <path>' line")
    if vs and (vs.startswith("/") or ".." in vs.split("/")
               or not vs.split("/")[-1].startswith("verify-")):
        issues.append("Verify skill %r must be a repo-relative verify-<app> directory" % vs)
    for num, _ in reqs:
        if spec["parallel_safe"].get(num) and spec["after"].get(num):
            issues.append("R%d is both [parallel-safe] and [after: ...]; pick one" % num)

    # 5f. Proof-tier hints: a known tier, well-formed <feature>:C<n> clause ids, and
    # [tier: ...] and [contract: ...] only together (a clause list with no tier gates
    # nothing; a tier with no clause list names nothing to gate, D3).
    for num, _ in reqs:
        tier = spec["tiers"].get(num)
        if tier is not None and tier not in TIERS:
            issues.append("R%d [tier: ...] has unknown tier '%s'; use one of %s"
                          % (num, tier, ", ".join(TIERS)))
        if spec["contract_hint"].get(num) and tier is None:
            issues.append("R%d has a [contract: ...] hint but no [tier: ...] hint; add "
                          "[tier: <%s>]" % (num, "|".join(TIERS)))
        if tier is not None and not spec["contract_hint"].get(num):
            issues.append("R%d has a [tier: ...] hint but no [contract: ...] hint; add "
                          "[contract: <feature id>:C<n>, ...] or remove the tier" % num)
    for num, token in spec["malformed_clauses"]:
        issues.append("R%d [contract: ...] has a malformed entry '%s'; write it as "
                      "<feature id>:C<n> (lowercase kebab-case feature id, n from 1 with "
                      "no leading zero)" % (num, token))

    # 5b. [cmd: ...] hints: trailing, parseable, non-empty, and C6-clean.
    for bullet in spec["misplaced_cmds"]:
        issues.append("acceptance criterion [cmd: ...] must end the criterion: '%s'"
                      % bullet[:60])
    for (ctext, _refs, _owner), raw in zip(spec["criteria"], spec["commands"]):
        if raw is None:
            continue
        hidden = hidden_chars(raw)
        if hidden:
            # The human approves the command as it is shown; a control, format or odd
            # space character can make the shown line differ from the argv that runs.
            issues.append("acceptance criterion [cmd: ...] contains a hidden or control "
                          "character %s: '%s'" % (", ".join(hidden), _visible(ctext[:60])))
            continue
        argv, why = command_argv(raw)
        if why:
            issues.append("acceptance criterion [cmd: ...] %s: '%s'" % (why, ctext[:60]))
            continue
        for detail in command_rule_violations(argv):
            issues.append("acceptance criterion [cmd: ...] breaks the command rule (C6): "
                          "%s: '%s'" % (detail, ctext[:60]))

    # 5g. [checked: ...] decision hints: trailing, parseable, non-empty, C6-clean (every
    # mode). Whether a decision needs one is the checked rule, below (--unattended).
    for d in spec["decisions"]:
        prose = _CODE_SPAN_RE.sub("", " ".join((d["question"], d["answer"], d["source"])))
        if _CHECKED_ANY_RE.search(prose):
            issues.append("%s [checked: ...] must end the decision, after its "
                          "(source: ...)" % d["id"])
        raw = d["checked"]
        if raw is None:
            continue
        hidden = hidden_chars(raw)
        if hidden:
            issues.append("%s [checked: ...] contains a hidden or control character %s"
                          % (d["id"], ", ".join(hidden)))
            continue
        argv, why = command_argv(raw)
        if why:
            issues.append("%s [checked: ...] %s" % (d["id"], why))
            continue
        for detail in command_rule_violations(argv):
            issues.append("%s [checked: ...] breaks the command rule (C6): %s"
                          % (d["id"], detail))

    # 5d. ## Intake: one well-formed I<10 hex> id per bullet, at least one, no repeat.
    # The copy tripwire is not here: it is advisory (see tripwire_notes).
    for token in spec["malformed_intake"]:
        issues.append("## Intake bullet is not an intake item id (I + 10 hex): %s" % code(token))
    if spec["intake"] and not spec["intake_items"] and not spec["malformed_intake"]:
        issues.append("section '## Intake' names no intake item id ('- I<10 hex>')")
    if spec["evidence"] and not spec["intake"] and not spec["idea"]:
        issues.append("a spec with '## External evidence (untrusted)' needs its '## Intake' "
                      "section (or its '## Idea' section), as intake_request.py or "
                      "idea_request.py wrote it")
    if spec["intake"] and not spec["evidence"]:
        issues.append("a spec with '## Intake' needs its '## External evidence (untrusted)' "
                      "section, as intake_request.py wrote it")
    seen_i = set()
    for iid in spec["intake_items"]:
        if iid in seen_i:
            issues.append("intake item %s is listed twice in '## Intake'" % iid)
        seen_i.add(iid)

    # 5e. ## Idea: exactly one bullet, a lowercase kebab-case slug.
    for token in spec["malformed_ideas"]:
        issues.append("## Idea bullet is not an idea slug (lowercase kebab-case, at most %d "
                      "characters): %s" % (IDEA_SLUG_MAX, code(_visible(token))))
    n_idea = len(spec["ideas"]) + len(spec["malformed_ideas"])
    if spec["idea"] and n_idea == 0:
        issues.append("section '## Idea' names no idea slug ('- <slug>')")
    if n_idea > 1:
        issues.append("section '## Idea' must name exactly one idea slug, not %d" % n_idea)
    if spec["idea"] and not spec["evidence"]:
        issues.append("a spec with '## Idea' needs its '## External evidence (untrusted)' "
                      "section, as idea_request.py wrote it")

    # O1-O6. The ## Ontology section's grammar, names, matrix coverage, INV
    # requirements, distinct TERM values and USE imports from --ontology (every mode;
    # a missing section is a WARN).
    if durable is not None:
        issues += durable["errors"]
    issues += lint_ontology(spec, durable)

    # 6-9. Constrain + Anchor light pass: typed constraints, required truths,
    # and traceability from constraint to RT to requirement (always on).
    issues += lint_light(spec)

    # Tension + Choose full-loop rules, gated behind --converged/--unattended.
    if mode in ("converged", "unattended"):
        issues += lint_converged(spec)
    if mode == "unattended":
        issues += lint_unattended(spec)
        if path is not None:
            issues += checked_decision_issues(spec, path, notes)
            issues += version_pin_issues(spec, path)

    return issues


def lint_ontology(spec, durable=None):
    """Rules O1-O6 on the parsed ## Ontology section (every mode). A spec with no
    section passes here; ontology_warnings() reports it; a '- none' section skips
    O2-O6. durable is the parse_ontology_file() result that USE bullets import
    from, or None when no --ontology file was given."""
    onto = spec["ontology"]
    if onto is None:
        return []
    issues = list(onto["errors"])
    if not onto["none"]:
        eff, import_issues = _resolve_imports(onto, durable)
        issues += import_issues
        issues += _ontology_o2(spec, eff)
        issues += _ontology_o3(spec, eff)
        issues += _ontology_o4(spec, onto)
        issues += _ontology_o5(onto)
    return issues


def _prefix_path(issue, path):
    """'O1: ...' -> 'O1: <path>: ...', so a durable-file issue names the file."""
    return re.sub(r"^(O[0-9]+): ", lambda m: "%s: %s: " % (m.group(1), path), issue, count=1)


def parse_ontology_file(text, path):
    """Parse a durable ontology file (the repo's docs/ontology.md).

    Every bullet outside a fenced code block is an ontology bullet in the
    ontology_grammar.py forms, except the bullets under a '## Proposed' heading:
    those are proposals that only the owner can accept, so they cannot be
    imported. The file's bullets must pass O1, O2 and O5 (O3 and O4 are the
    importing spec's job), and may not hold a USE bullet.

    Returns a dict:
      path      -- the path as given, for messages
      terms     -- {name: TERM entry}
      varsets   -- {name: VARSET entry}
      proposed  -- the set of names that bullets under '## Proposed' declare
      proposed_varsets -- the set of names that VARSET bullets under '## Proposed' declare
      errors    -- issue strings, each naming the path
    """
    main, proposed_bullets = [], []
    heading, fence = None, None
    for line in text.splitlines():
        if fence is not None:
            if re.match(r"^ {0,3}(%s{%d,})\s*$" % (re.escape(fence[0]), fence[1]), line):
                fence = None
            continue
        fm = _FENCE_OPEN_RE.match(line)
        if fm:
            fence = (fm.group(1)[0], len(fm.group(1)))
            continue
        h2 = _H2_RE.match(line)
        if h2 and not line.startswith("###"):
            heading = h2.group(1).strip().lower()
            continue
        m = _BULLET_RE.match(line)
        if m:
            (proposed_bullets if heading == "proposed" else main).append(m.group(1))
    onto = ontology_grammar.parse_section(main)
    errors = list(onto["errors"])
    for use in onto["uses"]:
        errors.append("O6: Ontology bullet 'USE %s' imports from another file, but a durable "
                      "ontology holds its own TERM and VARSET bullets — replace it with the "
                      "TERM (and VARSET) bullets it means" % use["name"])
    if not onto["none"]:
        errors += _ontology_o2({"requirements": []}, onto)
        errors += _ontology_o5(onto)
    proposed, proposed_varsets = set(), set()
    for bullet in proposed_bullets:
        entry, _ = ontology_grammar.parse_bullet(re.sub(r"(?i)^missing\s*:\s*", "", bullet))
        if entry is not None and entry.get("name"):
            proposed.add(entry["name"])
            if entry["kind"] == "varset":
                proposed_varsets.add(entry["name"])
    return {"path": path, "terms": {t["name"]: t for t in onto["terms"]},
            "varsets": {v["name"]: v for v in onto["varsets"]}, "proposed": proposed,
            "proposed_varsets": proposed_varsets,
            "errors": [_prefix_path(e, path) for e in errors]}


def load_ontology_file(path):
    """parse_ontology_file() of the file at path. Raises OSError or UnicodeDecodeError
    when the file cannot be read; main() turns that into exit 2."""
    with open(path, encoding="utf-8") as f:
        return parse_ontology_file(f.read(), path)


def _resolve_imports(onto, durable):
    """Rule O6: resolve the section's USE bullets against the durable file.

    Returns (eff, issues). eff is a copy of onto with each resolved import added:
    its TERM to 'terms', and for a subset import a VARSET entry that holds only the
    subset to 'varsets'. eff['unresolved'] holds the names of imports that failed:
    O2 accepts them as names and skips their cells, so one bad import fails once.
    eff['bare'] holds the names imported with a bare 'USE <Name>' whose durable
    entry has a VARSET, so O2 can say to use the subset form."""
    uses = onto.get("uses", [])
    eff = dict(onto, terms=list(onto["terms"]), varsets=list(onto["varsets"]),
               unresolved=set(), bare=set())
    if not uses:
        return eff, []
    issues = []
    local_terms = {t["name"] for t in onto["terms"]}
    local_varsets = {v["name"] for v in onto["varsets"]}
    for use in uses:
        name = use["name"]
        if name in local_terms:
            issues.append("O1: TERM name '%s' is declared in '## %s' and also imported by "
                          "'USE %s' — remove the local TERM bullet to use the durable one, "
                          "or remove the USE bullet" % (name, ontology_grammar.SECTION, name))
        if use["variants"] is not None and name in local_varsets:
            issues.append("O1: VARSET name '%s' is declared in '## %s' and also imported by "
                          "'USE %s: ...' — keep one: the local VARSET bullet or the USE subset"
                          % (name, ontology_grammar.SECTION, name))
    if durable is None:
        names = ", ".join("'USE %s'" % u["name"] for u in uses)
        issues.append("O6: '## %s' imports with %s, but no durable ontology file was given — "
                      "pass --ontology <file> (the repo's docs/ontology.md), or replace each "
                      "USE bullet with a local TERM bullet" % (ontology_grammar.SECTION, names))
        eff["unresolved"] = {u["name"] for u in uses}
        return eff, issues
    path = durable["path"]
    known = ", ".join(sorted(durable["terms"])) or "(no TERM defined)"
    for use in uses:
        name = use["name"]
        term = durable["terms"].get(name)
        if term is None:
            if name in durable["proposed"]:
                issues.append("O6: 'USE %s' names a bullet under '## Proposed' in %s, which is "
                              "a proposal, not an agreed term — ask the ontology owner to move "
                              "it out of '## Proposed', or define '%s' in this spec"
                              % (name, path, name))
            else:
                issues.append("O6: 'USE %s' names '%s', which is not a TERM in %s — fix the "
                              "name to one of: %s, or ask the ontology owner to add 'TERM %s: "
                              "...' to that file" % (name, name, path, known, name))
            eff["unresolved"].add(name)
            continue
        vs = durable["varsets"].get(name)
        if use["variants"] is None:
            if name not in local_terms:
                eff["terms"].append(dict(term, imported=path))
            if vs is not None:
                eff["bare"].add(name)
                if name in local_varsets:
                    issues.append("O6: '## %s' declares 'VARSET %s', but %s already has 'VARSET "
                                  "%s' — a spec does not fork a durable matrix: remove the local "
                                  "VARSET and write 'USE %s: <variants> over <surfaces>', or ask "
                                  "the ontology owner to change the durable VARSET"
                                  % (ontology_grammar.SECTION, name, path, name, name))
            continue
        if vs is None and name in durable.get("proposed_varsets", ()):
            issues.append("O6: 'USE %s: ...' imports a subset, but 'VARSET %s' is under "
                          "'## Proposed' in %s, which is a proposal, not an agreed matrix — ask "
                          "the ontology owner to move it out of '## Proposed', or write 'USE %s' "
                          "to import the TERM only" % (name, name, path, name))
            eff["unresolved"].add(name)
            continue
        if vs is None:
            issues.append("O6: 'USE %s: ...' imports a subset, but %s has no 'VARSET %s' — "
                          "write 'USE %s' to import the TERM only, or ask the ontology owner "
                          "to add the VARSET" % (name, path, name, name))
            eff["unresolved"].add(name)
            continue
        bad = []
        for label, want, have in (("variant", use["variants"], vs["variants"]),
                                  ("surface", use["surfaces"], vs["surfaces"])):
            outside = [w for w in want if w not in have]
            if outside:
                bad.append("O6: 'USE %s: ...' names %s %s, which %s not in 'VARSET %s' of %s "
                           "(%ss: %s) — import only %ss of that VARSET, or ask the ontology "
                           "owner to add %s"
                           % (name, label + ("s" if len(outside) > 1 else ""),
                              ", ".join("'%s'" % o for o in outside),
                              "are" if len(outside) > 1 else "is", name, path, label,
                              ", ".join(have), label, "them" if len(outside) > 1 else "it"))
        if bad:
            issues += bad
            eff["unresolved"].add(name)
            continue
        if name not in local_terms:
            eff["terms"].append(dict(term, imported=path))
        if name not in local_varsets:
            eff["varsets"].append({"kind": "varset", "name": name,
                                   "variants": list(use["variants"]),
                                   "surfaces": list(use["surfaces"]), "imported": path})
    return eff, issues


def _o2_name(where, name, terms):
    """One O2 issue when name is not a TERM, else None. Names are case-sensitive."""
    if name in terms:
        return None
    return ("O2: %s names '%s', which is not a TERM — add a 'TERM %s: <definition> "
            "(identity: ...)' bullet to '## %s', or fix the name to one of: %s"
            % (where, name, name, ontology_grammar.SECTION,
               ", ".join(sorted(terms)) or "(no TERM defined)"))


def _o2_cell(where, cell, terms, varsets, eff=None):
    """O2 issues for one '<Name>.<variant> x <surface>' cell of an NA line or a hint."""
    name, variant, surface = cell
    eff = eff or {}
    if name in eff.get("unresolved", ()) and name not in varsets:
        return []  # O6 already failed this import
    issue = _o2_name(where, name, terms)
    if issue:
        return [issue]
    vs = varsets.get(name)
    if vs is None:
        if name in eff.get("bare", ()):
            return ["O2: %s names cell '%s.%s x %s', but 'USE %s' imports the TERM only — "
                    "write 'USE %s: <variants> over <surfaces>' to import the cells you cover"
                    % (where, name, variant, surface, name, name)]
        return ["O2: %s names cell '%s.%s x %s', but '%s' has no VARSET — add a 'VARSET %s: "
                "<variant>, <variant> over <surface>' bullet, or drop the cell"
                % (where, name, variant, surface, name, name)]
    if vs.get("imported"):
        fix = "add it to the 'USE %s: ...' subset (it must be in 'VARSET %s' of %s)" % (
            name, name, vs["imported"])
        label = "the imported subset"
    else:
        fix, label = "add it to 'VARSET %s'" % name, "its VARSET"
    out = []
    if variant not in vs["variants"]:
        out.append("O2: %s names variant '%s' of '%s', which is not in %s (variants: %s)"
                   " — fix the variant, or %s"
                   % (where, variant, name, label, ", ".join(vs["variants"]), fix))
    if surface not in vs["surfaces"]:
        out.append("O2: %s names surface '%s' of '%s', which is not in %s (surfaces: %s)"
                   " — fix the surface, or %s"
                   % (where, surface, name, label, ", ".join(vs["surfaces"]), fix))
    return out


def _ontology_o2(spec, onto):
    """Rule O2: every name in terms:, VARSET, STD, NA and [covers: ...] is a TERM, and
    every variant and surface an NA line or a hint names is in that name's VARSET."""
    terms = {t["name"] for t in onto["terms"]} | set(onto.get("unresolved", ()))
    varsets = {v["name"]: v for v in onto["varsets"]}
    issues = []
    for inv in onto["invs"]:
        for name in inv["terms"]:
            issues.append(_o2_name("%s 'terms:'" % inv["id"], name, terms))
    for v in onto["varsets"]:
        issues.append(_o2_name("VARSET %s" % v["name"], v["name"], terms))
    for s in onto["stds"]:
        issues.append(_o2_name("STD %s" % s["name"], s["name"], terms))
    issues = [i for i in issues if i]
    for na in onto["nas"]:
        cell = (na["name"], na["variant"], na["surface"])
        issues += _o2_cell("NA %s.%s x %s" % cell, cell, terms, varsets, onto)
    for num, text in spec["requirements"]:
        cells, errors = ontology_grammar.parse_covers(text)
        issues += [e.replace("O1: ", "O1: R%d " % num, 1) for e in errors]
        for cell in cells:
            issues += _o2_cell("R%d [covers: ...]" % num, cell, terms, varsets, onto)
    return issues


def _cell_name(cell):
    """'<Name>.<variant> x <surface>', the form a hint or an NA line takes."""
    return "%s.%s x %s" % cell


def _ontology_o3(spec, onto):
    """Rule O3: every VARSET cell is covered by one or more [covers: ...] hints or has
    exactly one NA line, and no cell is both. Only the cells of a VARSET whose name is
    a TERM count; a hint or NA line for any other cell is O2's to report, so O3 skips
    it rather than fail the same bad name twice."""
    terms = {t["name"] for t in onto["terms"]} | set(onto.get("unresolved", ()))
    cells = []  # declaration order: VARSET, then variant, then surface
    for v in onto["varsets"]:
        if v["name"] not in terms:
            continue
        for variant in v["variants"]:
            for surface in v["surfaces"]:
                cell = (v["name"], variant, surface)
                if cell not in cells:
                    cells.append(cell)
    covered = {}  # cell -> requirement numbers whose hint covers it
    for num, text in spec["requirements"]:
        for cell in ontology_grammar.parse_covers(text)[0]:
            reqs = covered.setdefault(cell, [])
            if num not in reqs:
                reqs.append(num)
    na_count = {}
    for na in onto["nas"]:
        cell = (na["name"], na["variant"], na["surface"])
        na_count[cell] = na_count.get(cell, 0) + 1
    issues = []
    for cell in cells:
        name, reqs, nas = _cell_name(cell), covered.get(cell, []), na_count.get(cell, 0)
        if not reqs and not nas:
            issues.append("O3: cell '%s' is not covered and not marked NA — add '[covers: %s]' "
                          "to the requirement that proves it, or add the bullet '- NA %s: "
                          "<reason>' to '## %s'"
                          % (name, name, name, ontology_grammar.SECTION))
        if reqs and nas:
            ids = ", ".join("R%d" % n for n in reqs)
            issues.append("O3: cell '%s' is covered by %s and also marked NA — remove the "
                          "'NA %s' line, or remove the cell from the [covers: ...] hint of %s"
                          % (name, ids, name, ids))
        if nas > 1:
            issues.append("O3: cell '%s' has %d NA lines — keep exactly one 'NA %s: <reason>' "
                          "line" % (name, nas, name))
    return issues


def _ontology_o4(spec, onto):
    """Rule O4: every INV names one or more known requirements in 'reqs:'. A missing
    'reqs:' key parses cleanly (O1 allows it), so O4 owns both a missing and an
    empty list."""
    known = sorted({n for n, _ in spec["requirements"]})
    known_text = ", ".join("R%d" % n for n in known) or "(no requirement defined)"
    issues = []
    for inv in onto["invs"]:
        if not inv["reqs"]:
            issues.append("O4: %s names no requirement in 'reqs:' — add 'reqs: R<k>, ...' "
                          "naming the requirements whose checks prove it (known: %s)"
                          % (inv["id"], known_text))
            continue
        for num in inv["reqs"]:
            if num not in known:
                issues.append("O4: %s 'reqs:' names R%d, which is not a requirement — fix the "
                              "id to one of: %s, or add requirement R%d"
                              % (inv["id"], num, known_text, num))
    return issues


def _ontology_o5(onto):
    """Rule O5: a TERM with 'values:' holds two or more distinct values and repeats
    none of them (values are disjoint). A TERM with no 'values:' passes. A list with
    an empty value is O1's to report, so O5 skips it."""
    issues = []
    for term in onto["terms"]:
        values = term["values"]
        if values is None or any(not v for v in values):
            continue
        distinct = list(dict.fromkeys(values))
        if len(distinct) < 2:
            issues.append("O5: TERM %s has %d distinct value%s in 'values:' (%s) — list two or "
                          "more distinct values as 'values: <v1> | <v2>', or drop 'values:' "
                          "when the term has no fixed set"
                          % (term["name"], len(distinct), "" if len(distinct) == 1 else "s",
                             " | ".join(values)))
            continue
        dups = [v for v in distinct if values.count(v) > 1]
        if dups:
            issues.append("O5: TERM %s repeats value %s in 'values:' — values are disjoint, "
                          "so keep each value once"
                          % (term["name"], ", ".join("'%s'" % d for d in dups)))
    return issues


def ontology_warnings(text):
    """Advisory WARN lines, never a lint failure: exactly one when the spec has no
    ## Ontology section (no lint can see whether a change has a second variant, so a
    hard fail would break every spec written before the section existed)."""
    if parse_spec(text)["ontology"] is not None:
        return []
    return ["spec has no '## %s' section — add one: the single bullet '- none' when the "
            "change touches no concept with two or more kinds, else TERM, VARSET, INV<n> "
            "and STD bullets" % ontology_grammar.SECTION]


def tripwire_notes(text):
    """The copy tripwire's advisory notes, one per [cmd: ...] hint that copies 12 or more
    characters from the external-evidence block. Never a lint failure (owner decision:
    a bug report often names the failing test, and an honest check reuses it); the real
    boundary is the human approving every CHECK_COMMAND: line spec_to_tasks.py prints."""
    spec = parse_spec(text)
    return ["acceptance criterion [cmd: ...] copies untrusted evidence: %s: '%s'"
            % (code(hit), ctext[:60])
            for (ctext, _refs, _owner), hit in zip(spec["criteria"], spec["tripwires"]) if hit]


def installed_skill_findings(path):
    """installed_check.check() for the spec at path. A copy of this script without
    installed_check.py beside it (a partial vendoring) gets one NOTE, never a finding."""
    try:
        import installed_check  # lazy: only the CLI runs the installed-skill check
    except ImportError:
        return {"stale": [], "notes": [
            "installed-skill check skipped: installed_check.py is not beside spec_lint.py; "
            "copy the whole spec-first-planning assets directory to turn it on"]}
    return installed_check.check(path)


USAGE = ("usage: spec_lint.py [--converged|--unattended] <spec.md>\n"
         "       spec_lint.py [--converged|--unattended] --ontology <file> <spec.md>\n"
         "       spec_lint.py --survey [--converged|--unattended] [--ontology <file>] <root>")

# The survey counts a tracked Markdown file as a spec only when it has each of these
# headings exactly once, as a whole line.
SURVEY_HEADINGS = ("## Requirements", "## Acceptance criteria", "## Required truths",
                   "## Decisions")


def lint_text(text, mode, durable, path):
    """The single-spec CLI's report for text: (output lines, issue count). Output lines
    are the FAIL, STALE, PIN-RECIPE (--unattended), NOTE and WARN lines, then the
    LINT_RESULT line. A PIN-RECIPE line is not an issue."""
    planned = []  # planned-code notes (--unattended): advisory, never counted
    issues = lint(text, mode=mode, durable=durable, path=path, notes=planned)
    installed = installed_skill_findings(path)
    if mode == "unattended":
        issues += installed["stale"]  # an older installed skill refuses unattended work
    out = ["FAIL: %s" % issue for issue in issues]
    if mode != "unattended":
        out += list(installed["stale"])
    else:  # recipe pins: owner edits, never a FAIL and never counted (R3, INV1)
        out += ["PIN-RECIPE: %s" % note
                for note in recipe_pin_notes(parse_spec(text), path)]
    out += ["NOTE: %s" % note for note in planned + tripwire_notes(text) + installed["notes"]]
    out += ["WARN: %s" % warn for warn in ontology_warnings(text)]
    if issues:
        out.append("LINT_RESULT: FAIL (%d issue(s), mode=%s)" % (len(issues), mode))
    else:
        spec = parse_spec(text)
        out.append("LINT_RESULT: PASS (%d requirement(s), %d acceptance criteria, mode=%s)"
                   % (len(spec["requirements"]), len(spec["criteria"]), mode))
    return out, len(issues)


def is_survey_spec(text):
    """True when text has each SURVEY_HEADINGS line exactly once."""
    lines = [ln.rstrip() for ln in text.splitlines()]
    return all(lines.count(h) == 1 for h in SURVEY_HEADINGS)


def survey(root, mode, durable):
    """--survey: lint every tracked spec of the git repository at root, in path order.
    Prints one SURVEY line per FAIL line, one per distinct STALE or "FAIL: STALE:" line
    (under the first spec that printed it) and a SURVEY_RESULT line that counts the lines printed. Exit 0
    whatever the lint results are; 2 when root is not in a git repository."""
    top = _git_out(root, "rev-parse", "--show-toplevel") if os.path.isdir(root) else None
    if not top or not top.strip():
        print("ERROR: %s is not in a git repository; pass the path of a directory inside "
              "the repository whose specs you want to survey" % root, file=sys.stderr)
        return 2
    top = top.strip()
    listed = _git_out(top, "ls-files", "-z")
    if listed is None:
        print("ERROR: git ls-files failed in %s; check that the repository is readable "
              "and run the survey again" % top, file=sys.stderr)
        return 2
    paths = sorted(f for f in listed.split("\0")
                   if f and f.lower().endswith((".md", ".markdown")))
    specs = with_findings = lines = 0
    seen_stale = set()  # an installed-copy STALE line is the same for every spec
    for rel in paths:
        full = os.path.join(top, rel)
        try:
            with open(full, encoding="utf-8") as f:
                text = f.read()
        except (OSError, UnicodeDecodeError):
            continue  # a tracked file deleted or not UTF-8 in the work tree is no spec
        if not is_survey_spec(text):
            continue
        specs += 1
        out, _count = lint_text(text, mode, durable, full)
        found = []
        for ln in out:
            if ln.startswith(("STALE: ", "FAIL: STALE: ")):
                if ln not in seen_stale:
                    seen_stale.add(ln)
                    found.append(ln)
            elif ln.startswith("FAIL: "):
                found.append(ln)
        for ln in found:
            print("SURVEY: %s: %s" % (rel, ln))
        if found:
            with_findings += 1
            lines += len(found)
    print("SURVEY_RESULT: %d spec(s), %d with findings, %d line(s)"
          % (specs, with_findings, lines))
    return 0


def main(argv):
    args = argv[1:]
    if args and args[0] in ("-h", "--help"):
        print(USAGE)
        return 0
    mode, onto_path, surveying = "light", None, False
    while args and args[0] in ("--converged", "--unattended", "--ontology", "--survey"):
        flag = args.pop(0)
        if flag == "--survey":
            if surveying:
                print(USAGE, file=sys.stderr)
                return 2
            surveying = True
        elif flag == "--ontology":
            if onto_path is not None or not args:
                print(USAGE, file=sys.stderr)
                return 2
            onto_path = args.pop(0)
        elif mode != "light":
            print(USAGE, file=sys.stderr)
            return 2
        else:
            mode = flag[2:]
    if len(args) != 1:
        print(USAGE, file=sys.stderr)
        return 2
    path = args[0]
    durable = None
    if onto_path is not None:
        try:
            durable = load_ontology_file(onto_path)
        except (OSError, UnicodeDecodeError) as exc:
            print("ERROR: cannot read --ontology file %s: %s — pass the path of a readable "
                  "UTF-8 ontology file (the repo's docs/ontology.md)" % (onto_path, exc),
                  file=sys.stderr)
            return 2
    if surveying:
        return survey(path, mode, durable)
    try:
        with open(path, encoding="utf-8") as f:
            text = f.read()
    except OSError as exc:
        print("ERROR: cannot read %s: %s" % (path, exc), file=sys.stderr)
        return 2
    out, count = lint_text(text, mode, durable, path)
    for ln in out:
        print(ln)
    return 1 if count else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv))
