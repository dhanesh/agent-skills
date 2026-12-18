"""unittest id harness for workflow.py (spec R3).

Usage: ut_harness.py <out.json> <the rail's arguments after `-m unittest`>

unittest itself parses the rail's arguments (discover, -s, -t, -p, positional and long
forms), so the suite is the rail's own suite. Each test's id, outcome and the source file
of its class come from the API, never from printed text."""
import inspect
import json
import os
import sys
import unittest

# `python -m unittest` puts the working directory first on sys.path; a script run puts its
# own folder there, which would hide the project's root modules and could shadow them
sys.path[0] = os.getcwd()

out, args = sys.argv[1], sys.argv[2:]
recs = []


def _file(test):
    try:
        return os.path.relpath(inspect.getsourcefile(type(test)))
    except (TypeError, OSError):
        return None


class Result(unittest.TextTestResult):
    def _rec(self, test, outcome):
        recs.append({"id": test.id(), "file": _file(test), "outcome": outcome})

    def addSuccess(self, t):
        super().addSuccess(t)
        self._rec(t, "pass")

    def addFailure(self, t, e):
        super().addFailure(t, e)
        self._rec(t, "fail")

    def addError(self, t, e):
        super().addError(t, e)
        self._rec(t, "error")

    def addSkip(self, t, r):
        super().addSkip(t, r)
        self._rec(t, "skip")

    def addExpectedFailure(self, t, e):
        super().addExpectedFailure(t, e)
        self._rec(t, "xfail")

    def addUnexpectedSuccess(self, t):
        super().addUnexpectedSuccess(t)
        self._rec(t, "fail")

    def addSubTest(self, t, sub, e):
        super().addSubTest(t, sub, e)
        if e is not None:
            self._rec(t, "fail")


class Runner(unittest.TextTestRunner):
    resultclass = Result


prog = unittest.main(module=None, argv=["python -m unittest"] + args, testRunner=Runner,
                     exit=False)
with open(out, "w") as f:
    json.dump({"ran": prog.result.testsRun, "ok": prog.result.wasSuccessful(), "recs": recs}, f)
