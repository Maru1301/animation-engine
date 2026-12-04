# V1 limitations investigated for R0

These observations distinguish measurements from reasons to run an experiment. The visual comparison holds image dimensions where possible. Morphology, geometry budgets and camera still differ between artworks.

| Issue | Classification | Evidence and implication |
| --- | --- | --- |
| Fixed character proportions | Architectural limitation | V1 `GlyphImage` computes a 2:1 height-to-width ratio. Reference Rose, Betta, Capybara and Snow Globe use 7 × 10 px cells. More compact typography allows more vertical contour changes at the same portrait scale. This is a variable in the proposed R1 images. |
| Glyph ink coverage | Configuration problem | M8.6 measured more ink with Consolas Bold at the same positions. The change helped but did not make the core leaf and petal silhouettes structurally different. |
| Point sampling and nearest ownership | Implementation problem with an unverified causal contribution | Native captures show row bands, and the final framebuffer lacks subcell coverage or competing part information. M8.R also shows strong point-based art, so point sampling itself is viable. R1 keeps local part identity and tests explicit contours. |
| Colored shadow and local contrast | Artistic scene-authoring and implementation problem | V1 shades samples in linear space and selects one glyph from the shaded luminance. The reference combines a deliberately readable ink floor with a separate material color and contour response. Brighter global illumination alone previously reduced fold contrast. |
| Contours and texture | Implementation problem | V1 tangent glyphs communicate source tangents where present. Its point renderer does not mark a near surface crossing another petal's foreground depth. Reusing repeated single-glyph density bins also creates more regular textures than locally seeded equal-band choices. |
| Material and glyph coupling | Architectural limitation within the point finish | The fixed density-ramp choice couples light level and texel glyph. R1 can separate ink variation, light, and thin directional edges. |
| Compositing and typography | Architectural limitation for this shot | V1 graphical output consumes an existing cell grid. M8.6-R added an optional emissive map, while reference artwork also has independent graphical typography, deliberate cut-out layers, and selectable glow. R1 can keep text on an independent grid and choose a distinct scene-time schedule. |
| Terminal and generalized abstractions | Unverified hypothesis | V1's terminal-friendly cell contract narrows some graphical decisions. M8.R offers no evidence that its absolute-time scene contract itself damages the look. R1 measures appearance before asking which interface should survive. |

[V1 GlyphImage](../../terminal_animation/glyph_image.py) · [V1 point visibility and material finish](../../terminal_animation/graphics3d/points.py) · [M8.6 glow and coverage](../m8.6-color-and-effects.md#graphical-glyphs-and-glow) · [M8.6-R experiments](../m8.6-reference-polish.md) · [M8.R matched reference images](../../captures/reference-analysis/matched-comparison.jpg)
