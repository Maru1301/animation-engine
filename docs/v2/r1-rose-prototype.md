# V2-R1 Rose prototype

Velvet is the candidate for the owner's review. The seven-flower silhouette, curled pink lips, green leaves, wine-red bow, and gold message read together in the portrait. The two alternate treatments are included so the owner can compare different compositions, visibility strategies, and lighting. The prototype still trails the reference in red-to-pink separation, atmospheric layering, and the expressiveness of its mature motion. Artistic approval remains open. [Full portrait animation](../../captures/v2/r1/rose-velvet-portrait.mp4) · [R0 reference baseline](reference-quality-baseline.md)

## Visual comparisons

| Treatment | What changes | What the rendered results show |
| --- | --- | --- |
| Velvet | Seven-head fan, crisp owner-aware contours, emerald foliage, narrow local halos, small camera orbit | The lower flowers, leaves, and bow remain distinct at reduced size. Petal interiors still form horizontal glyph bands in places, and the strongest bloom highlights read closer to pink than crimson. |
| Moonlight | Asymmetric seven-head cascade, larger orbit, lilac and teal response, stronger halo, short selective trails | The larger camera move and bright edge lighting reveal the cups. The broader halo softens some of the shallow lips and the cool color dominates at small size. |
| Gilded | More separated five-head tier, warm light, olive foliage, copper bow, four subcell coverage votes | The spaced heads and coverage vote make more individual edges readable. Coverage fills some thin separators, and the palette makes petals feel amber at the expense of the desired pink and burgundy. The scene and renderer differences prevent attributing the visual result to coverage voting alone. |

The reduced-size comparison aligns artwork phases and fits each image in the same display box. V1 M8.5 and M8.6 retain their portrait framing, and the reference retains its native aspect ratio and credits. Compared with V1, Velvet has brighter foliage, more visibly distinct flower centers, and a clearly folded wrap and bow. The reference retains stronger bright-crimson accents, greater front-to-back atmosphere, and a more animated sense of scale after the bloom. The enlarged crop shows the directional strokes and individual glyphs, while the reduced images show which edges survive viewing-size reduction. [Three treatments](../../captures/v2/r1/treatment-comparison.jpg) · [Phase sheet](../../captures/v2/r1/treatment-phases.jpg) · [V1 and reference comparison](../../captures/v2/r1/v1-reference-v2.jpg) · [Landscape](../../captures/v2/r1/velvet-landscape.png) · [Petal and glyph crop](../../captures/v2/r1/velvet-petal-glyph-detail.png) · [Native portrait at 12.42 s](../../captures/v2/r1/velvet-12.42.png)

Earlier renders showed buds detached from their stems and many accents disappearing behind the bouquet. Stem reveal now follows each bud's timing, the bow arrives with the wrap, and the brightest flares are staged just outside the petal mass. The decoded phase sheet shows the stems, first buds, opening, bow arrival, and the gold phrase entering. The consecutive sequence shows an unobstructed flare reach its peak around 10.62 s. At around 16.7 s and at the end, detached petals move down clear of the text. The mature orbit is gentle, and the sparse atmosphere and limited variation between flare shapes remain visible gaps against the reference. [Decoded full-portrait frames](../../captures/v2/r1/velvet-decoded.jpg) · [Consecutive decoded flare frames](../../captures/v2/r1/velvet-consecutive-flare.jpg) · [Three-treatment motion](../../captures/v2/r1/treatments-motion.mp4) · [Decoded motion sheet](../../captures/v2/r1/treatment-motion-decoded.jpg)

## Implementation

