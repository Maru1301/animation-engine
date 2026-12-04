# Terminal Animation Engine

Play colored terminal animations in Windows Terminal from PowerShell. The engine requires Python 3.11 or later. The procedural point-rendering demos also require NumPy.

Start with the [project handoff](HANDOFF.md) for setup, headless verification, and milestone status from a fresh checkout.

## Install and run

1. Install Python 3.11 or newer and open a PowerShell tab in Windows Terminal. If `python` resolves to the Microsoft Store shortcut, install the [Python install manager](https://docs.python.org/3/using/windows.html#installation) and run `py install 3.14`. Then use `py -3.14` in the commands below.
2. Change to the project directory and check your Python version.

   ```powershell
   Set-Location "$HOME\terminal-animation-engine"
   python --version
   ```

3. Run the package directly from the project directory.

   ```powershell
   python -m terminal_animation
   python -m terminal_animation cube --fps 60 --color truecolor
   python -m terminal_animation fire --fps 30 --color 256
   python main.py --animation christmas --fps 30
   python -m terminal_animation --help
   ```

If your installation exposes the Windows Python launcher, you can use `py -3.11 -m terminal_animation` with Python 3.11 installed. Use the same Python interpreter for the test command.

| Animation | CLI argument |
| --- | --- |
| Matrix digital rain | `matrix` (default) |
| Rotating 3D cube | `cube` |
| Rotating ASCII donut | `donut` |
| Rotating parametric point-cloud torus (NumPy) | `torus-3d` |
| Progressive tree growth (NumPy) | `m3-growth` |
| Opening flower petals (NumPy) | `m3-bloom` |
| Fire particle simulation | `fire` |
| Starfield simulation | `starfield` |
| Christmas tree with twinkling lights and accumulating snow | `christmas` |
| Cinematic 3D Christmas scene | `christmas-v2` |
| High-definition 3D ASCII Christmas scene | `christmas-v3` |
| Sculpted pine and foreground greeting preview | `christmas-v4` |
| Progressively growing Christmas tree on the shared point renderer (NumPy) | `christmas-m4` |
| Refined procedural Christmas pine and orbital greeting (NumPy) | `christmas-m8` |
| Blooming rose bouquet with animated lettering (NumPy) | `rose-bouquet` |
| Refined bouquet with independently unfolding petals (NumPy) | `rose-bouquet-m8` |

The Christmas scenes and NumPy demos default to 30 FPS. The other animations default to 45 FPS. Use `--fps` with an integer from 30 through 60. Color detection uses true color when Windows Terminal or `COLORTERM` advertises support and otherwise uses ANSI 256-color. Set `--color 256` or `--color truecolor` to override detection.

Add `--color truecolor` to the Christmas command to force 24-bit lighting and greeting colors. The full greeting fits in terminals at least 11 columns wide.

Resize the terminal while the animation runs. Press **Ctrl+C** to stop and return to your PowerShell prompt. The renderer uses the alternate screen, restores the original console mode on Windows, and shows the cursor on exit.

## Cinematic Christmas scene

```powershell
python main.py --animation christmas-v2 --fps 30
python main.py --animation christmas-v2 --capture christmas-front.png --time 0 --columns 144 --rows 44
python main.py --animation christmas-v2 --capture christmas-side.png --time 3.9
python main.py --animation christmas-v2 --capture christmas-back.png --time 9
```

The animation draws inside the terminal using 24-bit upper half-block cells.
Use a window around 120 columns by 36 rows or larger for the smallest glyph
details. Press **Ctrl+C** to exit. Captures use fixed scene seeds and the same
software color and depth framebuffer as the animation. The capture command
writes a PNG without opening a terminal session or another application.

## High-definition ASCII Christmas scene

```powershell
python main.py --animation christmas-v3 --quality ultra --fps 30
python main.py --animation christmas-v3 --quality ultra --capture christmas-front.ans --time 0 --columns 240 --rows 80
python main.py --animation christmas-v3 --capture christmas-rear.txt --time 9 --columns 320 --rows 100
```

V3 uses visible ASCII glyphs with true-color foreground ink on a nearly
black background. V2 remains available for comparing half-block graphics.
For a 240 × 80 or larger viewport, install the optional NumPy accelerator
with `python -m pip install numpy`. The standard-library renderer also
works and reduces live sampling detail as needed.

| Preset | Color/depth samples per terminal cell |
| --- | --- |
| `low` | 1 × 1 |
| `medium` | 1 × 2 |
| `high` | 2 × 4 |
| `ultra` | 3 × 6 |

The scene uses the current terminal size at every preset. It reduces
sampling after sustained slow frames. Use `--no-adaptive-quality` to keep a
fixed preset, or `--ramp " .,:;irsXA253hMHGS#9B&@"` to customize ink
density. The default greeting and tree speeds are 20 and 6.4 degrees per
second. Use `--greeting-speed`, `--tree-speed`, `--greeting-direction`,
and `--tree-direction` to adjust them independently. Direction `left`
means that foreground geometry moves to screen left.

Use Cascadia Mono or Consolas in Windows Terminal. Start at 11–12 pt for
an approximately 144 × 44 viewport. For more cells on a larger display,
maximize the window and try 8–10 pt, using Ctrl+mouse wheel to adjust for
your display scaling and readability. Capture files ending in `.ans`
retain ANSI color and cursor placement. Files ending in `.txt` contain the
same glyphs as plain text. Capture timing and quality are fixed by the
command-line arguments.

## Christmas V4 composition preview

```powershell
python main.py --animation christmas-v4 --quality high --fps 30
python main.py --animation christmas-v4 --capture christmas-v4-front.ans --time 0 --columns 144 --rows 44
python main.py --animation christmas-v4 --capture christmas-v4-rear.ans --time 9 --columns 240 --rows 80
```

V4 uses the V3 rotation, quality, and capture options. Compare the
[composition captures](captures/christmas-v4/) with the same camera and
quality settings. The preview focuses on canopy shape and greeting spacing.

## Christmas on the shared point renderer

```powershell
python main.py --animation christmas-m4 --fps 30
python main.py --animation christmas-m4 --capture front.ans --time 4.8 --columns 144 --rows 44
python main.py --animation christmas-m4 --capture rear.ans --time 13.8 --columns 144 --rows 44
```

`christmas-m4` requires NumPy. The pine grows over the first 4.8 seconds.
Its overlapping boughs have shaded undersides and irregular tips. The greeting
enters after 3.25 seconds so the early growth is easy to see.
Snow, sparkles, lights, and the orbiting greeting continue after it matures.
Tree and greeting speeds and directions are independently configurable via
`--tree-speed`, `--greeting-speed`, `--tree-direction`, and
`--greeting-direction`. The scene uses the same camera, depth, material,
and ASCII character selection as the torus and M3 demos.

Compare the [growth](captures/christmas-m4/growth.png),
[foreground orbit](captures/christmas-m4/hero.png), and
[rear occlusion](captures/christmas-m4/rear.png) at 144 by 44 cells.
Additional views were captured at [80 by 28](captures/christmas-m4/narrow.png)
and [240 by 80](captures/christmas-m4/hd.png). Use `--quality low` for a
lighter workload. Live playback can lower sampling quality. Use
`--no-adaptive-quality` to hold a fixed preset. Run `christmas-v4` for the
previous composition and renderer.

## Rose bouquet

```powershell
python main.py --animation rose-bouquet
python main.py --animation rose-bouquet --quality low --fps 30
python main.py --animation rose-bouquet --quality high --capture bouquet.ans --time 6.25 --columns 144 --rows 44
```

`rose-bouquet` requires NumPy and defaults to medium quality and a
30 FPS target. Its five parametric roses open on separate tracks over
the first 5.5 seconds. The bouquet continues to sway as loose petals
tumble, background sparkles twinkle, and the extruded **FOR YOU**
greeting tilts below the wrapping and ribbon. Press **Ctrl+C** to exit.

Compare the [buds](captures/rose-bouquet/bud.png),
[opening petals](captures/rose-bouquet/opening.png), and
[full bloom](captures/rose-bouquet/hero.png) at 144 by 44 cells.
The [narrow frame](captures/rose-bouquet/narrow.png) uses medium quality
at 80 by 28. The [large frame](captures/rose-bouquet/hd.png) uses ultra
at 240 by 80.

## Refined Christmas scene

`christmas-m8` uses a seeded emerald tree of primary boughs and secondary shoots,
a lower orbit for extruded gold lettering, and brief golden sparkle bursts.
Use `christmas-m4` for the original composition.

```powershell
python main.py --animation christmas-m8 --fps 30
python main.py --animation christmas-m8 --capture merry.ans --columns 144 --rows 44 --time 6.3
python main.py --animation christmas-m8 --export merry.mp4 --width 1080 --height 1920 --font-size 12 --frames 600 --fps 24
```

The scene uses NumPy. Graphical export uses Pillow, and MP4 requires
FFmpeg with libx264. Start at 144 × 44 cells or larger for the greeting.
Use `--quality medium` for lower render cost. Captures and exports pin the
selected preset.

[Integration report](docs/m8.5-integration.md) ·
[Portrait still](captures/m8.5-integration/christmas-portrait.png) ·
[25-second portrait animation](captures/m8.5-integration/christmas-portrait.mp4)

## Refined rose bouquet

`rose-bouquet-m8` grows five seeded Hybrid Tea roses with individually unfolding petals,
a folded paper wrap, a ribbon bow, and extruded **FOR YOU** lettering.
Use `rose-bouquet` to compare the original composition.

```powershell
python main.py --animation rose-bouquet-m8 --fps 30
python main.py --animation rose-bouquet-m8 --capture roses.ans --columns 144 --rows 44 --time 7.65
python main.py --animation rose-bouquet-m8 --export roses.mp4 --width 1080 --height 1920 --font-size 12 --quality high --frames 432 --fps 24
```

The default preset is medium. The full-size portraits use high quality.
NumPy powers geometry and Pillow draws glyphs for export. MP4 also needs
FFmpeg with libx264.

[Integration report](docs/m8.5-integration.md) · [Portrait preview](captures/m8.5-integration/rose-portrait.png) · [18-second portrait animation](captures/m8.5-integration/rose-portrait.mp4)

## Graphical playback and offline export

Install the optional packages for graphical output. Pillow draws the glyphs
for both the window and exports. The live window also uses pygame-ce.
Install NumPy to run the procedural point scenes.

```powershell
python -m pip install numpy Pillow pygame-ce
python main.py --animation rose-bouquet --window --width 1280 --height 720 --font-size 16
```

Drag the window edge to resize. Press **Esc** or close the window to exit.
Use `--font PATH` to choose a monospace TrueType font. The default is
Consolas on Windows and DejaVu Sans Mono elsewhere. `--glow 0.18`
adds a soft halo to the glyphs. Repeat `--overlay "Text"` for text drawn
at the upper left independently of the scene.

```powershell
python main.py --animation christmas-m4 --export still.png --time 4.8 --width 1440 --height 810
python main.py --animation rose-bouquet --export bouquet-frames --frames 48 --fps 24
python main.py --animation rose-bouquet --export rose.mp4 --width 1080 --height 1920 --font-size 15 --time 3.6 --frames 48 --fps 24 --glow 0.18
```

Export samples the scene at `time + frame_index / fps`. An extensionless
path produces a directory of numbered PNGs. Use a fresh output path each
time. MP4 requires FFmpeg with `libx264` and even pixel dimensions.
Put FFmpeg on `PATH` or pass `--ffmpeg PATH`. The existing `--capture`
option exports the ANSI and text formats.

Pixel export supports `torus-3d`, `m3-growth`, `m3-bloom`,
`christmas-v3`, `christmas-v4`, `christmas-m4`, `christmas-m8`, `rose-bouquet`, and `rose-bouquet-m8`.
Inspect the [landscape Christmas PNG](captures/m6/christmas-landscape.png),
[portrait rose PNG](captures/m6/rose-portrait.png), and
[portrait MP4](captures/m6/rose-portrait.mp4).

## Extend the engine

Implement `Animation.draw(frame, elapsed)` in `terminal_animation/animations/`. Advance state using the elapsed seconds and draw into the cleared `Framebuffer` with `frame.put(x, y, glyph, color)`. Cells use zero-based coordinates and one printable ASCII character. Colors are an ANSI palette index from 0 through 255, an RGB tuple, or `None` for the terminal foreground. Register the class in `ANIMATIONS` in that package to expose it in the CLI.

The engine handles the render loop and resizing. The renderer handles ANSI output and the terminal session, while `timing.py` handles frame pacing and `colors.py` handles palette conversion.

## Procedural point rendering

The optional NumPy point-rendering API accepts a `PointCloud` with world-space
positions, normals, linear RGB colors, and material IDs. Create a
`PointRenderer` with material glyph ramps and `PointLighting`, then call
`render(cloud, camera, frame, seconds=t)` with a `Camera3D` sized to your
existing character framebuffer. Use `pixel_aspect=2` for cells that are twice
as tall as they are wide. Optional reveal times and a world-space
`tangent` attribute control visibility and directional glyphs.

Install NumPy to run the point renderer. The existing animations also run
with their standard-library paths. The [point-cloud fixture](captures/m1-point-cloud.png)
shows depth overlap between two independently shaded materials.

## Parametric geometry and rotating torus

```powershell
python main.py --animation torus-3d --fps 30
python main.py --animation torus-3d --capture torus.ans --time 3.5 --columns 80 --rows 24
```

The NumPy scene caches its point cloud and rotates it at render time.
[Front angle](captures/m2-torus-front.png) and [second angle](captures/m2-torus-angle.png)
were rendered at the same 80×24 size as the legacy reference.

Use `graphics3d.geometry` to sample a custom curve or surface or to create a
sphere, cylinder, cone, torus, or disk. A surface callback receives arrays
`u` and `v` and returns positions with shape `u.shape + (3,)`. Set
`periodic=(True, False)` for a closed first parameter. Open parameters
include their endpoints. Provide analytic normals at poles and other
singularities. A curve callback receives a one-dimensional parameter array
and supplies a tangent attribute for directional ink.

Combine sampled geometry with `merge_point_clouds` using material IDs from
the same material table. Use `graphics3d.extrude.extrude_strokes` to turn
supplied XY polylines into sampled front, back, and side surfaces. Render
the result with the same `PointRenderer` used by the torus.

## Timeline and deformation

Use a timeline to sample named scalar or tuple values at any timestamp.
A keyframe's easing applies to the interval starting at that keyframe.
Clips can run in sequence or in parallel. Completed channels hold their
values, and parallel clips must have independent channels. A looping
timeline wraps to the start at the cycle boundary. Markers query the
current cycle, and a looping marker must occur before the cycle ends.

```python
from terminal_animation.timeline import Keyframe, Timeline, TimelinePlayer, Track, clip, sequence, smoothstep

growth = Track([Keyframe(0, 0.25, smoothstep), Keyframe(2, 1)])
timeline = Timeline(sequence(clip(2, growth=growth), clip(1)), loop=True)
player = TimelinePlayer(timeline)

# Live input from Animation.draw(frame, elapsed)
channels = player.advance(elapsed)
# Deterministic capture at a specific time
channels = timeline.sample(seconds)
```

Use `graphics3d.deform.PointWorkspace` to evaluate cached NumPy geometry.
A workspace holds an immutable source cloud and reuses its working position,
normal, and tangent arrays. Use `Transform.from_pose` for translation,
rotation, and scale about a pivot, `parent @ child` to compose poses, and
`orbit_y` to position a pose around the vertical axis.

An optional warp callback accepts source positions and absolute seconds. It
returns the deformed positions and a Jacobian with rows for output axes
and columns for input axes. Supply one 3x3 matrix or one per point.
The workspace applies the warp before the pose and updates normals and
tangents from the derivatives. Pass `timeline.local_time(seconds)` to
`PointRenderer.render` to restart point reveal when a repeating cycle wraps.

Run either M3 demo from PowerShell. Each repeats on a four-second cycle.
Press **Ctrl+C** to exit.

```powershell
python -m pip install numpy
python main.py --animation m3-growth --fps 30
python main.py --animation m3-bloom --fps 30
python main.py --animation m3-bloom --capture bloom.ans --time 3.5 --columns 48 --rows 28
```

Use `assemble_point_groups` when several objects share one depth buffer.
It returns the workspace and named slices that can each receive their
own pose or deformation. The M3 bloom and rose bouquet share the
`radial_bend` warp for scaling and curling surfaces about their Y axis.

The [growth](captures/m3-growth.png) and [bloom](captures/m3-bloom.png)
demos use the same timeline and point renderer. The strips show 0.75,
1.85, and 3.50 seconds at 48 by 28 cells.

## Measure performance

Run the benchmark from the project folder with NumPy installed. Glyph
mode also needs Pillow.

```powershell
python -m benchmarks.benchmark christmas-m4 --quality high --width 240 --height 80
python -m benchmarks.benchmark rose-bouquet --quality medium --start 1.8 --width 144 --height 44
python -m benchmarks.benchmark rose-bouquet --backend glyph --width 1080 --height 1920 --glow 0.18 --start 5.3
```

For ANSI, width and height are character cells. For glyph output they
are pixels. The benchmark advances the scene in fixed 1/30-second
increments after warmup. It reports median and 95th-percentile times for
geometry updates, the point renderer, and presentation. ANSI presentation
includes encoding into a memory sink. Glyph presentation includes Pillow
drawing and RGB conversion. Reported FPS is uncapped and excludes terminal
or window display throughput.

The Windows comparison alternated 24 frames per version in a single
process after six warmup frames per version. Values are median wall-clock
milliseconds. The runner was under variable load.

| Workload | Geometry, M6 → M7 | Point renderer, M6 → M7 | Presentation, M6 → M7 | Total, M6 → M7 |
| --- | ---: | ---: | ---: | ---: |
| Christmas high, 240 by 80 ANSI cells | 76 → 54 | 461 → 383 | 59 → 81 | 672 → 569 |
| Roses medium, 1080 by 1920 glyphs with glow | 17 → 15 | 35 → 22 | 579 → 472 | 664 → 514 |

The full-frame medians are measured independently of the per-stage
medians. Both workloads remained above the 33.3 ms frame budget in this
run.

For live playback, use a smaller grid or a lower supported quality preset
if frames miss the 30 FPS budget. For a tall graphical preview, glow is
optional and defaults to zero. Enable it on exports when you want a halo.

M7 reproduced the [landscape Christmas PNG](captures/m6/christmas-landscape.png)
and [portrait rose PNG](captures/m6/rose-portrait.png) byte for byte.
ANSI output also matched the M6 reference at 80 by 28, 144 by 44, and
240 by 80 cells for the sampled torus, M3 bloom, Christmas, and rose frames.

## M8 visual quality

M8.6 gives `christmas-m8` brighter emerald foliage and golden flares and
`rose-bouquet-m8` deeper crimson, brighter pink lips, and pink and gold glitter.
Both use the Radiant and Luminous color treatment with Magical effects.
The five-flower Classic Hybrid Tea bouquet and Christmas geometry come from
M8.5. Final artistic approval is pending.

Start terminal playback at medium quality on a 144 × 44 grid with a 30 FPS
target. For the 1080 × 1920 review exports, use `--quality high
--font-size 12 --fps 24` with `--font "$env:WINDIR\Fonts\consolab.ttf"` on
Windows. Graphical glow stays at its default of zero in the review exports.

- [M8.6 color and visual effects review](docs/m8.6-color-and-effects.md)
- [M8.6 Christmas portrait](captures/m8.6/christmas-portrait.mp4) and [M8.6 Rose portrait](captures/m8.6/rose-portrait.mp4)
- [M8.5 production integration](docs/m8.5-integration.md)
- [M8.5 color and geometry studies](docs/m8.5-artistic-direction.md)
- [M8.4 final polish and verification](docs/m8.4-final-polish.md)
- [Integrated Christmas portrait](captures/m8.5-integration/christmas-portrait.mp4) and [integrated Rose portrait](captures/m8.5-integration/rose-portrait.mp4)
- [M8 visual audit and baseline captures](docs/m8-visual-audit.md)
- [M8 roadmap and experiment priorities](docs/m8-roadmap.md)
- [Visual design guidelines](docs/m8-visual-guidelines.md)

## Run tests

```powershell
python -m unittest discover -s tests -v
```

The tests cover framebuffer operations, projection and line rasterization, ANSI output, frame pacing, and resizing and cleanup. For an interactive check, launch an animation, resize the window, and press **Ctrl+C**. The previous screen content and PowerShell prompt should be visible again.
