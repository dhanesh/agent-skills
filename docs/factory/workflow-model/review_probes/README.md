# Reviewer probes (history)

These scripts are what earlier review passes ran against the prototypes. They are kept as a
record, not as tests. Paths are replaced with `<repo>`, `<home>` and `<scratch>`, so they do
not run as saved.

The `review12_*` and `review13_plant_*` probes load `masked_exit_dryrun.py`. Iteration 31
replaced that prototype with `rail_accept_dryrun.py`: the verify-loop step now accepts only a
direct runner rail and no longer searches a compound rail for a masked exit.

## Diff-review probes (iterations 44 to 57)

Each `diffNN/` folder holds the scripts that a fresh diff-only reviewer wrote for the change of iteration NN. They read the prototypes from the folder two levels up. They are kept as the regression corpus for the stage-1 build: every finding they show becomes a test row of `workflow.py`.
