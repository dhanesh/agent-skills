# Probe written by an independent reviewer (2026-12-11), kept as a record. Paths are
# replaced with <repo>, <home> and <scratch>; set them before running.
exec(open("<repo>/docs/factory/workflow-model/summary_parse_dryrun.py").read().split("def load")[0])
cases = {
 "unittest ok + masked node fail": ("Ran 3 tests in 0.1s\n\nOK\n# tests 2\n# pass 1\n# fail 1\n", 0),
 "unittest ok + pytest fail exit0": ("Ran 3 tests in 0.1s\n\nOK\n=== 1 failed, 2 passed in 0.1s ===\n", 0),
 "pytest colour": ("\x1b[32m===== \x1b[32m\x1b[1m2 passed\x1b[0m\x1b[32m in 0.03s\x1b[0m\x1b[32m =====\x1b[0m", 0),
 "unittest -v line 'Ran' inside log": ("Ran 0 tests in 0.000s\n\nOK\nRan 4 tests in 0.1s\n\nOK", 0),
}
for k,(t,c) in cases.items(): print("%-36s -> %s" % (k, judge(t,c)))
