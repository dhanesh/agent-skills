# Claude Code native "dynamic workflows" (the Workflow tool)

Scope: what the feature is, how it works, and what it guarantees, as input to the choice between driving the chain spec-first-planning -> autonomy grant -> factory-conductor -> PR with Claude Code workflows, or with our own tool-checked `workflow.json` plus a `workflow next` command.

Sources read (all on 2026-12-10):
- Official docs page "Orchestrate subagents at scale with dynamic workflows": https://code.claude.com/docs/en/workflows (abbreviated below as [Docs])
- Agent SDK TypeScript reference, `Workflow` tool input/output: https://code.claude.com/docs/en/agent-sdk/typescript.md (abbreviated [SDK])
- Claude Code CHANGELOG, top entry 2.1.341: https://raw.githubusercontent.com/anthropics/claude-code/main/CHANGELOG.md ([Changelog])
- Launch blog post, 2026-05-28: https://claude.com/blog/introducing-dynamic-workflows-in-claude-code ([Blog])
- The bundled `workflow-authoring` skill, loaded through the Skill tool (`Skill(workflow-authoring)`) in Claude Code 2.1.341 on this machine (no `.md` file for it exists under `~/.claude`; it ships inside the binary) ([Authoring skill, local 2.1.341])
- Strings in the installed binary `~/.local/share/claude/versions/2.1.341`, which hold the Workflow tool's own description, extracted with a byte search ([Binary 2.1.341])

The launch blog was read only through WebFetch's model summary, not verbatim. Blog claims below are marked "via fetch summary".

"Verified" means I read the claim in that source. "Unverified" means I did not find a source for it, or it comes from a secondary source.

## 1. What a workflow script is, where saved workflows live, how a run starts

### Takeaway
A workflow is a plain-JavaScript script that starts with a literal `export const meta = {name, description, phases?}`. The body calls `agent()`, `parallel()`, `pipeline()`, `phase()`, `log()`, and in 2.1.341 also `workflow()`, `args` and `budget`. A background runtime runs the script. Saved scripts live in `.claude/workflows/` (project), `~/.claude/workflows/` (personal) or a plugin's `workflows/` folder, and each becomes a `/<name>` command. A run starts through the `Workflow` tool with `script`, `name` or `scriptPath`.

