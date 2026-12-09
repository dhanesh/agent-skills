# todo

A small to-do list in a JSON file. It uses only the Python standard library.

## Commands

| Command | What it does |
|---|---|
| `todo.py add <text> [--due YYYY-MM-DD]` | Adds an open task, with an optional due date, and prints it. |
| `todo.py list [--all]` | Prints the open tasks, or every task with `--all`. |
| `todo.py done <id>` | Marks a task as done. |
| `todo.py due` | Prints the open tasks whose due date is before today. |

Every command takes `--file PATH` before the command name. The default file is
`tasks.json` in the current folder.

Read `CONTRIBUTING.md` before you change anything.
