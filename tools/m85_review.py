"""Render M8.5 palette and single-flower studies from the repository root."""

import argparse
import json
import platform
from collections import defaultdict
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from time import perf_counter_ns
from zipfile import ZIP_DEFLATED, ZipFile

import numpy as np
from PIL import Image, __version__ as pillow_version

from terminal_animation.framebuffer import Framebuffer
from terminal_animation.glyph_image import GlyphImage
from terminal_animation.graphics3d.frame import ColorFramebuffer
from terminal_animation.graphics3d.math3d import Camera3D, Vec3
from terminal_animation.graphics3d.pointcloud import PointCloud
from terminal_animation.graphics3d.points import PointLighting, PointMaterial, PointRenderer
from terminal_animation.graphics3d.raster import SoftwareRenderer
from tools.m8_baseline import preview, sheet, to_ansi
from tools.m84_review import GRID, PORTRAIT, make_scene
from tools.m85_palettes import CHRISTMAS_FAMILIES, ROSE_FAMILIES, STYLES, color_treatment
from tools.m85_petals import FORMS, NAMES, SAMPLE_BUDGET, flower


COLOR_TIMES = {"christmas": (6.30, 8.48), "rose": (7.65, 4.20)}
VIEWS = {"top": (0, 1, .006), "front": (0, .18, 1), "side": (1, .045, 0), "quarter": (.61, .68, 1)}
PHASES = {"bud": 0., "partial": .54, "open": 1.}
FLOWER_GRID = (72, 44)
HIGH_GRID = (144, 88)
FLOWER_LIGHT = PointLighting(ambient=(.34, .34, .34), directional=(.95, .95, .95), to_light=(-.51, .74, .57))
BACKGROUND = (9, 8, 13)
BODY_RAMP, LIP_RAMP = " .,:;irvxuzX2S3hM#@", " .,:;oxuX#"


def rgb8(linear):
    mapped = np.where(linear <= .0031308, linear * 12.92, 1.055 * linear ** (1 / 2.4) - .055)
    return np.rint(np.clip(mapped, 0, 1) * 255).astype(np.uint8)


def light_stats(frame, owner_ids, families):
    glyphs = [cell for row in frame.rows() for cell in row]
    report = {}
    for name, ids in {"all": tuple(range(16)), **families}.items():
        indexes = np.flatnonzero(np.isin(owner_ids, ids))
        color = np.array([glyphs[i][1] for i in indexes if glyphs[i][0] != " "], dtype=float) / 255
        if not len(color):
            continue
        chroma = color.max(axis=1) - color.min(axis=1)
        linear = np.where(color <= .04045, color / 12.92, ((color + .055) / 1.055) ** 2.4)
        luminance = linear @ (.2126, .7152, .0722)
        report[name] = {"ink_cells": len(color), "luminance_p50_p90": np.percentile(luminance, (50, 90)).round(3).tolist(),
                        "srgb_chroma_p50": round(float(np.median(chroma)), 3),
                        "near_white_cells": int(np.count_nonzero(color.min(axis=1) >= 245 / 255)),
                        "byte_255_any_channel": int(np.count_nonzero(color.max(axis=1) == 1))}
    return report


