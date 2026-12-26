# What was taken from pstack and the earlier skills

Source: [pstack](https://github.com/cursor/plugins/tree/main/pstack/skills), MIT, read at commit `3f7f415`. It has about 60 skills, including some two dozen short principles.

## Why not use it as it is

Its default worker for code and writing is Opus at very high effort, and Opus at high effort handles even small edits. Contested work goes to three models plus a judge, and reviews go to three more. No default uses Sonnet or Haiku. It also tells agents not to wait for a person on anything reversible, which would skip design approval.

## Taken, and where it went

| pstack | Idea kept | Now in | Changed |
| --- | --- | --- | --- |
| `worker.md`, feature playbook | A brief with files, data shape and success criteria. The brief is the whole bar | `feature-delivery`, `builder` | Sonnet or Haiku in place of Opus |
| `how` | One read-only agent explains an area | `scout`, `codebase-map` | Haiku, and the result is saved |
| `create-verification-skill` | A page per feature on how to reach it, how to test it and its gotchas | `codebase-map` | Shorter, and covers code locations |
| `interrogate`, `blast-radius` | A finding counts only if a run shows it. Look beyond the diff | `checker` | One reviewer, once per feature |
| Bug-fix playbook, `tdd` | Reproduce, rule out causes with evidence, failing test first | `small-change` | One agent |
| `pause-safely`, `session-pickup` | Resume from written state, do not redo work | `orchestrate` | Uses the feature's folder |
| `show-me-your-work` | A log of decisions with reasons | `acceptance.html` | Adds the option not taken and the cost of switching |
| `correct` | Prevent repeat mistakes with a type, lint rule or test before a written rule | `small-change` | One step |
| Prototype playbook | Throwaway code that answers a named question | `orchestrate` | |
| `ketchup` | Say what is waiting on the user first, and make each choice answerable from the message | `catch-up` | Works from the project's files too. No visuals or pull request checks required |
| `unslop`, `technical-writing`, `bro` | Plain words, one idea per sentence, cut filler | `writing-style` | About 50 rules cut to a dozen, applied while writing |
| Principles: prove it works, verifiable units, guard the context window, test behavior, root causes | Built into the steps above | several | Not separate skills |

## Left out

| Group | Skills | Reason |
| --- | --- | --- |
| Several models on one task | `arena`, `figure-it-out`, reviewer panels | Cost |
| Long unattended loops | autopilot, autonomous run, hillclimb, `swarm` | Look again in phase 4, with limits on spend and attempts |
| Formal proofs | `statechart`, formal verification skills | Far beyond the need |
| Pull requests and shipping | babysit, shipping, worktree cleanup | Solo work, no pull request flow yet |
| Specific tools | TypeScript, bot UI, Cursor setup | Do not apply |
| Rewording requests | `sharpen`, `reframe`, `in-your-own-words` | `orchestrate` already agrees the goal first |
| Explaining and history | `teach`, `why`, `recall` | Ask directly. The design, acceptance document and tracking hold the reasons and state |
| Style mining and pruning | `automate-me`, `no-prose`, `no-comments` | Several agents or many runs for little gain |

Worth another look later: `maintain-verification-skill` when the codebase map starts to drift, and `reflect` for turning the trial log into skill changes.

## The two existing Shoot n Scroll skills

| From | Kept | Changed |
| --- | --- | --- |
| `game-design-review` | Prior-art research, discussion, numbered criteria, demo slice, playtest plan, HTML design, Plannotator | Now `feature-design`, with game parts in `references/game.md`. The design doubles as the implementation brief, and the approval hashes went |
| `game-feature-delivery` | Handoff check, criterion-to-test map, unit tests, targeted scenario, demo gate, screenshots, failure history, `acceptance.html`, explicit acceptance | Now `feature-delivery`. The gates are listed and in order, the acceptance document starts on day one, and there is a self-review and an independent review. "Evaluates the demo for fun" became judging the slice against the design, with fun left to the user |

## Earlier game skills

All eight older skills are to be deleted. What was useful went here:

| Old skill | Now in |
| --- | --- |
| `game-design-review`, `game-feature-delivery` | See above |
| `game-spec` | `orchestrate/references/new-game.md` |
| `fun-pass` | `playtest-iterate` |
| `playtest-sim` | `playtest-iterate/references/balance-sim.md` |
| `agent-replay` | `playtest-iterate/references/match-replay.md` |
| `versioned-iteration` | Game milestones, in `orchestrate` |
| `game-pipeline` | `orchestrate` |

Left behind on purpose: asking before every stage, approval hashes, the fixed balance targets (they came from a two-sided strategy game), and committing automatically.
