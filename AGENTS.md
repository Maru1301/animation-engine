# Repository Guidelines

## Project Handoff

On a fresh checkout or when resuming work, read [HANDOFF.md](HANDOFF.md) for setup, headless verification, and current milestone status. Use the linked roadmap and milestone reports to recover project context.

## Project Structure

- `main.py` and `terminal_animation/__main__.py` provide the CLI. Implement scenes in `terminal_animation/animations/` and register them in its `ANIMATIONS` mapping.
- `terminal_animation/graphics3d/` contains shared geometry, projection, lighting, and rendering. Keep scene-specific geometry, materials, and timelines with the scene. Reuse the terminal, graphical, and export backends.
- `tests/` holds regression tests. `benchmarks/` measures render stages, `tools/` reproduces visual comparisons, `docs/` records design decisions, and `captures/` stores reference artwork and validation evidence.

## Development Commands

Use Python 3.11 or later and run from the repository root. Install NumPy for point-cloud scenes, Pillow for graphical previews and exports, and pygame-ce for window playback. MP4 export requires FFmpeg with libx264.

```powershell
python -m pip install numpy Pillow pygame-ce
python -m terminal_animation rose-bouquet-m8 --fps 30
python main.py --animation christmas-m8 --capture merry.ans --time 6.3 --columns 144 --rows 44
python -m unittest discover -s tests -v
python -m benchmarks.benchmark rose-bouquet --quality medium --width 144 --height 44
```

These commands install optional dependencies, play a scene, capture a deterministic ANSI frame, run the test suite, and measure headless frame timing.

## Coding and Testing

Use four-space indentation, `snake_case` for functions and modules, and `PascalCase` for classes. Cache reusable procedural geometry. Keep absolute-time rendering deterministic so a frame can be reproduced independently of playback history.

Use `unittest` and name files `test_<feature>.py` and methods `test_<behavior>`. Add focused regression coverage for behavior changes. For visual changes, inspect matching before-and-after frames and short sequences using the same seed, grid, and timestamp. Preserve historical captures and document deliberate framing changes. Check resize and Ctrl+C cleanup in Windows Terminal when touching live presentation.

## Commits and Pull Requests

For agent work that changes this repository, commit the completed changes and push to the branch's configured upstream after verification, unless the user directs otherwise. Keep unrelated changes out of the commit and report any push failure.

Use concise imperative commit subjects such as `Add the layered procedural Rose M8 bouquet`. In pull requests, explain the change and its motivation, list validation commands and results, link relevant issues when available, and include captures or timing comparisons for visual or performance changes.
