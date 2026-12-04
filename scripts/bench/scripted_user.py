#!/usr/bin/env python3
"""The scripted user of the first-run benchmark (stdlib only, offline, no model).

Usage: scripted_user.py <answers.json> < message

Reads an answers file: a JSON object with a `rules` list. Each rule is an object with a
`match` (a Python regex) and a `reply` (text). An optional top-level `fallback` string
replaces the default fallback:

    {"rules": [{"match": "branch", "reply": "Use main."}], "fallback": "..."}

Reads one agent message on standard input and prints the reply:

- When the last non-empty line of the message is `DONE`, it prints `SCRIPTED_USER: done`
  and no reply.
- Otherwise it prints the reply of every rule whose regex matches anywhere in the message
  (case-insensitive), in rule order, joined by newlines. A reply text that an earlier
  matching rule already gave is printed once only.
- When no rule matches, it prints the fallback, by default
  "I have no preference. Choose, note the choice, and go on."

The reply depends on the message and the rules alone: no clock, no randomness, no
environment. Exit 0 on a reply, 2 on bad input (a missing or malformed answers file, a
file that is not a JSON object with a list of rules, a rule that is not an object with a
string match and reply, or a rule whose regex does not compile; the error names the rule's
index).
"""
import argparse
import json
import re
import sys

DEFAULT_FALLBACK = "I have no preference. Choose, note the choice, and go on."
DONE_LINE = "SCRIPTED_USER: done"


class InputError(Exception):
    """An answers file the scripted user cannot use; the message says what to fix."""


def load_rules(path):
    """Return (compiled rules as (regex, reply) pairs, fallback text)."""
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except OSError as exc:
        raise InputError("cannot read answers file %s (%s); pass an existing JSON file"
                         % (path, exc.strerror or exc))
    except ValueError as exc:
        raise InputError("answers file %s is not valid JSON (%s); fix the file and rerun"
                         % (path, exc))
    if not isinstance(data, dict) or not isinstance(data.get("rules"), list):
        raise InputError("answers file %s must be a JSON object with a list of rules; write "
                         "{\"rules\": [{\"match\": \"<regex>\", \"reply\": \"<text>\"}]}" % path)
    fallback = data.get("fallback", DEFAULT_FALLBACK)
    if not isinstance(fallback, str):
        raise InputError("answers file %s has a fallback that is not a string; give a string "
                         "or remove the fallback" % path)
    rules = []
    for i, rule in enumerate(data["rules"]):
        if (not isinstance(rule, dict) or not isinstance(rule.get("match"), str)
                or not isinstance(rule.get("reply"), str)):
            raise InputError("answers file %s, rule %d must be an object with a string match "
                             "and a string reply; fix rule %d and rerun" % (path, i, i))
        try:
            regex = re.compile(rule["match"], re.IGNORECASE)
        except re.error as exc:
            raise InputError("answers file %s, rule %d has a regex that does not compile "
                             "(%r: %s); fix rule %d's match and rerun"
                             % (path, i, rule["match"], exc, i))
        rules.append((regex, rule["reply"]))
    return rules, fallback


def is_done(message):
    """True when the last non-empty line of the message is DONE."""
    lines = [line.strip() for line in message.splitlines() if line.strip()]
    return bool(lines) and lines[-1] == "DONE"


def reply(message, rules, fallback=DEFAULT_FALLBACK):
    """The reply text for one message: a pure function of the message and the rules."""
    if is_done(message):
        return DONE_LINE
    replies = []
    for regex, text in rules:
        if regex.search(message) and text not in replies:
            replies.append(text)
    return "\n".join(replies) if replies else fallback


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Answer one agent message (read on standard input) from an answers file.")
    ap.add_argument("answers", help="JSON object: {rules: [{match, reply}], fallback?}")
    args = ap.parse_args(argv)
    try:
        rules, fallback = load_rules(args.answers)
    except InputError as exc:
        print("SCRIPTED_USER_ERROR: %s" % exc, file=sys.stderr)
        return 2
    print(reply(sys.stdin.read(), rules, fallback))
    return 0


if __name__ == "__main__":
    sys.exit(main())
