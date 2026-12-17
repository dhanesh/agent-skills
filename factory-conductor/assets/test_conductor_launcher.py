#!/usr/bin/env python3
"""Phase 2 R7 (docs/factory/2026-12-16-software-factory-phase2-spec.md): the re-entry
timer that `conductor reentry install` writes names no plugin version. Stdlib only,
offline; every timer is rendered, never installed."""
import os
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import conductor as M  # noqa: E402
import reentry_timer  # noqa: E402


def load_timer_module():
    return reentry_timer


class VersionFreeLauncher(unittest.TestCase):
    """Phase 2 R7: a timer installed from a versioned plugin folder names no version, runs
    the newest installed version, and stops loudly when none is left."""

    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="launcher-")
        self.addCleanup(shutil.rmtree, self.tmp, True)
        self.base = os.path.join(self.tmp, "home", ".claude", "plugins", "cache", "mkt",
                                 "software-factory")
        self.rel = os.path.join("skill", "assets", "tool.py")

    def version(self, v):
        p = os.path.join(self.base, v, self.rel)
        os.makedirs(os.path.dirname(p), exist_ok=True)
        with open(p, "w", encoding="utf-8") as f:
            f.write("import sys; print('RAN %s ' + ' '.join(sys.argv[1:]))\n" % v)
        return p

    def run_argv(self, argv):
        return subprocess.run(argv, capture_output=True, text=True, timeout=60,
                              stdin=subprocess.DEVNULL)

    def test_direct_outside_a_plugin_install(self):
        argv = M.launch_argv("/repo/skill/assets/tool.py", ["go"])
        self.assertEqual(argv[1:], ["/repo/skill/assets/tool.py", "go"])

    def test_argv_names_no_version_and_runs_the_newest(self):
        old = self.version("0.9.0")
        self.version("0.10.0")
        argv = M.launch_argv(old, ["go", "--run", "x"])
        self.assertFalse([a for a in argv if "0.9.0" in a or "0.10.0" in a], argv)
        cp = self.run_argv(argv)
        self.assertEqual(cp.returncode, 0, cp.stderr)
        self.assertEqual(cp.stdout.splitlines(), ["LAUNCH: 0.10.0", "RAN 0.10.0 go --run x"])

    def test_old_version_removed_after_install_still_runs(self):
        old = self.version("0.1.0")
        argv = M.launch_argv(old, ["go"])
        self.version("0.2.0")
        shutil.rmtree(os.path.join(self.base, "0.1.0"))
        cp = self.run_argv(argv)
        self.assertEqual(cp.stdout.splitlines()[-1], "RAN 0.2.0 go")

    def test_no_version_left_stops_loudly(self):
        old = self.version("0.1.0")
        argv = M.launch_argv(old, ["go"])
        shutil.rmtree(self.base)
        cp = self.run_argv(argv)
        self.assertNotEqual(cp.returncode, 0)
        self.assertIn("STOP: launcher found no installed version of", cp.stderr)

    def test_every_timer_kind_carries_the_launcher(self):
        T = load_timer_module()
        argv = M.launch_argv(self.version("0.1.0"), ["go"])
        for kind in ("launchd", "systemd", "cron"):
            with self.subTest(kind=kind):
                out = T.render(kind, "r16-launch-test", argv, 30, path="/usr/bin:/bin")
                text = repr(out)
                self.assertIn("LAUNCH: ", text)
                self.assertNotIn("0.1.0", text)
        self.assertNotIn("%", M.TIMER_LAUNCH)
        self.assertNotIn("\n", M.TIMER_LAUNCH)


    def test_watch_argv_uses_the_launcher_from_a_plugin_folder(self):
        old = self.version("0.1.0")
        real = M.__file__
        try:
            M.__file__ = old
            argv = M.watch_argv(self.tmp, "run-x")
        finally:
            M.__file__ = real
        self.assertEqual(argv[1:3], ["-I", "-c"])
        self.assertEqual(argv[-5:], ["watch", "--root", os.path.abspath(self.tmp), "--run",
                                     "run-x"])


if __name__ == "__main__":
    unittest.main(verbosity=1)
