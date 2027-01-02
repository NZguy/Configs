# Camera projection guardrails and checklists

Declare one projection in every asset brief. Include its prompt guardrails (adapted to the subjects) and check the raw output against its pass/fail criteria before post-processing.

## Strict 90° top-down (plan-view)

The camera looks straight down at 90° perpendicular to the ground. Image generators readily drift from this angle into a 3/4 tilt unless constrained explicitly.

**Prompt guardrails:**
- State "strict 90-degree orthographic top-down plan-view directly from overhead, architectural blueprint angle."
- Explicitly forbid tilted perspective: "no 3/4 view, no side walls, no vertical front faces, no visible side doors or wheel hubs."
- For horizontal vehicles: "bilaterally symmetrical top and bottom; only roof, hood, windshield, trunk/bed, side mirrors, and tiny symmetrical tire edges peeking equally from top and bottom."
- For boxes, crates, lockers, safes, and furniture: "roof or top lid surface only; zero front wall thickness, zero vertical front doors, handles, or dials."

**Pass/fail checklist:**
- [ ] Horizontal vehicles are bilaterally symmetrical top-to-bottom (no lower side doors, side windows, or full circular wheels visible below the body)
- [ ] Boxy props show only their top face/lid (no vertical bottom wall strip, front door, or front lock/dial)
- [ ] All cells share the same overhead angle and facing direction

## 3/4 top-down

The camera looks down at an angle (typically 30°–45°), showing both the top surface and the front vertical face.

**Prompt guardrails:**
- State "consistent 3/4 top-down camera angle across every cell."
- Specify the front-wall-to-top-surface ratio (for example, "front vertical face is about one-third the height of the top surface") and a flat horizontal ground baseline.
- Specify uniform light direction (for example, "light from top-left").

**Pass/fail checklist:**
- [ ] Front-wall-to-roof ratio matches across all cells (no mixed strict 90° and 3/4 cells)
- [ ] Ground contact edge sits on a consistent horizontal baseline
- [ ] Light direction and shading match across the sheet

## Side-on (2D platformer / scroller)

The camera sits at eye level perpendicular to the movement plane.

**Prompt guardrails:**
- State "strict flat 2D side-view orthographic profile, eye-level camera, zero top-down tilt, zero 3/4 floor perspective."
- Specify a flat horizontal ground line and consistent facing direction (usually facing right so the engine can mirror cleanly).
- Emphasize clear outer silhouette readability at target game pixel height.

**Pass/fail checklist:**
- [ ] Pure side profile with no visible top roofs or floors tilting toward the camera
- [ ] Feet, wheels, or bases rest on a flat horizontal ground line
- [ ] Every sprite faces the declared direction and reads clearly at game scale

## Isometric (2:1 dimetric)

The camera views objects at a fixed 2:1 dimetric projection (roughly 26.565° horizontal edge slope).

**Prompt guardrails:**
- State "orthographic 2:1 isometric dimetric projection, uniform 26.5-degree diamond base alignment, zero perspective vanishing points."
- Specify which corner faces the viewer and a single consistent light direction (for example, "light from upper-left, right-facing vertical faces shaded darker").

**Pass/fail checklist:**
- [ ] Base edges follow a consistent 2:1 slope across all cells
- [ ] No perspective foreshortening or vanishing-point distortion
- [ ] Lit and shaded faces stay consistent on every sprite

## Flat 2D / UI / seamless textures

Used for HUD panels, icons, badges, portraits, and tileable ground or wall textures.

**Prompt guardrails:**
- For UI and icons: "flat orthographic 2D game UI asset, centered, consistent bevel/light direction, crisp outer silhouette."
- For seamless textures: "orthographic flat tileable surface texture, uniform scale and lighting with no directional vignette or focal hotspot, seamlessly repeating on all four edges."

**Pass/fail checklist:**
- [ ] No unwanted perspective warp or vignette darkening near edges
- [ ] UI elements share consistent stroke weight, bevel lighting, and palette
- [ ] Seamless textures tile cleanly in a 2×2 preview with no visible seam lines
