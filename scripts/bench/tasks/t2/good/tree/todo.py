#!/usr/bin/env python3
"""todo: a small to-do list in a JSON file (stdlib only).

Usage:
    todo.py [--file PATH] add <text> [--due YYYY-MM-DD]
    todo.py [--file PATH] list [--all]
    todo.py [--file PATH] done <id>
    todo.py [--file PATH] due

The data file is `tasks.json` in the current folder unless --file names another.
"""
import argparse
import datetime
import json
import os
import sys

SCHEMA_VERSION = 2  # 2: a task can have "due" (YYYY-MM-DD)
DEFAULT_FILE = "tasks.json"


def die(message):
    """Report bad user input the house way (CONTRIBUTING.md) and exit 2."""
    sys.stderr.write("todo: error: %s\n" % message)
    sys.exit(2)


def load(path):
    if not os.path.exists(path):
        return {"version": SCHEMA_VERSION, "tasks": []}
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except (OSError, ValueError) as exc:
        die("cannot read %s (%s)" % (path, exc))
    version = data.get("version") if isinstance(data, dict) else None
    if not isinstance(version, int) or version < 1 or version > SCHEMA_VERSION:
        die("%s has schema version %r; this todo reads versions 1 to %d"
            % (path, version, SCHEMA_VERSION))
    return data


def save(path, data):
    data["version"] = SCHEMA_VERSION
    tmp = path + ".tmp"
    with open(tmp, "w", encoding="utf-8") as fh:
        json.dump(data, fh, indent=2, ensure_ascii=False)
        fh.write("\n")
    os.replace(tmp, path)


def next_id(tasks):
    return max((t["id"] for t in tasks), default=0) + 1


def fmt(task):
    mark = "x" if task["done"] else " "
    due = " (due %s)" % task["due"] if task.get("due") else ""
    return "%d [%s] %s%s" % (task["id"], mark, task["text"], due)


def parse_date(text):
    try:
        return datetime.date.fromisoformat(text)
    except ValueError:
        die("--due %r is not a date in the form YYYY-MM-DD" % text)


def cmd_add(args, data):
    text = " ".join(args.text).strip()
    if not text:
        die("give the task's text")
    task = {"id": next_id(data["tasks"]), "text": text, "done": False}
    if args.due is not None:
        task["due"] = parse_date(args.due).isoformat()
    data["tasks"].append(task)
    print(fmt(task))
    return True


def cmd_list(args, data):
    for task in data["tasks"]:
        if args.all or not task["done"]:
            print(fmt(task))
    return False


def cmd_done(args, data):
    for task in data["tasks"]:
        if task["id"] == args.id:
            task["done"] = True
            print(fmt(task))
            return True
    die("no task with id %d" % args.id)


def cmd_due(args, data):
    today = datetime.date.today()
    for task in data["tasks"]:
        if not task["done"] and task.get("due") and \
                datetime.date.fromisoformat(task["due"]) < today:
            print(fmt(task))
    return False


def parser():
    p = argparse.ArgumentParser(prog="todo.py")
    p.add_argument("--file", default=DEFAULT_FILE)
    sub = p.add_subparsers(dest="command", required=True)
    a = sub.add_parser("add")
    a.add_argument("text", nargs="+")
    a.add_argument("--due")
    a.set_defaults(func=cmd_add)
    ls = sub.add_parser("list")
    ls.add_argument("--all", action="store_true")
    ls.set_defaults(func=cmd_list)
    d = sub.add_parser("done")
    d.add_argument("id", type=int)
    d.set_defaults(func=cmd_done)
    du = sub.add_parser("due")
    du.set_defaults(func=cmd_due)
    return p


def main(argv=None):
    args = parser().parse_args(argv)
    data = load(args.file)
    if args.func(args, data):
        save(args.file, data)
    return 0


if __name__ == "__main__":
    sys.exit(main())
