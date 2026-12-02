#!/usr/bin/env python3
"""Parity test: gate_plan.py's copy of the skill-contract command rule (C6,
`c6_problems`) must say exactly what the reference checker's `_check_command` says
(spec docs/factory/2026-12-03-forge-gate-plan-spec.md, R4). stdlib only, offline.

gate-plan --time refuses to run a command that breaks C6, and factory-conductor's init
refuses the same plan. Both must agree on every command. Each case runs both rules on
one command and compares the lists of reasons. A negative control loads scratch copies of
gate_plan.py with one part of the rule changed and shows that the comparison then fails.

The reference checker lives at docs/skill-contract/reference/contract_check.py in this
repository. When it is absent (a skill installed on its own), every test skips with a
reason that names the path. GATE_PLAN_C6_REFERENCE overrides that path."""
import importlib.util
import os
import shutil
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
REPO = os.path.dirname(os.path.dirname(HERE))
REFERENCE = os.environ.get("GATE_PLAN_C6_REFERENCE") or os.path.join(
    REPO, "docs", "skill-contract", "reference", "contract_check.py")
GATE_PLAN = os.path.join(HERE, "gate_plan.py")

# (case name, command)
CASES = [
    ("{python} and a relative script", ["{python}", "tests/test_x.py"]),
    ("bare program", ["make", "test"]),
    ("bare program with a relative path", ["sh", "scripts/check.sh"]),
    ("{skill_dir} argument", ["{python}", "{skill_dir:verify-app}/scripts/x.py"]),
    ("{skill_dir} with a bad name", ["{python}", "{skill_dir:Verify_App}/x.py"]),
    ("absolute interpreter path", ["/usr/bin/python3", "x.py"]),
    ("absolute program path", ["/bin/sh", "-c", "true"]),
    ("relative program path", ["./run.sh"]),
    ("windows drive head", ["C:python.exe", "x.py"]),
    ("windows backslash head", ["tools\\run.exe"]),
    ("bare python3", ["python3", "x.py"]),
    ("bare python3.12", ["python3.12", "x.py"]),
    ("bare python", ["python", "x.py"]),
    ("bare py.exe", ["PY.EXE", "x.py"]),
    ("pytest is not an interpreter", ["pytest", "-q"]),
    ("absolute argument", ["cat", "/etc/hosts"]),
    ("windows absolute argument", ["type", "C:\\x.txt"]),
    ("other placeholder", ["{python}", "{root}/x.py"]),
    ("placeholder after {skill_dir}", ["{python}", "{skill_dir:a}/{b}"]),
    ("{python} not first", ["env", "{python}", "x.py"]),
    ("{python} twice", ["{python}", "{python}"]),
    ("absolute path after {skill_dir}", ["{python}", "{skill_dir:a}//etc"]),
    ("empty list", []),
    ("not a list", "python3 x.py"),
    ("non-string item", ["make", 1]),
    ("several reasons", ["/usr/bin/env", "/x", "{y}"]),
]


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def reference_reasons(ref, cmd):
    viol = []
    ref._check_command(cmd, viol)
    return [why for _, why in viol]


def mismatches(gp, ref):
    """[case name] where gp.c6_problems and the reference disagree."""
    return [name for name, cmd in CASES
            if gp.c6_problems(cmd) != reference_reasons(ref, cmd)]


@unittest.skipUnless(os.path.isfile(REFERENCE),
                     "the skill-contract reference checker is not in this checkout (%s); "
                     "C6 parity needs the full repository" % REFERENCE)
class C6ParityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.ref = load("c6_reference", REFERENCE)
        cls.gp = load("c6_gate_plan", GATE_PLAN)

    def test_same_reasons_on_every_case(self):
        for name, cmd in CASES:
            with self.subTest(case=name):
                self.assertEqual(self.gp.c6_problems(cmd), reference_reasons(self.ref, cmd))

    def test_cases_cover_pass_and_fail(self):
        passing = [n for n, c in CASES if not reference_reasons(self.ref, c)]
        failing = [n for n, c in CASES if reference_reasons(self.ref, c)]
        self.assertGreaterEqual(len(passing), 4, passing)
        self.assertGreaterEqual(len(failing), 10, failing)

    def test_same_regexes(self):
        for name in ("SKILL_DIR_RE", "PLACEHOLDER_RE", "BARE_PYTHON_RE"):
            with self.subTest(regex=name):
                a, b = getattr(self.gp, name), getattr(self.ref, name)
                self.assertEqual((a.pattern, a.flags), (b.pattern, b.flags))


@unittest.skipUnless(os.path.isfile(REFERENCE),
                     "the skill-contract reference checker is not in this checkout (%s)"
                     % REFERENCE)
class NegativeControlTests(unittest.TestCase):
    """A changed copy of the rule must fail the comparison."""
    MUTANTS = {
        "interpreter regex drops python3.x":
            ('r"^(?:python[0-9.]*|py)(?:\\.exe)?$"', 'r"^(?:python|py)(?:\\.exe)?$"'),
        "absolute argument check removed":
            ('arg.startswith("/") or ', ''),
        "backslash head allowed":
            ('if "/" in head or "\\\\" in head', 'if "/" in head'),
    }

    @classmethod
    def setUpClass(cls):
        cls.ref = load("c6_reference_neg", REFERENCE)
        with open(GATE_PLAN, encoding="utf-8") as f:
            cls.src = f.read()

    def test_each_mutant_is_caught(self):
        tmp = tempfile.mkdtemp()
        try:
            for i, (name, (old, new)) in enumerate(self.MUTANTS.items()):
                with self.subTest(mutant=name):
                    self.assertEqual(self.src.count(old), 1, "mutant anchor %r" % old)
                    path = os.path.join(tmp, "gate_plan_mut%d.py" % i)
                    with open(path, "w", encoding="utf-8") as f:
                        f.write(self.src.replace(old, new))
                    self.assertTrue(mismatches(load("c6_mut%d" % i, path), self.ref),
                                    "the parity cases did not catch: %s" % name)
        finally:
            shutil.rmtree(tmp, ignore_errors=True)


class SkipTests(unittest.TestCase):
    def test_absent_reference_skips_with_its_path(self):
        import subprocess
        env = dict(os.environ, GATE_PLAN_C6_REFERENCE=os.path.join(
            tempfile.gettempdir(), "no-such-dir", "contract_check.py"))
        r = subprocess.run([sys.executable, os.path.abspath(__file__), "-v",
                            "C6ParityTests"], capture_output=True, text=True, env=env)
        self.assertEqual(r.returncode, 0, r.stderr)
        self.assertIn("skipped", r.stderr)
        self.assertIn("no-such-dir", r.stderr)


if __name__ == "__main__":
    unittest.main()
