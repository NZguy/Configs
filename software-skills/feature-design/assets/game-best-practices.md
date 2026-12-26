# Game best practices

What tends to make a game fun and its feedback clear. Look up the section you need. None of this is a rule or a gate: numbers are starting points, and what the player reports always wins.

This copy belongs to the game. Change it to suit, and add what playtests teach you.

| When you are | Read |
| --- | --- |
| Deciding whether a feature is worth having | [Fun and decisions](#fun-and-decisions) |
| Laying out a level or demo slice | [Levels and pacing](#levels-and-pacing) |
| Making something feel stronger or clearer | [Feedback and game feel](#feedback-and-game-feel) |
| Adding or changing sounds | [Sound](#sound) |
| Looking at screenshots, or adding effects and sprites | [Readability](#readability) |
| Adding enemies or attacks | [Enemies](#enemies) |
| Preparing or reading a playtest | [Playtesting](#playtesting) |

## Fun and decisions

- Name the decision each feature gives the player. "Fire now, or hold for a full charge while exposed" is a decision. "Deal more damage" is not.
- If one option is always best, there is no decision. Give the others a situation where they win, or give the best one a cost.
- Prefer a trade-off to a plain upgrade: more damage but fewer rounds, quieter but slower.
- Specific consequences are more interesting than general ones. "Damage breaks the mortar first, then the laser" beats "damage makes it weaker".
- When something is dull, look here first:
  - the choice at the start is unclear
  - there is no reward for progress, or no way back when losing
  - hits, damage and danger are hard to notice
  - one option is always right
  - timing, numbers or enemy placement ask for nothing new

## Levels and pacing

Plan a level as a list of areas before building it:

| Area | Type | Intensity | What happens |
| --- | --- | --- | --- |
| Entry | teach | 0.1 | Pick up the mod and try it on a dummy |
| Yard | fight | 0.5 | Two enemies, cover on both sides |
| Office | rest | 0.2 | Ammo, and a view of what comes next |
| Garage | climax | 0.9 | The fight the mod is best at |

- Intensity runs from 0 to 1. Let it rise in waves. Avoid more than two areas in a row at 0.7 or above, and put a rest just before the climax.
- Let the player try a new feature somewhere safe before a fight depends on it.
- Give the player something meaningful to do within about a minute.
- Test the route with plain shapes first. Fix size, sightlines and enemy placement before making art.
- Give every area a purpose that can be recognized at a glance, and one landmark that no other area has. If two areas could be swapped without anyone noticing, they feel like one room.
- Vary size, shape and cover between areas, and mix indoors with outdoors where it fits.
- Leave the player room to move around furniture and through door frames.
- Join areas so the player can walk the whole route and come back a different way.

## Feedback and game feel

Get the controls right with effects turned off. Input should register at once, and the player should be able to tell whether the action worked. Effects then make that stronger.

Match the size of the feedback to the size of the event:

| Size | Events | Screen shake | Pause on hit | Particles | Also |
| --- | --- | --- | --- | --- | --- |
| Small | footstep, pickup, menu | none, or barely there | none | 0–4 | a light sound |
| Medium | normal hit, shotgun blast | 0.3–0.5 | about 0.05 s | 6–12 | flash on the target |
| Large | kill, explosion, boss hit | 0.7–1.0 | 0.1–0.15 s | 20–40 | flash, and a heavier sound |

Shake runs from 0 to 1, where 1 is the strongest the game uses.

- If everything is loud, nothing is. Keep the large size for moments that deserve it.
- Add one kind of feedback at a time until the event reads. When an effect is too subtle, move it up a size instead of nudging it.
- Give rapid-fire weapons small feedback per shot, or it becomes noise.
- Shake should fade within about a second. Shake the camera, not the player or the physics, and keep the interface still.
- When pauses overlap, use the longest. Do not add them together.
- Show state as well as events: reloading, charging, overheating and empty should each be visible without reading a number.
- Give failure and refusal their own feedback. A blocked action should not look like a missed input.
- Keep flashes to two or three a second at most, across the whole screen. Offer settings to lower shake and flashing.

## Sound

- Give each type of weapon its own character. The player should be able to tell which one fired without looking.
- Vary repeated sounds: use several takes, never the same one twice in a row, with pitch within about one semitone and small volume changes.
- For rapid fire, use short sounds that can overlap, and limit how many play at once.
- Use different sounds for different meanings: firing, empty, reloading and ready should not share one.
- Keep music, effects and interface sounds on separate volume controls.
- Check that the game still makes sense with the sound off.

## Readability

Judge from the busiest moment, not a quiet one. In that frame:

- the player, enemies, shots and danger can all be found at once
- shots point the way they fly, and sprites face the way they move
- effects do not hide shots, enemies or warnings
- nothing important is behind a wall, the floor or another layer by mistake
- friend, enemy, pickup and decoration look different in shape, not only in color

Also:

- Keep one color for danger, and use it for nothing else.
- Something that looks solid should be solid, and something that looks usable should be usable.
- Look at normal game size, not zoomed in, and check it on both light and dark floors.
- Give items of the same kind their own icons, both on the ground and in the inventory.

## Enemies

- Warn the player before any attack that can hurt them. The stronger the attack, the clearer the warning. Start near half a second for ordinary enemies and one second for a boss.
- Let an attack follow the player early in the warning and then commit, so that moving late can dodge it.
- Limit how many attack at the same moment. Two or three melee attackers and one shooter is a good start, with a short gap between them.
- Each enemy type should call for a different response, not only have more health.
- Place enemies for a reason: guarding something, covering an approach, or showing off the player's new tool.
- Make it clear what killed the player.

## Playtesting

- Watch what the player does before asking what they think.
- Note where they stop, get lost, repeat themselves or miss something. Those moments are more reliable than a score.
- Ask: Did you finish without help? When did you first do something interesting? Where were you stuck or bored? What would you do differently next time?
- Someone new to the game notices what the developer no longer can. When one is available, let them play without explaining anything.
- Judge an action after many repeats as well as the first. Something fun once can be tiring by the fiftieth time.
- A scripted run plays perfectly and never gets lost. It proves that the route works, not that a person can find it.

## Lessons from this game

Add a line when a playtest settles something, with the date and the feature.

| Date | Feature | What we learned |
| --- | --- | --- |

## Sources

Starting values and several ideas come from [awesome-gamedev-agent-skills](https://github.com/gamedev-skills/awesome-gamedev-agent-skills), [gamedev-craft](https://github.com/ndragun92/gamedev-craft) and [gamestack](https://github.com/rondorkerin/gamestack), rewritten here.
