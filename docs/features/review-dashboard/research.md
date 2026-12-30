# Reviewing ShootScroll builds and test results remotely: options

Research for the first step of `feature-design` (prior art), 2026-12-26. Nothing in the repos was changed, no tunnel or server was opened, no account was made.

## What the research found

**This cloud computer (the Duet box).** Outbound traffic goes through a filtering proxy. GitHub (api and uploads) is reachable. The hosts that Tailscale, Cloudflare Tunnel and ngrok need are refused by this session's network settings (checked 2026-12-26), and the box takes no inbound connections. So nothing on this box can be reached live from your PC. What it *can* do is push to GitHub and publish private Duet pages that only you can open.

**Web builds of C#.** Still not possible in official Godot. Issue godotengine/godot#70796 is open; in June 2026 a maintainer locked it, saying the Foundation is "evaluating solutions". The official prototype (draft PR #106125) is described by Godot as "very brittle", needs matching .NET versions, and its demo .pck was 72 MiB. Godot 4.8 (stable 10 Dec 2026) makes .NET 10 the minimum for C# and does not mention web export. A browser build therefore means rewriting the game and its tests in GDScript (no C#-to-GDScript converter exists) or waiting with no timeline.
Sources: https://github.com/godotengine/godot/issues/70796 , https://godotengine.org/article/live-from-godotcon-boston-web-dotnet-prototype/

**Windows builds from Linux.** Godot lists Windows as a supported C# export target, and the common CI actions (firebelley/godot-export, chickensoft-games/setup-godot) export Windows builds from ubuntu runners with .NET. Not yet tried on this project. A C# Windows export is an exe, a .pck and a folder of .NET assemblies; one forum report puts a typical one at about 75 MB zipped.

**GitHub free plan, private repo.** About $12/month of Actions compute (roughly 2,000 Linux minutes), 500 MB of artifact storage, artifacts kept 1 to 400 days (set per repo). Downloading an artifact needs a token with Actions: read.
Source: https://docs.github.com/en/billing/concepts/product-billing/github-actions

**Duet private pages.** A page is private to you by default, can include its own files (screenshots, JSON) up to 32 MiB each, and opens on your phone or PC. It can't start a download, so it suits reports, not game builds.

## Options

### 1. CI builds every push, a launcher on your PC runs the latest (recommended for playtesting)
- **How:** a GitHub Actions workflow on an ubuntu runner builds the Windows export, runs `dotnet test` and the integ suite under xvfb, and uploads two artifacts: the game zip and the test results (result.json, report.log, screenshots, acceptance.html). On your PC, a small PowerShell launcher (`play.ps1 <branch>`) uses `gh run download` with a read-only token to fetch the newest build for that branch, unzips it to a versioned folder and starts it.
- **Works from:** any box that can push a branch, including this one. Nothing listens anywhere.
- **Setup:** an `export_presets.cfg` (Windows), a workflow file, the launcher script, and a fine-grained token (ShootScroll only, Actions: read) saved in Windows Credential Manager. Roughly half a day of work, most of it proving the Linux-to-Windows C# export.
- **Security:** strongest of the options. No inbound ports or public URLs. The token can only read that one repo's Actions artifacts.
- **Per iteration for you:** run one command or a desktop shortcut. It downloads the whole build each time (estimate 50 to 100 MB) but automatically. A later improvement could cache the runtime and fetch only the changed game files.
- **Limits:** 500 MB storage means short retention (2 to 3 days, or keep only the latest per branch). The free compute covers a few hundred builds a month if a build takes 5 to 8 minutes. Export templates get cached so they aren't downloaded each run.

### 2. The box builds and uploads to a GitHub pre-release (variant of 1)
- **How:** the remote box exports the Windows build itself and attaches the zip to a pre-release in the private repo. The same launcher reads releases instead of Actions artifacts.
- **Pros:** no Actions minutes, faster when the box already has a warm build.
- **Cons:** every box needs Godot's export templates installed, the build depends on that box's setup, and tests don't run anywhere neutral. Release storage limits not confirmed.

### 3. Test results as a private Duet page (recommended for integs, works today)
- **How:** after a run, Duet publishes the feature's `acceptance.html`, the integ summary and the screenshots as a private page and sends you the link. Pairs with option 1 for the game itself.
- **Setup:** none beyond a convention in the skills (for example, `feature-delivery` ends by publishing the acceptance page).
- **Security:** private to your Claude account; nothing exposed from the box.
- **Per iteration:** tap a link. Works on your phone too.
- **Limits:** only Duet can publish these; other boxes would use the CI artifact (option 1) instead.

### 4. A secure tunnel from a box you run (not possible from Duet's box)
- **How:** on your own VPS or PC, `tailscale serve` (tailnet-only, not Funnel) or Cloudflare Tunnel with Access exposes the docs server, plannotator or reports to your devices only.
- **Security:** good, and close to what you've used before. Tailscale Serve is reachable only inside your tailnet.
- **Limits:** blocked on this cloud computer (the hosts are refused). It also gives you documents, not a playable game, unless combined with streaming (option 5b).

