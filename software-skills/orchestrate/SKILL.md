---
name: orchestrate
description: Runs feature work with the user from idea to accepted result, holding the wider context while smaller agents do the reading, building and testing. Use when the user wants to start, plan, continue, pause or check on development work, brings a large idea or design document to break up, wants to add to or reorder the backlog of epics and features, or asks what to do next on a project.
---

# Orchestrate

Hold the whole picture, talk to the user, and hand the rest to smaller agents. Their long reading and test output stays out of this conversation, and only short summaries come back.

**Status.** Each feature has one status. Where the project's docs give a status command, use it at each step marked **Status**, and commit the file it writes with the work. Otherwise write the same stage in `docs/tracking.md`. The order of features is the backlog in `docs/roadmap.json`, described under The backlog below, or wherever the project's docs say it is kept. On a cloud computer, commit and push `feature/<slug>` after each status change, because that is how the user sees it.

At the start of a session, read the project's `AGENTS.md` or `CLAUDE.md` and the status of every feature, then the folder of any feature in progress. Compare them with Git and correct notes that are wrong. That is enough to resume without exploring again. If the main line has moved past an unfinished branch, decide whether to update, rework or close it, as `feature-delivery` describes, before sending an agent to continue it.

## Who does what

| Work | Skill | Runs in |
| --- | --- | --- |
| Design a feature | `feature-design` | this conversation, because it interviews the user |
| Look something up, in code or on the web | none | `scout` agent, Haiku |
| Build an approved feature through to review | `feature-delivery` | `builder` agent, Sonnet |
| Review a design or a finished feature independently | none | `checker` agent, Sonnet |
| Exact edits, long test runs | none | `mechanic` agent, Haiku |
| Bug, tweak or refactor | `small-change` | `builder` agent, Sonnet |
| Act on playtest notes | `playtest-iterate` | this conversation, then `builder` |
| Index the code | `codebase-map` | `scout` and `mechanic` agents, Haiku |
| Tell the user where things stand | `catch-up` | this conversation |

Tell each agent the goal, which skill to use, which files to read and what to return. Agents do not see the user's saved memories or this conversation, so include any preference of theirs that applies. Check any claim that a decision depends on.

**Keep contexts short.** An agent rereads its whole context at every step, so one long run costs far more than several short ones.

- Do not build in this conversation. Make an edit here only when it is smaller than the brief for it would be, or when the user is choosing at every step, as with art options.
- Start a fresh `builder` for each round of feedback, and for each separate part of a large feature. Point it at the design and the acceptance document, which hold the state. Continue an existing agent only for a short correction to what it is doing now.

**Say what is running.** When you start an agent or a long run, tell the user in a line what it is doing, why, and what comes back. When they ask about progress, lead with what is done, what is running and what they need to do.

## Large ideas

A request the user has already sized as one feature goes straight to `feature-design`. For something bigger:

1. Agree the goal and what is out of scope. For a new game or major mode, read [references/new-game.md](references/new-game.md) first.
2. Split it into features the user could each try without the later ones.
3. Put the riskiest assumption first, inside the thinnest version that works.
4. Add them to the backlog, below, and design only the first. What is learned building it usually changes the rest.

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

Keep entries to a line each. A new idea goes into the epic it fits, or a new epic, and gets no design yet. Take one feature at a time into full design with `feature-design`, usually the next in order, and pick the next one from the backlog once it is delivered. That keeps design effort on work that is about to happen. When the project has a status command, the backlog holds the order and the status command holds the stage. Backlog edits need no branch: commit them as `small-change` says for documents.

## The path of a feature

Every feature goes through the same stages, and each has a gate. `feature-design` and `feature-delivery` hold the detail.

| Stage | Document | Gate |
| --- | --- | --- |
| Brief | `docs/features/<slug>/brief.md` | The interview has settled every rule. It is a record for agents, and the user is not asked to review it |
| Design | `docs/features/<slug>/design.html` | An independent review passes, and the user approves it |
| Delivery | `docs/features/<slug>/acceptance.html` | Tests, the end-to-end or demo run, review and documentation all pass |
| Acceptance | the same document | The user tries it and accepts it |

Between approval and acceptance, keep the work moving without asking whether to continue. When a delivery agent returns:

1. Open the acceptance document and compare it with the diff. Look at the test output and screenshots yourself, because an agent's report is not proof.
2. If a gate is not met or an item remains, send it back with what is missing. If its independent review did not happen, start a `checker`.
3. After two failed attempts at the same thing, find out why before a third. Usually a fact is missing or the feature is too big for one pass. Add the fact, or hand over one part at a time. Use a bigger model only after that.
4. When gates 1 to 5 hold, present it to the user. If the project publishes features for review, check that the review branch was pushed and holds the latest work, and that it has the integration test and, unless the design skipped it, the demo slice that `feature-delivery` asks for. Give the branch name and the command for each. The user merges, or asks you to.
5. Nothing merges until the user has tried the feature on their own machine and approved it. After a merge, check that the feature shows as done. Ask the user before deleting its branches, and delete only branches whose commits are all on the main line.

## Game milestones

When a set of accepted features makes a version worth keeping, ask whether to mark it. Confirm that the game runs and its tests pass, keep a build that still runs, and write release notes that open with what the player now experiences, then list gameplay, feel, content, fixes and known problems.

## Tracking

List the statuses at the start and after each merge, and correct any that are wrong. Stages are **planned**, **designing**, **awaiting approval**, **approved**, **building**, **ready for review** and **done**. **Blocked**, with the reason, is a mark on top of a stage. **Status:** parked or dropped, with the reason, when the user decides to stop a feature. Keep unfinished items and future work visible until they are done or the user drops them.

Before pausing, write down anything decided in chat that is not in a file yet.
