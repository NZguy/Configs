# Config

Skills, agent roles and a small local server, the dashboard, for turning ideas into approved, tested slices of software. Game development comes first; the core is meant for any kind of software.

"Dim" rather than "dark": agents work on their own between two points that always belong to a person, approving a design and accepting the result.

## The flow

One orchestrator manages the work and hands implementation, research and review to specialized agents. It writes planning records, and no code, tests or design pages.

```
orchestrate            breaks up big ideas, briefs agents, keeps feature statuses true
  feature-design       research, interview, codebase, HTML design, review -> you approve
  feature-delivery     build, tests, demo run, review, documentation      -> you accept

playtest-iterate       turn playtest notes into a few changes, then play again
small-change           bugs, tweaks and refactors that need no design
codebase-map           short index of features and code, kept current
catch-up               what changed, and what is waiting on you
writing-style          plain writing rules for anything you read
retro                  what past sessions show is worth changing, when you ask
```

`feature-design` and `feature-delivery` are the core. They continue the original `game-design-review` and `game-feature-delivery` skills.

## Contents

| Path | What it is |
| --- | --- |
| `docs/plan.md` | Start here: goals, decisions, phases, current status, open questions |
| `docs/roadmap.json`, `docs/epics/` | The infrastructure roadmap: dashboard, sessions, phone and work queue. Each game keeps its own |
| `docs/pstack-selection.md` | What was taken from pstack, tstack, other packs and the earlier skills, and what was left out |
| `docs/work-setup.md` | Note on adapting the skills for professional work |
| `docs/writing-skills.md` | Checklist for skills, from the official guidance |
| `docs/factory-design.md` | Draft design for the Go and SQLite server |
| `docs/dashboard.md` | The dashboard: how to start and use it, and its tests |
| `docs/add-a-project.md` | How to put a project on the dashboard, for you and for agents |
| `tools/`, `docs/index.html`, `docs/review/` | The dashboard's server, commands and pages |
| `docs/features/` | Records of the dashboard's and this repo's features |
| `shared/status-note.md` | The note the installer gives every agent tool: how to report status to the dashboard |
| `software-skills/` | The nine skills. Each one stands on its own |
| `.claude/agents/`, `.codex/agents/`, `.gemini/agents/` | The same five roles in each host's native format, with explicit model settings |

## Dashboard

`pwsh tools/docs-server.ps1 start` serves Home, Builds, Board, Roadmap, documents, Sessions and Projects on <http://127.0.0.1:8000/docs/>. From `utils/config` it serves `Shoot-n-Scroll-Godot` beside `utils/`; `-Root <folder>` names another. To put another project on it, see [docs/add-a-project.md](docs/add-a-project.md). See [docs/dashboard.md](docs/dashboard.md). On a cloud computer, clone https://github.com/NZguy/Configs beside the project's repo first.

## Install

Both Claude Code and Copilot in VS Code are documented as reading `~/.claude/skills` and `~/.claude/agents`. From this folder in PowerShell:

```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1
```

On Linux or macOS, including a cloud session, run `bash install.sh` instead.

Skills are linked, so edits here apply in new sessions. If this folder is moved or renamed, run it again to repair the links. Agent files are copied, so run it again after changing one. It leaves anything already in those folders alone, apart from agent files with the same names.

The installer also writes a short note on reporting status to the dashboard into each tool's own instructions file: `~/.claude/CLAUDE.md`, `~/.codex/AGENTS.md` with `-Codex`, and `~/.gemini/config/AGENTS.md` with `-Gemini`. It replaces only its own part, between two marker lines. Edit it in [shared/status-note.md](shared/status-note.md) and run the installer again. This needs Python.

Check in a fresh session that the skills are listed, and that a `scout` run really uses the small model.

### Install for Codex alongside Claude

Add `-Codex` in PowerShell or `--codex` in Bash. This option requires Python 3.11 or newer.

```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1 -Codex
```

```bash
bash install.sh --codex
```

The installer links the shared skills into `~/.codex/skills` and copies the checked-in TOML roles into `~/.codex/agents`. It uses `CODEX_HOME` if set. To choose test destinations, pass `-Destination` and `-CodexDestination` in PowerShell, or a positional Claude destination and `--codex-destination` in Bash.

Role definitions are checked in separately as `.claude/agents/*.md`, `.codex/agents/*.toml` and `.gemini/agents/*.md`. Their instructions describe the same work, while each file states its host's model setting and tool permissions. Codex uses `gpt-6-luna` for all five worker roles. Run the installer again after changing an agent file, then start a fresh Codex session so it reloads the copied role files. An already-open session may still expose pinned `gpt-6.2-sol` role profiles; for those launches, use a generic worker with an empty fork, explicitly select `gpt-6-luna`, and pass the same narrow role instructions. After moving this repository, remove any stale skill links to the old location before reinstalling.

In Codex's protected mode (`workspace-write`), a command can't reach the dashboard. To let status updates through, allow its work folder in `~/.codex/config.toml`:

```toml
[sandbox_workspace_write]
writable_roots = ['C:\Users\<you>\.agent-work']
```

The updates are then saved there, and the dashboard collects them about every 3 minutes. The work database is in the same folder, so this lets Codex write to that too.

### Install for Gemini (Antigravity) alongside Claude

Add `-Gemini` in PowerShell or `--gemini` in Bash (these can be combined with `-Codex` / `--codex`):

```powershell
powershell -ExecutionPolicy Bypass -File .\install.ps1 -Gemini
```

```bash
bash install.sh --gemini
```

The installer links the shared skills into `~/.gemini/config/skills` and copies the checked-in Markdown roles into `~/.gemini/config/agents`. It uses `GEMINI_HOME` if set. To choose a test destination, pass `-GeminiDestination` in PowerShell or `--gemini-destination` in Bash.

Gemini uses `Gemini Helium (Low)` for scout and mechanic, and `Gemini Neon (Medium)` for builder, checker and designer (with `Gemini Neon (High)` recommended for the main orchestrator conversation).
