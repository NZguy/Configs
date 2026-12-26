# Writing skills

A checklist drawn from the official guidance. Sources are at the end.

**Description**

- Says what the skill does in the third person, then when to use it ("Use when..."). It is how an agent decides to load the skill, so include words the user would really type.
- `name` is lowercase with hyphens, up to 64 characters, and matches the folder. The description is at most 1,024 characters.

**Body**

- One job per skill. Under 500 lines, and shorter when possible.
- Leaves out what a capable model already knows. For each line, ask whether the agent would go wrong without it.
- Gives steps in order, a checklist for long work, and a way to check the result and fix it.
- Offers one default, with an alternative only where it is needed.
- Gives a reason where it helps judgment. Avoids unexplained numbers and limits.
- Uses one name for each thing.

**Files**

- `references/` for reading when needed, `assets/` for templates, `scripts/` for code to run.
- `SKILL.md` links each file directly and says when to read it. Reference files do not lead to other reference files.
- Another skill is referred to by name, without linking into its folder.

**Where it runs**

- A skill that asks the user questions runs in the main conversation. A subagent cannot ask them.

**Testing**

- Try it in a fresh session on real tasks, with the models that will use it. Watch where the agent hesitates, skips a file or goes the wrong way, and fix that.

Sources: [Anthropic best practices](https://platform.claude.com/docs/en/agents-and-tools/agent-skills/best-practices), [Claude Code skills](https://code.claude.com/docs/en/skills), [Claude Code subagents](https://code.claude.com/docs/en/sub-agents), [Agent Skills specification](https://agentskills.io/specification), [VS Code reference](https://code.visualstudio.com/docs/agents/reference/agent-skills-reference). Naming other skills instead of linking to them is this project's own rule, so that each skill stands alone.
