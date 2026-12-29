# Epic: the work queue and its database

Queue up scoped features, and let agents work through them until each is ready for review or stuck on something only Duncan can settle. A SQL database holds the queue. Agents and other tools use it through a simple API, and the [Builds dashboard](builds-dashboard.md) and the [phone view](phone-view.md) show what is in it.

Keep the names and order here the same as in [roadmap.json](../roadmap.json). Duncan asked for the epic on 2026-12-27. The order is a proposal, and each feature gets its own design when it is picked.

## Where it starts from

- Features, stages and gates exist already. `python tools/feature.py` writes them to `progress.json` in each feature's folder, and Git carries them.
- The docs server keeps its own notes on review branches in one JSON file.
- Nothing records what a session is doing now, holds a queue, or stops two agents from taking the same feature.
- Agents already work from an approved design to ready for review without stopping. Someone still has to start each one.

## Features in order

| # | Feature | Why | Needs |
| --- | --- | --- | --- |
| 1 | The database and its API | One place that knows every feature, its status, sessions, commits and the updates agents post, with one command to report. The status files stay in step for now | One status for every feature (done) |
| 2 | What's new and history pages | What got blocked or finished since Duncan's last visit, and everything that happened to one feature | 1 |
| 3 | Roadmap changes go straight to the database | Today an item added on a branch stays invisible until that branch merges. One command puts it in the database, and it shows at once. The file stays as a fallback, and an item found only in a file is marked with its branch and session, because that session may need correcting. Duncan parked it on 2026-12-28, see [what is decided](#roadmap-changes-what-is-decided) | 1 |
| 4 | Agents use the database | Change the skills, commands or hooks over, so the roadmap and status files are no longer needed, and a project without Git can use the same flow | 1 |
| 5 | Queue, claims and a blocked list | Queue the features Duncan marks ready. An agent claims one, so no two take the same. A question for Duncan goes on the blocked list, and its answer puts the feature back in the queue | 4 |
| 6 | A Kanban board | See all work by stage in the dashboard, and drag planned work into order | 4. Better with 5 |
| 7 | A worker that keeps going | A timer, such as a cron job, wakes one long-running orchestrating agent. It takes approved features one at a time, delivers each to ready for review or blocks it, compacts its conversation, then takes the next, until all approved work is done | 5 |
| 8 | Several workers at once | More than one feature at a time, each in its own folder, with a limit on how many | 7, and clash warnings from the dashboard epic |
| 9 | Reports from cloud agents | Notes and pictures from an agent on another computer reach the same timeline. Today only its stage changes and blocks do, through Git | 1 |

## Roadmap changes: what is decided

Duncan, 2026-12-28, after two items added on a feature branch didn't show on the Roadmap page:

- The database is the real roadmap, and a change shows right away from any branch.
- The file stays as a fallback.
- An item that is in a file but not in the database is marked on the page. It may mean a session needs to be corrected.

Proposed, not yet agreed: the command also writes the file, so the fallback stays current. The server looks at the files on branches too, and counts only what a branch changed itself, because an old copy is not a change. The file never overwrites the database. If the database can't be read, the page shows the file and says so. The full brief is on the local branch `feature/roadmap-in-database` in Shoot n Scroll.

## The order across the tooling epics

Changed on 2026-12-28. The goal is that Duncan can follow and steer agents while away from the PC, so everything that leads there comes first. It covers this epic, the [Builds dashboard](builds-dashboard.md), the [sessions](agent-sessions.md) and the [phone view](phone-view.md). Each step is useful by itself. Size is a guess: small, medium or large.

| Step | Feature | Size | Why here |
| --- | --- | --- | --- |
| **1. The base** | The database and its API | Medium | Done on 2026-12-28. Everything below needs it |
| | Review work that is already here | Small | Done on 2026-12-28. Saves a pull and a build at each review |
| | Any project on the dashboard | Large | **Next**, chosen by Duncan on 2026-12-29. Later steps are then built for every project, not only the game |
| **2. Every session, on the PC** | Live agent status | Small | Done on 2026-12-28. One list of what each session is doing, and which one needs Duncan |
| | Read a session | Medium | Follow any session in the same page as its feature |
| | Write to a session | Medium | Talk to any session from one place. The [trial](agent-sessions.md#how-our-server-can-do-it) runs while Live agent status is designed |
| | Answer questions and approvals | Medium | A waiting session goes on without opening the app |
| **3. The phone** | Private access from the phone | Medium | Only Duncan's phone gets in, to view only. Needs a private network on both devices |
| | Phone pages | Medium | The sessions and each feature on a small screen |
| | Chat, answer and queue from the phone | Small | The same chat as on the PC. Queueing comes with the factory |
| | Alerts on the phone | Small | A question is seen soon, so work waits less |
| **4. Tidy up** | What's new and history pages | Small | What changed since the last visit. Working remotely doesn't depend on it |
| | Folders and clean up | Medium | Stops branches getting in each other's way during reviews |
| **5. The factory** | Roadmap changes go straight to the database | Small | Can come sooner if missing roadmap items get in the way |
| | Agents use the database | Medium | The queue needs one record that agents keep up to date |
| | Queue, claims and a blocked list | Medium | Work can be lined up, and questions wait in one place |
| | A Kanban board | Medium | Shows the queue, and orders it by dragging |
| | A worker that keeps going | Large | The goal: work goes on while Duncan is away |
| | Session updates with screenshots | Medium | Pictures of each branch's progress |
| | Start a session from the dashboard | Medium | The worker needs a way to start work, so design them together. Moves to step 2 if the trial shows that our server has to own a session to write to it |

**The riskiest part** is the worker: whether an agent with nobody watching finishes good work, or stops at a permission question. The next is writing to a session that is already open, which has [its own trial](agent-sessions.md#how-our-server-can-do-it). Try the worker by hand on one small feature before step 5, so the queue is designed on what really happens.

**Placed by an event, not by a step:**

| Feature | When |
| --- | --- |
| The server in Go | Not settled. It was planned before a second project uses this, so decide it in the design of [Any project on the dashboard](builds-dashboard.md#any-project-on-the-dashboard) |
| Play reviews | When Duncan has written one or two reviews to base the format on |
| Reports from cloud agents | When Duncan next relies on cloud agents, or when the phone gets private access. How they report is an open question (see below) |
| Clash warnings, several workers at once | When one worker does well alone |
| Finer test categories, squash and rebase merges | When someone needs them |

## Proposed rules

- **Duncan marks a feature ready.** Its design has to be approved. It is finished when its acceptance criteria pass, with a playable demo slice for a game feature, or an integration test for software.
- **A worker stops at ready for review.** It never merges, deletes or approves. Duncan tries each feature first.
- **The factory keeps going while Duncan is away.** A blocked feature is set aside, and the worker takes the next one.
- **Blocked needs a question.** It says what is needed, the options and a recommendation, so it can be answered quickly. Other work carries on.
- **A claim runs out.** A worker renews it while working. If it crashes, the feature returns to the queue, and its branch is kept. After two failed tries it is blocked.
- **Only the server opens the database.** Everything else uses the API.
- **Agents still work when the server is off.** A report waits in a file on this PC and is sent later.
- **Git is an extra, not a need.** Duncan plans to use this flow in a system without Git.

## Proposed: SQLite

SQLite is a full SQL database in one file, with nothing to install or keep running. Python includes it. Its makers recommend a client/server database, such as PostgreSQL, when the data is on another computer than the program, or when many programs write at once ([when to use SQLite](https://www.sqlite.org/whentouse.html)). Neither is true here: one server on one PC does all the writing. Because everything else goes through the API, changing the database later touches only the server.

The Python on this PC has SQLite 3.43.1. In its write-ahead mode, that version has a rare fault when two connections write at the same moment ([details](https://www.sqlite.org/wal.html)). One writing connection avoids it.

## To decide in the design

1. **What is the record?** Decided on 2026-12-27: the database, for the plan, stages, blocks and updates. The roadmap and status files stay in step until the agents have changed over. It is backed up daily.
2. **Cloud agents.** They can't reach a server on this PC. Proposal: they keep reporting through Git where a project has it, and only agents on this PC take work from the queue at first. **Open (2026-12-28):** how their notes and pictures get here. Three ways to compare: a small file in the feature's folder that the server reads from Git, like the status file; the same private network as the phone, which gives a cloud computer a way in to this PC and so needs the most care; or a small relay on the internet, which is one more service to depend on.
3. **What starts the worker?** See below.
4. **Limits.** How many features in one night, and how much of the plan's usage may be spent.

| Way to start it | Good | Not so good |
| --- | --- | --- |
| [Scheduled task](https://code.claude.com/docs/en/desktop-scheduled-tasks) in the Claude desktop app | Each run is a session Duncan can open. Can use its own worktree | Only runs while the app is open and the PC is awake. Can stall on a permission question |
| [`/loop`](https://code.claude.com/docs/en/scheduled-tasks) in one session | Simple | Stops with that session, and expires after 30 days |
| The server starts [`claude -p`](https://code.claude.com/docs/en/headless) | Starts as soon as work is queued. Can have a spending limit | We build and guard it ourselves. How it is billed is not confirmed |

Proposal: the scheduled task first.

**Duncan's picture, 2026-12-28:** a timer pokes one long-running orchestrating agent, which works through all approved features one at a time and compacts between them. Until this is built, approved only means that a design can be handed to an implementation agent, and Duncan decides when.

**From two paper trials on 2026-12-28,** where a fresh agent only chose the work. The design of this feature has to settle these:

- Half-built features come before new ones, including those whose question has been answered. The agent has to know that nobody else is on them.
- A feature that needs another one waits until that one is on the main line, because ready for review is not enough.
- Skills say "ask the user" in several places. With nobody there, that has to become a block with a question.
- A status can be wrong. Two designs marked approved could not have been built to the end.

## What others do

Read on 2026-12-27, from each project's own pages. We take ideas, not code.

| Project | How it works | For us |
| --- | --- | --- |
| [Ravenseat](https://github.com/vegardjorg/ravenseat) (MIT) | One Claude Code chat runs agents in separate worktrees, checks their commits and merges what passes on this computer. The queue is JSON files, with no database. Decisions for the owner wait while other tasks go on. It flags silent workers | Take the waiting decisions, the evidence tied to a commit, and the flag for silent workers. Leave the automatic merge |
| [agentic-kanban](https://mrsamdev.github.io/agentic-kanban/) (MIT) | One SQLite file and a command. To do, in progress, in review, done and blocked. A claim lasts 15 minutes unless renewed | The closest to feature 3. Take the claims that run out |
| [agent-kanban](https://github.com/saltbo/agent-kanban) (source available) | Tasks with claims, in a cloud database. An agent can't accept its own work | We have this rule: a fresh agent reviews |
| [PlanDB](https://github.com/Agent-Field/plandb) (Apache 2.0) | One program with SQLite. Tasks wait for the tasks they need | Take "needs" between features, so the queue skips what can't start yet |
