# The dashboard

The dashboard is the local server in this repo: `tools/docs_server.py`, with its commands `tools/feature.py` and `tools/report.py`. It shows every project on its list, each read from its own folder. It is started for one of them, Shoot n Scroll unless you say otherwise, and you add the others on the **Projects** page ([how to add a project](add-a-project.md)). What is only true of that game is in [its page](https://github.com/NZguy/ShootScroll/blob/main/docs/remote-builds.md). "The project" below is the folder the server was started for, and "this repo" is Configs.

On a cloud computer, clone https://github.com/NZguy/Configs beside the project's repo first.

## The pages

The menu across the top has **Home**, **Builds**, **Board**, **Roadmap**, **Docs**, **Sessions** and **Projects**. The dashboard starts on **Home**. On a document the server shows, the same seven are under the button at the top left.

- The button at the top right is the project selector (**All projects**, or **2 of 5 projects**). It opens a list with a tick for each project and what needs you in it, a search box, **All**, **None** and, beside a name, **Only this one**. Projects that need you are first, then by name. The choice applies to every page and the browser remembers it. A project added later is ticked. A page says how much the filter hides, with **Show all projects**. The counts on the selector, the menu numbers and alerts always cover every project.
- A number on **Home** is what needs you: the same as **Needs you** on Home and in the Builds list when nothing is filtered. A number on **Sessions** counts sessions that need you. The tab title shows the Home number. A browser notification is sent for a new build you have not opened.
- The pages are laid out for a desktop screen and also work on a phone.

## Home

The start page, in three columns (one on a phone). Click a card or a line to open it.

| Part | Holds |
| --- | --- |
| **Needs you (N)** | Features that are ready for review, awaiting approval or blocked, and sessions that wait for you. A card shows the project, name, stage, how long ago, and **Question:** with what blocks it, or **You:** with what to do. Its button reads **Test and play** for ready work, else **Open** |
| **Not in your projects** | A folder that reports and is not listed, with **Add this folder** ([Projects](#projects)) |
| **Working now (N)** | Sessions at work. With a feature: its stage, **Next:** and, while building, the six delivery gates |
| **Next up on the roadmaps** | The next planned feature of each project, with its epic |
| **Finished lately** | The last 8 finished features. One with no date is left out. **All finished work (N)** opens the Done list on Builds |
| **Projects** | Each project with how many sessions are working and how much needs you, or **quiet**. The busiest 6, the rest folded |

## Board

A column for each stage, with one card for each feature: **Planned, next** (from the roadmaps), **Design**, **Building**, **Your review** and **Done**. **Parked and dropped (N)** is folded at the top, and long columns fold as **N more** or **N older**. A card shows the project, name and one line: the block, else **You:** with what to do, else the session working on it, else **Next:**. A card that needs you has a coloured border. The Board only shows. A click opens the card on Builds.

## Builds

The Builds page lists every feature being made or finished, one card each, whichever computer the work is on. The list is on the left and the feature you pick is on the right. On a phone the list and the feature are two screens, and **‹ All builds** goes back to the list.

Above both are **Refresh** (checks GitHub now), **Last checked**, **Turn on alerts** until you have answered it, and any error. A project that is still being read, or can't be, is named here.

### The list

| Group | Holds |
| --- | --- |
| Needs you | Work ready for review, work waiting for your approval, blocked work, and sessions that wait for you |
| In progress | Features being designed or built, on this PC or in the cloud. A published feature comes back here while the agent works on your notes |
| Finished lately | The last 3 finished features, with when. A feature's day is when it merged, else when its status was last set. One with neither is only under Done |
| Done | Every finished feature on main, newest first. It stays here after its branch is deleted. Closed until you open it |
| Small changes | Finished changes that belong to no feature. Closed until you open it |
| Parked and dropped | Stopped work that still has a branch. Closed until you open it |

Features of every listed project are in the same groups. A card shows the feature's name, project, stage or status, and how long ago the status was set. A dot means you have not opened it. **Looks good** means you pressed that button and the work has not changed since. Under **Needs you** it also says **Question:** with what blocks it, or **You:** with what to do. Under **In progress** it says **Next:** and, while building, shows a bar of the six delivery gates. A session's card reads **Session "name"** and **Waits for:**, and opens the Sessions page.

### One feature

From top to bottom:

1. The name, its chips, and **Session "name" · status set ... ago**. While it is building, the six delivery gates show under the name. Any warning about the feature comes next, and **Next:** with the agent's next step.
2. **Next step**, when something is needed from you. It says what, and holds the buttons to test and play it. When nothing is needed but there is something to run, the box is called **Test and play**. With neither there is no box.
3. **Documents**: one tile each for the design, acceptance page, brief and playtest notes that exist. The tile says where that copy is, and **Also ...** opens another copy. **Read the acceptance page here** shows it inside the page.
4. **Timeline**: when each stage started, with notes and pictures.
5. **Git details (branch, commits, folder)**, closed: branch, commits, folder, uncommitted files, host results badge, **Discard local copy** and **Delete branch on GitHub**.

The parts of **Next step** and **Test and play**, each only when it applies:

| Part | Holds |
| --- | --- |
| Already on this PC | Play and tests from the feature's own folder, with their results |
| Build, test and play on this PC | **Pull and build** and the buttons for the pulled copy. It is called **Or pull a separate copy** and closed when the folder above can be used |
| Run named tests | A picker for single tests in the pulled copy |
| Test results | The agent's own run and yours |
| Your review | With a pulled copy: **Playtested**, **Approved locally**, and notes with **Send notes**. A **Looks good** given for the folder before pulling shows there with **Take back “Looks good”**; it is not an approval of the pulled copy, and taking it back leaves the two boxes as they are. With the work only in a folder: **Looks good**, **Take back “Looks good”** and **Send notes** ([below](#try-work-that-isnt-published)) |
| Test and play on the latest main | For finished work. Beside a newer published version it is closed, as **Or test and play the version on main** |
| Job log | What the running or last job printed. Closed, except while a job for this feature runs or after it failed |

A button shows only when the project's settings name the command it runs. A project with no commands has no run buttons. Different projects can each run a job or a game at the same time.

A published change whose `review.json` names no acceptance test and no demo slice, such as one that only changes documents, has no **Pull and build** in the box. **Pull a copy anyway** is under **Git details**.

### A planned feature

A feature that is only on a roadmap has no row in the list. Open it from **Board**, or from **Next up on the roadmaps** on Home, and Builds shows its name, project, epic, stage and summary, a link to the epic's plan and to its record if there is one, and **Copy start prompt** when it is planned or parked. Nothing has been built, so there are no run buttons. Its address is `#builds/<project>/<name>`, which you can bookmark.

## Roadmap

The **Roadmap** page shows every epic with its features in order, done and planned together. With more than one project there is a column for each, headed by its name, and a project with a problem says it in its own column. Each epic shows how many are done and a **Plan** link. Each feature shows its number, name, summary and stage, **Planned, next** on the next one, **Local** or **Remote** for where its work is, and **Record** for its acceptance page. Click a name to open it in Builds, or else its record or plan. Work on no epic is under **Other work**. Press **Copy start prompt** on a planned or parked feature and paste it into any session to start it. The list comes from the project's `docs/roadmap.json` on its main. After it comes this repo's own [roadmap.json](roadmap.json), which holds the infrastructure features, as it is on disk. Then come the roadmaps named in `moreRoadmaps` in the project's `tools/review.config.json`. An infrastructure feature's status and record are read from this repo's `docs/features/`. To change a roadmap, ask an agent.

Each entry in `moreRoadmaps` is `{"path": "...", "pages": "https://..."}`. `path` is the roadmap file, absolute or from the project's folder, read from disk as it is now, not from Git. `pages` goes in front of each epic's `page` to make its link. A file that can't be read is named on the page, the other roadmaps still show, and the database keeps its epics as they were. A slug or epic id used twice is reported, and the first one wins, the project's own before the others. An entry that names this repo's roadmap, here or in another copy of this repo, is ignored.

## Docs

The **Docs** page lists the documents of every listed project: each `.html` and `.md` in its `docs/` folder, and its `README.md`. They are folders you can open, under the project's name when there is more than one. The box at the top searches all of them by file name, title or folder. A new file shows within a few seconds.

A project's documents open under `/projects/<key>/`, such as `/projects/my-game/docs/plan.html`, and those of the project the server was started for under `/docs/` as before. Nothing outside `docs/` and `README.md` is served that way, so a picture kept elsewhere doesn't load. The server also shows this repo's `docs/` and `README.md` under [/dashboard/](http://127.0.0.1:8000/dashboard/README.md), and the Docs page lists them with the first project's.

From a feature that is ready for review you rerun its tests on this PC and play its demo slice, from the folder it was made in. With a published branch you can also pull it into a folder of its own, and send playtest notes back. You merge to main, or ask the agent to, once you are happy with it.

Designs: [the dashboard](features/review-dashboard/design.html), [local builds](features/local-builds/design.html) and [one status](features/feature-status/design.html).

## Projects

The **Projects** page lists the projects and adds more. [Add a project](add-a-project.md) has the steps.

- **Add a project**: paste a folder's full path and press **Add**. The page says what it found, including every command a run button would run, and adds nothing until you press **Add** with the project's name. **Cancel** leaves it. The folder needs Git in it. It needs no GitHub copy.
- **Your projects**: a card each, with its name, **Last read**, its folder, **Commands** (or **none found: no run buttons**), **Code** (whether it has a GitHub copy) and **Now** (what needs you or is in progress), then **Open roadmap** and **Open Builds**. A problem with one project is shown on its card and never stops the others.
- **Not in your projects**: folders that sent a report with a `projectKey` no listed project has, in the last 30 days. Each shows the folder, when it last reported, **View only**, and **Add this folder**, which looks at it as above before adding. Its reports wait in the outbox and are stored once it is added. Only a folder with a settings file can show up here.
- **Remove from list** hides a project from every page, after asking. Nothing is deleted. **Removed from the list** holds them, each with **Add back**. The project the server was started for has no **Remove from list**.
- **What adding does** says what is read and written. **Adding a project trusts it:** its run buttons run the commands in its `tools/review.config.json`.

The server reads one project at a time in turns: every 10 seconds while you are using it or its agents are, otherwise every 5 minutes. A report or a button puts its project next, at once, and the page never waits for another project's read. The list is in the work database, so it needs one ([below](#the-work-database)). It is also written to `projects.json` beside the database, which is how the report commands find a project that has no `projectKey`.

## Set up once

1. Install Python 3.10 or newer, and check that `python` and `git` run in PowerShell.
2. Make sure the Godot console exe is known: either set `GODOT_BIN`, or keep it in `.runsettings` (the dashboard reads the same value as the integ CLI).
3. Make sure `git fetch` from the remote works without a prompt (Git Credential Manager remembers your sign-in), because the server runs hidden and never asks.
4. Start the server from this repo: `pwsh tools/docs-server.ps1 start`. It serves `Shoot-n-Scroll-Godot` beside `utils/` when this repo is at `utils/config`. For another folder, add `-Root <folder>`. If it was already running from before a change to the dashboard, run `pwsh tools/docs-server.ps1 restart -Root <folder>` instead (leave out `-Root` for the game), because `start` on a running server does nothing and keeps the old code. The server runs this repo as it is checked out, so keep that folder on main.
5. Open [http://127.0.0.1:8000/docs/](http://127.0.0.1:8000/docs/). It starts on **Home**.
6. Press **Turn on alerts** and allow notifications, so a new branch pops up while the page is open.

The settings are in the project's `tools/review.config.json`. The first time you open Builds, press **Set up review clone**. The dashboard keeps everything in its own folder beside the project, such as `..\ShootScroll-review\` (`reviewHome` in the config):

| Folder | Holds |
| --- | --- |
| `repo\` | The review clone: the dashboard's own clone of the project, made from its remote URL (or `remoteUrl` in the config) |
| `branches\<slug>\` | One folder per review branch you pulled, each a worktree of the review clone |
| `branches\_main\` | One copy of main, for the tests and demo slices of finished features |
| `state\` | The dashboard's state and job logs |

One clone per side: you and any local Claude Code session work in the project's folder (the dashboard only reads it, unless you press a button under **Already on this PC**), the dashboard works in its review clone, and cloud agents work in their own clones. They meet only on the remote, as `review/<slug>` branches, and you merge here.

## See work in progress

A feature appears as soon as its folder, `docs/features/<slug>/`, exists on this PC, before any commit. It is under **In progress**, or under **Needs you** when it is blocked or waits for your approval. The card shows its stage, its session and how many files are uncommitted. Open it for the delivery gates, the next step and its documents. The latest commits and uncommitted files are under **Git details**. The page updates every 5 seconds while you look at it. Work in progress never raises an alert.

- Work an agent pushed to `feature/<slug>` on GitHub shows here too, marked **Remote**, before it is published. Its documents open from the feature, and its commits are under **Git details**. A copy with newer work, on this PC or on GitHub, is the one shown.
- **Timeline** in the panel shows when each stage started and which session set it.
- **From Git** means the status says Approved, but code has changed since, so the page shows Building.
- **Status may be out of date** means the work is more than 30 minutes newer than the status (`statusStaleMinutes` in the config).
- When the feature says ready for review and its newest work is in a folder here, it moves to **Needs you**, published or not ([below](#try-work-that-isnt-published)). Publishing it later keeps the same row, with no second alert unless the commit changed. If this PC has commits that are not published yet, the row says how many, and **Git details** has an **On this PC** section.
- Ready work that the dashboard can't test or play is under **Needs you** too: another repo's work, or a feature with no folder it can use (the folder is gone, or has another branch checked out). It says to read its acceptance page and try it, and its button on Home reads **Open**.
- A stage marked **(guess)** means the feature has no usable `progress.json` ([how to set one](#for-agents-the-status-command)).
- "review/<slug> is someone else's work" means a branch with the same name was published from other work. The agent has to rename the local feature before publishing it.
- The dashboard looks in this repo and its git worktrees. It also looks in every folder on this computer that an agent has reported from, such as a separate clone. A new report shows at the next refresh.
  - A reported folder that is gone, is not a git repo, is inside the dashboard's own folder, or is on a network share is left out.
  - To include a clone that no agent reports from, add its folder to `localFolders` in `tools/review.config.json`, relative to the repo root, and restart the server.
  - `feature.py` lists only the project's folder, its worktrees and `localFolders`.
  - `localPrefix` is the start of the branch names it lists (`feature/`).

### Try work that isn't published

This PC comes first and GitHub second. A feature of this project that says ready for review, with its newest work in a folder here, needs no review branch to be tried.

- **Next step** has **Already on this PC**: the acceptance tests, the quick and full runs, the demo slice, play from the start, their results and the job log. **Documents** opens the design and acceptance pages.
- The folder's own `review.json` names the tests and demo slice. The folder must have `feature/<slug>` open. Uncommitted files are counted on the panel and on each result.
- **Your review** works here with no pull. **Send notes** adds your note to `docs/features/<slug>/playtest-notes.md` in that folder and commits nothing; the note doesn't count as an uncommitted file. Notes are refused while the folder is on its main branch. **Looks good** remembers that you are happy with the work as it is now, and ends when the work changes. Neither merges anything.
- A project with no GitHub copy has only this: there is nothing to pull or publish.
- When something is missing, the panel says what, in one sentence: no `review.json` or a broken one, no test or demo slice named, the branch not open in any folder, another project's work, newer work on GitHub, or work that is only on GitHub under `feature/` and not published. Of these, `tools/feature.py` gives the `review.json` ones, the branch not open (it checks only the folder it runs in) and a name taken by other work. Another project's work and work on GitHub only the panel can tell.
- Work still being built has no buttons.

### Other projects

A project on the [Projects](#projects) page has its own rows, jobs and roadmap column, and two projects may use the same feature name.

Apart from that, a folder an agent reported from, or one in `localFolders`, may hold another project that is not on the list. Its work shows on the same page, under the project the server was started for. Each row and its panel carry the project's name.

- A folder is this project when its `origin` names the same repository as this project's (https or ssh, any case), or its history shares commits with this project's main, however old the copy. It is compared with this project's main. The address finds a shallow copy, which may show no shared commit.
- Any other repo is compared with its own main: its local `main` and `origin/main` together, or the branch `origin/HEAD` names when it has neither. Work finished there is not listed, and does not move to Done. Unfinished and uncommitted work is listed.
- A repo with no main lists only its uncommitted work. If it has `feature/` branches, the page says so.
- The name is `projectName` from that repo's `tools/review.config.json`, else the repository name from its `origin` address, else its folder name. A setting or repository name that equals this project's name is skipped. The address itself is never shown.
- One feature name in two of these is not allowed. This project wins, whether the name is used on main, on a review branch, on a `feature/` branch on GitHub or in a folder here. The page names both projects and the folder left out. Rename the feature there. Between two other projects, the one whose name sorts first wins.
- The work database is not split by project. It takes the other project's status files as this project's, as before.

## Sessions

The **Sessions** page says how long ago the list was read. The server asks Claude for its list of sessions every 10 seconds (`claude agents --json`) and shows them in four groups:

| Group | Holds |
| --- | --- |
| Needs you | Sessions blocked on a question or a permission, the longest wait first |
| Finished | Sessions whose turn ended and that you haven't marked seen, the newest first. One that was shut down since says **Not running**, and stays until you press **Mark seen**, or for 7 days |
| Working | Sessions at work |
| Idle | The rest. A state the dashboard doesn't know shows here as **New state** |

- Each row has the session's name, its project (from the feature it reported on, else from the folder it works in), state and for how long, what it waits for, and the feature it last reported on with that feature's next step. A session says **No feature** until it runs `tools/feature.py` or `tools/report.py`. Agents have no other step.
- **at least** means the dashboard didn't see the state begin: the session was already in it, or nothing was read for over 30 seconds. A turn that starts and ends between two reads doesn't count as Finished.
- A feature's card in Builds says whether its session needs you, is finished or is working.
- **Needs you** counts on **Sessions** in the menu, is part of the Home number and the tab title, and sends a browser notification (**Turn on alerts** in Builds). A dashboard tab has to be open. An alert takes up to about 20 seconds, or a minute or more when the tab is hidden.
- When the list can't be read, the page says why and shows no state, and a `?` takes the place of the count.
- The program is the desktop app's own `claude.exe`, found on every read. To use another, set `claudeCommand` in `tools/review.config.json` to a list such as `["C:/path/claude.exe"]`. `[]` turns reading off.
- Nothing about a conversation is read or stored. The times and Finished marks are in `sessions.json` in the work folder; if that file is lost, only they are. Without a work folder they are kept in memory.

Design: [live agent status](features/live-agent-status/design.html).

## Review a branch

1. A new build shows a number on **Home** in the menu, a count in the tab title and a browser notification. Work on this PC shows at the next refresh. The server checks GitHub for new branches every 3 minutes; **Refresh** checks now.
2. Pick the build under **Needs you**. For a published branch, **Test results** has the run on the agent's machine, and **Git details** has its commits and how far it is ahead of and behind main. Nothing from the branch has run yet.
3. The build, test and play controls are in **Next step**, above the documents, for published, in-progress and finished features alike. **Already on this PC** shows when the feature's branch is open in a folder here and that folder has the published commit, either as its latest or with newer commits on top. Play and test it there, with no pull. It runs the folder as it is, uncommitted files and newer commits included, and the box says how many of each. The tests and demo slice come from the folder's own `review.json` when it can be read. The dashboard imports and builds first, which takes seconds when nothing changed and is how it knows the folder is built. Play goes ahead even if an agent saved a file meanwhile. Tests stop if the folder changed during the build, and are marked if it changed while they ran. Each result says which commit and folder it came from, and shows **Includes unpublished changes** when that was more than the published version. A folder that is behind the published commit, has diverged from it or is on another branch is not offered. This works for every folder listed under [See work in progress](#see-work-in-progress), reported clones included. To send notes or tick **Playtested**, or to test exactly what was published, pull a copy.
4. Otherwise press **Pull and build**. When the folder here can be used, it is under **Or pull a separate copy**, closed until you open it. This makes the branch folder, imports assets, builds, and reads the list of tests. The log shows each step. While a job runs, or after one fails, **Job log** is open under the buttons.
5. Press **Run acceptance integs** to rerun the feature's own tests here. **Run quick** and **Run full** run the other suites. **Run named tests** opens a picker: the branch's acceptance tests come first, then the rest grouped by suite (quick, full, legacy, manual only), each with its description. Filter by name or description, tick a group's Select all, and press **Run selected**. Manual-only tests never end by themselves, so Select all leaves them out; tick one on its own if you want to drive it. One job runs at a time, and **Cancel** stops it.
6. Press **Play demo slice** to start in the feature's demo slice, or **Play from the start** for the normal start in the Hub.
7. Write playtest notes and press **Send notes**. They are committed to `docs/features/<slug>/playtest-notes.md` on the review branch and pushed, so the next round of work reads them.
8. Tick **Playtested**, and **Approved locally** when you are happy. These only record your status.
9. Merge it yourself, or ask the agent to, for example `git merge --no-ff origin/review/<slug>` on main, then push. Use the merge description at the end of the feature's acceptance page as the merge message or pull request text.
10. Once main holds every commit of the branch, it shows **Done** and moves into the **Done** group at the bottom of the list, where it no longer raises alerts. Open it and press **Clean up**: after you type its name, it removes the branch folder and deletes the branch on GitHub. It checks GitHub again first, refuses if the branch has moved since, and stops and lists the files or commits if the folder holds work that is not on main. The feature's record stays in `docs/features/<slug>/`, readable on the Docs page.
11. **Discard local copy** removes the branch folder. **Delete branch on GitHub** removes the branch for everyone and asks you to type its name first.

## Open, test or play a finished feature

The **Done** group lists every feature with an acceptance page on main, whether or not its branch still exists. When a new round of work starts on a feature, it moves back to **In progress** or **Needs you**, and keeps everything below. Open one for:

- **Documents:** its acceptance page, design and brief.
- **Run integ tests:** runs the tests named in its `review.json` on the latest main, so you can see that it still works. The last result stays, and says so when main has moved since.
- **Play demo slice:** starts the game in its demo slice, also on the latest main.

The first press after main has moved also builds main, which takes longer. This happens in the dashboard's own copy of main (`branches\_main\`), never in this repo. Main is the record of what is finished: a feature needs its `acceptance.html` and `review.json` there. A row that says **Branch only, no feature page** is a merged branch with no feature of its own, and goes away with Clean up.

## Safety rules

- The server never changes a file Git tracks in this repo or in another folder it looks in. Only the buttons under **Already on this PC** build and run in the feature's folder, which may be a reported clone. That writes to folders Git ignores, such as `.godot/` and `TestResults/`. Godot's import can also add `.uid` or `.import` files beside new scripts and assets. Everything else only reads. It reads the project's docs, its `.runsettings` for Godot and its remote URL, and lists work in progress with git commands that only read (`tools/review/local.py` refuses any other). Those take no lock, so they can't block a commit, and they start no other program. The one exception is a custom git filter. One set up in any folder the dashboard looks in, reported folders included, runs at each refresh. This repo has none. Git LFS is turned off for these reads, so in a folder that uses LFS an unchanged file can count as uncommitted. Every fetch, branch folder and commit happens in the review clone, so you and any local agent can keep working here on any branch.
- Code runs only when you press Pull and build, a Run button or a Play button.
- If a branch folder has uncommitted changes, Pull, Discard and Send notes stop and list the files. Commit them or throw them away (which asks first) under **Your review**.
- If the agent pushes again, the branch shows **Updated** and your local results show as stale. Pull again keeps commits you made in the branch folder, such as notes, and re-applies them on top.
- Pushes are never forced. If a notes push is refused, the note stays committed in the branch folder and the page offers **Retry sending**.
- The server answers only on 127.0.0.1, and every button needs a token that other websites can't get.

## Statuses

| Status | Meaning |
| --- | --- |
| New | Not pulled yet |
| Updated | The branch moved since you pulled it |
| Built | Pulled and built, no local acceptance run yet |
| Tests passed | The last local acceptance run passed on this version |
| Build failed, Tests failed | See the job log |
| Playtested, Approved locally | Your own marks |
| Gone | Deleted on the remote; your local copy is still there |
| Invalid | Its `review.json` is missing or broken, so nothing can run. A branch already merged into main shows Done instead |
| Interrupted | The server stopped while a job ran |
| Done | Every commit on the branch is on main, with or without a `review.json`. A squash or rebase merge is not detected, so merge with a merge commit or a fast-forward (on GitHub, "Create a merge commit") |

The host badge (**Host passed**, **Host failed**, **No host results**) shows the agent's own run.

## For agents: the status command

One command sets a feature's status, at every step, on this PC and on a cloud computer. It needs only Python and git, not the server. On Linux use `python3`.

It works on the project of the git folder you run it in, else the current folder. `--root <folder>` names another. From a project's folder or any of its worktrees, run `python C:/Duncan/workspace/utils/config/tools/feature.py`, or on a cloud computer `python ../Configs/tools/feature.py`. For work on the dashboard itself, run `python tools/feature.py --root . ...` from this repo. Below, `<config>` is the path to this repo.

```powershell
python <config>/tools/feature.py                                          # every feature and its status
python <config>/tools/feature.py enemy-hearing                                     # show one feature, changing nothing
python <config>/tools/feature.py enemy-hearing designing --session "Stealth session"
python <config>/tools/feature.py enemy-hearing building --gate 2 --next "Fix the demo run" --session "Stealth session"
python <config>/tools/feature.py enemy-hearing --blocked "Needs new art"
```

| Stage | Set it when |
| --- | --- |
| `designing` | Work on the design starts, before any research |
| `awaiting-approval` | The user is asked to look at the design |
| `approved` | The user approves it. It can then be handed to an implementation agent, when the user decides |
| `building` | Work starts, again as each gate passes, and when you start on the user's notes |
| `ready-for-review` | Gate 5 has passed, and the work is committed on `feature/<slug>` with `acceptance.html` and `review.json` |
| `parked`, `dropped` | The user decides to stop. Needs `--reason` |

| Option | Use |
| --- | --- |
| `--gate N` | Gates passed, 0 to 5: Ready, Built, Proven, Reviewed, Documented. With 2 passed, the work is shown as on gate 3 |
| `--next "..."` | The next step, up to 200 characters |
| `--session "..."` | This session's name. Needed whenever the stage changes |
| `--blocked "..."` | Work can't continue, and why. The stage stays. Setting a stage clears it. On this PC it is kept in the work database only. On a cloud computer it goes in `progress.json` |
| `--title "..."` | Its name. Needed the first time for a feature that isn't on the roadmap |
| `--small-change` | A change that belongs to no feature. A change to a feature uses that feature's name instead |

- It writes `docs/features/<slug>/progress.json`, and tells the dashboard. Commit that file with the work. On a cloud computer, push `feature/<slug>` after each change, because that is how it reaches the dashboard.
- Setting `ready-for-review` is refused, and nothing is saved or reported, when `acceptance.html` or `review.json` is missing or `review.json` can't be used. It also says at once what else would get in the way: a folder that doesn't have `feature/<slug>` open, a `review/<slug>` branch that holds other work under the same name, or uncommitted files (its own `progress.json` doesn't count). These are warnings: the status is still saved and reported, and the exit code is 0. An empty `acceptanceTests` list with no demo slice is fine for a change with nothing to run, so it is a note. When nothing is wrong it says the feature can be tried from this folder on Builds. It goes by the branches git has in this folder, fetching nothing, and says nothing of the kind when the review branch has work this folder lacks.
- With only a name, it shows the status and the newest 5 updates. It writes no file and sends no report. With the dashboard off, or on a cloud computer, the updates come from the history in `progress.json`.
- A mistake changes nothing and says what to do.
- Planned and done are never set. A feature is planned when it is on the project's roadmap or one of the others, and done when it is merged with its `acceptance.html` and `review.json`.
- Use one slug for the branch, the folder, `review.json` and the status.
- The rules for which copy and stage are shown are in `tools/review/status.py`.

## For agents: tell the dashboard what happened

A note says what changed or what you found, with up to 4 pictures. It shows on the feature's timeline in Builds within seconds. Nothing has to be committed.

```powershell
python <config>/tools/report.py enemy-hearing --note "Guards now turn towards footsteps" --picture shot.png --caption "Guard turning"
```

**When.** One note for each round, when it is published for review. The conversation the user talks to sends it, as it presents the round. No other agent sends one, including the builder that publishes: it tells the agent that started it. Before that, only for a finding that changes the approved design, sent by the same conversation. Send no progress notes: stage changes and gates already show on the timeline.

**What it says**, in plain words and up to 1,000 characters:

1. What is different now.
2. What to look at first, with a picture if it can be seen.
3. What you need from the user, if anything. If work can't go on without it, use `feature.py --blocked` instead.

- Pictures are PNG, JPG or WebP, up to 10 MB each.
- Stage changes and blocks go through `tools/feature.py`, which reports them by itself.
- With several pictures, give the captions in the same order.
- "Saved for later" is fine: the dashboard is off, and stores the report when it starts.
- It works only on the PC that runs the dashboard. A cloud agent's stage changes and blocks still arrive through Git.

## The work database

The dashboard's server keeps every stage change, note, picture and block in one SQLite file. It also reads in the roadmap and the status files, so earlier work and cloud work is there. Only the server opens the file. The commands send it reports.

Everything is in `C:\Users\<you>\.agent-work\`, outside every project:

| Path | What it is |
| --- | --- |
| `work.db` | The database. Its tables are in `tools/work/schema.sql` |
| `pictures\` | The pictures, named by their contents. Not in the backups |
| `outbox\` | Reports that wait for the dashboard |
| `outbox\refused\` | Reports it could not store. Each file says why, and Builds shows how many there are. Delete one once you have read it |
| `backups\` | One copy a day, the newest 14 |
| `server.json` | The port the commands use |
| `projects.json` | The listed projects and their folders, which the commands read |
| `sessions.json` | When each session on the [Sessions](#sessions) page changed state, and which finished ones you haven't seen. Not in the backups |

**Put a backup back**

1. Run `pwsh tools/docs-server.ps1 stop`, from this repo.
2. In `.agent-work`, rename `work.db`, so it isn't lost.
3. Copy the newest file from `backups` there, and name it `work.db`.
4. Run `pwsh tools/docs-server.ps1 start`. The stages since that backup are read in again from the status files. Notes and blocks since then are lost.

**Trials.** Only the server on port 8000 uses that folder. On another port, the server has no database unless `AGENT_WORK_HOME` names a folder for it. Set the same variable for the commands that should report to it.

**Several projects** share this database, each under its own key: its `projectKey`, or one made from its folder's name when it is added. See [Projects](#projects).

| Address | Gives |
| --- | --- |
| `POST /api/v1/projects/<key>/reports` | Stores one report. The commands use it |
| `GET /api/v1/projects/<key>/roadmap` | Epics in order, their features, and where each stands |
| `GET /api/v1/projects/<key>/features/<slug>` | One feature with its updates, sessions, folders and pictures |
| `GET /api/v1/pictures/<file>` | One picture |
| `GET /api/v1/sessions` | The sessions on this PC. Needs no database |
| `POST /api/v1/sessions/seen` | Marks a finished session seen, as `{"id", "since"}` |

## For agents: ready for review, then publishing

Ready for review means committed on `feature/<slug>` with `acceptance.html` and `review.json`. Then run `python <config>/tools/feature.py <slug> ready-for-review`, and it can be tried from Builds at once on this PC. The command refuses without those two files, or with a `review.json` it can't use. Pushing to `review/<slug>` comes after, as the copy on GitHub and for cloud agents, whose work can only be tried that way. It needs no approval from the user. If the push fails or isn't possible, the feature stays ready for review and the agent says so.

After the delivery gates pass, an agent (in the cloud or on this PC):

1. Writes `docs/features/<slug>/review.json` and `docs/features/<slug>/review/host-results.json` (format below), beside `acceptance.html`.
2. Commits them on `feature/<slug>`.
3. Runs `python <config>/tools/feature.py <slug> ready-for-review`, and commits the `progress.json` it writes.
4. Pushes with `git push origin feature/<slug>:review/<slug>`. Merge to main only when the user asks.

`review.json`:

```json
{
  "schema": 1,
  "slug": "weapon-bench",
  "title": "Weapon bench and inventory",
  "acceptancePage": "docs/features/weapon-bench/acceptance.html",
  "acceptanceTests": ["demo_slice_route", "inventory_and_bench", "demo_slice_play"],
  "demoSlice": { "room": "res://Scenes/Rooms/BreachCompound.tscn", "entry": "from_hub" },
  "publisher": { "kind": "remote", "session": "Duet: weapon bench" },
  "host": { "commit": "3bc0bec", "ranAt": "2026-12-26T23:00:00Z", "results": "docs/features/weapon-bench/review/host-results.json" }
}
```

- `slug` matches the branch name: lower-case letters, digits and hyphens.
- `acceptanceTests` are names from `dotnet run --project tools/Integ -- list`. Leave the list empty for work that doesn't touch the game, such as a tool.
- `demoSlice` is optional. `room` is a `res://Scenes/` scene and `entry` a `RoomEntry` id in it. The game reads them as `--start-room` and `--start-entry` in debug builds.
- `publisher` says who published the branch: `kind` is `local` for a session on this PC or `remote` for a cloud session, and `session` is that session's name or ID (letters, digits, spaces and `. _ : -`, up to 80). The dashboard shows it on the branch. Older manifests without it still load.
- One feature, one branch. If two sessions need to publish the same feature, each uses its own slug, such as `weapon-bench-cloud`, since a review branch is never force-pushed.
- Paths stay inside `docs/features/<slug>/`.

`host-results.json` copies `scenario`, `passed`, `ticks` and `failures` from each scenario's `result.json`, plus any `ERROR:` or `SCRIPT ERROR` lines in `errors`:

```json
{ "tests": [ { "scenario": "demo_slice_play", "passed": true, "ticks": 5321, "failures": [] } ], "errors": [] }
```

## Tests

The server (`tools/review/`) has its own Python tests. They need Python 3.10 or newer and git, but not Godot or .NET: a stub (`tools/review/tests/stub.py`) stands in for both.

```powershell
python -m unittest discover -s tools/review/tests -t tools
```

| Test | What it checks |
| --- | --- |
| `test_api_contract.py` | Every address the server answers and the shape of every answer, kept as a list in the test. Changes only add. A new address or field is recorded there in the same commit; `API_CONTRACT_PRINT=1` prints the new shapes |
| `test_projects.py` | Several projects: reading a project with no GitHub copy from its own folder, an existing database, adding and what is refused, documents, unlisted folders, sessions' projects, two games from add to run, no commands, no commits, gaining a GitHub copy, hiding and adding back, the same feature name in two, two projects in subfolders of one repo, the first project never removed, review home clashes, twelve projects being read without a page waiting, buttons following a job and a game ending, notes and Looks good, and the report commands finding a folder's key |
| `test_builds_page.py` | `builds.js` on a stand-in page in Node, skipped without it (`builds_panel.js`): a panel's buttons, both steps of Discard included, act on the project they were drawn for; the last feature's panel goes at once; no redraw replaces a button while the pointer is down; a sent note leaves the box; the Projects page follows the selector and keeps its fold open; a pulled copy offers Take back; ready work that can't be tried counts as needing you on every page |
| `test_end_to_end` | The whole flow through the real HTTP API against throwaway git repos: a pushed branch appears within one poll; pull, build, the test runs and both Play buttons run the configured commands with the right arguments; notes reach the remote branch; ahead and behind counts; an updated branch keeps local commits on pull; discard and delete-remote |
| `test_security` | Wrong token, Origin, Host or content type are refused on every POST and run nothing; branch files carry a sandbox CSP; traversal paths are refused; the token is never saved |
| `test_manifest_rules`, `test_invalid_branch_runs_nothing` | Every `review.json` rule, reserved Windows names, and that an invalid branch can't run |
| `test_one_job_at_a_time_and_cancel_ends_the_tree` | A second job gets busy; Cancel ends the job and its child process |
| `test_edge_cases` | Refresh, build failure and its log, a running game blocking pull and discard, a deleted branch shown as Gone, a refused notes push kept for retry, an unreachable remote, a job interrupted by a restart |
| `test_setup_makes_the_review_clone_beside_the_main_one` | Before setup nothing can run; Set up review clone makes the review clone; the main clone's refs never change |
| `MergedBranchTests` | A branch merged into main shows as Done; Clean up needs the typed name, refuses an unmerged branch or uncommitted work, and removes the folder and the remote branch; new commits after a merge make it unmerged again |
| `ReviewFixTests`, `ReviewRoundTwoTests`, `ReviewCloneSafetyTests` | Cases found in code review: the real `list` output, unpushed commits kept on discard and pull, notes rebased onto new code not marked built, private-folder path variants, the main clone's remote URL (quoted, from a worktree, bad bytes), a failed clone set up again, an inherited `GIT_DIR` ignored |
| `LocalBuildsTests` | Work in the main folder: one row from design to merge, reads that change nothing and start neither a file monitor nor Git LFS, every `progress.json` rule, commits, worktrees and extra folders, merged and newer work, merged features listed from main with their documents, tests and demo slice, a branch name Windows can't use, the same slug used for different work, and files served only from the feature's folder |
| `test_a_published_feature_already_here_needs_no_pull`, `test_a_folder_that_changes_during_…`, `test_an_old_result_never_counts_for_a_run_here`, `test_the_pulled_copy_and_the_folder_here_stay_apart`, `test_a_cloud_feature_still_needs_a_pull`, `test_files_saved_during_the_build_do_not_stop_play` | Test and play in the feature's own folder: the import, build and test order, a failed build, one game at a time, uncommitted files and newer commits (counted and recorded on the result), the folder's own `review.json`, refusals when the folder is behind, diverged or on another branch, edits during the build or the tests (including a second edit to a changed file), Godot's generated files, old results, a pulled copy kept apart, and that a cloud feature is unchanged |
| `ReadyHereTests` | Ready work that was never pushed: the whole case of one feature (row, alert, tests, demo slice, acceptance page), publishing it later, each reason why the buttons can't work, refusals for another project's folder and a folder that changes after the press, and that `tools/feature.py` warns with the same sentences |
| `test_every_page_has_the_menu` | Every page the server opens has the menu once, embedded pages have none, and agents still read plain Markdown |
| `RecordTests` | This repo's real `docs/`, or another project's ([below](#another-projects-records)): every finished feature has a valid `review.json`, is on a roadmap or a small change, and no longer says it waits for review; the epic pages have the same names and order as `roadmap.json`. Test names and demo rooms are checked in a project with `tools/Integ/Registry.cs` |
| `test_own_repo.py` | What `/dashboard/` serves and refuses, the own roadmap and records on another project, an old `moreRoadmaps` entry, older branches that still hold moved records, and the commands' default project |
| `test_status.py` | The rules for which status is shown, the status file and roadmap formats, every option and mistake of `tools/feature.py`, and that showing one feature changes nothing. Needs no server |
| `OneStatusTests` | One feature from planned to done, with the real command, git and server: the Roadmap and Builds agree at each step |
| `RemoteWorkTests`, `StaleStatusTests`, `RoadmapTests` | Work pushed to `feature/<slug>`, the newest copy, statuses corrected from Git or marked out of date, start prompts, small changes, parked work, a broken roadmap, roadmaps in other folders (order, page links, a missing or broken file, names used twice, the database), and that reading changes nothing in the main folder |
| `StoreTests` | The work database's rules: a report and a status file that tell of the same change, late reports in every order, wrong reports, done, backups, and a file that can't be opened |
| `ReportCommandTests` | `report.py` and `feature.py` with the dashboard on, off, and not answering; a project without Git |
| `ReadInTests` | Blocks on this PC and from the cloud, the real `docs/` read in twice, several folders, and the time of a merge |
| `ReportedFolderTests` | Builds looks in the folders agents report from: a separate clone shows after its report, folders from elsewhere or unusable ones add nothing, a repo is scanned once, a database that can't be read, and test and play in a reported clone |
| `SeveralProjectsTests` | Other projects on the same page: each repo is compared with its own main (local, origin's or origin's default branch), an old or shallow copy of this project with the dashboard's, a bare repo, a repo or worktree that fails hiding nothing else, no main at all, where the project's name comes from and that no address leaks, and one feature name in two projects |
| `WorkEndToEndTests` | One feature from planned to done through both commands and `/api/v1`; protection of the addresses; a damaged database; a trial that never uses the real one |
| `SourceTests` (`test_sessions.py`) | Finding `claude.exe` after a version change, mapping its list to states, failed and slow reads, and that stopping ends a slow read |
| `StateTests` | The Sessions state rules with a fake clock: times, Finished, Mark seen, gaps, leaving and returning, 7 days, a restart, a damaged `sessions.json`, group order |
| `SessionsEndToEndTests` | The real server with the stub as `claude.exe`: a session through working, needs you, finished and seen, a restart, leaving, the guards on both routes, failed reads, reads that never overlap, and a dashboard without a database |
| `test_branch_safety` | The main clone's branch, HEAD, uncommitted work, refs and worktrees are untouched; uncommitted work in a branch folder blocks pull, discard and notes; a branch checked out elsewhere is refused; pushes never force |

### Page check

After a change to `docs/review/` or the Builds routes, check the page in a real browser. This starts it on a throwaway repo with ready features (one never pushed), two in progress and one done. It has its own work database. It prints the address, the folder and a command that sends a report, and removes everything when you press Enter.

```powershell
python tools/review/tests/page_demo.py
```

1. The top menu has Home, Builds, Board, Roadmap, Docs, Sessions and Projects. The groups are Needs you and In progress, and Done (1), closed, whose branch is already deleted. Open Crouch and hide: the number on Home goes down. Its panel shows the name, Next step, Documents, Timeline and Git details, in that order.
2. Open Enemy hearing. Its card is under Needs you, reads "gate 4 of 6" and asks the question. Both document tiles open, and Next step has the question and no buttons. Its timeline has two stage changes, a note and a picture that opens. Run the printed command: the note appears within a few seconds, without a reload.
3. Open Crouch and hide, press Pull and build, and type in the playtest notes. Wait for two refreshes (10 seconds). The text, cursor and scroll position stay.
4. While the note is unsent, push a commit to `review/crouch` from the `agent` folder beside the printed one. The status changes to Updated, and the text and cursor still stay.
5. In the printed folder, run `git push origin feature/enemy-hearing:review/enemy-hearing`. The number on Home counts it. It shows as Invalid, because the sample has no `review.json`.
6. Open Old round under Done. Its document tiles open. Press Run integ tests: main is built, then the result shows. Press Play demo slice: the page says the game is running (a stand-in that ends by itself).
7. In the browser's network log, `api/review/builds` is requested every 5 seconds while the page is visible, and every 30 seconds while it is hidden.
8. Make the window about 390 wide. Nothing scrolls sideways, the list and a feature are two screens, and All builds goes back.
9. Stop it, and start it again with `--damaged`. Builds says that the database can't be opened, and lists the same features.

### Several projects demo

Made-up projects and sessions for trying several projects. It has its own work database and folders, on a free port, and removes them when you press Enter. It prints the folder to add.

```powershell
python tools/review/tests/projects_demo.py
```

1. Open **Projects**. Paste the printed folder, press **Add**, read the commands, and add Tiny Farm. Under **Not in your projects**, add jam-test with **Add this folder**.
2. On **Builds**, press a play button on Barn door, then on Crop growth. Both games run at once.
3. On Barn door, send a note and press **Looks good**. Its card says **Looks good**.
4. Open First customers: Moon Diner has no commands, so there are no run buttons.
5. **Roadmap** has a column for each project.
6. Open the selector at the top right and press **Only this one** beside Tiny Farm. Each page shows only it and says what it hides. Reload: the choice stays. Press **All**.
7. On **Docs**, type `farm`: documents of more than one project are found. On **Sessions**, the made-up sessions show their projects.
8. Back on **Projects**, remove Tiny Farm and add it back.
9. Open **Home** and **Board**. The number on Home equals **Needs you (N)**. A Board card opens on **Builds**, and Market day, which is only on a roadmap, opens with **Copy start prompt**.

### Sessions demo

After a change to `docs/review/sessions.js` or the alerts in `builds.js`, run this and check the page in a browser. It uses throwaway folders and the stub in place of `claude.exe`, prints the address, and moves one step each time you press Enter.

```powershell
python tools/review/tests/sessions_demo.py
```

Turn on alerts in Builds first. It starts with a count of 2 in the tab title: one build and one session that need you.

1. A working session asks for a permission: count 3 and a notification.
2. It finishes: count 2.
3. It leaves the list: still under Finished, **Not running**.
4. The list can't be read: count `1?`, no rows, no marks in Builds.
5. It comes back: count 2, no new notification.
6. The server stops answering: the page says it can't read the list after about 40 seconds.

Opening the new build clears its dot. The counts stay, because it still needs you.

### Another project's records

```powershell
$env:RECORDS_ROOT = 'C:/Duncan/workspace/Shoot-n-Scroll-Godot'
python -m unittest discover -s tools/review/tests -t tools -k RecordTests
Remove-Item Env:RECORDS_ROOT
```
