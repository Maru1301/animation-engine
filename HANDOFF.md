# Project handoff

This file is the starting point for a fresh agent or developer. From a checkout, read [AGENTS.md](AGENTS.md) for contributor conventions and [README.md](README.md) for CLI options. Check the actual branch and working tree before making changes.

```powershell
git status --short --branch
git log -5 --oneline
```

## Set up on Windows

Run from the repository root in PowerShell. Install Python 3.11 or newer with pip. If `python` opens the Microsoft Store or resolves to the wrong version, use `py -3.14 -m venv .venv` with Python 3.14 installed, or invoke an installed `python.exe` by its full path. The project uses the interpreter inside `.venv` directly, so activation and shell profile setup are optional.

```powershell
python --version
python -m venv .venv
$projectPython = '.\.venv\Scripts\python.exe'
& $projectPython --version
& $projectPython -m pip install numpy Pillow pygame-ce
```

NumPy enables the procedural 3D scenes. Pillow enables graphical image and video exports. pygame-ce is needed for window playback. For MP4, install FFmpeg with `libx264` and put it on `PATH` or pass `--ffmpeg` with the executable path.

## Verify in a fresh shell

Use these bounded commands even when the agent has no interactive terminal. Each capture uses a fixed viewport, quality, and scene time. A successful run produces three nonempty files in the printed directory plus the test summary.

```powershell
$projectPython = '.\.venv\Scripts\python.exe'
$smokeDir = Join-Path ([System.IO.Path]::GetTempPath()) "animation-smoke-$([guid]::NewGuid().ToString('N'))"
New-Item -ItemType Directory -Path $smokeDir | Out-Null
& $projectPython -m unittest discover -s tests -v
& $projectPython main.py --animation christmas-m8 --quality medium --capture (Join-Path $smokeDir 'christmas.ans') --time 6.3 --columns 144 --rows 44
& $projectPython main.py --animation rose-bouquet-m8 --quality medium --capture (Join-Path $smokeDir 'rose.ans') --time 7.65 --columns 144 --rows 44
& $projectPython main.py --animation rose-bouquet-m8 --quality medium --export (Join-Path $smokeDir 'rose.png') --time 7.65 --width 1080 --height 1920 --font-size 15
Get-ChildItem -LiteralPath $smokeDir | Select-Object FullName, Length
```

Check the exit code of each Python command. Inspect the PNG for visual checks. For live playback, run `& .\.venv\Scripts\python.exe main.py --animation rose-bouquet-m8 --fps 30` in Windows Terminal and exit with Ctrl+C. Verify resizing, terminal restoration, and live cadence there when presentation changes.

## Resume the work

- [M8 roadmap](docs/m8-roadmap.md) records approved decisions, open work, and review gates. The [M8.6 color and effects review package](docs/m8.6-color-and-effects.md) includes the full final portrait exports and is ready for hands-on Windows Terminal checks and final artistic review. Begin the next milestone after approval.
- [Christmas M8.2](docs/m8.2-christmas-refinement.md) and [Rose M8.3](docs/m8.3-rose-refinement.md) describe the refined scenes and link to their verification evidence. Compare against `christmas-m4` and `rose-bouquet`, respectively.
- Keep the M8.0 baseline and M8.1 experiments available. See the roadmap before changing the shared renderer or production defaults.
- For work that needs another handoff, record the verified commit, commands and results, artifact paths, and remaining review items in the relevant milestone document. Keep durable paths relative to the checkout.
