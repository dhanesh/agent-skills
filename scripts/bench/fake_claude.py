#!/usr/bin/env python3
"""A fake `claude` program for the benchmark launcher's tests (stdlib only, offline, no model).

No test runs the real `claude` (spec B2). Tests put this file where the session driver
expects the claude program and point `BENCH_FAKE_SCRIPT` at a script file. Each call plays
the script's next turn.

Usage: fake_claude.py [any claude options] [prompt]

Options. The fake accepts every option and ignores the ones it does not use, so the driver
can pass -p/--print, --resume <id>, --session-id <id>, --output-format stream-json,
--verbose, --strict-mcp-config, --mcp-config <file>, --setting-sources <list>,
--allowedTools/--allowed-tools <list>, --disallowedTools <list>, --max-budget-usd <x>,
--model <m> and --append-system-prompt <text>. It reads only --session-id and --resume
(also in the `--opt=value` form) to fill the events' session_id. A call with neither, and
a turn with no `session_id`, uses "fake-session".

Environment:

- `BENCH_FAKE_SCRIPT` (required): the path of the script file.
- `CLAUDE_CONFIG_DIR`: the init event's default skill list is the sorted names of the
  folders (symlinks to folders count) directly under `$CLAUDE_CONFIG_DIR/skills`. When the
  variable is unset or that folder does not exist, the list is empty. The folder names
  directly under `./.claude/skills` (the project skills, in the current folder) are added
  too, as a session with `--setting-sources project` loads them. The fake never reads
  `~/.claude`.

Files beside the script (in the script's folder):

- `calls.jsonl`: each call that plays a turn appends one line, the JSON list of its
  arguments after the program name, verbatim (`["-p", "Fix it", "--session-id", "..."]`).
  A refused call (exit 2) appends nothing, so the file has one line per played turn.
- `<script file name>.turn`: the turn counter, the number of turns already played. A
  missing file means 0. The fake advances it as soon as it picks a turn, before it runs
  the turn's commands or sleeps, so a call that is killed still uses up its turn.
- `<script file name>.cost`: the session's running cost. A call with `--resume` adds its
  turn's cost to it; any other call starts it again from that turn's cost.

Script format: a JSON object with a `turns` list. Turn n (from 0) is played by call n.
Each turn is an object; every key is optional:

    {"turns": [
      {"text": "Which branch should I use?",
       "commands": ["echo hello > made.txt"],
       "total_cost_usd": 0.25,
       "usage": {"input_tokens": 100, "output_tokens": 20,
                 "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0}},
      {"text": "All finished.\\nDONE", "total_cost_usd": null, "skills": null},
      {"text": "Stopped.", "subtype": "error_max_budget_usd", "is_error": true},
      {"no_result": true, "sleep": 30, "exit": 1}
    ]}

- `text` (string, default ""): the text of the assistant event and the result event's
  `result` field.
- `commands` (list of strings, default []): shell commands, run one after another with
  /bin/sh in the fake's working folder (not the script's folder), with stdin closed. Their
  stdout and stderr go to the fake's stderr, so stdout holds only stream-json events. A
  command that fails does not stop the turn.
- `total_cost_usd` (number or null, default 0.0): this turn's own cost. The result event
  reports the running total, as the real CLI does: this turn's number plus the total so
  far when the call has `--resume`, or this turn's number alone for a new session. null
  leaves the `total_cost_usd` key out of the
  result event.
- `usage` (object, default the four token counts below, all 0): the result event's usage.
- `is_error` (boolean, default false): the result event's is_error.
- `subtype` (string, default "success", or "error_during_execution" when is_error is
  true): the result event's subtype, for example a budget subtype.
- `skills` (list of strings or null): the init event's skill list. Without the key, the
  list is the folder names under `$CLAUDE_CONFIG_DIR/skills`. null leaves the `skills`
  key out of the init event (an init event with no skill list).
- `skill_calls` (list of strings, default []): one assistant event per name, before the
  commands, each with one `tool_use` item named `Skill` and the input `{"skill": name}`,
  as the real CLI prints a skill call.
- `bash_calls` (list of strings, default []): one assistant event per string, after the
  skill calls, each with one `tool_use` item named `Bash` and the input
  `{"command": string}`. The fake does not run them (use `commands` for that); they only
  appear in the turn's events, as a real Bash call would.
- `no_result` (boolean, default false): true prints no result event.
- `sleep` (number of seconds, default 0): sleep after the events are printed.
- `exit` (integer 0-255, default 0): the exit code.
- `session_id` (string): the session_id of every event of this turn.

A turn with any other key is refused, so a typo cannot pass silently.

Output: stream-json, one JSON object per line on stdout, flushed line by line:

    {"type": "system", "subtype": "init", "session_id": S, "cwd": C, "model": M,
     "skills": [...]}
    {"type": "assistant", "session_id": S,
     "message": {"role": "assistant", "content": [{"type": "text", "text": T}]}}
    {"type": "result", "subtype": "success", "is_error": false, "result": T,
     "session_id": S, "num_turns": 1, "total_cost_usd": 0.25,
     "usage": {"input_tokens": 0, "output_tokens": 0,
               "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0}}

The init event is printed before the commands run; the assistant and result events after.
M is the --model value, or "fake-model".

Exit codes: the turn's `exit` (0 by default) after a played turn; 2, with one
`FAKE_CLAUDE_ERROR:` line on stderr that names the script and says what to do next and
nothing on stdout, when `BENCH_FAKE_SCRIPT` is unset, the script cannot be read, is not
valid JSON, has a bad shape or a bad turn, the turn counter file is bad, or no turn is left.
"""
import json
import os
import subprocess
import sys
import time

