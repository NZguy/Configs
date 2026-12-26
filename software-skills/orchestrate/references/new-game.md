# Starting a new game or major mode

Do this before breaking the work into features. The result is a short spec the backlog is built from.

1. Get the idea in one sentence.
2. Ask in small groups, with suggestions:
   - What does the player do every 30 seconds?
   - How do they win and lose?
   - What can they do: move, aim, fire, build, and so on?
   - How do enemies differ in the tactics they call for?
   - Platform, controls and session length?
   - What is the smallest version worth playing?
3. Write the spec in the project's design document (usually `docs/design.md`): pitch, core loop, controls, systems with real numbers where known, first version's content, out of scope, open questions.
4. Prefer specific mechanics that force a choice, such as "damage disables the mortar first, then the laser, but never the gun". Vague specs produce vague games.
5. Keep the first version small enough to play within a day or so of building.

The `feature-design` skill adds `docs/game-best-practices.md`, a guide to fun and feedback that the game then keeps as its own.

The spec stays the source of truth. Change it together with the game.
