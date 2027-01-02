---
name: feature-delivery
description: Implements an approved feature design and carries it through tests, an end-to-end or demo run, evidence, review and documentation to the user's acceptance. Use when a design in docs/features is approved and should be built, or when asked to implement, continue, finish or verify a feature.
---

# Feature delivery

Take an approved design all the way to something the user can try and accept. The design's scope and acceptance criteria are the target: complete all of them, and do not add to them.

For a game feature, read [references/game.md](references/game.md) before starting.

**Who builds.** In the main conversation, delegate implementation and tests to `builder` agents as `orchestrate` describes under Building in parts. If you cannot start agents, tell the user and ask before building here.

**If your brief names one part of the feature,** do gate 1 first if the acceptance document does not exist yet. Then build only that part with its tests, and check that the project compiles and those tests pass. Leave the other suites and the end-to-end run to the builder that finishes the feature. Commit, update what is done and what remains in the acceptance document, and return.

**Status.** Each feature has one status. Where the project's docs give a status command, use it at each step marked **Status**, and commit the file it writes with the work. Otherwise write the same stage in `docs/tracking.md`. The order of features is the backlog in `docs/roadmap.json`, described in the `orchestrate` skill, or wherever the project's docs say it is kept. On a cloud computer, commit and push `feature/<slug>` after each status change, because that is how the user sees it.

**Commits.** Commit locally on the feature branch, without asking, each time a gate passes, a separate part of the feature works, or a round of feedback is done. Check first that you are on the feature branch, and add only this feature's files by name, because another session's changes may be in the same folder. If the project's instructions forbid it, follow them and tell the user what is uncommitted. Pushing to the main line and merging always wait for the user.

**Bringing in the main line.** Merge the main line into the feature branch. Rebase only a branch that has no merge commits and has not been pushed for review, because a rebase flattens earlier merges, makes you resolve their conflicts again, and needs a force-push.

**Resuming a branch the main line has moved past.** Before merging, read what changed on the main line since the branch left it, in the areas this feature touches. A merge without conflicts does not prove the feature still fits. Then choose:

- **Update:** the goal and the approach still hold. Merge the main line and carry on.
- **Rework:** the goal holds, but the main line now does this differently. Describe the smallest rewrite and ask the user before starting it.
- **Close:** the main line already solved it, or it is no longer worth finishing. Show the evidence and let the user decide.

## Gates

Work through these in order. Each gate has to be true, with evidence, before the next stage starts. If something later breaks an earlier gate, go back to it.

| Gate | True when |
| --- | --- |
| **1. Ready** | The design is approved, and every criterion is mapped to work and a check |
| **2. Built** | Every in-scope item is built, with its tests written |
| **3. Proven** | The quick test suite and the feature's new tests pass, and the end-to-end run the design names exercises the feature and asserts its effect |
| **4. Reviewed** | You have looked at the evidence, an independent review has run, and no confirmed finding breaks a criterion |
| **5. Documented** | The acceptance document and every affected project document are true, and the review has its integration test, and its demo slice unless the design skips it |
| **6. Accepted** | The user has tried it and said they accept it |

Carry on through gates 1 to 5 without asking whether to continue. The approval of the design covers this work. Stop only when no option lets it continue, then set the **Status** to blocked, and record the blocker, your recommendation and the next step. Word the reason as a question the user can answer without opening anything else, with your recommendation. Once they answer, set the **Status** to its stage again, which clears the block.

If you are a subagent, stop where your brief says, or after gate 5, and return your report. Whoever sent you presents the feature to the user.

## The acceptance document

At the start, copy [assets/acceptance-template.html](assets/acceptance-template.html) to `docs/features/<slug>/acceptance.html`. Keep it current as you work, because it is how the user, or another agent, sees where things stand:

- which gates have passed
- what is done and what remains
- each criterion, its check and the actual result
- decisions made along the way
- failures, including ones later fixed
- the user's feedback, one row per point, until each is dealt with

Remove an item from the remaining list only when it is finished. If the user agrees to drop one, record that.

## 1. Ready

