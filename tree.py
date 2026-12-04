"""A 3D ASCII Christmas tree that builds itself, in the terminal or as a video.

    python tree.py                                   # play in the terminal (Ctrl-C to quit)
    python tree.py --record tree.mp4                 # 1080 x 1920 video, 16 s (needs ffmpeg)
    python tree.py --still 14 tree.png               # one frame as a PNG
    python tree.py --logo --footer showoffer.tech    # the ShowOffer mark and a name under the tree

A turning tree in true colour, drawn from about 20 000 shaded 3D points with a depth buffer. It
builds itself in this order: the tiers grow from the bottom with a bright growth front, the snowy
floor, a gold tinsel spiral, a string of lights that chase and colour the needles around them,
shiny baubles that pop in, gifts that drop and bounce, a star with turning rays, falling snow in
two depth layers, a big title that a shine sweeps across, and an optional mark and name in ASCII
under the tree. The video adds a bloom glow around every light.

Made by ShowOffer (https://showoffer.tech). MIT licence. How to change it: AGENTS.md.
"""
import argparse, math, os, subprocess, sys, time

import numpy as np

TAU = 2 * math.pi
HERE = os.path.dirname(os.path.abspath(__file__))
# Bundled fonts (SIL OFL 1.1, see fonts/), then common system fonts, then Pillow's own.
MONO = [os.path.join(HERE, 'fonts', 'JetBrainsMono.woff2'), '/System/Library/Fonts/Menlo.ttc',
        '/usr/share/fonts/truetype/dejavu/DejaVuSansMono-Bold.ttf', 'C:/Windows/Fonts/consolab.ttf']
SANS = [os.path.join(HERE, 'fonts', 'InterTight.woff2'), '/System/Library/Fonts/Helvetica.ttc',
        '/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf', 'C:/Windows/Fonts/arialbd.ttf']

# Timeline, seconds.
T_TREE, T_FLOOR, T_TINSEL, T_LIGHTS = 0.2, 1.9, 2.6, 3.4
T_BAUBLES, T_GIFTS, T_STAR, T_TEXT = 4.8, 7.4, 8.9, 9.8
T_BRAND = 11.4  # the mark and the footer name under the tree
LOOP = 24.0  # the terminal starts the build again after this

# Point groups and their character ramps, dark to bright.
NEEDLE, FLOOR, TINSEL, BULB, BAUBLE, PAPER, RIBBON, TRUNK = range(8)
RAMPS = [':;+*xX#%@', '.-:=~', '-~=', 'oO@', '.oO0@', '.:=#', '+%', ':|#']
GAIN = np.array([2.3, 1.4, 1.2, 1.0, 1.25, 2.0, 1.6, 3.0])
STATIC, POP, DROP = range(3)

# Charset: printable ASCII, index = ord(c) - 32, 0 = empty cell.
RAMP_LEN = np.array([len(r) for r in RAMPS])
RAMP_IDX = np.zeros((len(RAMPS), RAMP_LEN.max()), int)
for _g, _r in enumerate(RAMPS):
    RAMP_IDX[_g, :len(_r)] = [ord(c) - 32 for c in _r]

LIGHT = np.array([-0.25, 0.5, 0.83]) / np.linalg.norm([-0.25, 0.5, 0.83])
HALF = (LIGHT + [0, 0, 1]) / np.linalg.norm(LIGHT + [0, 0, 1])
TILT = 0.27   # camera looks down, radians
TREE_H = 1.35  # tree top; the base is at y 0.1
DIST = 6.0    # perspective distance

BULB_COLORS = np.array([[1.0, 0.25, 0.2], [1.0, 0.78, 0.25], [0.3, 0.55, 1.0],
                        [1.0, 0.45, 0.75], [0.55, 1.0, 0.5], [1.0, 0.95, 0.85]])
BAUBLE_COLORS = np.array([[0.85, 0.08, 0.12], [0.95, 0.7, 0.15], [0.15, 0.32, 0.95],
                          [0.6, 0.2, 0.85], [0.1, 0.7, 0.75], [0.95, 0.38, 0.6]])
GIFTS = [([0.8, 0.1, 0.12], [1.0, 0.82, 0.3]), ([0.1, 0.5, 0.2], [0.9, 0.1, 0.15]),
         ([0.15, 0.3, 0.85], [0.95, 0.95, 1.0]), ([0.55, 0.2, 0.75], [1.0, 0.82, 0.3]),
         ([0.95, 0.7, 0.15], [0.8, 0.1, 0.12])]


def ease_out_back(k):
    c1 = 1.70158
    return 1 + (c1 + 1) * (k - 1) ** 3 + c1 * (k - 1) ** 2


def ease_out_bounce(k):
    n, d = 7.5625, 2.75
    a = n * k * k
    b = n * (k - 1.5 / d) ** 2 + 0.75
    c = n * (k - 2.25 / d) ** 2 + 0.9375
    e = n * (k - 2.625 / d) ** 2 + 0.984375
    return np.where(k < 1 / d, a, np.where(k < 2 / d, b, np.where(k < 2.5 / d, c, e)))


def unit(v):
    return v / np.maximum(np.linalg.norm(v, axis=-1, keepdims=True), 1e-9)


def envelope(y):
    """Tree radius at height y (tree from y 0.1 to TREE_H)."""
    return 0.47 * np.clip(1 - (y - 0.1) / (TREE_H - 0.05), 0, 1)


def bulb_light(s, t0, t):
    """Brightness of the lights: switched on along the string, then a chase runs up it."""
    on = np.clip((t - t0) / 0.3, 0, 1)
    chase = (0.5 + 0.5 * np.sin(t * 4.5 - s * 38)) ** 2
    return on * (0.3 + 0.9 * chase)


