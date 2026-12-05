# Reference-first extraction roadmap

R1.1 freezes the original visual behavior. Future changes should use the pinned import as an oracle and put experimental extracted implementations in a separate candidate tree. Before merging an extraction, reproduce its matched phase and motion comparisons, inspect the exact layers it can affect, and record owner acceptance of any intentional image difference. Each change should be small enough to revert without taking other renderers with it. [Regression protocol](visual-regression-strategy.md)

| Order | Future extraction | First proving cases and gate |
| --- | --- | --- |
| 1 | [R2.1 execution and output plumbing](r2.1-output-infrastructure.md) | Approved. PNG and FFmpeg utilities share a native RGB input while scene clocks stay with their callers. |
| 2 | [R2.2 grid metrics, glyph atlas and rasterization](r2.2-glyph-infrastructure.md) | Review package. Exact RGB atlas and blit for seven artworks, palette atlas and blit for Rose and Heart, and native metric and historical frame comparisons for every candidate. |
| 3-A | [R2.3-A additive compositing and multi-scale glow](r2.3a-compositing-and-glow.md) | Review package. All nine use shared downsampling and weighted additive operations. Exact stage comparisons cover distinct Snow and Poolrooms paths and the smoothscale-only fallback. |
| 3-B | [R2.3-B temporal trails](r2.3b-temporal-trails.md) | Review package. Seven candidates share in-place operations with independently owned history, exact ordered replay and original steady-mark and shot policies. |
| 4 | Glyph-selection utilities | Share the table construction first where pool order is identical. Extract coordinate hashing only after pool index, seed, dtype and time quantization agree. Leave Snow and Poolrooms' material and motion rules with their callers. |
| 5 | Camera and projection utilities | Start with pure basis or perspective functions in matched point scenes. Validate scene-specific camera and clipping behavior with Capybara and Snow. Universe's analytical rays and Poolrooms' painted underlay are separate strategies. |
| 6 | Visibility and rasterization utilities | Compare identical ownership reducers first. Validate Betta coverage, Rose part boundaries, Eiffel linework and Snow glass separately. Keep depth conventions and tie order as explicit parts of the tests. |
| 7 | Geometry, particles and animation | Identify small equivalent pure functions in proven scenes. Validate exact flashes, emission epochs and movement before unifying behavior. Preserve the time and shapes authored by each artwork. |
| 8 | Scene authoring interfaces | Stabilize only interfaces already demonstrated by multiple approved artworks. Revisit after the common components are proven across point, curve, ray and image-based pipelines. |

After R2.3-B review, R2.4 can start with exact shared brightness-pool table construction. Gate candidate glyph maps and ordered trail replay before considering coordinate hashes or artwork-specific thresholds.
