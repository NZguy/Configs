---
name: feature-design
description: Designs a feature with the user, from rough request to approved HTML design document, through prior-art research, a back-and-forth interview, codebase exploration and review. Use when the user describes a feature, mechanic or system they want, asks to design, plan or spec something, or wants to rework how an existing feature behaves, even if they do not say "design".
---

# Feature design

Turn a rough feature request into a design the user has shaped and approved. The request is a starting point: research shows what is possible, and the interview turns that into decisions. Write no production code here.

Run the interview and the discussion in the main conversation, because subagents cannot talk to the user. Delegate research and code exploration to a `scout`, and steps 3 and 4 to a `designer`. Give each one a narrow scope and have it return a short summary with sources, so this conversation keeps room for the decisions. If you cannot start agents, tell the user and ask before doing that work here.

For a game feature, read [references/game.md](references/game.md) now. For anything else, read [references/software.md](references/software.md). Each says what to research, what to ask about and what the design must add.

**Status.** Each feature has one status. Where the project's docs give a status command, use it at each step marked **Status**, and commit the file it writes with the work. Otherwise write the same stage in `docs/tracking.md`. The order of features is the backlog in `docs/roadmap.json`, described in the `orchestrate` skill, or wherever the project's docs say it is kept. On a cloud computer, commit and push `feature/<slug>` after each status change, because that is how the user sees it.

## Steps and gates

As soon as you know which feature this is, and before any research, switch to its `feature/<slug>` branch, or create it from the main line. If the folder holds someone else's work, use a worktree. **Status:** designing. The user follows the work from the status, so a design that has not reported looks like no work at all.

Copy this list and keep it updated. A gate has to be true before the next step starts.

```
- [ ] 1. Research prior art
- [ ] 2. Interview the user
      GATE: every rule has an answer from the user, or a proposal they accepted
- [ ] 3. Explore the codebase
- [ ] 4. Write the design document
- [ ] 5. Check the design
      GATE: an independent review finds nothing left to fix
- [ ] 6. Discuss with the user
      GATE: the user approves the design
- [ ] 7. Record and hand over
```

## 1. Research prior art

Skim the project's own design document first, so the research fits this project. Then pick out the systems and open questions in the request. Send one subagent for each, in parallel, to find how comparable products handle it or how it is commonly approached. Include any examples or links the user named, and follow the links inside them. Ask each subagent for:

- two or three real examples, and how each one works in specifics
- why it works there, and known complaints or failures
- links, and anything it could not confirm

Keep what a source says apart from what you conclude from it. If research is blocked or finds nothing useful, tell the user instead of filling the gap.

Combine the results into the few approaches worth considering for this project. If the request is too vague to research, ask one question first.

## 2. Interview the user

The goal is a better version of the user's request, built together.

Open with what the research changes: the main approaches, what each would be like here, and which you would pick. Keep it short enough to answer in one sitting, and say which topics come next. Then work through the feature a topic at a time.

- Ask two to four related questions per round, starting with the ones that decide the most. Use the question tool if there is one.
- Give concrete options drawn from the research, with your recommendation and the trade-off. "Should reloads be cancellable, as in X, or committed, as in Y?" gets a better answer than "How should reloading work?"
- Build on each answer. Follow up when it opens a new question, and say so when it conflicts with an earlier one.
- Challenge an idea that seems likely to disappoint, and suggest what would work better.
- Leave out questions the code can answer. Note them for step 3.
- If only trying it would settle a question, offer a small throwaway prototype. Say what it would answer, and have a `builder` build it only if the user agrees.
- **Mockup boards for anything visual.** Before designing art, interface, rooms or levels, have a `designer` agent make a board of two or three labelled options (A, B, C), drawn at game scale with the project's own sprites where they exist, and have the user pick or mix them. The boards and the choice go in the design. When new or overhauled game art is part of the design, follow `game-art-gen` (declare the camera projection, anchor style, start with a free blockout when layout matters, and batch efficiently).

Continue until you could explain to someone else how the feature behaves, including its edge cases, what is out of scope, and which choices the implementer may make alone. Each rule needs a starting value, even a proposed one. Propose values for the small details during the interview, in chat, so the design does not hold surprises.

When the interview is done, say so in a line or two, name anything you filled in yourself, and carry on to step 3. If a new question comes up later, ask it in chat like any other interview question. Do not ask the user to review or approve a document here. The HTML design in step 6 is the first document they review.

