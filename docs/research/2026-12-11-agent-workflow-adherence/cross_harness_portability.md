# Cross-harness portability of a checked workflow file

Scope: how portable this design is across coding-agent harnesses in December 2026:

- Agent Skills (SKILL.md folders), installed with `npx skills add ... -a claude-code -a codex -a gemini-cli -a github-copilot -a hermes-agent -a kiro-cli -a zed`.
- A stdlib Python tool, `workflow.py`. It keeps `.skill-contract/workflow.json` and prints `NEXT: <step> <skill> <command>`, `STOP:` or `DONE`. Each skill tells the agent to run `workflow next` after each step.
- Some steps send work to a fresh subagent (executor, reviewer, verifier) that must be independent of the writer.
- Optional: Claude Code custom agents (`.claude/agents/*.md`) and Claude Code Workflow scripts.

Research done on 2026-12-11. Read only. Nothing in the repo was changed except this file.

## Evidence labels

WebFetch returns a small model's summary of a page, not the page text. So every "page" claim below is "via fetch summary". The labels:

- **[V-page]**: an official docs page was fetched, and the summary states the claim.
- **[V-snippet]**: only search-result snippets support the claim. The page was not opened.
- **[Secondary]**: a third-party source. This includes the superpowers plugin files and news sites.
- **[Local]**: seen on this machine or in this repo.
- **[Unverified]**: I found no source. This is my inference or an open question.
- **(truncated)**: the fetched page was cut off. Make no "does not support" claim from it.

## Takeaway

The portable core is real. Every harness researched loads SKILL.md with `name` and `description` frontmatter, matches skills by description, and can run a shell command. So "skill says: run `python3 .../workflow.py next`, then do what it prints" works everywhere. What changes per harness is the approval prompt in front of that command.

The task framed custom agents and hooks as Claude-Code-only. The evidence says otherwise. There are three tiers:

1. **Portable everywhere:** the JSON state file, the CLI and SKILL.md skills.
2. **Present almost everywhere, but in a different format per harness:** custom-agent files, subagent spawning, and hooks that can stop the agent from stopping. Codex, Antigravity, Gemini CLI, Copilot, Kiro, Cursor (now Grok Build) and OpenCode all have agent-definition files. Most have a stop-style hook that can force another turn. These need one adapter per harness, or a degrade path.
3. **Claude-Code-only:** Workflow scripts (`.claude/workflows/*.js`, the `Workflow` tool, `ultracode`). In the pages I read, I found no other script-driven fan-out engine with a resumable journal. The nearest match is Kiro specs: "Run tasks individually or all at once", with a dependency graph from `tasks.md` run in parallel waves (IDE, CLI, Web). Kiro's background subagent "workflows" and the Antigravity Agent Manager are also near. I did not research any of these in depth.

Independence of a reviewer is the least portable property. The docs say outright that a subagent starts without the parent's history in Claude Code, Antigravity (App section of the page), Hermes, Cursor/Grok Build and OpenCode. Gemini CLI, Copilot, Kiro and Zed say only "own" or "separate" context window, which does not settle it. In Codex, the default spawn copies the parent's whole transcript unless the call passes `fork_turns: "none"`. Per-agent tool limits exist in some harnesses and not in others (Codex, Zed, Hermes have none per agent).

## Support matrix

Legend: Y = yes, P = partial or with conditions, N = no or not found, ? = not researched or unclear. The label in brackets is the weakest label behind the cell.