SCRIPT_ENV = "BENCH_FAKE_SCRIPT"
CALLS_FILE = "calls.jsonl"
COUNTER_SUFFIX = ".turn"
COST_SUFFIX = ".cost"
SKILLS_FIELD = "skills"  # the init event's skill-list key; the spike confirms the real name (D3)
DEFAULT_SESSION = "fake-session"
DEFAULT_MODEL = "fake-model"
DEFAULT_USAGE = {"input_tokens": 0, "output_tokens": 0,
                 "cache_creation_input_tokens": 0, "cache_read_input_tokens": 0}
TURN_KEYS = {"text", "commands", "total_cost_usd", "usage", "is_error", "subtype", "skills",
             "skill_calls", "bash_calls", "no_result", "sleep", "exit", "session_id"}


class ScriptError(Exception):
    """A script the fake cannot play; the message names the file and the fix."""


def option_value(argv, name):
    """Return the value of the last `name <v>` or `name=<v>` in argv, or None."""
    value = None
    for i, arg in enumerate(argv):
        if arg == name and i + 1 < len(argv):
            value = argv[i + 1]
        elif arg.startswith(name + "="):
            value = arg[len(name) + 1:]
    return value


def is_number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def check_turn(turn, index, path):
    """Raise ScriptError when turn `index` of the script at `path` is malformed."""
    where = "turn %d of fake script %s" % (index, path)
    if not isinstance(turn, dict):
        raise ScriptError("%s is not a JSON object; make each turn an object" % where)
    unknown = sorted(set(turn) - TURN_KEYS)
    if unknown:
        raise ScriptError("%s has unknown key %s; use only the keys in fake_claude.py's "
                          "docstring" % (where, ", ".join(unknown)))
    checks = [
        ("text", lambda v: isinstance(v, str), "a string"),
        ("commands", lambda v: isinstance(v, list) and all(isinstance(c, str) for c in v),
         "a list of strings"),
        ("total_cost_usd", lambda v: v is None or is_number(v), "a number or null"),
        ("usage", lambda v: isinstance(v, dict), "an object"),
        ("is_error", lambda v: isinstance(v, bool), "true or false"),
        ("subtype", lambda v: isinstance(v, str), "a string"),
        ("skills", lambda v: v is None or (isinstance(v, list)
                                           and all(isinstance(s, str) for s in v)),
         "a list of strings or null"),
        ("skill_calls", lambda v: isinstance(v, list) and all(isinstance(s, str) for s in v),
         "a list of strings"),
        ("bash_calls", lambda v: isinstance(v, list) and all(isinstance(s, str) for s in v),
         "a list of strings"),
        ("no_result", lambda v: isinstance(v, bool), "true or false"),
        ("sleep", lambda v: is_number(v) and v >= 0, "a number of seconds, 0 or more"),
        ("exit", lambda v: isinstance(v, int) and not isinstance(v, bool) and 0 <= v <= 255,
         "an integer from 0 to 255"),
        ("session_id", lambda v: isinstance(v, str), "a string"),
    ]
    for key, ok, want in checks:
        if key in turn and not ok(turn[key]):
            raise ScriptError("%s: %s must be %s; fix the script" % (where, key, want))


def load_turns(path):
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except OSError as exc:
        raise ScriptError("cannot read fake script %s (%s); set %s to an existing JSON file"
                          % (path, exc.strerror or exc, SCRIPT_ENV))
    except ValueError as exc:
        raise ScriptError("fake script %s is not valid JSON (%s); fix the file"
                          % (path, exc))
    if not isinstance(data, dict) or not isinstance(data.get("turns"), list):
        raise ScriptError("fake script %s is not a JSON object with a `turns` list; "
                          "write it in the format of fake_claude.py's docstring" % path)
    for index, turn in enumerate(data["turns"]):
        check_turn(turn, index, path)
    return data["turns"]


def read_counter(counter, path):
    if not os.path.exists(counter):
        return 0
    try:
        with open(counter, encoding="utf-8") as fh:
            value = int(fh.read().strip())
    except (OSError, ValueError):
        raise ScriptError("turn counter %s of fake script %s is not a number; delete it to "
                          "start the script again" % (counter, path))
    if value < 0:
        raise ScriptError("turn counter %s of fake script %s is negative; delete it to "
                          "start the script again" % (counter, path))
    return value


