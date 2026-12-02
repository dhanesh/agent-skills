#!/usr/bin/env python3
"""ontology_grammar.py — parser for a spec's `## Ontology` section (rule O1).

A pure, stdlib-only module: every function takes plain strings and returns plain
data plus error strings. It does not import spec_lint.py, so another skill can
vendor this exact file (bug-autopsy parses a post-mortem's `Missing:` bullet with
it).

The section holds either the single bullet `- none`, or bullets of these forms:

  TERM <Name>: <definition> (identity: <key or n/a>; values: <v1 | v2 | ...>; standard: <citation or none>)
  VARSET <Name>: <variant>, <variant>[, ...] over <surface>[, <surface> ...]
  NA <Name>.<variant> x <surface>: <reason>
  INV<n>: <statement> (terms: <Name>, ...; kind: <kind>; reqs: R<k>, ...)
  STD <Name>: <standard> (suite: <conformance suite or none>)
  USE <Name>[: <variant>[, ...] over <surface>[, ...]]

`values:` and `standard:` are optional on a TERM; `identity:` is required. On an
INV, `terms:` and `kind:` are required and `reqs:` may be absent or empty.

Rule O1 is syntax only: bullet grammar, INV ids INV1..INVn in order with no gaps
or duplicates, unique TERM names, unique VARSET names, unique STD names, `kind:`
from the closed set. The cross-reference rules are deliberately left to the
caller (spec_lint.py O2-O5): an undefined name (O2), an uncovered or doubly
marked cell (O3), an INV with no `reqs:` (O4) and a `values:` list with fewer
than two distinct values (O5) all parse cleanly here.

A USE bullet imports a name from a durable ontology file (spec_lint.py
--ontology <file>): `USE <Name>` imports the TERM, and `USE <Name>: <variants>
over <surfaces>` also imports that subset of the name's VARSET. This module checks
only its syntax and that each name has one USE bullet; spec_lint.py resolves the
name against the durable file (rule O6).

A requirement may carry a trailing `[covers: <Name>.<variant> x <surface>, ...]`
hint; parse_covers() parses it with the same cell grammar as an NA bullet. A
'[covers: ...]' inside an inline code span is prose, not a hint, and is skipped.
"""

import re

SECTION = "Ontology"
RULE = "O1"
INV_KINDS = ("identity", "cardinality", "disjoint", "order", "ownership", "completeness")

# A name is one token: a letter, then letters, digits, "_" or "-". No spaces or
# dots, because a cell reference is "<Name>.<variant> x <surface>".
NAME_RE = re.compile(r"[A-Za-z][A-Za-z0-9_-]*")
_REQ_RE = re.compile(r"R[1-9][0-9]*")

# Each field list is anchored on the LAST "(identity:" / "(terms:" / "(suite:" in
# the line (greedy ".*" backtracks from the end), so a definition may itself hold
# parentheses, the same split spec_lint.py uses for required truths.
_TERM_RE = re.compile(r"^TERM\s+(\S+?)\s*:\s*(.*)\(\s*(identity\s*:.*)\)\s*$", re.IGNORECASE)
_VARSET_RE = re.compile(r"^VARSET\s+(\S+?)\s*:\s*(.+?)\s+over\s+(.+)$", re.IGNORECASE)
_NA_RE = re.compile(r"^NA\s+(.+?)\s*:\s+(.*)$", re.IGNORECASE)
_INV_RE = re.compile(r"^INV([0-9]+)\s*:\s*(.*)\(\s*(terms\s*:.*)\)\s*$", re.IGNORECASE)
_STD_RE = re.compile(r"^STD\s+(\S+?)\s*:\s*(.*)\(\s*(suite\s*:.*)\)\s*$", re.IGNORECASE)
_USE_RE = re.compile(r"^USE\s+([^\s:]+)\s*$", re.IGNORECASE)
_USE_SUBSET_RE = re.compile(r"^USE\s+([^\s:]+)\s*:\s*(.+?)\s+over\s+(.+)$", re.IGNORECASE)
# "<Name>.<variant> x <surface>": the variant runs to the first " x ".
_CELL_RE = re.compile(r"^(\S+?)\.(.+?)\s+x\s+(.+)$")
COVERS_RE = re.compile(r"\[covers:\s*([^\]]*)\]", re.IGNORECASE)
# A hint inside an inline code span is prose about the hint, not a hint: the
# alternation consumes each code span first so finditer never looks inside one.
_CODE_OR_COVERS_RE = re.compile(r"(`+).*?\1|" + COVERS_RE.pattern, re.IGNORECASE)