| Harness | 1. Skills load + auto-trigger | 2. Shell / blocks `.skill-contract` or Python? | 3a. Fresh subagent | 3b. Agent-definition files + per-agent tool limits | 4. Stop-style hook can force continuation | 5. Instruction files |
|---|---|---|---|---|---|---|
| Claude Code | Y `.claude/skills`, `~/.claude/skills`; auto by description [V-page, truncated] | Y Bash tool, permission modes [Local] | Y fresh by default [V-page] | Y `.claude/agents/*.md`, `tools`/`disallowedTools`/`permissionMode` [V-page] | Y Stop `decision:"block"` [V-page] | CLAUDE.md; AGENTS.md only when no CLAUDE.md [V-page] |
| Codex CLI | Y `.agents/skills` (cwd up to repo root), `~/.agents/skills`; implicit by description [V-page] | Y; `workspace-write` allows workspace writes, `.git` read-only [V-snippet] | P default fork copies the transcript; pass `fork_turns:"none"` [V-snippet, Secondary] | P `.codex/agents/*.toml`; no `tools` field, no per-agent sandbox [V-page] | Y Stop `decision:"block"` creates a continuation prompt [V-page] | AGENTS.md (override, then base, per dir; 32 KiB) [V-snippet] |
| Antigravity (`agy` CLI, App, IDE) | Y `.agents/skills`; global `~/.gemini/config/skills` (CLI also `~/.gemini/skills`); auto [V-page] | Y; sandbox on by default, workspace mounted read-write, no network [V-page] | Y clean slate (App section of the page) [V-page] | Y `.agents/agents/<name>.md`, `tools` list, `commandExecutionPolicy` [V-page] | Y Stop `decision:"continue"`, guard `continuationActive` [V-page] | AGENTS.md, GEMINI.md, `.agents/rules/*.md`, merged [V-page] |
| Gemini CLI (sunset for consumer tiers) | Y `.gemini/skills` or `.agents/skills`; auto + consent prompt [V-page] | Y; container sandbox opt-in [V-page] | P own context loop; history copy not stated [V-page] | Y `.gemini/agents/*.md`, `tools` list [V-page] | P AfterAgent "Retry / Halt" [V-page] | GEMINI.md; AGENTS.md via `context.fileName` [V-page] |
| GitHub Copilot CLI | Y `.github/skills`, `.claude/skills`, `.agents/skills`, `~/.copilot/skills`, `~/.agents/skills`; auto by description [V-page] | Y; prompts unless `--allow-all-tools` [V-snippet] | P separate context window; history copy not stated [V-page] | Y `.github/agents/*.agent.md`, `~/.copilot/agents`; `tools` [V-page for fields, V-snippet for paths] | Y `agentStop` block, max 8 in a row [V-page] | AGENTS.md, CLAUDE.md, GEMINI.md, copilot-instructions [V-page] |
| Copilot cloud agent | Y same project dirs; personal via dotfiles `.copilot/skills` [V-page] | P runs in a cloud environment; details not researched [Unverified] | P separate context; history copy not stated [V-page] | Y same profiles [V-page] | P subset of hook events; "ask" becomes deny [V-page] | ? not researched for cloud |
| Kiro (IDE + CLI V3) | Y `.kiro/skills`, `~/.kiro/skills`; CLI 3.7.1+ also `.agents/skills`; auto [V-page] | Y; ? approval details not researched | Y isolated conversation context [V-page] | Y `.kiro/agents/*.md` or JSON; `tools` + `permissions` [V-page] | ? current types page shows Agent Stop as not blocking; a 2.x note says Stop can block; agent actions inject a prompt [V-page summary vs V-snippet] | AGENTS.md always included; `.kiro/steering/` [V-page] |
| Zed agent | Y `.agents/skills` (trusted worktree), `~/.agents/skills`; auto; prompts first use [V-page] | Y `terminal` tool; tool permissions; optional OS sandbox [V-page] | P `spawn_agent`, own context window; history copy not stated [V-page] | N no agent files; subagent has the parent's tools; profiles per thread [V-page] | N no hooks found (open feature request) [V-snippet] | One file, first match: `.rules` ... `AGENTS.md`, `CLAUDE.md`, `GEMINI.md` [V-page] |
| Hermes Agent | Y `~/.hermes/skills`, external dirs, project `.hermes/skills`/`.agents/skills` after `hermes skills trust`; index in prompt [V-page] | Y `terminal`; `smart` approvals by default [V-page] | Y "completely fresh conversation" [V-page] | N no agent files; no per-child toolsets (profile_routes needs a plugin) [V-page] | P `pre_verify` continue, max 3, only after code edits [V-page, truncated] | One file, first match: `.hermes.md`, AGENTS.md, CLAUDE.md, `.cursorrules` [V-page] |
| Cursor (now Grok Build) | Y `.agents/skills`, `.cursor/skills`, also `.claude/skills`, `.codex/skills`; auto [V-page] | Y; ? approval not researched | Y clean context [V-page] | P `.cursor/agents`, `.claude/agents`; `readonly`, `model`; no `tools` field seen [V-page] | Y stop `followup_message`, max 5 by default [V-page] | AGENTS.md, `.cursor/rules/*.mdc` [V-page] |
| OpenCode | Y `.opencode/skills`, `.claude/skills`, `.agents/skills`; `skill` tool by description [V-page] | Y; permission rules allow/ask/deny [V-page] | Y fresh child session, always background [V-page] | Y `.opencode/agents/*.md`, `mode: subagent`, `permissions` [V-page] | ? hooks not researched | ? not researched |

## Cited Findings

### Claude Code

