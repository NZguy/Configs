# Local check of the Remote builds dashboard (hand-off for an agent on Duncan's PC)

Give this file to a Claude Code session on Duncan's Windows PC. It runs the automated half of the local checks for the Remote builds dashboard and reports back. Duncan does the parts that need a person: playing, alerts and his own review.

## Goal

Confirm on Windows that the dashboard on `review/review-dashboard` works with the real game: its tests pass, the server runs, and it can pull, build and test the test branch `review/review-dashboard-demo`. Report the results. Change nothing else.

## Isolation: stay out of Duncan's existing work

Another Claude Code session may be working in Duncan's main ShootScroll folder right now. Everything here happens in a separate, fresh clone, so nothing touches that folder or its `.git`:

- Clone from GitHub into a new folder. Don't use `git worktree`, `git fetch` or any other git command in Duncan's main folder, because those change its `.git` folder and can take its locks.
- Keep every folder this check makes under one new parent folder, `C:\Duncan\workspace\dashboard-check\`. The dashboard's review home (its own clone, branch folders and state) goes there too, never in the `..\ShootScroll-review` folder that Duncan's own dashboard will use later.
- Run the check server on port 8010. Don't stop, start or call Duncan's docs server on port 8000.
- Set `MSBUILDDISABLENODEREUSE=1` in this session, so the builds here don't reuse or leave behind MSBuild processes that another session's builds share. Don't run `dotnet build-server shutdown`, because that would stop the other session's build servers too.
- Godot keeps logs in one `user://` folder per project name, which every copy of the game shares. If the other session is running Godot tests at the same moment, its logs and these can mix. Ask Duncan before step 6 if you can't tell whether it is.
- Don't commit, push, merge or delete any branch, local or remote.
- Don't press or call Play, Send notes, Mark, Discard or Delete branch. Those are Duncan's.
- If a step fails, keep its output and go on to the next step only if it doesn't depend on it.

## Steps

Run in PowerShell. Replace the parent folder if Duncan's workspace is elsewhere; keep it outside his main ShootScroll folder.

1. Make the parent folder and a fresh clone on the dashboard's branch:

   ```powershell
   $env:MSBUILDDISABLENODEREUSE = '1'
   $check = 'C:\Duncan\workspace\dashboard-check'
   New-Item -ItemType Directory -Force $check | Out-Null
   git clone https://github.com/NZguy/ShootScroll.git "$check\ShootScroll"
   cd "$check\ShootScroll"
   git switch --detach origin/review/review-dashboard
   git log --oneline -1
   ```

   Expect the last commit to be "Record the host run on the rebased branch" or later.

2. Build and run the quick suite. Godot comes from `GODOT_BIN` or `.runsettings`, as usual.

   ```powershell
   dotnet build -nodeReuse:false
   & $env:GODOT_BIN --headless --path . --import
   dotnet test
   ```

   Expect 101 passed, including the six `StartArgsTests`.

3. Run the dashboard's own tests. They need Python 3.10 or newer and git. They use a stub in place of Godot, and their git repos are throwaway folders under `%TEMP%`:

   ```powershell
   python -m unittest discover -s tools/review/tests -t tools
   ```

   Expect 19 tests OK. These also cover the Windows-specific parts: ending a process tree with `taskkill`, and removing branch folders.

4. Check the game's start options. Each run opens a game window: close it once the first lines print.

   ```powershell
   & $env:GODOT_BIN --path . -- --game-log --start-room=res://Scenes/Rooms/BreachCompound.tscn --start-entry=from_hub
   & $env:GODOT_BIN --path . -- --game-log
   ```

   Expect `room_loaded room=BreachCompound entry=from_hub` from the first, and `room_loaded room=Hub entry=start` from the second.

