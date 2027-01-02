# Delivering a game feature

## The demo slice

For a game, the demo slice is a demo level with the feature ready to use, and the feature is done when it can be played there, unless the design records that it needs none. Build the slice in the same change as the feature, following the design's route, pacing and placement. It has to work in a normal build, reached the way the design describes.

When the feature adds or replaces game art, use the `game-art-gen` skill: lock a style anchor and free blockout first, generate single-pass batched assets for the declared camera projection, normalize and re-import them, and inspect them in the Gate 4 screenshots.

## Gate 3: the demo run

The end-to-end check is an automated scenario that plays the demo slice from start to end. It passes this gate only if it:

- follows the whole route, using player input: moving, aiming, firing, clicking and dragging
- uses the feature itself, such as picking up the mod, fitting it and firing the changed weapon
- asserts the effect on real game state, such as the hit landing or the enemy taking damage
- shows the effect clearly on screen, for example by firing from far enough away to see the shots
- would fail if the feature did nothing

Aim at things the player could see and reach. A run that fires at walls or kills enemies directly proves nothing about play. Give a long route the time it needs. It does not have to defeat every enemy, as long as it completes the route and uses the feature on the way.

Check that the feature works, not how it is tuned. Dodge timing, hit rates and balance belong in a separate tuning test or the user's playtest. If a step fails on timing, make its setup steadier, such as by fixing an enemy's aim, and keep the player's movement real.

The user watches these runs. Use few scenarios that do not repeat each other's checks, cut stretches where nothing happens, and show on screen what each step does and what to expect. To retry a failure, run only the failing step where the project can, then the whole scenario once at the end.

## Gate 4: looking at it

Capture screenshots of the demo run at the moments the design describes, and open them. Check that:

- the feature, enemies and pickups are visible and readable
- sprites, layers, text and effects look right at game scale
- the slice looks like a place worth playing through
- in the busiest moment, shots, enemies and danger stand out and face the right way

Use screenshots, not video. If something looks weak or hard to read, check "Readability" or "Feedback and game feel" in the game's `docs/game-best-practices.md`. Then judge the slice against the design's possibilities for fun, and improve what is weak within scope. Report what you saw as observations. Whether it is fun is for the user to say after playing.

## Trying it

In the acceptance document, give both ways to see it:

- the command that plays the demo run
- the steps to play it by hand, from starting the game to the end of the route, with what to notice on the way
- how to start the game straight in the slice, such as a start room or command-line option. Every review needs this. If the project has no way yet, add the smallest one to the design as an in-scope item, and build it with the slice in gate 2. A review dashboard uses it to offer Play demo slice
