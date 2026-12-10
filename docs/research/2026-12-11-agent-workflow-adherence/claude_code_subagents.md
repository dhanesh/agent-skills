# Claude Code custom subagents (as of 2026-12-11, CLI 2.1.341)

Research notes. Read only. Marks:

- **[V-doc]** verified: I read the claim in the official docs page cited. For S1 and S2, the
  load-bearing quotes were re-checked against the raw page Markdown
  (`https://code.claude.com/docs/en/sub-agents.md`, `.../skills.md`, fetched 2026-12-11),
  and all quotes in quotation marks below match it. Some field details for S1/S2 came through a
  summarizing fetch and are less certain. They are marked [V-doc~].
- **[V-doc~]** read through a summarizing web fetch, not checked line by line.
- **[V-cl]** verified: I read the claim in the changelog (version given).
- **[V-bin]** comes only from text in the installed program
  (`~/.local/share/claude/versions/2.1.341`, printable strings). Not documented.
- **[V-skill]** verified in the bundled `workflow-authoring` skill text (loaded in this session from 2.1.341).
- **[U]** unverified: inference or third-party source.

Sources:

- S1 https://code.claude.com/docs/en/sub-agents
- S2 https://code.claude.com/docs/en/skills
- S3 https://code.claude.com/docs/en/plugins/components
- S4 Plugin manifest reference (fetched from https://code.claude.com/docs/en/plugins-reference, served as the "Plugin manifest reference" page)
- S5 https://code.claude.com/docs/en/workflows
- S6 https://raw.githubusercontent.com/anthropics/claude-code/main/CHANGELOG.md (top entry 2.1.341)
- S7 https://claude.com/blog/skills-explained (2026-03-05)
- S8 https://claude.com/blog/how-and-when-to-use-subagents-in-claude-code (2026-04-07)
- S9 bundled skill `workflow-authoring` (2.1.341)
- S10 https://code.claude.com/docs/en/agent-sdk/subagents.md (Agent SDK `AgentDefinition`)

I found no anthropic.com/engineering post that compares subagents and skills. The two
claude.com blog posts (S7, S8) are the nearest official guidance.

## 1. Definition format

A subagent is a Markdown file. The YAML frontmatter configures it. The body is its system
prompt. Only `name` and `description` are required. [V-doc S1]

Unknown fields are ignored with no error: "Claude Code ignores a field it doesn't
recognize without reporting an error." Field names are camelCase. [V-doc S1]

| Field | What it does | Source |
|---|---|---|
| `name` | Required. Unique id, at most 256 chars, no `:` (kept for plugin scoping). Identity comes from `name`, not the file name. | [V-doc S1] |
| `description` | Required. Tells Claude when to delegate. | [V-doc S1] |
| `tools` | Allowlist. Omitted = inherit all tools that subagents can have. `mcp__server__*` allowed. `Agent(a, b)` limits spawnable types, but only for an agent that runs as the main thread (`claude --agent`); in a subagent the list in parentheses is ignored. | [V-doc S1] |
| `disallowedTools` | Denylist. Applied first, then `tools` resolves against what is left. A specifier such as `Bash(git push *)` removes the whole tool. | [V-doc S1] |
| `model` | `sonnet`, `opus`, `haiku`, `fable`, full model id, or `inherit`. | [V-doc S1] |
| `effort` | `low` … `max`. | [V-doc S1]; fix in [V-cl 2.1.267] |
| `permissionMode` | `default`/`manual`, `acceptEdits`, `auto`, `dontAsk`, `bypassPermissions`, `plan`. The parent mode wins when the parent is in `bypassPermissions`, `acceptEdits`, auto or plan. Ignored for plugin agents. | [V-doc S1] |
| `skills` | Preloads skills: "The full content of each listed skill is injected into the subagent's context at startup, up to the first 32 distinct names." | [V-doc S1]; added [V-cl 2.0.43]; cap of 32 [V-cl 2.1.295] |
| `memory` | `user`, `project` or `local` persistent memory directory. | [V-doc S1]; added [V-cl 2.1.33] |
| `hooks` | Lifecycle hooks scoped to this subagent. Ignored for plugin agents. | [V-doc S1] |
| `mcpServers` | MCP servers added to the inherited ones. Ignored for plugin agents. | [V-doc S1] |
| `isolation` | Only value: `worktree` (temporary git worktree). | [V-doc S1, S3]; added [V-cl 2.1.50] |
| `maxTurns` | Turn cap. | [V-doc S1] |
| `autoCompactWindow` | Per-agent auto-compact window, at least 100000 tokens. | [V-doc S1]; [V-cl 2.1.296] |
| `background` | `true` keeps it in the background even when Claude asks to wait. | [V-doc S1] |
| `omitClaudeMd` | `true` starts without user, project and local CLAUDE.md. Managed policy files still load. | [V-doc S1]; [V-cl 2.1.271] |
| `initialPrompt` | First turn sent automatically when the agent runs as the main session agent. Ignored for plugin agents. | [V-doc S1] |
| `color` | One of 8 UI colours. | [V-doc S1] |
| `experimental.cacheTtl` | `5m` or `1h` prompt-cache TTL. | [V-doc S1]; [V-cl 2.1.248] |

The `--agents` JSON flag takes the same fields, plus `prompt` for the body. It ignores
`color` and `experimental`. [V-doc S1]

Locations, highest priority first: managed settings > `--agents` flag > `.claude/agents/`
> `~/.claude/agents/` > plugin `agents/`. On a name clash the higher one wins. Both
`.claude/agents/` and `~/.claude/agents/` are scanned recursively. [V-doc S1]

### Does a subagent see skills?

- **Yes, without `skills:`.** "This field controls which skills are preloaded, not which
  skills the subagent can access: without it, the subagent can still discover and invoke
  project, user, and plugin skills through the Skill tool during execution." [V-doc S1]
  A bug where subagents could not find skills through the Skill tool was fixed in
  [V-cl 2.1.133].
- **No auto-load of bodies.** A subagent does not get the skills the parent already
  invoked: "It doesn't see your conversation history, the skills you've already invoked,
  or the files Claude has already read." Only the skills named in `skills:` arrive in full
  at startup. [V-doc S1]
- To stop a subagent from using skills, leave `Skill` out of `tools` or put it in
  `disallowedTools`. [V-doc S1]
- A skill with `disable-model-invocation: true` cannot be preloaded. A missing skill is
  skipped with a debug-log warning. [V-doc S1, S2]
- [U, observed] This report was written by a subagent. Its context held the full skill
  listing (names and descriptions), so discovery seems to use the same listing as the main
  agent.

## 2. How the main agent picks a subagent; nesting

- Automatic delegation uses "the task description in your request, the `description`
  field in subagent configurations, and current context". "use proactively" in a
  description encourages delegation. [V-doc S1]
- Explicit choice: natural language ("Use the test-runner subagent …"), `@"name (agent)"`
  mention, or a whole session with `claude --agent <name>` or the `agent` setting.
  [V-doc S1]
- Under the hood, the Agent tool takes `subagent_type`. With no value it uses
  `general-purpose`. [V-bin] (the tool description text "If omitted, the general-purpose
  agent is used", and the error "subagent_type is required: the general-purpose agent is
  not available in this session"). The tool schema shown to this subagent agrees.
- Startup warning when the combined custom descriptions exceed 15,000 tokens. [V-doc S1]
- **Nesting: yes.** "By default, a subagent can spawn subagents of its own, up to three
  layers below the main conversation." `CLAUDE_CODE_MAX_SUBAGENT_SPAWN_DEPTH=1` turns it
  off. At the limit the `Agent` tool is withheld. [V-doc S1] History: nesting turned off by
  default in [V-cl 2.1.217], then depth 3 by default in [V-cl 2.1.219]. A fork cannot fork
  again. [V-doc S1]
- Block one type: `permissions.deny: ["Agent(name)"]`. Block all: deny `Agent`. [V-doc S1]
- Forks (`subagent_type: "fork"`) inherit the full conversation and prompt cache. They are
  on by default since [V-cl 2.1.232], and in all sessions since v2.1.302 [V-doc S1].

## 3. Skills, plugins and agents together

- **A plugin can ship agents and skills together.** The standard layout has `skills/`,
  `agents/`, `commands/`, `hooks/hooks.json`, `.mcp.json`, `workflows/`, `bin/`, and more.
  [V-doc S4] Plugin agents are named `<plugin>:<name>`. Subfolders add segments
  (`agents/review/security.md` → `my-plugin:review:security`). [V-doc S1, S3]
- Plugin agents support `name`, `description`, `model`, `effort`, `maxTurns`,
  `autoCompactWindow`, `tools`, `disallowedTools`, `skills`, `memory`, `background`,
  `omitClaudeMd`, `isolation`, `color`, `experimental.cacheTtl`. They ignore
  `permissionMode`, `hooks`, `mcpServers`, `initialPrompt` "for security reasons". [V-doc S1, S3]
- **A skill can name an agent to run it with.** SKILL.md frontmatter has `context: fork` and
  `agent: <type>`: "Claude Code starts a new subagent of the type set in the `agent` field
  and gives it the skill content as its prompt." `agent` accepts built-ins
  (`Explore`, `Plan`, `general-purpose`) "or any custom subagent from `.claude/agents/`".
  Default `general-purpose`. [V-doc S2]; added [V-cl 2.1.0]. The run is in the background
  by default (`background: false` waits). With `context: fork` the skill's `model` and
  `effort` apply to the subagent. [V-doc S2]
  - The system prompt comes from the agent type. The task is the SKILL.md body. The
    subagent does not see the conversation. [V-doc S2]
  - `context: fork` is for skills that give a task. A guideline-only skill "returns without
    meaningful output". [V-doc S2]
- **No documented way for a plain SKILL.md to define an agent inline.** Not found in S2
  (absence claim, so not verified). `agent` only refers to an existing type [V-doc S2]. One documented route: add `.claude-plugin/plugin.json` to a personal
  or project skill folder, and Claude Code loads it as plugin `<name>@skills-dir` "with its
  own agents, hooks, and MCP servers". [V-doc S2]
- The docs name only built-ins and `.claude/agents/` for `agent:` [V-doc S2]. That user
  agents and plugin agents also resolve is [U]/[V-bin]. Within a plugin, a skill's `agent:` seems
  to resolve to that plugin's own agent. [V-bin] error
  strings: "forked skill refused: its own agent type is not listed", "did not run: a
  different plugin holds its agent type", "ask the plugin's author to check that the agent
  loads and that the skill's 'agent:' line names it, including case and subfolder".
  Not documented as such.
- A skill without `context: fork` can only *ask* in prose ("dispatch this with agent X").
  The harness does not enforce that request. [U: no doc mechanism found other than
  `context: fork` + `agent`.]
- **Workflow scripts:** `agent(prompt, {agentType: 'code-reviewer', …})` "uses a custom
  subagent type … instead of the default workflow subagent — resolved from the same
  registry as the Agent tool; composes with schema (the custom agent's system prompt gets a
  StructuredOutput instruction appended)." [V-skill S9] Other options: `label`, `phase`,
  `schema`, `model`, `effort`, `isolation: 'worktree'`. [V-skill S9] The runtime also
  accepts `disallowedTools` and `bashCommandClamp` [V-bin]. The unknown-type error is
  "agent({agentType}): agent type '…' … not found. Available agents: …". This message is
  stitched together from two adjacent binary fragments, so the exact wording is uncertain [V-bin]. The public workflows page does not name
  `agentType`. It says prompt-cache sharing depends on the same "agent type", among other
  things. [V-doc S5] Workflows can ship in a plugin's `workflows/`. [V-doc S4, S5]
- Workflow agents get the same CLAUDE.md files, except built-in types that leave them out
  (Explore, Plan). [V-skill S9]

## 4. What a subagent receives; limits

A non-fork subagent starts with [V-doc S1]:

- **System prompt:** its own Markdown body plus environment details. It does **not** get
  the Claude Code system prompt: "a custom subagent's system prompt replaces the default
  Claude Code system prompt entirely, the same way `--system-prompt` does. `CLAUDE.md` files
  and project memory still load through the normal message flow". [V-doc S1, verbatim]
- **Task message:** the delegation prompt the parent writes. It does not get the parent
  conversation. A fork is the exception.
- **CLAUDE.md:** the full hierarchy, except built-in Explore, Plan and `web-fetch`, and
  except when `omitClaudeMd: true` is set.
- **Git status snapshot:** not for Explore or Plan.
- **Preloaded skills:** only those in `skills:`.
- **Memory:** the `MEMORY.md` excerpt, if `memory:` is set.
- **Sibling roster:** only if it has `SendMessage`.
- Not carried over: output style, auto memory.

Limits enforced by the harness, not the prompt:

- `tools` and `disallowedTools` filter the tool set given to the model. [V-doc S1]
- First filter, every non-fork subagent: "The first filter removes these tools, even when
  listed in the `tools` field": `Agent` (at the depth limit), `AskUserQuestion`,
  `EndConversation`, `EnterPlanMode`, `ExitPlanMode` (unless `permissionMode` is `plan`),
  `propose_skills`, `ScheduleWakeup`, `WaitForMcpServers`, `Workflow`. **So a non-fork
  subagent cannot start a Workflow and cannot ask the user questions.** [V-doc S1, verbatim]
- Forks are the exception: "Forks skip both filters and receive their parent conversation's
  exact tool pool". [V-doc S1, verbatim]
- Second filter, background subagents (the default for interactive spawns since 2.1.232).
  "A background subagent keeps every MCP tool", plus `Read`, `Grep`, `Glob`, `LSP`, `Bash`,
  `PowerShell`, `Edit`, `Write`, `NotebookEdit`, `WebFetch`, `WebSearch`, `TodoWrite`,
  `Skill`, `ToolSearch`, `EnterWorktree`, `ExitWorktree`, `Monitor`, `TaskStop`,
  `SendMessage`, `Artifact`, `ListPlugins`, `ListSkills`, `SearchPlugins`, `SearchSkills`,
  `REPL`, and `SubagentHandback` when it reports through that tool. "Don't rely on other
  built-in tools in a background subagent: Claude Code removes most of them". So file and
  shell tools stay. What a background agent loses is the rest, such as the Task/Cron tools,
  which only teammates keep. [V-doc S1, verbatim]
- Permission rules (`permissions.deny`, `Agent(name)` deny) and the permission mode apply.
  [V-doc S1] `PreToolUse` hooks in `hooks:` give finer control. The docs example calls the
  system-prompt instruction the soft layer and the hook the "backstop". [V-doc S1]
- Prompt-only (not enforced): anything stated only in the body, such as "read only" when
  `Bash` or `Write` is still in `tools`. [V-doc S1 example + U]
- Skill `allowed-tools` only pre-approves tools. It does not restrict: "Claude can still
  call tools that aren't listed". Skill `disallowed-tools` removes tools while the skill is
  active. [V-doc S2]

## 4b. Agent SDK (`AgentDefinition`) [V-doc S10, raw Markdown]

- Agents are defined in code with the `agents` option of `query()`. The fields are `description`,
  `prompt`, `tools`, `disallowedTools`, `model`, `skills` (preload, first 32, "Unlisted skills
  remain invocable through the Skill tool"), `memory`, `mcpServers`, `maxTurns`,
  `autoCompactWindow`, `omitClaudeMd`, and others.
- "Programmatically defined agents take precedence over filesystem-based agents with the
  same name."
- Its context table says that a subagent gets its own prompt plus the Agent tool's prompt, and
  project CLAUDE.md through `settingSources`. It does not get the parent's conversation history
  or tool results.

## 5. Anthropic guidance

- Docs [V-doc S1]: use the main conversation for back-and-forth, shared context across
  phases, quick changes, and when latency matters. Use subagents for verbose output,
  enforced tool restrictions, and self-contained work that returns a summary. Use skills
  for "reusable prompts or workflows that should run in the main conversation's context
  rather than an isolated one".
- Workflows page table [V-doc S5]: a subagent is "a worker Claude spawns". A skill is
  "instructions Claude follows". In both, Claude decides what runs next, turn by turn. In
  a workflow, the script decides.
- Blog S7 (2026-03-05) [V-doc]: Skills are for "capabilities that any Claude instance can
  load and use". Subagents are "complete, self-contained agents designed for specific
  purposes". "subagents can access and use Skills just like the main agent."
- Blog S8 (2026-04-07) [V-doc]: use subagents when reading dozens of files, for independent
  sub-tasks, and for review "without conversation history influencing the analysis". Rule
  of thumb: 10+ files or 3+ independent pieces of work. Avoid subagents for small or
  sequential tasks and for parallel edits to the same file.
- Agent memory [V-doc S1]: `user` → `~/.claude/agent-memory/<name>/`; `project` →
  `.claude/agent-memory/<name>/` (committed; "the recommended default scope"); `local` →
  `.claude/agent-memory-local/<name>/`. When memory is on, the system prompt gets
  read/write instructions plus the first 200 lines or 25KB of `MEMORY.md`, and
  Read/Write/Edit are added to the tools. It has no effect if auto memory is off.
  The same paths appear in the binary's schema text [V-bin].

## Notes for this repo (inference, [U])

- A skill here can pin its executor only through `context: fork` + `agent:`. That agent
  must exist in `.claude/agents/`, `~/.claude/agents/`, or the same plugin. The
  `npx skills` install of a bare skill folder does not install agents. Shipping both needs
  a plugin, or a skills-dir plugin (`.claude-plugin/plugin.json` in the skill folder).
- A skill that needs a sub-step to start a Workflow or to ask the user cannot hand that
  step to a subagent: both tools are always removed from subagents.
- `omitClaudeMd` gave 0 hits in the binary strings. The docs and the 2.1.271 changelog
  entry confirm it, so the string is probably stored in a form that `strings` misses.
