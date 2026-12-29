---
name: orchestrate
description: Runs feature work with the user from idea to accepted result, holding the wider context while smaller agents do the reading, building and testing. Use when the user wants to start, plan, continue, pause or check on development work, brings a large idea or design document to break up, wants to add to or reorder the backlog of epics and features, says to build what's approved, or asks what to do next on a project.
---

# Orchestrate

Hold the whole picture, talk to the user, and hand the rest to smaller agents. Their long reading and test output stays out of this conversation, and only short summaries come back.

**You manage; you do not build.** The user has asked for agents to be used for all research, design pages, code, art and tests, so start them without asking. In this conversation, write only planning records: briefs, the backlog, epic pages, statuses, and the user's feedback and acceptance in the acceptance document. This holds for one-line fixes too, because each step here rereads the whole conversation on the most expensive model. If you cannot start agents, tell the user and ask before doing the work here.

**Status.** Each feature has one status. Where the project's docs give a status command, use it at each step marked **Status**, and commit the file it writes with the work. Otherwise write the same stage in `docs/tracking.md`. The order of features is the backlog in `docs/roadmap.json`, described under The backlog below, or wherever the project's docs say it is kept. On a cloud computer, commit and push `feature/<slug>` after each status change, because that is how the user sees it.

At the start of a session, read the project's `AGENTS.md` or `CLAUDE.md` and the status of every feature, then the folder of any feature in progress. Compare them with Git and correct notes that are wrong. That is enough to resume without exploring again. If the main line has moved past an unfinished branch, decide whether to update, rework or close it, as `feature-delivery` describes, before sending an agent to continue it.

## Who does what

| Work | Skill | Runs in |
| --- | --- | --- |
| Interview the user and agree a design | `feature-design` | this conversation |
| Read the code and write the design page | `feature-design`, steps 3 and 4 | `designer` agent, Sonnet |
| Look something up, in code or on the web | none | `scout` agent, Haiku |
| Build an approved feature, part by part, through to review | `feature-delivery` | `builder` agents, Sonnet |
| Review a design or a finished feature independently | none | `checker` agent, Sonnet |
| Exact edits, long test runs | none | `mechanic` agent, Haiku |
| Bug, tweak or refactor | `small-change` | `builder` agent, Sonnet |
| Act on playtest notes | `playtest-iterate` | this conversation for the discussion, `builder` for the changes |
| Index the code | `codebase-map` | `scout` and `mechanic` agents, Haiku |
| Tell the user where things stand | `catch-up` | this conversation |

Tell each agent the goal, which skill to use, which files to read and what to return. Agents do not see the user's saved memories or this conversation, so include any preference of theirs that applies. Where the status command records a session, give them this conversation's name to use, so the user can find the conversation behind the work. Where there is a report command, tell them to send no notes, because this conversation sends one for each round. Check any claim that a decision depends on.

**Keep contexts short.** An agent rereads its whole context at every step, so one long run costs far more than several short ones.

- Name one of the agents above every time. An unnamed or general-purpose agent, or a fork, runs on this conversation's model.
- Use Haiku when the brief leaves nothing to decide, and Sonnet when the work needs judgment.
- Start a fresh agent for each part of a feature and each round of feedback. Point it at the design and the acceptance document, which hold the state. Continue an existing agent only for a short correction to what it is doing now.
- Once a design is approved, and again once a feature is accepted, everything the next step needs is in files. Suggest that the user continue in a new conversation, and give them the line to start it with.

**Building in parts.** Split the design's order of work into parts that one agent can finish without its context filling up, usually a few related files with their tests. A small feature is one part. Run one builder at a time in a folder. Each builds its part, commits it and updates the acceptance document. The first one also does gate 1. After the last part:

1. A fresh builder takes the whole feature through gate 3 and returns.
2. Start a `checker` for the independent review.
3. A fresh builder gets the findings, judges and fixes them as gate 4 describes, and finishes gates 4 and 5. If a second review is needed, start the `checker` again.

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

1. Check its report against the evidence, because a report is not proof: the acceptance document, the list of changed files, the test summary and the key screenshots. Read only the parts of the diff a claim rests on. If something needs rerunning, send a `mechanic`.
2. If a gate is not met or an item remains, start a builder with what is missing. If its independent review did not happen, start a `checker`.
3. After two failed attempts at the same thing, find out why before a third. Usually a fact is missing or the feature is too big for one pass. Add the fact, or hand over one part at a time. Only after that, start one agent on a bigger model for that one problem.
4. When gates 1 to 5 hold, present it to the user. If the project publishes features for review, check that the review branch was pushed and holds the latest work, and that it has the integration test and, unless the design skipped it, the demo slice that `feature-delivery` asks for. Give the branch name and the command for each, and send the round's note as `feature-delivery` describes under gate 6. The user merges, or asks you to.
5. Nothing merges until the user has tried the feature on their own machine and approved it. After a merge, check that the feature shows as done. Ask the user before deleting its branches, and delete only branches whose commits are all on the main line.

## Build what's approved

When the user asks for the approved features to be built, work through them without asking in between:

1. List the statuses. First finish any feature that an earlier run left building, if it is not blocked and no other folder holds uncommitted or recent work on it. Then take the first approved one in backlog order that is not blocked and does not need a feature that is not on the main line yet.
2. Switch to its `feature/<slug>` branch, or create it from the main line, and take it to ready for review as above. Leave a folder with someone else's uncommitted work alone, and use a worktree instead.
3. If it can't continue, or a rule says to ask the user, set it to blocked with the question, commit what is there, and go on.
4. Take the next one. Stop when none is left, then tell the user what is ready to try, what is waiting for an answer, and what is waiting for a merge.

Never merge into the main line, and never approve a design yourself.

## Game milestones

When a set of accepted features makes a version worth keeping, ask whether to mark it. Confirm that the game runs and its tests pass, keep a build that still runs, and write release notes that open with what the player now experiences, then list gameplay, feel, content, fixes and known problems.

## Tracking

List the statuses at the start and after each merge, and correct any that are wrong. Stages are **planned**, **designing**, **awaiting approval**, **approved**, **building**, **ready for review** and **done**. **Blocked** is a mark on top of a stage. Its reason is a question the user can answer, with a recommendation. When they answer, set the stage again to clear it, and carry on. **Status:** parked or dropped, with the reason, when the user decides to stop a feature. Keep unfinished items and future work visible until they are done or the user drops them.

Before pausing, write down anything decided in chat that is not in a file yet.
