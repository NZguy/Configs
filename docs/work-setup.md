# Using these skills at work

A starting note for the agent that adapts them, from the review on 2026-12-28. Nothing here is built.

## Shape

Keep one shared core here, and put a thin work layer on top of it in the work environment. Do not fork the skills. Work-only skills, company rules and anything about work repositories stay out of this repository.

The core is mostly generic already. Game detail sits in the `references/game.md` files, in `playtest-iterate`, and in the milestone and new-game parts of `orchestrate`.

## What to add

- **`feature-delivery/references/software.md`.** Games have one and other software does not. It should say what gate 3 and gate 4 mean for a service, library or web page. This one is generic, so it belongs in the core.
- **One `pull-request` skill in the work layer**, adapted from [tstack](https://github.com/t3dotgg/tstack) (MIT, so credit it):
  - `file-pr`: a short description that leads with the problem and includes proof
  - `babysit-pr`: watch CI and review comments, and fix the real findings. Its script needs Linux or macOS and the GitHub CLI
  - `leaving-pr-comments`: mark comments an agent wrote
  - `full-stop`: take a pull request to ready and never merge it
  - `takeover`, later: finish someone else's work and keep their credit
- **The existing workflow.** Find out how work is tracked, reviewed and released there, and map it to the gates. `docs/roadmap.json`, the status command and `review/<slug>` branches may have equivalents already.

## Settings

Put these in each repository's `AGENTS.md`, so the same skills run both ways. Personal work is frugal. Professional work favors accuracy over usage.

| Setting | Personal | Professional, proposed |
| --- | --- | --- |
| Main conversation | Opus, managing only | The same. Short contexts help accuracy too |
| Builder | Sonnet | Opus |
| Review | One `checker` | Separate design and standards reviews, plus security for risky code |
| Review rounds | Up to 2 | Up to 3, or 5 for risky code |
| Tests | Quick suite and touched areas | Full suite before the pull request |

The role files live in `.claude/agents/*.md` and `.codex/agents/*.toml`. Set each host's model in its native file, and let repository instructions override the defaults when needed.

## Check first

- which models and tools the employer allows, and whether code may go to another provider for review
- who may commit, push and merge, since the rule here allows local commits on feature branches
