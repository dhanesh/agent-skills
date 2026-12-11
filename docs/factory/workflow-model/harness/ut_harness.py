"""unittest id harness (design prototype). Usage: ut_harness.py <out.json> <rail args after
`-m unittest`>. unittest itself parses the rail's arguments (discover, -s, -t, -p, positional
and long forms), so the suite is the rail's suite; ids come from the API, never from text."""
import inspect, json, os, sys, unittest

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
        # the line of the method that runs: an appended same-name def in the last class
        # overrides the old one, keeps the id and passes; its line does not (review 29 F4)
        fn = getattr(test, getattr(test, "_testMethodName", ""), None)
        try:
            line = inspect.unwrap(fn).__code__.co_firstlineno
        except (AttributeError, TypeError, ValueError):
            line = None
        recs.append({"id": test.id(), "file": _file(test), "outcome": outcome, "line": line})
    def addSuccess(self, t): super().addSuccess(t); self._rec(t, "pass")
    def addFailure(self, t, e): super().addFailure(t, e); self._rec(t, "fail")
    def addError(self, t, e): super().addError(t, e); self._rec(t, "error")
    def addSkip(self, t, r): super().addSkip(t, r); self._rec(t, "skip")
    def addExpectedFailure(self, t, e): super().addExpectedFailure(t, e); self._rec(t, "xfail")
    def addUnexpectedSuccess(self, t): super().addUnexpectedSuccess(t); self._rec(t, "fail")
    def addSubTest(self, t, sub, e):
        super().addSubTest(t, sub, e)
        if e is not None: self._rec(t, "fail")

class Runner(unittest.TextTestRunner):
    resultclass = Result

prog = unittest.main(module=None, argv=["python -m unittest"] + args, testRunner=Runner, exit=False)
with open(out, "w") as f:
    json.dump({"ran": prog.result.testsRun, "ok": prog.result.wasSuccessful(), "recs": recs}, f)
