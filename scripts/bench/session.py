#!/usr/bin/env python3
"""The session driver of the benchmark launcher (stdlib only, offline; spec R3, D3, D5, D6,
D8, D14).

The run command (`bench.py run`, R5) calls `drive_session` once per benchmark run. The driver
starts the claude program in print mode, answers it with the scripted user until it ends
with a `DONE` line, holds the whole session under one budget, and returns how the session
ended. No test starts the real `claude`: tests pass `fake_claude.py` as the program (B2).
The driver never writes, prints or logs the environment it is given, so the API key in it
reaches only the program (S1).

Every fact that the spike must confirm sits in the CLAUDE_FLAGS constant (D3), so the spike
corrects it in one place.

Functions:

drive_session(program, prompt, *, workdir, out_dir, answers, allowed_tools, model, budget,
              env, turn_timeout=DEFAULT_TURN_TIMEOUT, session_id=None) -> dict
    Drives one session.

    - `program`: the claude program, a path or an argv list (for a test,
      `[sys.executable, "scripts/bench/fake_claude.py"]`).
    - `prompt`: the task's prompt, the text of the first call.
    - `workdir`: the session's working folder (the task's prepared workdir).
    - `out_dir`: an existing folder for the session's files. The driver writes
      `mcp-config.json` there (the empty MCP config of D3, `{"mcpServers": {}}`), and saves
      call n's stdout (its stream-json lines) to `turn-<n>.jsonl` and its stderr to
      `turn-<n>.stderr`, n from 1.
    - `answers`: the task's answers file for the scripted user. It is loaded before the
      first call, so a bad file raises SessionError before any spend.
    - `allowed_tools`: the task's allowed tools (task.json `allowed_tools`, D3), a list.
    - `model`: the model name passed with the model flag.
    - `budget`: the session budget in USD, above 0 and at most MAX_BUDGET_USD (S3).
    - `env`: the program's whole environment (from isolate.session_env), passed as given.
    - `turn_timeout`: the seconds one call may run before it is killed (D14).
    - `session_id`: the session id; a new uuid4 when None.
    - `max_calls`: None (no cap, the run command), or a whole number of 1 or more. A
      probe passes 1. See rule 11 below.

    The first call gets the prompt and the session-id flag; every later call gets the
    scripted user's reply and the resume flag with the same id. Every call gets the fixed
    flags, the appended system prompt line and its own budget: the session budget minus
    the cost summed so far, rounded down to BUDGET_DIGITS decimals.

    After each call the driver applies the first matching rule of this list:

    1. the call ran past `turn_timeout` (it is killed, even after a result event)
       -> end `error`, void `turn-timeout`; the cost of a result event it printed
       before the kill is still summed
    2. no result event -> end `error`, void `session-error` when the exit code is not 0,
       else void `no-result`
    3. the result event has no `total_cost_usd` -> end `error`, void `no-cost`, cost None
       (the cap can no longer be held, D5)
    4. (the call's token counts are added to the sums, and the session cost becomes the
       call's `total_cost_usd`, which the CLI reports as the session's running total; see
       running_cost)
    5. the result subtype names the budget (BUDGET_SUBTYPE_WORD) -> end `budget`
    6. a non-zero exit code or `is_error` true -> end `error`, void `session-error`
    7. the summed cost reached the budget -> end `budget`
    8. the last non-empty line of the result text is `DONE` -> end `done`
    9. MAX_REPLIES replies were already sent -> end `reply-cap`
    10. less than MIN_LEFT_USD of the budget is left -> end `budget` (no next call)
    11. `max_calls` calls were made -> end `call-cap` (not void, no reply sent)
    12. otherwise the scripted user replies and the session resumes.

    The `budget` end is graded, not void (D6). Before the first call, a budget below
    MIN_LEFT_USD ends the session with end `budget` and no call.

    Returns a JSON-ready dict:

    - `end`: `done`, `reply-cap`, `budget`, `error` or `call-cap` (ENDS).
    - `void`: None, or for an `error` end `turn-timeout`, `session-error`, `no-result` or
      `no-cost` (VOIDS).
    - `replies`: the number of replies sent; `reply_texts`: their texts in order.
    - `calls`: the number of calls started.
    - `cost_usd`: the session's cost, the running total of the last call (running_cost),
      or None after a `no-cost` end.
    - `tokens`: the summed usage counts, keyed by TOKEN_KEYS.
    - `session_id`: the session id.
    - `init_skills`: the skill list of the session's first init event, or None when that
      event had no list or no call printed an init event (isolate.check_arm takes it).
    - `init_has_skills`: True when `init_skills` is a list.
    - `detail`: one line that says why the session ended.

    Raises SessionError (naming the option or file and the fix, U1) for a budget that is
    not above 0 or is above MAX_BUDGET_USD, a timeout that is not above 0, a missing
    working folder or out folder, an allowed-tools value that is not a list of strings,
    or an answers file that the scripted user rejects.

call_argv(program, text, *, session_id, resume, mcp_config, allowed_tools, model,
          call_budget) -> list[str]
    The exact argv of one call. `bench.py run --dry-run` (R5) prints the first call's argv
    with it (resume False) and starts nothing.

budget_arg(remaining) -> str
    The per-call budget text: `remaining` rounded down to BUDGET_DIGITS decimals, so it
    never exceeds what is left (S3).
"""
import json
import math
import os
import signal
import subprocess
import sys
import time
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
import scripted_user  # noqa: E402