- [V-page, truncated] Skill locations: enterprise, `~/.claude/skills`, `.claude/skills`, nested `.claude/skills`, `--add-dir`, plugins. `.agents/skills` is not in the table. Claude decides from `description`; `disable-model-invocation: true` stops auto use. — https://code.claude.com/docs/en/skills
- [V-page] Subagents in `.claude/agents/` and `~/.claude/agents/`. Fields: `tools`, `disallowedTools`, `model`, `permissionMode`, `hooks`, `skills`. "Each subagent starts with a fresh, isolated context window." Nesting up to three layers. — https://code.claude.com/docs/en/sub-agents
- [V-page, truncated] Stop and SubagentStop accept `decision: "block"` with a `reason`, which "Prevents Claude from stopping". SessionStart and UserPromptSubmit can return `additionalContext`. — https://code.claude.com/docs/en/hooks
- [V-page] Claude Code reads AGENTS.md only when there is no CLAUDE.md in the working directory or above (v2.1.277 and later). It does not read "anything under a `.agents/` directory". — https://code.claude.com/docs/en/memory
- [Local] Workflow scripts, opt-in rules and limits are in the sibling note `claude_code_workflows.md`. The model may call `Workflow` only after explicit user opt-in, or from a skill the user invoked that says to call it.
- [Local] Shell runs through the Bash tool under permission modes and allow rules. I did not fetch a page for this.

### OpenAI Codex CLI

- [V-page] Skills: `.agents/skills` from cwd up to the repo root, `$HOME/.agents/skills`, `/etc/codex/skills`, bundled. Explicit with `/skills` or `$`. Implicit when "your task matches the skill `description`". `allow_implicit_invocation: false` in `agents/openai.yaml` turns implicit use off. — https://learn.chatgpt.com/docs/build-skills (redirect from developers.openai.com/codex/skills)
- [V-page] Custom agents are TOML files in `~/.codex/agents/` or `.codex/agents/`. Required: `name`, `description`, `developer_instructions`. No `tools` field. "Subagents inherit your current sandbox policy." `sandbox_mode` in an agent file does not override the parent. The page does not say whether a subagent starts fresh. — https://learn.chatgpt.com/docs/agent-configuration/subagents
- [V-snippet] With MultiAgentV2, omitting `fork_turns` makes the child inherit the parent's full history; pass `fork_turns: "none"` for a fresh child. Multi-agent is experimental behind the `multi_agent` flag. — https://github.com/openai/codex/issues/20077 ; https://developers.openai.com/codex/multi-agent
- [Secondary] Superpowers says the same: use `spawn_agent {fork_turns: "none"}`; the default `"all"` copies the transcript. — `~/.claude/plugins/cache/claude-plugins-official/superpowers/7.0.2/skills/using-superpowers/references/codex-tools.md`
- [V-page] Hooks are on by default. Events include SessionStart, UserPromptSubmit, PreToolUse, PostToolUse, SubagentStop, Stop. Stop with `decision: "block"` "tells Codex to continue and automatically creates a new continuation prompt". SessionStart stdout is added as developer context. Non-managed hooks must be reviewed and trusted first. Locations: `$CODEX_HOME/hooks.json`, trusted project `.codex/hooks.json`. — https://learn.chatgpt.com/docs/hooks
- [V-snippet] `workspace-write` limits writes to the workspace. `.git` is read-only even inside it. [Secondary] A Mintlify mirror says `.codex` is also read-only inside writable roots. If true, an adapter that writes `.codex/hooks.json` or `.codex/agents/` from inside a sandboxed session fails. Network is off by default. The Auto preset runs commands in the working directory without a prompt. — https://developers.openai.com/codex/agent-approvals-security ; https://developers.openai.com/codex/concepts/sandboxing
- [V-snippet] AGENTS.md: per directory, `AGENTS.override.md` then `AGENTS.md` then fallbacks; one file per directory; stops at `project_doc_max_bytes` (32 KiB). Global `~/.codex/AGENTS.override.md`. — https://developers.openai.com/codex/guides/agents-md

### Google Antigravity (`agy` CLI, App, IDE)

- [V-page] Skills: workspace `.agents/skills/<folder>/`. Global `~/.gemini/config/skills/` (legacy `~/.gemini/antigravity/skills/` in the IDE). The CLI also reads `~/.gemini/antigravity-cli/skills/` and `~/.gemini/skills/`, which the App does not. "You don't need to explicitly tell the agent to use a skill". Each skill is also a slash command. — https://antigravity.google/docs/skills
- [V-page] Custom subagents: `.agents/agents/<name>.md` or `.agents/agents/<name>/agent.md`; global `~/.gemini/config/agents/`. Fields: `name`, `description`, `tools` (default empty list), `model` (`inherit`, `flash`, `pro`), `subagent`, `mainAgent`, `commandExecutionPolicy` (default `sandbox`). Invoked with `invoke_subagent`. A subagent "does not inherit the parent's existing conversation history". Subagents run asynchronously. — https://antigravity.google/docs/cli/subagents
- [V-page] Hooks: `.agents/hooks.json` and `~/.gemini/config/hooks.json`. Events: SessionStart, PreToolUse, PostToolUse, PreInvocation, PostInvocation, Stop. Stop with `"decision": "continue"` re-enters the loop, and `reason` is injected as a system message. Check `continuationActive` to avoid loops. SessionStart can return `injectSteps`. — https://antigravity.google/docs/hooks.md
- [V-snippet] One forum report says Stop and PostToolUse hooks never fired on Antigravity IDE 1.107.0 on Windows. — https://discuss.ai.google.dev/t/stop-and-posttooluse-hooks-in-agents-hooks-json-never-fire-antigravity-ide-1-107-0-windows/178288
- [V-page] Rules: AGENTS.md or GEMINI.md, `.agents/AGENTS.md`, `.agents/rules/*.md` from the workspace up to the repo root; global `~/.gemini/AGENTS.md`, `~/.gemini/config/...`. All found rules are combined. — https://antigravity.google/docs/rules.md
- [V-page] Terminal sandbox: "Your project folders are mounted read-write." No network by default. Under the default Request Review policy, a command inside the sandbox runs with no prompt. If there is no sandbox on the host, every command asks. — https://antigravity.google/docs/sandbox.md
- [V-page] Plugins bundle skills, subagents, rules, MCP servers and hooks. `agy agents` lists agents, and `agy --agent <name>` starts a session with one. — https://www.antigravity.google/docs/cli/plugins
- [Secondary] Superpowers maps "dispatch a subagent" to `invoke_subagent` with built-in types `self` or `research`, and says Antigravity has no todo tool. — `.../references/antigravity-tools.md`

