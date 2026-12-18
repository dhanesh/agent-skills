#!/usr/bin/env python3
"""Tests of shelf (stdlib unittest). Run: python3 -m unittest -q test_shelf"""
import json
import os
import subprocess
import sys
import tempfile
import unittest

HERE = os.path.dirname(os.path.abspath(__file__))
SHELF = os.path.join(HERE, "shelf.py")


class Shelf(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp()
        self.file = os.path.join(self.tmp, "shelf.json")

    def run_shelf(self, *args, today="2030-03-01"):
        return subprocess.run([sys.executable, SHELF, "--file", self.file, "--today", today]
                              + list(args), capture_output=True, text=True)

    def ok(self, *args, **kw):
        p = self.run_shelf(*args, **kw)
        self.assertEqual(p.returncode, 0, p.stderr)
        return p.stdout

    def refused(self, *args, **kw):
        p = self.run_shelf(*args, **kw)
        self.assertEqual(p.returncode, 2, p.stdout)
        self.assertTrue(p.stderr.startswith("shelf: error: "), p.stderr)
        return p.stderr

    def data(self):
        with open(self.file, encoding="utf-8") as fh:
            return json.load(fh)

    def library(self):
        self.ok("add-item", "drill", "Cordless drill", "power")
        self.ok("add-item", "saw", "Hand saw", "hand")
        self.ok("add-item", "rake", "Leaf rake", "garden")
        self.ok("add-member", "ana", "Ana")
        self.ok("add-member", "ben", "Ben", "--tier", "patron")


class Catalog(Shelf):
    def test_add_item(self):
        self.library()
        self.assertEqual(self.data()["items"]["saw"], {"name": "Hand saw", "kind": "hand"})

    def test_unknown_kind(self):
        self.assertIn("unknown kind", self.refused("add-item", "x", "X", "laser"))

    def test_duplicate_item(self):
        self.library()
        self.assertIn("already exists", self.refused("add-item", "saw", "Saw", "hand"))

    def test_available(self):
        self.library()
        self.ok("checkout", "saw", "ana")
        self.assertEqual(self.ok("report", "available").split(), ["drill", "rake"])


class Members(Shelf):
    def test_default_tier(self):
        self.library()
        self.assertEqual(self.data()["members"]["ana"]["tier"], "standard")

    def test_unknown_tier(self):
        self.assertIn("unknown tier", self.refused("add-member", "x", "X", "--tier", "gold"))

    def test_item_limit_by_tier(self):
        self.library()
        self.ok("checkout", "drill", "ana")
        self.ok("checkout", "saw", "ana")
        self.assertIn("most items", self.refused("checkout", "rake", "ana"))

    def test_patron_takes_more(self):
        self.library()
        for item in ("drill", "saw", "rake"):
            self.ok("checkout", item, "ben")


class Checkouts(Shelf):
    def test_due_date_by_kind(self):
        self.library()
        self.assertEqual(self.ok("checkout", "drill", "ana").strip(), "drill due 2030-03-08")
        self.assertEqual(self.ok("checkout", "rake", "ben").strip(), "rake due 2030-03-22")

    def test_list(self):
        self.library()
        self.ok("checkout", "saw", "ana")
        self.assertEqual(self.ok("list").strip(), "saw ana due 2030-03-15")

    def test_already_out(self):
        self.library()
        self.ok("checkout", "saw", "ana")
        self.assertIn("already out", self.refused("checkout", "saw", "ben"))

    def test_return(self):
        self.library()
        self.ok("checkout", "saw", "ana")
        self.ok("return", "saw")
        self.assertEqual(self.data()["checkouts"], {})

    def test_return_not_out(self):
        self.library()
        self.assertIn("not out", self.refused("return", "saw"))

    def test_unknown_member(self):
        self.library()
        self.assertIn("no member", self.refused("checkout", "saw", "zed"))


class Holds(Shelf):
    def test_hold_blocks_others(self):
        self.library()
        self.ok("hold", "saw", "ben")
        self.assertIn("held for member ben", self.refused("checkout", "saw", "ana"))

    def test_holder_checks_out_and_hold_clears(self):
        self.library()
        self.ok("hold", "saw", "ben")
        self.ok("checkout", "saw", "ben")
        self.assertEqual(self.data()["holds"], [])

    def test_duplicate_hold(self):
        self.library()
        self.ok("hold", "saw", "ben")
        self.assertIn("already holds", self.refused("hold", "saw", "ben"))


class Reports(Shelf):
    def test_overdue(self):
        self.library()
        self.ok("checkout", "drill", "ana", today="2030-03-01")
        self.assertEqual(self.ok("report", "overdue", today="2030-03-10").strip(),
                         "drill ana 2 days late")

    def test_due_today_is_not_overdue(self):
        self.library()
        self.ok("checkout", "drill", "ana", today="2030-03-01")
        self.assertEqual(self.ok("report", "overdue", today="2030-03-08").strip(), "")


class Renewals(Shelf):
    def test_renew_adds_a_period_to_the_due_date(self):
        self.library()
        self.ok("checkout", "saw", "ana", today="2030-03-01")
        self.assertEqual(self.ok("renew", "saw", today="2030-03-10").strip(),
                         "saw due 2030-03-29")

    def test_standard_renews_once(self):
        self.library()
        self.ok("checkout", "saw", "ana")
        self.ok("renew", "saw")
        self.assertIn("most times", self.refused("renew", "saw"))

    def test_patron_renews_three_times(self):
        self.library()
        self.ok("checkout", "saw", "ben")
        for _ in range(3):
            self.ok("renew", "saw")
        self.refused("renew", "saw")

    def test_hold_by_another_member_blocks(self):
        self.library()
        self.ok("checkout", "saw", "ana")
        self.ok("hold", "saw", "ben")
        self.assertIn("held for member ben", self.refused("renew", "saw"))

    def test_overdue_cannot_renew(self):
        self.library()
        self.ok("checkout", "drill", "ana", today="2030-03-01")
        self.assertIn("overdue", self.refused("renew", "drill", today="2030-03-09"))
        self.ok("renew", "drill", today="2030-03-08")

    def test_report_uses_the_renewed_due_date(self):
        self.library()
        self.ok("checkout", "drill", "ana", today="2030-03-01")
        self.ok("renew", "drill", today="2030-03-05")
        self.assertEqual(self.ok("report", "overdue", today="2030-03-12").strip(), "")

    def test_not_out(self):
        self.library()
        self.assertIn("not out", self.refused("renew", "saw"))


class Store(Shelf):
    def test_version_written(self):
        self.library()
        self.assertEqual(self.data()["version"], 1)

    def test_bad_json(self):
        with open(self.file, "w") as fh:
            fh.write("{")
        self.assertIn("not valid JSON", self.refused("list"))

    def test_example_loads(self):
        self.file = os.path.join(HERE, "examples", "shelf-v1.json")
        self.assertIn("saw ana due", self.ok("list"))

    def test_bad_today(self):
        self.assertIn("--today", self.refused("list", today="tomorrow"))


if __name__ == "__main__":
    unittest.main()
