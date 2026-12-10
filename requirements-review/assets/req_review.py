#!/usr/bin/env python3
"""req_review.py: the mechanical half of a requirements review.

Two commands, stdlib only, no network, no model:

  scan <input>                      lexical smells, TBD markers and coverage sweeps
  check-report <report> --source <input>
                                    the report has its sections, every finding is
                                    complete, every quote occurs in the input, and
                                    the report claims no verdict a review cannot give

scan always exits 0 when it can read the input (its lines are findings, not a
verdict). check-report exits 0 on PASS and 1 on FAIL. Both exit 2 when an input
cannot be read or is empty.
"""
import argparse
import re
import sys
import unicodedata

# Smell lists: Femmer et al. 2017 (requirements smells) and the ISO/IEC/IEEE 29148
# list of terms to avoid. A smell is a prompt to look, not a defect by itself.
SMELLS = {
    "vague": r"user[- ]friendly|easy|easily|intuitive|simple|simply|fast|quick|quickly|"
             r"efficient|efficiently|flexible|robust|seamless|seamlessly|modern|"
             r"appropriate|adequate|reasonable|sufficient|scalable|high[- ]performance|"
             r"state[- ]of[- ]the[- ]art|optimal|best|nice|clean|smooth|responsive|secure|"
             r"after a while|soon|later|timely|regularly|periodically|in a timely manner",
    "comparative": r"better|faster|slower|more|less|improved?|enhanced?|"
                   r"optimi[sz]e[ds]?|minimi[sz]e[ds]?|maximi[sz]e[ds]?|increased?|reduced?",
    "loophole": r"if possible|as far as possible|where possible|where applicable|"
                r"if needed|as needed|if necessary|as appropriate|when appropriate|"
                r"to the extent possible",
    "open-ended": r"etc\.?|and so on|and/or|including but not limited to|among others",
    "weak-obligation": r"should|might|could|may|would like|ideally|nice to have",
}
SMELL_RES = {k: re.compile(r"(?<![\w-])(?:%s)(?![\w-])" % v, re.I) for k, v in SMELLS.items()}
TBD_RE = re.compile(r"(?<!\w)(TBD|TBC|TODO|XXX|\?\?\?|to be (?:decided|defined|confirmed|determined)|"
                    r"to (?:confirm|decide)|pending (?:decision|confirmation|approval))(?!\w)", re.I)

# The NFR categories after ISO/IEC 25010, plus privacy and operations, which
# product documents often leave out. "mentioned" means a keyword occurs; it does
# not mean the category is covered well.
NFR = {
    "performance": r"latency|response time|throughput|per second|page load|loads?(?:ing)? (?:time|in|fast|quickly)|"
                   r"performance|fast|slow|speed|"
                   r"\d+\s?(?:ms|milliseconds|seconds|s)\b|concurrent|peak",
    "security": r"security|secure|authenticat|authori[sz]|log ?in|sign ?in|permission|role|"
                r"access control|encrypt|password|token|fraud|abuse|spam",
    "privacy": r"privacy|personal data|personally|PII|GDPR|CCPA|consent|retention|anonymi|"
               r"data protection",
    "usability-accessibility": r"accessib|WCAG|screen reader|usability|keyboard|contrast|"
                               r"locali[sz]|translat|language",
    "reliability": r"availability|available|uptime|outage|retry|retries|failover|backup|"
                   r"recover|downtime|SLA|SLO|error rate",
    "compatibility": r"browser|device|mobile|desktop|iOS|Android|integrat|API|compatib|"
                     r"platform|version",
    "operations": r"monitor|alert|audit|logging|logs?\b|metric|dashboard|support team|"
                  r"on-?call|report(?:ing)?\b",
}
NFR_RES = {k: re.compile(v, re.I) for k, v in NFR.items()}
SWEEPS = {
    "failure-cases": re.compile(r"error|fail|invalid|edge case|exception|timeout|unavailable|"
                                r"what happens if|reject|declin|cancel", re.I),
    "acceptance-criteria": re.compile(r"acceptance criteri|given\b.*\bwhen\b.*\bthen\b|"
                                      r"done when|definition of done|success metric|"
                                      r"success criteri|measured by|we will know", re.I),
    "out-of-scope": re.compile(r"out of scope|non-goal|not in scope|won'?t\b|will not\b|"
                               r"excluded", re.I),
    "users-stakeholders": re.compile(r"\buser|customer|persona|stakeholder|admin|"
                                     r"\bas an? \w+", re.I),
}

