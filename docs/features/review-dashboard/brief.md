# Brief: Remote builds review dashboard

Status: agreed by Duncan 2026-12-26, with his additions. Design: [design.html](design.html).

## The request, upgraded
Agents build each feature on a remote box, where Duncan can't reach anything directly. When a feature's delivery gates pass, the agent pushes it to a `review/<feature>` branch in the ShootScroll repo. A dashboard on Duncan's existing local docs server notices the branch by itself. From that one page he pulls and builds it, reruns its integration tests on his own PC, plays its demo slice or the full game, and writes playtest notes that go back to the feature's documentation. He merges to main himself, only after he has confirmed the feature locally with both integs and a live playtest. Nothing from a review branch runs until he presses a button.

## Rules, with starting values
1. **Where it lives:** an extension of `tools/docs_server.py`, on the same server (127.0.0.1:8000), inside the same docs UI he reads now. A hamburger menu switches between **Docs** (today's index) and **Remote builds** (the review page). The project's commands (remote, build, test, run) live in a separate config file such as `tools/review.config.json`, so a generic version can move to Configs later.
2. **Branches:** only `review/<slug>` branches on the configured remote count. Agents push one only after every delivery gate passes, never earlier.
3. **Discovery:** the server reads branch names and their latest commits from GitHub every 3 minutes (`git ls-remote`), plus a Refresh button. This runs no code from the branch.
4. **Alert:** a new or updated review branch shows a badge on the dashboard, a count in the tab title, and a browser notification (once he allows notifications for the page). No Windows notification; Duet or the build process tells him separately.
5. **What each branch brings** (committed by the delivery loop):
   - `docs/features/<slug>/review.json`: the feature's title, its acceptance integ test names, how to start its demo slice, and the path of its acceptance page.
   - The host's own integ results (a summary file plus the screenshots the acceptance page already uses), so the dashboard can show the box's run beside his.
6. **Layout:** one page. Review branches are listed down the side with a status: new, updated, built, host tests passed, local tests passed or failed, playtested, approved locally. The selected branch shows its commits, host and local results side by side, the action buttons, its acceptance page, and a notes box.
7. **Buttons per branch:**
   - **Pull and build:** fetch, create or update a worktree outside the repo folder, `dotnet build`, and Godot's first-time import.
   - **Run acceptance integs:** the tests named in `review.json`.
   - **Run quick**, **Run full**, and **Run named** (pick from the integ CLI's `list`).
   - **Play demo slice** (from `review.json`) and **Play from main menu**.
   - **Mark playtested** and **Mark approved locally**. These only record his own status; he merges himself.
   - **Discard:** removes the local worktree and status only.
   - **Delete branch on GitHub:** a separate button that asks first.
   - One test or build job runs at a time, with a live log and a Cancel button.
8. **Playtest notes:** typed in the notes box. The server appends them, dated, to `docs/features/<slug>/playtest-notes.md` on the review branch, commits and pushes. The next round of work turns each note into a row under Feedback in `acceptance.html`, as `playtest-iterate` does today.
9. **Security:**
   - The server listens on 127.0.0.1 only.
   - Every action is a POST that needs a per-session token and a matching Origin, so other websites can't press buttons.
   - The branch's own HTML (its acceptance page) opens in a sandboxed frame with no access to the dashboard.
   - Branch names are checked against `review/<slug>`, and commands run as argument lists, never through a shell string.

## First delivery
This round can't be reviewed through the dashboard itself. Duet builds and validates it on the cloud computer (the end-to-end check below, plus running the server there), and updates the docs so it's clear how to use. Duncan then pulls it and tests it on his PC. Who pushes the branch for that is still to confirm with him.

## Edge cases
- **Updated branch** (agent pushed again): marked updated, and its earlier local test results are shown as stale until it is pulled again.
- **Branch deleted on GitHub:** marked gone. The local copy stays until he discards it.
- **Build or test failure:** shows the log. The status says failed.
- **Notes push rejected** because the branch moved: the server rebases the notes commit and retries once. If that fails, it keeps the notes locally and shows them as unsent.
- **Game still running** when he pulls again: the pull waits until the game window is closed.
- **GitHub unreachable:** shows the last known list and when it was last checked.

## Out of scope
A browser (web) build of the game; GitHub Actions; Windows notifications; the generic Configs version (only the config split now); auto-merging; the agentic acceptance gates he plans before publishing; changes to how integs themselves run.

## Open for the next step (code reading)
- How to start the game directly in a feature's demo slice: by scene path, or by arguments the game reads.
- Whether `tools/docs-server.ps1` start, stop and status need changes for the new routes.
- The small change to `feature-delivery` in Configs that pushes the review branch with `review.json` and host results. It is part of this design, but it lands in Configs.

## Definition of done (end-to-end check)
An automated test starts the server against a temporary git repo that has a `review/demo` branch with a `review.json`. It checks that the branch appears within one poll. Using stub build, test and play commands from the config, it presses each button and checks the status and log. It checks that a POST without the token is refused, and that a note is committed to the branch.