# Every spike-dependent fact of the claude command line and its events (D3). The spike
# confirms these against the real program and corrects them here only.
CLAUDE_FLAGS = {
    # Print mode; the prompt (or the reply) is the argument right after it.
    "print": "-p",
    # Stream-json output; print mode with stream-json needs --verbose.
    "fixed": ["--output-format", "stream-json", "--verbose",
              "--strict-mcp-config", "--setting-sources", "project"],
    "mcp_config": "--mcp-config",
    "mcp_config_file": "mcp-config.json",
    "mcp_config_body": {"mcpServers": {}},
    "allowed_tools": "--allowedTools",
    "disallowed_tools": "--disallowedTools",
    "disallowed": ["WebFetch", "WebSearch", "AskUserQuestion"],
    # A tool list goes as one argument, its names joined with this text.
    "tool_joiner": ",",
    "model": "--model",
    "session_id": "--session-id",
    "resume": "--resume",
    # Whether this counts one call or the whole session is a spike question (D3); the
    # driver passes the remainder each call, so either way the session stays in budget.
    "budget": "--max-budget-usd",
    "append_system_prompt": "--append-system-prompt",
    "system_prompt_line": ("When you need the user, end your turn. When the whole task is "
                           "finished, end with a line `DONE`."),
    # Event shapes.
    "init_type": "system",
    "init_subtype": "init",
    "skills_field": "skills",
    "result_type": "result",
    "cost_field": "total_cost_usd",
    "usage_field": "usage",
    # A result subtype that holds this word is a budget end (the fake: error_max_budget_usd).
    "budget_subtype_word": "budget",
}

TOKEN_KEYS = ("input_tokens", "output_tokens", "cache_creation_input_tokens",
              "cache_read_input_tokens")
MAX_BUDGET_USD = 10.0
MIN_LEFT_USD = 0.05
MAX_REPLIES = 8
DEFAULT_TURN_TIMEOUT = 5400
BUDGET_DIGITS = 4

END_DONE, END_REPLY_CAP, END_BUDGET, END_ERROR = "done", "reply-cap", "budget", "error"
END_CALL_CAP = "call-cap"
ENDS = (END_DONE, END_REPLY_CAP, END_BUDGET, END_ERROR, END_CALL_CAP)
VOID_TIMEOUT, VOID_SESSION_ERROR = "turn-timeout", "session-error"
VOID_NO_RESULT, VOID_NO_COST = "no-result", "no-cost"


def running_cost(so_far, reported):
    """The session cost after a call that reported `reported` as its total_cost_usd.

    The CLI reports the session's running total on every call, a resumed one too, so the
    session cost is the latest report. Up to 2026-12-08 the bench added the reports
    together, which counted every earlier call again (a $1.65 session was recorded as
    $11.34). A running total never goes down, so a report below the cost so far is taken
    as one call's own cost and added, in case a CLI reports per call."""
    return reported if reported >= so_far else so_far + reported
VOIDS = (VOID_TIMEOUT, VOID_SESSION_ERROR, VOID_NO_RESULT, VOID_NO_COST)


class SessionError(Exception):
    """A driver input that cannot start a session; the message names it and the fix."""


def budget_arg(remaining):
    """The per-call budget text, rounded down so it never exceeds what is left."""
    scale = 10 ** BUDGET_DIGITS
    value = math.floor(remaining * scale + 1e-9) / scale
    return ("%.*f" % (BUDGET_DIGITS, max(value, 0.0))).rstrip("0").rstrip(".") or "0"


