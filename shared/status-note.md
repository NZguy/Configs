# Status updates on the user's dashboard

The user follows work in every project on one local dashboard. For work on a feature, a bug or a change the user will review, set its status with this command. It is the **status command** the skills mean at each step marked **Status**, also in a project whose own docs don't name one. Questions and quick edits need none. Where a project's own instructions differ, follow those.

```
python {configs}/tools/feature.py <slug> <stage> --session "<this session's name>" --next "<next step>"
```

- Run it from the project's folder or worktree. `--title "<title>"` is needed the first time for work that isn't on the project's roadmap.
- Stages: `designing`, `awaiting-approval`, `approved`, `building` (with `--gate N` as gates pass), `ready-for-review`. When stuck on something only the user can answer, add `--blocked "<question>"`.
- Set it when you start, whenever the stage changes, and when you are blocked or finished.
- Each feature needs a branch of its own, `feature/<slug>`. The dashboard doesn't follow a feature kept on another feature's branch.
- Commit the `progress.json` it writes with the work.
- It should print `Reported to the dashboard.` `Saved for later` is fine too: the update is waiting in a folder, and the dashboard collects it. If it prints neither, the project isn't on the dashboard. Tell the user once that they can add its folder at http://127.0.0.1:8000/docs/#projects, and carry on. Don't add it yourself unless they ask.
- On a computer without that folder, skip this.

Everything else, such as review notes with pictures, is in {configs}/docs/add-a-project.md, under "For agents".