5. Start the dashboard from the clone on port 8010, with a config that keeps its review home inside the check folder:

   ```powershell
   python -c "import json,sys; c=json.load(open('tools/review.config.json')); c['reviewHome']='../review-home'; json.dump(c, open(sys.argv[1], 'w'), indent=2)" "$check\check.review.config.json"
   $server = Start-Process python -ArgumentList 'tools/docs_server.py','--port','8010','--root','.','--review-config',"$check\check.review.config.json" -PassThru -WindowStyle Hidden
   Start-Sleep 5
   ```

   The dashboard's review home is now `$check\review-home\`: its own clone in `repo\`, branch folders in `branches\` and its state and logs in `state\`. This is the same layout Duncan's real dashboard will use in `..\ShootScroll-review\` beside his main folder.

6. Drive the API with a short script. Every POST needs the token and the Origin header:

   ```powershell
   $base = 'http://127.0.0.1:8010'
   $token = (Invoke-RestMethod "$base/api/review/token").token
   $h = @{ 'X-Review-Token' = $token; 'Origin' = $base }
   function Post($route, $body = @{}) { Invoke-RestMethod -Method Post -Uri "$base/api/review/$route" -Headers $h -ContentType 'application/json' -Body ($body | ConvertTo-Json) }
   function WaitJob { do { Start-Sleep 3; $j = (Invoke-RestMethod "$base/api/review/job").job } while ($j.state -eq 'running'); $j }

   (Invoke-RestMethod "$base/api/review/branches").cloneReady   # expect False before setup
   Post 'setup'
   $setup = WaitJob; $setup.state; $setup.lines
   Post 'refresh' | Out-Null
   (Invoke-RestMethod "$base/api/review/branches").branches | Select-Object slug, status, host, publisher, sync
   Post 'branches/review-dashboard-demo/pull'
   $pull = WaitJob; $pull.state; $pull.lines[-15..-1]
   Post 'branches/review-dashboard-demo/run' @{ suite = 'acceptance' }
   $run = WaitJob; $run.state; $run.lines[-10..-1]
   (Invoke-RestMethod "$base/api/review/branches/review-dashboard-demo").results.acceptance.tests
   ```

   Expect `cloneReady` False, then the setup job to pass and clone into `$check\review-home\repo`. Expect both review branches listed, with `review-dashboard-demo` as `new`, host `True` and publisher `remote` / `Duet: weapon bench`. Expect the pull to pass and create `$check\review-home\branches\review-dashboard-demo`. Expect the acceptance run to pass `demo_slice_route`, `inventory_and_bench` and `demo_slice_play`. That run opens game windows and takes a few minutes.

7. Check that the safety checks hold on Windows:

   ```powershell
   # A wrong Host is refused (expect 403).
   try { Invoke-WebRequest "$base/api/review/branches" -Headers @{ Host = 'evil.example:8010' } } catch { $_.Exception.Response.StatusCode.value__ }
   # A POST without the token is refused (expect 403).
   try { Invoke-RestMethod -Method Post "$base/api/review/refresh" -Headers @{ Origin = $base } -ContentType 'application/json' -Body '{}' } catch { $_.Exception.Response.StatusCode.value__ }
   ```

   Then confirm, without running git there, that nothing appeared in Duncan's main folder: list `C:\Duncan\workspace` and check that the only new folder is `dashboard-check`.

8. Leave the check server running for Duncan, so he can open the pages below, and tell him its process ID (`$server.Id`). When he's done he stops it with `Stop-Process -Id <id>`, and removes `C:\Duncan\workspace\dashboard-check` when he no longer needs it.

## Pages for Duncan

While the check server runs, Duncan can open these in his browser. They come from the check clone, not from his own docs server:

- The acceptance page, with his walkthrough under "Try it": `http://127.0.0.1:8010/docs/features/review-dashboard/acceptance.html`
- The Remote builds view: `http://127.0.0.1:8010/docs/#builds`. The Docs list on that page stays empty here, because the doc index is only built by `tools/docs-server.ps1`.
- How to use it: `http://127.0.0.1:8010/docs/remote-builds.md`

Without the server, he can open `C:\Duncan\workspace\dashboard-check\ShootScroll\docs\features\review-dashboard\acceptance.html` straight from Explorer.

## Report back

A short table, one row per step, with pass or fail and the key line of output (test counts, `room_loaded` lines, job states, status codes). For anything that failed, give the command, the last 20 lines of output and the log path (job logs are in `C:\Duncan\workspace\dashboard-check\review-home\state\logs\`). Say what you didn't run and why. End with the three page addresses above and the check server's process ID.