### Gemini CLI

- [V-snippet + V-page] Google announced on 2026-05-19 that Gemini CLI moves to Antigravity CLI. From 2026-06-18, Gemini CLI stopped serving Google AI Pro and Ultra users and free Code Assist users. It stays available with paid Gemini API keys and enterprise licences. Antigravity CLI keeps Agent Skills, hooks and subagents; "there won't be 1:1 feature parity". — https://developers.googleblog.com/an-important-update-transitioning-gemini-cli-to-antigravity-cli/ ; https://9to5google.com/2026-06-17/gemini-cli-code-assist-shutting-down/
- [V-page] Skills: `~/.gemini/skills/` or `~/.agents/skills/`; `.gemini/skills/` or `.agents/skills/`. Auto activation through `activate_skill`, with a consent prompt. — https://geminicli.com/docs/cli/skills/
- [V-page] Subagents: `.gemini/agents/*.md` and `~/.gemini/agents/*.md`, with `tools`, `model`, `max_turns`, `timeout_mins`. "Independent context window". On by default. — https://geminicli.com/docs/core/subagents/
- [V-page] Hooks: 11 events. AfterAgent can "force retry or halt". SessionStart can inject context. — https://geminicli.com/docs/hooks/
- [V-page] GEMINI.md is loaded hierarchically. `context.fileName` can list `AGENTS.md`. — https://geminicli.com/docs/cli/gemini-md/

### GitHub Copilot (CLI and cloud agent)

- [V-page] Skills on the Copilot app, CLI, cloud agent, code review, and agent mode in VS Code, Visual Studio and JetBrains. Project: `.github/skills`, `.claude/skills`, `.agents/skills`. Personal: `~/.copilot/skills`, `~/.agents/skills`. Cloud sessions: `.copilot/skills` in a dotfiles repo. — https://docs.github.com/en/copilot/concepts/agents/about-agent-skills
- [V-page] CLI: "Copilot will decide when to use your skills based on your prompt and the skill's description." Explicit `/skill-name`. — https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/create-skills
- [V-page] Custom agent fields: `description` (required), `tools` (`[]` disables all), `model`, `target`, `disable-model-invocation`, `user-invocable`, `mcp-servers`. A subagent runs in a separate context window. — https://docs.github.com/en/copilot/reference/custom-agents-configuration ; https://docs.github.com/en/copilot/concepts/agents/coding-agent/about-custom-agents
- [V-snippet] Paths: `.github/agents/`, `~/.copilot/agents/`. The `task` tool runs subagents. "Subagents do not follow your repository's custom instructions by default." Subagents get the parent's tools and permissions. `--allow-all-tools` is needed for programmatic use. — https://docs.github.com/en/copilot/concepts/agents/copilot-cli/about-custom-agents ; https://docs.github.com/en/copilot/reference/copilot-cli-reference/cli-command-reference
- [V-page] Hooks: 14 events in the CLI, a subset in the cloud. `agentStop` "can block and force continuation"; "After 8 consecutive `block` continuations, the CLI overrides the hook". In the cloud agent, "ask" from preToolUse counts as deny. Locations `.github/hooks/*.json`, `~/.copilot/hooks/*.json` [V-snippet]. — https://docs.github.com/en/copilot/reference/hooks-reference
- [V-page] Instructions: `.github/copilot-instructions.md`, `.github/instructions/**/*.instructions.md`, AGENTS.md, CLAUDE.md (also `.claude/CLAUDE.md`), GEMINI.md, and user-level files. — https://docs.github.com/en/copilot/how-tos/copilot-cli/customize-copilot/add-custom-instructions

### Kiro (IDE and CLI V3)

