"""Original standalone graphical ASCII bouquet for Animation Engine V2 R1."""

import argparse
from dataclasses import dataclass
import json
from math import tau
import os
from pathlib import Path
import re
import subprocess
from time import perf_counter, perf_counter_ns

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

from .botany import BOW, CASCADE, FAN, LEAF, PAPER, PETAL, STEM, TRIAD, Bouquet, pose, smooth, unit


DURATION = 20
PORTRAIT = 1080, 1920
LANDSCAPE = 1440, 900
GOLD = np.array((255, 202, 105), dtype=np.float32)


@dataclass(frozen=True)
class Treatment:
    colors: tuple
    supporting: tuple
    light: tuple
    pools: tuple
    layout: tuple
    contour: float
    halo: float
    orbit: float


TREATMENTS = {
    "velvet": Treatment(((85, 6, 29), (255, 43, 104), (255, 182, 198)),
                        ((15, 57, 35), (74, 242, 143), (148, 114, 170), (231, 48, 112)),
                        (-.55, .48, .68), (".,:;!", "i~+rt", "aoxsv", "O8#&%"), FAN, .88, .73, .23),
    "moonlight": Treatment(((68, 13, 79), (244, 64, 170), (251, 208, 247)),
                           ((13, 51, 69), (84, 235, 212), (123, 131, 201), (181, 83, 231)),
                           (.65, .39, .52), ("..,':", ";ilr+", "oxuvc", "O0%8B"), CASCADE, .62, 1.28, .38),
    "gilded": Treatment(((112, 15, 17), (255, 66, 43), (255, 209, 145)),
                        ((37, 51, 19), (173, 232, 85), (173, 127, 82), (235, 146, 51)),
                        (-.67, .44, .61), (".,:;'", "r+xtj", "coevs", "0#%&8"), TRIAD, 1.05, .51, .15),
}


def font(size, serif=False):
    file = "georgiab.ttf" if serif else "consolab.ttf"
    windows = Path(os.environ.get("WINDIR", r"C:Windows")) / "Fonts" / file
    if windows.is_file():
        return ImageFont.truetype(str(windows), size)
    return ImageFont.truetype("DejaVuSerif-Bold.ttf" if serif else "DejaVuSansMono-Bold.ttf", size)


