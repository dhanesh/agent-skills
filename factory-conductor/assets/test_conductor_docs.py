#!/usr/bin/env python3
"""test_conductor_docs.py — the documentation of proof-tier trust (R9).

SKILL.md's "What the proof is worth" names each tier (proved, bounded, property,
runtime) with what it proves and what it does not, and the four limits it rests on (the
runner table, the mutant floor, the escape-hatch scan, the `finish` re-run). The reviewer
brief asks the reviewer to search a Rust diff for `assume(`, `admit(` and
`external_body`. SKILL.md and run-protocol.md list `escape-hatch` as a repair, the clause
rule and every `INTEGRATION:` proof outcome. CONDUCTOR_VERSION, LEDGER_VERSION and
SKILL.md's `metadata.version` are the same version (read from SKILL.md, so no test pins
it), README.md has an entry for it, and a run-result envelope that `finish` writes is
attributed to it.

The init report (R8): SKILL.md and run-protocol.md say that `init` reports the first
problem of each bad field, so one `cells` line for each bad task, and that a tier problem
stops `init` before cells are checked. The example `FAIL:` lines in run-protocol.md are
the lines a real `init` prints for the documented plan.
"""
import contextlib
import io
import json
import os
import re
import shutil
import subprocess
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import conductor as C  # noqa: E402
import ledger as L  # noqa: E402
from conductor_testkit import GIT, new_run, repo, write_grant, write_plan_envelope  # noqa: E402,E501
from test_conductor_evidence import add_verify_skill, payload, task  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
SKILL_ROOT = os.path.dirname(HERE)
TIERS = ("proved", "bounded", "property", "runtime")
OUTCOMES = ("pass", "fail", "flaky", "unavailable", "stale-mutant", "uncaught")
TOKENS = ("assume(", "admit(", "external_body")


def skill_version():
    """SKILL.md's `metadata.version`: the one place the version is written."""
    path = os.path.join(SKILL_ROOT, "SKILL.md")
    with open(path, encoding="utf-8") as f:
        m = re.search(r'(?m)^  version: "([0-9]+\.[0-9]+\.[0-9]+)"$', f.read())
    if not m:
        raise AssertionError("SKILL.md has no '  version: \"x.y.z\"' line")
    return m.group(1)


VERSION = skill_version()


def read(*parts):
    with open(os.path.join(SKILL_ROOT, *parts), encoding="utf-8") as f:
        return f.read()


def section(text, heading):
    """The body of the `## <heading>` section, up to the next `## ` heading."""
    m = re.search(r"^## %s\n(.*?)(?=^## |\Z)" % re.escape(heading), text, re.S | re.M)
    if not m:
        raise AssertionError("no '## %s' section" % heading)
    return m.group(1)


def flat(text):
    return " ".join(text.split())


class ProofWorth(unittest.TestCase):
    def setUp(self):
        self.body = section(read("SKILL.md"), "What the proof is worth")

    def tier_item(self, tier):
        m = re.search(r"^- \*\*%s\*\*(.*?)(?=^- \*\*|^\s*$)" % tier, self.body, re.S | re.M)
        self.assertIsNotNone(m, "no '- **%s**' item in What the proof is worth" % tier)
        return flat(m.group(1))

    def test_each_tier_says_what_it_proves_and_what_it_does_not(self):
        for tier in TIERS:
            item = self.tier_item(tier)
            self.assertRegex(item, r"\bproves?\b", tier)
            self.assertRegex(item, r"\bdoes not prove\b|\bproves only\b", tier)

    def test_the_tiers_name_their_tools(self):
        self.assertIn("verus", self.tier_item("proved"))
        self.assertIn("kani", self.tier_item("bounded"))
        for tool in ("proptest", "hypothesis", "fast-check", "rapid"):
            self.assertIn(tool, self.tier_item("property"))

    def test_the_section_names_the_four_limits(self):
        body = flat(self.body)
        self.assertIn("runner table", body)
        self.assertIn("mutant floor", body)
        self.assertIn("escape-hatch scan", body)
        for token in TOKENS:
            self.assertIn("`%s`" % token, body)
        self.assertIn("At `finish`, each proved, bounded or property clause is re-run on the "
                      "integration head", body)
        self.assertIn("`finish` does not re-run it", self.tier_item("runtime"))


class ReviewerBrief(unittest.TestCase):
    def test_the_brief_asks_for_the_three_tokens_in_a_rust_diff(self):
        brief = section(read("SKILL.md"), "The reviewer brief")
        m = re.search(r"```text\n(.*?)```", brief, re.S)
        self.assertIsNotNone(m, "the reviewer brief has no text block")
        text = flat(m.group(1))
        self.assertIn("Rust (.rs) file", text)
        self.assertIn("search its added lines for", text)
        for token in TOKENS:
            self.assertIn("`%s`" % token, text)


