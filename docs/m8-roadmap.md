# M8 implementation roadmap

M8.0 produced the [visual audit](m8-visual-audit.md), [baseline manifest](../captures/m8-baseline/manifest.json), and [design guidelines](m8-visual-guidelines.md). M8.1 is approved and complete. M8.2 and M8.3 have engineering approval. M8.4 is preserved as the pre-integration reference and M8.5 as the production comparison reference. The [M8.6 color and effects review](m8.6-color-and-effects.md) contains both fully decoded portrait exports. Hands-on Windows Terminal checks and final artistic approval remain open. The M8.0 baseline production source is `ef580ca`.

## M8.1 — Controlled shared-renderer experiments

The [M8.1-A coverage experiment](m8.1-a-coverage-experiment.md) is approved. Same-budget redistribution was rejected. Viewport-aware A2 remains an experimental reference and a candidate for future high-quality export. Live sampling follows the existing policy. Sampling performance work is deferred. Revisit A3 only if new coverage evidence establishes a need.

The [M8.1-B glyph experiment](m8.1-b-glyph-experiment.md) is approved. The live renderer retains handwritten palettes and deterministic absolute-time rendering. Font coverage calibration remains an offline material-authoring and diagnostic tool. The perceptual lookup and fixed dither were rejected. Revisit either approach only with new evidence.

The [M8.1-C lighting experiment](m8.1-c-lighting-experiment.md) tested material response first. The shared shoulder removed clipped output highlights and weakened some focal accents. The approved decision keeps the shared renderer, carries material guidance into the scene passes, and retains the shoulder as a diagnostic. The A1, A2, glyph and lighting artifacts remain available.

The table records the original investigation criteria for the completed M8.1 experiments.

| Priority and observed problem | Likely cause and scope | Proposed experiment | Expected visual result and performance risk | Verification |
| --- | --- | --- | --- | --- |
| P1. Unowned pinholes on the torus at 240 × 80 | Fixed parametric point count and one winning point per integer cell. Shared coverage. | First compare fixed and aspect-aware sample distribution at similar point count. If coverage remains poor, test bounded subcell coverage around visible surface samples with a depth guard. | Fewer pinholes on continuous surfaces while preserving the actual bore and thin edges. Adaptive sampling raises geometry cost. Subcell coverage can add buffers, depth work, and memory traffic. | Compare the same angles at 80 × 28, 144 × 44, and 240 × 80. Record four-neighbor unowned gaps, silhouettes, depth ordering across the bore, and stage p95. Reject edge bloat or fills across occluder boundaries. |
| P2. Repeated glyph bands on the torus and noisy substitution during motion | Index-based density on handwritten ramps, one point per cell, and changing visibility winners. Shared glyph mapping and font-dependent presentation. | Compare a measured Consolas ink-coverage ramp with the existing ramp under the same colors and normals. Test a fixed spatial pattern only if hard bands remain. Use the existing material ramps as opt-in comparison inputs. | More consistent perceived density, quieter transitions, and preserved small contour marks. Lookup cost should be small. Additional dithering can raise glyph churn or introduce a visible lattice. | Lock the torus camera and sample times. Inspect native-size ANSI and PNG frames, measure stable-owner glyph changes, and review moving bands. Repeat in a second terminal font to distinguish renderer gains from a Consolas-only match. |
| P3. Similar brightness among the star, lettering, and ornaments | Scene material values feed a hard shared RGB clip before sRGB conversion. Scope starts in scene materials. A shared highlight curve is conditional. | Compare a small material exposure and roughness pass first. If the rounded torus highlight also loses structure, test hue-preserving highlight compression as a separate shared experiment. | Better material separation with some headroom for bright edges. Exposure tuning is cheap. Per-sample tone mapping adds work and could dull small highlights. | Inspect highlight shape and clipped channels at the same camera and times. Compare artwork at native cells and its intended scaled output. Keep the change only when it improves the lighting without flattening dark detail. |

M8.1 is closed. Reopen a shared-renderer experiment only when new evidence demonstrates a significant limitation.

## M8.2 — Christmas artistic refinement

`christmas-m8` is the accepted refined scene. `christmas-m4` remains the historical baseline. The scope and evidence are documented in the [M8.2 refinement report](m8.2-christmas-refinement.md). The table records the initial artistic priorities.

| Priority and observed problem | Likely cause and scope | Proposed experiment | Expected visual result and performance risk | Verification |
| --- | --- | --- | --- | --- |
| P1. The foreground phrase crowds the gifts and boughs. Oblique counters become tight. | Orbit radius, focal distance, per-letter placement, stroke and spacing. Christmas composition and text geometry. | First A/B framing and letter spacing at the hero pass and side angle. Then try separate face and bevel sampling weights if shape is still weak. Keep the exact phrase **Merry X'mas**, world-space orbital positions, and existing occlusion. | Stronger word separation, readable apostrophe, and room for the tree. Repositioning is cheap. Denser glyph geometry may raise projection and surface costs. | Read the phrase at 80 × 28 and 144 × 44 around the foreground and side angles. Check screen-right-to-left foreground travel, rear occlusion, and the same timestamps without a camera substitution. |
| P2. Five coherent tiers still resemble smooth radial skirts at large scale. Intro shows mostly gifts and sky. | Repeated skirt profile, limited twig geometry, and a height/radius time threshold. Christmas geometry and timeline. | Keep the five main bough tiers and build a few directional secondary sprigs around exposed folds. Compare uneven branch lengths and short local growth ramps with the current reveal. | More natural tier breaks and an early tree anchor. Extra points increase transform and depth work; a broad smoothing pass would weaken the tier definition. | Compare introduction, mid-growth, hero, and rear stills. Evaluate consecutive reveal steps, silhouette read at small grid sizes, and before/after render timings. |
| P3. Decorations merge at the brightest levels. In dense frames, nearby foliage reads separately from lights. | Similar gold palette values, sparse lighting envelope, and no visibly localized material response. Christmas decoration lighting. | Tune star, garland, baubles, and word faces independently. Trial a brief warm response confined to nearby branches during a sparkle burst. Keep sparse atmospheric trajectories. | Better star/garland/metal separation and a local depth cue. Palette edits are cheap. Unbounded light searches would add repeated per-point cost. | Inspect hero and rear phases and a burst take. Limit the response spatially. Track the peak frame cost during the event and check that background stars remain subordinate. |

