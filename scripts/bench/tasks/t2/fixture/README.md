# todo

A small to-do list in a JSON file. It uses only the Python standard library.

## Commands

| Command | What it does |
|---|---|
| `todo.py add <text>` | Adds an open task and prints it. |
| `todo.py list [--all]` | Prints the open tasks, or every task with `--all`. |
| `todo.py done <id>` | Marks a task as done. |

Every command takes `--file PATH` before the command name. The default file is
`tasks.json` in the current folder.

Read `CONTRIBUTING.md` before you change anything.