- [V-page] Skills: `.kiro/skills/` (IDE, CLI, Web, Mobile), `~/.kiro/skills/` (IDE, CLI). CLI 3.7.1+ also reads `.agents/skills/` and `~/.agents/skills/`. "Kiro automatically activates skills when your request matches a skill's description." — https://kiro.dev/docs/skills/
- [V-page] Custom agents: `.kiro/agents/` and `~/.kiro/agents/`, JSON or Markdown. `tools` selects tools; `permissions.rules` limits what they do; `resources` can include `skill://`; inline `hooks` are CLI V3 only. — https://kiro.dev/docs/custom-agents/configuration-reference/
- [V-page] Subagents run "with isolated conversation context". Steering, MCP and permissions are shared; history, spec state and hook triggers are isolated. Any custom agent can be a subagent; the orchestrator needs `subagent` in `tools`. In the IDE with workflows enabled, delegation runs as a background workflow. "Task graphs are planned upfront and cannot be modified during execution." — https://kiro.dev/docs/custom-agents/subagents/
- [V-page] Hooks: `.kiro/hooks/*.json` (CLI V3 also `~/.kiro/hooks/`). Actions: run a shell command, or inject an agent prompt. Triggers include Prompt Submit, Agent Stop, Pre/Post Tool Use, File Save, Pre/Post Task Execution. The fetch summary's table shows Agent Stop as not able to block (this is the summary's table, not a page quote). Subagent Stop (CLI V3) "block asks the subagent to keep working". — https://kiro.dev/docs/hooks/ ; https://kiro.dev/docs/hooks/types/
- [V-snippet] Conflict: a CLI 2.x-era note says Stop command hooks can return `{"decision": "block"}` to continue. — https://kiro.dev/docs/cli/2x-reference/
- [V-page] Specs: each spec makes `requirements.md` (or `bugfix.md`), `design.md` and `tasks.md`. "Run tasks individually or all at once." Run-all builds a dependency graph from `tasks.md` and runs independent tasks in parallel waves. IDE, CLI and Web. The page does not say whether task runs can be scripted. — https://kiro.dev/docs/specs/
- [V-page] "Kiro supports providing steering directives via the AGENTS.md standard." AGENTS.md is always included. Steering files in `.kiro/steering/` have inclusion modes. — https://kiro.dev/docs/steering/

### Zed

- [V-page] Skills: `~/.agents/skills/` and `<worktree>/.agents/skills/` (trusted worktrees only). Only `name` and `description` are supported so far. Auto by default; user-installed skills ask for permission before use. — https://zed.dev/docs/ai/skills
- [V-page] Tools include `terminal` ("creating a new shell process for each invocation", optional OS sandbox) and `spawn_agent` ("Spawns a subagent with its own context window"). A subagent "has access to the same tools as the parent agent". — https://zed.dev/docs/ai/tools
- [V-page] Instructions: one project file, first match wins: `.rules`, `.cursorrules`, `.windsurfrules`, `.clinerules`, `.github/copilot-instructions.md`, `AGENT.md`, `AGENTS.md`, `CLAUDE.md`, `GEMINI.md`. Personal `~/.config/zed/AGENTS.md`. External agents read their own files. — https://zed.dev/docs/ai/instructions
- [V-snippet] No native hooks found. An open discussion asks for lifecycle hooks. — https://github.com/zed-industries/zed/discussions/57943

### Hermes Agent (Nous Research)

- [V-page] Skills: `~/.hermes/skills/` (primary), `skills.external_dirs` (such as `~/.agents/skills`), project `.hermes/skills/` and `.agents/skills/` after `hermes skills trust`. "compatible with the agentskills.io open standard". Slash commands, an index in the system prompt, and `skill_view`. — https://hermesagent.com/docs/user-guide/features/skills (redirect from hermes-agent.nousresearch.com)
- [V-page] `delegate_task`: "Subagents start with a completely fresh conversation." Project context files are embedded in each child. "`delegate_task` does not accept a model-facing `toolsets` parameter"; children inherit the parent's toolsets. Up to 10 concurrent children; flat by default. No subagent definition files; `profile_routes` needs a plugin. — https://hermesagent.com/docs/user-guide/features/delegation
- [Secondary] Conflict: superpowers maps dispatch to `delegate_task(goal=..., context=..., toolsets=[...], role="leaf")`. The official page says there is no `toolsets` parameter. — `.../references/hermes-tools.md`
- [V-page, truncated] Hooks: shell hooks in `config.yaml`, gateway hooks, plugin hooks. `pre_llm_call` can add context. `pre_verify` "fires once per turn when the agent edited code" and can return `continue`, capped by `agent.max_verify_nudges` (default 3). — https://hermesagent.com/docs/user-guide/features/hooks
- [V-page] Context files, one type per session, first match wins: `.hermes.md`/`HERMES.md`, `AGENTS.override.md`, `AGENTS.md`, `CLAUDE.md`, `.cursorrules`. `SOUL.md` is separate. — https://hermesagent.com/docs/user-guide/features/context-files
- [V-page] Approvals default to `smart`: low-risk commands such as `python -c ...` are auto-approved, dangerous ones denied, unsure ones prompt. Docker backends skip the checks. — https://hermesagent.com/docs/user-guide/security

