# Plan

For anyone, person or agent, picking up this project. Last updated 2026-12-30.

## Goal

Turn an idea, a design document or a round of feedback into small features that inexpensive agents can build reliably. Prove this on game projects first, starting with Shoot n Scroll (Godot, C#). Then grow it into a "dim software factory": the user and an orchestrator set the design and acceptance criteria, and agents work towards them on their own.

## How it works

- **The main conversation manages.** It holds the wider context, talks to the user and writes planning records. Research, design pages, code, art and tests go to workers with clear ownership. Related work stays with the same worker while its context is manageable. Host configuration maps each role to its model.
- **Small features.** The user or an earlier step sizes each request so that one agent can build it. `feature-design` does not split it further.
- **Two points belong to the user:** approving a design, which hands it to implementation, and accepting the finished feature.
- **Agents decide and record.** When something changes along the way, the agent compares a few options, picks the best and carries on. The acceptance document lists each decision with the option not taken, so the user can make the other call.
- **Gates.** Design has three: agreed brief, independent review, your approval. Delivery has six: ready, built, proven, reviewed, documented, accepted. Each skill lists what makes a gate true.
- **Documents stay fresh** because every skill updates the ones it affects before it finishes.
- **A generic core with game additions.** Games add a demo slice, a scripted run and a playtest. Other software uses unit and integration tests plus the criteria the user sets.

## Phases

| Phase | Result | Done when |
| --- | --- | --- |
| 1. Skills | The nine skills and five agents here | One small feature and one small change have gone through the whole flow in Shoot n Scroll |
| 2. Tuning | Skills corrected from use, a codebase map for the game, one non-game project tried | Two features in a row that a builder finishes without model escalation |
| 3. Server | Go server with SQLite for features, slices, criteria, decisions and documents | The orchestrator and agents use it in place of `tracking.md` |
| 4. Dim factory | Agents pick up approved features without being started by hand | An approved feature reaches "ready for review" unattended |

The server comes third on purpose. The Markdown files in phase 1 carry the same fields as the planned tables, so using them tests the data model before any code depends on it.

## Status

- [x] Existing skills, pstack and three factory examples reviewed
- [x] First version of skills, agents and game settings written
- [x] Skills checked against the official guidance, and `feature-design` rewritten around research, interview, codebase and HTML design
- [x] `feature-delivery` rebuilt from the original skill with explicit gates, using the Copilot history of the weapon features
- [x] Useful parts of the eight older skills carried over
- [x] Second pass against the original skills and all of the user's Copilot messages since 2026-12-22
- [x] Popular game development skills reviewed for ideas
- [x] Best practices doc and the related skill edits approved in Plannotator, 2026-12-26
- [ ] Integ runner in Shoot n Scroll fails a scenario that logs engine errors
- [ ] Older skills deleted, and the game's docs pointed at the new ones
- [x] Skill text approved by the user in Plannotator, 2026-12-26
- [x] Installed to `~/.claude`, 2026-12-26
- [x] Shared skill routing and transcript guidance updated for Claude Code and Codex, 2026-12-29
- [x] Shared orchestration guidance updated to reduce overlapping investigations and repeated handoffs, 2026-12-29
- [x] Shared skill text and checked-in host-native agent files for Claude Code, Codex and Gemini (Antigravity), 2026-12-30
- [x] Codex worker model and context regression corrected in role files and shared guidance. Reinstalled and verified a native Luna checker with a clean context
- [ ] Confirm that each agent runs on its intended model in fresh sessions on all hosts
- [x] Skills moved to `software-skills` and installed again, 2026-12-26
- [x] Published as the `config` repository (GitHub `Configs`), 2026-12-26
- [x] Codebase map created for Shoot n Scroll, 2026-12-26
- [x] First features run through the flow: Player can lose and Estate guards
- [x] tstack and comparable packs reviewed, `retro` added and run on the first two long sessions, 2026-12-28
- [x] Added provider-agnostic `game-art-gen` skill and wired references into design, delivery, orchestration, small-change and playtest skills, 2027-01-01

**Next:** run the next features with one owner per investigation and reuse builders for related work. Use `retro` to compare usage on work of similar scope.

## Decisions

| Date | Decision | Not taken | Why |
| --- | --- | --- | --- |
| 2026-12-26 | Keep skills in their own project under `utils` | Inside the game repository | They will serve several projects |
| 2026-12-26 | One orchestration skill on Opus, the rest on Sonnet or Haiku | Opus or panels of models as default workers | Cost, and small slices do not need them |
| 2026-12-26 | Approval is a plain handoff. Changes are decided by the agent and logged | Hash-checked approvals and repeat reviews | Repeat reviews cost more than they caught |
| 2026-12-26 | The approved HTML design is the implementation brief | Separate slice files or a handoff document | Features arrive already sized, so a second document would only repeat the design |
| 2026-12-26 | `feature-design` runs in the main conversation | A designer subagent | Subagents cannot ask the user questions, and the interview is the core of the skill |
| 2026-12-26 | Skills read each repository's own `AGENTS.md` and docs | A separate settings file per repository | The game already documents its commands, tests and rules |
| 2026-12-26 | One delivery skill with six gates and a living acceptance document | Separate build and verify skills | It keeps the original process whole, and one document shows gates, remaining work, evidence and decisions |
| 2026-12-26 | One reviewer, once per feature | Several reviewers | Cost, and the orchestrator already checks the work |
| 2026-12-26 | Add `catch-up`, `writing-style` and `playtest-iterate` | Stay at six skills | Cheap, no subagents of their own, and the older game skills' iteration loop was missing |
| 2026-12-26 | Each feature is built on its own branch | Working on the main line | User preference. Commits and merges are handled case by case for now |
| 2026-12-26 | Retire all eight older skills | Keep some alongside | One set to choose from. See [pstack-selection.md](pstack-selection.md) |
| 2026-12-26 | Install to `~/.claude` | `.github/skills` in each repository | Documented as read by both Claude Code and Copilot in VS Code, with one copy to maintain |
| 2026-12-26 | Game craft advice lives in `docs/game-best-practices.md` in each game, with a starter in `feature-design/assets` | Putting it in the skills | It is advice, not a gate. Agents read one section when they need it, and each game can change its copy |
| 2026-12-26 | At most two rounds of review and fixes per feature | No limit | Protects usage |
| 2026-12-26 | The repository is `config`, with the skills in `software-skills` | `config/skills`, or a repository named after the skills | User preference. `config` can hold other kinds of settings later |
| 2026-12-27 | Each feature's acceptance page opens with What changed and ends with a merge description; after merge, tracking marks it merged and its branches are deleted with the user's OK | Keeping merged branches as the record, or a separate changelog | User: the dashboard shouldn't fill up, and past features should be read in the docs viewer, not the branch list |
| 2026-12-27 | Finished features are published to a `review/<slug>` branch with a manifest, by local and remote sessions alike. The user reviews them on their own machine and merges | Agents merging after their own gates, or CI builds | User rule: the main line only gets work confirmed locally with integs and a live playtest. Shoot n Scroll's Remote builds dashboard reads these branches |
| 2026-12-28 | Every review comes with an integration test the user runs on their machine, and a demo slice that lands them in the change unless the user decided while designing that it isn't needed. Core skills describe both in terms that fit any software, and game detail stays in `references/game.md` | Steps to try it by hand only; a fixed exception for art or data-only changes | User: without both, they can't tell what to evaluate. The designer decides case by case, and the process is meant for all kinds of software |
| 2026-12-28 | Merge the main line into a feature branch, and rebase only a branch with no merge commits that hasn't been pushed for review; docs-only changes outside a feature go straight to the main line when a commit is wanted | Always rebasing; a branch and review for every change | User preference from the Shoot n Scroll work. A rebase flattens earlier merges and repeats their conflicts, and backlog edits don't need a review |
| 2026-12-28 | The backlog is epics and features in `docs/roadmap.json`, with a page per epic in `docs/epics/`, and one feature at a time goes to full design | `docs/features/backlog.md` as a flat list | Shoot n Scroll outgrew a flat list. Epics keep related ideas together, and designing only the next feature keeps design effort on work about to happen |
| 2026-12-28 | Take review severity, the drift check, the bug-diagnosis loop, a standards check and a `retro` skill from other packs. See [pstack-selection.md](pstack-selection.md) | Installing a pack; a pull request skill now | They overlap with these skills. Pull request skills only help at work, so they wait until then |
| 2026-12-28 | The conversation that talks to the user does not build, not even one-line fixes. A `designer` agent writes the design page, and each part and each round of feedback gets a fresh `builder`. The skills say that the user has asked for agents | One long builder per feature, building in the main session, or Opus writing the design page | User decision. Measured: long contexts are where usage goes. Claude Code tells sessions not to start agents unless the user asks, so the skills have to say it. This replaces the 2026-12-26 choice against a designer agent only for the page: the interview stays in the main conversation |
| 2026-12-28 | Keep one independent review per feature | Skipping it for lower-risk changes | Reviews were about 6% of measured usage and found problems that would have lost work |
| 2026-12-28 | Agents commit locally on feature branches as gates pass, parts work and feedback rounds finish. Pushes to the main line and merges still wait for the user | Committing only when asked | User decision. The retro found a feature with 67 uncommitted files and no commits after its first part was approved |
| 2026-12-28 | Where a project has a report command, the conversation the user talks to sends one note for each published round: what is different, what to look at first, and what the user needs to do. A block is worded as a question with a recommendation, and is cleared once answered | Progress notes, or a note from each agent | User: reports should shape what agents tell them, without agents reporting all the time. The status already shows stages and gates |
| 2026-12-28 | The infrastructure roadmap is kept here, in `docs/roadmap.json` and `docs/epics/`: the dashboard, sessions, phone and work queue. Shoot n Scroll keeps the game's. Its dashboard shows both. The order now leads to working away from the PC | One roadmap in the game's repository; moving the dashboard's code here now | User decision. The tooling is meant for more projects than the game. The code moves when a second project needs it |
| 2026-12-28 | Agents report a feature when they start on it. Approved means that a design can be handed to an implementation agent, not that building starts. Several can be approved before any is built | A hook that reports by itself, a new "designed" status, and a skill section that builds everything approved | A hook knows only the folder, not the feature. Approved already means designed and accepted. User decision: building approved work by itself belongs to the factory, later |
| 2026-12-29 | Keep one set of shared skills and route roles across Claude Code and Codex; host configuration selects each role's model | Per-host copies of the workflow | The role, brief and delivery gates are shared across hosts |
| 2026-12-30 | Keep identical shared skill text and check in Claude Markdown and Codex TOML role files directly | Generate Codex roles from Claude role files during installation | Native files make each host model and configuration visible in version control and remove a conversion step |
| 2026-12-30 | Add native Antigravity/Gemini role files in `.gemini/agents/` (`Gemini Helium (Low)` for scout/mechanic, `Gemini Neon (Medium)` for builder/designer/checker, `Gemini Neon (High)` recommended for orchestrator) and `-Gemini` / `--gemini` installer flags | Generic model tier aliases (`flash_lite`/`flash`/`pro`), Carbon, or a converter script | Explicit thinking levels match the checked-in native pattern, balance usage with first-pass reliability, and leave Claude and Codex unchanged |
| 2026-12-30 | Configure Codex builder, designer and checker on `gpt-6-luna`, with clean worker sessions and file-based phase handoffs | `gpt-6.2-sol` for those workers, inherited conversation context, and repeated test polling | The main conversation started at 136k input tokens and workers started around 141k–193k. The account meter moved from 0% to 100% in about 24 minutes, with 30 wait calls across the round. Usage was already about 89% when the full game suite started. The worker roles had become the same tier as the orchestrator when it moved to Sol |
| 2026-12-29 | Give each investigation one owner and reuse workers for related work and corrections while their context is manageable. Keep a fresh independent checker and verify the evidence for each gate | Starting a new builder for each part, gate or correction | The compatibility task had overlapping investigations and repeated handoff fixes. This revises the fresh-builder rule from 2026-12-28 |
| 2026-12-29 | The dashboard server, its commands, tests, documents and records move here from Shoot n Scroll, ahead of a second project. The game keeps only its own settings and records | Waiting until a second project needs it (the choice of 2026-12-28, which this replaces) | User decision |
| 2027-01-01 | Add a shared, provider-agnostic `game-art-gen` skill with resolution-budget batching, style-anchor reuse, free blockouts, single-pass generation, and projection guardrails | Putting image-gen rules only in one game's docs, naming the skill after one provider, or locking it to fixed 16–24 sprite sheets | Observed in Shoot n Scroll and prior-art research: agents fell back to PIL programmer art, exhausted rolling 2–5h quotas with small sheets and auto-refinement passes, drifted off camera projection, and needed one general rule set covering sheets, animations, tiles, UI, and mockups |

## Ideas for the review server

The dashboard, a local server, lives here ([how to use it](dashboard.md)) and is meant to become generic: today it shows one project at a time. Its plan is in [roadmap.json](roadmap.json), with [the order of work](epics/work-queue.md#the-order-across-the-tooling-epics). Other ideas the user has raised, not yet designed:

- **Phone-friendly reviews.** The user is often away from the desktop. Each review could carry a few screenshots and a short page that reads well on a phone, so a review can start before they sit down to play it.
- **Budget and usage tracking.** Show what the agents' work is costing against a weekly allowance, check it at each delivery gate, and suggest a clean stopping point before the limit, with fewer helpers at once when it runs low.

## Open questions

- The Git process beyond one branch per feature: who commits, and how branches are merged. Partly settled on 2026-12-28: see Decisions. Still open: how branches from parallel slices are merged.

## Shoot n Scroll doc conflicts

Found while reading the game's docs on 2026-12-26. Agents may trip over them until they are fixed.

- `development.md` calls engine cases in `Tests/Integ/` retired, then says to add tests there.
- The expected gun count is 19 in `development.md` and 20 in `AGENTS.md`.
- `design.md` says `GameFeature` has only `Stealth` and `ArcadeSwarms`, then uses `HoldEnemiesInPlace`.

## Lessons from earlier features

From the Copilot sessions for the weapon baseline and weapon bench. The skills are written to prevent these.

| What happened | Now handled by |
| --- | --- |
| A demo run passed while the player shot at walls, or enemies were invisible | Demo run must use the feature and assert its effect. Screenshots are looked at |
| Agents stopped to ask whether to continue | Approval covers the work up to review |
| Docs and the list of remaining work went stale | Living acceptance document, and a documentation gate |
| Checks were left to the user that a script could do | Only judgment is left to the user |
| A feature was reported complete with parts missing, or with checks the user had not done | Criterion map, independent review, explicit acceptance |
| Stale approvals blocked work | Adjustments are made in the design without a new approval |
| A list of playtest requests came back partly done, or with different values | Every point is a row under Feedback, done in full with the exact values |
| A visual bug was reported fixed several times while the user still saw it | Look at the same screen or page the user sees before calling it fixed |
| The user could not tell what had changed in a revised design | A "Changed since the last review" section |
| The demo level was rebuilt several times because its size was never agreed | Size, areas and length are settled in the interview |
| The user had to ask for a link, or how to start the docs server | Every document is presented as a link that opens |
| A direction document was tracked as a feature | Feature folders are only for work to be delivered |

## Trial log

One row per feature or small change: what was run, whether the build passed first time, where a bigger model was needed, and what to change in the skills.

| Date | Work | Passed first time | Escalations | Lesson |
| --- | --- | --- | --- | --- |
| 2027-01-02 | Empire's first feature, `first-village`, ready for review | Yes, but its build showed no run buttons | None | The run commands and Godot's path were only on the feature branch, and the dashboard reads them from the main folder. Setting up a new project now puts them on main before the first feature (`orchestrate`'s new-game reference and `add-a-project.md`). Chosen over a warning in `feature.py` |
| 2027-01-01 | Added `game-art-gen` skill and wired references across workflow skills | Skill created and linked across Claude Code, Codex, and Antigravity | None | Shoot n Scroll city-themes art pass hit three failure modes: PIL rectangle programmer art, rolling 429 quota burn from small sheets + automatic second refinement passes, and 3/4-tilt perspective drift. Prior-art review broadened the skill from fixed 16–24 sprite sheets to general `game-art-gen` with resolution-budget batching, style-anchor reference images, flat-2D/UI/tile support, explicit 1-pass prompts, projection checklists, and provider-aware fallback |
| 2027-01-01 | Added `wrap-up` skill and tightened session handoff guidance in `orchestrate` and `feature-delivery` (`7c0436a`) | Yes; installed and verified across Codex, Antigravity, and Claude Code | None | Antigravity Claude Opus used a 5-min TTL (two breaks rewrote 111k uncached tokens) and two Claude Code Opus threads ran 3,139 and 3,485 calls over 3.5–6 days (20–26 compactions, 1h main TTL / 5m subagent TTL). Prefer one thread per feature/task and a warm-cache handoff + fresh session over `/compact` after a break |
| 2026-12-30 | Codex worker model and orchestration regression | All five installed profiles parsed as Luna. A native Luna checker started at 15,947 input tokens with a clean context | None | Match role tiers to the orchestrator, inspect only the active feature and phase, use clean workers and file-based phase handoffs, and arrange one completion handoff per long test run. Keep each project's test instructions aligned with the shared delivery tiers. |
| 2026-12-30 | Gemini (Antigravity) native agent roles, installer flags, and `retro` transcript path | Installer verified; fresh-session role routing remains to be tried | None recorded | Keep native agent configs per host with explicit thinking levels, and grant `scout` read-only `run_command` so it can list and search files in Antigravity |
| 2026-12-29 | Delegation guidance update after the compatibility task | Guidance smoke trial only | None recorded | The compatibility task took 17 agent launches, 247 execution calls and 625k fresh input tokens, with overlapping investigations and repeated handoff fixes. This smaller task is a smoke trial. Compare usage on a future task of similar scope |
| 2026-12-29 | Shared skills and role routing across Claude Code and Codex | Shared skill routing and transcript guidance were updated; fresh-session role routing remains to be tried | None recorded | Keep the workflow shared and let host configuration choose each role's model |
| 2026-12-28 | `level-map` in Shoot n Scroll, designed from a running session | Not applicable | None | For the whole interview the dashboard showed nothing for it, and showed the session on an older fix, because `feature-design` set the status only when the brief was saved. It now sets it first |
| 2026-12-28 | Shoot n Scroll's work database, checked against every skill before its merge | Not yet: the skills are only read against it, not tried | None | No skill said how to clear a block, or which agent speaks for a round, so a builder and the main conversation could both have sent the same note. Watch the next feature for too many notes |
| 2026-12-28 | Retro over the two long local sessions, 2026-12-26 to 12-28 | Not applicable | None | Input tokens, mostly cached: about 298M in the two main Opus sessions, 158M in all subagents. Three builder runs were 105M of that, and all 21 `checker` runs were 25M. Contexts averaged about 210k to 250k tokens per step. From 12-27 09:00 the main sessions built features themselves. All 7 general-purpose agents ran on Opus. Now the skills hand building to fresh builders and always name an agent |
| 2026-12-28 | Same retro: Level plans and Rooms by name | The user had to ask three times whether the work still served the original goal | None | Designs open with a Goals table in the user's words, and the reviewer checks it |
| 2026-12-28 | Same retro: status | The user asked at least four times what was running or where things stood | None | `orchestrate` says what each agent is doing when it starts |
| 2026-12-28 | Same retro: demo runs | Test advice given on 12-26 was saved in memory, which builders cannot see | None | The advice is now in `feature-delivery/references/game.md`, and briefs carry the user's preferences |
| 2026-12-28 | Two days of Shoot n Scroll features in Duet cloud tasks (art passes, inventory, procedural city) | Not recorded per feature | None | The user couldn't tell what to evaluate in a review without a test to run and a way straight in, so every review now names an integration test and a demo slice. Branch hygiene and the epic backlog written into the skills |
| 2026-12-27 | Shoot n Scroll documentation update, done in chat | The review was handed over as loose files, and the user expected it on the Builds page | None | `small-change` now says that a change the user wants to look over goes on the project's review page, documents included. Documents they don't ask to review still go straight to the main line |
| 2026-12-27 | Shoot n Scroll's Remote builds dashboard, run through `feature-design` and `feature-delivery` in a Duet cloud task | Design yes; delivery needed two review rounds (10 findings, mostly ways unpushed work could be lost) | None | Report each gate as it passes, and name what is running before any step over a minute, because the user can't see a remote box. Added the publish-for-review step and dashboard notes to the skills |
| 2026-12-27 | Same dashboard, after merge | The skills said nothing about the merge description or the branch after merge | None | Added What changed, the merge description and an after-merge step, so the docs keep the record and branches can go |
| 2026-12-27 | Same dashboard, before merge | The user asked how it tells local and remote sessions apart; it couldn't | None | Publishing now names the publisher (local or remote, plus session name or ID), and a second session on the same feature uses its own slug instead of force-pushing |
| 2026-12-26 | `feature-design` trial on a made-up active reload, using part of the game's code. Opening interview, then the document, by separate Sonnet agents | Yes, for both | None | Read the project's design doc before researching. Settle a value for every rule in the interview. Show open questions at the top of the page |
| 2026-12-26 | First real use of `feature-design`, on "Player can lose" in the game | Interview worked | None | The user was asked to approve `brief.md` and took it for the design. The first document they review is now the HTML page in Plannotator, and the brief is a record for agents |
| 2026-12-26 | First real use of `feature-delivery`, on "Player can lose" in the game | In progress | None | The user found a baseline test run, tests after each step, and breaking code to prove a check fails to be wasted tokens. Tests now run only when the feature is complete: the quick suite and the feature's new tests. The user decides when to run wider regression checks |
