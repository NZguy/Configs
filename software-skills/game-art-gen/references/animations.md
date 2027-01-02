# Animation sprite sheets and timing

Read this when generating animated characters, enemies, effects, or multi-frame cycles. AI models shift character scale and position slightly between frames, so animation sheets need stricter layout, registration, and timing rules than static props.

## Sheet layout and style lock

- **Anchor to one canonical pose first.** Pass the locked neutral character sprite as a reference image on every animation sheet so proportions, outfit, and palette stay identical across states.
- **One state per row.** Arrange frames left-to-right in horizontal strips (for example, Row 0: idle, Row 1: walk, Row 2: attack) using identical cell dimensions across the whole sheet.
- **Loop closure.** For looping states, the final frame must transition smoothly back into frame 0. Do not duplicate frame 0 as the last frame, or the loop will hitch.

## Pivot and registration (preventing jitter)

Never rely on raw AI cell centering — generated frames commonly drift 2–10 px between cells. Normalize every sliced frame against a fixed registration point:

- **Side-on and 3/4 views:** Lock to **bottom-center** (feet on a shared horizontal baseline). Only lift off the baseline on intentional jump/airborne frames.
- **Strict 90° top-down:** Lock to **center-mass** (torso/hips or consistent shadow footprint).

## Frame counts and playback speed

More frames make controls feel sluggish if anticipation is too long. Start with these defaults and record the state, frame range, FPS, loop flag, pivot, and any per-frame hold overrides in the asset manifest:

| State | Typical frames | Target FPS | Loop | Timing notes |
| --- | --- | --- | --- | --- |
| **Idle** | 4–6 | 4–8 | Yes | Subtle breathing or weight shift; avoid distracting motion |
| **Walk / Run** | 6–8 | 8–12 | Yes | Contact → down → passing → up; tune FPS to match movement speed and avoid foot-sliding |
| **Jump** | 4–5 | 8–12 | No | Anticipation, rise, apex, fall; usually driven by physics state |
| **Attack / Action** | 4–6 | 10–16 | No | Short anticipation, early hit frame; hold impact frame longer than recovery frames |
| **Hurt / Death** | 3–4 | 8–12 | No | Death holds the final resting frame |

## Pre-import verification

Before wiring frames into the engine, run two cheap Python checks on the normalized strip:

1. **Onion-skin composite:** Stack all frames of a state at ~30% opacity onto one image to spot scale drift, head bob, or baseline slip immediately.
2. **Looping GIF preview:** Export an animated GIF at the target FPS (or per-frame durations) and inspect playback for jitter, limb flicker, or loop hitches.

In the engine, confirm texture filtering matches the art style (nearest-neighbor for pixel art), loop flags match the state table, and walk/run playback speed matches character movement velocity.