Save what was decided as `docs/features/<slug>/brief.md`, as a working record for agents, with the user's goals in their own words and the research links. Commit it. A later session can then continue without this conversation, and the review in step 5 has something to check against.

## 3. Explore the codebase

Hand steps 3 and 4 to one `designer` agent, with the path to the brief and any preference of the user's that applies. If you are that agent, carry on from here.

Start with the project's documentation: `AGENTS.md` or `CLAUDE.md`, the docs folder and any code index. Then read the code the brief touches, or send a `scout` to each area when there are several. Find the current behavior, the files and types involved, patterns to follow, existing tests, and anything that would make the design hard, with `file:line` references.

The designer reads the most important files itself. The implementation section depends on them, and summaries miss details.

If the code makes a decision expensive or impossible, write the design around the best alternative, list the question at the top of the page, and report it. The main conversation takes it to the user.

## 4. Write the design document

Copy [assets/design-template.html](assets/design-template.html) to `docs/features/<slug>/design.html` and fill it in. It is a standalone page with styles and ready-made HTML diagrams. Change the sections to suit the feature: delete what does not apply and add what is missing.

This one document serves the user, who discusses it, and the implementer, who starts from it without this conversation. The `writing-style` skill has the wording rules.

- Lead with the idea and the experience. Implementation comes after.
- Fill in the Goals table with each goal the user stated, in their words, and the part of the design that meets it. Mark a goal that is only partly met or left for later, and say so in chat when you present the design. When the user changes direction, update the table first, then check that the rest still serves it.
- Draw flows, states, layouts and how parts connect as diagrams built from HTML and CSS. Use text for the reasoning.
- Show the real thing where it helps: the project's own sprites, screenshots or screens.
- Record each decision from the interview with the option not taken.
- In the implementation section, name real files, types and values, the order of work, dependencies, risks and the tests to add. Give the commit it was checked against, and any uncommitted work it relies on.
- Prefer parts that other features can reuse, built on what the project already has, over one-off code or assets.
- Name the integration test the user will run on their machine, and the demo slice: a runnable entry point that lands them in the change. A demo slice is the default for every feature. If the user decides in the interview that this one needs none, record that decision with the reason. `feature-delivery` publishes both for review.
- Give each acceptance criterion an ID and one observable result, and mark who checks it:
  - **Test:** an automated check proves it. Name the check, the actions it performs and what it asserts.
  - **You:** a person has to judge it. Say what to try and what to look for. Use this only for judgment, such as feel or clarity. Anything a script can click, press or measure is a **Test**.

A folder under `docs/features/` is for work that will be delivered. Ideas for later go in the backlog, as one line under their epic, and general direction in the project's main design document.

## 5. Check the design

Have a fresh `checker` agent review the document against the brief and the code. Ask it to report only problems it can point to:

- a goal the user stated that the design does not meet and does not say so, or work that serves none of the goals
- a decision in the brief that is missing or contradicted
- an in-scope item without an acceptance criterion, or a criterion that nobody could check
- a file, type, value or claim about current behavior that the code does not support
- a decision the implementer would have to come back and ask about

Confirm each finding, have the designer fix it, and check again after large changes. Open the page and look at it: no template text left, diagrams readable, nothing cut off.

## 6. Discuss with the user

**Status:** awaiting approval. Give the user a link they can click to open the page. If the project has a docs server, start it first.

On a remote computer the user can't open a local server, and an HTML file sent as an attachment may not open in their app. Where you can publish pages (for example, through the host's page publishing tool), publish the design there too and send that link, with the page's images beside it. The repo copy stays the record.

With Plannotator installed, run `plannotator annotate <path to design.html> --gate --json` so they can comment on the page and approve it. It waits for their decision, so run it in the background. Otherwise discuss it in chat.

Work through their comments, have a `designer` update the document, and show it again. List what changed in chat and in the page's "Changed since the last review" section, with a link to each place, so the user does not have to reread it all. Continue until they approve. A closed review or a set of comments is not approval.

## 7. Record and hand over

Before you record the approval, check that the design has no open questions, and that it names any feature that has to be on the main line first, or says there is none.

**Status:** approved. Write the approval date in the document and commit the feature's folder. Approved means that it can be handed to an implementation agent, which uses `feature-delivery`. When that happens is the user's decision. The user can still adjust it later: make the change in the document and carry on.
