# Brief: the database and its API

Working record for agents. Feature 1 of the [work queue epic](https://github.com/NZguy/Configs/blob/main/docs/epics/work-queue.md), which has the research. The tables are in [schema.sql](schema.sql), draft 5. An independent agent tested draft 2 on 2026-12-27, and its findings are settled below. Draft 5 follows Duncan's later decisions and a second review, of the design, on the same day. The design is in [design.html](design.html), and is right where the two differ.

## The goal, in Duncan's words
> In general here, I'm just trying to make everything more visible, but that will eventually be used by an agent factory that will process work that's been deemed ready for implementation by me and work through it to completion with the acceptance criteria and demo slice or intake test, depending on if it's a game or software completed, or a blocker that needs my review, with handling for continuing the factory running while I'm away, and then when I'm back, presenting me with blockers and slices of gameplay to review.

## Duncan's decisions, 2026-12-27
1. **What the database owns:** epics, features, their order, the queue, questions and updates. Designs, code and each feature's stage stay in Git. A copy of the roadmap is saved to Git.
2. **It tracks session IDs and Git commit IDs** where possible.
3. **Agents call an API** after certain actions, with one consolidated report. The tables are related to each other.
4. **SQLite.**
5. **Updates at each step:** every status change by itself, plus short notes with pictures.
6. **More than one project:** ShootScroll now, but Duncan intends to use this for others.
7. **Folders:** know which folder on which computer holds which branch, so branches under review don't interfere, and clean up old ones.
8. **Reviews on features:** leave room. After play sessions Duncan will write reviews to iterate on fun. The format isn't settled.
9. **Simplify wherever possible.**

Later the same day, which replaces the parts of 1 about stages and Git:

10. **Don't build more on Git.** Be as self-reliant as possible. Duncan will use this flow in a system without Git.
11. **Blocks are tracked only in the database.**
12. **The roadmap file and the database both stay for now,** until the skills or hooks are changed to use the database.
13. **A page for coming back:** new notifications since the last visit, for finished features and blockers.
14. **The folder change is good.**

Proposed in chat, no objection from Duncan:
- One History page (now in `whats-new`): pick an epic or feature and see its updates, sessions, commits, folders and pictures.
- Text is kept forever. Pictures are deleted 90 days after the feature is done. A daily backup, keeping 14.
- Tables for the queue, claims, needs between features and answers to questions come with the queue feature, not this one. Test results stay where they are.

## Scope
Split on 2026-12-27, so Duncan can try each part:

- **This feature:** the database, the API, the report command, reading in the roadmap and statuses, and the daily backup.
- **`whats-new`:** the What's new and History pages. Their rules stay below for its design.
- **`branch-folders`:** finding folders, warnings and clean up. The table comes with this feature, filled only from reports.
- **`agents-use-database`:** the swap.

The order of all tooling work is in the [epic](https://github.com/NZguy/Configs/blob/main/docs/epics/work-queue.md#the-order-across-the-tooling-epics).

## Changed while writing the design
These replace the matching rules below. Duncan sees them in the design.

- **No `PATCH` in this feature.** Until the swap, the server reads `docs/roadmap.json` again whenever main changes, which would undo an edit. It moves to `agents-use-database`, with accepting a feature on the page.
- **One home for all projects:** `C:\Users\<user>\.agent-work\`, with the database, pictures, outbox and backups. The review home is found from the project's folder, so each copy of the project would have its own outbox. `%LOCALAPPDATA%` is out, because a folder an agent makes there is seen only by the Claude app.
- **Cloud blocks** are still written to `progress.json`, because a cloud agent can't reach the API. On this PC they go only to the database.
- **The feature's row shows its updates,** in the timeline that is there today, so this feature has something to try.
- **The second review** found 13 points. A block could be lost when reports arrived out of order, only one copy of a status file was read, several values had no column, and a trial server could take over the real database. The rules were tried on SQLite 3.43.1 with the real status files afterwards.
- **Left out until something uses them:** the `uses_git`, `seen_update_id`, `used_for` and `removed_at` columns, and reading updates since a number.
- **The folders address** of the API comes with `branch-folders`, and deleting old pictures with `whats-new`.

## Proposed rules
- **One report.** `python tools/report.py <slug> [--note "..."] [--picture file --caption "..."]`. `tools/feature.py` sends one too, on every status change. The command adds the project, session ID (`CLAUDE_CODE_SESSION_ID`), host, folder, branch and commit. The server saves all related rows together or none.
- **API.** `POST /api/v1/reports`; `GET` for epics, features, one feature's history, folders, and updates since a number. `PATCH` a feature to change its order, epic, title or summary.
- **Sent once.** Each report has a key. A stage change uses the feature, stage and time, the same as when the server reads it from `progress.json`, so it isn't stored twice. The key holds the project too. When the second copy knows more, such as the session or commit, it fills in what was empty.
- **Server off.** The report is saved to a file in the review home, and sent at the next report or when the server starts. The agent's command still succeeds.
- **Cloud agents** can't reach the API. The server reads their stages and session names from the pushed `progress.json`. Notes and pictures from them have no way in yet.
- **Stage.** The latest update sets it. During the swap, a stage read from `progress.json` counts as an update, with its own time. A block is never read back from the file over one in the database.
- **Done.** Duncan accepts the feature on the page. For a project that uses Git, the server also sets it when the work is merged.
- **Git is an extra.** `projects.uses_git` turns on reading branches, commits, merges and cloud agents' files. Without it, everything else works.
- **The swap.** Both stay in step until the agents have changed over: the status command writes the files and sends the report, and the server reads `docs/roadmap.json` again whenever main changes. The feature "Agents use the database" changes the skills, commands and instructions together, then the files are no longer read.
- **Folders.** The server lists every clone and worktree it knows on this PC, from the configured folders, `git worktree list` and folders named in reports. It only reads. Unsaved and unpushed work is read from Git when shown, never stored, so an unknown folder can't look clean. For other computers it shows only what was reported. It warns when a branch is in two folders, or two sessions reported from one folder in the last day. A folder made again at the same path reuses its row.
- **Clean up** (a page of its own, later) offers a folder only when its branch is all on main, it has no unsaved files or unpushed commits, and no job, game or session uses it. Git is checked again at the moment of removal. Nothing is removed without Duncan.
- **A review** is an update of kind `review`, with its page attached. It may have no feature, when a play session covered several. Tables for its points, and links to several features, come when Duncan has a format.
- **Only the server opens the database,** with one connection. This PC's SQLite 3.43.1 has a rare fault with several writers in write-ahead mode.
- **What's new page.** Blockers first, then finished features (ready for review or done), since the last visit. A blocker stays until it is cleared. The rest go when Duncan presses Mark as read, so a refresh loses nothing. The menu shows how many are new.
- **A feature's commits** are listed from Git. The commit on an update is the code at that moment.
- **Where:** one file for all projects, set in the config. Default: the review home's `state` folder.

## Python or Go
Asked by Duncan on 2026-12-27. Two reviews. **Decided the same day: stay in Python for now, and convert later.** It is on the roadmap as `go-server`. To keep that cheap, agents use only `/api/v1`, and the tables are plain SQL.

**What there is:** 12 files, about 2,700 lines of code and 63 tests, using only Python's own library. The pages (`builds.js`, `roadmap.js`) don't change with the language. More than a third of the server's code is only for Git.

**Go is better at:** one program file, with the pages inside, for another PC or project. Mistakes found when building, not when running. A newer SQLite, without the write-ahead fault. Programs written now [keep building](https://go.dev/doc/go1compat) with later versions of Go.

**Go is worse at:**
- SQLite needs an outside package ([modernc.org/sqlite](https://pkg.go.dev/modernc.org/sqlite)). Python has it built in.
- Each change needs a build, and Go has to be installed (66 MB installer).
- [Virus scanners on Windows](https://go.dev/doc/faq) sometimes flag Go programs by mistake.
- Until the swap, the status rules exist twice, because cloud agents keep `feature.py`.

**No difference:** speed. Of 2.0 s to list the features, 0.02 s is Python.

**The conversion:** same pages, same addresses, same answers. Run both servers on the same data and compare every answer. Port the 63 tests. Cancelling a job has to end its child processes, which Go doesn't promise, so keep `taskkill /T`. Then the launcher starts the new program.

**Recommendation:** the first review said Python. It counted on agents sharing the Python rules for good, and on one PC. Decisions 6, 10 and 12 remove both. So convert now, before the database, or decide to stay for good: the planned work will make the server much bigger, and converting later costs more.

## Facts found
- Today each pulled branch has its own folder, `ShootScroll-review/branches/<slug>/`, so files and builds are separate, and one job runs at a time. All copies of the game share one `user://` folder, so settings carry over between branches.
- Clean up is one branch at a time, by hand (`Service.clean_up`). `art-pass` and `inventory-screen` are merged and still on the PC.
- The project is in at least 7 folders on this PC, including `Shoot-n-Scroll-Godot.worktrees/level-foundation`, where another agent works. The dashboard's page lists only features, not folders.
- The server gives its key to any local page or program that asks (`GET /api/review/token`), and accepts only 127.0.0.1.