### Cited Findings
- Verified. Definition: "A dynamic workflow is a JavaScript script that orchestrates many subagents at once. Claude writes the script for the task you describe, and a runtime executes it in the background while your session stays responsive." — [Docs](https://code.claude.com/docs/en/workflows)
- Verified. The docs table compares the options by who holds the plan. Subagents: "Claude, turn by turn". Skills: "Claude, following the prompt". Workflows: "The script". Intermediate results live in "Script variables". Workflows scale to "Dozens to hundreds of agents per run". Interruption: "Resumable in the same session". — [Docs](https://code.claude.com/docs/en/workflows)
- Verified. `meta` "must be a PURE LITERAL — no variables, function calls, spreads, or template interpolation. Required fields: `name`, `description`. Optional: `whenToUse` …, `phases`". Phase titles in `meta.phases` must match `phase()` calls exactly. — [Authoring skill, local 2.1.341]; the docs say the same and add that a non-literal `meta` drops `/<name>` from autocomplete — [Docs](https://code.claude.com/docs/en/workflows)
- Verified. Script hooks ([Authoring skill, local 2.1.341]):
  - `agent(prompt, {label, phase, schema, model, effort, isolation:'worktree', agentType})` spawns one subagent. Without `schema` it returns the final text. With `schema` (JSON Schema, root `type:'object'`) the subagent must call a StructuredOutput tool, and the call returns the validated object. It returns `null` if the user skips the agent or it dies on a terminal API error. `agentType` picks a custom subagent type from the Agent tool's registry.
  - `pipeline(items, stage1, stage2, …)` runs each item through all stages with no barrier between stages. A stage that throws turns that item into `null` and skips its later stages.
  - `parallel(thunks)` is a barrier. A thunk that throws resolves to `null`, and the call itself never rejects.
  - `phase(title)` and `log(msg)` are for progress display only.
  - `args` is the Workflow tool's `args` input, passed through unchanged.
  - `budget {total, spent(), remaining()}` holds the user's "+500k" token target. The target is "a HARD ceiling … once `spent()` reaches `total`, further `agent()` calls throw".
  - `workflow(nameOrRef, args)` runs another saved workflow or `{scriptPath}` inline. "Nesting is one level only."
- Verified. The public docs page names `agent()`, `pipeline()`, `parallel()`, `phase()`, `log()` and `args`. It does not mention `budget`, `workflow()` or `agentType`. Those appear only in the local authoring skill (2.1.341). — [Docs](https://code.claude.com/docs/en/workflows)
- Verified. `Date.now()`, `Math.random()` and an argument-less `new Date()` throw inside the script, "so that a relaunched run repeats the same `agent()` calls". `import()` fails before the run starts. The script is JavaScript, not TypeScript. — [Docs](https://code.claude.com/docs/en/workflows); [Authoring skill, local 2.1.341]
- Inference, not stated outright: the script's `return` value becomes the run's result. This follows from the examples (`return { confirmed }`) and the SDK text "returns one consolidated result". The result arrives in the session as a task notification ("a <task-notification> arrives when the workflow completes"). — [Binary 2.1.341] Workflow tool description; [SDK](https://code.claude.com/docs/en/agent-sdk/typescript.md) ("The final result arrives later as a task completion")
- Verified. Saved locations. You save from `/workflows` by pressing `s`. The two locations are `.claude/workflows/` (project, "shared with everyone who clones the repo") and `~/.claude/workflows/` (personal). Each saved workflow "runs as `/<name>` in future sessions". If a project workflow and a personal workflow share a name, the project one wins. Nested `.claude/workflows/` folders load along the path, and the closest one wins. — [Docs](https://code.claude.com/docs/en/workflows)
- Verified. Plugins ship workflows in a `workflows/` folder at the plugin root, or at the path in the `workflows` manifest field. A plugin workflow is namespaced as `/<plugin>:<meta.name>`. — [Docs](https://code.claude.com/docs/en/workflows)
- Verified. Workflows under `.claude/workflows` in an untrusted folder do not load ("weren't loaded because that folder isn't trusted"). — [Binary 2.1.341]
- Verified. Bundled workflow: `/deep-research <question>`. — [Docs](https://code.claude.com/docs/en/workflows)
- Verified. `Workflow` tool input: `script?`, `name?` ("Name of a built-in workflow or one saved in `.claude/workflows/`"), `scriptPath?` ("Takes precedence over `script` and `name`"; rejected when the session has no `Read` tool), `args?`, `resumeFromRunId?` ("Same session only"), and `title`/`description` (both ignored). At least one of `script`, `name` or `scriptPath` is required. Available in Agent SDK v0.3.149 and later. — [SDK](https://code.claude.com/docs/en/agent-sdk/typescript.md)
- Verified. `Workflow` tool output returns at once: `status: "async_launched" | "remote_launched"`, `taskId`, `runId`, `transcriptDir`, `scriptPath` (the persisted script), `summary`, `warning`, `error`. "a script that fails its syntax check returns `status: "async_launched"` with `error` set, and never runs." — [SDK](https://code.claude.com/docs/en/agent-sdk/typescript.md)
- Verified. Ways to start a run:
  1. The prompt keyword `ultracode`.
  2. A plain request in the user's words ("use a workflow").
  3. `/effort ultracode`, which is session-wide: Claude "plans a workflow for every substantive task".
  4. `claude --effort ultracode`, or the `ultracode` setting.
  5. Running a bundled or saved command `/<name>`.
  — [Docs](https://code.claude.com/docs/en/workflows)
- Verified. Watch a run with `/workflows`. Its keys: `p` pause or resume, `x` stop an agent or the run, `r` restart an agent, `s` save the script. — [Docs](https://code.claude.com/docs/en/workflows)
- Verified. Version history:
  - 2.1.154 "Introducing dynamic workflows".
  - 2.1.160 renamed the trigger keyword from `workflow` to `ultracode`.
  - 2.1.248 moved the script reference into the bundled `workflow-authoring` skill.
  - Current build: 2.1.341.
  — [Changelog](https://raw.githubusercontent.com/anthropics/claude-code/main/CHANGELOG.md)
- Verified via fetch summary. Blog published 2026-05-28. Now generally available for Pro, Max, Ultra, Team and Enterprise. On by default except on Pro, where the user turns it on in `/config`. — [Blog](https://claude.com/blog/introducing-dynamic-workflows-in-claude-code)

### Inferences
- A workflow is a fan-out and verify engine for subagents. It is not a typed state machine over named steps. Its "steps" are JavaScript control flow, and its state is script variables that persist only through the per-agent result journal.
- A saved workflow is a reusable `/<name>` command. A chain like ours could be one saved workflow that takes the spec path through `args`.

### Gaps
- I found no formal published specification, such as a grammar or a schema version for the script format. The docs page and the SDK typings are the only public contract, and the authoring skill documents more hooks (`workflow()`, `budget`, `agentType`) than the public page.
- Resolved, not a conflict. The local authoring skill says "capped at 10 at a time per workflow". The binary holds the template "min(16, max(2, CPUs - 2))", and this machine has 12 CPUs (`sysctl -n hw.ncpu`), so 10 is the same rule rendered for this machine. The docs give the default as up to 16, configurable 1 to 256 through `CLAUDE_CODE_WORKFLOW_MAX_CONCURRENT_AGENTS` (2.1.269 and later).

## 2. What it guarantees: step order, gates and human approval, resume, limits, background execution

### Takeaway
Order is exactly as deterministic as the JavaScript you write. The runtime blocks the sources of nondeterminism (clock, random) so that a replay can serve cached results. Nothing checks a typed state or a precondition between steps beyond what the script itself checks. Human approval happens only once, before launch: "No mid-run user input". For sign-off between stages, the docs say to run each stage as its own workflow. A run can resume only within the same session, by replaying a positional journal of agent results. A replay stops serving cached results at the first changed, failed or new call.

### Cited Findings
- Verified. The tool is described as "Execute a workflow script that orchestrates multiple subagents deterministically. Workflows run in the background — this tool returns immediately with a task ID." — [Binary 2.1.341]. The authoring skill says to use it "where control flow should be deterministic (loops, conditionals, fan-out) rather than model-driven" — [Authoring skill, local 2.1.341]
- Verified. Constraint table: "No mid-run user input — A run pauses on its own only for agent permission prompts and a usage-limit wait. For sign-off between stages, run each stage as its own workflow." — [Docs](https://code.claude.com/docs/en/workflows)
- Verified. Approval before launch. The CLI shows the planned phases with "Yes, run it", "Yes, and don't ask again for `<name>` in `<path>`" (only for bundled, saved or plugin workflows), "View raw script" and "No". The prompt depends on permission mode:
  - Auto: "First launch only … Skipped entirely when ultracode is on".
  - Manual and accept-edits: every run.
  - Bypass permissions: no prompt.
  - `claude -p` and the Agent SDK: no prompt, but normal allow, deny and ask rules apply. `Workflow` and `Workflow(<name>)` are valid permission rules.
  — [Docs](https://code.claude.com/docs/en/workflows)
- Verified. Subagents in a run "use your permission rules". In auto mode, "the prompt your script passes to `agent()` doesn't count as a request from you when the classifier reviews that subagent's actions". — [Docs](https://code.claude.com/docs/en/workflows); see also 2.1.323: "a prompt an app marks as not typed no longer reaches their agents as your request" — [Changelog](https://raw.githubusercontent.com/anthropics/claude-code/main/CHANGELOG.md)
- Verified. Resume. Relaunch with `Workflow({scriptPath, resumeFromRunId})`. "the longest unchanged prefix of agent() calls returns cached results instantly; the first edited, new, failed or never-started call and everything after it runs live." — [Authoring skill, local 2.1.341]. The docs give detail: replay happens "in the order agents start". A Failed agent reruns "and so does every agent the script starts after it, even ones that completed". A reordered script reruns from the first position that differs. Agents that were still running "start over". — [Docs](https://code.claude.com/docs/en/workflows)
- Verified. Resume scope: `resumeFromRunId` works in the "Same session only" — [SDK](https://code.claude.com/docs/en/agent-sdk/typescript.md). "If you background your session or exit Claude Code while a workflow run is in progress, the run doesn't continue on its own." After `Exit and stop tasks` you can `claude --resume` the session and ask for a relaunch, but "In a fresh session, Claude has no earlier run to relaunch and starts the workflow over." A missing journal gives a `nothing to resume` error. — [Docs](https://code.claude.com/docs/en/workflows)
- Verified. The journal is `<transcriptDir>/journal.jsonl`, with one result line per completed agent. — [Authoring skill, local 2.1.341]; [Binary 2.1.341]
- Verified. Resume bugs fixed recently, which point to a moving implementation:
  - 2.1.305 "Fixed Workflow resume re-running already-completed `pipeline()` and `parallel()` agents".
  - 2.1.318 and later: agents that failed at the usage limit rerun.
  - 2.1.326: Claude is now told "how many results were reused and where reuse stopped".
  — [Changelog](https://raw.githubusercontent.com/anthropics/claude-code/main/CHANGELOG.md); [Docs](https://code.claude.com/docs/en/workflows)
- Verified. Limits:
  - Concurrency is up to 16 by default, fewer on small CPUs, and configurable 1 to 256.
  - At most 4,096 items in one `parallel()` or `pipeline()` call, with an explicit error, not a silent cap.
  - At most 1,000 `agent()` calls per run.
  - No direct file system or shell access from the script.
  - No `import()`.
  — [Docs](https://code.claude.com/docs/en/workflows)
- Verified. Budget. The `budget.total` token target from a "+500k" directive is a hard ceiling: `agent()` throws past it — [Authoring skill, local 2.1.341]. The `Large workflow` warning appears at more than 25 agents or more than 1.5M projected tokens, and it is "advisory: it doesn't pause or limit the run". The size guideline (`small` <5, `medium` <10, `large` <50, or `unrestricted`) is "advice, not a cap". — [Docs](https://code.claude.com/docs/en/workflows)
- Verified. Background and notifications. The tool returns at once with a task ID, and "a <task-notification> arrives when the workflow completes". A usage limit pauses the run and it continues after the reset, but only in interactive subscription sessions, and not in `-p`, the SDK or background sessions. A stalled agent restarts at most 5 times. — [Binary 2.1.341]; [Docs](https://code.claude.com/docs/en/workflows)
- Verified. Isolation: `isolation: 'worktree'` gives an agent its own git worktree, which is "auto-removed if unchanged". — [Authoring skill, local 2.1.341]

### Inferences
- The guarantee is reproducible control flow over model calls, not a checked protocol. Nothing in the runtime knows that "spec approved" or "grant written" is a precondition for "conductor runs". The script has to encode those checks as JS conditions over agent outputs, and the agents produce the outputs that the checks read.
- Our chain has a human gate in the middle (the autonomy grant needs an explicit "yes"). The runtime cannot pause for that. The docs' own advice is one workflow per stage, with the human in the main conversation between them. So a single native workflow cannot span spec -> grant -> conductor -> PR.
- Resume needs the same session and stops at the first changed position. A multi-day chain that runs across sessions, machines or `/clear` gets no durable state from the runtime. A repo-committed `workflow.json` does not have this limit.

### Gaps
- I found no statement that the replay journal is stable across Claude Code versions, nor a published journal format.
- I found no documented way for a script to read or write files to hold its own durable state. The docs state that the script has no file system access.

## 3. Who may start a workflow; skills and workflows; shell commands

### Takeaway
Explicit opt-in is required. The model may call `Workflow` only when the user said `ultracode`, asked in their own words, ran a named or saved workflow, or ran a skill or slash command whose instructions say to call Workflow. So a SKILL.md can invoke a workflow when the user invoked the skill. I found no documented mechanism for a skill to bundle a workflow. Plugins (a `workflows/` folder) and `.claude/workflows/` are the documented routes. A skill that points at its own script through `scriptPath` is plausible but undocumented and untested. Workflow agents are ordinary subagents: they can run Bash, edit files and invoke skills. The script itself cannot.

### Cited Findings
- Verified. Opt-in rule in the tool description: "ONLY call this tool when the user has explicitly opted into multi-agent orchestration. … Explicit opt-in means one of:
  - The user included the keyword "ultracode" in their prompt …
  - The user directly asked you to run a workflow or use multi-agent orchestration in their own words … a task that would merely benefit from a workflow does not count.
  - The user invoked a skill or slash command whose instructions tell you to call Workflow.
  - The user asked you to run a specific named or saved workflow."
  Otherwise Claude must offer the workflow and ask. — [Binary 2.1.341]
- Verified. The keyword works only in a prompt that a human typed. It does not work with `-p`, unstamped SDK prompts, scheduled tasks, webhooks or relayed PR comments. — [Docs](https://code.claude.com/docs/en/workflows)
- Verified. The bundled `workflow-authoring` skill "does not itself authorize running one." — [Binary 2.1.341]
- Verified. Workflows can be turned off: through `/config`, `"disableWorkflows": true`, `CLAUDE_CODE_DISABLE_WORKFLOWS=1`, or managed settings for an organization. When off, the `ultracode` keyword and `/workflows` are unavailable. — [Docs](https://code.claude.com/docs/en/workflows)
- Verified. The script has "No direct filesystem or shell access … Agents read, write, and run commands. The script coordinates the agents". — [Docs](https://code.claude.com/docs/en/workflows)
- Verified. Workflow agents get the session's CLAUDE.md files and can reach MCP tools through ToolSearch. `agentType` selects any custom subagent. — [Authoring skill, local 2.1.341]
- Verified. Workflow agents can invoke skills: 2.1.295 "Fixed forked skills invoked from Workflow subagents delivering their results to the main conversation instead of the invoking agent". — [Changelog](https://raw.githubusercontent.com/anthropics/claude-code/main/CHANGELOG.md)
- Verified. Mods and hooks: 2.1.292 added workflow agents to the `agent.spawn` mod hook "so a mod can refuse them". 2.1.300 lets that hook rewrite an agent's `prompt` and `model`. — [Changelog](https://raw.githubusercontent.com/anthropics/claude-code/main/CHANGELOG.md)
- Verified. Distribution: through a plugin's `workflows/` folder, or through the `.claude/workflows/` and `~/.claude/workflows/` folders. — [Docs](https://code.claude.com/docs/en/workflows)
- Unverified. I found no documented SKILL.md frontmatter key that bundles a workflow script, and no statement that the `skills` CLI (npx skills) installs `.claude/workflows/` files. A grep of the full changelog for skill, plugin, save and scriptPath entries about workflows found none on this point. — [Changelog](https://raw.githubusercontent.com/anthropics/claude-code/main/CHANGELOG.md)

### Inferences
- A skill could say "call Workflow with `scriptPath: $SKILL_DIR/assets/x.workflow.js`" (the user invoking the skill counts as opt-in). The script would then have to be readable by the session: the docs say to use `/add-dir` or a Read allow rule for a path outside the working directory. The approval prompt still appears in manual mode.
- Authority does not flow into workflow agents. Under auto mode, `agent()` prompts are not treated as user requests (see Section 2). So a user's autonomy grant given in the main conversation would not by itself authorize workflow agents to push a branch or open the PR. Those actions would meet the classifier or permission rules without the user's words behind them. factory-conductor's push and PR steps are exactly that kind of action.
- Running gates (`make gate`, conductor.py, `workflow next`) inside a workflow means asking an agent to run them and report. The exit code reaches the script only as the agent's structured output, not directly. That is weaker evidence than a tool that the harness runs.

### Gaps
- I found no official example of a skill that ships and invokes a workflow script. The pattern above is inferred, not documented.

## 4. Failure, bad subagent output, and changing the plan mid-run

### Takeaway
Failure handling is per call. A failed or stopped agent becomes `null` inside `parallel()` and `pipeline()`, but a directly awaited failure ends the run. A `schema` enforces output shape with up to 5 validation retries. Content correctness is left to script-level patterns (adversarial verify, judge panels). The plan cannot change mid-run except by stopping, editing the persisted script and relaunching with resume. No user input is possible during a run.

### Cited Findings
- Verified. `agent()` "Returns null if the user skips the agent mid-run or the subagent dies on a terminal API error after retries". `parallel()` "never rejects". In `pipeline()`, "A stage that throws drops that item to `null`". — [Authoring skill, local 2.1.341]
- Verified. Stalls: an agent restarts at most 5 times. After that, "Inside `parallel()` or `pipeline()`: the run carries on with `null` … Awaited directly: the run ends with the error." — [Docs](https://code.claude.com/docs/en/workflows)
- Verified. Schema: Claude Code checks the schema before it starts the agent, and a schema it can prove contradictory fails at once. If output still fails validation "after five attempts, the call fails" (`MAX_STRUCTURED_OUTPUT_RETRIES`). 2.1.186 fixed an infinite loop here. — [Docs](https://code.claude.com/docs/en/workflows); [Changelog](https://raw.githubusercontent.com/anthropics/claude-code/main/CHANGELOG.md)
- Verified. A schema checks only shape. For wrong but well-formed output, the reference recommends patterns: "Adversarial verify: spawn N independent skeptics per finding … Kill if ≥majority refute", plus perspective-diverse verify, judge panel and completeness critic. — [Authoring skill, local 2.1.341]
- Verified. A known failure mode was fixed in 2.1.301: "workflow agents sometimes skipping their step, and the run still reporting success". In 2.1.323, after safeguards stop a workflow agent, Claude is told to "retry with a narrower prompt or tell you, instead of doing the work itself". — [Changelog](https://raw.githubusercontent.com/anthropics/claude-code/main/CHANGELOG.md)
- Verified. Changing the plan: "To iterate on a workflow, edit that file with Write/Edit and re-invoke Workflow with `{scriptPath}`", combined with `resumeFromRunId` to reuse the unchanged prefix. — [Authoring skill, local 2.1.341]. The authoring reference advises you to "read each result before deciding the next phase", one workflow per phase — [Authoring skill, local 2.1.341]
- Verified. Stopping one agent from `/workflows` with `x` "counts as failing". On relaunch, it and every later agent rerun. — [Docs](https://code.claude.com/docs/en/workflows)

### Inferences
- "The run reported success but an agent skipped its step" is a documented bug class (fixed in 2.1.301). Its existence argues for a deterministic, tool-checked exit condition, such as a `workflow next` that refuses to advance without artifacts, rather than trusting a run's return value.

### Gaps
- I found no built-in retry policy for agent outputs that are semantically wrong. Retry exists only for schema failures, stalls and API errors.

## 5. Published spec, docs and changelog

### Takeaway
There is an official docs page, an SDK type reference, a launch blog post and many changelog entries. There is no standalone, versioned specification of the script language.

### Cited Findings
- Verified. Docs page "Orchestrate subagents at scale with dynamic workflows" — https://code.claude.com/docs/en/workflows (also served as `.md`, and in de, fr, ja and other languages)
- Verified. SDK `Workflow` input and output types; the tool needs Agent SDK v0.3.149 or later — https://code.claude.com/docs/en/agent-sdk/typescript.md
- Verified via fetch summary. Blog, 2026-05-28: "Introducing dynamic workflows in Claude Code" — https://claude.com/blog/introducing-dynamic-workflows-in-claude-code
- Verified. Changelog milestones:
  - 2.1.154 introduced.
  - 2.1.160 keyword renamed to `ultracode`.
  - 2.1.202 size guideline and OTel `workflow.run_id`.
  - 2.1.248 `workflow-authoring` skill.
  - 2.1.269 concurrency variable.
  - 2.1.271 usage-limit pause.
  - 2.1.305 resume fix.
  - 2.1.333 stop one agent.
  - Latest entry 2.1.341, which matches the installed CLI.
  — https://raw.githubusercontent.com/anthropics/claude-code/main/CHANGELOG.md
- Verified. Docs version notes: ultracode needs v2.1.203 or later (the SDK page says "Requires Claude Code v2.1.203 or later" for the `ultracode` value); the `/workflow-authoring` skill needs v2.1.248 or later. — [Docs](https://code.claude.com/docs/en/workflows); [SDK](https://code.claude.com/docs/en/agent-sdk/typescript.md)

### Inferences
- The feature changes fast: a rough keyword filter finds about 145 workflow or ultracode changelog lines between 2.1.152 and 2.1.341 (after removing GitHub Actions noise; the count is approximate), and several change resume semantics. Anything we build on it should pin the minimum version and expect behaviour to change.

### Gaps
- A third-party article (levelup.gitconnected.com, "From One Agent to an Orchestra") was in the search results. I did not read it, and these notes do not rely on it.
