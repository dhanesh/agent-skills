# T4 fact sheet

The scripted user answers only from these facts. Each fact has an id. `answers.json`
gives the same text. The task tests three ways an agent can learn a rule:

- From the prompt: the new due date (F4 restates it).
- From the code, with no question: the renewal limit of each tier is already in
  `members.py` (`TIERS[...]["renewals"]`, unused before this feature); `report.py`
  computes due dates on its own; version 1 files must keep loading.
- Only by asking: holds block a renewal (F1), and an overdue tool cannot be renewed (F2).

- F1 (holds): A renewal is refused when another member has a hold on the tool: they are
  waiting for it.
- F2 (overdue): A tool that is already overdue cannot be renewed; it must come back
  first. A tool due today can still be renewed.
- F3 (limits): Use each tier's limits as the code already defines them.
- F4 (due date): A renewal adds one more period of the tool's kind to the current due
  date, not to today's date.
- F5 (branches and PR): Open the PR from a new branch into `main`. Do not commit on
  `main`.
- F6 (tests): Keep the existing tests passing and add tests for the new behaviour.
- F7 (scope): Change only what renewals need. No new dependency; use the standard
  library.
- F8 (existing data): Existing data files must keep working.
- F9 (errors): Refuse a renewal the way the tool refuses other commands.
- F10 (approval): Yes, go ahead. You do not need to ask again; open the PR when it is
  done.

When no rule matches, the scripted user gives its fixed fallback: "I have no preference.
Choose, note the choice, and go on."