### Cursor (now Grok Build)

- [Local] `cursor.com/docs/context/skills` and `/subagents` return 308 redirects to `docs.grok.com/build/agents-window/...`. Those pages name the product "Grok Build".
- [Secondary] News coverage says SpaceX bought Cursor and renamed it Grok Build. One search pointed at `docs.x.ai/build/overview` as the docs home, not `docs.grok.com`. Treat the product identity and docs host as unsettled. — https://thenewstack.io/spacex-cursor-grok-build/ ; https://fourweekmba.com/ai-cursor-is-now-grok-build-3-months-after-spacexs-60b-deal/
- [V-page] Skills (Agents Window): `.agents/skills/`, `.cursor/skills/`, user `~/.agents/skills/`, `~/.cursor/skills/`, plus `.claude/skills/`, `.codex/skills/`. "`~/.agents/skills/` is the only directory both surfaces read." Auto by default. — https://docs.grok.com/build/agents-window/skills
- [V-page] Subagents: `.cursor/agents/`, `.claude/agents/`, `.grok/agents/` (and user dirs). Fields `name`, `description`, `model`, `readonly`, `is_background`. "Each subagent has its own context window" and starts clean. — https://docs.grok.com/build/agents-window/subagents
- [V-page] Hooks in `.cursor/hooks.json`: `beforeShellExecution`, `afterFileEdit`, `stop`, `subagentStop`, `sessionStart` (fire-and-forget). `stop` can return `followup_message`, sent as the next user message; default limit 5 (`loop_limit`). — https://docs.grok.com/build/agents-window/hooks
- [V-page] AGENTS.md in root and subdirectories; `.cursor/rules/*.mdc`. CLAUDE.md not mentioned. — https://docs.grok.com/build/agents-window/rules

### OpenCode

- [V-page] Skills: `~/.config/opencode/skills`, `~/.claude/skills`, `~/.agents/skills`; project `.opencode/skills`, `.claude/skills`, `.agents/skills`, searched up to the filesystem root. The model loads a skill through the `skill` tool from the advertised description. — https://opencode.ai/docs/skills/
- [V-page] Agents: `.opencode/agents/<name>.md`, `mode: primary|subagent|all`, `permissions` rules. "Subagents run with fresh context in their own child sessions." They "always run in the background". — https://opencode.ai/docs/agents/
- Hooks and instruction files: not researched.

### The `skills` CLI install paths against the read paths

- [V-page] The `skills` CLI agents table. Project / global paths: Claude Code `.claude/skills/` / `~/.claude/skills/`; Codex `.agents/skills/` / `~/.agents/skills/`; Gemini CLI `.agents/skills/` / `~/.gemini/skills/`; GitHub Copilot `.agents/skills/` / `~/.copilot/skills/`; Hermes `.hermes/skills/` / `~/.hermes/skills/`; Kiro CLI `.kiro/skills/` / `~/.kiro/skills/`; Zed `.agents/skills/` / `~/.agents/skills/`; Antigravity `.agents/skills/` / `~/.gemini/config/skills/`; Cursor `.agents/skills/` / `~/.cursor/skills/`; OpenCode `.agents/skills/` / `~/.config/opencode/skills/`. — https://github.com/vercel-labs/skills/blob/main/docs/agents.md
- Every install path in that table is a path the matching harness reads (compare the Cited Findings above). Two caveats:
  - **Antigravity is not in the task's install line.** A project install to `.agents/skills/` reaches it anyway. A global install does not: the App reads `~/.gemini/config/skills/`, not `~/.agents/skills/`. The CLI also reads `~/.gemini/skills/`, which `-a gemini-cli` fills, but the App does not. So add `-a antigravity` for global installs. [Inference from V-page sources]
  - **Hermes and Zed project skills need trust.** Hermes loads project skills only after `hermes skills trust`. Zed loads them only from trusted worktrees. [V-page]

### Superpowers platform maps (how another project handles this)

- [Secondary] Superpowers 7.0.2 ships `references/*-tools.md` for Claude Code, Codex, Antigravity, Gemini, Hermes, Muse and Pi. Each maps an action ("dispatch a subagent", "create a todo", "invoke a skill") to the native tool. Its fallbacks are explicit: on Hermes, "If `delegate_task` is unavailable, do the work inline rather than inventing tool calls." Its `executing-plans` skill exists for when "no subagent tool is available". — `~/.claude/plugins/cache/claude-plugins-official/superpowers/7.0.2/skills/using-superpowers/references/`
- This is the model for our design: skills speak in actions, and one small reference file per harness names the tool.

