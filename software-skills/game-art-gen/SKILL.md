---
name: game-art-gen
description: Generates quota-efficient, style-consistent game art (sprite sheets, animations, tiles, UI, icons, and mockup boards) across AI providers. Use whenever creating, regenerating, or overhauling visual game assets so agents plan with free blockouts, anchor style, batch efficiently, avoid quota burn, and never fall back to programmer art.
---

# Game art generation

Produce engine-ready game art without burning image-generation quota, drifting off style or camera angle, or falling back to primitive shapes drawn in code.

## Core rules

- **Never draw programmer art.** Never draw hero, character, prop, vehicle, interactable, tile, or UI sprites with PIL, SVG, or procedural shapes. Use code only for free layout blockouts, slicing, background removal, resizing, and contact sheets.
- **Single-pass generation only.** Explicitly instruct the image generator to run **1 generation attempt only — never auto-retry or run a second refinement pass.** Let post-processing handle keying, cleanup, cropping, and exact sizing.
- **Batch by resolution budget.** Pack as many related assets onto one sheet as output resolution allows while keeping each cell at least **2–3× its final in-game pixel size** so downscaling stays crisp:

| Asset class | Typical batch per sheet |
| --- | --- |
| Icons, pickups, loot, small props | 16–24 (`4×4` to `4×6`) |
| Medium props, vehicles, furniture | 8–16 (`3×3` to `4×4`) |
| Detailed characters, animation cycles | 4–9 (`2×2`, `4×2`, or `3×3`) |
| Hero art, portraits, UI panels, seamless tiles, mockup boards | 1–4 |

## Workflow

Work through these steps in order. Do not spend an image-generation call until steps 1 and 2 are locked.

```
- [ ] 1. Lock the asset brief (projection, style anchor, manifest)
- [ ] 2. Build a free blockout when layout matters (0 quota)
- [ ] 3. Generate in a single pass (provider-aware)
- [ ] 4. Visual pass/fail check on the raw output
- [ ] 5. Normalize, slice, and inspect contact sheet / tiling
- [ ] 6. Re-import in the engine and inspect in-situ screenshots
```

### 1. Lock the asset brief

Write a short manifest (in the feature folder or alongside the slicer script) covering:

- **Camera projection:** Declare one explicitly — `strict 90° top-down`, `3/4 top-down`, `side-on`, `isometric`, or `flat 2D / UI / seamless texture`. Read [references/projections.md](references/projections.md) and include that projection's prompt guardrails.
- **Style anchor:** Pick 1–2 existing approved project assets (or generate one master reference first) to pass as a style/palette reference image on every call. Reusing a real anchor prevents line-weight, shading, and palette drift across sheets.
- **Asset manifest:** For every asset or `(row, col)` cell, list output filename, subject, facing direction, palette notes, and exact final pixel dimensions (matching collider or tier sizes). For animated cycles, also read [references/animations.md](references/animations.md) and record state rows, frame counts, target FPS, loop flags, and pivot registration.

### 2. Build a free blockout (0 quota)

For multi-asset sheets, animations, or proportion-critical props, generate a free Python/PIL or SVG blockout first showing:

- Exact uniform grid cells and target aspect ratios
- Rough footprints or silhouettes (length-to-width ratio, facing arrow)
- Slot labels and palette swatches

Iterate on counts, layout, and proportions for free until locked. Keep an unlabeled copy if passing it as a geometry reference image. Skip this step for single standalone illustrations or concept mockups where a grid is unnecessary.

### 3. Generate in a single pass (provider-aware)

- **Prompt structure for sheets:** Dedicate roughly half the prompt to layout mechanics — exact rows and columns, reading order, identical scale per cell, generous equal padding so nothing clips a cell edge, and **zero text labels, zero grid lines, zero borders, and zero drop shadows**.
- **Background and transparency:** Never ask for a "transparent background" unless the tool explicitly outputs native RGBA alpha (most models bake in fake checkerboards or feathered edges). For sprites needing alpha, request a flat, unshaded chroma-key color absent from the art (`#FF00FF` default, or `#00FF00` if the sprites use pink or magenta). Omit chroma-key for seamless tiles, backgrounds, or mockup boards.
- **Provider routing:**

| Host capability | Action |
| --- | --- |
| Built-in image generator (e.g. `image-generator` / Nano Banana) | Call it directly with the locked prompt, style anchor image(s), optional unlabeled blockout, and the explicit **1 generation attempt only** instruction. |
| No built-in generator, but an image API script/key is configured (e.g. Gemini / Imagen / OpenAI Images) | Run the configured script for 1 generation pass and save the raw output. |
| Neither is available (e.g. Claude Code or Codex without an image tool/key) | Save the locked blockout and exact prompt bundle (manifest, projection guardrails, style anchor paths, per-cell descriptions, target sizes) and flag it as needing image generation. **Do not** substitute PIL-drawn art. |

### 4. Visual pass/fail check

Open the raw generated image and inspect it before post-processing. Check against [references/projections.md](references/projections.md), plus:

- Style, outline weight, palette, and lighting match the style anchor
- Every cell has the right subject, facing direction, and clear margin from neighbors
- No stray text, borders, grid lines, or cast drop shadows

**Cheap failure recovery:** If only 1–3 cells fail on a dense sheet, keep the winning cells and roll the replacements into the next batch rather than spending a full call to regenerate one sprite.

### 5. Normalize, slice, and verify

- **Sheets and keyed sprites:** Run the project's slicer script (or build one from [references/slicing-and-postprocess.md](references/slicing-and-postprocess.md)) to crop cells, strip chroma-key via perimeter flood-fill + edge despill, fit centered into exact target dimensions, and build a contact sheet on a dark neutral background.
- **Edge check:** Spot-check sliced PNGs at 4× nearest-neighbor zoom over a contrasting background to catch leftover halos or clipped outlines.
- **Seamless tiles:** Composite a 2×2 tiled preview to verify there are no visible seams before importing.
- **Animations:** Normalize every frame to a fixed pivot (bottom-center for side-on/3/4, center-mass for top-down), then check an onion-skin composite and target-FPS GIF preview for jitter or loop hitches (see [references/animations.md](references/animations.md)).

### 6. Engine re-import and in-situ verification

1. Re-import assets in the game engine so cached textures refresh (for example, `godot --headless --path . --import` for Godot).
2. Capture and open in-situ screenshots in the running game at real scale. Confirm proportions, collider alignment, outline readability, and palette harmony against the scene before marking the art done.
