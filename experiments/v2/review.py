"""Reproduce the R0 baseline index and R1 visual and measurement package."""

import argparse
import ctypes
from ctypes import wintypes
import json
from pathlib import Path
import subprocess
import sys

import numpy as np
from PIL import Image, ImageDraw, ImageOps

from .rose import DURATION, LANDSCAPE, TREATMENTS, Rose, decode


R0, R1 = Path("captures/v2/r0"), Path("captures/v2/r1")
REFERENCE = Path("captures/reference-analysis")
PHASES = ((2.90, "First buds"), (5.85, "Opening"), (10.68, "Title and flare"),
          (12.42, "Mature bouquet"), (16.43, "Falling petals"))
PIECES = ("betta-fish", "capybara", "duo-owl", "eiffel-tower", "heart",
          "poolrooms", "rose-bouquet", "snow-globe", "universe")


def sheet(cells, size, columns, path):
    w, h = size
    pitch_x, pitch_y = w+5, h+29
    rows = (len(cells)+columns-1)//columns
    panel = Image.new("RGB", (columns*pitch_x, rows*pitch_y), (14,13,18))
    draw = ImageDraw.Draw(panel)
    for i, (label, image) in enumerate(cells):
        x, y = i%columns*pitch_x, i//columns*pitch_y
        draw.text((x+7, y+6), label, fill=(234,218,226))
        fitted = ImageOps.contain(image, size, Image.Resampling.LANCZOS)
        panel.paste(fitted, (x+(w-fitted.width)//2, y+24+(h-fitted.height)//2))
    panel.save(path)


def open_image(path):
    with Image.open(path) as image:
        return image.convert("RGB")


def r0():
    samples, records = [], {}
    for piece in PIECES:
        index = 4 if piece in ("rose-bouquet", "snow-globe", "universe") else 3
        image = REFERENCE / f"{piece}-{index}.png"
        metadata = REFERENCE / f"{piece}-measurements.json"
        data = json.loads(metadata.read_text(encoding="utf-8"))
        samples.append((f"{piece.upper()} | @dwcminh.ascii", open_image(image)))
        records[piece] = dict(still=image.as_posix(), clip=(REFERENCE/f"{piece}-motion.mp4").as_posix(),
                              phases=data["phases"], font=data["font"], native=data["native"],
                              matched=data["matched"], source=data["source"])
    sheet(samples, (310,407), 3, R0 / "reference-gallery.jpg")
    data = {"reference":"be7ed4f59ac7ddd52b300139ce182c2d853de380", "v1_tag":"v1-archive",
            "author":"@dwcminh.ascii", "artworks":records}
    (R0 / "baseline.json").write_text(json.dumps(data, indent=2)+"\n", encoding="utf-8")


def r1_stills():
    treatments, grid = [], []
    selected = []
    for name in TREATMENTS:
        scene = Rose(name)
        phases = []
        for t, phase in PHASES:
            image = scene.image(t)
            image.save(R1 / f"{name}-{t:.2f}.png")
            phases.append((f"{name} | {t:.2f}s | {phase}", image))
        grid.extend(phases)
        mature = phases[3][1]
        treatments.append((name.capitalize(), mature))
        if name == "velvet":
            selected = phases
            Rose(name, LANDSCAPE).image(12.42).save(R1 / "velvet-landscape.png")
            mature.crop((276,225,789,790)).resize((770,848), Image.Resampling.NEAREST).save(
                R1 / "velvet-petal-glyph-detail.png")
    sheet(treatments, (360,640), 3, R1 / "treatment-comparison.jpg")
    sheet(grid, (230,410), 5, R1 / "treatment-phases.jpg")
    inputs = (("First growth and buds", ("032","068",1), selected[0][1]),
              ("Opening", ("084","091",2), selected[1][1]),
              ("Mature and message", ("184","253",4), selected[3][1]))
    comparisons = []
    for label, (m85, m86, ref), current in inputs:
        comparisons.extend((
            (f"{label} | V1 M8.5", open_image(Path(f"captures/m8.5-integration/rose-decoded-{m85}.jpg"))),
            (f"{label} | V1 M8.6", open_image(Path(f"captures/m8.6/rose-decoded-{m86}.jpg"))),
            (f"{label} | @dwcminh.ascii", open_image(REFERENCE / f"rose-bouquet-{ref}.png")),
            (f"{label} | V2 R1 Velvet", current),
        ))
    sheet(comparisons, (310,551), 4, R1 / "v1-reference-v2.jpg")


def decoded_sheet(path, ffmpeg, indices, size, name, cols):
    cells = []
    width, height = size
    for no in indices:
        ff = [ffmpeg,"-hide_banner","-v","error","-xerror","-i",str(path),"-vf",
              f"select=eq(n\\,{no}),scale={width}:{height}","-frames:v","1",
              "-f","rawvideo","-pix_fmt","rgb24","pipe:1"]
        pixels = subprocess.check_output(ff)
        cells.append((f"Frame {no:03d} | {no/24:.2f} s", Image.frombytes("RGB", size, pixels)))
    sheet(cells, size, cols, R1 / name)


def motion(ffmpeg):
    scenes = [(name, Rose(name)) for name in TREATMENTS]
    canvas = Image.new("RGB", (324*len(scenes), 600), (14,13,18))
    for i, (name, _) in enumerate(scenes):
        ImageDraw.Draw(canvas).text((i*324+7,4), name.title(), fill="white")
    path = R1 / "treatments-motion.mp4"
    command = [ffmpeg,"-hide_banner","-loglevel","error","-y","-f","rawvideo","-pix_fmt","rgb24",
               "-s",f"{canvas.width}x{canvas.height}","-r","24","-i","pipe:0",
               "-an","-c:v","libx264","-preset","fast","-crf","18","-pix_fmt","yuv420p",str(path)]
    starts = (2.80, 5.46, 10.21, 15.96)
    with subprocess.Popen(command, stdin=subprocess.PIPE) as process:
        for start in starts:
            for frame in range(24):
                t = start+frame/24
                for i, (_, scene) in enumerate(scenes):
                    image = scene.image(t).resize((324,576), Image.Resampling.LANCZOS)
                    canvas.paste(image, (i*324,24))
                process.stdin.write(canvas.tobytes())
        process.stdin.close()
        if process.wait():
            raise RuntimeError("Treatment comparison encoding failed")
    result = decode(path, ffmpeg)
    assert result["decoded_frames"] == 96
    result.update(fps=24, windows=starts, frames_per_window=24)
    (R1 / "motion.json").write_text(json.dumps(result, indent=2)+"\n", encoding="utf-8")
    decoded_sheet(path, ffmpeg, (11,35,58,83), (canvas.width,canvas.height), "treatment-motion-decoded.jpg", 1)


def windows_memory():
    if sys.platform != "win32":
        return None

    class Memory(ctypes.Structure):
        _fields_ = [("cb", wintypes.DWORD), ("faults", wintypes.DWORD)] + [
            (name, ctypes.c_size_t) for name in ("peak","current","pool_peak","pool","nonpage_peak",
                                                "nonpage","page","page_peak")]

    kernel = ctypes.windll.kernel32
    kernel.GetCurrentProcess.restype = wintypes.HANDLE
    api = ctypes.windll.psapi.GetProcessMemoryInfo
    api.argtypes = [wintypes.HANDLE, ctypes.POINTER(Memory), wintypes.DWORD]
    record = Memory()
    if api(kernel.GetCurrentProcess(), ctypes.byref(record), ctypes.sizeof(record)):
        return dict(resident_mib=round(record.current/1024**2,2), peak_mib=round(record.peak/1024**2,2))
    return None


def performance():
    results = {}
    for name in TREATMENTS:
        scene = Rose(name)
        samples = []
        for repeat in range(3):
            for i in range(-3, 15):
                t = PHASES[(max(i,0)+repeat)%len(PHASES)][0]+max(i,0)//len(PHASES)/24
                scene.image(t)
                if i >= 0:
                    samples.append(scene.last_costs)
        results[name] = dict(grid=scene.shape[::-1], cell=scene.cell, size=scene.size, samples=len(samples),
                             p50_p95={key: np.percentile([entry[key] for entry in samples],
                                                       (50,95)).round(2).tolist() for key in samples[0]},
                             process_memory=windows_memory())
    (R1 / "performance.json").write_text(json.dumps(results, indent=2)+"\n", encoding="utf-8")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("mode", choices=("r0","stills","motion","performance","decoded"))
    parser.add_argument("--ffmpeg", default="ffmpeg")
    args = parser.parse_args()
    R0.mkdir(parents=True, exist_ok=True)
    R1.mkdir(parents=True, exist_ok=True)
    if args.mode == "r0":
        r0()
    elif args.mode == "stills":
        r1_stills()
    elif args.mode == "motion":
        motion(args.ffmpeg)
    elif args.mode == "performance":
        performance()
    else:
        path = R1 / "rose-velvet-portrait.mp4"
        proof = decode(path, args.ffmpeg)
        assert proof["decoded_frames"] == DURATION*24
        assert "1080x1920" in proof["stream"] and "24 fps" in proof["stream"]
        decoded_sheet(path, args.ffmpeg, (0,28,66,94,128,170,208,254,297,345,400,479),
                      (324,576), "velvet-decoded.jpg", 4)
        decoded_sheet(path, args.ffmpeg, tuple(range(250,258)), (324,576), "velvet-consecutive-flare.jpg", 4)


if __name__ == "__main__":
    main()
