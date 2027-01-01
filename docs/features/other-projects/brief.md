# Brief: several game projects, and an easier dashboard to monitor

Working record for agents. Branch `feature/other-projects`. Session "Infra". Interview still open: see the end.

## Goals, in Duncan's words (2027-01-01)

1. "planned dashboard UX redesign": "a better easier to monitor UI"
2. "upgrade to work across multiple game projects": "make sure multiple project folders can be configured and tracked"
3. "We should only need some minor changes". "Let's scope this work appropriately"
4. "we can set up the server to monitor several game folders and track them in the database"
5. Earlier (2026-12-29): the server can look at documents from any project that is onboarded, and every page treats projects as first-class

## Decided by Duncan

| Topic | Decision | Not taken |
| --- | --- | --- |
| Games | New games, primarily but not necessarily all Godot. They don't exist yet and will be started in the same folder (`C:\Duncan\workspace`). Use a small simulated project during implementation | Tracking the old Unity projects |
| Showing projects | All together, with one filter that applies across all pages | One project at a time with a switcher |
| Adding a project | A Projects page: paste a folder, press Add, no restart | Editing a file or asking an agent |
| Work from an unlisted folder | Shown in a small group, view only, with an Add button | Ignoring it |

## Proposed by the agent, to confirm with Duncan

- Two parts, each useful alone: (1) the new layout on today's data, (2) several projects.
- The project list is kept in the work database on this PC. A project's commands stay in its own `tools/review.config.json`. A project without one is tracked, with its documents and statuses, and has no run buttons.
- Commands are plain commands. Godot is one project's setting, and a project without it can still run.
- Configs becomes a project of its own, "Dashboard and tools". Its work so far is stored as ShootScroll's and moves over, with a backup first.
- The same feature name can be used in two projects.
- Removing a project from the list only hides it. Nothing is deleted, in the folder or the database.
- The filter is remembered by the browser. Alerts and the "needs you" count always cover every project, and say when the filter hides some.
- The Projects page suggests Git folders beside the ones already listed.

## Later, not in this feature

Non-game projects and tools at work, other code hosts, projects where our files can't be added, the server in Go, phone access, chatting with sessions.

## Page problems to solve

See "Page problems found" in [the epic](../../epics/builds-dashboard.md#any-project-on-the-dashboard): one layout for a feature at every stage with its design always easy to find, one place for all that needs Duncan, Done folded away, no Pull and build on documents-only changes.

## Research (2027-01-01, one small scout pass)

- [Linear's Inbox](https://linear.app/docs/inbox): a default Priority tab separates what needs attention from other updates. Finished items are cleared by hand, with no archive.
- [GitHub's mobile agent list](https://github.blog/changelog/2026-07-08-github-mobile-improved-filters-and-sorting-for-copilot-sessions): filters for active, completed, needs attention and repository. [Sessions](https://docs.github.com/en/copilot/how-tos/use-copilot-agents/coding-agent/track-copilot-sessions) can be archived when stopped.
- [Vibe Kanban](https://vibekanban.com/docs/settings/projects-repositories): commands are set for each repository. Its hosted parts [shut down in 2026](https://vibekanban.com/blog/shutdown), and local work kept running.
- Not found: how any of them treats work from an unknown project, and user complaints with a link.

## Still to decide with Duncan

The layout of the first screen and of a feature's page, from the mockup board.
