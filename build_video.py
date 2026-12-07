#!/usr/bin/env python3
"""Build the Astral Age pilot video end to end.

Renders 8 original 1080x1920 stills with PIL (procedural airbrush art:
nebulae, chrome geometry, glowing sigils, a hooded traveller), synthesises
an original synth-pad soundtrack with numpy + the stdlib wave module,
assembles a 60 s vertical MP4 with ffmpeg (slow zoom/pan per shot), and
writes the 8-still judge sheet keyframes.jpg with the exact commands from
the competition rules.

Run on the builder's own machine only. The graded entrypoint is main.py,
which is stdlib-only and just copies keyframes.jpg to /output/entry.png.
"""
import glob
import math
import os
import random
import subprocess
import sys
import wave

import numpy as np
from PIL import Image, ImageChops, ImageDraw, ImageFilter, ImageFont

HERE = os.path.dirname(os.path.abspath(__file__))
FRAMES = os.path.join(HERE, "frames")
SEGS = os.path.join(HERE, "segments")
W, H = 1080, 1920
FPS = 24
SHOT = 7.5
N_SHOTS = 8
DURATION = 60.0
SR = 44100

# 80s New Age airbrush palette
INK = (10, 6, 26)
VIOLET = (88, 40, 160)
MAGENTA = (255, 64, 180)
PINK = (255, 140, 210)
CYAN = (80, 230, 255)
TEAL = (40, 180, 200)
GOLD = (255, 205, 110)
CREAM = (255, 244, 214)
CHROME_TOP = (245, 248, 255)
CHROME_MID = (150, 165, 200)
CHROME_BOT = (40, 48, 80)


# ---------------------------------------------------------------- helpers
def vgrad(w, h, stops):
    """Vertical gradient image. stops: [(pos 0..1, (r,g,b)), ...]."""
    ys = np.linspace(0.0, 1.0, h)
    pos = [s[0] for s in stops]
    rgb = np.array([s[1] for s in stops], dtype=float)
    cols = np.zeros((h, 3))
    for c in range(3):
        cols[:, c] = np.interp(ys, pos, rgb[:, c])
    arr = np.repeat(cols[:, None, :], w, axis=1)
    return Image.fromarray(arr.astype(np.uint8), "RGB")


def screen_paste(base, layer):
    """Screen-blend an RGBA layer onto an RGB base, honouring its alpha."""
    if layer.mode != "RGBA":
        layer = layer.convert("RGBA")
    screened = ImageChops.screen(base.convert("RGB"), layer.convert("RGB"))
    base.paste(screened, (0, 0), layer.split()[3])


def soft_glow(base, draw_fn, blur, alpha_scale=1.0):
    """Draw on a transparent layer, blur it, screen it onto base."""
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    draw_fn(ImageDraw.Draw(layer))
    layer = layer.filter(ImageFilter.GaussianBlur(blur))
    if alpha_scale != 1.0:
        a = layer.split()[3].point(lambda v: int(v * alpha_scale))
        layer.putalpha(a)
    screen_paste(base, layer)
    return layer


def nebula(base, rng, blobs):
    """Soft coloured gas clouds. blobs: (cx, cy, r, color, alpha)."""
    def draw(d):
        for cx, cy, r, col, a in blobs:
            d.ellipse([cx - r, cy - r, cx + r, cy + r], fill=col + (a,))
    soft_glow(base, draw, 90)


def stars(base, rng, count, y0=0, y1=H, bright=0.10):
    """Speckled starfield with a few bright four-point sparkles."""
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for _ in range(count):
        x = rng.randint(0, W - 1)
        y = rng.randint(y0, y1 - 1)
        r = rng.choice([1, 1, 1, 2, 2, 3])
        col = rng.choice([(255, 255, 255), (200, 235, 255),
                          (255, 220, 240), (255, 240, 200)])
        a = rng.randint(90, 255)
        if rng.random() < bright:
            L = r * 5
            d.line([x - L, y, x + L, y], fill=col + (a,), width=1)
            d.line([x, y - L, x, y + L], fill=col + (a,), width=1)
        d.ellipse([x - r, y - r, x + r, y + r], fill=col + (a,))
    screen_paste(base, layer.filter(ImageFilter.GaussianBlur(0.6)))


def grad_poly(base, pts, stops):
    """Polygon filled with a vertical gradient over its bounding box."""
    xs = [p[0] for p in pts]
    ys = [p[1] for p in pts]
    x0, x1, y0, y1 = int(min(xs)), int(max(xs)), int(min(ys)), int(max(ys))
    g = vgrad(max(1, x1 - x0), max(1, y1 - y0), stops)
    m = Image.new("L", (max(1, x1 - x0), max(1, y1 - y0)), 0)
    ImageDraw.Draw(m).polygon([(x - x0, y - y0) for x, y in pts], fill=255)
    base.paste(g, (x0, y0), m)


