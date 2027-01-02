# Working on this project

Read `docs/plan.md` first. It holds the decisions and current status. Update its status and decision log in the same change as the work.

- Exploration, on the web or on disk, goes to a small-model subagent that returns a short sourced summary. The orchestrator reads directly only what it is about to change, and checks any claim a decision rests on.
- Use the cheapest model that can do the task. The main conversation (e.g. Opus on Claude or Gemini Neon (High) on Antigravity) is for discussion, breakdown and unblocking.
- Skills stay short and generic. Anything specific to one repository belongs in that repository's own `AGENTS.md`.
- Follow the checklist in `docs/writing-skills.md` when adding or changing a skill.
- Change a skill because of something observed in use. Record the observation in the plan's trial log.
- Text adapted from other projects is credited in `NOTICE.md`.
- Do not commit unless asked.

## The dashboard

The local server, its commands and their tests live here, in `tools/`. Read [docs/dashboard.md](docs/dashboard.md) before changing them. Tests: `python -m unittest discover -s tools/review/tests -t tools`.

This repo is a project of its own on the dashboard, with the key `configs`. For work in it, set the status and send the note from its root with the current `--session`:

```powershell
python tools/feature.py --root . <slug> building --session "<session>" --title "<title>" --small-change
python tools/report.py --root . <slug> --session "<session>" --note "<short review note>"
```

The local review endpoint is `/api/review/local/<slug>`.
