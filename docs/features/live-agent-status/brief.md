# Brief: live agent status

Working record for agents. Feature 1 of the [agent sessions epic](https://github.com/NZguy/Configs/blob/main/docs/epics/agent-sessions.md), which has the wider research. The design is in `design.html`, and is right where the two differ.

## The goal
Duncan runs several Claude sessions in the desktop app and opens them one by one to see what they are doing. One page in the dashboard should show every session on this PC, and which ones need him. It is the first step towards working with agents from his phone, and later an agent factory. The later features are reading a session, writing to it, answering it and starting one. They are out of scope here, and the page should leave room for them.

## Duncan's decisions, 2026-12-28
1. **Place:** a new Sessions page in the dashboard's menu, plus a mark on each feature in Builds that says whether its session is working or waiting. Not taken: the top of Builds, or only on features.
2. **Needs you** means blocked on a question or a permission. A session that finished its turn is **Finished**, in its own group just below, until Duncan marks it seen or it works again. Not taken: both in one group, or blocked only.
3. **Which sessions:** running ones on top. A closed section lists sessions from the last 7 days that reported work on a feature and are no longer running, marked "Not running". The desktop app shuts down unused sessions, and Claude's list then drops them. Not taken: running only.
4. **Alerts:** a count on the menu and tab title, and a browser notification, as new builds do today. Only for Needs you. Not taken: badge only, or finished ones too.
5. **Row:** name, feature (a link to Builds), state and for how long, what it waits for, and the feature's next step. Not taken: one line each, or folder and ID too.
6. **Scope:** every Claude session on this PC. One without a known feature says "No feature". Not taken: known projects only.
7. **Long runs:** show the time only. Not taken: a mark after 30 minutes.

## Simplified, 2026-12-28

After seeing the first design, Duncan asked whether it was overscoped, and whether agents can still report through a simple step. He agreed to these, which replace the parts above and below that differ:

1. **The server asks for live state, agents report meaning.** Working, waiting and finished come only from Claude's list. A crashed, interrupted or blocked agent can't report itself, and a wrong reading corrects itself at the next one. Stage, next step and notes come only from `tools/feature.py` and `tools/report.py`, as today. Agents get no new step, hook, API call or skill text.
2. **One reading speed:** every 10 seconds, always. No faster reading while a page is open.
3. **No background timer for hidden tabs.** An alert may take a minute or more when the tab is hidden.
4. **No "Not running" list** (replaces most of decision 3). Builds already shows those features. It can come later if he misses it.
5. **A finished session that the app shuts down before it is marked seen** stays under Finished, marked "Not running" (option A). Recommended by the agent and included in the cuts he agreed to.

Later, not here: `--session` could become optional, because Claude's list has the session's name.

## Proposed by the agent, to point out when the design is shown
- **Read Claude's own list, no hooks.** The server runs `claude agents --json`. Told to Duncan before the interview, with no objection. Hooks need a change to his Claude settings, and tools that rely on events can get stuck on "working". Hooks can come later, if a feature needs them.
- Read it every 3 seconds while a dashboard page asks for it, and every 15 seconds otherwise.
- Group order: Needs you, Finished, Working, Idle, Not running.
- **Finished** needs the server to have seen the session go from working or waiting to idle. A session that is idle when first seen is **Idle**. The marks and times survive a server restart. Where a start time isn't known, say "at least".
- If the list can't be read, or is older than 30 seconds, the page says so and shows no state as current.
- Nothing about a session's conversation is read or stored.

## Tried on this PC, 2026-12-28, Claude Code 2.1.358
- `claude agents --json` took 0.4 seconds, without any sign-in. It gave `pid`, `cwd`, `kind`, `startedAt`, `sessionId`, `name`, `status`, and `waitingFor` when waiting. It listed desktop app sessions, although the docs don't promise that.
- A recording every 3 seconds while a question was open in this session: `Infra=waiting/input needed`, then `Infra=busy` within one reading of the answer. A permission prompt was not tried. The docs name `permission prompt`, `input needed`, `sandbox request`, `worker request` and `dialog open`.
- It gives no time for the last change of state. The server has to note that itself.
- Both sessions had `cwd` `C:\Duncan\workspace`, so the folder doesn't tell which feature a session is on.
- `tools/work/client.py` already reports `CLAUDE_CODE_SESSION_ID`, so the work database links a session to its features by ID, even after a rename. Older sessions are known only by name.
- `claude` is not on PATH. The program is inside the desktop app's data, in a folder named after its version: `C:\Users\Duncan\AppData\Local\Claude-Data\claude_pzs8sxrjxfjjc\claude-code\2.1.358\<id>\claude.exe`. It changes with each update, so the server has to find it each time, for example from the running `claude.exe` processes.
- HTTP hooks reached a test server for `UserPromptSubmit`, `StopFailure` and `SessionEnd`. `Stop` and `PermissionRequest` were not reached.
- Outside the desktop app the command line is not signed in ("Not logged in"). This feature doesn't need it. Writing with `claude -p` later does, and Duncan has to sign in himself.

Not known: whether a session with subagents still running after its turn shows as busy, and any link that opens a session in the desktop app.

## Research
- [Agent view](https://code.claude.com/docs/en/agent-view): the fields and values of the list. Its own groups are Needs input, Working and Completed.
- [Hooks](https://code.claude.com/docs/en/hooks), including HTTP hooks and an Interrupt event.
- [Conductor's changelog](https://www.conductor.build/changelog/0.50.0-steering): it had to fix agents stuck after their process stopped.
- Problems to avoid: a crash or interrupt that leaves "working", a status that stays old after an answer, and sleep or shutdown. Reading the live list avoids most of these. Status labels in T3 Code, Vibe Kanban, Claude Squad and CloudCLI could not be confirmed.