def ground(base, y_horizon, top_col, bot_col, glow_col=None):
    """Reflective dark plain below the horizon, with an optional glow band."""
    g = vgrad(W, H - y_horizon, [(0.0, top_col), (1.0, bot_col)])
    base.paste(g, (0, y_horizon))
    if glow_col:
        def draw(d):
            d.rectangle([0, y_horizon - 6, W, y_horizon + 26],
                        fill=glow_col + (150,))
        soft_glow(base, draw, 26)


def horizon_streaks(base, rng, y, count=14):
    """Thin horizontal light streaks shimmering on the ground."""
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for _ in range(count):
        x = rng.randint(60, W - 200)
        wdt = rng.randint(60, 260)
        yy = y + rng.randint(30, 420)
        col = rng.choice([CYAN, MAGENTA, GOLD, CREAM])
        d.line([x, yy, x + wdt, yy], fill=col + (rng.randint(40, 110),),
               width=rng.randint(1, 3))
    screen_paste(base, layer.filter(ImageFilter.GaussianBlur(3)))


def planet(base, cx, cy, r, bands):
    """Banded ringed planet: back ring, banded disc, front ring arc."""
    def back_ring(d):
        d.ellipse([cx - int(r * 1.9), cy - int(r * 0.52),
                   cx + int(r * 1.9), cy + int(r * 0.52)],
                  outline=(255, 220, 170, 170), width=10)
    soft_glow(base, back_ring, 6, 0.7)
    disc = Image.new("RGB", (2 * r, 2 * r), (0, 0, 0))
    dd = ImageDraw.Draw(disc)
    dd.ellipse([0, 0, 2 * r, 2 * r], fill=bands[0])
    for i, col in enumerate(bands):
        y0 = int(2 * r * (i + 1) / (len(bands) + 1))
        dd.rectangle([0, y0, 2 * r, y0 + r // 7], fill=col)
    mask = Image.new("L", (2 * r, 2 * r), 0)
    ImageDraw.Draw(mask).ellipse([0, 0, 2 * r, 2 * r], fill=255)
    base.paste(disc, (cx - r, cy - r), mask)
    # terminator shadow on the right side
    shade = Image.new("RGBA", (2 * r, 2 * r), (0, 0, 0, 0))
    ImageDraw.Draw(shade).ellipse([r // 2, -r // 4, 2 * r + r // 2, 2 * r],
                                  fill=(8, 6, 30, 110))
    shade = shade.filter(ImageFilter.GaussianBlur(24))
    sm = Image.new("L", (2 * r, 2 * r), 0)
    ImageDraw.Draw(sm).ellipse([0, 0, 2 * r, 2 * r], fill=255)
    base.paste(Image.composite(
        Image.new("RGB", (2 * r, 2 * r), (8, 6, 30)), base.crop(
            (cx - r, cy - r, cx + r, cy + r)), sm), (cx - r, cy - r),
        ImageChops.multiply(shade.split()[3], sm))
    d = ImageDraw.Draw(base)
    d.arc([cx - int(r * 1.9), cy - int(r * 0.52),
           cx + int(r * 1.9), cy + int(r * 0.52)],
          start=8, end=172, fill=(255, 232, 190), width=12)


def _cloak_points(cx, feet, s):
    return [(cx - 66 * s, feet - 372 * s), (cx - 52 * s, feet - 210 * s),
            (cx - 104 * s, feet - 8 * s), (cx + 104 * s, feet - 8 * s),
            (cx + 52 * s, feet - 210 * s), (cx + 66 * s, feet - 372 * s)]


def traveller(base, cx, feet, s=1.0, rim_l=CYAN, rim_r=MAGENTA,
              cloak=(14, 9, 32), arm=None, glow_col=None):
    """Hooded traveller, back view. arm: ('raise', dx, dy) for a raised arm."""
    if glow_col:
        def halo(d):
            d.ellipse([cx - 190 * s, feet - 560 * s,
                       cx + 190 * s, feet + 60 * s],
                      fill=glow_col + (70,))
        soft_glow(base, halo, 70)
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    pts = _cloak_points(cx, feet, s)
    for dx, col in ((-7, rim_l), (7, rim_r)):
        d.polygon([(x + dx, y) for x, y in pts], fill=col + (255,))
        d.ellipse([cx + dx - 56 * s, feet - 448 * s,
                   cx + dx + 56 * s, feet - 336 * s], fill=col + (255,))
    d.polygon(pts, fill=cloak + (255,))
    d.ellipse([cx - 56 * s, feet - 448 * s, cx + 56 * s, feet - 336 * s],
              fill=cloak + (255,))
    # hood peak
    d.polygon([(cx - 34 * s, feet - 410 * s), (cx, feet - 486 * s),
               (cx + 34 * s, feet - 410 * s)], fill=cloak + (255,))
    if arm:
        _, adx, ady = arm
        sx, sy = cx + 52 * s, feet - 330 * s
        ex, ey = sx + adx * s, sy + ady * s
        # two-segment arm with an elbow, so it reads as an arm, not a stick
        mx, my = sx + adx * 0.55 * s, sy + ady * 0.55 * s - 46 * s
        wdt = int(34 * s)
        d.line([sx, sy, mx, my], fill=cloak + (255,), width=wdt)
        d.line([mx, my, ex, ey], fill=cloak + (255,), width=wdt)
        d.ellipse([mx - wdt // 2, my - wdt // 2,
                   mx + wdt // 2, my + wdt // 2], fill=cloak + (255,))
        d.ellipse([ex - 18 * s, ey - 18 * s, ex + 18 * s, ey + 18 * s],
                  fill=cloak + (255,))
        d.line([sx - 9, sy - 6, mx - 9, my - 6], fill=rim_l + (255,),
               width=int(6 * s))
        d.line([mx - 9, my - 6, ex - 9, ey - 6], fill=rim_l + (255,),
               width=int(6 * s))
    base.paste(layer, (0, 0), layer)


def sigil(base, cx, cy, r, core=CYAN, outer=MAGENTA):
    """Glowing geometric mandala: rings, 8-point star, vertex dots."""
    def draw(d):
        d.ellipse([cx - r, cy - r, cx + r, cy + r],
                  outline=outer + (255,), width=10)
        d.ellipse([cx - int(r * 0.72), cy - int(r * 0.72),
                   cx + int(r * 0.72), cy + int(r * 0.72)],
                  outline=core + (255,), width=7)
        for k in range(8):
            a = math.pi * k / 4
            x1 = cx + int(r * 0.98 * math.cos(a))
            y1 = cy + int(r * 0.98 * math.sin(a))
            x2 = cx + int(r * 0.45 * math.cos(a + math.pi / 8))
            y2 = cy + int(r * 0.45 * math.sin(a + math.pi / 8))
            d.line([cx, cy, x1, y1], fill=core + (255,), width=6)
            d.line([x1, y1, x2, y2], fill=outer + (220,), width=5)
            d.ellipse([x1 - 11, y1 - 11, x1 + 11, y1 + 11],
                      fill=CREAM + (255,))
        for k in range(16):
            a = math.pi * k / 8
            x1 = cx + int(r * 1.08 * math.cos(a))
            y1 = cy + int(r * 1.08 * math.sin(a))
            x2 = cx + int(r * 1.22 * math.cos(a))
            y2 = cy + int(r * 1.22 * math.sin(a))
            d.line([x1, y1, x2, y2], fill=outer + (230,), width=6)
        d.ellipse([cx - 20, cy - 20, cx + 20, cy + 20], fill=CREAM + (255,))
    soft_glow(base, draw, 26)
    d = ImageDraw.Draw(base)
    d.ellipse([cx - r, cy - r, cx + r, cy + r], outline=outer, width=6)
    d.ellipse([cx - int(r * 0.72), cy - int(r * 0.72),
               cx + int(r * 0.72), cy + int(r * 0.72)], outline=core, width=4)


def crystal(base, x, y_base, w, hgt, c_top, c_bot, edge=CREAM):
    """One faceted crystal shard."""
    pts = [(x, y_base - hgt), (x + w * 0.55, y_base - hgt * 0.62),
           (x + w * 0.28, y_base), (x - w * 0.28, y_base),
           (x - w * 0.55, y_base - hgt * 0.62)]
    grad_poly(base, pts, [(0.0, c_top), (1.0, c_bot)])
    d = ImageDraw.Draw(base)
    d.line([(x, y_base - hgt), (x + w * 0.28, y_base)], fill=edge, width=3)
    d.line([(x, y_base - hgt), (x - w * 0.28, y_base)], fill=edge, width=2)


def monolith(base, x, y_base, w, hgt, lean=0):
    """Tall chrome obelisk, tapered, with a magenta/cyan sheen band."""
    top_w = w * 0.42
    pts = [(x - top_w / 2 + lean, y_base - hgt),
           (x + top_w / 2 + lean, y_base - hgt),
           (x + w / 2, y_base), (x - w / 2, y_base)]
    grad_poly(base, pts,
              [(0.0, (255, 255, 255)), (0.30, (200, 215, 245)),
               (0.55, (110, 125, 175)), (0.80, (60, 70, 115)),
               (1.0, (28, 34, 66))])
    d = ImageDraw.Draw(base)
    d.line([(x - top_w / 2 + lean, y_base - hgt),
            (x - w / 2, y_base)], fill=(255, 255, 255), width=4)
    d.line([(x + top_w / 2 + lean, y_base - hgt),
            (x + w / 2, y_base)], fill=MAGENTA, width=4)
    # bright centre highlight stripe
    d.line([(x + lean * 0.6, y_base - hgt + 8),
            (x - w * 0.08, y_base - 10)], fill=(235, 245, 255), width=5)
    # sheen band
    band = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    bd = ImageDraw.Draw(band)
    bd.polygon([(x - w * 0.42, y_base - hgt * 0.72),
                (x - w * 0.10, y_base - hgt * 0.72),
                (x + w * 0.06, y_base - hgt * 0.30),
                (x - w * 0.26, y_base - hgt * 0.30)],
               fill=(255, 90, 200, 150))
    bd.polygon([(x + w * 0.10, y_base - hgt * 0.60),
                (x + w * 0.34, y_base - hgt * 0.60),
                (x + w * 0.42, y_base - hgt * 0.22),
                (x + w * 0.18, y_base - hgt * 0.22)],
               fill=(80, 230, 255, 120))
    screen_paste(base, band.filter(ImageFilter.GaussianBlur(4)))


def vignette(base, strength=90):
    arr = np.zeros((H, W), dtype=np.uint8)
    yy, xx = np.mgrid[0:H, 0:W]
    dx = (xx - W / 2) / (W / 2)
    dy = (yy - H / 2) / (H / 2)
    dist = np.sqrt(dx ** 2 + dy ** 2)
    arr = np.clip((dist - 0.72) * strength * 2.2, 0, strength).astype(np.uint8)
    dark = Image.new("RGB", (W, H), (0, 0, 0))
    base.paste(ImageChops.multiply(base, Image.new("RGB", (W, H), (255, 255, 255))),
               (0, 0), Image.fromarray(arr, "L"))
    overlay = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    overlay.putalpha(Image.fromarray(arr, "L"))
    base.paste(Image.new("RGB", (W, H), (4, 2, 14)), (0, 0), overlay.split()[3])


def grain(base, rng, amount=7):
    arr = np.asarray(base).astype(np.int16)
    gen = np.random.default_rng(rng.randint(0, 2 ** 31))
    noise = gen.integers(-amount, amount + 1, size=arr.shape)
    arr = np.clip(arr + noise, 0, 255).astype(np.uint8)
    return Image.fromarray(arr, "RGB")


def finish(base, rng, seed_label):
    vignette(base)
    return grain(base, rng)


# ---------------------------------------------------------------- the 8 shots
def shot1(rng):
    """Opening: the traveller arrives under a ringed planet."""
    img = vgrad(W, H, [(0.0, (8, 4, 30)), (0.45, (52, 22, 110)),
                        (0.72, (120, 40, 130)), (1.0, (16, 8, 34))])
    nebula(img, rng, [(220, 420, 320, (150, 50, 170), 90),
                      (880, 900, 300, (40, 120, 190), 80),
                      (540, 240, 260, (90, 40, 150), 70),
                      (150, 1250, 280, (200, 60, 140), 60)])
    stars(img, rng, 700, 0, 1350)
    planet(img, 780, 430, 215,
           [(235, 170, 140), (200, 120, 120), (240, 200, 160),
            (170, 100, 130), (250, 215, 180)])
    ground(img, 1400, (30, 14, 52), (8, 4, 20), glow_col=(200, 80, 160))
    horizon_streaks(img, rng, 1400)
    monolith(img, 110, 1420, 150, 620, lean=18)
    monolith(img, 985, 1420, 130, 520, lean=-14)
    traveller(img, 540, 1580, 1.15, glow_col=(90, 60, 180))
    return finish(img, rng, "shot1")


def shot2(rng):
    """Chrome desert: the traveller walks between obelisks."""
    img = vgrad(W, H, [(0.0, (10, 26, 60)), (0.5, (60, 60, 130)),
                        (0.78, (190, 90, 140)), (1.0, (20, 10, 40))])
    nebula(img, rng, [(300, 300, 300, (60, 140, 180), 80),
                      (850, 620, 280, (220, 80, 160), 70)])
    stars(img, rng, 420, 0, 1200)
    # low glowing sun, clear of the monoliths
    def sun(d):
        d.ellipse([590, 940, 810, 1160], fill=(255, 170, 190, 220))
    soft_glow(img, sun, 60)
    d = ImageDraw.Draw(img)
    d.ellipse([615, 965, 785, 1135], fill=(255, 225, 225))
    ground(img, 1250, (34, 22, 66), (10, 6, 26), glow_col=(255, 120, 170))
    horizon_streaks(img, rng, 1250, 18)
    monolith(img, 180, 1500, 210, 980, lean=26)
    monolith(img, 900, 1500, 180, 820, lean=-20)
    monolith(img, 540, 1380, 110, 480, lean=8)
    # floating chrome tetrahedron
    tetra = [(700, 620), (790, 780), (610, 780)]
    grad_poly(img, tetra, [(0.0, CHROME_TOP), (1.0, (90, 90, 140))])
    d = ImageDraw.Draw(img)
    d.line([tetra[0], tetra[1]], fill=MAGENTA, width=3)
    d.line([tetra[0], tetra[2]], fill=CYAN, width=3)
    traveller(img, 560, 1640, 0.62, rim_l=(255, 150, 200),
              rim_r=CYAN, glow_col=(200, 90, 150))
    return finish(img, rng, "shot2")


def shot3(rng):
    """The sigil ignites above the traveller's raised palm."""
    img = vgrad(W, H, [(0.0, (6, 8, 34)), (0.55, (30, 20, 90)),
                        (1.0, (8, 4, 24))])
    nebula(img, rng, [(540, 500, 380, (50, 90, 170), 80),
                      (200, 1500, 300, (160, 50, 150), 60)])
    stars(img, rng, 500, 0, H)
    crystal(img, 180, 1920, 220, 420, (120, 230, 255), (30, 40, 110))
    crystal(img, 920, 1920, 260, 540, (255, 140, 220), (60, 20, 90))
    crystal(img, 330, 1920, 120, 260, (200, 240, 255), (40, 50, 120))
    traveller(img, 640, 1620, 1.25, rim_l=CYAN, rim_r=MAGENTA,
              arm=("raise", 150, -130), glow_col=(60, 140, 220))
    sigil(img, 890, 990, 200)
    # light spill from the sigil onto the hand
    def spill(d):
        d.ellipse([720, 820, 1060, 1160], fill=(120, 230, 255, 60))
    soft_glow(img, spill, 80)
    return finish(img, rng, "shot3")


def shot4(rng):
    """The portal: a swirling vortex opens before the traveller."""
    img = vgrad(W, H, [(0.0, (10, 4, 40)), (0.6, (70, 24, 120)),
                        (1.0, (12, 6, 30))])
    nebula(img, rng, [(540, 300, 320, (120, 50, 170), 70),
                      (180, 1400, 300, (40, 120, 180), 60)])
    stars(img, rng, 650, 0, H)
    cx, cy = 540, 880
    def vortex(d):
        for k in range(46):
            r = 70 + k * 13
            a0 = k * 17
            col = [CYAN, MAGENTA, GOLD, (180, 120, 255)][k % 4]
            d.arc([cx - r, cy - int(r * 1.25), cx + r, cy + int(r * 1.25)],
                  start=a0, end=a0 + 210, fill=col + (200,), width=11)
    soft_glow(img, vortex, 18)
    d = ImageDraw.Draw(img)
    for k in range(46):
        r = 70 + k * 13
        a0 = k * 17
        col = [CYAN, MAGENTA, GOLD, (180, 120, 255)][k % 4]
        d.arc([cx - r, cy - int(r * 1.25), cx + r, cy + int(r * 1.25)],
              start=a0, end=a0 + 210, fill=col, width=4)
    # bright core
    def core(d):
        d.ellipse([cx - 95, cy - 130, cx + 95, cy + 130],
                  fill=(255, 250, 235, 235))
    soft_glow(img, core, 50)
    d.ellipse([cx - 70, cy - 100, cx + 70, cy + 100], fill=(255, 252, 240))
    # floating stones around the portal
    for k in range(9):
        a = math.pi * (k * 40 + 12) / 180
        x = cx + int(430 * math.cos(a))
        y = cy + int(560 * math.sin(a))
        s = rng.randint(14, 34)
        pts = [(x, y - s), (x + s, y), (x, y + s), (x - s, y)]
        grad_poly(img, pts, [(0.0, CHROME_TOP), (1.0, (70, 70, 120))])
    ground(img, 1500, (26, 12, 48), (8, 4, 20), glow_col=(150, 90, 220))
    traveller(img, 540, 1700, 0.85, rim_l=(200, 160, 255),
              rim_r=GOLD, glow_col=(160, 100, 240))
    return finish(img, rng, "shot4")


def shot5(rng):
    """Inside the starway: a tunnel of light and chrome geometry."""
    img = vgrad(W, H, [(0.0, (6, 20, 50)), (0.5, (24, 40, 110)),
                        (1.0, (60, 16, 90))])
    cx, cy = 540, 860
    # receding tunnel rings
    layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(layer)
    for k in range(13, 0, -1):
        f = k / 13.0
        wdt = int(980 * f)
        hgt = int(1500 * f)
        col = (int(60 + 195 * (1 - f)), int(180 + 75 * (1 - f)),
               int(255 - 60 * f))
        d.rounded_rectangle([cx - wdt // 2, cy - hgt // 2,
                             cx + wdt // 2, cy + hgt // 2],
                            radius=int(120 * f), outline=col + (210,),
                            width=max(2, int(10 * f)))
    screen_paste(img, layer.filter(ImageFilter.GaussianBlur(2)))
    # radial streaks
    def streaks(d):
        for _ in range(60):
            a = rng.uniform(0, 2 * math.pi)
            r0 = rng.randint(90, 220)
            r1 = r0 + rng.randint(120, 420)
            col = rng.choice([CYAN, MAGENTA, CREAM, GOLD])
            d.line([cx + int(r0 * math.cos(a)), cy + int(r0 * math.sin(a)),
                    cx + int(r1 * math.cos(a)), cy + int(r1 * math.sin(a))],
                   fill=col + (rng.randint(60, 170),), width=3)
    soft_glow(img, streaks, 6)
    # bright centre
    def core(d):
        d.ellipse([cx - 120, cy - 120, cx + 120, cy + 120],
                  fill=(255, 250, 235, 230))
    soft_glow(img, core, 46)
    d = ImageDraw.Draw(img)
    d.ellipse([cx - 80, cy - 80, cx + 80, cy + 80], fill=(255, 252, 240))
    stars(img, rng, 350, 0, H)
    # floating chrome dodecahedron (stylised hexagon)
    hx, hy, hr = 330, 1250, 150
    hexpts = [(hx + int(hr * math.cos(math.pi * k / 3)),
               hy + int(hr * math.sin(math.pi * k / 3))) for k in range(6)]
    grad_poly(img, hexpts, [(0.0, CHROME_TOP), (0.5, (170, 150, 220)),
                            (1.0, (60, 50, 110))])
    d = ImageDraw.Draw(img)
    d.line([hexpts[0], hexpts[3]], fill=MAGENTA, width=3)
    d.line([hexpts[1], hexpts[4]], fill=CYAN, width=3)
    traveller(img, 700, 1560, 0.8, rim_l=CYAN, rim_r=GOLD,
              glow_col=(80, 180, 230))
    return finish(img, rng, "shot5")


def shot6(rng):
    """The crystal oracle: a giant luminous crystal formation."""
    img = vgrad(W, H, [(0.0, (8, 10, 44)), (0.55, (40, 30, 110)),
                        (1.0, (10, 6, 28))])
    nebula(img, rng, [(540, 260, 300, (90, 60, 170), 70),
                      (880, 1200, 280, (50, 140, 180), 60)])
    stars(img, rng, 480, 0, 1200)
    # god rays from above
    def rays(d):
        for x0, x1 in [(300, 420), (480, 560), (660, 780)]:
            d.polygon([(x0, 0), (x1, 0), (x1 + 180, 1500), (x0 - 60, 1500)],
                      fill=(190, 220, 255, 26))
    soft_glow(img, rays, 30)
    ground(img, 1420, (26, 20, 60), (8, 5, 22), glow_col=(120, 200, 255))
    horizon_streaks(img, rng, 1420)
    crystal(img, 540, 1500, 420, 1050, (190, 245, 255), (50, 70, 160))
    crystal(img, 300, 1500, 240, 640, (255, 160, 225), (70, 30, 100))
    crystal(img, 800, 1500, 260, 720, (140, 230, 255), (40, 60, 130))
    crystal(img, 120, 1500, 130, 380, (220, 240, 255), (50, 60, 120))
    crystal(img, 970, 1500, 140, 420, (255, 190, 140), (90, 50, 60))
    # glow pool at the crystal base
    def pool(d):
        d.ellipse([300, 1380, 780, 1560], fill=(140, 220, 255, 110))
    soft_glow(img, pool, 60)
    traveller(img, 540, 1760, 0.75, rim_l=CYAN, rim_r=(200, 220, 255),
              glow_col=(120, 190, 255))
    return finish(img, rng, "shot6")


def shot7(rng):
    """The transformation: the traveller bursts with light."""
    img = vgrad(W, H, [(0.0, (30, 8, 60)), (0.5, (120, 40, 130)),
                        (1.0, (20, 8, 40))])
    nebula(img, rng, [(250, 400, 320, (200, 80, 150), 90),
                      (850, 700, 300, (80, 120, 200), 80),
                      (540, 1500, 320, (230, 140, 80), 60)])
    stars(img, rng, 600, 0, H)
    cx, cy = 540, 1000
    # radial burst
    def burst(d):
        for k in range(36):
            a = math.pi * k / 18
            r1 = 120 + rng.randint(0, 60)
            r2 = r1 + rng.randint(300, 700)
            col = rng.choice([GOLD, CREAM, MAGENTA, CYAN])
            d.line([cx + int(r1 * math.cos(a)), cy + int(r1 * math.sin(a)),
                    cx + int(r2 * math.cos(a)), cy + int(r2 * math.sin(a))],
                   fill=col + (rng.randint(70, 150),), width=5)
    soft_glow(img, burst, 10)
    def core(d):
        d.ellipse([cx - 260, cy - 260, cx + 260, cy + 260],
                  fill=(255, 240, 200, 150))
    soft_glow(img, core, 70)
    # orbiting sigils
    for k, (ox, oy, rr) in enumerate([(290, 690, 115), (800, 740, 135),
                                      (710, 1360, 105)]):
        sigil(img, ox, oy, rr, core=GOLD if k % 2 else CYAN,
              outer=MAGENTA if k % 2 else (200, 160, 255))
    traveller(img, 540, 1560, 1.05, rim_l=GOLD, rim_r=CREAM,
              arm=("raise", 190, -330), glow_col=(255, 200, 110))
    return finish(img, rng, "shot7")


def shot8(rng):
    """Remembered: the same arrival, now the traveller holds the light."""
    img = vgrad(W, H, [(0.0, (10, 6, 38)), (0.45, (70, 30, 120)),
                        (0.68, (190, 90, 130)), (0.78, (255, 180, 110)),
                        (1.0, (20, 10, 38))])
    nebula(img, rng, [(220, 420, 320, (150, 50, 170), 90),
                      (880, 900, 300, (40, 120, 190), 80),
                      (540, 240, 260, (90, 40, 150), 70)])
    stars(img, rng, 700, 0, 1350)
    planet(img, 780, 430, 215,
           [(235, 170, 140), (200, 120, 120), (240, 200, 160),
            (170, 100, 130), (250, 215, 180)])
    ground(img, 1400, (40, 20, 60), (10, 5, 24), glow_col=(255, 180, 110))
    horizon_streaks(img, rng, 1400)
    monolith(img, 110, 1420, 150, 620, lean=18)
    monolith(img, 985, 1420, 130, 520, lean=-14)
    # the orb the traveller now holds in the raised hand
    ox, oy = 820, 800
    def orb(d):
        d.ellipse([ox - 110, oy - 110, ox + 110, oy + 110],
                  fill=(255, 240, 190, 200))
    soft_glow(img, orb, 60)
    d = ImageDraw.Draw(img)
    d.ellipse([ox - 62, oy - 62, ox + 62, oy + 62], fill=(255, 250, 230))
    d.ellipse([ox - 30, oy - 38, ox + 6, oy - 2], fill=(255, 255, 255))
    traveller(img, 540, 1580, 1.15, rim_l=GOLD, rim_r=MAGENTA,
              arm=("raise", 190, -330), glow_col=(255, 190, 120))
    # faint sigil in the sky above, echoing shot 3
    sigil(img, 300, 620, 110, core=GOLD, outer=(220, 170, 255))
    # end title
    title_font = load_font(96, bold=True)
    sub_font = load_font(36, bold=False)
    title_layer = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    td = ImageDraw.Draw(title_layer)
    draw_spaced(td, 540, 1690, "ASTRAL AGE", title_font, (255, 244, 214),
                spacing=14)
    draw_spaced(td, 540, 1800, "EPISODE ONE · THE FIRST SIGIL", sub_font,
                (255, 205, 140), spacing=6)
    screen_paste(img, title_layer.filter(ImageFilter.GaussianBlur(1.2)))
    return finish(img, rng, "shot8")


def load_font(size, bold=False):
    cands = (glob.glob("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf")
             if bold else
             glob.glob("/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"))
    if cands:
        return ImageFont.truetype(cands[0], size)
    return ImageFont.load_default()


def draw_spaced(d, cx, y, text, font, fill, spacing=0):
    widths = []
    total = 0
    for ch in text:
        w = d.textlength(ch, font=font)
        widths.append(w)
        total += w
    total += spacing * (len(text) - 1)
    x = cx - total / 2
    for ch, w in zip(text, widths):
        d.text((x, y), ch, font=font, fill=fill + (255,))
        x += w + spacing


SHOTS = [shot1, shot2, shot3, shot4, shot5, shot6, shot7, shot8]


# ---------------------------------------------------------------- audio
def note_freq(midi):
    return 440.0 * 2.0 ** ((midi - 69) / 12.0)


def synth_audio(path):
    """Original 60 s synth-pad: Am9 - Fmaj7 - Cmaj7 - G6, with a
    pentatonic sparkle arpeggio. Pure numpy + stdlib wave."""
    t = np.arange(int(DURATION * SR), dtype=np.float64) / SR
    mix = np.zeros_like(t)
    chords = [
        (0.0, [45, 48, 52, 55, 59]),    # Am9: A2 C3 E3 G3 B3
        (15.0, [41, 45, 48, 52]),       # Fmaj7: F2 A2 C3 E3
        (30.0, [48, 52, 55, 59]),       # Cmaj7: C3 E3 G3 B3
        (45.0, [43, 47, 50, 52]),       # G6: G2 B2 D3 E3
    ]
    for start, midis in chords:
        # 3 s crossfade in/out around each 15 s block
        env = np.clip((t - start) / 3.0, 0, 1) * \
            np.clip((start + 15.0 - t) / 3.0, 0, 1)
        env = env ** 1.5
        for m in midis:
            f = note_freq(m)
            for det in (-0.0015, 0.0, 0.0015):
                lfo = 1.0 + 0.18 * np.sin(2 * np.pi * 0.07 * t +
                                         m * 0.7)
                mix += (0.055 * env * lfo *
                        np.sin(2 * np.pi * f * (1 + det) * t))
            # shimmer octave, quiet
            mix += 0.012 * env * np.sin(2 * np.pi * f * 2.0 * t +
                                        0.4 * np.sin(2 * np.pi * 0.11 * t))
        # warm sub on the chord root
        mix += 0.10 * env * np.sin(2 * np.pi * note_freq(midis[0] - 12) * t)
    # pentatonic sparkle arpeggio, seeded pattern
    rng = random.Random(1986)
    penta = [69, 72, 74, 76, 79, 81, 84]
    note_t = 2.0
    pan_l = np.zeros_like(t)
    pan_r = np.zeros_like(t)
    idx = 0
    while note_t < DURATION - 1.0:
        m = penta[rng.randrange(len(penta))]
        f = note_freq(m)
        decay = np.exp(-(t - note_t) * 1.1) * (t >= note_t)
        tone = 0.11 * decay * np.sin(2 * np.pi * f * t)
        if idx % 2 == 0:
            pan_l += tone * 0.8
            pan_r += tone * 0.45
        else:
            pan_l += tone * 0.45
            pan_r += tone * 0.8
        note_t += rng.choice([1.25, 1.25, 1.5, 2.0])
        idx += 1
    # gentle stereo width on the pad: slow opposite phase drift
    drift = 0.5 + 0.5 * np.sin(2 * np.pi * 0.05 * t)
    left = mix * (0.85 + 0.15 * drift) + pan_l
    right = mix * (0.85 + 0.15 * (1 - drift)) + pan_r
    stereo = np.stack([left, right], axis=1)
    stereo = np.tanh(stereo * 1.6)
    peak = np.max(np.abs(stereo))
    stereo = (stereo / peak * 0.82 * 32767).astype(np.int16)
    with wave.open(path, "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(SR)
        wf.writeframes(stereo.tobytes())
    return path


# ---------------------------------------------------------------- ffmpeg
def run(cmd, **kw):
    print("+", " ".join(cmd))
    subprocess.run(cmd, check=True, **kw)


def render_frames():
    os.makedirs(FRAMES, exist_ok=True)
    for i, fn in enumerate(SHOTS):
        rng = random.Random(7000 + i)
        img = fn(rng)
        p = os.path.join(FRAMES, "shot-%d.png" % i)
        img.save(p)
        print("frame", p, img.size)


def build_segments():
    os.makedirs(SEGS, exist_ok=True)
    for i in range(N_SHOTS):
        src = os.path.join(FRAMES, "shot-%d.png" % i)
        seg = os.path.join(SEGS, "seg-%d.mp4" % i)
        if i % 2 == 0:
            z = "min(1.108,1.0+0.0006*on)"
        else:
            z = "max(1.0,1.108-0.0006*on)"
        vf = ("zoompan=z='%s':x='iw/2-(iw/zoom/2)':y='ih/2-(ih/zoom/2)'"
              ":d=180:s=1080x1920:fps=24" % z)
        run(["ffmpeg", "-y", "-v", "error", "-loop", "1", "-i", src,
             "-vf", vf, "-frames:v", "180", "-c:v", "libx264",
             "-pix_fmt", "yuv420p", "-r", "24", seg])


def assemble_video():
    audio = os.path.join(HERE, "audio.wav")
    synth_audio(audio)
    lst = os.path.join(HERE, "concat.txt")
    with open(lst, "w") as fh:
        for i in range(N_SHOTS):
            fh.write("file '%s'\n" % os.path.join(SEGS, "seg-%d.mp4" % i))
    video = os.path.join(HERE, "video.mp4")
    run(["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0",
         "-i", lst, "-i", audio,
         "-vf", "fade=t=in:st=0:d=1,fade=t=out:st=58.5:d=1.5",
         "-c:v", "libx264", "-preset", "medium", "-crf", "21",
         "-pix_fmt", "yuv420p", "-r", "24",
         "-c:a", "aac", "-b:a", "160k", "-t", "60",
         "-movflags", "+faststart", video])
    return video


def make_sheet(video):
    """The sheet, with the exact commands from the competition rules."""
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format=duration",
         "-of", "csv=p=0", video], check=True, capture_output=True,
        text=True)
    dur = float(probe.stdout.strip())
    print("video duration:", dur)
    for i in range(8):
        t = (i + 0.5) * dur / 8.0
        run(["ffmpeg", "-v", "error", "-y", "-ss", "%.3f" % t, "-i", video,
             "-frames:v", "1", "-vf",
             "scale=248:441:force_original_aspect_ratio=decrease,"
             "pad=248:441:(ow-iw)/2:(oh-ih)/2:black",
             os.path.join(HERE, "still-%d.png" % i)])
    sheet = os.path.join(HERE, "keyframes.jpg")
    quality = 3
    run(["ffmpeg", "-v", "error", "-y", "-i",
         os.path.join(HERE, "still-%d.png"),
         "-vf", "tile=4x2:padding=4:color=black", "-frames:v", "1",
         "-q:v", str(quality), sheet])
    size = os.path.getsize(sheet)
    print("keyframes.jpg bytes:", size)
    if size > 1048576:
        run(["ffmpeg", "-v", "error", "-y", "-i",
             os.path.join(HERE, "still-%d.png"),
             "-vf", "tile=4x2:padding=4:color=black", "-frames:v", "1",
             "-q:v", "8", sheet])
        print("re-encoded at q8, bytes:", os.path.getsize(sheet))
    return sheet


def verify(video, sheet):
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries",
         "stream=codec_type,codec_name,width,height",
         "-show_entries", "format=duration", "-of", "json", video],
        check=True, capture_output=True, text=True)
    print(probe.stdout)
    im = Image.open(sheet)
    print("sheet:", im.size, os.path.getsize(sheet), "bytes")


def main():
    render_frames()
    build_segments()
    video = assemble_video()
    sheet = make_sheet(video)
    verify(video, sheet)
    print("DONE", video, sheet)


if __name__ == "__main__":
    main()
