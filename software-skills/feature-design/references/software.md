# Designing a software feature

## Research

Look at how established tools, libraries or services solve the same problem: their interface, their defaults, and what users complain about. Prefer official documentation, design write-ups, and issue trackers for known failures.

## Topics for the interview

Cover the ones that matter for this feature:

- **Use:** who uses it, what they are trying to do, and how often
- **Interface:** commands, endpoints, screens or API, with example input and output
- **Data:** what is stored, for how long, and what happens to existing data
- **Failure:** bad input, missing dependencies, partial completion, repeated calls
- **Limits:** size, speed, security and compatibility, where they affect the design

## What the design adds

**Interface examples.** Show real input and output for the main case and one failure.

**End-to-end check.** Name the integration test that uses the feature the way its user will, through the real interface. List what it does and what it asserts. It is the feature's definition of done.

**Demo slice.** Name the entry point that lands the reviewer in the change: a command with arguments, a URL, a fixture or sample data. Say what they should see there. Skip it only if the user decided in the interview that it isn't needed.

**Acceptance criteria.** Include at least one **Test** criterion for that check, and any others the user asks for.
