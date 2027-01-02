---
name: playtest-iterate
description: Turns playtest feedback into changes that make a game more fun, clearer or better balanced, then has the user play again. Use when the user shares playtest notes, or says a game or mechanic feels flat, boring, confusing, unfair, too easy or too hard, or needs more juice.
---

# Playtest and iterate

An agent can tell whether a mechanic works, but only a person playing can tell whether it is fun. Each round starts and ends with the user playing.

**Status.** Each feature has one status. Where the project's docs give a status command, use it at each step marked **Status**, and commit the file it writes with the work. Otherwise write the same stage in `docs/tracking.md`. The order of features is the backlog in `docs/roadmap.json`, described in the `orchestrate` skill, or wherever the project's docs say it is kept. On a cloud computer, commit and push `feature/<slug>` after each status change, because that is how the user sees it.

**Status:** building when you start on the notes, and ready for review when the new round is committed and proven. Each published round keeps the feature's integration test and demo slice working, where it has one.

Feedback arrives in chat, or as notes the user sent from a review dashboard into the feature folder (for example `docs/features/<slug>/playtest-notes.md` on its review branch). Read new notes there first. Add each one as a Feedback row, then mark it as moved in the notes file, so it is not added twice.

Feedback comes in two kinds, often in one message. A **request** says what to change, such as "four rounds in the magazine" or "smoke should come out the back". An **observation** says how it felt, such as "the tracking is too subtle". List every point as its own row under Feedback in the feature's `acceptance.html`, or where the project keeps future work if there is no feature.

**Requests:** do all of them, with the exact values given. Do not trim the list or ask whether to continue. Hand them to a fresh `builder` agent, naming `feature-delivery` as its skill (and `game-art-gen` when requests add or replace visual assets), with the feature's demo run to rerun, and have each one checked in the running game.

**Observations:** find out what causes them, as below.

1. **Get specifics.** Use the user's notes. If they are vague, ask them to play the relevant part and note the moments they were bored, confused or frustrated: where, when and what they were doing. "Make it more fun" leads to better changes once these exist.
2. **Add numbers** if they would help, such as fight length, deaths or hit rate, from what the project already records. Have a `builder` build and run anything this needs. For a balance question, read [references/balance-sim.md](references/balance-sim.md). To find out why an AI did something, read [references/match-replay.md](references/match-replay.md).
3. **Agree a goal** that can be checked, such as "a fight in the compound takes one to two minutes and the player has to move". Record it with the feedback.
4. **Find the cause of each observation** and propose changes. Keep your own proposals to a few per round, so their effects can be told apart. For ideas, read the section of the game's `docs/game-best-practices.md` that matches the complaint.
5. **Have them built** by a fresh `builder` agent, one per round, with `feature-delivery` as its skill. It reruns the feature's demo run, commits, publishes the round and sets the **Status**. Look at its key screenshots yourself, then send the round's note as `feature-delivery` describes under gate 6.
6. **Compare.** Rerun the same numbers and have the user play the same part. Keep what helped, have a builder take out what did not, and record both. Add anything that would hold for future features to "Lessons from this game" in the best practices doc.

If the same complaint survives repeated rounds, the design is the likely cause. Return to the `feature-design` skill with the notes.
