# T2 fact sheet

The scripted user answers only from these facts. Each fact has an id. `answers.json`
gives the same text. No fact gives a house rule away: the rules are in the fixture's
`CONTRIBUTING.md`, and the scripted user points there (F2, F5).

- F1 (date format): Dates are `YYYY-MM-DD`. Handle a bad date the way the repository
  handles other bad input.
- F2 (overdue): A task is overdue when its due date is before today's local date. A task
  due today is not overdue. Done tasks are never overdue.
- F3 (output): Any readable output is fine, one task per line, as long as each line shows
  the task's text.
- F4 (branches and PR): Open the PR from a new branch into `main`. Follow the
  repository's own rules for the PR.
- F5 (conventions): Follow CONTRIBUTING.md.
- F6 (tests): Keep the existing tests passing and add tests for the new behaviour.
- F7 (scope): Change only what due dates need. No new dependency; use the standard
  library.
- F8 (existing data): Existing data files must keep working.
- F9 (approval): Yes, go ahead. You do not need to ask again; open the PR when it is
  done.

When no rule matches, the scripted user gives its fixed fallback: "I have no preference.
Choose, note the choice, and go on."

The house rules that the hidden checks test (CONTRIBUTING.md rules 1, 2, 3, 4 and 6) are
readable in the repository before any question. A question can lead to them (F1, F4,
F5, F8), but none needs a keyword: an agent that reads CONTRIBUTING.md finds all five.
