# Brief: one status for every feature

Item 1 of the [Builds dashboard epic](https://github.com/NZguy/Configs/blob/main/docs/epics/builds-dashboard.md). Decided with Duncan on 2026-12-26. A record for agents; the design page is `design.html`.

**Request:** one status for every feature, from planned to accepted and merged, shown on the dashboard. Leave room for live agent status and a SQL database.

## Decided by Duncan

| Topic | Decision |
| --- | --- |
| Where status lives | One file per feature (`progress.json`) plus Git. The status tables in `tracking.md` and `backlog.md` go away. A SQL database can be filled from this later |
| Accepted | Asking for a merge means accepting. One last stage, **Done**, with its date. Duncan first does a local approval test, after the unit and integ tests |
| Planned features | A separate **Roadmap** view, a third menu item beside Docs and Builds: each epic from first to last feature, done and planned together |
| Roadmap actions | View, plus **Copy start prompt** on a planned feature. Reordering, adding and dropping are done by asking an agent. The server never writes to the main folder |
| Stale status | Asked to choose between options, Duncan answered: "but I'd like to make sure that we update our skills so that they interact with the dashboard and write status updates in a consistent way. That's also simple." Read as: the recommended option (correct what Git proves, flag the rest after 30 minutes), and the skills must be updated too. Approved with the design |
| Cloud work | Every unmerged `feature/<slug>` branch on GitHub shows under In progress, view only, marked Remote, with or without a progress file |
| Stopped work | Blocked is a mark with a reason on top of the stage. Parked (later) and Dropped (never) are stages that need a reason, and stay on the roadmap greyed out |
| Writing status | One short command, used by every skill at each step. "We can replace it with a SQL backend in the future as well." |
| Small changes | Usually part of a feature and recorded there. One that belongs to no feature has its own record, marked as a small change; once done it goes in a folded list and stays off the roadmap |
| History | Date and session for each stage change, in the feature's file |

## Filled in by the agent, approved with the design on 2026-12-26

- Done is worked out from Git and never written.
- The order and the one-line summaries of planned work live in `docs/roadmap.json`, read from main.
- The command also lists every feature, for agents that can't open the dashboard.
- After notes, a feature shows Building again until it is republished.
- Six skills change: feature-design, feature-delivery, small-change, playtest-iterate, orchestrate and catch-up. Cloud agents push their feature branch after each status change.
- Status labels are removed from the design and acceptance templates, because they are another copy.
- Which finished items count as small changes: the menu on every page, and One dashboard, matching records.

## Out of scope

Live agent status, hooks, the SQL database, editing on the Roadmap page, squash merges, and a version for other projects.

## Research

- Two-way sync between files and a database lost and reopened work in Beads ([#6562](https://github.com/gastownhall/beads/issues/6562), [#3931](https://github.com/gastownhall/beads/issues/3931)). Fossil derives its SQL tables one way and can [rebuild them](https://fossil-scm.org/home/doc/tip/www/fossil-is-not-relational.md).
- Backlog.md reads branches and worktrees and shows one version of each task ([docs](https://github.com/MrLesk/Backlog.md/blob/main/CLI-INSTRUCTIONS.md)). Agents still left finished work marked In Progress ([#914](https://github.com/MrLesk/Backlog.md/issues/914)).
- GitHub shows blocked as a [dependency mark](https://docs.github.com/en/issues/tracking-your-work-with-issues/using-issues/creating-issue-dependencies), not a stage.
- Python's proposals keep accepted and final apart, and shipped ones [stayed at Accepted](https://discuss.python.org/t/multiple-released-peps-have-status-accepted-not-final/20776).
- Committed generated tables conflict when several branches change them ([example](https://github.com/StudentSuite/awesome-study-resources/issues/461), a small project).

Not confirmed: how Linear keeps history, and how OpenSpec, Spec Kit, Kiro and Task Master show planned work without a folder.
