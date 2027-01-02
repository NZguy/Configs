# Designing a game feature

The game may keep advice on fun, levels, feedback, sound and enemies in `docs/game-best-practices.md`. If it has none, copy [the starter](../assets/game-best-practices.md) there. Read only the sections this feature needs: "Fun and decisions" before the interview, and "Levels and pacing" before designing the demo slice.

## Research

Look at how specific games handle the system: the rules, the numbers where known, the feedback the player gets, and how it meets other systems. Prefer developer talks and posts, wikis with real values, and footage or detailed reviews. Player complaints are useful, because they show where a mechanic fails. When the feature is a port, include how the original did it.

## Topics for the interview

Cover the ones that matter for this feature:

- **Experience:** what the player does, the choice they face, and how it should feel
- **Fun:** where the enjoyment could come from, and what would make it dull
- **Rules:** triggers, limits, costs, timing and starting values
- **Feedback:** what the player sees and hears on success, failure and refusal
- **Other systems:** weapons, mods, enemies, rooms, progression, interface, controls
- **Exploits and edge cases:** what happens when it is spammed, interrupted or combined
- **Demo:** where the player will try it, what would make those few minutes interesting, and how big it should be. Agree the number of areas, indoors or outdoors, and the length, because "a small compound" can mean one room or six

## What the design adds

**Possibilities for fun.** List them, and say how the demo slice gives the player a chance at each.

**Demo slice.** This is the feature's definition of done: a few minutes of real play that show it off. Design it as an experience, not a list of things to include:

- how to reach it, from starting the game
- the route, drawn as an HTML diagram, ideally one continuous space that loops back to the start on foot
- the pacing: a calm start, a use for the feature, and a reward or choice
- where enemies and pickups go, with a reason for each
- what the player should notice at each step

Use an existing room unless the feature needs its own. When the work includes building a level, give every area a purpose a player could recognize, enough decoration to feel lived in, and a list of the art it reuses or adds. Make new art reusable. When adding or overhauling visual assets, declare the camera projection and plan generation with the `game-art-gen` skill.

**Demo run.** Name the automated scenario that plays this route from start to end. List what it does at each step and what it asserts: the state, hits or on-screen result that prove the feature had its effect. Loading the room or walking through it is not enough.

**Tuning values.** Put the starting numbers in one table with what each one changes.

**Acceptance criteria.** Include at least one **Test** criterion for the demo run and one **You** criterion for how the feature feels.