def color_study(output):
    report = {}
    native = GlyphImage(15)
    portrait = GlyphImage(12)
    formats = (("native", GRID, native, None), ("portrait", portrait.grid_size(*PORTRAIT), portrait, PORTRAIT))
    with ZipFile(output / "colors-native-ansi.zip", "w", ZIP_DEFLATED) as archive:
        for kind, times in COLOR_TIMES.items():
            families = CHRISTMAS_FAMILIES if kind == "christmas" else ROSE_FAMILIES
            scene = make_scene(kind)
            report[kind] = {}
            for mode, grid, painter, canvas in formats:
                panels, stats = [], {}
                for phase, seconds in enumerate(times):
                    frame = Framebuffer(*grid)
                    reference_owners = None
                    reference_ansi = None
                    for style, name in STYLES.items():
                        with color_treatment(scene, kind, style):
                            scene.render_at(frame, seconds)
                            owners = scene._renderer._owners.copy()
                            if style == "base":
                                reference_owners = owners
                                reference_ansi = to_ansi(frame)
                            elif not np.array_equal(reference_owners, owners):
                                raise AssertionError(f"{kind} Style {style} changed projection or ownership")
                            owner_ids = np.full(len(owners), -1, dtype=np.int32)
                            valid = owners < len(scene._work.material_ids)
                            owner_ids[valid] = scene._work.material_ids[owners[valid]]
                            stats.setdefault(str(seconds), {})[style] = light_stats(frame, owner_ids, families)
                            if canvas:
                                image = painter.render(frame, canvas)
                                if phase == 0:
                                    image.save(output / f"{kind}-{style}-portrait.png")
                                image = image.resize((405, 720), Image.Resampling.LANCZOS)
                            else:
                                archive.writestr(f"{kind}/{style}/{seconds:.2f}.ans", to_ansi(frame))
                                image = preview(painter, frame).resize((576, 352), Image.Resampling.LANCZOS)
                            panels.append((f"{name} | {seconds:.2f} s", image))
                    scene.render_at(frame, seconds)
                    if to_ansi(frame) != reference_ansi:
                        raise AssertionError(f"{kind} color study affected the original paint")
                report[kind][mode] = {"grid": grid, "samples": len(scene._work.positions), "phases": stats}
                sheet(panels, output / f"{kind}-colors-{mode}.jpg", 4)
    return report


def camera_for(view, dimensions, pixel_aspect):
    target = Vec3(0, .45, 0)
    eye = target + Vec3(*VIEWS[view]).unit() * 4.36
    return Camera3D(eye, target, *dimensions, fov=26, pixel_aspect=pixel_aspect)


def orient(cloud, camera):
    eye = np.array((camera.eye.x, camera.eye.y, camera.eye.z))
    facing = np.sum((eye - cloud.positions) * cloud.normals, axis=1)
    return cloud.normals * np.where(facing >= 0, 1, -1)[:, None]


def glyph_flower(bloom, camera, *, neutral):
    cloud = bloom.cloud
    lip = np.isin(cloud.material_ids, (1, 9))
    if neutral:
        colors = np.broadcast_to((.42, .42, .42), cloud.colors.shape)
        material = (PointMaterial(BODY_RAMP, ambient=.92, diffuse=1.07, specular=.055),)
        ids = np.zeros(len(cloud.positions), dtype=np.int32)
    else:
        colors = cloud.colors
        material = (PointMaterial(BODY_RAMP, ambient=.97, diffuse=1.28, specular=.07, emission=(.049, .006, .017)),
                    PointMaterial(LIP_RAMP, ambient=.93, diffuse=1.33, specular=.08, emission=(.105, .017, .033)),
                    PointMaterial(" .,:;ivx#", ambient=.85, diffuse=1.10, specular=.05))
        ids = np.where(cloud.material_ids == 2, 2, lip).astype(np.int32)
    work = PointCloud(cloud.positions, orient(cloud, camera), colors, ids)
    renderer = PointRenderer(material, lighting=FLOWER_LIGHT, background=BACKGROUND)
    target = Framebuffer(camera.width, camera.height)
    renderer.render(work, camera, target)
    return target, renderer._owners


def diagnostics(bloom, view):
    cloud = bloom.cloud
    dimensions = (324, 396)
    camera = camera_for(view, dimensions, 1)
    depth_view = SoftwareRenderer(ColorFramebuffer(*dimensions), camera)
    normal_view = SoftwareRenderer(ColorFramebuffer(*dimensions), camera)
    for view_buffer in (depth_view, normal_view):
        view_buffer.frame.pixels[:] = [0x09080D] * (dimensions[0] * dimensions[1])
    screen = camera.project_points(cloud.positions)
    facing_normals = orient(cloud, camera)
    axes = (camera.right, camera.up, camera.forward * -1)
    basis = np.array([(axis.x, axis.y, axis.z) for axis in axes])
    light = np.array(FLOWER_LIGHT.to_light)
    lambert = np.maximum(0, facing_normals @ (light / np.linalg.norm(light)))
    camera_normals = cloud.normals @ basis.T
    tones = np.array(((.48, .47, .53), (.51, .47, .47), (.40, .47, .50), (.48, .51, .49)))
    for petal, ((along, across), start) in enumerate(zip(bloom.grids, bloom.boundaries)):
        samples = np.arange(start, start + along * across).reshape(along, across)
        faces = np.stack((samples[:-1, :-1], samples[1:, :-1], samples[1:, 1:], samples[:-1, 1:]), axis=-1).reshape(-1, 4)
        gray = rgb8((.24 + .76 * lambert[faces].mean(axis=1))[:, None] * tones[petal % len(tones)])
        normal_rgb = np.rint(np.clip(.5 + .5 * camera_normals[faces].mean(axis=1), 0, 1) * 255).astype(np.int32)
        gray_packed = gray.astype(np.int32) @ (65536, 256, 1)
        normal_packed = normal_rgb @ (65536, 256, 1)
        for (a, b, c, d), neutral, normal in zip(screen[faces].tolist(), gray_packed.tolist(), normal_packed.tolist()):
            depth_view.triangle(a, b, c, neutral)
            depth_view.triangle(a, c, d, neutral)
            normal_view.triangle(a, b, c, normal)
            normal_view.triangle(a, c, d, normal)

    def image(canvas):
        values = np.array(canvas.frame.pixels, dtype=np.uint32).reshape(dimensions[1], dimensions[0])
        return Image.fromarray(np.stack(((values >> 16) & 255, (values >> 8) & 255, values & 255), axis=-1).astype(np.uint8))

    return image(depth_view), image(normal_view)


