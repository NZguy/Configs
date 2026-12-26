# Balance simulation

Use when feel is not enough to settle a balance question: win rates, fight length, stalemates, or whether one weapon beats the rest. It finds balance problems. It cannot show that a game is fun.

1. Use a headless or fast-forward mode that runs the real rules. If there is none, build that first as its own slice.
2. Write a simple scripted bot limited to a player's inputs and what a player can see. Add a second, different bot to compare against.
3. Run many matches with fixed seeds. Save the seed, length, outcome and final state of each, and count the ones that hit the time limit.
4. Report the rates that answer the question, with the command that reproduces them. Set the targets for this game with the user, since they differ by genre.
5. Change one variable, rerun with the same seeds and compare.
6. Keep the baseline and each result in `docs/balance.md`.
