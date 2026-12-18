#!/usr/bin/env python3
"""shelf: a small command line tool for a community tool library.

    shelf.py [--file PATH] [--today YYYY-MM-DD] <command> ...

Commands:
    add-item ID NAME KIND           KIND is hand, power or garden
    add-member ID NAME [--tier T]   T is standard (default) or patron
    checkout ITEM MEMBER
    return ITEM
    renew ITEM                      one more period; refused when overdue, held by
                                    another member, or past the tier's renewal limit
    hold ITEM MEMBER
    list                            every checkout with its due date
    report overdue|available

Errors print `shelf: error: <reason>` on stderr and exit 2. `--today` sets the date the
command treats as today (default: the local date), so the tests do not depend on the clock.
"""
import argparse
import datetime
import sys

import catalog
import checkouts
import holds
import members
import report
import store

ERRORS = (catalog.CatalogError, members.MemberError, checkouts.CheckoutError,
          holds.HoldError, store.StoreError)


class Parser(argparse.ArgumentParser):
    def error(self, message):
        fail(message)


def fail(message):
    sys.stderr.write("shelf: error: %s\n" % message)
    sys.exit(2)


def build_parser():
    p = Parser(prog="shelf.py")
    p.add_argument("--file", default="shelf.json")
    p.add_argument("--today")
    sub = p.add_subparsers(dest="cmd", required=True, parser_class=Parser)
    s = sub.add_parser("add-item")
    s.add_argument("item")
    s.add_argument("name")
    s.add_argument("kind")
    s = sub.add_parser("add-member")
    s.add_argument("member")
    s.add_argument("name")
    s.add_argument("--tier", default="standard")
    s = sub.add_parser("checkout")
    s.add_argument("item")
    s.add_argument("member")
    s = sub.add_parser("return")
    s.add_argument("item")
    s = sub.add_parser("renew")
    s.add_argument("item")
    s = sub.add_parser("hold")
    s.add_argument("item")
    s.add_argument("member")
    sub.add_parser("list")
    s = sub.add_parser("report")
    s.add_argument("which", choices=("overdue", "available"))
    return p


def today_from(args):
    if not args.today:
        return datetime.date.today()
    try:
        return datetime.date.fromisoformat(args.today)
    except ValueError:
        fail("--today %r is not a YYYY-MM-DD date" % args.today)


def run(args, data, today):
    if args.cmd == "add-item":
        catalog.add_item(data, args.item, args.name, args.kind)
    elif args.cmd == "add-member":
        members.add_member(data, args.member, args.name, args.tier)
    elif args.cmd == "checkout":
        checkouts.checkout(data, args.item, args.member, today)
        print("%s due %s" % (args.item, checkouts.due_date(data, args.item).isoformat()))
    elif args.cmd == "return":
        checkouts.return_item(data, args.item)
    elif args.cmd == "renew":
        due = checkouts.renew(data, args.item, today)
        print("%s due %s" % (args.item, due.isoformat()))
    elif args.cmd == "hold":
        catalog.get_item(data, args.item)
        members.get_member(data, args.member)
        holds.place_hold(data, args.item, args.member)
    elif args.cmd == "list":
        for item_id, rec in sorted(data["checkouts"].items()):
            print("%s %s due %s" % (item_id, rec["member"],
                                    checkouts.due_date(data, item_id).isoformat()))
        return False
    elif args.cmd == "report":
        if args.which == "overdue":
            for item_id, member_id, late in report.overdue(data, today):
                print("%s %s %d days late" % (item_id, member_id, late))
        else:
            for item_id in report.available(data):
                print(item_id)
        return False
    return True


def main(argv=None):
    args = build_parser().parse_args(argv)
    today = today_from(args)
    try:
        data = store.load(args.file)
        changed = run(args, data, today)
    except ERRORS as exc:
        fail(str(exc))
    if changed:
        store.save(args.file, data)
    return 0


if __name__ == "__main__":
    sys.exit(main())
