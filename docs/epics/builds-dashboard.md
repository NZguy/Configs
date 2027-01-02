# Epic: the Builds dashboard

One place to see and steer all work on the game, from idea to finished feature, wherever an agent is doing it. How to use it: [dashboard.md](../dashboard.md). The code is in this repo.

The status of each feature is on the [Roadmap](http://127.0.0.1:8000/docs/#roadmap) page (agents: `python tools/feature.py --root .`). Keep the names and order here the same as in [roadmap.json](../roadmap.json). Features 4 to 7, 9, 10 and 15 were asked for by Duncan. The order of the rest is a proposal.

## Features in order

| # | Feature | Why | Needs |
| --- | --- | --- | --- |
| 1 | Remote builds review dashboard | Pull, build, test and play review branches, and send notes. [Record](http://127.0.0.1:8000/dashboard/docs/features/review-dashboard/acceptance.html) | |
| 2 | Merged review branches | Merged branches are marked, with one step to clean them up. [Record](http://127.0.0.1:8000/dashboard/docs/features/merged-branches/acceptance.html) | |
| 3 | Local builds in the dashboard | Local work in the list. Finished features stay, with documents, tests and demo slice. [Record](http://127.0.0.1:8000/dashboard/docs/features/local-builds/acceptance.html) | |
| 4 | One status for every feature | Status was spread over two tables, a file for each feature, and Git. [Record](http://127.0.0.1:8000/dashboard/docs/features/feature-status/acceptance.html) | |
| 5 | Review work that is already here | A published feature asks for Pull and build even when its own folder on this PC has the same commit, built. Asked for by Duncan on 2026-12-27 |  |
| 6 | Any project on the dashboard | A list of projects that every page follows. Duncan will also use this with different tools at work. [Notes](#any-project-on-the-dashboard) | |
| 7 | The dashboard as its own project | Configs is listed as a project of its own, and its roadmap and finished work show there. Updates from before 2027-01-01 stay stored under ShootScroll. [Record](http://127.0.0.1:8000/dashboard/docs/features/dashboard-project/acceptance.html) | Any project on the dashboard |
| 8 | Folders and clean up | Each pulled branch has its own folder, cleaned up one at a time by hand, and nothing lists every copy across the PC. It warns when a branch is in two folders or two sessions share one | The database |
| 9 | Clash warnings | Estate guards and the art refresh changed 11 of the same files, and nothing said so before the merge |  |
| 10 | Play reviews | Duncan plans to write reviews after play sessions, to make the game more fun. The format is not settled | The database, and one or two real reviews to base it on |
| 11 | The server in Go | One program file for another PC or project, and more mistakes found before it runs. Duncan chose on 2026-12-27 to do it later. The comparison is in the brief of the database feature, `docs/features/status-database/brief.md` | Installing Go |
| 12 | Finer test categories | In Run named tests, only the suites are known, not what a test covers | A tag on each test in the game's `tools/Integ/Registry.cs` |
| 13 | Squash and rebase merges shown as Done | Such a feature shows from its acceptance page on main, but its branch stays in Ready for review. Tidal Quarter did this on 2027-01-01: it was rebased after publishing, so its old review branch had to be deleted by hand | A rule that can't mistake unmerged work for merged |
| 14 | Filter by project | Built as part of Any project on the dashboard: the project selector at the top right | Any project on the dashboard |
| 15 | Check that agents follow the flow | Nothing says when an agent skips a step or stops reporting. [Notes](#check-that-agents-follow-the-flow) | |

What to build first, across the tooling epics, is in [the order](work-queue.md#the-order-across-the-tooling-epics).

The database, a Kanban board and queued work are in the [work queue](work-queue.md) epic. Seeing and talking to live sessions is in the [sessions](agent-sessions.md) epic. Alerts and everything else for a phone are in the [phone view](phone-view.md) epic.

A real main menu for Play from the start is game work, not part of this epic.

## Any project on the dashboard

Asked for by Duncan on 2026-12-29. Designed and built as [other-projects](../features/other-projects/design.html); what it does now is in [dashboard.md](../dashboard.md). The notes below are from before the design, and are kept for what it did not cover: other tools, code hosts and computers.

**What Duncan asked for**

- A list of projects of any type, each with its folders. The dashboard follows all agents and changes in them.
- Every page treats all projects the same.
- The documents of every project in the list can be opened and searched on the dashboard.
- It has to work with different tools at work, not only with ShootScroll.

The server's move to Configs was part of this and is done on its own first, without changing how it works.

**What already works for any project:** the status and note commands, which work on the folder they are run in. Sessions, which lists every Claude session on the PC. Branch names and the test, build and play commands, which are settings.

**What was tied to one project or one tool, before the design**

| Part | Today | What it would need |
| --- | --- | --- |
| Projects | The server starts with one folder. Others are found only after an agent reports from them, and are view only | A list of projects, each with one or more folders. Worktrees are found from those |
| Builds | Tests, demos and Done work only for the one project | The same for each project in the list |
| Roadmap | One project's file, plus the dashboard's own | Each project's roadmap under its name, or none |
| Docs | Lists and opens one project's documents, under `/docs/`, and the dashboard's own, under `/dashboard/`. The list is made only when the server starts | Each project's documents under an address of its own, one search across them, and new files without a restart. `/dashboard/` already shows how a second folder can be served safely |
| Database | It has a table of projects, but the server stores everything under the one it starts with. Work in this repo is stored as ShootScroll's | Each report stored under its own project, and this repo as a project of its own |
| Sessions | Does not say which project a session is in | The project, from the session's folder |
| Running anything | Refused when Godot is missing | Godot is one project's setting, not a condition |
| Demo | Has to be a Godot scene and an entry point | Any command the project names, or an address to open |
| Test results | Read from the game's own output format | The exit code at least. A results format is optional |
| Words on the page | "Integs", "Play demo slice", "GitHub" | Neutral words, or the project's own |
| Code host | A review branch on `origin`. GitHub is not needed for local work | Off, or another host. Pull requests may take the place of review branches |
| Files in the repository | `docs/features/<slug>/` with `progress.json`, `review.json` and the pages | A place outside the repository, for projects where these files can't be added |
| Feature names | One name can't be used by two projects | Names that belong to their project |
| Computer | Windows, PowerShell and Python | To be decided with the work computer |

**Page problems found in the design pass of 2026-12-29**, which is on hold. Every page changes for this feature, so settle them together.

- A feature's page changes shape with its stage, so the design page is easy to lose. One layout for all stages: what Duncan has to do, the documents, test and play, the timeline, then Git details folded away.
- Nothing lists everything that waits for Duncan. Try a "Needs you" list at the top of Builds against a separate home page.
- The Done list is open at first and pushes current work out of view.
- Pull and build is offered for changes to documents only.

**How similar tools do it:** [Conductor](https://www.conductor.build/docs/reference/settings) keeps a project's commands on the PC, or in a file in the project to share them. [Vibe Kanban](https://vibekanban.com/docs/settings/projects-repositories) lets one project hold several repositories, each with its own commands.

**Questions from before the design, with the option an agent proposed.** 1 to 4 are answered in the design. 5 and 6 are open.

1. Where do a project's settings live? Proposed: a list on each PC with the name and folders, and commands either there or in an optional file in the project.
2. Can a project have several repositories? Proposed: yes.
3. What happens when an agent reports from a folder that is not in the list? Proposed: it shows as not in your projects, view only, with a button to add it.
4. Is work a separate computer with its own server and database? Proposed: design for that. Its list of projects stays there, so nothing about work is kept in this repository.
5. Which code host, kinds of projects and operating system are used at work, and how is work tracked and reviewed there? See [work-setup.md](../work-setup.md).
6. Does [the server in Go](#features-in-order) still come before a second project? Proposed: no, so the two changes stay apart.

## Check that agents follow the flow

Asked for by Duncan on 2027-01-01, to be designed later. He wants to audit whether agents follow the flow. It compares the statuses agents reported with what Git shows they did, in every project, and changes nothing.

**What it should list**

- Skipped steps, such as designing straight to approved with no "awaiting approval", or done with no "ready for review".
- Work committed on a feature's branch after its last status.
- Features merged while still marked as building.
- Features kept on another feature's branch, which the dashboard doesn't list.

**What a first try by hand found,** on features updated from 2026-12-29 to 2027-01-01: most followed the flow. Tidal Quarter and Bank Shot had no "awaiting approval". City Themes started at "approved". Static provider configs was merged while marked building. Workflow usage regression was done with no "ready for review".

**To settle in the design**

- A command, a view on the dashboard, or both.
- A skipped step doesn't prove that the work was skipped: an approval given in chat may not have been recorded. Small changes skip the design steps on purpose.
- A commit that only merges main into the branch isn't new work.
- Updates from before Configs was its own project are stored under ShootScroll, so its features appear twice.
- An old copy of ShootScroll can still hold dashboard work on `feature/` branches, which then shows under ShootScroll. Two in `local-builds-design/ShootScroll` were renamed to `archive/` on 2027-01-01. Nothing detects a new one.

## Rules to keep

- The dashboard never changes a file Git tracks outside its own folder. It builds and runs in its own folder, or, when Duncan presses a button under **Already on this PC**, in the folder that already holds the published commit.
- Nothing merges, and nothing is deleted, without Duncan.
- Git and the files in `docs/features/` are the record until agents [use the database](work-queue.md). After that the database is, and Git is an extra.