class ReviewerSecurityPass(unittest.TestCase):
    """R36: the reviewer brief adds a security pass over four classes, and the review's
    detail line names it."""

    def test_the_brief_names_the_four_security_classes(self):
        brief = section(read("SKILL.md"), "The reviewer brief")
        text = flat(re.search(r"```text\n(.*?)```", brief, re.S).group(1))
        self.assertIn("Security pass:", text)
        for cls in ("injection", "authorization", "input handling", "secrets in the diff"):
            self.assertIn(cls, text.lower())
        self.assertIn("`security:`", text)       # the detail line names the pass


class EvidenceGateDocs(unittest.TestCase):
    def test_skill_md_lists_escape_hatch_as_a_repair(self):
        text = flat(read("SKILL.md"))
        gate = flat(section(read("SKILL.md"), "The evidence gate"))
        self.assertIn("(`escape-hatch <path>:<line>`, the first hit; a repair", gate)
        self.assertIn("`tier-below-required` and `escape-hatch` do not park it but send it "
                      "back as a repair", text)
        self.assertIn("`evidence-diff-unreadable`", gate)

    def test_run_protocol_lists_escape_hatch_as_a_repair(self):
        text = read("references", "run-protocol.md")
        row = [line for line in text.splitlines() if "`escape-hatch <path>:<line>`" in line]
        self.assertEqual(len(row), 1, "one evidence-table row names escape-hatch")
        self.assertIn("a repair, as for `evidence-failed`", row[0])
        self.assertIn("parked `evidence-diff-unreadable`", text)

    def test_both_docs_state_the_clause_rule(self):
        self.assertIn("a clause counts at any tier only when the feature's `## Contract` at "
                      "the head defines it", flat(read("SKILL.md")))
        self.assertIn("The clause rule: a clause counts at any tier only when the "
                      "`## Contract` section", flat(read("references", "run-protocol.md")))

    def test_both_docs_list_the_integration_outcomes(self):
        for doc in (read("SKILL.md"), read("references", "run-protocol.md")):
            text = flat(doc)
            self.assertIn("INTEGRATION: <outcome> <task> proof <feature>:C<n>", text)
            for outcome in OUTCOMES:
                self.assertIn("`%s`" % outcome, text)
        protocol = read("references", "run-protocol.md")
        for outcome in OUTCOMES:
            self.assertRegex(protocol, r"(?m)^\s*\| `%s` \|" % re.escape(outcome))

    def test_the_outcomes_match_the_code(self):
        self.assertEqual(tuple(C.PROOF_OUTCOMES), OUTCOMES)
        self.assertIn("escape-hatch", C.EVIDENCE_REPAIR)
        self.assertIn("evidence-diff-unreadable", C.EVIDENCE_PARK)

    def test_assurance_lines_name_the_integration_head(self):
        self.assertIn("ASSURANCE: <feature> <tier> <clause ids> @<head>",
                      flat(read("SKILL.md")))
        protocol = flat(read("references", "run-protocol.md"))
        self.assertIn("ending ` @<integration head, 12 characters>`", protocol)
        self.assertIn("`assurance: [{feature, tier, clauses, proofs, sha?}]`", protocol)


class Versions(unittest.TestCase):
    def test_all_three_versions_agree(self):
        self.assertEqual(C.CONDUCTOR_VERSION, VERSION)
        self.assertEqual(L.LEDGER_VERSION, VERSION)
        self.assertIn('  version: "%s"\n' % VERSION, read("SKILL.md"))

    def test_the_readme_has_an_entry_for_the_version(self):
        self.assertRegex(read("README.md"), r"(?m)^\*\*%s\.\*\* \S" % re.escape(VERSION))


REPORT_RULE = ("`init` reports the first problem of each bad field: one `cells` line for each "
               "bad task, however many of its cells are bad, and one line for each bad tier "
               "field (`min_tier`, `clauses`), so a task can get two tier lines")
STOP_RULE = ("A tier problem stops `init` before it checks cells: a plan with both prints "
             "only the tier lines")


def subsection(text, heading):
    """The body of the `### <heading>` section, up to the next `##` or `###` heading."""
    m = re.search(r"^### %s\n(.*?)(?=^## |^### |\Z)" % re.escape(heading), text, re.S | re.M)
    if not m:
        raise AssertionError("no '### %s' section" % heading)
    return m.group(1)