1. Read the design, the project's `AGENTS.md` or `CLAUDE.md`, and its test documentation. If the design is not approved, return to the user.
2. Fetch from remote (`git fetch origin`) and compare the design with `origin/main`, the current code, and Git state. Leave unrelated uncommitted work alone. Create a `feature/<slug>` branch from `origin/main` (in a dedicated worktree when the repo uses worktrees) if you are not on one.
3. For each criterion, write down the work that delivers it, the check that proves it, the actions that check performs and what it asserts.
4. **Status:** building. Set it again, with the gates passed and the next step, as each gate passes.

## 2. Built

1. Build in steps that each leave the project working. Reuse existing patterns and assets, and make new ones reusable. When something is replaced, move its callers and delete the old version. For new or regenerated game art, use the `game-art-gen` skill instead of drawing programmer art in code.
2. Add unit tests for new logic and its edge cases as you go. Test behavior, not internals. When a test fails, fix the code, and change the test only if it was wrong about the intended behavior.
3. Keep test-only code out of release builds, using the project's own mechanism. List it in the acceptance document, and make a release build to confirm it is left out.
4. Send long test runs and log reading to a `mechanic` agent where you can start one, and check the results yourself.

When the design leaves something open or turns out not to fit, compare two or three options quickly, choose the best and keep going. Record the choice in the acceptance document with the option not taken and the effort to switch, and update the design to match.

## 3. Proven

1. Write or extend the end-to-end check the design names. It uses the feature the way a person would, through real input, and asserts the result a person would see.
2. Test once the feature is complete, at the tier the change needs:
   - **Behavior changes** (code that changes what the game or tool does): the project's quick suite, the feature's new tests, and the end-to-end checks for the areas the change touched.
   - **Changes that don't affect behavior** (art, documents, data that only changes looks or wording): the quick suite and the checks for the touched areas only, such as a screenshot tour of the rooms whose art changed. Skip the full integration run.
   - **The full suite** only when the user asks, or when the change reaches shared code that most areas depend on.

   Say in the acceptance document which tier ran and why.
3. Read the output. A run that did not finish, logged new errors, or passed without exercising the feature does not count, even if it reports success. Find the cause of a failure from logs, state or a screenshot before changing anything, and report one that passes only on a rerun as intermittent.

## 4. Reviewed

1. Look at the evidence yourself: screenshots, output and logs. Compare it with the experience the design describes. Something you have not looked at is unverified, so say so.
2. Look for what would disappoint the user, and fix what is in scope before they see it.
3. Have a fresh read-only agent (`checker`) review the diff against the design and the repository's documented standards. It rates each finding as a blocker, should fix or nit.
   - Rerun the command behind each blocker and should fix, and judge the severity yourself. Fix those that hold up with the smallest change, and rerun the affected checks. If a finding is wrong, record why in one line. List nits without fixing them.
   - Run a second round only if a blocker or should fix was open, or behavior changed since the review. Give it the earlier findings and what changed since, and have it check only those.
   - If the fixes start to grow the feature noticeably, stop and ask the user, because the review is now adding scope.
   - Stop after two rounds, and list what is left under Problems. Reaching the limit is not a pass. If what is left breaks a criterion, set the **Status** to blocked with the reason. If you cannot start an agent, leave this gate open and say so in your report.
4. Try to automate each check still marked for the user. Leave them only what needs a person's judgment.

## 5. Documented

**What the user reviews.** A feature reaches the user with two things, because without them they cannot tell what to evaluate:

- **An integration test** they can run on their own machine with one command. It exercises the change end to end and reports pass or fail. Usually it is the end-to-end run from gate 3.
- **A demo slice:** a runnable entry point, such as a command, URL, fixture or sample data, that lands them in the changed part with nothing to set up first. The design says what it is. The user may decide while designing that a feature needs none, and the design then records that choice.

Do not publish for review without the integration test, or without the demo slice unless the design records that it is not needed. Name each in the acceptance document's Try it section and in the review report, with the exact command, or say that the design skipped the demo slice.

