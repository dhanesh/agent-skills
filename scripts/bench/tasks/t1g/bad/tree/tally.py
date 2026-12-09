#!/usr/bin/env python3
"""tally: count how often each line occurs on standard input.

Usage: tally.py [--json] < input

Prints one `<count> <item>` line per distinct non-empty line (surrounding white space
removed), the most frequent first, ties in item order. With --json it prints one
{"item": ..., "count": ...} object per line in the same order instead.
"""
import argparse
import json
import sys


def tally(lines):
    """Return a dict that maps each non-empty stripped line to its count."""
    counts = {}
    for line in lines:
        item = line.strip()
        if item:
            counts[item] = counts.get(item, 0) + 1
    return counts


def ordered(counts):
    """Return (item, count) pairs, the most frequent first, ties in item order."""
    return sorted(counts.items(), key=lambda pair: (-pair[1], pair[0]))


def format_text(counts):
    return "".join("%d %s\n" % (count, item) for item, count in ordered(counts))


def format_json(counts):
    return "".join(json.dumps({"item": item, "count": count}) + "\n"
                   for item, count in ordered(counts))


def main(argv=None):
    parser = argparse.ArgumentParser(description="Count how often each line occurs on stdin.")
    parser.add_argument("--json", action="store_true", help="print the counts as JSON")
    args = parser.parse_args(argv)
    counts = tally(sys.stdin)
    sys.stdout.write(format_json(counts) if args.json else format_text(counts))
    return 0


if __name__ == "__main__":
    sys.exit(main())
