# Reference-first extraction roadmap

R1.1 freezes the original visual behavior. Future changes should use the pinned import as an oracle and put experimental extracted implementations in a separate candidate tree. Before merging an extraction, reproduce its matched phase and motion comparisons, inspect the exact layers it can affect, and record owner acceptance of any intentional image difference. Each change should be small enough to revert without taking other renderers with it. [Regression protocol](visual-regression-strategy.md)

| Order | Future extraction | First proving cases and gate |
| --- | --- | --- |
| 1 | Execution and output plumbing | Start with screenshot and FFmpeg output handling first. Reuse the existing launcher implementation as the test surface. Verify RGB PNGs and decoded output for Rose and Universe (odd and even dimensions) and retain the distinct reset and no-reset rules for Poolrooms and Snow. Keep the camera clocks in the current artwork entry points until playback parity is proven. |
| 2 | Grid settings, glyph atlas and presentation | Move the identical tile centering paths first using Betta and Duo. Test Rose and Heart's palettized path independently. Compare native font metrics and glyph crops, including Heart's equation and Snow's separately rendered text. |
| 3 | Additive layers and selected glow | Verify a two-scale glow helper on Betta and Rose with existing order and sources. Extend to Snow's different scales and Poolrooms' threshold only after comparing them. Move persistent trails separately, covering both whole-image and steady-mark preservation with Rose, Heart, and Universe. |
| 4 | Glyph-selection utilities | Share the table construction first where pool order is identical. Extract coordinate hashing only after pool index, seed, dtype and time quantization agree. Leave Snow and Poolrooms' material and motion rules with their callers. |
| 5 | Camera and projection utilities | Start with pure basis or perspective functions in matched point scenes. Validate scene-specific camera and clipping behavior with Capybara and Snow. Universe's analytical rays and Poolrooms' painted underlay are separate strategies. |
| 6 | Visibility and rasterization utilities | Compare identical ownership reducers first. Validate Betta coverage, Rose part boundaries, Eiffel linework and Snow glass separately. Keep depth conventions and tie order as explicit parts of the tests. |
| 7 | Geometry, particles and animation | Identify small equivalent pure functions in proven scenes. Validate exact flashes, emission epochs and movement before unifying behavior. Preserve the time and shapes authored by each artwork. |
| 8 | Scene authoring interfaces | Stabilize only interfaces already demonstrated by multiple approved artworks. Revisit after the common components are proven across point, curve, ray and image-based pipelines. |

The recommended first extraction is **execution and export plumbing**, kept outside the preserved renderer sources. It can be reviewed with a stable byte comparison across all nine scenes and full decode without mixing ownership, lighting or glyph choices into the change.