def projected_petal_stats(bloom, camera, owners):
    positions = bloom.cloud.positions
    projected = camera.project_points(positions)
    eye = np.array((camera.eye.x, camera.eye.y, camera.eye.z))
    view = eye - positions
    view /= np.linalg.norm(view, axis=1, keepdims=True)
    facing = np.abs(np.sum(view * bloom.cloud.normals, axis=1))
    lip_span = []
    lip_facing = []
    lip_thickness = []
    visible = []
    for (along, across), start, end in zip(bloom.grids[:bloom.petal_count], bloom.boundaries, bloom.boundaries[1:]):
        mask = (owners >= start) & (owners < end)
        visible.append(int(mask.sum()))
        if mask.sum() < 6:
            continue
        start_lip = start + round(.83 * (along - 1)) * across
        end_lip = start + along * across
        span = np.ptp(projected[start_lip:end_lip, :2], axis=0)
        rim = projected[end_lip - across:end_lip, :2]
        inner = projected[start_lip:start_lip + across, :2]
        lip_thickness.append(float(np.median(np.linalg.norm(rim - inner, axis=1))))
        lip_span.append(span.tolist())
        lip_facing.append(float(np.median(facing[start_lip:end_lip])))
    return {"owned_cells": sum(visible), "petals_with_six_owned_cells": len(lip_span),
            "petals_with_owned_cells": sum(value > 0 for value in visible),
            "petal_samples_outside_frame": int(np.count_nonzero(
                (projected[:bloom.petal_samples, 0] < 0) | (projected[:bloom.petal_samples, 0] >= camera.width)
                | (projected[:bloom.petal_samples, 1] < 0) | (projected[:bloom.petal_samples, 1] >= camera.height))),
            "median_lip_bounds_columns_rows": np.median(lip_span, axis=0).round(2).tolist() if lip_span else [],
            "median_projected_lip_thickness_cells": round(float(np.median(lip_thickness)), 2) if lip_thickness else None,
            "median_lip_view_cosine": round(float(np.median(lip_facing)), 2) if lip_facing else None}


def detail_crop(geometry, normals, glyphs):
    def enlarge(image):
        width, height = image.size
        box = (round(width * .23), round(height * .24), round(width * .78), round(height * .61))
        return image.crop(box).resize((420, 320), Image.Resampling.NEAREST)

    return [("Geometry / center and near edge", enlarge(geometry)), ("Normals / same crop", enlarge(normals)),
            ("Graphical ASCII / same crop", enlarge(glyphs))]


