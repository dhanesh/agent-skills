#!/usr/bin/env python3
"""Checks the software-factory plugin package (spec: docs/factory/2026-12-16-software-factory-plugin-spec.md).

It proves R1, R2, R4, R5 and R6 of that spec:

- R1: .claude-plugin/plugin.json lists exactly the factory set, and each entry is a skill.
- R2: .claude-plugin/marketplace.json lists software-factory with source "./".
- R4: commands/build.md has a routing table with one starting skill per row, and every
      skill it names is in the manifest.
- R5: the executor agent has no Agent tool; the reviewer has no Agent, Edit, Write or
      NotebookEdit tool.
- R6: every sibling that factory-pipeline calls (its TOOLS map) and factory-conductor is
      in the manifest, and no non-factory skill is.

Each check is a pure function over a repo root, so the negative cases run each check on
a copy of the repo with one planted fault. Stdlib only, offline, writes only to a temp dir.
"""
import ast
import json
import os
import re
import shutil
import sys
import tempfile
import unittest

REPO = os.path.abspath(os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

# The factory set of the spec, "Factory set" section. Change both together.
FACTORY_SET = {
    "idea-validation", "requirements-review", "spec-first-planning", "clean-code",
    "factory-conductor", "factory-pipeline", "crafting-self-prompting-loops",
    "verifier-installer", "test-safety-net", "verification-skill-forge",
    "agent-ready-rails", "security-posture-audit",
    "release-conductor", "incident-watch", "ops-intake", "bug-autopsy", "growth-review",
}
EXECUTOR_FORBIDDEN = {"Agent", "Task"}
REVIEWER_FORBIDDEN = {"Agent", "Task", "Edit", "Write", "NotebookEdit", "MultiEdit"}


class Fault(Exception):
    """One broken rule, with the spec requirement it breaks."""


def _load(root, rel):
    with open(os.path.join(root, rel), encoding="utf-8") as fh:
        return json.load(fh)


def manifest_skills(root):
    """The skill directory names that plugin.json lists, in order."""
    data = _load(root, ".claude-plugin/plugin.json")
    if data.get("name") != "software-factory":
        raise Fault("R1: plugin name is %r, not 'software-factory'" % data.get("name"))
    names = []
    for entry in data.get("skills") or []:
        if not entry.startswith("./") or ".." in entry:
            raise Fault("R1: skills entry %r must start with ./ and stay in the repo" % entry)
        names.append(entry[2:].rstrip("/"))
    return names


def check_manifest(root):
    """R1 and R6: the list is the factory set, every entry is a skill, no duplicate."""
    names = manifest_skills(root)
    if len(names) != len(set(names)):
        raise Fault("R1: duplicate skills entry")
    for n in names:
        if not os.path.isfile(os.path.join(root, n, "SKILL.md")):
            raise Fault("R6: listed skill %r has no SKILL.md" % n)
    extra = set(names) - FACTORY_SET
    if extra:
        raise Fault("R6: non-factory skill(s) in the manifest: %s" % ", ".join(sorted(extra)))
    missing = FACTORY_SET - set(names)
    if missing:
        raise Fault("R1: factory skill(s) missing from the manifest: %s" % ", ".join(sorted(missing)))


def pipeline_siblings(root):
    """The sibling skills factory-pipeline can call, read from its code (phase 2 R4).

    Every string literal in pipeline.py that names a skill directory of the repo counts:
    the TOOLS map keys, the find_tool arguments and the (skill, path) constants such as
    CONDUCTOR. This over-includes on purpose; no sibling name is written by hand here.
    """
    with open(os.path.join(root, "factory-pipeline/assets/pipeline.py"), encoding="utf-8") as fh:
        tree = ast.parse(fh.read())
    skills = {d for d in os.listdir(root) if os.path.isfile(os.path.join(root, d, "SKILL.md"))}
    found = {n.value for n in ast.walk(tree)
             if isinstance(n, ast.Constant) and isinstance(n.value, str) and n.value in skills}
    if not {"factory-conductor", "ops-intake"} <= found:
        raise Fault("R6: pipeline.py names neither factory-conductor nor ops-intake; "
                    "the sibling scan is broken")
    return found


def check_siblings(root):
    """R6: every pipeline sibling is in the manifest, so a plugin install finds it."""
    missing = pipeline_siblings(root) - set(manifest_skills(root))
    if missing:
        raise Fault("R6: factory-pipeline sibling(s) not in the manifest: %s" % ", ".join(sorted(missing)))


def check_marketplace(root):
    """R2: one software-factory entry whose source is ./"""
    data = _load(root, ".claude-plugin/marketplace.json")
    hits = [p for p in data.get("plugins") or [] if p.get("name") == "software-factory"]
    if len(hits) != 1:
        raise Fault("R2: expected one software-factory entry, found %d" % len(hits))
    if hits[0].get("source") not in ("./", "."):
        raise Fault("R2: software-factory source is %r, not './'" % hits[0].get("source"))


def routing_rows(root):
    """The (request class, skills named) rows of the routing table in commands/build.md."""
    with open(os.path.join(root, "commands/build.md"), encoding="utf-8") as fh:
        lines = fh.read().splitlines()
    rows, in_table = [], False
    for line in lines:
        if line.startswith("| Request class |"):
            in_table = True
            continue
        if in_table:
            if not line.startswith("|"):
                break
            if set(line.replace("|", "").strip()) <= set("-: "):
                continue
            cells = [c.strip() for c in line.strip().strip("|").split("|")]
            rows.append((cells[0], re.findall(r"`([a-z0-9-]+)`", cells[-1])))
    return rows


def check_router(root):
    """R4: a routing table exists, each row names one skill, each skill is packaged,
    and the command says it skips no human gate."""
    rows = routing_rows(root)
    if not rows:
        raise Fault("R4: no routing table in commands/build.md")
    packaged = set(manifest_skills(root))
    for cls, skills in rows:
        if len(skills) != 1:
            raise Fault("R4: row %r names %d skills, not exactly one" % (cls, len(skills)))
        if skills[0] not in packaged:
            raise Fault("R4: row %r routes to %r, which is not in the manifest" % (cls, skills[0]))
    with open(os.path.join(root, "commands/build.md"), encoding="utf-8") as fh:
        if "skips no human gate" not in fh.read():
            raise Fault("R4: commands/build.md does not state that it skips no human gate")


def agent_tools(root, rel):
    """The tools line of an agent file's frontmatter, as a set. None means 'all tools'."""
    with open(os.path.join(root, rel), encoding="utf-8") as fh:
        text = fh.read()
    m = re.match(r"---\n(.*?)\n---\n", text, re.S)
    if not m:
        raise Fault("R5: %s has no frontmatter" % rel)
    t = re.search(r"^tools:\s*(.+)$", m.group(1), re.M)
    if not t:
        return None
    return {x.strip() for x in t.group(1).split(",") if x.strip()}


def check_agents(root):
    """R5: each role's tool list is explicit and leaves out what its brief forbids."""
    for rel, forbidden in (("agents/factory-executor.md", EXECUTOR_FORBIDDEN),
                           ("agents/factory-reviewer.md", REVIEWER_FORBIDDEN),
                           ("agents/factory-verifier.md", REVIEWER_FORBIDDEN)):
        tools = agent_tools(root, rel)
        if tools is None:
            raise Fault("R5: %s has no tools line, so it inherits every tool" % rel)
        bad = tools & forbidden
        if bad:
            raise Fault("R5: %s lists forbidden tool(s): %s" % (rel, ", ".join(sorted(bad))))
    listed = set(_load(root, ".claude-plugin/plugin.json").get("agents") or [])
    for rel in ("agents/factory-executor.md", "agents/factory-reviewer.md",
                "agents/factory-verifier.md"):
        if "./" + rel not in listed:
            raise Fault("R5: plugin.json does not list ./%s" % rel)


AGENT_TYPES = ("software-factory:factory-executor", "software-factory:factory-reviewer",
               "software-factory:factory-verifier")
NOT_YET = "does not dispatch these agents yet"


def check_readme_claim(root):
    """Phase 2 R3: the README calls the agents' limits enforced only when the conductor
    dispatches all three agent types, and drops the "not yet" sentence once it does."""
    with open(os.path.join(root, "factory-conductor/SKILL.md"), encoding="utf-8") as fh:
        text = fh.read()
    wired = all(t in text for t in AGENT_TYPES)
    with open(os.path.join(root, "README.md"), encoding="utf-8") as fh:
        readme = fh.read()
    if wired and NOT_YET in readme:
        raise Fault("R3: README says the agents are not dispatched yet, but factory-conductor "
                    "names all three agent types")
    if not wired and NOT_YET not in readme:
        raise Fault("R3: README claims the agents are dispatched, but factory-conductor does "
                    "not name all three agent types")


CHECKS = (check_manifest, check_siblings, check_marketplace, check_router, check_agents,
          check_readme_claim)


class RealRepo(unittest.TestCase):
    """The shipped package passes every check."""

    def test_all_checks_pass(self):
        for check in CHECKS:
            with self.subTest(check=check.__name__):
                check(REPO)


class PlantedFaults(unittest.TestCase):
    """Each check fails on a copy of the repo with one planted fault (R6, R7 negatives)."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="plugin-manifest-")
        self.root = os.path.join(self.tmp, "repo")
        keep = {".claude-plugin", "commands", "agents"} | FACTORY_SET | {"okf-site-kit"}
        os.mkdir(self.root)
        for name in keep:
            src = os.path.join(REPO, name)
            if os.path.isdir(src):
                if name in FACTORY_SET or name == "okf-site-kit":
                    # A skill needs only SKILL.md here, plus the pipeline source.
                    os.makedirs(os.path.join(self.root, name))
                    shutil.copy(os.path.join(src, "SKILL.md"), os.path.join(self.root, name))
                else:
                    shutil.copytree(src, os.path.join(self.root, name))
        shutil.copy(os.path.join(REPO, "README.md"), self.root)
        os.makedirs(os.path.join(self.root, "factory-pipeline/assets"))
        shutil.copy(os.path.join(REPO, "factory-pipeline/assets/pipeline.py"),
                    os.path.join(self.root, "factory-pipeline/assets"))

    def tearDown(self):
        shutil.rmtree(self.tmp)

    def edit_json(self, rel, fn):
        p = os.path.join(self.root, rel)
        with open(p, encoding="utf-8") as fh:
            data = json.load(fh)
        fn(data)
        with open(p, "w", encoding="utf-8") as fh:
            json.dump(data, fh)

    def edit_text(self, rel, old, new):
        p = os.path.join(self.root, rel)
        with open(p, encoding="utf-8") as fh:
            text = fh.read()
        self.assertIn(old, text)
        with open(p, "w", encoding="utf-8") as fh:
            fh.write(text.replace(old, new, 1))

    def assertFault(self, check, req):
        with self.assertRaises(Fault) as cm:
            check(self.root)
        self.assertTrue(str(cm.exception).startswith(req + ":"), str(cm.exception))

    def test_copy_is_clean(self):
        for check in CHECKS:
            check(self.root)

    def test_listed_skill_without_skill_md(self):
        os.remove(os.path.join(self.root, "bug-autopsy/SKILL.md"))
        self.assertFault(check_manifest, "R6")

    def test_non_factory_skill_listed(self):
        self.edit_json(".claude-plugin/plugin.json", lambda d: d["skills"].append("./okf-site-kit"))
        self.assertFault(check_manifest, "R6")

    def test_factory_skill_missing(self):
        self.edit_json(".claude-plugin/plugin.json", lambda d: d["skills"].remove("./clean-code"))
        self.assertFault(check_manifest, "R1")

    def test_pipeline_sibling_missing(self):
        self.edit_json(".claude-plugin/plugin.json", lambda d: d["skills"].remove("./ops-intake"))
        self.assertFault(check_siblings, "R6")

    def test_conductor_missing(self):
        self.edit_json(".claude-plugin/plugin.json", lambda d: d["skills"].remove("./factory-conductor"))
        self.assertFault(check_siblings, "R6")

    def test_marketplace_wrong_source(self):
        def bad(d):
            d["plugins"][0]["source"] = "./elsewhere"
        self.edit_json(".claude-plugin/marketplace.json", bad)
        self.assertFault(check_marketplace, "R2")

    def test_router_row_with_two_skills(self):
        self.edit_text("commands/build.md", "| `idea-validation` |",
                       "| `idea-validation` or `spec-first-planning` |")
        self.assertFault(check_router, "R4")

    def test_router_routes_outside_package(self):
        self.edit_text("commands/build.md", "| `idea-validation` |", "| `okf-site-kit` |")
        self.assertFault(check_router, "R4")

    def test_router_drops_gate_statement(self):
        self.edit_text("commands/build.md", "skips no human gate", "keeps the gates")
        self.assertFault(check_router, "R4")

    def test_executor_gets_agent_tool(self):
        self.edit_text("agents/factory-executor.md", "tools: Read,", "tools: Agent, Read,")
        self.assertFault(check_agents, "R5")

    def test_reviewer_gets_edit_tool(self):
        self.edit_text("agents/factory-reviewer.md", "tools: Read,", "tools: Edit, Read,")
        self.assertFault(check_agents, "R5")

    def test_verifier_gets_edit_tool(self):
        self.edit_text("agents/factory-verifier.md", "tools: Read,", "tools: Edit, Read,")
        self.assertFault(check_agents, "R5")

    def test_readme_keeps_not_yet_after_wiring(self):
        p = os.path.join(self.root, "README.md")
        with open(p, "a", encoding="utf-8") as fh:
            fh.write("\nThe conductor " + NOT_YET + ".\n")
        self.assertFault(check_readme_claim, "R3")

    def test_readme_claims_wiring_that_is_missing(self):
        p = os.path.join(self.root, "factory-conductor/SKILL.md")
        with open(p, encoding="utf-8") as fh:
            text = fh.read()
        with open(p, "w", encoding="utf-8") as fh:
            fh.write(text.replace("software-factory:factory-verifier", "software-factory:x"))
        self.assertFault(check_readme_claim, "R3")

    def test_sibling_scan_reads_the_code(self):
        p = os.path.join(self.root, "factory-pipeline/assets/pipeline.py")
        with open(p, "a", encoding="utf-8") as fh:
            fh.write('\nEXTRA = ("okf-site-kit", "x.py")\n')
        self.assertIn("okf-site-kit", pipeline_siblings(self.root))
        self.assertFault(check_siblings, "R6")

    def test_reviewer_without_tools_line_inherits_all(self):
        self.edit_text("agents/factory-reviewer.md", "tools: Read, Grep, Glob, Bash\n", "")
        self.assertFault(check_agents, "R5")


if __name__ == "__main__":
    unittest.main(verbosity=1)
