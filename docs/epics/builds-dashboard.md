# Epic: the Builds dashboard

One place to see and steer all work on the game, from idea to finished feature, wherever an agent is doing it. How to use it: `docs/remote-builds.md` in Shoot n Scroll, where the code lives for now.

The status of each feature is on the [Roadmap](http://127.0.0.1:8000/docs/#roadmap) page (agents: `python tools/feature.py`). Keep the names and order here the same as in [roadmap.json](../roadmap.json). Features 4, 5, 6, 8 and 9 were asked for by Duncan. The order of the rest is a proposal.

## Features in order

| # | Feature | Why | Needs |
| --- | --- | --- | --- |
| 1 | Remote builds review dashboard | Pull, build, test and play review branches, and send notes. [Record](http://127.0.0.1:8000/docs/features/review-dashboard/acceptance.html) | |
| 2 | Merged review branches | Merged branches are marked, with one step to clean them up. [Record](http://127.0.0.1:8000/docs/features/merged-branches/acceptance.html) | |
| 3 | Local builds in the dashboard | Local work in the list. Finished features stay, with documents, tests and demo slice. [Record](http://127.0.0.1:8000/docs/features/local-builds/acceptance.html) | |
| 4 | One status for every feature | Status was spread over two tables, a file for each feature, and Git. [Record](http://127.0.0.1:8000/docs/features/feature-status/acceptance.html) | |
| 5 | Review work that is already here | A published feature asks for Pull and build even when its own folder on this PC has the same commit, built. Asked for by Duncan on 2026-12-27 |  |
| 6 | Folders and clean up | Each pulled branch has its own folder, cleaned up one at a time by hand, and nothing lists every copy across the PC. It warns when a branch is in two folders or two sessions share one | The database |
| 7 | Clash warnings | Estate guards and the art refresh changed 11 of the same files, and nothing said so before the merge |  |
| 8 | Play reviews | Duncan plans to write reviews after play sessions, to make the game more fun. The format is not settled | The database, and one or two real reviews to base it on |
| 9 | The server in Go | One program file for another PC or project, and more mistakes found before it runs. Duncan chose on 2026-12-27 to do it later. The comparison is in the brief of the database feature, `docs/features/status-database/brief.md` | Installing Go |
| 10 | Finer test categories | In Run named tests, only the suites are known, not what a test covers | A tag on each test in `tools/Integ/Registry.cs` |
| 11 | Squash and rebase merges shown as Done | Such a feature shows from its acceptance page on main, but its branch stays in Ready for review | A rule that can't mistake unmerged work for merged |
| 12 | A version for other projects | Kept in Configs. The settings are already in one file | A second project that wants it |

What to build first, across the tooling epics, is in [the order](work-queue.md#the-order-across-the-tooling-epics).

The database, a Kanban board and queued work are in the [work queue](work-queue.md) epic. Seeing and talking to live sessions is in the [sessions](agent-sessions.md) epic. Alerts and everything else for a phone are in the [phone view](phone-view.md) epic.

A real main menu for Play from the start is game work, not part of this epic.

## Rules to keep

- The dashboard never changes a file Git tracks outside its own folder. It builds and runs in its own folder, or, when Duncan presses a button under **Already on this PC**, in the folder that already holds the published commit.
- Nothing merges, and nothing is deleted, without Duncan.
- Git and the files in `docs/features/` are the record until agents [use the database](work-queue.md). After that the database is, and Git is an extra.
