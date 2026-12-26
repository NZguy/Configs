# Working on this project

Read `docs/plan.md` first. It holds the decisions and current status. Update its status and decision log in the same change as the work.

- Exploration, on the web or on disk, goes to a small-model subagent that returns a short sourced summary. The orchestrator reads directly only what it is about to change, and checks any claim a decision rests on.
- Use the cheapest model that can do the task. Opus is for discussion, breakdown and unblocking.
- Skills stay short and generic. Anything specific to one repository belongs in that repository's own `AGENTS.md`.
- Follow the checklist in `docs/writing-skills.md` when adding or changing a skill.
- Change a skill because of something observed in use. Record the observation in the plan's trial log.
- Text adapted from other projects is credited in `NOTICE.md`.
- Do not commit unless asked.
