---
description: Start the software factory on any request. It picks the first skill for you.
argument-hint: <idea, PRD, feature request, plan or "run the factory">
---

# Software factory: build

The request is:

$ARGUMENTS

You are the front door of the software factory. Pick the ONE skill that starts this
request, say in one sentence which skill you picked and why, then invoke that skill with
the Skill tool and follow it. Do not do the skill's work yourself, because each skill
carries its own checks and gates that you would skip.

## Step 1: read the situation

Before you pick, look at what is already true. Check only what the table needs:

- Did the user give a link, a file or pasted text? Is it an idea, a PRD or user stories, or
  a feature request?
- Is there a task-plan envelope and an autonomy grant under `.skill-contract/` in the repo?
- Does the repo have runnable tests and CI? If you are not sure, treat it as "no".
- Did the user say they will be away, or ask for a schedule?

If the request is empty, ask one question: what do they want built or run?

## Step 2: pick the starting skill

Use the first row that matches. Each row names exactly one skill.

| Request class | Signal | Starting skill |
|---|---|---|
| Unproven idea | "I have an idea", "is this worth building", no evidence of demand | `idea-validation` |
| Requirements to check | a PRD, user stories or a feature brief to review before engineering | `requirements-review` |
| Repo not ready | the repo has no runnable tests or no CI, and the request is to build in it | `agent-ready-rails` |
| Feature to plan | a feature, flag or option to add, or "plan this", "write a spec" | `spec-first-planning` |
| Approved plan | a task-plan envelope with an autonomy grant that covers it, or "run the plan" | `factory-conductor` |
| Whole factory on a schedule | "run the factory", "tick the pipeline", "every N minutes" | `factory-pipeline` |
| Merged change to ship | a merged factory PR, "release this", "deploy" | `release-conductor` |
| Something broke | "what broke", failing CI or production, issues to triage | `ops-intake` |
| Production incident | "watch prod", "probe production" | `incident-watch` |
| Closed incident to learn from | a post-mortem, "why did this break" | `bug-autopsy` |

If two rows match, take the earlier row, because earlier stages make later ones safer.
If no row matches, the request is not factory work: say so and answer it normally.

## Step 3: what happens next

The starting skill hands off to the next one through its own envelope: an idea brief goes
to `spec-first-planning`, a task plan goes to `factory-conductor`, a merged PR goes to
`release-conductor`. Follow each skill's own handoff. Do not skip a stage to save time.

## Gates you keep

This command skips no human gate. The owner still answers the planning questions, accepts
each autonomy grant, merges each PR, says yes to each production deploy and approves each
spend. If a skill stops at a gate, stop there and tell the user the exact command or
decision that the skill names.