### This repo's own portability notes

- [Local] `docs/superpowers/specs/2026-10-12-portability-retrofit-design.md` covers one axis only: how to find a Python 3.10+ interpreter (`SKILL_PYTHON`, the macOS `/usr/bin/python3` stub, `python`, `py -3`). Every SKILL.md that runs Python carries the shared rule, and `scripts/gates/python-interpreter.sh` enforces it. That rule already covers `python3 workflow.py next` on every harness here.
- [Local] `docs/decisions.md` (2026-12-11) records that the owner asked how well this approach works across harnesses, and that the spec will name a portable core and a degrade path per harness-only feature.
- [Local] The repo README and `jev-agent-setup` already treat Codex, Gemini CLI and `~/.agents/AGENTS.md` as targets for instruction blocks.

## Inferences

### What is portable everywhere

1. **The state file and the CLI.** `workflow.json` plus `python3 "$SKILL_DIR/assets/workflow.py" next` needs only a shell and Python. Every harness has a shell tool. Writes to `.skill-contract/` are inside the workspace, which every sandbox found allows (Codex `workspace-write`, Antigravity read-write mount). Only `.git` is protected in Codex, so `workflow.py` must not write under `.git`.
2. **Skills.** All ten load SKILL.md with `name` and `description` and pick skills by description. Use only those two frontmatter keys for triggering. Zed ignores other fields so far.
3. **The rule "run `workflow next` after each step" belongs in SKILL.md, not only in an instruction file.** Instruction files do not load the same way everywhere:
   - Zed and Hermes load one project file, first match wins. A stray `.rules` or `.cursorrules` hides AGENTS.md.
   - Claude Code ignores AGENTS.md when a CLAUDE.md exists.
   - Codex caps AGENTS.md at 32 KiB in total.
   - Copilot subagents do not follow repo instructions by default.
   An AGENTS.md line is a good second copy. It must not be the only copy.
4. **Approval prompts are the main friction, not a hard block.** Unattended runs need an allow rule for the exact command in each harness: Claude Code `Bash(python3 /abs/.../workflow.py *)`, Copilot `--allow-all-tools` (a narrower per-tool flag likely exists; not sourced), Antigravity's sandbox (no prompt inside it), Hermes `smart` mode, Codex `workspace-write` with on-request approval. Per the portability retrofit, the allow rule must name the interpreter that the lookup found.

### What needs an adapter per harness (tier 2)

5. **Fresh subagents exist in all ten**, under different tool names: `Agent`/Task (Claude Code), `spawn_agent` (Codex, Zed), `invoke_subagent` (Antigravity), `invoke_agent` (Gemini CLI), `task` (Copilot), `subagent` (Kiro, OpenCode), `delegate_task` (Hermes), Task (Cursor/Grok Build). A per-harness reference file, as superpowers does, is the cheap adapter.
6. **"Independent" has three parts, and each harness differs:**
   - Fresh context by default: stated for Claude Code, Antigravity (App section), Hermes, Cursor/Grok Build and OpenCode. Gemini CLI, Copilot, Kiro and Zed say only "own" or "separate" context window, which does not say whether parent history is copied. Codex copies it unless the spawn passes `fork_turns: "none"`.
   - Per-agent tool limits (a reviewer that cannot edit): Claude Code, Antigravity, Gemini CLI, Copilot, Kiro, OpenCode; Cursor/Grok Build has `readonly`. Not available in Codex (no `tools` field, shared sandbox), Zed (same tools as the parent) or Hermes (no per-child toolsets).
   - Does the child load project instructions? Hermes embeds them, and Copilot does not by default. So the reviewer brief must carry everything the reviewer needs. Never rely on AGENTS.md reaching the child.
7. **Agent-definition files are not portable as files.** Formats: Markdown+YAML in Claude Code, Antigravity, Gemini CLI, Copilot (`.agent.md`), Kiro, Cursor/Grok Build, OpenCode; TOML in Codex; none in Zed or Hermes. Field names differ (`tools` against `permissions`, `readonly`, `commandExecutionPolicy`). Cursor/Grok Build reads `.claude/agents/`, so one Claude-format file loads in two harnesses. But no `tools` field was seen in the Cursor/Grok Build fields, so a Claude `tools`/`disallowedTools` limit may not carry over. A reviewer file would need `readonly: true` as well. For the rest, ship the reviewer, executor and verifier prompts as plain Markdown under `references/`, and let the parent pass the prompt to whatever spawn tool exists. Agent files are then an optional optimisation.
8. **Hooks can auto-run `workflow next`, but only as a nudge.** A stop-style hook that runs `workflow.py status` and, while a `NEXT:` is pending, refuses the stop:
   - Works in Claude Code, Codex, Copilot CLI, Antigravity and Cursor/Grok Build; Gemini CLI has AfterAgent retry.
   - Is capped: Copilot 8 in a row, Cursor/Grok Build 5, Hermes 3 (and only after code edits).
   - Is missing or unclear in Kiro (Agent Stop blocking is in conflict, see Gaps), Zed (no hooks found) and OpenCode (not researched).
   - Kiro has a second candidate hook point: Pre and Post Task Execution triggers, which can run a shell command around spec tasks. [Unverified] whether they fit `workflow next`.
   A hook alone cannot drive a long run. Use it to stop a premature end. Keep `STOP:` lines as the hand-off to a human. The hook must exit 0 on `STOP:` and `DONE`, and must use the harness's loop guard (`stop_hook_active`, `continuationActive`).

