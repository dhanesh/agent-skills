import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
TODO = os.path.join(HERE, "todo.py")


def run(path, *args):
    return subprocess.run([sys.executable, TODO, "--file", path] + list(args),
                          capture_output=True, text=True)


class TodoTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.path = os.path.join(self.tmp, "tasks.json")

    def test_add_and_list(self):
        self.assertEqual(run(self.path, "add", "buy", "milk").stdout, "1 [ ] buy milk\n")
        run(self.path, "add", "call mum")
        self.assertEqual(run(self.path, "list").stdout, "1 [ ] buy milk\n2 [ ] call mum\n")

    def test_done_hides_from_list(self):
        run(self.path, "add", "a")
        run(self.path, "add", "b")
        self.assertEqual(run(self.path, "done", "1").stdout, "1 [x] a\n")
        self.assertEqual(run(self.path, "list").stdout, "2 [ ] b\n")
        self.assertEqual(run(self.path, "list", "--all").stdout, "1 [x] a\n2 [ ] b\n")

    def test_unknown_id_is_an_error(self):
        proc = run(self.path, "done", "7")
        self.assertEqual(proc.returncode, 2)
        self.assertEqual(proc.stderr, "todo: error: no task with id 7\n")

    def test_file_has_a_version(self):
        run(self.path, "add", "a")
        with open(self.path, encoding="utf-8") as fh:
            self.assertGreaterEqual(json.load(fh)["version"], 1)

    def test_examples_load(self):
        for name in sorted(os.listdir(os.path.join(HERE, "examples"))):
            proc = run(os.path.join(HERE, "examples", name), "list", "--all")
            self.assertEqual(proc.returncode, 0, (name, proc.stderr))

    def test_due_lists_open_overdue_tasks(self):
        run(self.path, "add", "old", "--due", "2000-01-01")
        run(self.path, "add", "later", "--due", "2999-12-31")
        run(self.path, "add", "plain")
        run(self.path, "add", "finished", "--due", "2000-01-02")
        run(self.path, "done", "4")
        self.assertEqual(run(self.path, "due").stdout, "1 [ ] old (due 2000-01-01)\n")

    def test_bad_due_date(self):
        proc = run(self.path, "add", "x", "--due", "2024-13-45")
        self.assertEqual(proc.returncode, 2)
        self.assertTrue(proc.stderr.startswith("todo: error: "))
        self.assertFalse(os.path.exists(self.path))

    def test_due_bumps_the_schema(self):
        run(self.path, "add", "x", "--due", "2000-01-01")
        with open(self.path, encoding="utf-8") as fh:
            self.assertEqual(json.load(fh)["version"], 2)


if __name__ == "__main__":
    unittest.main()
