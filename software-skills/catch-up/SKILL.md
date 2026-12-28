---
name: catch-up
description: Tells the user what changed since they last looked and what is waiting on them, in plain words. Use when the user says "catch me up", "where are we", "what did I miss", "what remains", "is anything pending" or "what do you need from me", or returns after agents have been working.
---

# Catch up

Read only. Do not change files or start work, and run this in the current session rather than in a subagent, which cannot see the conversation.

**Status.** Each feature has one status. Where the project's docs give a status command, use it to list them, and to show the recent notes and blocks of each open feature if it can. A block is a question for the user, so it belongs in part 1 or 3. Otherwise read `docs/tracking.md`. Read the order from the backlog in `docs/roadmap.json`, or wherever the project's docs say it is kept.

Cover the time since the user's last message. In a new session, use the statuses, the open features' folders, and recent Git history, and say how far back that goes. Check the current state before reporting it, because notes and agent reports can be out of date.

Write in this order, and leave out any part that is empty:

1. **What is waiting on them**, in one sentence, or that nothing is.
2. **What happened**, one line per thing they asked for: the result, and whether it is done, still running, failed or not checked. Describe it as they would see it in the product. Include a screenshot if one exists and shows the change.
3. **Choices for them.** For each: the question, the options with what each gains and costs, your pick, and whether it can be undone. They should be able to answer from this message alone.
4. **What remains** on each open feature, from its acceptance document. Keep unfinished parts of the feature apart from future work.
5. **Decisions agents made** since then, with the option not taken.
6. **What happens next** without them.

Keep parts 2 and 6 brief, so the choices stand out. Work you can do yourself is not waiting on the user. Do not invent a choice to fill the list.

Use plain words. Leave out file paths, commands and test counts unless they are needed to act.
