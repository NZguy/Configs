# Add a project to the dashboard

Your project needs to be a folder with Git in it. It does not need GitHub, and it does not need any file written for the dashboard.

Below, `<Configs>` is the folder of the repo that holds this page, and `<project>` is your project's folder. The commands are for PowerShell.

## Steps

1. If the folder has no Git yet, make it one and commit what is there:

   ```powershell
   cd <project>
   git init
   git add -A
   git commit -m "Start"
   ```

2. Open the dashboard at <http://127.0.0.1:8000/docs/#projects>. If the page does not load, start the dashboard first:

   ```powershell
   pwsh <Configs>/tools/docs-server.ps1 start
   ```

   It starts for Shoot n Scroll, if that project is beside `utils`. To start it for another project, add `-Root <project>`. That project is then listed already.

3. Under **Add a project**, paste the folder's full path and press **Add**.
4. Read what it found, including every command a button would run. Press **Add** followed by the project's name.
5. Within a few seconds the project has a card under **Your projects**, and a column on **Roadmap**. Its work shows on **Home**, **Board** and **Builds** as there is some, and its documents on **Docs**.

If the folder's settings file has a `projectKey` and its agents already report, there is a shorter way: on **Projects**, under **Not in your projects**, press **Add this folder**. Their waiting reports are stored then.

Adding writes nothing into your folder. A folder on a network share can't be added. To take a project off the pages, press **Remove from list** on its card. Nothing is deleted, and adding the folder again brings it back.

**Adding a project trusts it.** Its run buttons run the commands in its `tools/review.config.json` on your PC.

## The smallest example

In a project you have added, run this from its folder. Work on a feature goes on a branch named `feature/<name>`, made before its first file:

```powershell
git checkout -b feature/hello
python <Configs>/tools/feature.py hello designing --session "me" --title "Hello"
```

It writes `docs/features/hello/progress.json`. Within a few seconds **Builds** shows **Hello** in the **In progress** group, marked **Designing**. If something does not show, press **Refresh** on **Builds**.

The settings file and the roadmap, below, are for the whole project. Commit them on `main` or `master`, not on a feature's branch.

**For a new project, do this before the first feature's branch.** The dashboard reads the settings from the project's own folder, not from a feature's worktree. If they are only on the feature's branch, its build shows no run buttons. A Godot game needs two files there: `tools/review.config.json`, and `.runsettings` with `GODOT_BIN`, unless `GODOT_BIN` is set on the PC. The commands may name tests the first feature has yet to write. To check, open **Projects**: the project's card lists its commands and shows no Godot error.

## What each file adds

All of these are optional. Paths are inside your project.

| File | What you get |
| --- | --- |
| `docs/features/<name>/` with `brief.md`, `design.html` or `acceptance.html` | The feature on **Builds**, with its documents. `<name>` is lower-case letters, digits and hyphens |
| `docs/features/<name>/progress.json` | Its stage, such as **Building** or **Ready for review**. `feature.py` writes it, so don't write it by hand |
| `docs/roadmap.json`, committed on `main` or `master` | The project's column on **Roadmap** |
| `tools/review.config.json`, the settings file | The project's name and the commands behind the run buttons |
| `docs/features/<name>/review.json` | What to test and play for that feature. The run buttons need it |

### Settings file

```json
{
  "projectName": "My Game",
  "projectKey": "my-game",
  "build": ["dotnet", "build"],
  "tests": { "quick": ["dotnet", "test"] },
  "play": ["C:/path/to/engine.exe", "--path", "{worktree}"]
}
```

Use only the lines you need. Each command is a list: the program, then one entry for each argument. No shell reads it. A program on your PATH, such as `python`, works by its name. `{worktree}` is the folder being run.

| Setting | Button |
| --- | --- |
| `play` | **Play from the start** |
| `playDemo` | **Play demo slice**. `{room}` and `{entry}` come from `review.json` |
| `tests.quick`, `tests.full` | **Run quick**, **Run full** |
| `tests.named` | **Run acceptance integs**. `{tests}` is the names from `review.json` |
| `build`, `prepare` | No button. They run before the others |

Without `projectName` the folder's name is used. Without `projectKey` the dashboard makes one from the folder's name. Set one if you may move the folder.

### Roadmap

```json
{
  "schema": 1,
  "epics": [
    {
      "id": "first-release",
      "title": "First release",
      "features": [{ "slug": "hello", "title": "Hello", "summary": "Say hello." }]
    }
  ]
}
```

### review.json

```json
{
  "schema": 1,
  "slug": "hello",
  "title": "Hello",
  "acceptanceTests": [],
  "demoSlice": { "room": "Barn", "entry": "front_door" }
}
```

`slug` is the feature's folder name. Leave out `demoSlice` if there is no demo. The run buttons show when the work is on the branch `feature/<name>`, in your folder or in a worktree of it. **Play** starts the game, and the page says **The game is running.** until you close it.

**Looks good** is kept by the dashboard, not in a file in your project. It ends when the work changes.

Add what your build and tests write, such as `TestResults/`, to `.gitignore`. Otherwise it counts as uncommitted work.

## Without GitHub, and without commands

**Without a GitHub copy**, you still get the roadmap, the documents, the stages, the run buttons, **Looks good** and **Send notes**. The dashboard runs the work in the folder it is in. **Send notes** adds your note to `docs/features/<name>/playtest-notes.md` in that folder and commits nothing. There is nothing to pull, and nothing is ever merged for you. Notes need the work to be on its branch, `feature/<name>`.

**Without commands**, there are no run buttons. Everything else works.

## For agents

Run these from the project's folder, or add `--root <project>`. Use your session's name.

| To | Run | Check |
| --- | --- | --- |
| Start a feature | `python <Configs>/tools/feature.py <name> designing --session "<session>" --title "<title>"` | It prints `Reported to the dashboard.` |
| Start its branch, before its first file | `git checkout -b feature/<name>` | `git branch --show-current` |
| Say how far it is | `python <Configs>/tools/feature.py <name> building --session "<session>" --gate 2 --next "<next step>"` | `python <Configs>/tools/feature.py <name>` shows the stage |
| Say you are stuck | `python <Configs>/tools/feature.py <name> --blocked "<question>" --session "<session>"` | **Builds** shows it under **Needs you** |
| Send a note or picture | `python <Configs>/tools/report.py <name> --session "<session>" --note "<text>" --picture <file.png>` | It prints `Reported on <title>: note`, and how many pictures |
| Ask for review | Write `acceptance.html` and `review.json` in the feature's folder, run `python <Configs>/tools/feature.py <name> ready-for-review --session "<session>"`, then commit everything | The command checks the folder before your commit, so it may warn about uncommitted files |

`--gate` is the number of delivery gates passed, 0 to 5. The page names the one you are on, so `--gate 2` reads **gate 3 of 6**.

`ready-for-review` rewrites `progress.json`, which is why you commit after it. Commit `progress.json` with your work at other stages too. The user's notes are in `docs/features/<name>/playtest-notes.md`.

If a command prints `Saved for later: the dashboard is off.`, the report is stored when the dashboard next starts. If it prints neither that nor `Reported`, the project is not added on this computer and has no `projectKey`, so add it first.
