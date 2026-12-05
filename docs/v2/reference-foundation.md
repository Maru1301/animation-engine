# V2-R1.1 reference foundation

Path C makes the nine original artworks the visual contract for future extraction. The byte-preserved import lives in [reference_foundation/upstream](../../reference_foundation/upstream/). The launcher uses each artwork's own renderer, clock rules, window sizing, defaults, and credits. Its additions are a shared command line, configurable screenshot destination, native-size offscreen drawing, and video export. [Provenance](reference-provenance.md) · [Visual evidence](reference-visual-baselines.md) · [Regression method](visual-regression-strategy.md)

`engine-v2-reference` branches from `c26e911`. That commit preserves the R0 research and the three standalone R1 Rose prototypes. The V1 archive remains tagged at `a28fc6f`. R1.1 ends with original rendering behavior and a comparison workflow for later changes. [Prior Rose prototype](r1-rose-prototype.md) · [Component inventory](shared-component-inventory.md) · [Proposed extraction order](extraction-roadmap.md)

## Run an artwork

From the repository root, use Python 3.11 or newer with the pinned dependencies. FFmpeg on PATH with libx264 is needed for video and regression runs. The Windows comparison environment used the installed Consolas and Times New Roman fonts. [Locked dependencies](../../reference_foundation/requirements.txt)

```powershell
python -m pip install -r reference_foundation/requirements.txt
python -m reference_foundation.launcher ROSE-BOUQUET window --output-dir output/rose
python -m reference_foundation.launcher ROSE-BOUQUET screenshot --time 13.6 --output-dir output/rose
python -m reference_foundation.launcher ROSE-BOUQUET export --output-dir output/rose
python -m reference_foundation.launcher ROSE-BOUQUET window --dev
```

Use any of these names with any action. The second column also gives the entry point for running an unmodified script directly with Python.

| Name | Original entry point under `reference_foundation/upstream/` |
| --- | --- |
| BETTA-FISH | `BETTA-FISH/betta_fish.py` |
| CAPYBARA | `CAPYBARA/capybara.py` |
| DUO-OWL | `DUO-OWL/duo_owl.py` |
| EIFFEL-TOWER | `EIFFEL-TOWER/eiffel_tower.py` |
| HEART | `HEART/heart.py` |
| POOLROOMS | `POOLROOMS/poolrooms.py` |
| ROSE-BOUQUET | `ROSE-BOUQUET/rose_bouquet.py` |
| SNOW-GLOBE | `SNOW-GLOBE/snow_globe.py` |
| UNIVERSE | `UNIVERSE/universe.py` |

In the launcher window, Space pauses, R restarts, S saves the current native-size surface, and Esc exits. Betta also uses C for its original color toggle. Use `--output-dir` to place captures outside the repository during local review. The screenshot action evaluates from time zero at 30 FPS to preserve accumulated trails and adds the exact requested timestamp when it falls between ticks. Export defaults to one cycle for the seven looping pieces and to review lengths of 20 s for Eiffel Tower and 24 s for Snow Globe. Use `--seconds` to specify another export length or `--ffmpeg` for an explicit executable. H.264 output can add one pixel of padding on odd dimensions. [Launcher](../../reference_foundation/launcher.py)

The launcher defaults to production candidate output for playback, screenshots, and MP4 export. The status readouts, key hints, clock, and author handle are hidden in this mode. Authored titles and Heart's equation remain visible. Add `--dev` to show the original development overlays, or `--oracle` to run the untouched reference with its original HUD. `--candidate` remains an explicit alias for selecting the candidate. [Full production Rose clip](../../captures/v2/r2.3a/rose-bouquet/production.mp4) · [Author permission](reference-provenance.md)

R2.1 moves the file writers into the artwork-independent `ascii_engine.output` package. Timestamped CLI screenshots still replace the same destination when repeated. Window captures use unique names, and MP4 export replaces the old file only after successful full decoding and stream verification. Odd dimensions are padded at the right or bottom. [R2.1 output infrastructure](r2.1-output-infrastructure.md)

## Reproduce and test

```powershell
git clone https://github.com/dwcminh/ascii-art.git ../ascii-art-r11
git -C ../ascii-art-r11 checkout --detach be7ed4f59ac7ddd52b300139ce182c2d853de380
python -m reference_foundation.regression ../ascii-art-r11 --output-dir output/reference-foundation
python -m unittest discover -s ascii_engine/tests -v
python -m unittest discover -s reference_foundation/tests -v
python -m unittest discover -s experiments/v2/tests -v
python -m unittest discover -s tests -q
```

Use `--artwork ROSE-BOUQUET` with the regression command to verify a single piece. Regression uses the original development overlays on all three paths to match the archive. It defaults to the R2.2 archive and writes to `captures/v2/r2.3a`. Use a separate `--output-dir` to keep reruns apart from review evidence. The physical display, refresh cadence, and cross-platform font equivalence require separate verification. The committed evidence uses the SDL dummy display with the native surface dimensions. [Regression strategy](visual-regression-strategy.md) · [R2.3-A compositing extraction](r2.3a-compositing-and-glow.md)

Verification passed all 104 V1 tests, five standalone V2 tests, and six foundation tests. The foundation suite includes startup pixel parity and screenshot capture for all nine artwork windows using a fixed clock. The separate phased regression completed all nine native pipelines and decoded every evidence clip. [Regression and timing results](reference-visual-baselines.md#regression-and-performance-results)
