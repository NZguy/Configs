# Factory server, draft design

Phases 3 and 4 of the [plan](plan.md). Nothing here is built. Change it freely from what phases 1 and 2 teach.

## Purpose

A small Go program on the user's machine that knows the state of every feature and slice, so the user and any agent see the same picture without reading a chat or a long Markdown file.

## Shape

- **One Go binary and one SQLite file**, listening on localhost only.
- **Documents stay in each project's Git repository.** The database holds state, links and short summaries. It never holds the only copy of a design.
- **Agents** use a small set of calls, first through a command-line client, since every agent tool can run one. An MCP server can follow.
- **The user** gets a local web page: features by state, what is waiting on them, and decisions they may want to reverse.

## First calls

| Call | Used by | Does |
| --- | --- | --- |
| `context <feature>` | any agent | Short briefing: state, criteria, decisions, document links |
| `next` | dispatcher | Claims the first ready slice, with an expiry |
| `report <slice>` | worker | Records outcome, evidence and model used |
| `decide <feature>` | any agent | Adds a decision |
| `approve`, `accept`, `reverse` | user only | The user's two handoffs, and changing a decision |

A claim that expires returns the slice to `todo`, so a crashed agent does not hold it forever. Calls should be safe to repeat.

## Data

The draft schema is [schema.sql](schema.sql). Its `ready_slices` view defines what may be started: the feature is approved, its dependencies are done and nothing is blocked. The `runs` table shows which kinds of slice each model finishes first time.

## Steps towards unattended work

1. The orchestrator starts each slice. This is phase 1.
2. A dispatcher starts every ready slice of one approved feature, then stops at review.
3. A dispatcher works through several approved features.

Before step 2: a worktree for each slice, permission to commit on feature branches, and limits on attempts, time and spend. Approval, acceptance, merging and releasing stay with the user at every step.

## What the examples suggest

| Example | Useful here | Not needed |
| --- | --- | --- |
| [Claude Command Center](https://getccc.dev/) | Workers pull tickets from a queue. Work closes only after it is verified | Several agent engines, phone access |
| [wave-factory](https://github.com/georgwinter89-cloud/wave-factory) | Structured reports. Checks run on the exact commit to be merged. Each lane owns its paths. Merging always needs the owner | Its full team of checkers, scouts and integrators. Its authors say a full wave can use much of a week's subscription |
| [MindStudio article](https://www.mindstudio.ai/blog/ai-command-center-managing-multiple-claude-code-agents) | A goal format with "done looks like". Three to five parallel agents as a practical ceiling | A third-party board |

Claude Command Center is source-available (FSL-1.1-MIT), so take ideas from it and not code. wave-factory is MIT or Apache-2.0. The first and third rows rest on summaries of the web pages, and the Command Center's own ticket states and storage were not confirmed.
