#!/usr/bin/env python3
"""The stop-rule statistic of the first-run benchmark (stdlib only, offline, no model).

Reads a results file: a JSON list of runs, each an object with a `task`, an `arm` and an
`outcome` (the outcome share, 0 to 1; `outcome_share` is accepted as the same field). It
computes the task-stratified mean difference in outcome share, candidate minus baseline,
with each task weighted by its share of the two arms' runs, and a one-sided permutation
p-value that shuffles the arm labels only within each task, as `perm()` does in
docs/factory/benchmark/sim/stoprule_sim3.py:

    p = (1 + shuffles whose statistic >= observed - 1e-12) / (1 + shuffles)

Output:
    STATS: <candidate> vs <baseline> diff=<d> p=<p> runs=<n1>/<n2> tasks=<k>
    STATS_RESULT: cross | futility | open
    PLATEAU: yes | no

cross when p <= alpha; futility when not cross and diff < 0; open otherwise. PLATEAU is yes
when the result is not cross and diff < 0.05. Runs of other arms are ignored. The same file,
seed and shuffle count always give the same p. Exit 0 on a result, 2 on bad input (a missing
or malformed file, a bad run, or a task with runs in only one of the two arms).
"""
import argparse
import json
import random
import sys

DEFAULT_SEED = 1
DEFAULT_SHUFFLES = 2000
DEFAULT_ALPHA = 0.05
PLATEAU_BELOW = 0.05
EPS = 1e-12


class InputError(Exception):
    """A results file the statistic cannot use; the message says what to fix."""


def load_runs(path):
    try:
        with open(path, encoding="utf-8") as fh:
            data = json.load(fh)
    except OSError as exc:
        raise InputError("cannot read results file %s (%s); pass an existing JSON file"
                         % (path, exc.strerror or exc))
    except ValueError as exc:
        raise InputError("results file %s is not valid JSON (%s); fix the file and rerun"
                         % (path, exc))
    if not isinstance(data, list):
        raise InputError("results file %s must hold a JSON list of runs; wrap the runs in [ ]"
                         % path)
    runs = []
    for i, run in enumerate(data):
        if not isinstance(run, dict):
            raise InputError("results file %s, run %d is not an object; give each run a task, "
                             "an arm and an outcome" % (path, i))
        task, arm = run.get("task"), run.get("arm")
        share = run.get("outcome", run.get("outcome_share"))
        if not isinstance(task, str) or not task or not isinstance(arm, str) or not arm:
            raise InputError("results file %s, run %d needs a non-empty string task and arm; "
                             "add them and rerun" % (path, i))
        if isinstance(share, bool) or not isinstance(share, (int, float)) or not 0 <= share <= 1:
            raise InputError("results file %s, run %d (task %s, arm %s) has outcome %r; give an "
                             "outcome share from 0 to 1" % (path, i, task, arm, share))
        runs.append((task, arm, float(share)))
    return runs


def stratify(runs, candidate, baseline):
    """Per task (sorted by id): (baseline shares, candidate shares). Raises for a one-arm task."""
    tasks = {}
    for task, arm, share in runs:
        if arm in (candidate, baseline):
            pair = tasks.setdefault(task, ([], []))
            pair[0 if arm == baseline else 1].append(share)
    if not tasks:
        raise InputError("no runs of arm %s or arm %s; check the arm names (--candidate, "
                         "--baseline)" % (candidate, baseline))
    for task in sorted(tasks):
        base, cand = tasks[task]
        if not base or not cand:
            missing = baseline if not base else candidate
            raise InputError("task %s has runs in only one arm (none in %s); add %s runs for "
                             "task %s or remove its other runs" % (task, missing, missing, task))
    return [tasks[t] for t in sorted(tasks)]


def statistic(strata, weights):
    return sum(w * (sum(c) / len(c) - sum(b) / len(b)) for w, (b, c) in zip(weights, strata))


def permutation_test(strata, seed=DEFAULT_SEED, shuffles=DEFAULT_SHUFFLES):
    """(observed diff, one-sided p). Labels are shuffled only within each task."""
    total = sum(len(b) + len(c) for b, c in strata)
    weights = [(len(b) + len(c)) / total for b, c in strata]
    observed = statistic(strata, weights)
    if abs(observed) < EPS:
        observed = 0.0  # equal arms: no float-noise futility, no "-0.0000"
    rng = random.Random(seed)
    ge = 0
    for _ in range(shuffles):
        shuffled = []
        for b, c in strata:
            pool = b + c
            rng.shuffle(pool)
            shuffled.append((pool[:len(b)], pool[len(b):]))
        ge += statistic(shuffled, weights) >= observed - EPS
    return observed, (ge + 1) / (shuffles + 1)


def verdict(diff, p, alpha=DEFAULT_ALPHA):
    if p <= alpha:
        result = "cross"
    elif diff < 0:
        result = "futility"
    else:
        result = "open"
    plateau = result != "cross" and diff < PLATEAU_BELOW
    return result, plateau


def main(argv=None):
    ap = argparse.ArgumentParser(
        description="Stratified permutation statistic of the benchmark stop rule.",
        epilog="Defaults: --seed %d, --shuffles %d, --alpha %s." % (
            DEFAULT_SEED, DEFAULT_SHUFFLES, DEFAULT_ALPHA))
    ap.add_argument("results", help="JSON list of runs: {task, arm, outcome (0 to 1)}")
    ap.add_argument("--candidate", default="candidate", help="candidate arm (default candidate)")
    ap.add_argument("--baseline", default="baseline", help="baseline arm (default baseline)")
    ap.add_argument("--seed", type=int, default=DEFAULT_SEED,
                    help="shuffle seed (default %d)" % DEFAULT_SEED)
    ap.add_argument("--shuffles", type=int, default=DEFAULT_SHUFFLES,
                    help="number of shuffles (default %d)" % DEFAULT_SHUFFLES)
    ap.add_argument("--alpha", type=float, default=DEFAULT_ALPHA,
                    help="cross when p <= alpha (default %s)" % DEFAULT_ALPHA)
    args = ap.parse_args(argv)
    try:
        if args.candidate == args.baseline:
            raise InputError("--candidate and --baseline are both %s; name two different arms"
                             % args.candidate)
        if args.shuffles < 1:
            raise InputError("--shuffles is %d; give 1 or more" % args.shuffles)
        if not 0 < args.alpha < 1:
            raise InputError("--alpha is %s; give a value between 0 and 1" % args.alpha)
        strata = stratify(load_runs(args.results), args.candidate, args.baseline)
    except InputError as exc:
        print("STATS_ERROR: %s" % exc, file=sys.stderr)
        return 2
    diff, p = permutation_test(strata, args.seed, args.shuffles)
    result, plateau = verdict(diff, p, args.alpha)
    n_cand = sum(len(c) for _, c in strata)
    n_base = sum(len(b) for b, _ in strata)
    print("STATS: %s vs %s diff=%.4f p=%.4f runs=%d/%d tasks=%d"
          % (args.candidate, args.baseline, diff, p, n_cand, n_base, len(strata)))
    print("STATS_RESULT: %s" % result)
    print("PLATEAU: %s" % ("yes" if plateau else "no"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