def rose_study(output, seed):
    native, high = GlyphImage(15), GlyphImage(12)
    matrix, portrait_matrix, report = defaultdict(list), [], {}
    with (ZipFile(output / "rose-prototypes-native-ansi.zip", "w", ZIP_DEFLATED) as archive,
          ZipFile(output / "rose-prototypes-high.zip", "w") as high_archive):
        for form, name in NAMES.items():
            form_metrics, evidence = {}, defaultdict(list)
            for phase, progress in PHASES.items():
                bloom = flower(form, progress, seed)
                if not np.allclose(np.linalg.norm(bloom.cloud.normals, axis=1), 1, atol=2e-6):
                    raise AssertionError(f"Invalid normals for {form} at {phase}")
                form_metrics[phase] = {}
                for view in VIEWS:
                    label = f"{phase.capitalize()} / {view}"
                    camera = camera_for(view, FLOWER_GRID, 2)
                    neutral, owners = glyph_flower(bloom, camera, neutral=True)
                    colored, _ = glyph_flower(bloom, camera, neutral=False)
                    hi_camera = camera_for(view, HIGH_GRID, 2)
                    detailed, hi_owners = glyph_flower(bloom, hi_camera, neutral=False)
                    pictures = (preview(native, neutral), preview(native, colored), preview(high, detailed))
                    with BytesIO() as file:
                        pictures[2].save(file, format="PNG")
                        high_archive.writestr(f"{form}/{phase}/{view}.png", file.getvalue())
                    geometry, normals = diagnostics(bloom, view)
                    views = dict(geometry=geometry, normals=normals, neutral=pictures[0], ascii=pictures[1], high=pictures[2])
                    for category, picture in views.items():
                        size = (324, 396)
                        interpolation = Image.Resampling.NEAREST if category == "normals" else Image.Resampling.LANCZOS
                        evidence[category].append((label, picture.resize(size, interpolation)))
                    for category, frame in (("neutral", neutral), ("color", colored)):
                        archive.writestr(f"{form}/{phase}/{view}/{category}.ans", to_ansi(frame))
                    form_metrics[phase][view] = {
                        "native": projected_petal_stats(bloom, camera, owners),
                        "high": projected_petal_stats(bloom, hi_camera, hi_owners),
                        "ansi_sha256": sha256(to_ansi(colored)).hexdigest(),
                    }
                    for mode in ("native", "high"):
                        if seed == 517 and form_metrics[phase][view][mode]["petal_samples_outside_frame"]:
                            raise AssertionError(f"{form} {label} clips at {mode} size")
                    if view == "quarter":
                        portrait_matrix.append((f"{name} / {phase}", pictures[2].resize((324, 396), Image.Resampling.LANCZOS)))
                    if phase == "open":
                        matrix[view].append((f"{name} / {view}", pictures[0].resize((324, 396), Image.Resampling.LANCZOS)))
                    if phase == "open" and view in ("top", "quarter"):
                        pictures[2].save(output / f"rose-{form}-{view}-high.png")
                        sheet(detail_crop(geometry, normals, pictures[2]), output / f"rose-{form}-{view}-detail.jpg", 3)
            for kind, panels in evidence.items():
                sheet(panels, output / f"rose-{form}-{kind}.jpg", 4)
            report[form] = {"petal_samples": bloom.petal_samples, "fixture_samples": len(bloom.cloud.positions) - bloom.petal_samples,
                            "petals": bloom.petal_count, "views": form_metrics}
    sheet(portrait_matrix, output / "rose-bloom-comparison.jpg", 3)
    sheet([panel for view in VIEWS for panel in matrix[view]], output / "rose-shape-comparison.jpg", 4)
    return report


def density_study(output, seed):
    """Test whether the visible gaps are relieved by more samples, at one fixed pose."""
    painter = GlyphImage(12)
    camera = camera_for("quarter", HIGH_GRID, 2)
    report = {}
    panels = []
    for form in FORMS:
        variants = []
        for density, budget in (("matched", SAMPLE_BUDGET), ("dense", 2 * SAMPLE_BUDGET)):
            bloom = flower(form, 1., seed, sample_budget=budget)
            frame, owners = glyph_flower(bloom, camera, neutral=False)
            picture = preview(painter, frame)
            if density == "dense":
                picture.save(output / f"rose-{form}-quarter-dense.png")
            panels.append((f"{NAMES[form]} | {bloom.petal_samples:,} samples", picture.resize((405, 495), Image.Resampling.LANCZOS)))
            owned = (owners < len(bloom.cloud.positions)).reshape(camera.height, camera.width)
            gaps = ((~owned[1:-1, 1:-1]) & owned[1:-1, :-2] & owned[1:-1, 2:]
                    & owned[:-2, 1:-1] & owned[2:, 1:-1])
            variants.append({"profile": density, "petal_samples": bloom.petal_samples,
                             "unowned_four_neighbor_holes": int(gaps.sum()),
                             **projected_petal_stats(bloom, camera, owners)})
        report[form] = variants
    sheet(panels, output / "rose-sampling-comparison.jpg", 2)
    return report