def config_skills():
    """Return the sorted folder names under $CLAUDE_CONFIG_DIR/skills and ./.claude/skills."""
    roots = [os.path.join(".claude", "skills")]
    config = os.environ.get("CLAUDE_CONFIG_DIR")
    if config:
        roots.append(os.path.join(config, "skills"))
    names = set()
    for skills in roots:
        if os.path.isdir(skills):
            names.update(name for name in os.listdir(skills)
                         if os.path.isdir(os.path.join(skills, name)))
    return sorted(names)


def emit(event):
    sys.stdout.write(json.dumps(event) + "\n")
    sys.stdout.flush()


def pick_turn(argv):
    """Return (turn, path) for this call, after logging argv and advancing the counter."""
    path = os.environ.get(SCRIPT_ENV)
    if not path:
        raise ScriptError("%s is not set; point it at a fake script file written in the "
                          "format of fake_claude.py's docstring" % SCRIPT_ENV)
    path = os.path.abspath(path)
    turns = load_turns(path)
    counter = path + COUNTER_SUFFIX
    index = read_counter(counter, path)
    if index >= len(turns):
        raise ScriptError("fake script %s has no turn left (%d played, %d in the script); "
                          "add a turn or delete %s to start again"
                          % (path, index, len(turns), counter))
    with open(counter, "w", encoding="utf-8") as fh:
        fh.write("%d\n" % (index + 1))
    with open(os.path.join(os.path.dirname(path), CALLS_FILE), "a", encoding="utf-8") as fh:
        fh.write(json.dumps(argv) + "\n")
    # The real CLI reports total_cost_usd as the session's running total, also on a
    # resumed call (checked on the handoff runs of 2026-12-08), so the fake does too: a
    # call with --resume adds its turn's cost to the total in COST_SUFFIX, any other call
    # starts a new session and a new total.
    turn = dict(turns[index])
    if is_number(turn.get("total_cost_usd")):
        cost_file = path + COST_SUFFIX
        running = 0.0
        if "--resume" in argv and os.path.exists(cost_file):
            try:
                with open(cost_file, encoding="utf-8") as fh:
                    running = float(fh.read().strip() or 0)
            except (OSError, ValueError):
                running = 0.0
        running += turn["total_cost_usd"]
        with open(cost_file, "w", encoding="utf-8") as fh:
            fh.write(repr(running))
        turn["total_cost_usd"] = running
    return turn, path


def play(turn, argv):
    session = turn.get("session_id") or option_value(argv, "--session-id") \
        or option_value(argv, "--resume") or DEFAULT_SESSION
    model = option_value(argv, "--model") or DEFAULT_MODEL
    text = turn.get("text", "")
    init = {"type": "system", "subtype": "init", "session_id": session,
            "cwd": os.getcwd(), "model": model}
    if "skills" not in turn:
        init[SKILLS_FIELD] = config_skills()
    elif turn["skills"] is not None:
        init[SKILLS_FIELD] = list(turn["skills"])
    emit(init)
    for i, skill in enumerate(turn.get("skill_calls", [])):
        emit({"type": "assistant", "session_id": session,
              "message": {"role": "assistant", "content": [
                  {"type": "tool_use", "id": "fake-skill-%d" % i, "name": "Skill",
                   "input": {"skill": skill}}]}})
    for i, command in enumerate(turn.get("bash_calls", [])):
        emit({"type": "assistant", "session_id": session,
              "message": {"role": "assistant", "content": [
                  {"type": "tool_use", "id": "fake-bash-%d" % i, "name": "Bash",
                   "input": {"command": command}}]}})
    for command in turn.get("commands", []):
        res = subprocess.run(command, shell=True, cwd=os.getcwd(), stdin=subprocess.DEVNULL,
                             stdout=sys.stderr, stderr=sys.stderr)
        if res.returncode != 0:
            sys.stderr.write("FAKE_CLAUDE: command exited %d: %s\n" % (res.returncode, command))
    emit({"type": "assistant", "session_id": session,
          "message": {"role": "assistant", "content": [{"type": "text", "text": text}]}})
    if not turn.get("no_result", False):
        is_error = turn.get("is_error", False)
        result = {"type": "result",
                  "subtype": turn.get("subtype",
                                      "error_during_execution" if is_error else "success"),
                  "is_error": is_error, "result": text, "session_id": session,
                  "num_turns": 1}
        cost = turn.get("total_cost_usd", 0.0)
        if cost is not None:
            result["total_cost_usd"] = cost
        result["usage"] = dict(turn.get("usage", DEFAULT_USAGE))
        emit(result)
    if turn.get("sleep", 0):
        time.sleep(turn["sleep"])
    return turn.get("exit", 0)


def main(argv):
    try:
        turn, _ = pick_turn(argv)
    except ScriptError as exc:
        sys.stderr.write("FAKE_CLAUDE_ERROR: %s\n" % exc)
        return 2
    return play(turn, argv)


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
