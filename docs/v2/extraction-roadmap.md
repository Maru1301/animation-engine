# Reference-first extraction roadmap

R1.1 freezes the original visual behavior. Future changes should use the pinned import as an oracle and put experimental extracted implementations in a separate candidate tree. Before merging an extraction, reproduce its matched phase and motion comparisons, inspect the exact layers it can affect, and record owner acceptance of any intentional image difference. Each change should be small enough to revert without taking other renderers with it. [Regression protocol](visual-regression-strategy.md)

| Order | Future extraction | First proving cases and gate |
| --- | --- | --- |
| 1 | [R2.1 execution and output plumbing](r2.1-output-infrastructure.md) | Approved. PNG and FFmpeg utilities share a native RGB input while scene clocks stay with their callers. |
| 2 | [R2.2 grid metrics, glyph atlas and rasterization](r2.2-glyph-infrastructure.md) | Review package. Exact RGB atlas and blit for seven artworks, palette atlas and blit for Rose and Heart, and native metric and historical frame comparisons for every candidate. |
| 3-A | [R2.3-A additive compositing and multi-scale glow](r2.3a-compositing-and-glow.md) | Review package. All nine use shared downsampling and weighted additive operations. Exact stage comparisons cover distinct Snow and Poolrooms paths and the smoothscale-only fallback. |
| 3-B | [R2.3-B temporal trails](r2.3b-temporal-trails.md) | Review package. Seven candidates share in-place operations with independently owned history, exact ordered replay and original steady-mark and shot policies. |
| 4 | [R2.4 glyph selection and brightness pools](r2.4-glyph-selection.md) | Review package. All nine share repeated table construction. Equivalent quantization, coordinate hashing and phase arithmetic have distinct caller sets. Exact glyph-map and ordered replay gates cover the local policies. |
| 5 | [R2.5 camera and projection utilities](r2.5-camera-and-projection.md) | Review package. Six candidates share proven spatial operations. Exact traces cover camera vectors, depth, point coordinates, masks and ordered playback. |
| 6 | Visibility and rasterization utilities | Compare identical ownership reducers first. Validate Betta coverage, Rose part boundaries, Eiffel linework and Snow glass separately. Keep depth conventions and tie order as explicit parts of the tests. |
| 7 | Geometry, particles and animation | Identify small equivalent pure functions in proven scenes. Validate exact flashes, emission epochs and movement before unifying behavior. Preserve the time and shapes authored by each artwork. |
| 8 | Scene authoring interfaces | Stabilize only interfaces already demonstrated by multiple approved artworks. Revisit after the common components are proven across point, curve, ray and image-based pipelines. |

After R2.5 review, start with a proven common point-ownership operation. Trace winning point indices, depth sign, ties and mark priority before comparing full frames. Keep coverage accumulation, glass intersections, ray hits, painted layers and directional contour generation with their existing callers during the proving work.
