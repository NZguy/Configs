# Brief: roadmap changes go straight to the database

The roadmap part of `agents-use-database` (Configs, work-queue epic), taken first. Status files stay as they are.

## Why

On 2026-12-28 Feature Orchestrator added "One alert for the whole game" (`game-wide-alert`, commit 5b60db2) and earlier "One brain for all guards" (`guard-orchestrator`, d095160) to `docs/roadmap.json` on `feature/level-map`. It followed the skills and `AGENTS.md`. Neither item reached the dashboard, because:

- the server reads the game roadmap only from `main`, and copies it into the database one way (`Store.set_roadmap`)
- there is no command or address for roadmap changes, only for stages and notes
- the Roadmap page is built from the file (`Features.joined_plan`), not from the database

## Decided by Duncan, 2026-12-28

1. The database is the real roadmap. A change shows on the Roadmap page right away, from any branch.
2. The file stays as a fallback.
3. An item that comes from a file and not from the database is marked as such on the page, because it may mean a session needs to be corrected.

## Proposed by Infra, for Duncan to confirm in the design

4. One command adds, changes, moves or removes an item. Like `tools/feature.py`, it reports to the database and also writes the roadmap file in the agent's folder, so the file stays a useful fallback. A hand edit is then the only way to get an item that is in a file but not in the database.
5. To catch a case like today's, the server also looks at roadmap files in the folders and branches that Builds already reads, not only on `main`. The mark names the branch, and the session when known.
6. A branch's file is compared with the commit where it left `main`, so an old copy on a branch raises nothing. `feature/more-guns` has such an old copy.
7. An item removed through the command must not come back as "from the file" from an older copy.
8. The file never overwrites what the database holds. A hand edit to an item the database already has is mentioned, not applied.
9. If the database can't be read, the page shows the file and says so.
10. If the server isn't running, the command's change waits and arrives later, as reports do now.
11. Both roadmaps are covered: the game's, and the infrastructure one in Configs (`moreRoadmaps`, read from disk).
12. The skills in Configs and ShootScroll's `AGENTS.md` and docs point to the command. Projects without it keep using the file.
13. After the build, the roadmap changes waiting on `feature/level-map` are listed for Duncan before they go into the database.

## Out of scope

Status files, the Kanban board, dragging items on the page, accepting or picking up work automatically, and the dashboard design pass.

## Size

Keep it small. Reuse the report command's sending, waiting and session details, and the folders Builds already finds.
