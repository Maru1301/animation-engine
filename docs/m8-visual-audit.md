# M8.0 visual audit

**Baseline revision** `ef580ca` (M7). **Review status** M8.0 evidence and plan ready for review. Production rendering and scene code are the M7 baseline.

## Evidence reviewed

- The primary captures use 144 × 44 cells, Consolas Regular at 15 px, and an 8 × 16 px cell. The painter uses the authored cell colors, with glow disabled so glyph edges and sampling gaps stay visible. Christmas uses high quality with adaptive sampling disabled, and roses use medium. The torus and M3 controls use their existing fixed sampling. Seeds, camera coordinates, and timestamps are in the [manifest](../captures/m8-baseline/manifest.json).
- I inspected the phase sheets and the sampled motion strips from all five scenes. Each motion excerpt preserves 16 consecutive frames evaluated at 30 Hz. The PNG strips show every fifth frame. The complete takes are stored as independently replayable ANSI in the [motion archive](../captures/m8-baseline/motion-ansi.zip). I also inspected the torus, Christmas, and rose at 80 × 28 and 240 × 80. Check glyphs at native scale when using the sheets.
- I decoded frames 0, 12, 24, 36, and 47 of the checked-in 24 FPS portrait export. The spread and title scale change through the sampled interval. The rose heads remain visually close together, and the lower pink ribbon and falling petals remain discernible. This clip is evidence for our own rose scene. [M6 portrait clip](../captures/m6/rose-portrait.mp4)
- I decoded six frames of the public Christmas GIF, spanning its introduction through its late motion cycle. In the mature composition the boughs and gifts remain separate from the moon and moving sleigh. The dark undersides and uneven highlights read across several tiers while the tree remains the same size. Those are useful cues for our composition and value structure. The moon and sleigh belong to that artwork. [ASCII Art Studio Christmas reference](https://github.com/applelog/ascii-art-studio#showcase-pieceschristmas-tree)
- I decoded six frames of the public rotating donut GIF. It is a desktop recording with a monochrome terminal inset. It demonstrates an intelligible ring and rotating silhouette at modest glyph density. Its recording cadence, font, and scale differ from our capture, so it supplies a shape reference. I consulted the other two repository descriptions for context. [Donut preview](https://github.com/TheHumanoidTyphoon/donut-ascii-animation/blob/main/donut-preview.gif) · [ASCII Terminal Screensaver](https://github.com/MattLeho/ASCII-Terminal-Screensaver) · [ASCII Diya](https://github.com/Jaym-0/ascii-diya)
- The materials available for review include the earlier public examples and the project’s own captures. Please attach the specific target animation files, or labeled full-resolution frames and consecutive frames with timestamps, if you intended additional references. In particular, an independent rose target would help adjudicate the desired petal shapes and composition.

## Scene observations

### Christmas M4

- **Geometry and detail.** The 2.70 s and 13.80 s views clearly separate several bough tiers. The middle tiers share long, smooth surfaces and similarly curved undersides. The geometry is generated as radial skirts with sparse directional accents at the lips, so the crown is more layered than a triangle while secondary branches and needles remain hard to read. Preserving the broad tier separation from the M3 growth control is a design preference. [Phases](../captures/m8-baseline/christmas-m4.png) · [Canopy source](../terminal_animation/animations/christmas_m4_geometry.py)
- **ASCII and light.** Dark undersides, green surfaces, and warm ornaments are recognizable, especially without the foreground lettering. At 144 × 44 the bright parts of the gifts, star, and face of the greeting use similarly dense gold glyphs. The gift and garland details lose some separation in the bright region. A quieter gold palette and stronger front/side differentiation are artistic proposals. Snow and the broad low-contrast ground provide depth cues. The measured baseline has sparse warm sparkles away from the foliage.
- **Motion and composition.** The first 0.55 s frame is mostly sky and gifts. The tree grows into the empty central area, and the letters enter from the right. During the 4.77–5.27 s take they travel left; tree geometry masks the rear pass at 13.80 s. The foreground greeting occupies about 120 of 144 projected columns at 4.80 s. At 7.40 s the projected span is still inside the canvas, but foreshortening and compressed counters make fragments look crowded on the left. The 80 × 28 view fits the phrase horizontally; its coarse counters make individual letters harder to distinguish. Typography competing with the boughs and presents is a composition issue to review. [Motion](../captures/m8-baseline/christmas-m4-motion.png) · [80-column view](../captures/m8-baseline/80-columns.png)

### Rose bouquet

- **Geometry and detail.** At 0.55 s the flower heads and stems have distinct silhouettes. During bloom, the left and central heads increasingly overlap. At 6.25 s and 8.20 s individual outer contours remain visible, while some inner lips and the edges between neighboring blooms disappear into a continuous pink texture. This persists in the wide medium-quality capture. The source uses parametric layers with seeded differences in reach and curl, plus a whole-head radial bend. Similar head shapes and an overlapping arrangement are plausible causes. The existing stems and diagonal leaves give the silhouette direction. [Phases](../captures/m8-baseline/rose-bouquet.png) · [Wide view](../captures/m8-baseline/240-columns.png) · [Petal source](../terminal_animation/animations/rose_geometry.py)
- **ASCII and light.** The red, pink, green, brown, and gold families are distinguishable. The interior shadows within similarly colored petals, and the contrast between the ribbon knot and the shaded wrapping, are weaker than the color separation between those families. Warmer paper fold edges and reserved highlights on inward-curled lips are artistic proposals for review.
- **Motion and composition.** The rose heads open at different times, and the bouquet sways as loose petals drift downward. The title hard-appears at 2.70 s before scaling up. The adjacent-frame count at that transition is 78 occupancy changes versus a median of 18 in the entrance take. The capture and the time-gated position update confirm the appearance step. At 6.25 s the title is inside the 80 × 28 frame, but early and narrow counters can become hard to read. The bright title, petals in the lower third, and the ribbon can compete for attention. [Motion](../captures/m8-baseline/rose-bouquet-motion.png) · [Timing source](../terminal_animation/animations/rose_bouquet.py)

### Torus and M3 controls

| Scene | Geometry and ASCII | Lighting and color | Motion and composition |
| --- | --- | --- | --- |
| Torus | Ring and bore are clear at the initial tilt. The edge-on frame keeps a distinct silhouette. At 240 × 80, one-cell interior gaps appear on the lit surface. | Cyan and bright specular glyphs show a rotating surface. Long repeated glyph bands and tightly packed highlights make the ramp easy to evaluate in isolation. | The angle and highlight change through the rotation take. The single centered subject, open background, and absence of typography and particles make it the shared-renderer control. |
| M3 growth | The simple tier silhouette and consistent green character runs read clearly. Broad bands and the lack of needles are appropriate for a growth fixture. | A simple green-to-dark gradient and a brown trunk make the form legible with few colors. | The first reveal step and the taller mid-growth silhouette are clear. The shape deliberately resets at 4.00 s. The fixture isolates reveal timing and carries no typography or atmosphere. |
| M3 bloom | The bud expands into a circular open form with a visible core. At 0.75 s the bud touches row zero, with projected points reaching y = −5.23 in the 144 × 44 canvas. | Pink cup and yellow core separate well at full opening. The dark wall of the closed form is less differentiated. | The eased expansion reads clearly against a simple background. The reset at 4.00 s is abrupt by design. This is a deformation fixture and has no typography or atmosphere. |

[Torus](../captures/m8-baseline/torus-3d.png) · [M3 growth](../captures/m8-baseline/m3-growth.png) · [M3 bloom](../captures/m8-baseline/m3-bloom.png) · [Control motion](../captures/m8-baseline/controls-motion.png)

## Confirmed mechanisms and limits

| Finding | Evidence and ownership |
| --- | --- |
| Interior coverage gaps at higher cell counts | A one-cell gap is an empty cell with ink on its four orthogonal neighbors. At 240 × 80 the torus had 268 such gaps at 0 s, 28 at 1.75 s, and 196 at 3.50 s. Every counted gap had an infinite depth value, which confirms absent coverage rather than a blank glyph selected for a visible sample. At 144 × 44 the same test found zero. The test excludes the large central bore and misses multi-cell gaps. This is a shared sampling/coverage issue for a fixed point cloud at high cell counts. |
| Discrete ASCII texture during motion | In the 144 × 44 front-orbit take, a median of 373 cells with ink in both consecutive frames changed glyph. A median of 4 of those cells changed glyph while retaining the same front point. Winner changes and deliberate motion are involved. This is a useful churn measure and cannot establish visible flicker by itself. [Renderer](../terminal_animation/graphics3d/points.py) · [Motion records](../captures/m8-baseline/manifest.json) |
| Material ramp and highlight behavior | The shared renderer takes the square root of weighted linear luminance, selects a material glyph by index, and can replace it with a projected tangent glyph. It clamps linear RGB before sRGB encoding. The ramp has no measured font-coverage ordering. Dense gold highlights and repeated cyan bands are observations. A calibrated ramp or highlight roll-off is an experiment, and neither would fill unowned cells. |
| Timing steps | The rose title is gated at 2.70 s. At the M3 4.00 s reset, 1,091 growth cells and 2,041 bloom cells changed occupancy in one transition. These are authored scene behaviors. The controls preserve them as timing evidence. |
| Backend tradeoffs | The shared cell grid is already resolved before terminal or graphical presentation. A larger graphical export can retain or reveal more cells depending on the chosen font and dimensions. Graphical glow is applied to drawn glyph pixels later. A physical Windows Terminal comparison with the intended font, display scale, display contrast, and live timing remains part of human review. |

## Visual rubric for review

Use the observations above for both baseline and revised scenes. Review at native scale and then at the intended viewing size. Controls exclude typography and atmosphere from their assessment because those subjects are absent by design. Keep the individual criteria visible instead of collapsing them into an aggregate score before human review.

| Criterion | Weight | Review question |
| --- | ---: | --- |
| Geometry and fine detail | 20% | Do the silhouette, overlaps, tips, and coverage hold through motion? |
| ASCII aesthetic | 20% | Are individual characters readable and are texture transitions deliberate? |
| Lighting and color | 15% | Do value and hue describe depth and distinguish materials? |
| Animation and temporal coherence | 15% | Do motion, easing, object reveals, and glyph changes read coherently? |
| Composition and spatial depth | 10% | Do negative space and occlusion establish a clear hierarchy? |
| Typography | 10% | Do the exact phrases read at the reference angle and smallest target grid? |
| Atmospheric effects | 10% | Do sparse effects reinforce space and timing without competing for attention? |

## Baseline performance

The existing benchmark ran 24 measured frames per case after six warmup frames on this Windows runner. Values are milliseconds except for FPS. ANSI presentation wrote to memory. Monitor refresh, font drawing, terminal I/O, and live frame pacing are outside these measurements. The median stage times and total are computed independently.

| Scene, grid, time | Geometry p50 | Renderer p50 | ANSI p50 | Total p50 | Total p95 | Uncapped FPS |
| --- | ---: | ---: | ---: | ---: | ---: | ---: |
| Torus, 240 × 80, 3.50 s | 0.05 | 21.29 | 15.02 | 38.50 | 49.21 | 26.2 |
| Christmas high, 144 × 44, 4.80 s | 14.38 | 20.17 | 3.71 | 37.94 | 54.92 | 24.9 |
| Bouquet medium, 144 × 44, 3.40 s | 10.42 | 9.53 | 4.05 | 23.19 | 36.22 | 39.7 |

All three p95 times exceeded the 33.3 ms frame budget. Rerun on the same machine with interleaved baseline and experiment runs before assigning any change to a visual refinement. See [benchmark usage](../README.md#measure-performance) for the command. The full existing suite passed all 77 tests.

## Reproduce the audit

From the repository root with NumPy and Pillow installed, run the capture tool against the M7 production source. Use a fresh output directory. Pass `--font` to select the same Consolas file on a machine with a different default. Retain separately named output for each future experiment.

```powershell
python -m tools.m8_baseline captures/m8-reproduction --revision ef580ca
python -m unittest discover -s tests -q
```

The [prioritized implementation plan](m8-roadmap.md) and [visual design guidelines](m8-visual-guidelines.md) are staged for review. M8.1 begins after review.
