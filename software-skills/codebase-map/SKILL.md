---
name: codebase-map
description: Creates or refreshes a short index of a repository's features, code areas and tests, so agents can find things without reading everything again. Use when starting on an unfamiliar repository, when asked to document, index or summarize a codebase, or when the existing index is out of date.
---

# Codebase map

The map says where things are and how they connect, so later agents skip the exploration. It leaves out what the code already says clearly, because copied detail goes stale.

If the project already has documents that do this, extend them instead of starting a second set.

## Files

- `docs/map/index.md`: entry points, main areas and their paths, how data flows between them, where tests live, and a table of features linking to their pages. Record the date and commit it was checked against.
- `docs/map/<feature>.md`, a page per feature the user would name:
  - **What it does**
  - **How to reach it** in the running app
  - **Code:** the main files and what each one owns
  - **Tests:** names and commands
  - **Gotchas:** things that have caught someone out

Link to existing documents. Leave out counts and values that live in config.

## Create

1. List the areas from the folder structure and existing docs. Start with those about to be worked on, and say in the index what is not covered yet.
2. Send a small read-only subagent to each area for the fields above, with `file:line` references and a short report.
3. Write the pages from the reports, then open a sample of the references in each area. If any are wrong, recheck that area.
4. Give the user any contradictions between docs and code. Which one is right is their call.

## Refresh

List the files changed since the recorded commit, update the pages they affect, and set the new date and commit. Mark a page as unchecked if you could not check it.
