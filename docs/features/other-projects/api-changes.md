# API changes: how they are controlled

The approved list is in [design.html](design.html), section "API changes": two new routes and six changed answers. Parts 1 and 3 change nothing. Duncan asked on 2027-01-01 for API changes to be structured and controlled, and to review anything out of the ordinary.

## Rules

1. `tools/review/tests/test_api_contract.py` records every route, its method, and the field names of its answer. It was written against the code before this feature changed anything.
2. An API change is its own commit: the code, the contract test and a row in the log below, together. The commit message names the number from the design's list.
3. Changes add. An existing field keeps its name, type and meaning, and a request without the new parameters behaves as before. Old copies of the report commands keep working.
4. Anything that is not on the approved list, removes or renames something, or changes the database beyond the new tables, is not built. It goes to Duncan first.
5. Every new POST has the same token, origin and host checks as today's actions, with a test that a request without them changes nothing.
6. Duncan, 2027-01-01: "We can make API changes and backfill existing data if it's a solid change". So solid changes are allowed, each still with its own commit, contract test and log row, a backup before stored data is changed, and told to Duncan.

## Log

| Design number | Part | What changed | Commit |
| --- | --- | --- | --- |
| New 1 | 2a | New route POST /api/review/projects: {"folder", "check": true} looks, {"folder"} adds, {"key", "hidden"} hides or shows. | API change New 1: the projects route |
| Changed 3 | 2a | GET builds and roadmap answer for every listed project. Rows, branches, errors and epics carry `key`; a `projects` list gives each one's state, command names, last read, errors and job, hidden ones too. | API change Changed 3: builds and roadmap for every project |
| Changed 4 | 2a | Feature details and actions under /api/review/ take `?project=<key>`. Without it they are about the first project, as before. An unknown or removed project is 404. | API change Changed 4: pick the project on feature routes |
| Changed 5 | 2a | The four file addresses also answer with `/projects/<key>/` in front, for another listed project. Without it they are the first project's, as before. Documents follow in 2b. | API change Changed 5: file addresses for each project |
| Changed 8 | 2a | Notes and mark no longer need a pulled copy. Without one, notes are added to the file in the feature's folder and answer `sent` and `folder`; mark answers `approved`, `playtested` and `folder`. Feature details gain `notes`, `notesFolder`, `approved`, `playtested`; the folder's test results gain `current`; rows gain `looksGood`. | API change Changed 8: notes and Looks good without a pulled copy |
| Changed 5 | 2b | Documents: /projects/<key>/docs/... and /projects/<key>/README.md serve those two of a listed project, and nothing else of it. An unknown or removed project is 404. | API change Changed 5: documents for each project |
| New 2 | 2b | New route GET /api/review/docs: {"docs": [{"key", "path", "title", "url"}]} for every listed project, the dashboard's own with the first. The start script no longer writes TestResults/docs-index.json, and /dashboard/ follows DASHBOARD_HOME. | API change New 2: the documents list |
| Changed 6 | 2b | A report with an unknown key is refused as before (404, same answer), and the dashboard remembers its folder, key and time in a new table, unlisted_folders, made if missing. The database version stays 1. | API change Changed 6: remember an unlisted folder |
| Changed 3 | 2b | GET builds gains `unlisted`: [{"folder", "lastReport"}] for folders that reported with a key no listed project has, heard from in the last 30 days. | API change Changed 3: unlisted folders in builds |
| Changed 7 | 2b | GET /api/v1/sessions: each session gains `project`, the key of a listed project or null, from the feature it reported on or its working folder. `feature` is now found across all listed projects, not only the first. | API change Changed 7: a project on each session |
| Changed 8 | review fix | The mark answer no longer holds `folderMark`, `folderNotes`, `lastNote` or the folder results' `version`, which the dashboard keeps for itself and which were not on the list. `approved` and `playtested` in the details of a pulled copy mean that copy's own marks, as before. No field or route is added. | Mark answer holds only the approved fields |
| Added after approval | review fix | POST branches/{slug}/mark takes an optional boolean `takeBack`. True clears the folder's "Looks good" and nothing else, with or without a pulled copy: the copy's own `approved` and `playtested` stay. A value that is not a boolean, or true together with `approved` or `playtested`, is 400. It answers with the same fields as mark. An addition beyond the eight in the design, allowed by Duncan on 2027-01-01 ("We can make API changes and backfill existing data if it's a solid change"). Additive; no stored data changed. | API change: takeBack on the mark request |