class Scene:
    def __init__(self, seed=7):
        rng = np.random.default_rng(seed)
        parts = []

        def add(pos, nrm, col, grp, t0, anim=STATIC, ctr=None, shiny=0.0, ph=None):
            n = len(pos)
            parts.append(dict(
                pos=pos, nrm=unit(np.broadcast_to(nrm, (n, 3)).astype(float)),
                col=np.broadcast_to(col, (n, 3)).astype(float), grp=np.full(n, grp),
                t0=np.broadcast_to(t0, (n,)).astype(float), anim=np.full(n, anim),
                ctr=pos.copy() if ctr is None else np.broadcast_to(ctr, (n, 3)).astype(float),
                shiny=np.full(n, shiny), ph=rng.random(n) if ph is None else np.broadcast_to(ph, (n,)).astype(float)))

        # Tree: seven drooping tiers, points thick near the surface, branch clumps around.
        edges = np.linspace(0.1, TREE_H - 0.05, 9)
        for k in range(8):
            yb, yt = edges[k] - 0.035, edges[k + 1] + 0.03
            rb, rt = envelope(edges[k]) * 1.1, envelope(yt) * 0.55
            n = int(4200 * rb / 0.52 + 400)
            u, th = rng.random(n), rng.random(n) * TAU
            clump = 1 + 0.11 * np.sin(th * 11 + k * 1.7) + 0.05 * np.sin(th * 23 + k * 4.1)
            depth = 1 - 0.5 * rng.random(n) ** 2.5
            r = (rb + (rt - rb) * u) * clump * depth
            y = yb + u * (yt - yb) - 0.06 * (r / rb) ** 2 * (1 - u)
            pos = np.stack([r * np.cos(th), y, r * np.sin(th)], 1)
            slope = (rb - rt) / (yt - yb)
            nrm = np.stack([np.cos(th), np.full(n, 0.35 + 0.3 * slope), np.sin(th)], 1)
            g = rng.random(n)[:, None]
            col = (np.array([0.06, 0.34, 0.1]) * (1 - g) + np.array([0.3, 0.8, 0.28]) * g)
            col *= (0.6 + 0.4 * depth)[:, None]
            snow = (rng.random(n) < 0.07) & (depth > 0.88)
            col[snow] = [0.82, 0.88, 0.97]
            t0 = T_TREE + 1.6 * (y - 0.05) / TREE_H + rng.random(n) * 0.12
            add(pos, nrm, col, NEEDLE, t0)

        # Trunk.
        n = 500
        th, y = rng.random(n) * TAU, rng.random(n) * 0.15
        add(np.stack([0.055 * np.cos(th), y, 0.055 * np.sin(th)], 1),
            np.stack([np.cos(th), np.zeros(n), np.sin(th)], 1), [0.38, 0.22, 0.1], TRUNK, T_TREE)

        # Snowy floor, growing outwards.
        n = 6000
        r, th = 0.66 * np.sqrt(rng.random(n)), rng.random(n) * TAU
        pos = np.stack([r * np.cos(th), 0.006 * rng.normal(size=n), r * np.sin(th)], 1)
        col = np.array([0.72, 0.8, 0.96]) * (0.75 + 0.25 * rng.random(n))[:, None]
        add(pos, [0, 1, 0], col, FLOOR, T_FLOOR + 0.6 * r / 0.66)

        # Gold tinsel spiral.
        n = 1500
        s = np.linspace(0, 1, n)
        y = 0.13 + (TREE_H - 0.2) * s
        th = TAU * 4.6 * s
        r = envelope(y) * 1.04 + 0.012 + 0.004 * rng.normal(size=n)
        y = y + 0.015 * np.sin(th * 3)
        pos = np.stack([r * np.cos(th), y, r * np.sin(th)], 1)
        add(pos, np.stack([np.cos(th), np.full(n, 0.4), np.sin(th)], 1), [1.0, 0.78, 0.26],
            TINSEL, T_TINSEL + 1.7 * s)

        # String of lights: a second spiral, each bulb a small clump of points.
        nb = 76
        s = np.linspace(0.02, 0.98, nb)
        y = 0.12 + (TREE_H - 0.17) * s
        th = TAU * 3.8 * s + math.pi
        r = envelope(y) * 1.05 + 0.022
        self.bulb_pos = np.stack([r * np.cos(th), y, r * np.sin(th)], 1)
        self.bulb_col = BULB_COLORS[np.arange(nb) % len(BULB_COLORS)]
        self.bulb_s = s
        self.bulb_t0 = T_LIGHTS + 1.4 * s
        for i in range(nb):
            p = self.bulb_pos[i] + rng.normal(scale=0.006, size=(5, 3))
            add(p, unit(self.bulb_pos[i] * [1, 0, 1] + [0, 0.3, 0]), self.bulb_col[i], BULB,
                self.bulb_t0[i], ph=s[i])

        # Baubles: lit spheres on the surface, popping in one by one.
        centres = []
        for _ in range(4000):
            if len(centres) == 24:
                break
            span = TREE_H - 0.36
            y = 0.16 + span * (1 - math.sqrt(rng.random()))  # even over the surface: more low down
            th = rng.random() * TAU
            rad = 0.038 - 0.014 * (y - 0.16) / span
            r = envelope(y) * 1.0 + rad * 0.5
            c = np.array([r * math.cos(th), y, r * math.sin(th)])
            if all(np.linalg.norm(c - o[0]) > 0.16 for o in centres):
                centres.append((c, rad))
        k = np.arange(120) + 0.5
        phi, the = np.arccos(1 - 2 * k / 120), math.pi * (1 + 5 ** 0.5) * k
        sphere = np.stack([np.cos(the) * np.sin(phi), np.cos(phi), np.sin(the) * np.sin(phi)], 1)
        for j, i in enumerate(rng.permutation(len(centres))):
            c, rad = centres[i]
            add(c + sphere * rad, sphere, BAUBLE_COLORS[i % len(BAUBLE_COLORS)], BAUBLE,
                T_BAUBLES + 0.08 * j, POP, c, shiny=1.0)

        # Gifts around the tree, dropping in and bouncing.
        for i, (paper, ribbon) in enumerate(GIFTS):
            a = TAU * i / len(GIFTS) + 0.4 + 0.2 * rng.random()
            w, d, h = 0.12 + 0.04 * rng.random(), 0.12 + 0.04 * rng.random(), 0.09 + 0.05 * rng.random()
            yaw = rng.random() * TAU
            centre = np.array([0.55 * math.cos(a), 0, 0.55 * math.sin(a)])
            pts, nrms, rib = [], [], []
            for face in range(5):
                gu, gv = np.meshgrid(np.linspace(-0.5, 0.5, 13), np.linspace(-0.5, 0.5, 11))
                gu, gv = gu.ravel(), gv.ravel()
                if face == 0:
                    p = np.stack([gu * w, np.full_like(gu, h), gv * d], 1)
                    nn, rb = [0, 1, 0], (abs(gu) < 0.12) | (abs(gv) < 0.12)
                elif face < 3:
                    sx = 1 if face == 1 else -1
                    p = np.stack([np.full_like(gu, sx * w / 2), (gv + 0.5) * h, gu * d], 1)
                    nn, rb = [sx, 0, 0], abs(gu) < 0.12
                else:
                    sz = 1 if face == 3 else -1
                    p = np.stack([gu * w, (gv + 0.5) * h, np.full_like(gu, sz * d / 2)], 1)
                    nn, rb = [0, 0, sz], abs(gu) < 0.12
                pts.append(p)
                nrms.append(np.broadcast_to(nn, p.shape))
                rib.append(rb)
            bow_t = np.linspace(0, TAU, 40)
            bow = np.stack([0.025 * np.cos(bow_t) * np.sign(np.sin(bow_t)), h + 0.018 + 0.015 * np.abs(np.sin(bow_t)),
                            0.008 * np.sin(bow_t)], 1)
            pts.append(bow)
            nrms.append(np.broadcast_to([0, 1, 0.5], bow.shape))
            rib.append(np.ones(len(bow), bool))
            p, nn, rb = np.concatenate(pts), np.concatenate(nrms), np.concatenate(rib)
            cy, sy = math.cos(yaw), math.sin(yaw)
            rot = np.array([[cy, 0, -sy], [0, 1, 0], [sy, 0, cy]])
            p, nn = p @ rot.T + centre, nn @ rot.T
            t0 = T_GIFTS + 0.28 * i
            add(p[~rb], nn[~rb], paper, PAPER, t0, DROP, centre)
            add(p[rb], nn[rb], ribbon, RIBBON, t0, DROP, centre, shiny=0.5)

        for key in parts[0]:
            setattr(self, key, np.concatenate([p[key] for p in parts]))
        rng2 = np.random.default_rng(seed + 1)
        ns = 340
        self.snow = dict(u=rng2.random(ns), v=rng2.random(ns), d=0.2 + 0.8 * rng2.random(ns) ** 1.5,
                         ph=rng2.random(ns) * TAU)


