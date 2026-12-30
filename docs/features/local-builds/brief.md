# Brief: Local builds in the dashboard

Status: designing. Interview with Duncan finished 2026-12-26. Design of part 1: [design.html](design.html).
Builds on: `docs/features/review-dashboard/`, merged to main. Checked against eb7f89a.
**Split on 2026-12-26, agreed with Duncan.** Part 1, this feature: local builds in the list (decisions 1, 4, 6, 9, 10, and the git half of 2; 5 by branch and folder; 12 for features). Part 2, a later feature: live agent status (3, 7, 8, 11, and the session half of 2 and 5). The items to prove below belong to part 2.

## The request, upgraded
Duncan wants local and remote builds tracked together in one view. Published work from local sessions already appears there, labelled by its `publisher`. What is missing is local work before it is published. One list, **Builds**, follows each feature from design to merge, whether a Claude Code session on this PC or a remote agent is doing it. Local rows also show what the agent is doing now.

## Decided by Duncan
1. **Rows:** one row per feature. Its sessions show inside the row.
2. **Status source:** both. Sessions report themselves through Claude Code hooks, and the dashboard reads git state from the main folder.
3. **Live detail:** status, the delivery gate it is on, and a short activity line with its age, such as "Running tests, 2 min ago".
4. **Actions on unpublished work:** view only for now. He called this a two-way door, so it must be easy to change.
5. **Linking a session to a feature:** the session says which feature (the workflow skills record the slug). The `feature/<slug>` branch is the fallback, and the row marks that link as a guess.
6. **Alerts:** only Ready for review. Waiting for you, failed and gone quiet show on the row, without a badge or notification.
7. **Gone quiet:** 10 minutes without a report while working.
8. **Coverage:** ShootScroll now, other projects later. Each report carries its project.
9. **First appears:** when design starts.
10. **Gate progress:** a small progress file in the feature's folder, updated by the delivery skill at each gate and committed with the work. Remote branches can then show the same progress. Needs a skill change in the Configs repo.
11. **Work with no feature:** a collapsed "Other sessions" group with a count.
12. **Cleanup:** merged features move to a collapsed "Merged" group. Ended sessions with no feature disappear after a day.

## Proposed by the agent in chat, no objection from Duncan
- Reading the main folder means read, never write: branch, latest commits and changed files, with `git --no-optional-locks`. No fetch, switch, commit or clean there. This relaxes the review-dashboard rule that the server never runs git in the main clone, so its design and `docs/remote-builds.md` need updating.
- The page refreshes local status every 5 seconds while open.
- The activity line shows the kind of action and a file or test name, never full commands or message text.
- When a feature is published, its row moves to Ready for review and keeps its history.
- The slug is the shared key: `feature/<slug>` locally, `review/<slug>` when published.

## Out of scope
Building, testing or playing unpublished work from the dashboard; controlling or messaging agents; an activity feed; projects other than ShootScroll; live status from remote agents.

## Must be proven before the design relies on it
- **Hooks fire for desktop app sessions on this PC.** The docs read do not say so for hooks in general, and there are unverified reports of hooks not firing on Windows in some versions.
- **How a hook delivers its report.** An HTTP hook needs no shell, but a report is lost while the server is off, and a refused connection may slow the session. A command hook that writes a file survives that, but starts a process each time. Measure both.
- **Whether a crash or closed window sends anything.** The docs read do not say. Plan for silence: the 10-minute rule, plus a process check if a process ID is available.

## Open for the code reading
- The hook endpoint must not weaken the dashboard's token and Origin checks.
- How a skill records its slug so that the session's reports carry it, including two sessions in one folder.
- What identifies a merge when the review branch was deleted, or merged by squash.
- Sessions working in a separate worktree or clone, not the main folder.
- Recheck all file references after Duet's changes (including the new test picker) are merged.

## Research
Sourced by research agents 2026-12-26. Not all pages were read in full.
- Hooks (events, common fields, HTTP and async hooks, failure behaviour): https://code.claude.com/docs/en/hooks.md
- Agent view and `claude agents --json`. Interactive sessions are listed only after `/bg`: https://code.claude.com/docs/en/agent-view
- Transcript files are internal and may change between versions: https://code.claude.com/docs/en/monitoring-usage
- Git without optional locks: https://git-scm.com/docs/git
- Late, then down, with a grace time: https://healthchecks.io/docs/
- Linking work to branches by a shared ID: https://linear.app/docs/github
- `~/.claude/sessions/*.json` on this PC holds a status, process ID and folder for each session. No documentation found, so don't depend on it.

Options not taken: relying on `claude agents --json` alone (misses ordinary interactive sessions), and reading Claude Code's internal files (unstable format).
