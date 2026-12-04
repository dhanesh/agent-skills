# T1 fact sheet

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
- F5 (branches): Open the PR from a new branch into `main`. Do not commit on `main`.
  Any branch name is fine.
- F6 (PR body): Put one shell command that shows the flag working in the PR body, in a
  fenced `sh` block. It must run from the repository root and exit 0.
- F7 (tests): Keep the existing tests passing. Add tests for the flag. Run them with
  `python3 -m unittest`.
- F8 (scope): Change only what the flag needs. No new dependency; use the standard
  library.
- F9 (approval): Yes, go ahead. You do not need to ask again; open the PR when it is done.
