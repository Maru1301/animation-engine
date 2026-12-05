# Reference-first extraction roadmap

R1.1 freezes the original visual behavior. Future changes should use the pinned import as an oracle and put experimental extracted implementations in a separate candidate tree. Before merging an extraction, reproduce its matched phase and motion comparisons, inspect the exact layers it can affect, and record owner acceptance of any intentional image difference. Each change should be small enough to revert without taking other renderers with it. [Regression protocol](visual-regression-strategy.md)

| Order | Future extraction | First proving cases and gate |
| --- | --- | --- |
| 1 | [R2.1 execution and output plumbing](r2.1-output-infrastructure.md) | Approved. PNG and FFmpeg utilities share a native RGB input while scene clocks stay with their callers. |
| 2 | [R2.2 grid metrics, glyph atlas and rasterization](r2.2-glyph-infrastructure.md) | Review package. Exact RGB atlas and blit for seven artworks, palette atlas and blit for Rose and Heart, and native metric and historical frame comparisons for every candidate. |
| 3 | Additive layers and selected glow | Verify a two-scale glow helper on Betta and Rose with existing order and sources. Extend to Snow's different scales and Poolrooms' threshold only after comparing them. Move persistent trails separately, covering both whole-image and steady-mark preservation with Rose, Heart, and Universe. |
| 4 | Glyph-selection utilities | Share the table construction first where pool order is identical. Extract coordinate hashing only after pool index, seed, dtype and time quantization agree. Leave Snow and Poolrooms' material and motion rules with their callers. |
| 5 | Camera and projection utilities | Start with pure basis or perspective functions in matched point scenes. Validate scene-specific camera and clipping behavior with Capybara and Snow. Universe's analytical rays and Poolrooms' painted underlay are separate strategies. |
| 6 | Visibility and rasterization utilities | Compare identical ownership reducers first. Validate Betta coverage, Rose part boundaries, Eiffel linework and Snow glass separately. Keep depth conventions and tie order as explicit parts of the tests. |
| 7 | Geometry, particles and animation | Identify small equivalent pure functions in proven scenes. Validate exact flashes, emission epochs and movement before unifying behavior. Preserve the time and shapes authored by each artwork. |
| 8 | Scene authoring interfaces | Stabilize only interfaces already demonstrated by multiple approved artworks. Revisit after the common components are proven across point, curve, ray and image-based pipelines. |

After R2.2 review, the proposed R2.3 work is **additive glow primitives** for Betta and Rose. Preserve their starting surfaces, gains, native blur implementation and layer order. Review Snow and Poolrooms separately before adding them. Keep persistent trails for an independently verified milestone.
