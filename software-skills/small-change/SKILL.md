---
name: small-change
description: Handles a bug fix, tweak or contained refactor without a design document, using a short brief and a check that proves it. Use when the user reports something broken, asks for a small adjustment or cleanup, or the desired result is already clear.
---

# Small change

State what is wrong or wanted, what will be true afterwards, and the check that proves it. A few lines is enough. If working that out needs a discussion about how something should behave, use the `feature-design` skill instead.

In the main conversation, agree those few lines with the user, then delegate the change to a `builder` or, when the exact edit is known, to a `mechanic`. Give a `mechanic` the check to run and say whether to commit, because it does not read this skill. Documents outside a feature you can edit here.

**Status.** Each feature has one status. Where the project's docs give a status command, use it at each step marked **Status**, and commit the file it writes with the work. Otherwise write the same stage in `docs/tracking.md`. The order of features is the backlog in `docs/roadmap.json`, described in the `orchestrate` skill, or wherever the project's docs say it is kept. On a cloud computer, commit and push `feature/<slug>` after each status change, because that is how the user sees it.

A change to a feature belongs to that feature: use its status and its `acceptance.html`. **Status:** building when you start, and ready for review when the user should try it. Any other change needs no status, unless the user should try it before it is merged. Then give it its own folder with a short acceptance page, mark it as a small change, and give it the integration test that `feature-delivery` asks of a review, with a demo slice unless the user says it isn't needed.

## Bug

1. Reproduce it the way the user meets it. Look at the same screen or page they saw, not only at the source file.
2. Turn that into one command that fails on the user's exact symptom, before forming a theory. It can be a test, a script, a scenario or a screenshot of the same screen. Make it quick and repeatable, and cut it down to what is needed to fail. For a bug that comes and goes, repeat the trigger until it fails often enough to test against. If you cannot make one, say what you tried and which detail is missing, instead of guessing.
3. List the plausible causes, each with what you would see if it were true. Rule them out with evidence from running code, one change at a time, starting with the check that eliminates the most. Keep the command from step 2 as a test if it is cheap and stable.
4. Fix the cause. A new guard, retry or clamp often hides the symptom instead. If two fixes have failed, write down what both assumed and test that.
5. Run the command from step 2 again, look at the original screen or page, then run the related tests. Remove anything added for a theory that turned out wrong. If the user says it is still broken, go back to step 1 and look where they are looking.

## Tweak

Make the change, run the related checks, and show before and after. For a matter of feel, give the steps to try it. For new or regenerated game art, use the `game-art-gen` skill.

## Refactor

Make sure tests cover the current behavior first. Work in steps that each leave them passing.

## Finish

A change that touches only documents outside any feature, such as the backlog, guides or notes, needs no feature branch or review. When the user or the project's instructions say to commit, commit it straight to the main line. The backlog counts as documents even where a dashboard reads it. A feature's own documents stay on its branch, and anything that changes code, assets or other data the program reads goes on a branch as usual.

When the user wants to look over a change before it lands, documents included, put it where they review work. If the project has a review page or dashboard, give the change its own `docs/features/<slug>/` folder with a short `acceptance.html`, and mark it as a small change, before you ask them to look. Check that it shows there, and give them that link. A documents-only change needs no integration test or demo slice.

If the change came from an open feature, record it under Feedback in that feature's `acceptance.html`. On a feature branch, commit it locally once its check passes, adding only the files you changed. Anywhere else, commit only when the user or the project's instructions say so.

Check what else uses the code or data that changed, and update documents that are no longer true. Report what changed, the check before and after, and any choice the user might have made differently, with the option not taken. If the change was published for review, the conversation the user talks to sends one note for it, as `feature-delivery` describes under gate 6. If this kind of mistake keeps happening, suggest a type, lint rule or test that would prevent it.