1. Finish the acceptance document. Open it with a short **What changed** section: what is different for the player or user, which parts of the code it touched, and the follow-ups left. It stays as the record of the feature in the project docs after merge, so keep it true without the branch. Copy the few screenshots it shows into `docs/features/<slug>/screenshots/`, because test output gets overwritten. Open the page, and test its instructions by following them.
2. Update every document the change made untrue: design docs, test catalogue, commands and code index.
3. Record problems outside the feature's scope in the backlog, or where else the project keeps future work, not as unfinished parts of this feature.
4. Write the merge description from the What changed section: a one-line title, the summary, how it was checked, follow-ups, and a link to the acceptance document. It is the pull request's body, or the merge commit's message when the user merges with Git directly. Put it at the end of the acceptance document so whoever merges can copy it, and update it after each round of feedback.
5. Make it ready for review. If the project's docs describe a review manifest, write it, with the host's test results and who made it (local or remote, and the session's name or ID) where the format allows, and commit everything on `feature/<slug>`. **Status:** ready for review, and fix what the status command warns about. On the user's machine that is enough for them to try it from the project's dashboard, if it has one.
6. Then publish. If the project's docs describe a review branch, always push to it with `git push origin feature/<slug>:review/<slug>` on both local and remote computers. This is the copy on the Git host, and the only way to try work from a remote computer. It needs no approval from the user: only merging to the main line does. If the push fails, report the error — local review can still proceed on the user's machine while the feature stays ready for review. If the review branch already belongs to another session, use a slug of your own rather than force-pushing. Do not merge to the main line on your own. The user merges after confirming the feature on their own machine, or asks you to. On a remote computer, also publish the acceptance page where the user can open it in their app (for example, through the host's page publishing tool), as feature-design's step 6 says.

## 6. Accepted

**Local approval test.** Once the unit and end-to-end tests pass, the user tries the feature on their own machine before anything is merged. Have a running version ready for them where you can, with a few short steps to follow. On a cloud computer, publish it for review and give the steps to run it locally. Merge nothing until they approve what they tried.

Give the user a short message: a link they can click to open the acceptance document, where to try it, the review branch if it was published, the command for the integration test, how to open the demo slice if there is one, the decisions worth a look, and what needs their judgment.

**Note.** If the project's docs give a report command, the conversation the user talks to also sends one note for each published round, once it has checked the result: what is different now, what to look at first, with a picture if it can be seen, and what the user needs to do. Send no progress notes, because the status already shows those. If you are a subagent, send none and put it in your report.

List every point of their feedback in the acceptance document, deal with all of them, rerun the affected gates and present it again. Use the exact values they give. If they say a problem is still there, it is: look at the same screen or page they are looking at, and do not report it fixed until you have seen it fixed there. Reversing a decision is a normal change. Only their explicit acceptance passes this gate, and asking you to merge after trying it is acceptance. Tests, screenshots and silence do not, and a check they have not done is never recorded as done.

If the user's notes arrive in the feature folder, such as `playtest-notes.md` sent from a review dashboard, treat each new note as feedback in the same way. **Status:** building while you work on feedback, and ready for review when the new round is committed and proven.

Then record the acceptance and date in the document. Merge or push only when the user or the project's instructions say so. Publishing for review in gate 5 is such an instruction where the project's docs describe it. Merging to the main line stays with the user, unless they ask you to merge.

**Merging.** Always `git fetch origin` first so you merge against the latest `origin/main`. If it has moved, bring it into the feature branch first. Once the branch has been pushed for review, merge it in and never rebase: a rebase gives every commit a new ID, so the published copy no longer matches and still looks unmerged afterwards. With a status command, a merged feature shows as done by itself. Without one, set the **Status** to done on the branch first, with the date and a link to its folder. User approval to merge authorizes both merging into `main` (using the project's merge style and the merge description from gate 5) and pushing `main` to `origin` in the same step, unless the user explicitly asks to keep the merge local.

**After merge.** If the project has a dashboard, check that it shows the feature as done. If it does not, find out why and tell the user before you close. Once the user agrees, delete the review branch and the feature branch, but only when every commit on them is on the main line: use `git branch -d`, never `-D`, and ask the user if that check fails, for example after a squash merge. A review dashboard cleans up its own copy. Before closing this session or starting the next feature, run `wrap-up` while the cache is still warm to capture any undocumented decisions, suggest skill updates, and produce a clean handoff.