# The bullet's keyword: "INV" may be followed directly by its number.
_KEYWORD_RE = re.compile(r"^(TERM|VARSET|NA|STD|INV|USE)(?=[0-9\s:]|$)", re.IGNORECASE)
_FORMS = {
    "TERM": "TERM <Name>: <definition> (identity: <key or n/a>; values: <v1 | v2>; "
            "standard: <citation or none>)",
    "VARSET": "VARSET <Name>: <variant>, <variant> over <surface>[, <surface>]",
    "NA": "NA <Name>.<variant> x <surface>: <reason>",
    "INV": "INV<n>: <statement> (terms: <Name>, ...; kind: <%s>; reqs: R<k>, ...)"
           % "|".join(INV_KINDS),
    "STD": "STD <Name>: <standard> (suite: <conformance suite or none>)",
    "USE": "USE <Name>, or USE <Name>: <variant>[, ...] over <surface>[, ...]",
}


def _short(text, n=60):
    text = " ".join(str(text).split())
    return text if len(text) <= n else text[:n - 3] + "..."


def _err(bullet, defect, fix):
    return "%s: Ontology bullet '%s': %s — %s" % (RULE, _short(bullet), defect, fix)


def _form_err(bullet, kind, defect):
    return _err(bullet, defect, "write it as '%s'" % _FORMS[kind])


def _fields(raw, bullet, kind, allowed, required):
    """Split 'key: value; key: value' into a dict. Returns (dict, [errors])."""
    out, errors = {}, []
    for part in raw.split(";"):
        if not part.strip():
            errors.append(_form_err(bullet, kind, "has an empty field between ';' separators"))
            continue
        key, sep, value = part.partition(":")
        key = key.strip().lower()
        if not sep or key not in allowed:
            errors.append(_form_err(bullet, kind, "has unknown field '%s' (allowed: %s)"
                                    % (_short(part.strip(), 30), ", ".join(allowed))))
            continue
        if key in out:
            errors.append(_form_err(bullet, kind, "repeats field '%s:'" % key))
            continue
        out[key] = value.strip()
    for key in required:
        if key in out and not out[key]:
            errors.append(_form_err(bullet, kind, "has an empty '%s:' field" % key))
        elif key not in out:
            errors.append(_form_err(bullet, kind, "has no '%s:' field" % key))
    return out, errors


def _name_err(bullet, kind, name):
    if NAME_RE.fullmatch(name):
        return None
    return _form_err(bullet, kind, "has an invalid name '%s' (a letter, then letters, digits, "
                     "'_' or '-')" % _short(name, 30))


def _list(raw, sep):
    return [tok.strip() for tok in raw.split(sep)]


def parse_cell(text):
    """Parse '<Name>.<variant> x <surface>'. Returns (name, variant, surface) or None."""
    m = _CELL_RE.match(" ".join(str(text).split()))
    if not m or not NAME_RE.fullmatch(m.group(1)):
        return None
    return m.group(1), m.group(2).strip(), m.group(3).strip()


def parse_covers(text):
    """Parse every '[covers: ...]' hint in a requirement's text.

    Returns (cells, errors): cells is a list of (name, variant, surface) tuples in
    order; errors names each entry that is not a '<Name>.<variant> x <surface>' cell.
    The caller decides whether the names, variants and surfaces exist (rule O2)."""
    cells, errors = [], []
    for m in _CODE_OR_COVERS_RE.finditer(text):
        if m.group(1) is not None:
            continue  # an inline code span
        for tok in _list(m.group(2), ","):
            cell = parse_cell(tok)
            if cell is None:
                errors.append("%s: [covers: ...] entry '%s' is not a cell — write it as "
                              "'<Name>.<variant> x <surface>'" % (RULE, _short(tok, 40)))
            else:
                cells.append(cell)
    return cells, errors


def strip_covers(text):
    """The text with every '[covers: ...]' hint removed (inline code spans are kept)."""
    return _CODE_OR_COVERS_RE.sub(lambda m: m.group(0) if m.group(1) is not None else "", text)


def parse_bullet(bullet):
    """Parse one Ontology bullet (the text after '- ').

    Returns (entry, errors). entry is a dict with a 'kind' key of 'term', 'varset',
    'na', 'inv', 'std' or 'use' (None when the bullet does not parse); errors is a list of
    O1 error strings (empty when the bullet is well formed)."""
    text = " ".join(str(bullet).split())
    m = _KEYWORD_RE.match(text)
    keyword = m.group(1).upper() if m else None
    if keyword is None:
        return None, [_err(text, "does not start with TERM, VARSET, NA, INV<n>, STD or USE",
                           "start each bullet with one of those keywords, or write the "
                           "single bullet '- none'")]
    return _PARSERS[keyword](text)


