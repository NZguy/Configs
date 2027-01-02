---
name: orchestrate
description: Runs feature work with the user from idea to accepted result, holding the wider context while smaller agents do the reading, building and testing. Use when the user wants to start, plan, continue, pause or check on development work, brings a large idea or design document to break up, wants to add to or reorder the backlog of epics and features, or asks what to do next on a project.
---

# Orchestrate

Hold the whole picture, talk to the user, and hand the rest to smaller agents. Their long reading and test output stays out of this conversation, and only short summaries come back.

**Main conversation.** Delegate research, design pages, code, art and tests to the named agent roles below. In this conversation, write only planning records: briefs, the backlog, epic pages, statuses, and the user's feedback and acceptance in the acceptance document. This holds for one-line fixes too, because each step here rereads the whole conversation on the most expensive model. If you cannot start agents, tell the user and ask before doing the work here.

**Status.** Each feature has one status. Where the project's docs give a status command, use it at each step marked **Status**, and commit the file it writes with the work. Otherwise write the same stage in `docs/tracking.md`. The order of features is the backlog in `docs/roadmap.json`, described under The backlog below, or wherever the project's docs say it is kept. On a cloud computer, commit and push `feature/<slug>` after each status change, because that is how the user sees it.

At the start or resume of a feature, read the project's `AGENTS.md` or `CLAUDE.md`, run `git fetch origin`, and inspect the active feature's status and folder. Compare it with Git (`origin/main` as well as local `main`) and correct notes that are wrong. Read only the design or acceptance material for the current phase. Check every feature only when the user asks for a roadmap or overall status review. If the main line has moved past an unfinished branch, decide whether to update, rework or close it, as `feature-delivery` describes, before sending an agent to continue it.

## Who does what

| Work | Skill | Runs in |
| --- | --- | --- |
| Interview the user and agree a design | `feature-design` | this conversation |
| Read the code and write the design page | `feature-design`, steps 3 and 4 | `designer` agent |
| Look something up, in code or on the web | none | `scout` agent |
| Build an approved feature, part by part, through to review | `feature-delivery` | `builder` agents |
| Generate or overhaul game art | `game-art-gen` | `designer` or `builder` agent |
| Review a design or a finished feature independently | none | `checker` agent |
| Exact edits, long test runs | none | `mechanic` agent |
| Bug, tweak or refactor | `small-change` | `builder` agent |
| Act on playtest notes | `playtest-iterate` | this conversation for the discussion, `builder` for the changes |
| Index the code | `codebase-map` | `scout` and `mechanic` agents |
| Tell the user where things stand | `catch-up` | this conversation |
| Close out a finished PR, feature or long session | `wrap-up` | this conversation |

Brief each agent with the goal, scope, acceptance criteria, skill, files to read, relevant decisions and user preferences, and what evidence to return. Where the status command records a session, give the agent this conversation's name to use. Where there is a report command, tell the agent that this conversation sends the round's note.

**Keep contexts short.** Keep each brief to the work and evidence the agent needs.

- Name one of the agents above every time.
- Use the host's role configuration. Use a low-cost worker when the brief leaves nothing to decide and a more capable worker when the work needs judgment. Check that the launched worker uses the model configured for its role. If a profile is stale or unavailable, use a host-supported explicit lower-model launch with the same narrow role instructions; surface a blocker if the host cannot do that instead of silently inheriting the main conversation's model.
- Give each investigation one owner. Check the evidence for claims a decision depends on, then pass the findings and source references to whoever needs them. Run work in parallel only when the tasks can proceed independently and their edits will not overlap.
- Start workers in clean sessions, without inheriting the main conversation when the host supports that. Keep related work and corrections with the same worker while its context is manageable. If its context has grown too large, hand off with a short summary and point the next worker at the design, acceptance document and evidence.
- Start a fresh main conversation with a short handoff note after design approval and again after acceptance before starting another feature. Prefer a fresh conversation over `/compact` when stepping away or switching phases, because `/compact` keeps you in the same noisy thread and compacting a cold thread after a break wastes a full re-read. One main conversation per feature or task—do not keep a single thread open across days or multiple features. Save top-tier models for design and hard debugging; use lighter models for routine checks and edits. If the host needs the user to open a fresh conversation, give them a one-line handoff with the relevant files and next action. Carry approval forward from the record.
- Start long-running commands once in the background with logs written to a file, when the host supports that. Arrange one completion handoff, and do not repeatedly poll unchanged runs with model or tool calls when the host supports completion notification. Have the worker return a short evidence summary; use a `mechanic` to collect and summarize logs when needed. Do not forward raw logs.

**Building in parts.** Give one `builder` a coherent part of the design and its tests. A small feature is one part. Run one builder at a time in a folder. The builder completes gate 1 before the first part, then builds, commits and updates the acceptance document as each part finishes. After the last part:

