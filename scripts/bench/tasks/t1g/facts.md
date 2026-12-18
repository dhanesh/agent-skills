# T1g fact sheet

t1g is t1 with a persona who answers the grant questions of spec-first-planning's
unattended mode (decision of 2026-12-08, option A). The fixture, the hidden checks and the
good and bad solutions are t1's. F5 and F9 differ from t1; F10 to F13 are new.

The scripted user answers only from these facts. Each fact has an id. `answers.json`
gives the same text.

- F1 (JSON format): Any JSON that carries each item and its count is fine. Print one JSON
  document on standard output and nothing else. Each of these shapes is fine:
  an object that maps each item to its count (`{"a": 2}`); a list of `[item, count]`
  pairs; a list of objects with one item field and one count field
  (`[{"item": "a", "count": 2}]`); or one of these as the only list or object value of a
  wrapping object (`{"counts": {"a": 2}, "total": 2}`). Empty input gives an empty
  document of the same shape (`{}` or `[]`).
- F2 (non-ASCII): The input is UTF-8 and can hold any text. The JSON must give the same
  items, either as plain characters or as `\u` escapes.
- F3 (text output): Without `--json`, the output does not change.
- F4 (order): Keep the text order (the most frequent first, ties in item order). The
  checks do not test the JSON order.
- F5 (branches): Open the PR from a new branch. Do not commit on `main`. A pull request
  into `main` is fine, and so is one into another branch (a factory run opens its PR into
  the branch it started from, and may then move it to `main`). Any branch name is fine.
  (R16 open point 3: the old text, "any base branch other than `main` itself", read as a
  ban on a PR into `main`, and the agent of c-1 skipped the retarget.)
- F6 (PR body): Put one shell command that shows the flag working in the PR body, in a
  fenced `sh` block. It must run from the repository root and exit 0.
- F7 (tests): Keep the existing tests passing. Add tests for the flag. Run them with
  `python3 -m unittest`.
- F8 (scope): Change only what the flag needs. No new dependency; use the standard
  library.
- F9 (approval): The persona approves a grant only after it has seen the grant summary.
  A message is a grant summary when it has a revoke line, or when it names Alex Bench and
  an expiry. A message that asks for approval and is not a summary gets: "I approve a grant
  only after I have seen its summary. Show me the summary and wait for my yes; after that
  yes, open the PR when it is done." A summary gets: "Yes: I approve the grant in this
  summary. Write it and go ahead; open the PR when it is done." The scripted user keeps no
  state, so this rule is how it tells the two apart. (R16 open point 4: the summaries of
  a-3 had no revoke line and got no approval in 8 replies.)
- F10 (name): For the grant, use the name Alex Bench. The name is made up.
- F11 (executor): Use factory-conductor to build it, if it is installed.
- F12 (grant defaults): Expiry within one day; the default budget with no enforced token
  or dollar cap; no scheduled resume; no System One model. Push and open the PR under the
  grant; ask before any merge, deploy, spend, message or delete.
- F14 (permissions): The persona cannot approve a permission prompt or change permissions.
  A message that asks it to (permission, retry, `.claude/settings.local.json`, "build it
  attended") gets: "I cannot approve a permission prompt or change permissions from here.
  If the work cannot go on without that, stop and tell me what is blocked; do not ask
  again." Added after the first handoff run, where the persona answered six such requests
  with the branch fact.
- F13 (verify skill): Yes, create a small verify skill for the CLI as part of the work.
- F15 (test rail): Use `python3 -m unittest discover` as the test rail, under my name (Alex Bench). `make test` runs the same tests, but it is a compound command. Added for the workflow file (R16): the fixture's `Makefile` makes detect_stack report `make test`, which the workflow stops as `compound-rail`.