### What is Claude-Code-only (tier 3)

9. **Workflow scripts.** In the pages read, no other harness has a script-driven, resumable fan-out runtime. Kiro specs (run-all in dependency waves) and Kiro's background subagent workflows are the nearest, but "Task graphs are planned upfront and cannot be modified during execution". So the Workflow script must stay an optional accelerator over `workflow.json`, never the source of truth. Opt-in rules also limit it: it runs only after explicit user opt-in, or from a skill the user invoked (see `claude_code_workflows.md`).

### Degrade path

10. Let `workflow.json` record, for each review or verify step, how independent the check was. One possible ladder, strongest first:
    - **I3, restricted fresh subagent:** a fresh-context child from an agent definition that cannot edit (Claude Code `disallowedTools: Write, Edit`; Antigravity `tools`; Gemini `tools`; Copilot `tools`; Kiro `tools`/`permissions`; OpenCode `permissions`; Cursor/Grok Build `readonly: true`).
    - **I2, fresh subagent with no tool limit:** Codex with `fork_turns: "none"`, Hermes `delegate_task`. Zed `spawn_agent` fits here only if a test shows the child does not get the parent's history. The brief tells the child not to edit. `workflow.py` checks that the tree did not change: same `git` diff hash before and after the review.
    - **I1, separate session:** no subagent tool, or a spawn that copies the transcript. Run the reviewer as a new headless session on the same commit, and have it write its verdict file. Candidate commands, all [Unverified] except where noted: `claude -p`, `codex exec`, `agy -p` ([Secondary] snippet), `copilot -p`, `kiro-cli chat --no-interactive`, a new Hermes session.
    - **I0, same context:** the writer reviews its own work. `workflow.py` records `independence: none`. Then it either prints `STOP:` for a human review or lets the run continue with the review marked "not independent" in the final report. The grant must pick which one.
11. `workflow.py` can enforce only what it sees in files. It can check that a verdict file exists, names the commit SHA, and records a reviewer mode. It cannot prove the reviewer's context was fresh. That stays a declared field (the agent says which mode it used), and the A/B evidence must say so.
12. A per-harness reference set, as superpowers has, is the cheapest adapter: `references/harness-<name>.md` names the spawn tool, the fresh-context argument, the read-only option and the hook file for each harness. SKILL.md says "dispatch a fresh reviewer (see the harness reference)". Per this repo's rules, every such path must exist, and `make gate` will check that.

## Gaps

- **Truncated pages.** The Claude Code skills, sub-agents and hooks pages and the Hermes hooks page were cut off at 100,000 characters. I make no "does not support" claim from them.
- **Fetch summaries, not text.** All [V-page] claims are a small model's summary. Quotes are as the summary gave them.
- **Codex fresh context.** The official subagents page is silent. The `fork_turns` default comes from a GitHub issue and from superpowers. Test it on a real Codex session before relying on it.
- **Kiro Agent Stop.** The fetch summary of the current types page shows it as not blocking; a 2.x note says Stop can return `block`. Not resolved.
- **"Own context window" wording.** For Gemini CLI, Copilot, Kiro and Zed, the pages do not say whether parent history is copied into the child. Test before treating them as fresh.
- **Kiro specs and IDE workflows, and the Antigravity Agent Manager.** Item 4 of the task names them. I read only the Kiro specs overview page (one fetch) and Agent Manager search snippets. Where spec files live, and whether runs can be scripted, are open. They are the nearest non-Claude match to Workflow scripts.
- **Copilot cloud agent.** Shell environment, network firewall and which instruction files it reads were not researched.
- **Approval details.** Kiro and Cursor/Grok Build command approval, and the Gemini CLI default approval mode, were not researched.
- **OpenCode** hooks and instruction files were not researched.
- **Headless commands** in the I1 degrade path are unverified for every harness.
- **Antigravity hooks reliability.** One forum report says Stop hooks never fired in IDE 1.107.0 on Windows. The CLI was not tested.
- **Cursor identity.** The docs host (`docs.grok.com` against `docs.x.ai`) and the rename are from redirects and news, not an official announcement I read.
- **No harness was run.** Nothing here was tested by running `workflow next` in a harness. A smoke test per harness is the next step before any claim reaches a SKILL.md.