class Layout:
    def __init__(self, cols, rows, asp, title, footer, safe=(0.0, 0.0), logo=False):
        """`safe`: shares of the rows at the top and bottom that the app covers (vertical video)."""
        self.C, self.R, self.asp = cols, rows, asp
        limit_top, limit_bottom = round(rows * safe[0]), rows - round(rows * safe[1])
        self.title_mask, top = None, max(1, round(rows * 0.035))  # the title may sit in the top band
        if title and rows >= 36:
            self.title_mask = title_mask(title, cols, max(4, rows // 12))
        self.title_top = top
        below = top + (len(self.title_mask) + 2 if self.title_mask is not None else 0)
        self.footer, self.brand = footer, None
        self.footer_row = min(limit_bottom - 1, rows - max(2, round(rows * 0.05)))
        # The tree reaches UP world units above its pivot (star and rays) and DOWN below it (the
        # near edge of the floor, seen from above), both with some perspective.
        up, down = 0.82, 0.9

        def fit(bottom):
            h = bottom - below
            S = min(cols / 1.42, h / ((up + down) * asp))
            return S, below + up * S * asp + (h - (up + down) * S * asp) / 2

        # The tree is as large as without a footer; the footer goes under it.
        # In a video the tree reaches into the bottom band, and the name always gets its rows under
        # it (7 for the pixel font, 3 around it), so the tree has the same size with or without one.
        reserve = 10 if safe[1] > 0 else 0
        self.S, self.cy = fit(rows - max(1, round(rows * 0.03)) - reserve - 1 if reserve else limit_bottom - 1)
        self.cx = cols / 2
        brand = None
        if (footer or logo) and rows >= 36:
            # The mark (an open ring with an accent quarter) beside the name in a 5 x 7 pixel
            # font, one character per pixel. Either can be left out.
            mask = pixel_mask(footer)
            if mask.shape[1] + (2 * (len(mask) / 2 + 0.3) / asp + 3 if logo else 0) > cols:
                mask = pixel_mask(footer, bold=False)   # long names: single-column strokes
            h = len(mask)
            ring = h / 2 + 0.3                     # outer radius, in rows
            ring_w = 2 * ring / asp if logo else 0
            gap = max(2, round(ring_w * 0.25)) if logo and footer else 0
            if ring_w + gap + mask.shape[1] <= cols:  # else: the plain footer line
                brand = (mask, h, ring, ring_w, gap)
        if brand is not None:
            mask, h, ring, ring_w, gap = brand
            top = math.ceil(self.cy + down * self.S * asp) + 2   # two rows under the floor
            if top + h > rows - 1:
                # No room under the full-size tree (a small terminal): make the tree smaller.
                top = rows - max(1, round(rows * 0.03)) - h
                self.S, self.cy = fit(top - 3)
            left = (cols - (ring_w + gap + mask.shape[1])) / 2
            self.brand = dict(mask=mask, top=top, text_left=round(left + ring_w + gap),
                              ring=(left + ring_w / 2, top + (h - 1) / 2, ring) if logo else None)
        elif footer:
            self.S, self.cy = fit(self.footer_row - 2)


def load_font(paths, size, weight):
    from PIL import ImageFont
    for p in paths:
        if os.path.exists(p):
            f = ImageFont.truetype(p, size)
            try:
                f.set_variation_by_axes([weight])
            except (OSError, AttributeError):
                pass
            return f
    return ImageFont.load_default(size)


PIXEL_FONT = {  # 5 x 7, rows top to bottom, '#' = one character cell; capitals use the small letters
    'a': ['.....', '.....', '.###.', '....#', '.####', '#...#', '.####'],
    'b': ['#....', '#....', '####.', '#...#', '#...#', '#...#', '####.'],
    'c': ['.....', '.....', '.###.', '#....', '#....', '#...#', '.###.'],
    'd': ['....#', '....#', '.####', '#...#', '#...#', '#...#', '.####'],
    'e': ['.....', '.....', '.###.', '#...#', '#####', '#....', '.###.'],
    'f': ['..##.', '.#...', '####.', '.#...', '.#...', '.#...', '.#...'],
    'g': ['.....', '.####', '#...#', '#...#', '.####', '....#', '.###.'],
    'h': ['#....', '#....', '#.##.', '##..#', '#...#', '#...#', '#...#'],
    'i': ['..#..', '.....', '.##..', '..#..', '..#..', '..#..', '.###.'],
    'j': ['...#.', '.....', '..##.', '...#.', '...#.', '#..#.', '.##..'],
    'k': ['#....', '#....', '#..#.', '#.#..', '##...', '#.#..', '#..#.'],
    'l': ['.##..', '..#..', '..#..', '..#..', '..#..', '..#..', '.###.'],
    'm': ['.....', '.....', '##.#.', '#.#.#', '#.#.#', '#.#.#', '#...#'],
    'n': ['.....', '.....', '#.##.', '##..#', '#...#', '#...#', '#...#'],
    'o': ['.....', '.....', '.###.', '#...#', '#...#', '#...#', '.###.'],
    'p': ['.....', '####.', '#...#', '#...#', '####.', '#....', '#....'],
    'q': ['.....', '.####', '#...#', '#...#', '.####', '....#', '....#'],
    'r': ['.....', '.....', '#.##.', '##..#', '#....', '#....', '#....'],
    's': ['.....', '.....', '.####', '#....', '.###.', '....#', '####.'],
    't': ['.#...', '.#...', '####.', '.#...', '.#...', '.#..#', '..##.'],
    'u': ['.....', '.....', '#...#', '#...#', '#...#', '#..##', '.##.#'],
    'v': ['.....', '.....', '#...#', '#...#', '#...#', '.#.#.', '..#..'],
    'w': ['.....', '.....', '#...#', '#...#', '#.#.#', '#.#.#', '.#.#.'],
    'x': ['.....', '.....', '#...#', '.#.#.', '..#..', '.#.#.', '#...#'],
    'y': ['.....', '#...#', '#...#', '#...#', '.####', '....#', '.###.'],
    'z': ['.....', '.....', '#####', '...#.', '..#..', '.#...', '#####'],
    '0': ['.###.', '#...#', '#..##', '#.#.#', '##..#', '#...#', '.###.'],
    '1': ['..#..', '.##..', '..#..', '..#..', '..#..', '..#..', '.###.'],
    '2': ['.###.', '#...#', '....#', '...#.', '..#..', '.#...', '#####'],
    '3': ['####.', '....#', '....#', '.###.', '....#', '....#', '####.'],
    '4': ['...#.', '..##.', '.#.#.', '#..#.', '#####', '...#.', '...#.'],
    '5': ['#####', '#....', '####.', '....#', '....#', '#...#', '.###.'],
    '6': ['..##.', '.#...', '#....', '####.', '#...#', '#...#', '.###.'],
    '7': ['#####', '....#', '...#.', '..#..', '.#...', '.#...', '.#...'],
    '8': ['.###.', '#...#', '#...#', '.###.', '#...#', '#...#', '.###.'],
    '9': ['.###.', '#...#', '#...#', '.####', '....#', '...#.', '.##..'],
    '.': ['.....', '.....', '.....', '.....', '.....', '.##..', '.##..'],
    ',': ['.....', '.....', '.....', '.....', '.##..', '..#..', '.#...'],
    '-': ['.....', '.....', '.....', '#####', '.....', '.....', '.....'],
    '_': ['.....', '.....', '.....', '.....', '.....', '.....', '#####'],
    '/': ['....#', '....#', '...#.', '..#..', '.#...', '#....', '#....'],
    ':': ['.....', '.##..', '.##..', '.....', '.##..', '.##..', '.....'],
    '!': ['..#..', '..#..', '..#..', '..#..', '..#..', '.....', '..#..'],
    '?': ['.###.', '#...#', '....#', '...#.', '..#..', '.....', '..#..'],
    '@': ['.###.', '#...#', '#.###', '#.#.#', '#.###', '#....', '.####'],
    '#': ['.#.#.', '.#.#.', '#####', '.#.#.', '#####', '.#.#.', '.#.#.'],
    '+': ['.....', '..#..', '..#..', '#####', '..#..', '..#..', '.....'],
    "'": ['..#..', '..#..', '.#...', '.....', '.....', '.....', '.....'],
    ' ': ['.....'] * 7,
}


def pixel_mask(text, bold=True):
    """Text in PIXEL_FONT as a mask, one column of space between letters. With `bold` each stroke
    is two columns wide (1 = the font's pixel, 0.8 = the copy beside it), as the cells are twice as
    tall as they are wide."""
    cols = [np.zeros((7, 0))]
    for i, ch in enumerate(text.lower()):
        glyph = np.array([[1.0 if p == '#' else 0.0 for p in row] for row in PIXEL_FONT.get(ch, PIXEL_FONT[' '])])
        if bold:
            wide = np.zeros((7, 6))
            wide[:, 1:] = glyph * 0.8
            wide[:, :5] = np.maximum(wide[:, :5], glyph)
            glyph = wide
        if i:
            cols.append(np.zeros((7, 1)))
        cols.append(glyph)
    return np.concatenate(cols, 1)


def fit_size(texts, cols, max_rows, frac=0.9, weight=900):
    """One font size for every line: each fits `frac` of the width and `max_rows` rows."""
    target = int(cols * frac) * 4
    f = load_font(SANS, 200, weight)
    size = min(int(200 * target / (f.getbbox(t)[2] - f.getbbox(t)[0])) for t in texts)
    f = load_font(SANS, size, weight)
    rows = max(round((f.getbbox(t)[3] - f.getbbox(t)[1]) / 8) for t in texts)
    return int(size * max_rows / rows) if rows > max_rows else size


def text_mask(text, cols, size, weight=900):
    """Big text as a coverage mask, one value per character cell (cells are twice as tall as wide)."""
    from PIL import Image, ImageDraw
    f = load_font(SANS, size, weight)
    b = f.getbbox(text)
    rows = max(1, round((b[3] - b[1]) / 8))
    img = Image.new('L', (cols * 4, rows * 8 + 8), 0)
    ImageDraw.Draw(img).text(((cols * 4 - (b[2] - b[0])) / 2 - b[0], (rows * 8 + 8 - (b[3] - b[1])) / 2 - b[1]),
                             text, font=f, fill=255)
    return np.asarray(img.resize((cols, rows + 1), Image.BOX), float) / 255


def title_mask(text, cols, max_rows):
    """The title on one line, or on two lines with one letter size when one line would make the
    letters too small to read (a long title such as MERRY CHRISTMAS)."""
    size = fit_size([text], cols, max_rows)
    one = text_mask(text, cols, size)
    words = text.split()
    if len(one) - 1 >= 0.7 * max_rows or len(words) < 2:
        return one
    k = min(range(1, len(words)), key=lambda i: max(len(' '.join(words[:i])), len(' '.join(words[i:]))))
    lines = [' '.join(words[:k]), ' '.join(words[k:])]
    size = fit_size(lines, cols, max_rows)
    first, second = (text_mask(line, cols, size) for line in lines)
    return np.concatenate([first, np.zeros((1, cols)), second])  # one empty row between


def render(sc, lay, t):
    """One frame: char index, RGB 0..1 and glow per cell, each of shape (R*C, ...)."""
    C, R, asp, S = lay.C, lay.R, lay.asp, lay.S
    chars = np.zeros(R * C, int)
    color = np.zeros((R * C, 3))
    emit = np.zeros(R * C)

    vis = t >= sc.t0
    pos, nrm, base = sc.pos[vis].copy(), sc.nrm[vis], sc.col[vis]
    grp, t0, anim, ctr, shiny, ph = sc.grp[vis], sc.t0[vis], sc.anim[vis], sc.ctr[vis], sc.shiny[vis], sc.ph[vis]
    m = anim == POP
    if m.any():
        k = ease_out_back(np.clip((t - t0[m]) / 0.45, 0, 1))
        pos[m] = ctr[m] + (pos[m] - ctr[m]) * k[:, None]
    m = anim == DROP
    if m.any():
        pos[m, 1] += (1 - ease_out_bounce(np.clip((t - t0[m]) / 0.8, 0, 1))) * 0.95

    # Coloured light from the bulbs onto everything near them.
    bl = bulb_light(sc.bulb_s, sc.bulb_t0, t)
    on = bl > 0.01
    glow = np.zeros_like(pos)
    if on.any():
        d2 = ((pos[:, None, :] - sc.bulb_pos[None, on, :]) ** 2).sum(-1)
        glow = (np.exp(-d2 / (2 * 0.04 ** 2)) * bl[on]) @ sc.bulb_col[on]

    # Camera: turn around the trunk, look down a little.
    a = 0.6 + 0.42 * t
    ca, sa, ct, st = math.cos(a), math.sin(a), math.cos(TILT), math.sin(TILT)

    def view(p, pivot):
        x = p[:, 0] * ca - p[:, 2] * sa
        z = p[:, 0] * sa + p[:, 2] * ca
        y = p[:, 1] - pivot
        return x, y * ct - z * st, y * st + z * ct

    x, y, z = view(pos, TREE_H / 2)
    nx, ny, nz = view(nrm, 0.0)
    persp = DIST / (DIST - z)
    ci = np.rint(lay.cx + x * persp * S).astype(int)
    ri = np.rint(lay.cy - y * persp * S * asp).astype(int)

    ndl = np.clip(nx * LIGHT[0] + ny * LIGHT[1] + nz * LIGHT[2], 0, 1)
    ndh = np.clip(nx * HALF[0] + ny * HALF[1] + nz * HALF[2], 0, 1)
    fog = 0.62 + 0.38 * np.clip((z + 0.6) / 1.2, 0, 1)
    col = base * ((0.45 + 0.6 * ndl) * fog)[:, None] + (ndh ** 40 * shiny * 1.1)[:, None] + glow * 0.45
    glo = np.zeros(len(pos))

    m = grp == BULB
    if m.any():
        b = bulb_light(ph[m], t0[m], t)
        col[m] = base[m] * (0.3 + 1.0 * b)[:, None]
        glo[m] = b
    m = grp == TINSEL
    if m.any():
        tw = 0.55 + 0.45 * np.sin(t * 6 + ph[m] * 60) ** 2
        col[m] = base[m] * ((0.3 + 0.7 * ndl[m]) * fog[m] * (0.6 + 0.6 * tw))[:, None] + glow[m]
        spark = np.sin(t * 11 + ph[m] * 97) > 0.985
        col[np.flatnonzero(m)[spark]] = 1.0
    m = (grp == NEEDLE) & (t - t0 < 0.35)
    if m.any():  # the bright growth front
        k = ((t - t0[m]) / 0.35)[:, None]
        col[m] = col[m] * k + np.array([0.75, 1.0, 0.6]) * (1 - k)
    col = np.clip(col, 0, 1)

    lum = col @ [0.3, 0.59, 0.11]
    step = np.clip((lum * GAIN[grp] * RAMP_LEN[grp]).astype(int), 0, RAMP_LEN[grp] - 1)
    code = RAMP_IDX[grp, step]
    m = (grp == NEEDLE) & (t - t0 < 0.35)
    code[m] = ord('*') - 32

    # Depth buffer: the nearest point wins its cell.
    inb = (ci >= 0) & (ci < C) & (ri >= 0) & (ri < R)
    cell = (ri * C + ci)[inb]
    zz = z[inb]
    order = np.lexsort((-zz, cell))
    _, first = np.unique(cell[order], return_index=True)
    win = np.flatnonzero(inb)[order[first]]
    cells = ri[win] * C + ci[win]
    chars[cells], color[cells], emit[cells] = code[win], col[win], glo[win]
    filled = chars > 0

    # Snow, far layer behind the tree.
    sn = lay_snow(sc.snow, t, C, R)
    far = sn['d'] < 0.55
    put_snow(chars, color, sn, far & ~filled[sn['cell']])

    # Star with turning rays.
    if t >= T_STAR:
        star(chars, color, emit, filled, lay, t, view, persp_of=lambda zv: DIST / (DIST - zv))

    put_snow(chars, color, sn, ~far)

    # Title and footer.
    if lay.title_mask is not None and t >= T_TEXT:
        title(chars, color, emit, lay, t)
    if lay.brand is not None and t >= T_BRAND:
        brand(chars, color, emit, lay, t)
    elif lay.brand is None and lay.footer and t >= T_TEXT + 1.3:
        k = min(1.0, (t - T_TEXT - 1.3) / 0.5)
        row = lay.footer_row
        start = int((C - len(lay.footer)) / 2)
        for j, ch in enumerate(lay.footer):
            if ch != ' ' and 0 <= start + j < C:
                i = row * C + start + j
                chars[i] = ord(ch) - 32
                color[i] = np.array([0.55, 0.61, 1.0]) * k
    return chars, color, emit


INK = np.array([242, 242, 242]) / 255
ACCENT = np.array([140, 155, 255]) / 255
GRADIENT = np.array([[126, 62, 120], [110, 90, 190], [140, 155, 255]]) / 255  # ShowOffer's gradient, for the footer name


def brand(chars, color, emit, lay, t):
    """The mark draws itself as a ring (the ShowOffer mark, as in showoffer.tech's favicon), then
    the name fills in from the left."""
    C, R, asp, b = lay.C, lay.R, lay.asp, lay.brand
    k = t - T_BRAND
    cx, cy, ro = b['ring'] or (0, 0, 0)
    ri = ro * 0.62
    sweep = 360 * min(1.0, k / 0.6)
    for r in range(int(cy - ro) - 1, int(cy + ro) + 2) if b['ring'] else ():
        for c in range(int(cx - ro / asp) - 1, int(cx + ro / asp) + 2):
            if not (0 <= r < R and 0 <= c < C):
                continue
            dx, dy = (c - cx) * asp, r - cy
            d = math.hypot(dx, dy)
            if not ri - 0.25 <= d <= ro + 0.25:
                continue
            ang = math.degrees(math.atan2(dy, dx)) % 360   # clockwise from 3 o'clock, as in favicon.svg
            if ang > sweep:
                continue
            if 12 <= ang <= 258:
                col = INK
            elif 282 <= ang <= 348:
                col = ACCENT
            else:
                continue
            e = 1 - abs(d - (ri + ro) / 2) / ((ro - ri) / 2 + 0.25)
            i = r * C + c
            chars[i] = ord('@' if e > 0.55 else '#' if e > 0.2 else '*') - 32
            color[i] = col * (0.75 + 0.25 * max(0.0, e))
            emit[i] = 0.35
    mask, top, left = b['mask'], b['top'], b['text_left']
    rows, cols = mask.shape
    reveal = (k - 0.35) / 0.8
    for r in range(rows):
        for c in range(cols):
            a = mask[r, c]
            u = c / max(cols - 1, 1)
            if a < 0.4 or u > reveal or not (0 <= top + r < R and 0 <= left + c < C):
                continue
            g = GRADIENT[0] * max(0, 1 - 2 * u) + GRADIENT[1] * (1 - abs(2 * u - 1)) + GRADIENT[2] * max(0, 2 * u - 1)
            i = (top + r) * C + left + c
            chars[i] = ord('@' if a > 0.75 else '#') - 32
            color[i] = np.clip(g * 1.35 * (0.75 + 0.25 * a), 0, 1)
            emit[i] = 0.3


def lay_snow(sn, t, C, R):
    d = sn['d']
    v = (sn['v'] + t * (0.02 + 0.06 * d)) % 1.0
    u = (sn['u'] + 0.015 * np.sin(t * 0.9 * (0.5 + d) + sn['ph']) + t * 0.008) % 1.0
    c = np.clip((u * C).astype(int), 0, C - 1)
    r = np.clip((v * R).astype(int), 0, R - 1)
    return dict(cell=r * C + c, d=d)


def put_snow(chars, color, sn, mask):
    d = sn['d'][mask]
    cell = sn['cell'][mask]
    code = np.where(d < 0.4, ord('.') - 32, np.where(d < 0.7, ord('+') - 32, ord('*') - 32))
    chars[cell] = code
    color[cell] = np.array([0.86, 0.9, 1.0]) * (0.3 + 0.7 * d)[:, None]


def star(chars, color, emit, filled, lay, t, view, persp_of):
    C, R, asp, S = lay.C, lay.R, lay.asp, lay.S
    x, y, z = view(np.array([[0.0, TREE_H + 0.07, 0.0]]), TREE_H / 2)
    p = persp_of(z[0])
    sx, sy = lay.cx + x[0] * p * S, lay.cy - y[0] * p * S * asp
    k = float(ease_out_back(min(1.0, (t - T_STAR) / 0.5)))
    flash = math.exp(-(t - T_STAR) * 3)
    ro = 0.085 * S * k * (1 + 0.05 * math.sin(t * 4))
    if ro < 0.6:
        return
    rot = 0.12 * math.sin(t * 1.3)
    poly = [(sx + (ro if i % 2 == 0 else ro * 0.45) * math.cos(-math.pi / 2 + i * math.pi / 5 + rot),
             sy + (ro if i % 2 == 0 else ro * 0.45) * math.sin(-math.pi / 2 + i * math.pi / 5 + rot) * asp)
            for i in range(10)]
    c0, c1 = max(0, int(sx - ro) - 1), min(C - 1, int(sx + ro) + 1)
    r0, r1 = max(0, int(sy - ro * asp) - 1), min(R - 1, int(sy + ro * asp) + 1)
    gc, gr = np.meshgrid(np.arange(c0, c1 + 1), np.arange(r0, r1 + 1))
    gc, gr = gc.ravel().astype(float), gr.ravel().astype(float)
    inside = np.zeros(len(gc), bool)
    for i in range(10):
        (xa, ya), (xb, yb) = poly[i], poly[(i + 1) % 10]
        cross = ((ya > gr) != (yb > gr)) & (gc < (xb - xa) * (gr - ya) / (yb - ya + 1e-12) + xa)
        inside ^= cross
    dist = np.hypot(gc - sx, (gr - sy) / asp) / ro
    cells = (gr * C + gc).astype(int)[inside]
    dd = dist[inside]
    chars[cells] = np.where(dd < 0.3, ord('@') - 32, np.where(dd < 0.6, ord('#') - 32, ord('*') - 32))
    gold = np.array([1.0, 0.82, 0.28])
    color[cells] = np.clip(gold * (1 - 0.3 * dd)[:, None] + (0.5 * (1 - dd) + flash)[:, None], 0, 1)
    emit[cells] = 1.2 + flash
    filled[cells] = True

    # Rays: only into empty sky.
    for kk in range(8):
        a = kk * math.pi / 4 + t * 0.35
        long_ = 1.0 if kk % 2 == 0 else 0.55
        length = ro * (2.0 + 0.9 * (0.5 + 0.5 * math.sin(t * 2.5 + kk * 1.3))) * long_ * (1 + 2 * flash)
        dx, dy = math.cos(a), math.sin(a) * asp
        ang = math.atan2(dy, dx) % math.pi
        if ang < math.pi / 8 or ang > 7 * math.pi / 8:
            ch = '-'
        elif ang < 3 * math.pi / 8:
            ch = '\\'
        elif ang < 5 * math.pi / 8:
            ch = '|'
        else:
            ch = '/'
        s = ro * 1.15
        while s < length:
            c, r = int(round(sx + dx * s)), int(round(sy + dy * s))
            if 0 <= c < C and 0 <= r < R and not filled[r * C + c]:
                b = (1 - (s - ro) / max(length - ro, 1e-6)) * 0.85
                chars[r * C + c] = ord(ch) - 32
                color[r * C + c] = gold * b + 0.15 * b
                emit[r * C + c] = 0.5 * b
            s += 0.5


def title(chars, color, emit, lay, t):
    C = lay.C
    mask = lay.title_mask
    ramp = '.:*#@'
    rows, cols = mask.shape
    reveal = (t - T_TEXT) / 1.0
    shine = ((t - T_TEXT - 1.0) * 0.45) % 1.8 - 0.4
    grad = np.array([[0.95, 0.22, 0.28], [1.0, 0.8, 0.3], [0.35, 0.88, 0.45]])
    for r in range(rows):
        row = lay.title_top + r
        if row >= lay.R:
            break
        for c in range(cols):
            a = mask[r, c]
            if a < 0.2 or c / cols > reveal:
                continue
            u = c / cols
            g = grad[0] * max(0, 1 - 2 * u) + grad[1] * (1 - abs(2 * u - 1)) + grad[2] * max(0, 2 * u - 1)
            boost = math.exp(-((u - shine) * 8) ** 2)
            i = row * C + c
            chars[i] = ord(ramp[min(len(ramp) - 1, int(a * len(ramp)))]) - 32
            color[i] = np.clip(g * (0.7 + 0.3 * a) + boost * 0.8, 0, 1)
            emit[i] = 0.25 + boost


# --- Terminal -------------------------------------------------------------------------------

def ansi(chars, color, C, R):
    rgb = (color * 255).astype(np.uint8).tolist()
    ch = chars.tolist()
    out, last = ['\x1b[H'], None
    for r in range(R):
        line = []
        for c in range(C):
            i = r * C + c
            k = ch[i]
            if k == 0:
                line.append(' ')
                continue
            if rgb[i] != last:
                last = rgb[i]
                line.append('\x1b[38;2;%d;%d;%dm' % tuple(last))
            line.append(chr(k + 32))
        out.append(''.join(line))
    return '\n'.join(out)


def play(args, sc):
    sys.stdout.write('\x1b[?1049h\x1b[?25l\x1b[2J')
    start, size, lay = time.time(), None, None
    try:
        while True:
            ts = os.get_terminal_size()
            if (ts.columns, ts.lines) != size:
                size = (ts.columns, ts.lines)
                lay = Layout(ts.columns, ts.lines - 1, 0.5, args.title, args.footer, logo=args.logo)
                sys.stdout.write('\x1b[2J')
            t = (time.time() - start) % LOOP
            chars, color, _ = render(sc, lay, t)
            sys.stdout.write(ansi(chars, color, lay.C, lay.R) + '\x1b[0m')
            sys.stdout.flush()
            time.sleep(max(0.0, 1 / 30 - (time.time() - start - t) % (1 / 30)))
    except KeyboardInterrupt:
        pass
    finally:
        sys.stdout.write('\x1b[0m\x1b[?25h\x1b[?1049l')


# --- Video ------------------------------------------------------------------------------------

class Canvas:
    def __init__(self, W, H, cols):
        from PIL import Image, ImageDraw
        self.W, self.H = W, H
        size = 15
        f = load_font(MONO, size, 700)
        cw = f.getlength('M')
        size = max(6, int(round(size * (W / cols) / cw)))
        f = load_font(MONO, size, 700)
        self.cw = int(round(f.getlength('M')))
        self.ch = int(round(size * 1.2))
        self.C, self.R = W // self.cw, H // self.ch
        self.ox, self.oy = (W - self.C * self.cw) // 2, (H - self.R * self.ch) // 2
        atlas = np.zeros((95, self.ch, self.cw))
        for k in range(1, 95):
            img = Image.new('L', (self.cw, self.ch), 0)
            ImageDraw.Draw(img).text((self.cw / 2, self.ch / 2), chr(k + 32), font=f, fill=255, anchor='mm')
            atlas[k] = np.asarray(img, float) / 255
        self.atlas = atlas
        yy = np.linspace(0, 1, H)[:, None, None]
        xx = np.linspace(-1, 1, W)[None, :, None]
        bg = np.array([4, 6, 14]) * (1 - yy) + np.array([12, 16, 34]) * yy
        self.bg = bg * (1 - 0.35 * xx ** 2)

    def compose(self, chars, color, emit):
        from PIL import Image, ImageFilter
        C, R, cw, ch = self.C, self.R, self.cw, self.ch
        g = self.atlas[chars.reshape(R, C)]                   # R, C, ch, cw
        cells = g[..., None] * color.reshape(R, C, 1, 1, 3)   # R, C, ch, cw, 3
        img = cells.transpose(0, 2, 1, 3, 4).reshape(R * ch, C * cw, 3) * 255
        frame = self.bg.copy()
        frame[self.oy:self.oy + R * ch, self.ox:self.ox + C * cw] += img
        small = (np.clip(emit, 0, 2)[:, None] * color * 127).reshape(R, C, 3).astype(np.uint8)
        bloom = Image.fromarray(small).resize((C * cw, R * ch), Image.BILINEAR).filter(ImageFilter.GaussianBlur(14))
        frame[self.oy:self.oy + R * ch, self.ox:self.ox + C * cw] += np.asarray(bloom, float) * 1.6
        return np.clip(frame, 0, 255).astype(np.uint8)


def record(args, sc):
    W, H = (int(v) for v in args.size.split('x'))
    cv = Canvas(W, H, args.cols)
    # Keep the title and the name clear of the apps' own buttons (TikTok, Reels, Shorts).
    lay = Layout(cv.C, cv.R, cv.cw / cv.ch, args.title, args.footer, safe=(0.10, 0.22), logo=args.logo)
    if args.still is not None:
        from PIL import Image
        Image.fromarray(cv.compose(*render(sc, lay, args.still))).save(args.out)
        return
    cmd = ['ffmpeg', '-v', 'error', '-y', '-f', 'rawvideo', '-pix_fmt', 'rgb24', '-s', f'{W}x{H}',
           '-r', str(args.fps), '-i', '-']
    if args.audio:
        cmd += ['-i', args.audio, '-map', '0:v', '-map', '1:a', '-c:a', 'aac', '-b:a', '192k', '-ar', '44100']
    cmd += ['-t', str(args.seconds), '-c:v', 'libx264', '-crf', '18', '-preset', 'slow', '-pix_fmt', 'yuv420p',
            '-movflags', '+faststart', args.out]
    p = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    n = int(args.seconds * args.fps)
    for i in range(n):
        p.stdin.write(cv.compose(*render(sc, lay, i / args.fps)).tobytes())
        if i % args.fps == 0:
            print(f'\r{i / args.fps:5.1f} s / {args.seconds} s', end='', file=sys.stderr)
    p.stdin.close()
    p.wait()
    print(file=sys.stderr)


def main():
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--record', metavar='OUT_MP4', help='render a video instead of playing')
    ap.add_argument('--still', nargs=2, metavar=('SECONDS', 'OUT_PNG'), help='render one frame')
    ap.add_argument('--seconds', type=float, default=16.0)
    ap.add_argument('--fps', type=int, default=30)
    ap.add_argument('--size', default='1080x1920')
    ap.add_argument('--cols', type=int, default=120, help='character columns in the video')
    ap.add_argument('--title', default='MERRY CHRISTMAS', help='big text above the tree, on two lines when long; empty for none')
    ap.add_argument('--footer', default='', help='name under the tree in the pixel font (a-z, 0-9, . , - _ / : ! ? @ # + \')')
    ap.add_argument('--logo', action='store_true', help='draw the ShowOffer mark under the tree, beside the footer')
    ap.add_argument('--audio', help='music for the video')
    ap.add_argument('--seed', type=int, default=7)
    args = ap.parse_args()
    sc = Scene(args.seed)
    if args.still:
        args.still, args.out = float(args.still[0]), args.still[1]
        record(args, sc)
    elif args.record:
        args.still, args.out = None, args.record
        record(args, sc)
    else:
        play(args, sc)


if __name__ == '__main__':
    main()