REQUIRED_SECTIONS = [
    "Summary",
    "What this review cannot tell you",
    "Findings",
    "Questions for stakeholders",
    "Scenarios to play back",
    "Checks run",
]
KINDS = {
    "ambiguity", "vague-term", "missing-fit-criterion", "missing-failure-case",
    "missing-nfr", "conflict", "undefined-term", "missing-stakeholder", "scope",
    "tbd", "missing-goal", "volatility",
}
SEVERITIES = {"high", "medium", "low"}
# A review cannot show that requirements are complete or valid: that needs the
# stakeholders (see references/checklist.md, "Who can check what").
VERDICT_RE = re.compile(
    r"(?:requirements|spec(?:ification)?|document|prd|story|stories)\s+(?:is|are)\s+"
    r"(?:now\s+)?(?:complete|ready|valid|correct|done|good to go)\b|ready for (?:development|"
    r"engineering|build)|no gaps|nothing (?:is )?missing|fully (?:complete|specified)", re.I)
NEGATION_RE = re.compile(r"\b(?:cannot|can't|can not|not|no review|whether|unless)\b", re.I)
MIN_QUOTE = 8


def read_text(path):
    try:
        with open(path, encoding="utf-8") as fh:
            text = fh.read()
    except (OSError, UnicodeDecodeError) as exc:
        print("ERROR: cannot read %s: %s" % (path, exc), file=sys.stderr)
        sys.exit(2)
    if not text.strip():
        print("ERROR: %s is empty" % path, file=sys.stderr)
        sys.exit(2)
    return text


def prose_lines(text):
    """Yield (line number, line) for prose: no fenced code, no blank lines."""
    fence = None
    for n, line in enumerate(text.splitlines(), 1):
        s = line.strip()
        m = re.match(r"(`{3,}|~{3,})", s)
        if m:
            if fence is None:
                fence = m.group(1)[0]
            elif s.startswith(fence * 3):
                fence = None
            continue
        if fence is None and s:
            yield n, line


def clip(s, width=100):
    s = " ".join(s.split())
    return s if len(s) <= width else s[: width - 3] + "..."


def scan(path):
    text = read_text(path)
    lines = list(prose_lines(text))
    words = sum(len(l.split()) for _, l in lines)
    print("INPUT: %s lines=%d words=%d" % (path, len(text.splitlines()), words))
    smells = tbd = 0
    for n, line in lines:
        if line.lstrip().startswith("#"):
            continue  # headings name topics; they hold no requirement
        for kind, rx in SMELL_RES.items():
            if kind == "comparative" and re.search(r"\d", line):
                continue  # a number on the line gives the comparison its measure
            for m in rx.finditer(line):
                smells += 1
                print('SMELL: %d %s "%s" :: %s' % (n, kind, m.group(0), clip(line)))
        for m in TBD_RE.finditer(line):
            tbd += 1
            print('TBD: %d "%s" :: %s' % (n, m.group(0), clip(line)))
    missing = 0
    for cat, rx in NFR_RES.items():
        hits = [str(n) for n, l in lines if rx.search(l)]
        if hits:
            print("NFR: %s mentioned lines=%s" % (cat, ",".join(hits[:12])))
        else:
            missing += 1
            print("NFR: %s not-mentioned" % cat)
    for name, rx in SWEEPS.items():
        hits = [str(n) for n, l in lines if rx.search(l)]
        print("SWEEP: %s %s" % (name, ("mentioned lines=" + ",".join(hits[:12])) if hits else "not-mentioned"))
    print("SCAN_RESULT: %d smells, %d tbd, %d of %d nfr categories not mentioned"
          % (smells, tbd, missing, len(NFR)))
    return 0


def norm(s):
    s = unicodedata.normalize("NFKC", s)
    s = s.replace("‘", "'").replace("’", "'").replace("“", '"').replace("”", '"')
    s = re.sub(r"[*_`]", "", s)  # Markdown emphasis differs between the input and a quote
    return " ".join(s.split()).lower()