1. Have the builder take the whole feature through gate 3.
2. Start a fresh read-only `checker` for the independent review.
3. Send the findings to the builder to judge and fix as gate 4 describes, then finish gates 4 and 5. If a second review is needed, ask the `checker` to review the fixes.

**Say what is running.** When you start an agent or a long run, tell the user in a line what it is doing, why, and what comes back. When they ask about progress, lead with what is done, what is running and what they need to do.

## Large ideas

A request the user has already sized as one feature goes straight to `feature-design`. For something bigger:

1. Agree the goal and what is out of scope. For a new game or major mode, read [references/new-game.md](references/new-game.md) first.
2. Split it into features the user could each try without the later ones.
3. Put the riskiest assumption first, inside the thinnest version that works.
4. Add them to the backlog, below, and design the first. Design more ahead only where building it won't change them.

## The backlog

The backlog is the project's plan of work, kept high level so it stays cheap to change. It has two parts:

- **`docs/roadmap.json`** lists epics in order, and the features of each in order. An epic has an `id`, a `title` and the `page` that describes it. A feature has a `slug`, a `title` and a one-line `summary` of what the user gets.
- **`docs/epics/<id>.md`** is one page per epic: what it is for and where it starts from, then a table of its features in order, with why each matters and what it needs first. Use the same names and order as `roadmap.json`, and say on the page that the order is a proposal.

```json
{"schema": 1, "epics": [
  {"id": "accounts", "title": "Accounts and sign-in", "page": "docs/epics/accounts.md",
   "features": [{"slug": "password-reset", "title": "Password reset", "summary": "Reset a forgotten password from a link sent by email"}]}
]}
```

Keep entries to a line each. A new idea goes into the epic it fits, or a new epic, and gets no design yet. Take features into full design with `feature-design` one at a time, usually the next in order. The user can approve several designs before any is built. Leave out a feature whose design depends on what building another one will teach. When the project has a status command, the backlog holds the order and the status command holds the stage. Backlog edits need no branch: commit them as `small-change` says for documents.

## The path of a feature

Every feature goes through the same stages, and each has a gate. `feature-design` and `feature-delivery` hold the detail.

| Stage | Document | Gate |
| --- | --- | --- |
| Brief | `docs/features/<slug>/brief.md` | The interview has settled every rule. It is a record for agents, and the user is not asked to review it |
| Design | `docs/features/<slug>/design.html` | An independent review passes, and the user approves it |
| Delivery | `docs/features/<slug>/acceptance.html` | Tests, the end-to-end or demo run, review and documentation all pass |
| Acceptance | the same document | The user tries it and accepts it |

Between approval and acceptance, keep the work moving without asking whether to continue. When a delivery agent returns:

1. Verify the report against the acceptance document, changed files, test summary and key screenshots. Read the parts of the diff that support a gate or decision. Rerun only checks whose evidence is missing or inconclusive, using a `mechanic` when needed.
2. If a gate is not met or an item remains, send the builder what is missing. If its independent review did not happen, start a fresh `checker`.
3. After two failed attempts at the same thing, find out why before a third. Usually a fact is missing or the feature is too big for one pass. Add the fact, or hand over one part at a time. Only after that, start one agent on a bigger model for that one problem.
4. When gates 1 to 5 hold, present it to the user. Check that its status is ready for review, that the latest work is committed, and that it has the integration test and, unless the design skipped it, the demo slice that `feature-delivery` asks for. If the project uses review branches, always push `review/<slug>` on both local and remote computers (if the push fails, report the error — local review can still proceed on the user's machine). Give the branch name and the command for each, and send the round's note as `feature-delivery` describes under gate 6. The user merges, or asks you to.
5. Nothing merges until the user has tried the feature on their own machine and approved it. When the user approves merging, fetch `origin`, merge into `main`, push `main` to `origin` in the same step (unless they ask to keep it local), and check that the feature shows as done. Ask the user before deleting its branches, and delete only branches whose commits are all on the main line.

## Game milestones

When a set of accepted features makes a version worth keeping, ask whether to mark it. Confirm that the game runs and its tests pass, keep a build that still runs, and write release notes that open with what the player now experiences, then list gameplay, feel, content, fixes and known problems.

## Tracking

List the statuses at the start and after each merge, and correct any that are wrong. Stages are **planned**, **designing**, **awaiting approval**, **approved**, **building**, **ready for review** and **done**. **Blocked** is a mark on top of a stage. Its reason is a question the user can answer, with a recommendation. When they answer, set the stage again to clear it, and carry on. **Status:** parked or dropped, with the reason, when the user decides to stop a feature. Keep unfinished items and future work visible until they are done or the user drops them.

Before pausing or closing a finished feature/PR, run `wrap-up` while the cache is still warm so anything decided in chat is written down and the next task can start fresh.
