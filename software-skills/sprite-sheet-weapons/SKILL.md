---
name: sprite-sheet-weapons
description: Use when the user gives a sprite sheet or image of weapons and wants them identified, sorted into weapon types and factions, or made into a roster of usable guns for a game. Slices the sheet into one crop per weapon, identifies each type and faction with reasons and a confidence rating, and makes a contact sheet and roster for the user to approve. It stops there and does not design or build anything. Do not use for a single sprite, for non-weapon art, for building a feature that already has an approved roster (use feature-design or feature-delivery), or for making new art (use game-art-gen).
---

# Sprite sheet weapons

This skill covers the interview step for new weapons from art. It turns a sheet into a roster that the user approves. After approval, the normal feature flow takes the roster on: `feature-design` writes the design, then `feature-delivery` builds it.

## Inputs

- The sheet image, for example `docs/features/<slug>/sheet.png` in the game repo.
- The background and drop-shadow colours, if known. Otherwise sample them from the corners and from under a weapon.
- The faction rule in the game's design doc (in Shoot n Scroll, `docs/design.md`, around lines 32-95). Use it unchanged unless the user changes it.

## Steps

1. **Look at the whole sheet.** Note how many weapons there are and roughly where each one is.
2. **Slice.** Cut one crop per weapon at 1:1 pixel size, and remove the background and the shadow:
   - Remove pixels within about 12 RGB units of the blend between the background and the shadow colour. On the `more-guns` sheet this reproduced the six existing sprites almost exactly.
   - Keep a small margin, then trim to the weapon's bounding box.
   - Save the crops in `docs/features/<slug>/sprites/` with stable names, such as `01-pistol-mini-white.png`.
   - Never save crops over existing game art. Review crops stay in the feature folder.
3. **Identify each weapon.** For each crop, record:
   - **Type:** pistol, smg, rifle, lmg, sniper, shotgun, launcher, heavy, flamethrower, gas thrower, minigun, melee, or a new type. A new type gets a name and a one-line explanation.
   - **Faction:** human or alien, from the faction table. If it is unclear, write "unclear" and say why.
   - **Role:** what the gun would do in the game, in one line.
   - **Confidence:** high, medium or low, with the reason for anything below high.
   - Melee weapons and other non-guns go in a separate list, not the roster.
4. **Build a contact sheet.** Put all crops in one image, with each id, type, faction and confidence under it. Save it as `docs/features/<slug>/roster-contact-sheet.png`. Use a short Python script with PIL, then view the image to check it.
5. **Write `docs/features/<slug>/roster.md`.** One row per weapon: id, crop file, type, faction, confidence, reason. Add a section listing melee and other items left out, with the reason for each.
6. **Stop and ask.** Show the user the contact sheet and the roster. Ask them to approve, or to correct any type, faction or inclusion. Record their answer in `roster.md`. Do not start design or code until they approve.

## After approval

- An approved weapon becomes a variant of an existing weapon type where one fits. A new type needs a design.
- Hand the approved roster to `feature-design`, then `feature-delivery`. The roster is the list of inputs for the brief.
- Set the feature's tracked status with `python C:/Duncan/workspace/utils/config/tools/feature.py <slug> <stage>`.

## Rules

- Do not guess a faction. Ask when it is unclear.
- Keep the roster and contact sheet in the feature folder until the design is approved.
- Do not commit from this skill. The feature's branch gets the commit.
