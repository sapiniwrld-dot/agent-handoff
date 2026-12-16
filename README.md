# Agent Handoff

A lightweight Python CLI that runs a coding task with Claude Code, Codex, Antigravity CLI, OpenClaw or Hermes and hands it to the next configured agent when it recognizes a usage-limit failure. It keeps the original task and recent output so the next agent can inspect the project and continue.

This is an early prototype. It uses each CLI's existing account and permissions. It does not transfer an interactive session or guarantee detection of every limit error.

## Requirements and usage

Install Python 3, [Claude Code](https://code.claude.com/docs/en/overview), and [Codex CLI](https://developers.openai.com/codex/cli/). Both CLIs must be available on your PATH and signed in. Clone this repository, then run:

Start a task in a project (both CLIs must be installed and signed in):

```sh
python3 handoff.py --first claude --dir /path/to/your/project "Describe this project"
```

Use `--first codex` to start with Codex. Automatic switching is on by default. The script prints a saved run path and a manual handoff command. If a structured agent error reports a recognized usage or rate limit, it starts the next agent automatically, including if the CLI exits successfully without reporting a completed turn. A completed turn prevents switching after a recovered error. For unstructured output, it requires a nonzero exit and a recognized error message. The default two-agent order permits one switch.

To choose a longer fallback order, pass a comma-separated list. Each CLI must be installed, available on PATH and configured for its own provider credentials:

```sh
python3 handoff.py --agents claude,codex,antigravity,openclaw,hermes --dir /path/to/your/project "Describe this project"
```

The chain advances on recognized limit errors and stops when an agent succeeds, encounters another error, or no candidates remain. By default, `--first` uses Codex as fallback (Claude when Codex is first). `--agents` sets the complete order and takes precedence over `--first`. Antigravity uses the `agy` CLI; OpenClaw uses `agent exec` with the requested workspace; Hermes uses `chat -q`. These three integrations use plain-text error detection and require a nonzero exit to switch. Their real limit messages and permissions have not been verified. OpenClaw and Hermes may use the same underlying provider as another agent, so switching agents does not guarantee a fresh quota.

If automatic detection misses a limit, copy the printed manual handoff command. It looks like this (use the actual path printed by your run):

```sh
python3 handoff.py --resume /actual/printed/run-path --to codex
```

Use `--to claude` to hand off to Claude. A resumed run can be handed off again manually using its printed command. The next agent receives the original task, recent output and any checkpoint, and is asked to inspect the project. It does not inherit the original conversation or hidden state. Agents use their existing account and permissions; checkpoint writes may be denied. The saved output can still provide context.

Runs are saved in private directories under `~/.local/state/agent-handoff/` until you delete them. Their task and recent output may contain sensitive information. Remove a run directory when you no longer need it. Non-interactive agent behavior and permissions can differ from interactive sessions.

Detection is best effort: CLI formats and messages change, and a CLI may hang or report a limit in an unrecognized form. Normal assistant messages mentioning limits do not trigger a switch. A temporary rate limit may also trigger a switch. The fallback agent must have access to the saved run and project. The last 64 KiB of each attempt is retained, so long conversations can lose earlier context. Both agents must be usable in non-interactive mode; the tool does not watch existing interactive sessions.

## Development

The CLI uses the Python standard library. Run the tests with `python3 -m unittest discover -s tests`.
