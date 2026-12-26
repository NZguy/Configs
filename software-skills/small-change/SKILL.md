---
name: small-change
description: Handles a bug fix, tweak or contained refactor without a design document, using a short brief and a check that proves it. Use when the user reports something broken, asks for a small adjustment or cleanup, or the desired result is already clear.
---

# Small change

State what is wrong or wanted, what will be true afterwards, and the check that proves it. A few lines is enough. If working that out needs a discussion about how something should behave, use the `feature-design` skill instead.

## Bug

1. Reproduce it the way the user meets it. Look at the same screen or page they saw, not only at the source file. If that fails, say what you tried and which detail is missing.
2. List the plausible causes and rule them out with evidence from running code, starting with the check that eliminates the most.
3. Write a test that fails for the right reason, if a cheap and stable one is possible. Otherwise use the closest repeatable check.
4. Fix the cause. A new guard, retry or clamp often hides the symptom instead. If two fixes have failed, write down what both assumed and test that.
5. Repeat the original reproduction, then run the related tests. Remove anything added for a theory that turned out wrong. If the user says it is still broken, go back to step 1 and look where they are looking.

## Tweak

Make the change, run the related checks, and show before and after. For a matter of feel, give the steps to try it.

## Refactor

Make sure tests cover the current behavior first. Work in steps that each leave them passing.

## Finish

If the change came from an open feature, record it under Feedback in that feature's `acceptance.html`. Commit only when the user or the project's instructions say so.

Check what else uses the code or data that changed, and update documents that are no longer true. Report what changed, the check before and after, and any choice the user might have made differently, with the option not taken. If this kind of mistake keeps happening, suggest a type, lint rule or test that would prevent it.