class InitReportDocs(unittest.TestCase):
    """Both docs state the one-problem rule and the tier-before-cells order (R8)."""

    def test_skill_md_states_the_rule_and_the_order(self):
        body = flat(section(read("SKILL.md"), "Preconditions"))
        self.assertIn(REPORT_RULE, body)
        self.assertIn(STOP_RULE, body)
        self.assertNotIn("line each", body, "'line each' reads as one line per problem")

    def test_run_protocol_states_the_rule_and_the_order(self):
        body = flat(subsection(read("references", "run-protocol.md"), "init"))
        self.assertIn(REPORT_RULE, body)
        self.assertIn(STOP_RULE, body)


@unittest.skipUnless(shutil.which("git"), "git not installed")
class InitReport(unittest.TestCase):
    """A real `init` on R8's plan (two bad cells in T1, a bad `min_tier` in T2) prints the
    `FAIL:` lines that run-protocol.md shows, and once T2 is fixed, the cells line."""

    FEATURES = {"notes-create": "t1.txt"}

    def plan(self, tier_ok):
        t1 = task("T1", ["notes-create"])
        t1["cells"] = ["Note x api", "1Note.titled x api"]
        t2 = task("T2", ["notes-create"])
        t2["min_tier"] = "runtime" if tier_ok else "best"
        t2["clauses"] = ["notes-create:C1"]
        return payload([t1, t2])

    def fails(self, tier_ok):
        root = repo()
        add_verify_skill(root, self.FEATURES)
        path = write_plan_envelope(root, plan=self.plan(tier_ok))
        write_grant(root, path)
        out, err = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(err):
            rc = C.main(["init", "--plan", path, "--root", root])
        self.assertEqual(rc, 2, out.getvalue() + err.getvalue())
        return [ln for ln in err.getvalue().splitlines() if ln.startswith("FAIL: ")]

    def documented(self):
        body = subsection(read("references", "run-protocol.md"), "init")
        blocks = re.findall(r"^```text\n(.*?)```$", body, re.S | re.M)
        self.assertEqual(len(blocks), 2, "run-protocol.md ### init has two example blocks")
        return [b.splitlines() for b in blocks]

    def test_a_tier_problem_hides_the_cells_problems(self):
        lines = self.fails(tier_ok=False)
        self.assertEqual(lines, ['FAIL: task T2 min_tier: "best" is not one of proved, '
                                 'bounded, property, runtime'])
        self.assertEqual(lines, self.documented()[0])

    def test_two_bad_cells_give_one_line(self):
        lines = self.fails(tier_ok=True)
        self.assertEqual(len(lines), 1, lines)
        self.assertTrue(lines[0].startswith('FAIL: task T1 cells: "Note x api" is not'), lines)
        self.assertEqual(lines, self.documented()[1])


@unittest.skipUnless(shutil.which("git"), "git not installed")
class Envelope(unittest.TestCase):
    """A one-task run, finished with the push asking, writes a run-result envelope that
    names this skill at SKILL.md's version."""

    def out(self, argv):
        buf, ebuf = io.StringIO(), io.StringIO()
        with contextlib.redirect_stdout(buf), contextlib.redirect_stderr(ebuf):
            rc = C.main(argv)
        return rc, buf.getvalue()

    def test_a_run_result_envelope_carries_the_skill_version(self):
        root = repo()
        plan = {"title": "Docs plan", "spec": "docs/spec.md", "coverage": {},
                "uncovered": [],
                "tasks": [{"id": "T1", "requirement_ids": ["R1"], "title": "task T1",
                           "verify": [{"text": "ok", "command": ["true"]}],
                           "depends_on": []}]}
        policy = {"read_only": "auto", "local_reversible": "grant", "push_branch": "ask",
                  "open_pr": "ask"}
        st, _ = new_run(root, plan, policy=policy)
        self.assertEqual(self.out(["start", "T1", "--root", root])[0], 0)
        wt = C.State.load(st.state_path).tasks["T1"]["worktree"]
        with open(os.path.join(wt, "b.txt"), "w") as f:
            f.write("b\n")
        subprocess.run(["git", "-C", wt, "add", "-A"], check=True)
        subprocess.run(["git", "-C", wt, "commit", "-q", "-m", "c"], check=True,
                       env=dict(os.environ, **GIT))
        self.assertEqual(self.out(["verify", "T1", "--root", root])[0], 0)
        self.assertEqual(self.out(["review", "T1", "--verdict", "pass", "--root", root])[0], 0)
        self.assertEqual(self.out(["merge", "T1", "--root", root])[0], 0)
        self.out(["next", "--root", root])
        _, out = self.out(["finish", "--root", root])
        lines = [x for x in out.splitlines() if x.startswith("FINISH: ")]
        self.assertEqual(len(lines), 1, out)
        with open(lines[0][len("FINISH: "):], encoding="utf-8") as f:
            doc = json.load(f)
        self.assertEqual(doc["predicate"]["wasAttributedTo"],
                         {"skill": "factory-conductor", "version": VERSION})


if __name__ == "__main__":
    unittest.main()