## M8.3 — Rose bouquet artistic refinement

`rose-bouquet-m8` has engineering approval. It preserves hierarchical geometry, independent petal deformation, cached surface derivatives, deterministic animation, and scene-specific materials. `rose-bouquet` is the historical baseline. The [M8.3 report](m8.3-rose-refinement.md) records the original visual and performance review. The table records the initial artistic priorities.

| Priority and observed problem | Likely cause and scope | Proposed experiment | Expected visual result and performance risk | Verification |
| --- | --- | --- | --- | --- |
| P1. Mature heads merge into similar pink masses and inner petal layers disappear. | Overlapping head placement, similar base geometry, a whole-head radial bend, and similar luminance values between adjacent petals. Rose geometry, material, and bloom tracks. | A/B the head spacing and lean before editing shader behavior. Then try one local petal layer unfurl, with staggered curled lips and a darker shadow band under the edge. | Each rose should read as a distinct layered flower in the same bouquet. Extra deformed layers can raise geometry time and point count. | Compare buds, early bloom, completed bouquet, and sway. Preserve visible overlap and head hierarchy at both 80 × 28 and 144 × 44. Evaluate geometry p95 during the transition. |
| P2. The ribbon and wrapping lose separation, and the title appears abruptly and rivals the bouquet. | Fold normals, low contrast among nearby values, and a hard title gate ahead of the scale track. Rose composition, materials, and animation. | Set one clear fold key light and reserve highlights for the ribbon loop and knot. Compare a short continuous entrance and narrower spacing/weight choices for **FOR YOU**. Keep falling petals sparse near the reading zone. | Better separation from the bouquet and a smoother title handoff. Changes to lighting and timing are cheap. More layered geometry and more active particles increase render cost. | Inspect consecutive frames around 2.70 s and around the completed portrait. Verify exact text readability, safe margins, subtle title entrance, and the simultaneous falling-petal silhouette. |

## M8.4 — Verification and final polish

The [final polish report](m8.4-final-polish.md) records the diagnosed losses between geometry, shading, cell ownership, and glyph rasterization. The scene-level changes address canopy separation and greeting readability, rose layers and ribbon structure, and portrait framing. The package includes both full portrait exports, comparative evidence, and the remaining review checklist. Final M8 artistic approval requires human inspection of the final animations.

Christmas review points carried forward from M8.2:

- Repetitive glyph texture within dense foliage.
- Foreground and background branches need clearer separation.
- Typography competes with the tree and gifts in some views.
- Overall visual sophistication needs further artistic refinement.

1. Save accepted before/after series using the [same capture matrix](../tools/m8_baseline.py). Keep original timestamps, camera, grid, quality, seed, and presentation settings for the comparison. Add explicitly labeled framing variants where the creative decision changes one of those inputs.
2. Keep the raw ANSI, native graphical glyph previews, contact sheets, and short playback clips. Review growth, bloom, orbit, and falling effects as sequences. Assess character shape and cadence in a live Windows Terminal during human review.
3. Preserve the regression tests for strings, orbit direction, occlusion, and deterministic capture. Byte equality applies to preserved baselines and repeat captures of the same revision. Use geometry, glyph, occupancy, and visual comparisons to review intentional revisions.
4. Run the existing tests and repeat stage benchmarks with the same settings and alternating runs where practical. Record median and p95 per stage, along with per-case geometry budgets and live terminal throughput. Review regressions alongside the visual change that caused them.
5. Record observations for the ten artistic criteria in the M8.4 review and retain the reviewed captures. Human review is the approval gate for the final artistic result.

## M8.5 — Artistic direction and production integration

The reviewer selected Style A, Rich and Saturated, for both scenes and Prototype B, Classic Hybrid Tea, for the bouquet. The [artistic direction study](m8.5-artistic-direction.md) preserves the other treatments and flower forms. The [integration report](m8.5-integration.md) records the scene materials, cached flower deformation, visual comparisons, performance and both decoded portrait exports. Review the integrated animations and complete the live terminal checks before closing M8.

## M8.6 — Color vibrancy, brightness, and visual effects

The reviewer accepted the existing geometric detail and requested greater saturation, brightness, and more visible luminous effects. Both refined scenes now use Radiant and Luminous with Magical effects over the frozen M8.5 geometry. Deterministic star twinkles, glitter, bursts, short trails, and surface sweeps use the existing depth renderer. The [M8.6 report](m8.6-color-and-effects.md) records the comparisons and verification. Review both full animations and complete the remaining Windows Terminal checks before closing M8. Final artistic approval and the start of M9 remain pending.