### 5. Play in the browser
- **5a. Web build:** needs a GDScript rewrite of the game and its 95 tests, or a brittle unofficial .NET web fork. Large cost; I suggest revisiting when Godot ships official C# web export.
- **5b. Stream the game window** from a box (for example Selkies over WebSockets behind a tunnel): no GPU here, so it renders on the CPU, and expected input lag is too high to judge game feel. Also needs a tunnel, so not possible from this box.

### 6. itch.io restricted page with butler (alternative to the launcher)
butler uploads only the changed bytes, and a restricted or draft page hides the game. It needs an itch account and an API key on the box, and whether the itch app auto-updates restricted games is unconfirmed. Weaker on security and control than option 1 for little gain.

## Recommendation
Option 1 for playable builds, plus option 3 for test results. It needs nothing inbound and no third-party host, works from this box and any other, and costs you one command per iteration.

## Open questions for the design interview
- Launcher form: a PowerShell script and shortcut, or a small tray app that shows available branches?
- Which pushes build: every branch, or only branches you mark (to save compute)?
- In CI: quick integ suite every push, full suite on request?
- Retention: keep the latest build per branch, or the last N?
- Does the export need a Debug build (with the debug weapon panel) as well as Release?
- Stay on Godot 4.7.2 (.NET 8) for now, given 4.8 needs .NET 10?

---

# Round 2 (2026-12-26, after Duncan's feedback)

Duncan's constraints: as little dependence on GitHub as possible (OK if free); no unplaytested code on main, only deletable feature branches; new builds presented with no human step; fit into his small local Python server (tools/docs_server.py), and be generic enough to move into Configs later.

## What else was checked
- This Duet box can't be given more network access: it doesn't run in a user-defined environment, so its allowed hosts can't be edited. Its only ways out stay GitHub and Duet itself (private pages, files in the app).
- No computer is connected to Duet by Remote Control, so Duet can't hand files to a session on his PC today.
- His local server is 43 lines of Python (ThreadingHTTPServer on 127.0.0.1:8000 serving the repo, with docs/index.html as the index). It is easy to extend.

## New option A: pull the code, build and play on his PC (new recommendation)
- **How:** the agent pushes only to review branches (for example `review/<feature>`), never main. His local server polls the remote every minute or so (`git ls-remote`), and for each new review commit it makes a `git worktree`, runs `dotnet build` and the quick tests (`dotnet test`, which includes the quick integ suite), and lists the result on a localhost page: branch, commit message, test results and screenshots, and a **Play** button that starts `godot --path <worktree>`. Accept merges the branch; Discard deletes the worktree and the branch.
- **Why it fits:** the "build" that travels is a git diff of a few KB, not a 50 to 100 MB export, so nothing has to be hosted and no Actions minutes or storage are used. GitHub is used only as a plain git remote; any git remote works for boxes that can reach one. Everything lands in his existing server with no human step. Config per project (remote, build, test and run commands) makes it generic for Configs.
- **Needs:** Godot 4.7.2 .NET and .NET 8 on his PC, which he already uses to develop.
- **Security:**
  - Nothing inbound; the server only makes outbound git fetches with his existing credentials.
  - Real risk: building and testing automatically means running code an agent wrote, as soon as it arrives (MSBuild steps run during `dotnet build`). Limit to his own private repo and review branches, and optionally run build and test inside Windows Sandbox.
  - A Play or Accept button on a localhost page can be triggered by other websites he visits (cross-site requests to 127.0.0.1). The server needs a per-session token and an Origin check on every action.
- **Untested code:** stays on review branches until he accepts. Deleted branches stop being visible, though GitHub can keep unreferenced commits for a while.

## Option B (still the runner-up): GitHub Actions on review branches only
Same idea as option 1, but the workflow runs only on `review/*`, and his local server polls the Actions API and downloads artifacts itself, so no human step. Free while within the plan's $12/month of compute; with no payment method on file, jobs stop instead of charging. Better when the PC shouldn't need Godot installed, but it adds the GitHub Actions dependence he wants to avoid.

## Other ideas checked
- **Duet private pages for results:** still useful for reading results on his phone, but his server can't fetch from them (they need his Claude sign-in), so they can't feed the local server.
- **Remote Control:** the Claude desktop app could run a Duet session on his PC that pulls and builds. Not set up today, and those sessions may use plan usage rather than the Duet credit (unconfirmed), so not recommended.
- **Boxes he runs himself:** with Tailscale, a box could push to a git remote on his PC or tailnet, which removes GitHub entirely. Not possible from the Duet box.
- **Browser play:** still blocked for C#. Option A's Play button gives the click-a-link experience without a web build.

## Questions for the design interview
- Review branch naming, and whether review work goes to the main repo or a separate private review repo.
- Should the server also run the full integ suite, or only quick, plus the agent's own run results?
- Run builds in Windows Sandbox, or directly?
- Server UI: extend docs/index.html, or a separate review page?
- Where the generic version lives in Configs (a tool folder plus per-project config file).
