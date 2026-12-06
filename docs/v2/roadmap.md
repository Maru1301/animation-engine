# V2 roadmap

| Milestone | Work | Gate |
| --- | --- | --- |
| R0 · Architecture reset | Archive V1, study the reference outputs and choose a strategy. | Comparison record and explicit criteria available. |
| R1 · Rose artwork | Build and compare standalone visual treatments, export the leading candidate, and verify the footage. | Owner approves the look in motion or requests further Rose iteration. |
| R2 · Christmas artwork | Create a new Christmas artwork and use Snow Globe as a reference. Pick rendering techniques for the scene. | Owner independently approves both artworks. |
| R3 · Engine extraction | Extract only capabilities demonstrated by both artworks. Compare every extraction to approved images and motion. | Stable visual regressions over both originals. |
| R4 · Generalization | Create an original third scene with a different workload. | Third artwork is expressive and readable using the extracted capabilities where useful. |
| R5 · SDK | Stabilize documented interfaces, presets, packaging, and authoring utilities. | Multiple successful artworks and independent authoring validation. |
| R6 · Production readiness | Optimize measured bottlenecks and add justified backends and tooling. | Appearance holds and actual stage and playback measurements meet agreed targets. |

The table above records the original visual-first plan. The approved reference-first track runs on `engine-v2-reference` and uses pinned artwork output as its visual contract.

| Reference-first milestone | Work | Gate |
| --- | --- | --- |
| [R1.1](reference-foundation.md) | Import all nine credited reference programs and establish the visual oracle. | Approved reference foundation. |
| [R2.1](r2.1-output-infrastructure.md) | Share PNG and FFmpeg output for already rendered RGB frames. | Preserve the import and exact RGB, verify every PNG and clip, and review stage timings. |
| [R2.2](r2.2-glyph-infrastructure.md) | Share native grid metrics and equivalent RGB and palette atlas and raster functions. | Exact atlases and historical appearance for all nine extracted candidates. |
| [R2.3-A](r2.3a-compositing-and-glow.md) | Share downsampling, optional Gaussian blur, and weighted additive blending. | Exact glow stages and historical motion. |
| [R2.3-B](r2.3b-temporal-trails.md) | Share persistent history attenuation and merge. | Exact intermediate history, authored resets, ordered replay and archive comparisons. |
| [R2.4](r2.4-glyph-selection.md) | Share pool construction and proven selection arithmetic. | Exact pool tables, intermediate glyph maps, ordered history, and archived frames and clips. |
| [R2.5](r2.5-camera-and-projection.md) | Share proven camera basis, transform and continuous projection operations. | Exact coordinates, clipping, ordered camera motion, archived frames and clips. |
| [R2.6-A](r2.6a-depth-and-ownership.md) | Share proven depth and point-winner stamping operations. | Exact winners, ties, attributes, visibility replay and archived frames and clips. |
| [R2.6-B](r2.6b-coverage-and-contours.md) | Share proven contour views, comparisons and directional glyph selection. | Exact neighbor masks, authored stroke priority, weighted coverage and archived replay. |