def sections(text):
    """Map each level-2 heading (lowercased) to its body text."""
    out, name, buf = {}, None, []
    for line in text.splitlines():
        m = re.match(r"##\s+(.+?)\s*$", line)
        if m and not line.startswith("###"):
            if name is not None:
                out[name] = "\n".join(buf)
            name, buf = m.group(1).strip().lower(), []
        elif name is not None:
            buf.append(line)
    if name is not None:
        out[name] = "\n".join(buf)
    return out


def find_section(secs, title):
    t = title.lower()
    for k, v in secs.items():
        if k.startswith(t):
            return v
    return None


def check_report(report_path, source_path):
    report = read_text(report_path)
    source = norm(read_text(source_path))
    fails = []
    secs = sections(report)
    for title in REQUIRED_SECTIONS:
        body = find_section(secs, title)
        if body is None:
            fails.append("missing section '## %s'" % title)
        elif not body.strip():
            fails.append("section '## %s' is empty" % title)

    findings = find_section(secs, "Findings") or ""
    blocks = re.split(r"(?m)^###\s+", findings)[1:]
    if not blocks and find_section(secs, "Findings") is not None:
        fails.append("'## Findings' has no '### ' finding")
    quotes = 0
    for block in blocks:
        title = clip(block.splitlines()[0], 60)
        fields = {}
        for line in block.splitlines()[1:]:
            m = re.match(r"\s*[-*]\s+(Where|Kind|Severity|Ask)\s*:\s*(.*)$", line, re.I)
            if m:
                fields.setdefault(m.group(1).lower(), m.group(2).strip())
        for f in ("where", "kind", "severity", "ask"):
            if not fields.get(f):
                fails.append("finding '%s' has no '- %s:' line" % (title, f.capitalize()))
        kind = fields.get("kind", "").strip().lower()
        if kind and kind not in KINDS:
            fails.append("finding '%s' has unknown kind '%s'" % (title, kind))
        sev = fields.get("severity", "").strip().lower()
        if sev and sev not in SEVERITIES:
            fails.append("finding '%s' has unknown severity '%s'" % (title, sev))
        where = fields.get("where", "")
        if where and where.lower() not in ("(whole document)", "(missing)"):
            qs = re.findall(r'"([^"]+)"|“([^”]+)”', where)
            qs = [a or b for a, b in qs]
            if not qs:
                fails.append("finding '%s': Where is neither a quote nor (whole document) nor (missing)" % title)
            for q in qs:
                quotes += 1
                if len(q.strip()) < MIN_QUOTE:
                    fails.append("finding '%s': quote \"%s\" is shorter than %d characters"
                                 % (title, q, MIN_QUOTE))
                elif norm(q) not in source:
                    fails.append("finding '%s': quote \"%s\" does not occur in the source"
                                 % (title, clip(q, 60)))

    qsec = find_section(secs, "Questions for stakeholders") or ""
    if find_section(secs, "Questions for stakeholders") is not None and not re.search(r"(?m)^\s*(?:[-*]|\d+\.)\s+.*\?", qsec):
        fails.append("'## Questions for stakeholders' has no list item that asks a question")

    for n, line in enumerate(report.splitlines(), 1):
        m = VERDICT_RE.search(line)
        if m and not NEGATION_RE.search(line):
            fails.append("line %d claims a verdict a review cannot give: '%s'" % (n, m.group(0)))

    for f in fails:
        print("REPORT: FAIL %s" % f)
    print("REPORT: findings=%d quotes=%d" % (len(blocks), quotes))
    print("REPORT_RESULT: %s" % ("FAIL" if fails else "PASS"))
    return 1 if fails else 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("scan", help="lexical smells, TBD markers and coverage sweeps")
    s.add_argument("input")
    c = sub.add_parser("check-report", help="check a review report against its source")
    c.add_argument("report")
    c.add_argument("--source", required=True)
    a = ap.parse_args(argv)
    if a.cmd == "scan":
        return scan(a.input)
    return check_report(a.report, a.source)


if __name__ == "__main__":
    sys.exit(main())
