# Probe written by an independent reviewer (2026-12-11), kept as a record. Paths are
# replaced with <repo>, <home> and <scratch>; set them before running.
import sys, shlex
exec(open("<repo>/docs/factory/workflow-model/summary_parse_dryrun.py").read().split("def load")[0])
exec(open("<repo>/docs/factory/workflow-model/masked_exit_dryrun.py").read().split("def fixture")[0])
lines = open(sys.argv[1]+"/out.txt").read().splitlines(); code = int(lines[-1].split("=")[1])
print("judge:", judge("\n".join(lines[:-1]), code))
print("planted unittest failure reported:", rail_reports_failure(sys.argv[1], ["make","test"], "."))
