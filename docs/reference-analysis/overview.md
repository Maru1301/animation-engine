# M8.R reference repository analysis

- **Reference** · [dwcminh/ascii-art at be7ed4f](https://github.com/dwcminh/ascii-art/tree/be7ed4f59ac7ddd52b300139ce182c2d853de380)
- **Production comparison** · [animation-engine at 0cb94c5](https://github.com/Maru1301/animation-engine/tree/0cb94c5)

The strongest near-term direction for M8 is to preserve the existing point geometry, keep glyphs sharp, and make high-energy accents more deliberate. The reference Rose uses colored fill, depth/part edges, and sparse high-energy stars to make flowers and accents read, while Snow Globe contrasts a cold outline and dark atmosphere with short warm highlights. Neither case establishes that our geometry needs redesign. For future work, one ASCII framebuffer can support point, stroke, baked implicit, analytical ray, and image-to-cell strategies without a common scene representation. [Matched evidence](../../captures/reference-analysis/matched-comparison.jpg) · [rose_bouquet.py:691-804](https://github.com/dwcminh/ascii-art/blob/be7ed4f59ac7ddd52b300139ce182c2d853de380/ROSE-BOUQUET/rose_bouquet.py#L691-L804) · [snow_globe.py:955-1037](https://github.com/dwcminh/ascii-art/blob/be7ed4f59ac7ddd52b300139ce182c2d853de380/SNOW-GLOBE/snow_globe.py#L955-L1037)

## Scope and provenance

The reference was cloned with `--depth 1 --single-branch` into a temporary directory outside this repository. The exact HEAD was `be7ed4f59ac7ddd52b300139ce182c2d853de380`. The tracked inventory has 67 files: four root/config files and seven per artwork. There are exactly nine artwork directories, each with one Python file, its README and license, the requirements/ignore files, a preview GIF and reel MP4. All nine dependency lists declare NumPy ≥1.24 and pygame-ce ≥2.5; the scripts otherwise import standard-library modules. [Tracked inventory with blob IDs](../../captures/reference-analysis/inventory.tsv) · [README.md:1-56](https://github.com/dwcminh/ascii-art/blob/be7ed4f59ac7ddd52b300139ce182c2d853de380/README.md#L1-L56)

The published terms credit **@dwcminh.ascii** and restrict use, AI assistance, and reuse of the original images and videos. The project owner confirmed the author authorized this study and use of the whole repository. The package attributes the source and records newly rendered review evidence from the authorized checkout. Upstream source files, original GIFs and original reels stay in the isolated clone. Duo is unofficial fan art and the author's permission does not grant Duolingo's underlying character rights. The evidence is for technical review, with no broader redistribution or commercial license implied. [LICENSE.txt:1-29](https://github.com/dwcminh/ascii-art/blob/be7ed4f59ac7ddd52b300139ce182c2d853de380/LICENSE.txt#L1-L29) · [Duo's piece-specific terms](https://github.com/dwcminh/ascii-art/blob/be7ed4f59ac7ddd52b300139ce182c2d853de380/DUO-OWL/LICENSE.txt#L24-L29)

Source review covered the nine artwork entrypoints, their work performed at import, dependency lists and output paths. Interactive launcher code was bypassed. The reviewed programs were imported one at a time in the isolated checkout with SDL dummy video/audio. The harness checked the exact revision and a clean tree, called the original renderer at selected elapsed times, and wrote review artifacts outside that checkout. At this milestone no production rendering code, dependencies, or engine milestones change. [Acquisition inventory](../../captures/reference-analysis/inventory.tsv) · [Reproduction harness](../../captures/reference-analysis/reproduce.py)

## Findings by evidence type

- **Verified in source.** Six scenes share the projected point and part/depth-contour pattern. Heart computes stroke coverage into cells. Universe intersects analytical geometry from cell rays. Poolrooms paints first, then derives letters and retains the pixel painting. Capybara's implicit skin is baked once and reaches the existing point family. [Rendering pipelines](rendering-pipelines.md) · [Geometry techniques](geometry-techniques.md)
- **Experimental.** At native resolution, the nine rendered phase sheets preserve visibly different character treatments. Matched 88 × 74 displays show the reference Rose's compact stars and small strong contours, and Snow Globe's glass and local lamp bands, with our production scenes retaining their distinct scale, geometry, text, and camera. The timing measurements establish stage costs under sampled workloads, while scene content and graphical post-processes differ. [Matched stills](../../captures/reference-analysis/matched-comparison.jpg) · [Decoded motion samples](../../captures/reference-analysis/decoded-motion-contact.jpg)
- **Unverified hypotheses.** On our own assets, softer emissive halos may make small accents read from farther away, near-owner contour marks may improve separation, and stable equal-ink variants may reduce repetitive rows. The reference renders offer concrete reasons to test each hypothesis independently. They cannot establish the relative contribution of font, contours, pigment, halo, resolution, or camera. [Controlled test proposals](architecture-proposal.md#m86-research-follow-up-after-approval)
- **Proposals.** Reuse existing timelines, glyph images, point workspaces and scene boundaries. Consider a narrow stroke reducer, an implicit-to-point bake, and separately staged ray and image-to-cell strategies as original validation scenes require them. [Capability matrix](capability-matrix.md) · [Architecture proposal](architecture-proposal.md) · [Revised roadmap](revised-roadmap.md)

## Rendered reproduction and measured workloads

Every artwork has four full native PNGs, a phase contact sheet and a 60-frame 24 FPS MP4 containing two 30-frame excerpts. The clips are discontinuous between the excerpts. Each was fully decoded with FFmpeg `-xerror`. The phase sheets and sampled decoded frames were inspected. Font family requests are from the source; the harness also records the resolved font. Odd native widths are padded by one pixel along the right edge solely for the yuv420p MP4. No production backend was altered for the evaluation. [Per-artwork visual evidence](artwork-catalog.md) · [Decoded sample record](../../captures/reference-analysis/decoded-motion.json)

| Artwork | Grid / cell pixels / font size | Native canvas | Occupied glyph fraction p50 | Native draw p50/p95 ms | Matched draw p50/p95 ms | Observed sample count or budget |
| --- | --- | --- | ---: | ---: | ---: | --- |
| BETTA-FISH | 113 × 103 / 7 × 10 / 11 px | 791 × 1030 | 22.2% | 42.37/47.83 | 40.77/44.05 | 34,876 submitted p50; 8,000 torso seeds |
| CAPYBARA | 113 × 103 / 7 × 10 / 11 px | 791 × 1030 | 38.6% | 39.87/45.65 | 38.50/43.52 | 44,245 submitted p50; 32,510 cached skin |
| DUO-OWL | 88 × 74 / 9 × 14 / 15 px | 792 × 1036 | 38.9% | 23.90/25.72 | 23.56/25.97 | 31,506 submitted p50; 50,200 cached points |
| EIFFEL-TOWER | 88 × 74 / 9 × 14 / 15 px | 792 × 1036 | 20.9% | 25.94/30.26 | 25.41/29.72 | 39,249 cached tower points; separate crowd |
| HEART | 88 × 74 / 9 × 14 / 15 px | 792 × 1036 | 30.5% | 19.95/22.24 | 19.14/21.28 | 40,663 curve segments p50 |
| POOLROOMS | 99 × 86 / 8 × 12 / 13 px | 792 × 1032 | 34.5% | 84.28/92.71 | 85.81/102.17 | Mixed image and facet workload |
| ROSE-BOUQUET | 113 × 105 / 7 × 10 / 11 px | 791 × 1050 | 31.1% | 30.08/35.18 | 26.07/29.14 | 69,732 surface samples p50; culling varies |
| SNOW-GLOBE | 112 × 104 / 7 × 10 / 11 px | 784 × 1040 | 47.7% | 28.89/34.94 | 24.88/30.16 | 77,518 submitted p50; 108,108 cached points |
| UNIVERSE | 88 × 74 / 9 × 14 / 15 px | 792 × 1036 | 22.1% | 31.80/45.74 | 32.45/45.00 | Up to one primary grid ray per cell in ray scenes, plus layer-dependent tests and point sprites |

Times come from 48 timed draws per setting, across three repeats with warm-ups, mixing four authored phases. Cell time includes scene evaluation and visibility; reference Pygame presentation includes atlas raster, color, glow, trails and HUD as present. Poolrooms separates pixel construction from cell generation. Its native pixel construction p50/p95 was 67.79/76.49 ms, versus 4.31/5.96 ms for letters. Headless process working set/current and peak were recorded on Windows per artwork process, including imports and buffers. Native examples are 81.7/92.4 MiB for Rose, 106.1/120.0 MiB for Snow Globe, and 87.3/103.1 MiB for Poolrooms. A zero sample field in JSON means the path was not instrumented for comparable point/segment counts. [Reference measurement files](../../captures/reference-analysis/) · [Instrumentation](../../captures/reference-analysis/reproduce.py)

### Production comparison at the shared viewport

The matched viewport is 88 × 74, 9 × 14 px cells, 15 px requested Consolas, 792 × 1036, on the same Windows host. For production, a study-only glyph metric override keeps the surface and exact cell grid aligned. Pillow rasterizes our selected cells without artistic glow; Pygame retains the reference renderers' default artistic post-processing. Projection, sample budgets, visual tasks, overlays and author lighting differ, so the table is a stage-budget comparison. It cannot establish relative engine throughput on equivalent scene content. Snow Globe and the Eiffel/Universe hybrids also do work outside the source counts in the first table. [Production measurement JSON](../../captures/reference-analysis/production-matched-measurements.json) · [Comparison harness](../../captures/reference-analysis/compare_baseline.py)

| Matched scene | Cell generation p50/p95 ms | Graphical presentation p50/p95 ms | Draw p50/p95 ms | Occupied p50 |
| --- | ---: | ---: | ---: | ---: |
| Reference Snow Globe | 15.16/19.64 | 9.94/10.96 | 24.88/30.16 | 58.2% |
| M8.5 Christmas | 3.04/4.37 geometry, 5.49/7.15 renderer | 6.50/7.98 | 15.80/17.75 | 27.9% |
| Reference Rose Bouquet | 14.24/16.71 | 11.78/13.26 | 26.07/29.14 | 37.0% |
| M8.5 Rose | 3.83/4.53 geometry, 3.74/4.93 renderer | 6.64/7.94 | 14.87/16.50 | 27.2% |
| M8.5 Torus control | .01/.02 geometry, 1.35/1.71 renderer | 4.47/5.17 | 5.72/6.72 | 13.8% |

The reference launchers use a **30 FPS target**. In these headless tests Betta, Capybara and Poolrooms had native medians past the 33.3 ms budget, and Rose, Snow Globe, and Universe crossed it in the tail. Those observations concern draw capacity. The dummy driver bypasses display timing, input scheduling, and monitor refresh, so live cadence is unverified. Review clips have 24 FPS encoded cadence. [betta_fish.py:948-981](https://github.com/dwcminh/ascii-art/blob/be7ed4f59ac7ddd52b300139ce182c2d853de380/BETTA-FISH/betta_fish.py#L948-L981) · [poolrooms.py:1055-1084](https://github.com/dwcminh/ascii-art/blob/be7ed4f59ac7ddd52b300139ce182c2d853de380/POOLROOMS/poolrooms.py#L1055-L1084) · [snow_globe.py:1224-1251](https://github.com/dwcminh/ascii-art/blob/be7ed4f59ac7ddd52b300139ce182c2d853de380/SNOW-GLOBE/snow_globe.py#L1224-L1251)

### Reproduce locally

Use Python 3.11 or later with NumPy, pygame-ce, and Pillow. Add an FFmpeg executable with libx264 for motion. The wrappers are original research utilities and reuse files from a separately obtained checkout.

```powershell
$ref = Join-Path $env:TEMP 'ascii-art-m8r-reference'
git clone https://github.com/dwcminh/ascii-art.git $ref
git -C $ref checkout --detach be7ed4f59ac7ddd52b300139ce182c2d853de380
$evidence = 'captures/reference-analysis'
$pieces = 'BETTA-FISH','CAPYBARA','DUO-OWL','EIFFEL-TOWER','HEART','POOLROOMS','ROSE-BOUQUET','SNOW-GLOBE','UNIVERSE'
foreach ($piece in $pieces) {
    python "$evidence/reproduce.py" $ref $evidence $piece --ffmpeg ffmpeg
}

$production = Join-Path $env:TEMP 'ascii-art-m8r-production'
New-Item -ItemType Directory -Path $production -Force | Out-Null
$archive = Join-Path $production 'baseline.zip'
git archive --format=zip -o $archive 0cb94c5 terminal_animation
Expand-Archive -LiteralPath $archive -DestinationPath $production
Rename-Item -LiteralPath (Join-Path $production 'terminal_animation') -NewName '_m8r_baseline'
python "$evidence/compare_baseline.py" $production $evidence
```
