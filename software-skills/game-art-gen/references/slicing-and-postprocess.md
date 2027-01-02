# Slicing and post-processing recipe

Use Python (`Pillow`) for deterministic sheet slicing, chroma-key removal, exact sizing, and contact-sheet verification. Never use PIL to draw replacement sprites.

## Sprite sheet pipeline

1. **Crop uniform cells.** Compute `cell_w = sheet_w / cols` and `cell_h = sheet_h / rows` and crop each `(row, col)` box. If a sheet has irregular margins, record explicit pixel boxes once in the slicer script so reruns stay repeatable.
2. **Perimeter flood-fill chroma-key.** Seed a BFS from all pixels on the 4 cell borders matching the key color, and clear connected exterior pixels to `(0, 0, 0, 0)`:
   - For `#FF00FF` magenta: `r > 125 and b > 125 and (min(r, b) - g) > 45`
   - For `#00FF00` green: `g > 125 and (g - max(r, b)) > 45`
   Perimeter flood-fill protects soft interior accents that are near the key hue.
3. **Clear enclosed key pockets.** Clear interior holes (such as handles, arches, or open frames) using a tighter pure-key threshold (e.g. for `#FF00FF`: `r > 205 and b > 205 and g < 55`; for `#00FF00`: `g > 205 and r < 55 and b < 55`).
4. **Two-pass fringe cleanup and despill.** For opaque pixels touching a transparent neighbor:
   - Measure key dominance (`mag = min(r, b) - g` for magenta; `grn = g - max(r, b)` for green).
   - Clear strong fringe pixels (`dominance > 55` and primary channel(s) `> 110`).
   - Despill mild fringe pixels (`dominance > 16`) by clamping the key channel(s) down toward the non-key channel (`+ 10` max) so halos vanish while outlines stay opaque.
5. **Largest connected component.** Keep only the largest opaque 4-connected component to drop stray flecks or neighbor bleed. Skip this step for intentionally multi-part sprites (floating icon elements, particle bursts, or item piles).
6. **Trim and fit to exact target canvas.** Crop to `im.getbbox()`, resize with `Image.Resampling.LANCZOS` (or `NEAREST` for crisp low-res pixel art) to fit `(target_w - 2*pad, target_h - 2*pad)` preserving aspect ratio, and paste centered onto a transparent `(target_w, target_h)` RGBA canvas. Write to a temp file and `os.replace` over the destination to avoid file-lock issues on Windows.
7. **Build a contact sheet.** Paste all sliced PNGs onto a dark neutral card grid labeled with filename, tier, and `(w, h)` so the whole batch can be inspected in one image.

## Verification checks

- **4× edge check:** Composite sample PNGs at 4× nearest-neighbor zoom over a contrasting background to catch leftover halos, clipped outlines, or stray edge pixels.
- **Seamless tile check:** For tileable textures, paste a 2×2 grid of the tile and inspect the center cross seam before importing.
- **Dimension check:** Assert every output PNG matches its declared `(w, h)` and has a non-empty alpha bounding box.
- **Engine re-import:** Run the engine's asset importer so runtime caches refresh (for example, `godot --headless --path . --import` for Godot) and confirm the cached texture matches disk.
- **In-situ screenshot:** Capture and open the assets in the running game to verify scale, collider fit, and readability.