- Twenty-three independently shaped petals per head use five whorl bands. Tapered roots, cupped transverse profiles, asymmetric widths, and rolled shoulders produce the center, middle folds, and guard petals. Cached sampled poses interpolate as each petal unfolds. Stems, serrated leaves, folded paper, bow loops and tails, and falling petals are evaluated by absolute time. [Botanical geometry](../../experiments/v2/botany.py#L57)
- Perspective projection keeps visible depth and petal identity. Neighborhood differences derive thin directional strokes at silhouettes and selected near-part boundaries. Material-specific display-space shading paints burgundy recesses, crimson body, and pink lips. Seeded selection among comparable glyphs varies texture independently of the contour direction. Gilded also considers the support from four subcells when picking a cell owner. [Rasterization and visibility](../../experiments/v2/rose.py#L105)
- The portrait uses 154 × 174 cells at 7 × 11 px, with a 12 px Consolas Bold glyph atlas on Windows. The gold wording uses a separate Georgia Bold stencil expressed in ASCII cells. The renderer looks up and tints the glyph atlas in a batch, then adds two scales of localized bloom below the sharp glyph pass. The brighter sparkle arms use printable ASCII characters. Star flares have finite envelopes. Moonlight's short trails are computed directly from the timestamp and require no frame history. DejaVu Bold faces are the fallback where available. [Atlas and title](../../experiments/v2/rose.py#L80) · [Effects and compositing](../../experiments/v2/rose.py#L208)

The prototype uses Path B. All R1 geometry, scene logic, and raster code are original and independent of V1 runtime modules. V1 and reference media are used as comparison evidence. The source and authorization record is in the implementation strategy. There is no shared V2 renderer contract yet. [Implementation strategy and provenance](implementation-strategy.md)

## Measurements and verification

Headless Windows timings use 45 frames per treatment over three passes with warmups, at 1080 × 1920. Raster time includes the cell effect and title pass. Counts and times vary with the animation phase. Working set is for the Python process, and peak includes earlier treatments in the same run. These results do not measure display cadence. [Raw timing and counts](../../captures/v2/r1/performance.json)

| Treatment | Geometry ms p50 / p95 | Raster ms p50 / p95 | Glyph ms p50 / p95 | Composite ms p50 / p95 | Total ms p50 / p95 | Median points / cells | Working set MiB current / peak |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| Velvet | 8.79 / 39.93 | 21.67 / 25.22 | 47.32 / 60.43 | 67.68 / 88.65 | 144.52 / 198.77 | 196,282 / 10,917 | 63.62 / 147.61 |
| Moonlight | 10.05 / 20.13 | 24.55 / 39.73 | 57.90 / 82.36 | 87.25 / 131.99 | 181.36 / 250.13 | 196,297 / 10,940 | 68.69 / 156.82 |
| Gilded | 7.54 / 26.57 | 31.44 / 63.77 | 54.81 / 119.18 | 84.23 / 216.22 | 181.36 / 421.52 | 152,218 / 11,083 | 82.19 / 168.05 |

Velvet rendered and encoded in 96.60 seconds on the export run. FFmpeg fully decoded all 480 H.264 frames at 1080 × 1920 and 24 FPS for 20.00 seconds. The comparison video fully decoded its 96 frames and contains four one-second excerpts across all three treatments. Five V2 tests passed, covering petal surface normals and opening, deterministic seeking and detached petals, depth ties and coverage, printable glyphs and valid frame data, and landscape output. All 104 V1 tests passed. Windowed presentation cadence remains unmeasured. [Full export metadata](../../captures/v2/r1/export.json) · [Motion metadata](../../captures/v2/r1/motion.json) · [V2 tests](../../experiments/v2/tests/test_rose.py)

Run from the repository root with Python 3.11+, NumPy, Pillow, and FFmpeg with libx264 on the path. Pygame is optional for window preview. The export command also performs a full decode.

```powershell
python -m experiments.v2.rose --treatment velvet --export captures/v2/r1/rose-velvet-portrait.mp4
python -m experiments.v2.review r0
python -m experiments.v2.review stills
python -m experiments.v2.review motion
python -m experiments.v2.review decoded
python -m experiments.v2.review performance
python -m unittest discover -s experiments/v2/tests -v
python -m unittest discover -s tests -q
```
