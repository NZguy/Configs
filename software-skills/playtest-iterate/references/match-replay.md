# Match replay

Use to find out why an AI, bot or language model player did what it did. For totals across many matches, use a balance simulation.

1. Write down the agent's interface: what it can observe (only what a player could see), the exact actions it can take, and how time advances between them. Keep the rules shared with the normal game.
2. Record each match as JSON: seed, settings, and the state and actions for each tick. For a language model player, also save the prompt, the response and the action read from it.
3. Build a viewer that can play, pause, change speed and jump to a time, and shows the agent's inputs beside the game state.
4. Pause the game between turns for slow players, so response time does not affect the result.
5. Check that the agent never acted on something it could not have seen.