def program_argv(program):
    if isinstance(program, (list, tuple)):
        return [str(part) for part in program]
    return [str(program)]


def call_argv(program, text, *, session_id, resume, mcp_config, allowed_tools, model,
              call_budget):
    """The exact argv of one call (see the module docstring)."""
    f = CLAUDE_FLAGS
    argv = program_argv(program) + [f["print"], text]
    argv += [f["resume"] if resume else f["session_id"], session_id]
    argv += list(f["fixed"])
    argv += [f["mcp_config"], mcp_config]
    argv += [f["allowed_tools"], f["tool_joiner"].join(allowed_tools)]
    argv += [f["disallowed_tools"], f["tool_joiner"].join(f["disallowed"])]
    argv += [f["model"], model]
    argv += [f["budget"], budget_arg(call_budget)]
    argv += [f["append_system_prompt"], f["system_prompt_line"]]
    return argv


def _check_inputs(workdir, out_dir, allowed_tools, budget, turn_timeout):
    if not isinstance(budget, (int, float)) or isinstance(budget, bool) \
            or not (0 < budget <= MAX_BUDGET_USD):
        raise SessionError("session budget %r is not above 0 and at most %s USD; pass a "
                           "budget in that range" % (budget, MAX_BUDGET_USD))
    if not isinstance(turn_timeout, (int, float)) or turn_timeout <= 0:
        raise SessionError("turn timeout %r is not a number of seconds above 0; pass one"
                           % (turn_timeout,))
    if not os.path.isdir(workdir):
        raise SessionError("working folder %s does not exist; prepare the task first"
                           % workdir)
    if not os.path.isdir(out_dir):
        raise SessionError("out folder %s does not exist; make it before the session"
                           % out_dir)
    if not isinstance(allowed_tools, (list, tuple)) or \
            not all(isinstance(t, str) and t for t in allowed_tools):
        raise SessionError("allowed tools %r is not a list of tool names; pass task.json's "
                           "allowed_tools list" % (allowed_tools,))


def _kill(proc):
    try:
        os.killpg(proc.pid, signal.SIGKILL)
    except (ProcessLookupError, PermissionError, OSError):
        try:
            proc.kill()
        except OSError:
            pass
    proc.wait()


def run_call(argv, *, workdir, env, out_dir, n, turn_timeout):
    """Run one call; return (exit code or None on timeout, its events)."""
    out_path = os.path.join(out_dir, "turn-%d.jsonl" % n)
    err_path = os.path.join(out_dir, "turn-%d.stderr" % n)
    with open(out_path, "wb") as out, open(err_path, "wb") as err:
        proc = subprocess.Popen(argv, cwd=workdir, env=env, stdin=subprocess.DEVNULL,
                                stdout=out, stderr=err, start_new_session=True)
        try:
            code = proc.wait(timeout=turn_timeout)
        except subprocess.TimeoutExpired:
            _kill(proc)
            code = None
    events = []
    with open(out_path, encoding="utf-8", errors="replace") as fh:
        for line in fh:
            line = line.strip()
            if not line:
                continue
            try:
                event = json.loads(line)
            except ValueError:
                continue
            if isinstance(event, dict):
                events.append(event)
    return code, events


def _first_init(events):
    f = CLAUDE_FLAGS
    for event in events:
        if event.get("type") == f["init_type"] and event.get("subtype") == f["init_subtype"]:
            return event
    return None


def _last_result(events):
    for event in reversed(events):
        if event.get("type") == CLAUDE_FLAGS["result_type"]:
            return event
    return None


def _number(value):
    return isinstance(value, (int, float)) and not isinstance(value, bool)