def performance(seed):
    def ms(samples):
        return np.percentile(samples, (50, 95)).round(3).tolist()

    report = {"palette_native_frame_ms_p50_p95": {}, "isolated_quarter_view_ms_p50_p95": {}}
    for kind, (hero, _) in COLOR_TIMES.items():
        scene = make_scene(kind)
        frame = Framebuffer(*GRID)
        timings = defaultdict(list)
        for run in range(3):
            styles = tuple(STYLES) if run % 2 == 0 else tuple(reversed(STYLES))
            for style in styles:
                with color_treatment(scene, kind, style):
                    scene.render_at(frame, hero)
                    for i in range(12):
                        start = perf_counter_ns()
                        scene.render_at(frame, hero + i / 30)
                        timings[style].append((perf_counter_ns() - start) / 1e6)
        report["palette_native_frame_ms_p50_p95"][kind] = {style: ms(values) for style, values in timings.items()}

    for form in NAMES:
        geometry, native, high = [], [], []
        cameras = (camera_for("quarter", FLOWER_GRID, 2), camera_for("quarter", HIGH_GRID, 2))
        for run in range(13):
            progress = tuple(PHASES.values())[run % 3]
            start = perf_counter_ns()
            bloom = flower.__wrapped__(form, progress, seed)
            geometry_done = perf_counter_ns()
            glyph_flower(bloom, cameras[0], neutral=False)
            native_done = perf_counter_ns()
            glyph_flower(bloom, cameras[1], neutral=False)
            high_done = perf_counter_ns()
            if run:
                geometry.append((geometry_done - start) / 1e6)
                native.append((native_done - geometry_done) / 1e6)
                high.append((high_done - native_done) / 1e6)
        report["isolated_quarter_view_ms_p50_p95"][form] = {"geometry": ms(geometry), "native_ascii": ms(native),
                                                          "high_ascii": ms(high)}
    return report


def verify_prototypes(seed):
    camera = camera_for("quarter", FLOWER_GRID, 2)
    tested = 0
    for form in FORMS:
        for local_seed in (seed, seed + 1, seed + 31):
            for progress in np.linspace(0, 1, 13):
                first = flower.__wrapped__(form, float(progress), local_seed)
                second = flower.__wrapped__(form, float(progress), local_seed)
                a, b = first.cloud, second.cloud
                if not np.isfinite(a.positions).all() or not np.allclose(np.linalg.norm(a.normals, axis=1), 1, atol=2e-6):
                    raise AssertionError(f"Invalid derivatives for {form}, seed {local_seed}, progress {progress}")
                if not np.array_equal(a.positions, b.positions) or not np.array_equal(a.normals, b.normals):
                    raise AssertionError("Petal geometry changed on repeat evaluation")
                frame, _ = glyph_flower(first, camera, neutral=False)
                repeat, _ = glyph_flower(second, camera, neutral=False)
                if to_ansi(frame) != to_ansi(repeat):
                    raise AssertionError("ANSI differed on repeat evaluation")
                tested += 1
    return {"pose_seed_pairs_with_identical_geometry_normals_and_ansi": tested}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("output", type=Path)
    parser.add_argument("--study", choices=("color", "geometry", "performance", "all"), default="all")
    parser.add_argument("--seed", type=int, default=517)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    environment = {"python": platform.python_version(), "numpy": np.__version__, "pillow": pillow_version,
                   "font": GlyphImage(12)._font.getname()}
    if args.study in ("color", "all"):
        data = {**environment, "quality": "high", "canvas": PORTRAIT, "scenes": color_study(args.output)}
        (args.output / "color.json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    if args.study in ("geometry", "all"):
        data = {**environment, "seed": args.seed, "native_grid": FLOWER_GRID, "high_grid": HIGH_GRID,
                "roses": rose_study(args.output, args.seed), "density_control": density_study(args.output, args.seed),
                "checks": verify_prototypes(args.seed)}
        (args.output / "geometry.json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
    if args.study in ("performance", "all"):
        data = {**environment, **performance(args.seed)}
        (args.output / "performance.json").write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()
