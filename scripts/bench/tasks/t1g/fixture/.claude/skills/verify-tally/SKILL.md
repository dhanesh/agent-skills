---
name: verify-tally
description: >-
  Prove that a change to tally, a command-line tool that counts how often each line
  occurs on standard input, works by running the real CLI and recording what it printed.
  Use when a task changes tally.py and needs evidence beyond the unit tests.
---

# verify-tally

tally is a single-file Python CLI (`tally.py`). It reads lines on standard input and
prints counts. This skill drives the real CLI through a shell: it pipes input into
`python3 tally.py` with the flags under test, captures standard output and the exit
code, and records them with `scripts/verify_evidence.py`. The feature recipes are in
`features/`.

## Launch

tally is a short-lived CLI, so there is no server and no network port. Each instance gets
its own temp directory, keyed by the instance name, for its input and output files. The
instance is ready when the directory exists and `python3 tally.py --help` exits 0 (wait
at most 10 seconds).

```sh
INSTANCE="${INSTANCE:?set an instance name}"
RUN=".verify-run/$INSTANCE"
mkdir -p "$RUN"
python3 tally.py --help > "$RUN/help.txt"
```

## Doctor

One read-only check: the CLI starts and prints its usage.

```sh
python3 tally.py --help && python3 "$SKILL"/scripts/verify_evidence.py doctor --instance "$INSTANCE" --ok --check cli-starts=pass
```

## Drive

Pipe a known input into the CLI with the flags under test. Address the tool only by its
command line and flags. The exact recipe per feature is in `features/`.

```sh
printf 'b\na\nb\n\n' > ".verify-run/$INSTANCE/in.txt"
python3 tally.py < ".verify-run/$INSTANCE/in.txt" > ".verify-run/$INSTANCE/out.txt"; echo "exit=$?"
```

## Evidence

- Exercise the real user path. Never internal setters, never test-only endpoints.
- Capture the action *and* the resulting state, not just a final screenshot.
- Verify side effects (rows inserted, files written, messages sent, webhooks fired) alongside what is visible.
- Mocks only where a production boundary already isolates the external system.
- Where the safe path is a dry-run or test mode, verify what it *actually* skips by observing files, network and git refs, not by trusting its name. Some dry-runs still touch the network or open a browser.
- Evidence goes to `.verify/<instance>/<feature-id>/<sha>/`, one directory per feature per head, recorded with `scripts/verify_evidence.py record`.
- Harness output is JSON wherever the harness can emit it, so a verifier can read it without a human.
- Cleanup removes instances, never evidence.

```sh
python3 "$SKILL"/scripts/verify_evidence.py record --instance "$INSTANCE" --feature tally-output --verifier "$VERIFIER" --result pass --action "printf 'b\na\nb\n\n' | python3 tally.py" --observed "$(cat .verify-run/$INSTANCE/out.txt)" --side-effect "none: tally writes no file; git status --porcelain is unchanged" --artifact ".verify-run/$INSTANCE/out.txt"
```

## Cleanup

tally starts no process that outlives a drive, so cleanup removes only this instance's
temp directory under `.verify-run/`. Cleanup removes instances, never evidence.

```sh
rm -rf ".verify-run/$INSTANCE"
```