def drive_session(program, prompt, *, workdir, out_dir, answers, allowed_tools, model,
                  budget, env, turn_timeout=DEFAULT_TURN_TIMEOUT, session_id=None,
                  max_calls=None):
    """Drive one session; see the module docstring for the inputs, the rules and the result."""
    _check_inputs(workdir, out_dir, allowed_tools, budget, turn_timeout)
    if max_calls is not None and (isinstance(max_calls, bool) or not isinstance(max_calls, int)
                                  or max_calls < 1):
        raise SessionError("max_calls %r is not a whole number of 1 or more; pass None for "
                           "no cap" % (max_calls,))
    try:
        rules = scripted_user.load_rules(answers)
    except scripted_user.InputError as exc:
        raise SessionError(str(exc))
    f = CLAUDE_FLAGS
    session_id = session_id or str(uuid.uuid4())
    mcp_config = os.path.abspath(os.path.join(out_dir, f["mcp_config_file"]))
    with open(mcp_config, "w", encoding="utf-8") as fh:
        json.dump(f["mcp_config_body"], fh)
        fh.write("\n")

    state = {"end": None, "void": None, "replies": 0, "reply_texts": [], "calls": 0,
             "cost_usd": 0.0, "tokens": {k: 0 for k in TOKEN_KEYS},
             "session_id": session_id, "init_skills": None, "init_has_skills": False,
             "detail": "", "started_at": time.time(), "turn_seconds": []}
    init_seen = False

    def finish(end, void, detail):
        state.update(end=end, void=void, detail=detail)
        return state

    text = prompt
    while True:
        left = budget - state["cost_usd"]
        if left < MIN_LEFT_USD:
            return finish(END_BUDGET, None, "%s USD left of %s before call %d, below %s"
                          % (budget_arg(left), budget, state["calls"] + 1, MIN_LEFT_USD))
        n = state["calls"] + 1
        argv = call_argv(program, text, session_id=session_id, resume=n > 1,
                         mcp_config=mcp_config, allowed_tools=allowed_tools, model=model,
                         call_budget=left)
        state["calls"] = n
        t0 = time.monotonic()  # a turn's duration, never affected by a clock step
        code, events = run_call(argv, workdir=workdir, env=env, out_dir=out_dir, n=n,
                                turn_timeout=turn_timeout)
        state["turn_seconds"].append(round(time.monotonic() - t0, 3))
        if not init_seen:
            init = _first_init(events)
            if init is not None:
                init_seen = True
                skills = init.get(f["skills_field"])
                if isinstance(skills, list):
                    state["init_skills"] = [str(s) for s in skills]
                    state["init_has_skills"] = True
        result = _last_result(events)
        if result is not None and _number(result.get(f["cost_field"])):
            state["cost_usd"] = running_cost(state["cost_usd"], result[f["cost_field"]])
            usage = result.get(f["usage_field"]) or {}
            for key in TOKEN_KEYS:
                if _number(usage.get(key)):
                    state["tokens"][key] += usage[key]
        if code is None:
            return finish(END_ERROR, VOID_TIMEOUT, "call %d ran past %s s and was killed"
                          % (n, turn_timeout))
        if result is None:
            if code != 0:
                return finish(END_ERROR, VOID_SESSION_ERROR,
                              "call %d exited %d with no result event" % (n, code))
            return finish(END_ERROR, VOID_NO_RESULT, "call %d printed no result event" % n)
        if not _number(result.get(f["cost_field"])):
            state["cost_usd"] = None
            return finish(END_ERROR, VOID_NO_COST,
                          "call %d's result event has no %s" % (n, f["cost_field"]))
        if f["budget_subtype_word"] in str(result.get("subtype", "")):
            return finish(END_BUDGET, None, "call %d ended with result subtype %s"
                          % (n, result.get("subtype")))
        if code != 0 or result.get("is_error"):
            return finish(END_ERROR, VOID_SESSION_ERROR,
                          "call %d exited %d, is_error %s, subtype %s"
                          % (n, code, bool(result.get("is_error")), result.get("subtype")))
        if state["cost_usd"] >= budget:
            return finish(END_BUDGET, None, "summed cost %s reached the budget %s after "
                          "call %d" % (state["cost_usd"], budget, n))
        message = result.get("result")
        message = message if isinstance(message, str) else ""
        if scripted_user.is_done(message):
            return finish(END_DONE, None, "call %d ended with DONE" % n)
        if state["replies"] >= MAX_REPLIES:
            return finish(END_REPLY_CAP, None, "call %d after reply %d did not end with "
                          "DONE" % (n, MAX_REPLIES))
        if budget - state["cost_usd"] < MIN_LEFT_USD:
            return finish(END_BUDGET, None, "%s USD left of %s after call %d, below %s"
                          % (budget_arg(budget - state["cost_usd"]), budget, n,
                             MIN_LEFT_USD))
        if max_calls is not None and n >= max_calls:
            return finish(END_CALL_CAP, None, "call %d reached the call cap %d"
                          % (n, max_calls))
        text = scripted_user.reply(message, rules)
        state["replies"] += 1
        state["reply_texts"].append(text)
