# Brief: several game projects, and an easier dashboard to monitor

Working record for agents. Branch `feature/other-projects`. Session "Infra". The interview is done. The design comes next.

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
- ~~Configs becomes a project of its own.~~ Put off; see "Changed after the design review".
- The same feature name can be used in two projects.
- Removing a project from the list only hides it. Nothing is deleted, in the folder or the database.
- The filter is remembered by the browser. Alerts and the "needs you" count always cover every project, and say when the filter hides some.
- ~~The Projects page suggests Git folders beside the ones already listed.~~ Put off; see below.

## Later, not in this feature

Non-game projects and tools at work, other code hosts, projects where our files can't be added, the server in Go, phone access, chatting with sessions.

## Page problems to solve

See "Page problems found" in [the epic](../../epics/builds-dashboard.md#any-project-on-the-dashboard): one layout for a feature at every stage with its design always easy to find, one place for all that needs Duncan, Done folded away, no Pull and build on documents-only changes.

## Research (2027-01-01, one small scout pass)

- [Linear's Inbox](https://linear.app/docs/inbox): a default Priority tab separates what needs attention from other updates. Finished items are cleared by hand, with no archive.
- [GitHub's mobile agent list](https://github.blog/changelog/2026-07-08-github-mobile-improved-filters-and-sorting-for-copilot-sessions): filters for active, completed, needs attention and repository. [Sessions](https://docs.github.com/en/copilot/how-tos/use-copilot-agents/coding-agent/track-copilot-sessions) can be archived when stopped.
- [Vibe Kanban](https://vibekanban.com/docs/settings/projects-repositories): commands are set for each repository. Its hosted parts [shut down in 2026](https://vibekanban.com/blog/shutdown), and local work kept running.
- Not found: how any of them treats work from an unknown project, and user complaints with a link.

## Layout, decided by Duncan on 2027-01-01 from the desktop mockups

In Duncan's words: "For the builds page I prefer the documents inline like B + 1 but I want test and play buttons to be highest if the build is ready with docs right under." "I like the home page as a new page and also want the board page as a new page to see tasks all together. Clicking on items in board should open them on the builds page." "I also like the projects and roadmap designs." "I'm a little worried about home page increasing the scope of our servers API too much so we should be careful there." "we may need a pop out selector design for the filter since I plan to manage many projects here."

| Topic | Decision | Not taken |
| --- | --- | --- |
| Desktop first | Reviewed and designed for desktop. It still has to work at phone size | Phone-first |
| Pages | Home, Builds, Board, Roadmap, Docs, Sessions, Projects | Builds as the first page |
| Builds | B + 1: the list on the left, the feature in one column. Test and play on top when the build is ready, documents right under | Documents in a right-hand column |
| Board | A page of its own, a column for each stage. An item opens on Builds | A side panel on the board |
| Projects, Roadmap | As drawn | |
| Filter | A pop-out selector that works for many projects | A row of project buttons |

## Rules that follow, set by the agent

- **Home and Board add nothing to the server's API.** They are drawn in the browser from the answers Builds, Roadmap and Sessions already get. Whatever needs a new answer is left out, such as a feed of the latest notes or pictures on cards.
- Home is the page that opens first.
- On Builds, "Next step" and the test and play buttons are one block at the top, so Play demo is there once. With nothing to run yet, the block holds only what is needed from Duncan, or is absent, and documents move up. Order otherwise: documents, timeline, Git details folded.
- The selector is one button, such as "All projects" or "3 of 12 projects". It opens a searchable list with a tick for each project, its needs-you count, All, None and Only this one.
- Roadmap: a column for each shown project, and further ones wrap to the next row.
- Board: view only, no dragging. Dragging stays with the Kanban item on the roadmap.
- "Looks good" records Duncan's approval on the dashboard. It never merges. Duncan saw it drawn and did not object, but did not answer on it.

## Changed after the design review (2027-01-01), set by the agent and not by Duncan

- The dashboard's own work stays stored under ShootScroll's key and shows marked "Configs". Duncan saw it as a separate project, "Dashboard and tools", in the pictures. Moving it does not hold: the next read-in writes the old local copies of its status files back under ShootScroll.
- No suggested neighbour folders. Pasting a folder, and Add on an unlisted folder, stay.
- A project with no GitHub copy gets no review copy. Its own repo is only read, and ready work is tried from the feature's folder: Play and tests, no notes, "Looks good" or pulled copy. Running builds in that folder, as "Already on this PC" does today.
- A listed folder with no settings file reports by looking itself up in a list the dashboard writes in its work folder. Nothing is written into the project.
- A planned feature opens on Builds from the roadmap answer the page already has.

## Duncan's answers on the design, 2027-01-01

In Duncan's words: "games will always have a git repo but may not always be on GitHub. The dashboard should still work without a remote." "2 is ok but we should work to test out dashboard/config as a separate project soon after completion." "3 that seems fine."

- **No remote is a normal case.** A game without GitHub gets everything that has a meaning without a remote: documents, statuses, play, tests, playtest notes and "Looks good". Only pulling, pushing and cleaning up remote branches are absent. This replaces the earlier limit.
- **Every project has a Git repo.** A folder without Git is refused on Add, with the reason. Support for folders without Git is dropped.
- **The dashboard as its own project** comes soon after this feature: `dashboard-project` on the roadmap, right after this one.
- **Up to 5 minutes behind for quiet projects** is accepted.

How, set by the agent: notes are added to `docs/features/<slug>/playtest-notes.md` in the feature's own folder, where agents already look for feedback. The dashboard runs no Git command there; the agent commits the file with its next work. "Looks good" is saved by the dashboard with the version it was given for.

## Duncan's comments in Plannotator, 2027-01-01

- On Builds: "Can we change 'what you have to do' to 'next step'"
- On Home: "Don't need the highlight around the needs you items, maybe just a small badge at most but since they are in their own section it doesn't seem needed."

Done: the box is called "Next step", and cards under "Needs you" have no coloured border, on Home and, set by the agent for the same reason, in the Builds list. The Board keeps it, because there the cards are mixed. The small status label stays, because it says what kind of attention is needed.

## Duncan's go and two additions, 2027-01-01

Duncan approved the design in Plannotator and asked for every part to be built, tested along the way, with a copy to review at the end. Also, in Duncan's words:

- "If we need to make any API changes for this, I want to make sure that those are made in a structured and controlled way. Review with me if anything seems out of the ordinary." The rules are in [api-changes.md](api-changes.md).
- "Let's make sure that the documentation for the process to onboard a new project is very simple for this as well. All of the different parts of the UI should be well documented, and the process to integrate with it should be clear for agents or myself."

How, set by the agent. Each part updates its documents before the next part starts:

- `docs/add-a-project.md`, new and short: the steps for a person, the smallest example that works, then what more each optional file gives. A section for agents has exact commands and how to check each step.
- `docs/dashboard.md`: every page and every part of it, in the words shown on screen.
- The Projects page links to the guide.
- Check: an agent that has not seen the code follows only the guide on a made-up project, and the project shows up with a feature.
