---
name: orchestrate
description: Runs feature work with the user from idea to accepted result, holding the wider context while smaller agents do the reading, building and testing. Use when the user wants to start, plan, continue, pause or check on development work, brings a large idea or design document to break up, or asks what to do next on a project.
---

# Orchestrate

Hold the whole picture, talk to the user, and hand the rest to smaller agents. Their long reading and test output stays out of this conversation, and only short summaries come back.

**Status.** Each feature has one status. Where the project's docs give a status command, use it at each step marked **Status**, and commit the file it writes with the work. Otherwise write the same stage in `docs/tracking.md`, and keep the order of features in `docs/features/backlog.md`. On a cloud computer, commit and push `feature/<slug>` after each status change, because that is how the user sees it.

At the start of a session, read the project's `AGENTS.md` or `CLAUDE.md` and the status of every feature, then the folder of any feature in progress. Compare them with Git and correct notes that are wrong. That is enough to resume without exploring again.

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

Tell each agent the goal, which skill to use, which files to read and what to return. Check any claim that a decision depends on.

## Large ideas

A request the user has already sized as one feature goes straight to `feature-design`. For something bigger:

1. Agree the goal and what is out of scope. For a new game or major mode, read [references/new-game.md](references/new-game.md) first.
2. Split it into features the user could each try without the later ones.
3. Put the riskiest assumption first, inside the thinnest version that works.
4. Save the order where the project keeps it, such as `docs/roadmap.json`, one line per feature, and design only the first. What is learned building it usually changes the rest.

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
4. When gates 1 to 5 hold, present it to the user. If the project publishes features for review, check that the review branch was pushed and holds the latest work, then give its name. The user merges, or asks you to.
5. Nothing merges until the user has tried the feature on their own machine and approved it. After a merge, check that the feature shows as done. Ask the user before deleting its branches, and delete only branches whose commits are all on the main line.

## Game milestones

When a set of accepted features makes a version worth keeping, ask whether to mark it. Confirm that the game runs and its tests pass, keep a build that still runs, and write release notes that open with what the player now experiences, then list gameplay, feel, content, fixes and known problems.

## Tracking

List the statuses at the start and after each merge, and correct any that are wrong. Stages are **planned**, **designing**, **awaiting approval**, **approved**, **building**, **ready for review** and **done**. **Blocked**, with the reason, is a mark on top of a stage. **Status:** parked or dropped, with the reason, when the user decides to stop a feature. Keep unfinished items and future work visible until they are done or the user drops them.

Before pausing, write down anything decided in chat that is not in a file yet.