def _parse_term(text):
    m = _TERM_RE.match(text)
    if not m:
        return None, [_form_err(text, "TERM", "is malformed (needs a ':' after the name and "
                                "a trailing '(identity: ...)' field list)")]
    name, definition, raw = m.group(1), m.group(2).strip(), m.group(3)
    errors = [e for e in [_name_err(text, "TERM", name)] if e]
    if not definition:
        errors.append(_form_err(text, "TERM", "has an empty definition"))
    fields, ferrs = _fields(raw, text, "TERM", ("identity", "values", "standard"), ("identity",))
    errors += ferrs
    values = None
    if "values" in fields:
        values = _list(fields["values"], "|")
        if any(not v for v in values):
            errors.append(_form_err(text, "TERM", "has an empty value in 'values:' "
                                    "(separate values with ' | ')"))
    entry = {"kind": "term", "name": name, "definition": definition,
             "identity": fields.get("identity", ""), "values": values,
             "standard": fields.get("standard")}
    return entry, errors


def _parse_varset(text):
    m = _VARSET_RE.match(text)
    if not m:
        return None, [_form_err(text, "VARSET", "is malformed (needs a ':' after the name and "
                                "'<variants> over <surfaces>')")]
    name = m.group(1)
    variants, surfaces = _list(m.group(2), ","), _list(m.group(3), ",")
    errors = [e for e in [_name_err(text, "VARSET", name)] if e]
    for label, items, least in (("variant", variants, 2), ("surface", surfaces, 1)):
        if any(not i for i in items):
            errors.append(_form_err(text, "VARSET", "has an empty %s (check the commas)" % label))
        good = [i for i in items if i]
        if len(good) < least:
            errors.append(_form_err(text, "VARSET", "needs %d or more %ss, got %d"
                                    % (least, label, len(good))))
        dups = sorted({i for i in good if good.count(i) > 1})
        if dups:
            errors.append(_form_err(text, "VARSET", "repeats %s %s"
                                    % (label, ", ".join("'%s'" % d for d in dups))))
    entry = {"kind": "varset", "name": name, "variants": [v for v in variants if v],
             "surfaces": [s for s in surfaces if s]}
    return entry, errors


def _parse_na(text):
    m = _NA_RE.match(text)
    cell = parse_cell(m.group(1)) if m else None
    if not m or cell is None:
        return None, [_form_err(text, "NA", "is malformed (needs '<Name>.<variant> x "
                                "<surface>', then ': ' and a reason)")]
    if not m.group(2).strip():
        return None, [_form_err(text, "NA", "has no reason after the ':'")]
    name, variant, surface = cell
    return {"kind": "na", "name": name, "variant": variant, "surface": surface,
            "reason": m.group(2).strip()}, []


def _parse_inv(text):
    m = _INV_RE.match(text)
    if not m:
        return None, [_form_err(text, "INV", "is malformed (needs 'INV<n>:' and a trailing "
                                "'(terms: ...; kind: ...)' field list)")]
    num, statement, raw = int(m.group(1)), m.group(2).strip(), m.group(3)
    errors = []
    if not statement:
        errors.append(_form_err(text, "INV", "has an empty statement"))
    fields, ferrs = _fields(raw, text, "INV", ("terms", "kind", "reqs"), ("terms", "kind"))
    errors += ferrs
    terms = _list(fields["terms"], ",") if fields.get("terms") else []
    for t in terms:
        if not NAME_RE.fullmatch(t):
            errors.append(_form_err(text, "INV", "names an invalid term '%s' in 'terms:'"
                                    % _short(t, 30)))
    kind = fields.get("kind", "").lower()
    if fields.get("kind") and kind not in INV_KINDS:
        errors.append(_form_err(text, "INV", "has kind '%s', which is not one of %s"
                                % (_short(fields["kind"], 30), ", ".join(INV_KINDS))))
    reqs = []
    if fields.get("reqs"):
        for r in _list(fields["reqs"], ","):
            if _REQ_RE.fullmatch(r):
                reqs.append(int(r[1:]))
            else:
                errors.append(_form_err(text, "INV", "has '%s' in 'reqs:', which is not an "
                                        "R<n> id" % _short(r, 30)))
    entry = {"kind": "inv", "num": num, "id": "INV%d" % num, "statement": statement,
             "terms": [t for t in terms if t], "inv_kind": kind,
             "reqs": reqs, "has_reqs": "reqs" in fields}
    return entry, errors