class Rose:
    """An artwork with its own cell raster, glyph atlas and graphical layers."""

    cell = (7, 11)

    def __init__(self, name="velvet", size=PORTRAIT):
        self.style = TREATMENTS[name]
        self.name = name
        self.size = size
        self.cols, self.rows = size[0] // self.cell[0], size[1] // self.cell[1]
        self.shape = self.rows, self.cols
        self.botany = Bouquet(self.style.layout)
        self.stars = np.random.default_rng(611).uniform(0, 1, (155, 7))
        self.beats = ((6.6,.19,.20), (7.54,.89,.30), (8.36,.19,.48),
                      (10.62,.93,.30), (12.41,.108,.42), (14.1,.89,.49),
                      (16.42,.13,.22), (17.30,.87,.18), (18.48,.913,.47))
        self.light = unit(np.array(self.style.light))
        self.pools = np.array([list(pool.encode("ascii")) for pool in self.style.pools])
        self.atlas = self.build_atlas()
        self.title = self.title_mask()
        self.last_costs = {}

    def build_atlas(self):
        cw, ch = self.cell
        atlas = np.zeros((128, ch, cw), dtype=np.uint8)
        face = font(12)
        for code in range(33, 127):
            glyph = chr(code)
            l, _, r, _ = face.getbbox(glyph, anchor="ls")
            tile = Image.new("L", self.cell)
            ImageDraw.Draw(tile).text(((cw-r+l)/2-l, 9), glyph, font=face, anchor="ls", fill=255)
            atlas[code] = np.asarray(tile)
        return atlas

    def title_mask(self):
        width = min(round(self.cols*.61), 96)
        height = max(8, round(width*.14))
        pixels = Image.new("L", (width*8, height*8))
        face = font(height*9, serif=True)
        while face.getlength("FOR YOU") > pixels.width-4:
            face = font(face.size-1, serif=True)
        ImageDraw.Draw(pixels).text((pixels.width/2, pixels.height*.51), "FOR YOU",
                                    font=face, fill=255, anchor="mm")
        mask = np.asarray(pixels.resize((width, height), Image.Resampling.LANCZOS)) > 78
        y, x = np.nonzero(mask)
        return y+round(self.rows*.819), x+(self.cols-width)//2

    def raster(self, data, t):
        p, normal, tone, lip, owner, material = data
        turn = self.style.orbit*(.68*np.cos(t*.47)+.32*np.sin(t*.87))
        camera = pose(-.07+.048*np.sin(t*.37), turn)
        p = (p-np.array((0, 2.15, 0), dtype=np.float32)) @ camera.T
        z = 11.6-p[:, 2]
        zoom = self.rows*self.cell[1]/(8.3 if self.size[0] < self.size[1] else 7.96)
        x = self.cols*.5 + p[:, 0]*zoom/self.cell[0]*11.6/z
        y = self.rows*.437 - p[:, 1]*zoom/self.cell[1]*11.6/z
        valid = np.flatnonzero((x >= 0) & (x < self.cols) & (y >= 0) & (y < self.rows) & (z > .1))
        winners, depth = self.visibility(x, y, z, valid, owner)
        drawn = winners < len(p)
        visible = winners[drawn]
        normals = normal[visible] @ camera.T
        facing = np.where(normals[:, 2:3] < 0, -normals, normals)
        lambert = np.maximum(0., facing @ self.light)
        shine = np.maximum(0, facing @ unit(self.light+np.array((0, 0, 1))))**12
        grazing = np.maximum(0, 1-facing[:, 2])**1.5
        l = lip[visible]
        zone, structure = material[visible], owner[visible]
        lip_light = np.clip(l*(.53+.41*lambert)+.13*grazing+.16*shine, 0, 1)
        contrast = np.clip(.052+.32*lambert+.65*tone[visible]+.11*l, 0, 1)
        shadow, full, rim = (np.asarray(c, dtype=np.float32) for c in self.style.colors)
        pigment = shadow + contrast[:, None]*(full-shadow)
        pigment += (rim-pigment)*lip_light[:, None]
        flower_tone = np.clip((np.cos((structure//25)*2.48)+.21)*.21, -.14, .28)
        roses = zone == PETAL
        pigment[roses] += (rim-pigment[roses])*flower_tone[roses, None]
        green_low, green_high, paper, ribbon = (np.asarray(c) for c in self.style.supporting)
        for role, low, high in ((LEAF,green_low,green_high),(STEM,green_low,green_high*.67),
                                (PAPER,paper*.36,paper),(BOW,ribbon*.32,ribbon)):
            keep = zone == role
            mix = np.clip(.18+contrast[keep]*.88, 0, 1)
            pigment[keep] = low+(high-low)*mix[:, None]
            if role == PAPER:
                pigment[keep] += l[keep, None]*(65, 51, 22)
            if role == BOW:
                pigment[keep] += (shine[keep]*.65+l[keep]*.20)[:, None]*(103, 82, 69)
        owners = np.full(len(depth), -1)
        owners[drawn] = structure
        owners, depth = owners.reshape(self.shape), depth.reshape(self.shape)
        cx, cy = self.contour(owners, depth)
        cx, cy = cx.ravel()[drawn], cy.ravel()[drawn]
        ir, ic = np.nonzero(owners >= 0)
        key = (ir*883 + ic*577 + structure*1877) ^ (ir*ic*433)
        body = np.clip(.28+.44*contrast+.29*lambert+.14*l, 0, .999)
        bands = np.clip((4*body + ((key % 17)/17-.5)*.60).astype(int), 0, 3)
        code = self.pools[bands, key % 5]
        angle = np.arctan2(cx, -cy) % np.pi
        direction = np.array([45,47,124,92,45])[np.digitize(angle, (.30,1.10,1.98,2.84))]
        petal = zone == PETAL
        outline = (np.abs(cx)+np.abs(cy) >= 2) & (petal | (zone == PAPER) | (zone == LEAF))
        use_edge = outline & (~petal | (l > .31) | ((l > .17) & (key % 5 == 0)))
        accent = np.minimum(.62, .11+.43*l+.11*shine)*self.style.contour
        pigment += np.where(use_edge[:, None], accent[:, None]*(rim-pigment)*np.where(petal[:,None],1.,.34),0.)
        glyphs = np.zeros(self.shape, dtype=np.uint8)
        rgb = np.zeros((*self.shape,3), dtype=np.uint8)
        glow = np.zeros(self.shape, dtype=np.float32)
        glyphs[ir, ic] = np.where(use_edge, direction, code)
        rgb[ir, ic] = np.clip(pigment, 0, 255).astype(np.uint8)
        glint = use_edge & petal & (l > .69) & (shine > .44)
        glow[ir[petal], ic[petal]] = .025+.17*l[petal]**2
        glow[ir[glint], ic[glint]] += .21*shine[glint]
        leaf_ink = zone == LEAF
        glow[ir[leaf_ink], ic[leaf_ink]] = .045+.085*l[leaf_ink]
        return glyphs, rgb, glow, owners

    def visibility(self, x, y, z, valid, owner):
        cell = y[valid].astype(int)*self.cols + x[valid].astype(int)
        count = self.rows*self.cols
        if self.name == "gilded":
            sub_x, sub_y = (2*x[valid]).astype(int) % 2, (2*y[valid]).astype(int) % 2
            cell = 4*cell + 2*sub_y + sub_x
            count *= 4
        depth = np.full(count, np.inf, dtype=z.dtype)
        np.minimum.at(depth, cell, z[valid])
        near = depth[cell] == z[valid]
        winners = np.full(count, len(z), dtype=np.intp)
        np.minimum.at(winners, cell[near], valid[near])
        if self.name == "gilded":
            # Give a petal which occupies more of a cell precedence over a tiny sliver.
            choices, sub_depth = winners.reshape(-1, 4), depth.reshape(-1, 4)
            group = np.r_[owner, -1][choices]
            votes = np.sum(group[:, :, None] == group[:, None, :], axis=2)
            score = np.where(group >= 0, -votes + (sub_depth - 10)*.05, np.inf)
            selection = np.argmin(score, axis=1)
            row = np.arange(len(choices))
            return choices[row, selection], sub_depth[row, selection]
        return winners, depth

    def contour(self, owners, depth):
        pad = np.pad(owners, 1, constant_values=-1)
        dp = np.pad(depth, 1, constant_values=np.inf)
        cx = np.zeros(self.shape, dtype=np.int8)
        cy = np.zeros(self.shape, dtype=np.int8)
        for dx, dy in ((-1,0),(1,0),(0,-1),(0,1),(-1,-1),(1,1),(1,-1),(-1,1)):
            region = np.s_[1+dy:1+dy+self.rows, 1+dx:1+dx+self.cols]
            nb, nd = pad[region], dp[region]
            edge = (owners >= 0) & ((nb < 0) | ((nb != owners) & (nd > depth+.055/self.style.contour)))
            cx += dx*edge
            cy += dy*edge
        return cx, cy

    def adorn(self, glyph, color, glow, owners, t):
        def ink(x, y, char, rgb, halo=0.):
            if 0 <= x < self.cols and 0 <= y < self.rows and owners[y, x] < 0:
                glyph[y, x] = ord(char)
                color[y, x] = np.clip(rgb, 0, 255)
                glow[y, x] = halo

        pink = np.array((255, 154, 212))
        lilac = np.array((207, 163, 238))
        for x, y, strength, rate, phase, tint, depth in self.stars:
            x = (x+.020*t*(depth-.48)) % 1
            y = (y-.011*t*(.25+depth)) % 1
            level = .18+.79*max(0., np.sin(t*rate*1.9+phase*tau))**5
            if self.name == "moonlight" and depth > .65:
                trail = int(y*self.rows)
                for step, fade in ((1,.42),(2,.16)):
                    ink(int(x*self.cols), trail+step, ".", lilac*level*strength*fade, .22)
            ink(int(x*self.cols), int(y*self.rows), "." if strength < .79 else "+",
                (GOLD*.74 if tint > .33 or self.name == "gilded" else lilac)*level*strength)
        for index, (at, x, y) in enumerate(self.beats):
            age = (t-at)/.84+.5
            if not 0 < age < 1:
                continue
            intensity = np.sin(np.pi*age)**2
            cx, cy = round(x*self.cols), round(y*self.rows)
            hue = GOLD if index % 3 != 1 else pink
            for k in range(1, 2+int(intensity*3)):
                c = hue*intensity*(1-.15*k)
                for dx, dy, char in ((k,0,"-"),(-k,0,"-"),(0,k,"|"),(0,-k,"|")):
                    ink(cx+dx, cy+dy, char, c, .33*intensity)
                if k <= 2 and intensity > .75:
                    for dx, dy, char in ((k,k,chr(92)),(-k,-k,chr(92)),(k,-k,"/"),(-k,k,"/")):
                        ink(cx+dx, cy+dy, char, c*.55, .12)
            ink(cx, cy, "*", np.minimum(255, hue*intensity+.24*intensity*255), intensity)
            for k in range(11):
                r = (2.2+(k%5)*1.48)*(.30+age)
                angle = k*2.39996+index
                dx, dy = round(r*np.cos(angle)), round(r*.72*np.sin(angle))
                if abs(dx)+abs(dy) > 3:
                    ink(cx+dx, cy+dy, "." if k%3 else "+", hue*intensity*(.28+.11*(k%3)), .20)
        if t > 8.16:
            ys, xs = self.title
            reveal = (xs-xs.min())/max(1,np.ptp(xs)) < smooth((t-8.16)/2.35)
            y, x = ys[reveal], xs[reveal]
            shimmer = .19*np.exp(-((x/self.cols - ((t-9.1)*.22 % 1))/.09)**2)
            light = .72+.26*(1-(y-ys.min())/max(1,np.ptp(ys)))+shimmer
            glyph[y+1,x+1], color[y+1,x+1] = ord("."), (87,48,36)
            glyph[y,x] = np.array(list(b"ox+oo"))[(x*7+y*11)%5]
            color[y,x] = np.minimum(255, GOLD*light[:,None]).astype(np.uint8)
            glow[y,x] = .11

    def image(self, t):
        start = perf_counter_ns()
        geometry = self.botany.evaluate(t)
        t0 = perf_counter_ns()
        glyph, color, glow, owners = self.raster(geometry, t)
        self.adorn(glyph, color, glow, owners, t)
        t1 = perf_counter_ns()
        cw, ch = self.cell
        mask = self.atlas[glyph].transpose(0,2,1,3).reshape(self.rows*ch,self.cols*cw)
        rgb = np.asarray(Image.fromarray(color).resize((mask.shape[1],mask.shape[0]), Image.Resampling.NEAREST))
        ink = ((mask[:,:,None].astype(np.uint16)*rgb+127)//255).astype(np.uint8)
        sharp = Image.fromarray(ink)
        t2 = perf_counter_ns()
        # Fractional per-cell emission keeps the rim glow independent of the selected character's ink.
        source = Image.fromarray((color*glow[:,:,None]).astype(np.uint8))
        tight = source.filter(ImageFilter.GaussianBlur(.77))
        wide = source.reduce(2).filter(ImageFilter.GaussianBlur(1.35))
        halos = Image.new("RGB", sharp.size)
        for layer, gain in ((tight,.95),(wide,.49)):
            blurred = layer.resize(sharp.size, Image.Resampling.BILINEAR).point(
                [min(255,round(v*self.style.halo*gain)) for v in range(256)]*3)
            halos = ImageChops.add(halos, blurred)
        background = (8,3,12)
        result = Image.new("RGB", self.size, background)
        composed = ImageChops.add(ImageChops.add(sharp, halos), Image.new("RGB", sharp.size, background))
        result.paste(composed, ((self.size[0]-sharp.width)//2,(self.size[1]-sharp.height)//2))
        t3 = perf_counter_ns()
        self.last_costs = dict(geometry_ms=(t0-start)/1e6, raster_ms=(t1-t0)/1e6,
                               glyph_ms=(t2-t1)/1e6, composite_ms=(t3-t2)/1e6, total_ms=(t3-start)/1e6,
                               points=len(geometry[0]), cells=int(np.count_nonzero(glyph)))
        return result


def decode(path, ffmpeg):
    command = [ffmpeg,"-hide_banner","-nostdin","-v","info","-xerror","-i",str(path),
               "-map","0:v:0","-progress","pipe:1","-f","null","-"]
    decoded = subprocess.run(command, check=True, text=True, capture_output=True)
    frames = int(re.findall(r"^frame=(\d+)$", decoded.stdout, re.MULTILINE)[-1])
    stream = next(line.strip() for line in decoded.stderr.splitlines() if "Video: h264" in line)
    return dict(decoded_frames=frames, stream=stream)


def video(path, scene, times, ffmpeg, fps=24):
    width, height = scene.size
    command = [ffmpeg,"-hide_banner","-loglevel","error","-y","-f","rawvideo",
               "-pix_fmt","rgb24","-s",f"{width}x{height}","-r",str(fps),"-i","pipe:0",
               "-an","-c:v","libx264","-preset","fast","-crf","18","-pix_fmt","yuv420p",str(path)]
    start = perf_counter()
    count = 0
    with subprocess.Popen(command, stdin=subprocess.PIPE) as encoder:
        for t in times:
            encoder.stdin.write(scene.image(t).tobytes())
            count += 1
        encoder.stdin.close()
        if encoder.wait():
            raise RuntimeError("FFmpeg did not encode the artwork")
    elapsed = perf_counter()-start
    proof = decode(path, ffmpeg)
    if proof["decoded_frames"] != count or f"{width}x{height}" not in proof["stream"] or f"{fps} fps" not in proof["stream"]:
        raise RuntimeError("Decoded video differs from the export request")
    return dict(proof, frames=count, fps=fps, seconds=count/fps, encode_seconds=round(elapsed,3))


def play(treatment, size):
    import pygame

    pygame.init()
    try:
        view = pygame.display.set_mode(size)
        pygame.display.set_caption("Animation Engine V2 | Rose")
        scene = Rose(treatment, size)
        start = perf_counter()
        clock = pygame.time.Clock()
        while not any(event.type == pygame.QUIT or
                      (event.type == pygame.KEYDOWN and event.key == pygame.K_ESCAPE)
                      for event in pygame.event.get()):
            image = scene.image((perf_counter()-start) % DURATION)
            view.blit(pygame.image.frombuffer(image.tobytes(), size, "RGB"), (0,0))
            pygame.display.flip()
            clock.tick(24)
    finally:
        pygame.quit()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--treatment", choices=tuple(TREATMENTS), default="velvet")
    parser.add_argument("--time", type=float, default=12.6)
    parser.add_argument("--landscape", action="store_true")
    parser.add_argument("--still", type=Path)
    parser.add_argument("--export", type=Path)
    parser.add_argument("--ffmpeg", default="ffmpeg")
    args = parser.parse_args()
    size = LANDSCAPE if args.landscape else PORTRAIT
    if args.still or args.export:
        scene = Rose(args.treatment, size)
        if args.still:
            scene.image(args.time).save(args.still)
        if args.export:
            print(json.dumps(video(args.export, scene, (k/24 for k in range(DURATION*24)), args.ffmpeg), indent=2))
    else:
        play(args.treatment, (1080,675) if args.landscape else (540,960))


if __name__ == "__main__":
    main()
