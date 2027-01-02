---
name: wrap-up
description: Closes out a finished feature, PR or long session while the cache is still warm by capturing undocumented decisions, suggesting high-value skill or doc updates, verifying git state and writing a short handoff for the next fresh session. Use when finishing a PR or feature, wrapping up, closing out an agent, or before taking a long break from a conversation.
---

# Wrap up

Close a session cleanly while its prompt cache is still warm, so the next task starts in a fresh conversation with no lost context and no wasted re-reads. Finding nothing worth changing is a good result.

Run this in the main conversation, before taking a long break. Do not run `/compact` after a cache has already expired just to summarize a cold thread.

## 1. Capture undocumented decisions and state

Review this conversation together with `git status` and the branch's recent commits or diff:

- Look for decisions, caveats, trade-offs, test notes or follow-ups discussed in chat that are not yet recorded in the acceptance document, project docs or backlog.
- Record what belongs in the repository in the smallest appropriate place (acceptance document, project doc or backlog). Keep repository-specific facts in that repository, not in shared skills.
- Leave unrelated uncommitted work alone and report it clearly.

## 2. Check this conversation for skill or doc improvements

Scan only this session (use `retro` for a deeper audit across multiple past transcripts). Look for:

- a correction or instruction the user had to repeat
- a step in a skill that was skipped, unclear or caused friction
- a command, check or setup detail that belonged in a doc instead of chat
- unnecessary usage (for example, a thread kept open across days or heavy work left on the most expensive model)

Propose only changes that are likely to recur and would alter what an agent does. Show a short list: what happened, the exact change and where it goes, and what it prevents. Wait for approval before editing any skill, and apply only what the user approves. If nothing earns a change, say so.

## 3. Hand off and confirm the session can close

Confirm the closing state:

- **Git:** branch name, whether everything for this work is committed and pushed, and any unrelated uncommitted files left untouched.
- **Branches / worktrees:** note whether the feature or review branch is ready to delete once merged (use `git branch -d`, never `-D`).
- **Handoff:** write a one-line handoff with the relevant files and next action so the next task starts in a fresh conversation.

Tell the user when this agent is safe to close.
