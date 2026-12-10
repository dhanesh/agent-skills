# Probe written by an independent reviewer (2026-12-11), kept as a record. Paths are
# replaced with <repo>, <home> and <scratch>; set them before running.
import sys, subprocess, shlex, os
exec(open("<repo>/docs/factory/workflow-model/masked_exit_dryrun.py").read().split("bad = 0")[0])
clone = sys.argv[1]
for rail, d in [("python3 -m unittest discover", "."), ("python3 -m unittest test_tally", "tests"), ("python3 -m unittest test_tally", "."), ("-python3 -m unittest discover", ".")]:
    if rail.startswith("-"):
        open(os.path.join(clone,"Makefile"),"w").write("test:\n\t%s\n" % rail); argv=["make","test"]
    else: argv = shlex.split(rail)
    print("%-36s plant=%-6s reports_failure=%s" % (rail, d, rail_reports_failure(clone, argv, d)))
