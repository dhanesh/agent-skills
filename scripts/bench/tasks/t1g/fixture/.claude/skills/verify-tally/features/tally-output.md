# tally-output: count lines and print the result

- id: tally-output
- proven: no
- anchors: tally.py:main, tally.py:format_text, tally.py:tally

## What it is

A user pipes lines into `tally.py` and reads one `<count> <item>` line per distinct
non-empty line, the most frequent first, ties in item order. Each output format the CLI
offers through a flag is part of this feature.

## How to reach it

`python3 tally.py [flags] < input`. The only entry point is the command line; `--help`
lists the flags.

## Drive it

```sh
printf 'b\na\nb\n\n' | python3 tally.py; echo "exit=$?"
```

Expected output, exit code 0:

```
2 b
1 a
exit=0
```

For a flag that changes the output format, run the same input with the flag and check
the printed text against the format's rules. Run it with empty input too.

## Proof

Standard output equals the expected text exactly and the exit code is 0. The CLI writes
no file: `git status --porcelain` is unchanged after the drive.

## Gotchas

- Blank lines and surrounding white space are ignored, so `printf 'a\n a \n'` counts `a`
  twice.
- Empty input prints nothing and exits 0.