def _parse_std(text):
    m = _STD_RE.match(text)
    if not m:
        return None, [_form_err(text, "STD", "is malformed (needs a ':' after the name and a "
                                "trailing '(suite: ...)' field)")]
    name, standard, raw = m.group(1), m.group(2).strip(), m.group(3)
    errors = [e for e in [_name_err(text, "STD", name)] if e]
    if not standard:
        errors.append(_form_err(text, "STD", "has an empty standard"))
    fields, ferrs = _fields(raw, text, "STD", ("suite",), ("suite",))
    errors += ferrs
    return {"kind": "std", "name": name, "standard": standard,
            "suite": fields.get("suite", "")}, errors


def _parse_use(text):
    m = _USE_RE.match(text)
    if m:
        name = m.group(1)
        errors = [e for e in [_name_err(text, "USE", name)] if e]
        return {"kind": "use", "name": name, "variants": None, "surfaces": None}, errors
    m = _USE_SUBSET_RE.match(text)
    if not m:
        return None, [_form_err(text, "USE", "is malformed (needs a name alone, or a name, "
                                "':' and '<variants> over <surfaces>')")]
    name = m.group(1)
    variants, surfaces = _list(m.group(2), ","), _list(m.group(3), ",")
    errors = [e for e in [_name_err(text, "USE", name)] if e]
    for label, items in (("variant", variants), ("surface", surfaces)):
        if any(not i for i in items):
            errors.append(_form_err(text, "USE", "has an empty %s (check the commas)" % label))
        good = [i for i in items if i]
        dups = sorted({i for i in good if good.count(i) > 1})
        if dups:
            errors.append(_form_err(text, "USE", "repeats %s %s"
                                    % (label, ", ".join("'%s'" % d for d in dups))))
    entry = {"kind": "use", "name": name, "variants": [v for v in variants if v],
             "surfaces": [s for s in surfaces if s]}
    return entry, errors


_PARSERS = {"TERM": _parse_term, "VARSET": _parse_varset, "NA": _parse_na,
            "INV": _parse_inv, "STD": _parse_std, "USE": _parse_use}


def parse_section(bullets):
    """Parse the bullets of a `## Ontology` section (each the text after '- ').

    Returns a dict:
      none     -- True when the section is exactly the single bullet '- none'
      terms    -- list of TERM entries     {name, definition, identity, values, standard}
      varsets  -- list of VARSET entries   {name, variants, surfaces}
      nas      -- list of NA entries       {name, variant, surface, reason}
      invs     -- list of INV entries      {num, id, statement, terms, inv_kind, reqs, has_reqs}
      stds     -- list of STD entries      {name, standard, suite}
      uses     -- list of USE entries      {name, variants, surfaces}; variants and
                  surfaces are None for 'USE <Name>' (the TERM only)
      errors   -- list of O1 error strings, in bullet order then whole-section checks
    """
    out = {"none": False, "terms": [], "varsets": [], "nas": [], "invs": [], "stds": [],
           "uses": [], "errors": []}
    bullets = [" ".join(str(b).split()) for b in bullets]
    bullets = [b for b in bullets if b]
    if not bullets:
        out["errors"].append("%s: section '## %s' has no bullets — write the single bullet "
                             "'- none', or TERM, VARSET, NA, INV<n>, STD and USE bullets"
                             % (RULE, SECTION))
        return out
    nones = [b for b in bullets if b.lower() == "none"]
    if nones:
        if len(bullets) == 1:
            out["none"] = True
            return out
        out["errors"].append("%s: section '## %s' mixes '- none' with other bullets — "
                             "remove '- none', or remove the other bullets" % (RULE, SECTION))
    for b in bullets:
        if b.lower() == "none":
            continue
        entry, errors = parse_bullet(b)
        out["errors"] += errors
        if entry is not None:
            out[entry["kind"] + "s"].append(entry)

    nums = [e["num"] for e in out["invs"]]
    if nums and nums != list(range(1, len(nums) + 1)):
        out["errors"].append("%s: invariant ids must be INV1..INV%d in order without gaps or "
                             "duplicates (got %s) — renumber the INV bullets"
                             % (RULE, len(nums), ", ".join("INV%d" % n for n in nums)))
    for kind, label in (("terms", "TERM"), ("varsets", "VARSET"), ("stds", "STD"),
                        ("uses", "USE")):
        names = [e["name"] for e in out[kind]]
        for dup in sorted({n for n in names if names.count(n) > 1}):
            out["errors"].append("%s: %s name '%s' is declared %d times — keep one %s bullet "
                                 "per name" % (RULE, label, dup, names.count(dup), label))
    return out
