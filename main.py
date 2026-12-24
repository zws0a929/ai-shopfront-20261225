#!/usr/bin/env python3
"""GOG'S DREAM JARS No. 42 -- a shopfront drawn with the stdlib only.

The building is a giant glass jar with a cork roof.  Inside it, dream
things float (a crescent moon, stars, a small whale, a key, clouds)
above an arched shop window whose shelves hold glowing jars of dreams.
Everything is rasterised by hand into an RGB buffer and written out
through a small hand-rolled PNG encoder (zlib + struct), because the
grading image has no Pillow.
"""

import binascii
import math
import os
import random
import struct
import zlib

W, H = 600, 800


# ---------------------------------------------------------------- colours
def lerp(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


# palette
NAVY_TOP = (9, 13, 46)
NAVY_LOW = (34, 44, 96)
GLASS_HI = (196, 240, 244)
GLASS_EDGE = (140, 216, 228)
TEAL_DARK = (10, 74, 84)
TEAL = (16, 120, 128)
TEAL_LT = (64, 196, 196)
GOLD = (255, 196, 84)
GOLD_LT = (255, 228, 150)
AMBER = (255, 166, 66)
PINK = (255, 128, 172)
CREAM = (255, 240, 210)
CORK = (196, 138, 82)
CORK_DK = (150, 98, 54)
PAVE = (52, 58, 88)
PAVE_DK = (38, 42, 68)


# ---------------------------------------------------------------- canvas
class Canvas:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.px = bytearray(w * h * 3)

    def set(self, x, y, col, alpha=1.0):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            if alpha >= 1.0:
                self.px[i:i + 3] = bytes(col)
            elif alpha > 0.0:
                for k in range(3):
                    self.px[i + k] = int(self.px[i + k] * (1 - alpha)
                                         + col[k] * alpha)

    def rect(self, x0, y0, x1, y1, col, alpha=1.0):
        for y in range(max(0, y0), min(self.h, y1)):
            for x in range(max(0, x0), min(self.w, x1)):
                self.set(x, y, col, alpha)

    def vgrad(self, x0, y0, x1, y1, top, bottom):
        span = max(1, y1 - y0)
        for y in range(max(0, y0), min(self.h, y1)):
            col = lerp(top, bottom, (y - y0) / span)
            for x in range(max(0, x0), min(self.w, x1)):
                self.set(x, y, col)

    def circle(self, cx, cy, r, col, alpha=1.0):
        self.ellipse(cx, cy, r, r, col, alpha)

    def ellipse(self, cx, cy, rx, ry, col, alpha=1.0):
        for y in range(int(cy - ry), int(cy + ry) + 1):
            for x in range(int(cx - rx), int(cx + rx) + 1):
                if ((x - cx) / rx) ** 2 + ((y - cy) / ry) ** 2 <= 1.0:
                    self.set(x, y, col, alpha)

    def ellipse_ring(self, cx, cy, rx, ry, thick, col, alpha=1.0,
                     a0=0.0, a1=2 * math.pi):
        steps = max(24, int(2 * math.pi * max(rx, ry)))
        for s in range(steps + 1):
            a = a0 + (a1 - a0) * s / steps
            self.circle(cx + rx * math.cos(a), cy + ry * math.sin(a),
                        thick / 2, col, alpha)

    def rounded_rect(self, x0, y0, x1, y1, r, col, alpha=1.0):
        for y in range(max(0, y0), min(self.h, y1)):
            for x in range(max(0, x0), min(self.w, x1)):
                dx = max(x0 + r - x, 0, x - (x1 - r - 1))
                dy = max(y0 + r - y, 0, y - (y1 - r - 1))
                if dx * dx + dy * dy <= r * r:
                    self.set(x, y, col, alpha)

    def polygon(self, pts, col, alpha=1.0):
        ys = [p[1] for p in pts]
        for y in range(max(0, int(min(ys))), min(self.h, int(max(ys)) + 1)):
            nodes = []
            for i in range(len(pts)):
                x_a, y_a = pts[i]
                x_b, y_b = pts[(i + 1) % len(pts)]
                if y_a == y_b:
                    continue
                if min(y_a, y_b) <= y < max(y_a, y_b):
                    nodes.append(x_a + (y - y_a) * (x_b - x_a) / (y_b - y_a))
            nodes.sort()
            for i in range(0, len(nodes) - 1, 2):
                for x in range(int(nodes[i]), int(nodes[i + 1]) + 1):
                    self.set(x, y, col, alpha)

    def line(self, x0, y0, x1, y1, thick, col, alpha=1.0):
        dist = max(1.0, math.hypot(x1 - x0, y1 - y0))
        steps = int(dist * 2) + 1
        for s in range(steps + 1):
            t = s / steps
            self.circle(x0 + (x1 - x0) * t, y0 + (y1 - y0) * t,
                        thick / 2, col, alpha)

    def glow(self, cx, cy, r, col, strength=0.35):
        for y in range(int(cy - r), int(cy + r) + 1):
            for x in range(int(cx - r), int(cx + r) + 1):
                d = math.hypot(x - cx, y - cy) / r
                if d < 1.0:
                    self.set(x, y, col, strength * (1 - d) ** 2)


# ---------------------------------------------------------------- font
FONT = {
    "A": "01110 10001 10001 11111 10001 10001 10001",
    "B": "11110 10001 10001 11110 10001 10001 11110",
    "C": "01110 10001 10000 10000 10000 10001 01110",
    "D": "11100 10010 10001 10001 10001 10010 11100",
    "E": "11111 10000 10000 11110 10000 10000 11111",
    "F": "11111 10000 10000 11110 10000 10000 10000",
    "G": "01110 10001 10000 10111 10001 10001 01111",
    "H": "10001 10001 10001 11111 10001 10001 10001",
    "I": "01110 00100 00100 00100 00100 00100 01110",
    "J": "00111 00010 00010 00010 00010 10010 01100",
    "K": "10001 10010 10100 11000 10100 10010 10001",
    "L": "10000 10000 10000 10000 10000 10000 11111",
    "M": "10001 11011 10101 10101 10001 10001 10001",
    "N": "10001 11001 10101 10011 10001 10001 10001",
    "O": "01110 10001 10001 10001 10001 10001 01110",
    "P": "11110 10001 10001 11110 10000 10000 10000",
    "R": "11110 10001 10001 11110 10100 10010 10001",
    "S": "01111 10000 10000 01110 00001 00001 11110",
    "T": "11111 00100 00100 00100 00100 00100 00100",
    "U": "10001 10001 10001 10001 10001 10001 01110",
    "W": "10001 10001 10001 10101 10101 11011 10001",
    "Y": "10001 10001 01010 00100 00100 00100 00100",
    "'": "00100 00100 01000 00000 00000 00000 00000",
    "0": "01110 10001 10011 10101 11001 10001 01110",
    "1": "00100 01100 00100 00100 00100 00100 01110",
    "2": "01110 10001 00001 00110 01000 10000 11111",
    "3": "11111 00010 00100 00010 00001 10001 01110",
    "4": "00010 00110 01010 10010 11111 00010 00010",
    "5": "11111 10000 11110 00001 00001 10001 01110",
    "6": "00110 01000 10000 11110 10001 10001 01110",
    "7": "11111 00001 00010 00100 01000 01000 01000",
    "8": "01110 10001 10001 01110 10001 10001 01110",
    "9": "01110 10001 10001 01111 00001 00010 01100",
    " ": "00000 00000 00000 00000 00000 00000 00000",
    "!": "00100 00100 00100 00100 00100 00000 00100",
}


def text_width(s, scale):
    return len(s) * 6 * scale - scale


def draw_text(c, x, y, s, scale, col, shadow=None):
    if shadow is not None:
        draw_text(c, x + scale, y + scale, s, scale, shadow)
    cx = x
    for ch in s.upper():
        glyph = FONT.get(ch, FONT[" "]).split()
        for row, bits in enumerate(glyph):
            for col_i, bit in enumerate(bits):
                if bit == "1":
                    c.rect(cx + col_i * scale, y + row * scale,
                           cx + (col_i + 1) * scale, y + (row + 1) * scale,
                           col)
        cx += 6 * scale


def draw_text_center(c, cx, y, s, scale, col, shadow=None):
    draw_text(c, cx - text_width(s, scale) // 2, y, s, scale, col, shadow)


# ---------------------------------------------------------------- png out
def save_png(c, path):
    raw = bytearray()
    stride = c.w * 3
    for y in range(c.h):
        raw.append(0)  # filter: none
        raw += c.px[y * stride:(y + 1) * stride]

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", binascii.crc32(tag + data) & 0xFFFFFFFF))

    png = (b"\x89PNG\r\n\x1a\n"
           + chunk(b"IHDR", struct.pack(">IIBBBBB", c.w, c.h, 8, 2, 0, 0, 0))
           + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
           + chunk(b"IEND", b""))
    with open(path, "wb") as fh:
        fh.write(png)
    os.chmod(path, 0o644)


# ---------------------------------------------------------------- scene
def draw_sky(c, rng):
    c.vgrad(0, 0, W, 668, NAVY_TOP, NAVY_LOW)
    for _ in range(150):
        x, y = rng.randrange(W), rng.randrange(640)
        r = rng.choice([1, 1, 1, 2])
        c.circle(x, y, r, (220, 232, 255), rng.uniform(0.35, 0.95))
    for _ in range(14):  # sparkle stars
        x, y = rng.randrange(20, W - 20), rng.randrange(20, 560)
        c.line(x - 5, y, x + 5, y, 2, GOLD_LT, 0.8)
        c.line(x, y - 5, x, y + 5, 2, GOLD_LT, 0.8)
        c.circle(x, y, 2, CREAM)


def draw_pavement(c, rng):
    c.vgrad(0, 664, W, H, (66, 72, 108), (30, 34, 60))
    c.rect(0, 660, W, 668, (96, 104, 142))          # kerb edge
    for y in (692, 724, 762):                        # slab joints
        c.line(0, y, W, y, 3, PAVE_DK, 0.8)
    for x_top, x_bot in ((60, 10), (180, 150), (300, 300),
                         (420, 450), (540, 590)):    # perspective joints
        c.line(x_top, 668, x_bot, H, 3, PAVE_DK, 0.7)
    for _ in range(260):                             # stone speckle
        x, y = rng.randrange(W), rng.randrange(670, H)
        c.circle(x, y, 1, (120, 128, 168), rng.uniform(0.1, 0.35))


def jar_half_width(y):
    """Half-width of the jar silhouette at height y (centre x = 300)."""
    if y < 262:                                      # rounded shoulder
        t = (262 - y) / 88.0
        return 162 * math.sqrt(max(0.05, 1 - t * t))
    if y > 622:                                      # rounded bottom corners
        d = y - 622
        return 162 - (46 - math.sqrt(max(0.0, 46 * 46 - d * d)))
    return 162.0


def draw_jar_body(c):
    c.glow(300, 440, 265, (44, 150, 170), 0.30)      # halo behind the jar
    top, bottom = (30, 66, 118), (14, 92, 104)
    for y in range(206, 669):
        hw = jar_half_width(y)
        base = lerp(top, bottom, (y - 206) / 463)
        for x in range(int(300 - hw), int(300 + hw) + 1):
            u = (x - 300) / 162.0                    # -1 .. 1 across jar
            shade = 1.16 - 0.42 * u * u + 0.10 * math.exp(-((u + 0.45) ** 2)
                                                           / 0.03)
            c.set(x, y, tuple(min(255, int(v * shade)) for v in base))
    # glass outline, following the silhouette
    pts_l = [(300 - jar_half_width(y), y) for y in range(210, 669, 6)]
    pts_r = [(300 + jar_half_width(y), y) for y in range(210, 669, 6)]
    for pts in (pts_l, pts_r):
        for (x0, y0), (x1, y1) in zip(pts, pts[1:]):
            c.line(x0, y0, x1, y1, 6, GLASS_EDGE, 0.95)
    c.line(300 - jar_half_width(668), 668, 300 + jar_half_width(668), 668,
           6, GLASS_EDGE, 0.95)
    # (glass highlights are added last, in draw_glass_overlay)
    # stone plinth the jar stands on
    c.rounded_rect(146, 650, 454, 684, 10, (44, 62, 84))
    c.rounded_rect(146, 650, 454, 660, 8, (78, 102, 128))
    c.rounded_rect(196, 682, 404, 700, 6, (56, 72, 102))


def draw_cork(c, rng):
    c.polygon([(224, 116), (376, 116), (400, 218), (200, 218)], CORK)
    for i, y in enumerate(range(132, 214, 16)):      # cork bands
        inset = 224 - (y - 116) * 0.24
        c.line(inset, y, 600 - inset, y, 5,
               CORK_DK if i % 2 else (214, 160, 102), 0.55)
    for _ in range(130):                             # cork speckle
        y = rng.randrange(122, 212)
        inset = 228 - (y - 116) * 0.24
        x = rng.randrange(int(inset), int(600 - inset))
        c.circle(x, y, rng.choice([1, 2]), CORK_DK, rng.uniform(0.25, 0.6))
    c.ellipse(300, 116, 76, 17, (224, 172, 112))     # cork top face
    c.ellipse_ring(300, 116, 76, 17, 4, CORK_DK, 0.8)
    c.line(224, 116, 200, 218, 5, CORK_DK, 0.7)
    c.line(376, 116, 400, 218, 5, CORK_DK, 0.7)
    # a sprig of dream-herb tucked in the cork
    c.line(350, 110, 382, 64, 4, (62, 160, 104))
    for dx, dy, rx in ((356, 96, 11), (374, 88, 10), (364, 78, 9),
                       (382, 72, 8)):
        c.ellipse(dx, dy, rx, 5, (96, 210, 140))
        c.ellipse(dx, dy - 2, rx - 3, 3, (140, 232, 170))
    for dx, dy in ((386, 56), (396, 62), (390, 68), (380, 62)):
        c.circle(dx, dy, 6, PINK)
    c.circle(388, 62, 4, GOLD_LT)


def draw_sign(c):
    # chains from the cork down to the board
    c.line(238, 150, 150, 196, 4, (120, 96, 60))
    c.line(362, 150, 450, 196, 4, (120, 96, 60))
    c.rounded_rect(88, 184, 512, 294, 20, GOLD)      # gilt frame
    for y in range(192, 287):                        # board, teal gradient
        col = lerp((14, 92, 102), (8, 54, 74), (y - 192) / 95)
        for x in range(96, 505):
            dx = max(96 + 14 - x, 0, x - (504 - 14))
            dy = max(192 + 14 - y, 0, y - (286 - 14))
            if dx * dx + dy * dy <= 196:
                c.set(x, y, col)
    draw_text_center(c, 300, 198, "GOG'S", 6, GOLD_LT, shadow=(4, 40, 52))
    draw_text_center(c, 300, 246, "DREAM JARS", 5, CREAM,
                     shadow=(4, 40, 52))
    for x in (138, 462):                             # crescents flanking GOG'S
        crescent(c, x, 219, 14, GOLD)
    for x, y in ((120, 264), (480, 264)):
        sparkle(c, x, y, 5, GOLD_LT)


def draw_lantern(c, cx):
    c.line(cx, 292, cx, 332, 3, (120, 96, 60))
    c.glow(cx, 358, 62, AMBER, 0.45)
    c.rounded_rect(cx - 20, 332, cx + 20, 386, 9, (255, 190, 96))
    c.rounded_rect(cx - 20, 332, cx + 20, 386, 9, AMBER, 0.35)
    c.circle(cx, 359, 11, (255, 240, 196))
    for dx in (-13, 0, 13):
        c.line(cx + dx, 334, cx + dx, 384, 3, (160, 84, 40), 0.65)
    c.rect(cx - 23, 326, cx + 23, 334, TEAL_DARK)    # cap
    c.rect(cx - 23, 384, cx + 23, 391, TEAL_DARK)    # base
    c.circle(cx, 396, 4, GOLD)


def crescent(c, cx, cy, r, col, dx=0.45, dy=-0.30):
    for y in range(int(cy - r), int(cy + r) + 1):
        for x in range(int(cx - r), int(cx + r) + 1):
            if (math.hypot(x - cx, y - cy) <= r
                    and math.hypot(x - cx - dx * r, y - cy - dy * r) > r * 0.86):
                c.set(x, y, col)


def sparkle(c, x, y, r, col=GOLD_LT):
    c.line(x - r, y, x + r, y, 3, col, 0.9)
    c.line(x, y - r, x, y + r, 3, col, 0.9)
    c.circle(x, y, 2.5, CREAM)


def cloud(c, cx, cy, s, col=(238, 240, 255), alpha=0.88):
    for dx, dy, rx, ry in ((-34, 4, 30, 15), (0, -6, 36, 20),
                           (34, 4, 30, 15), (0, 8, 44, 14)):
        c.ellipse(cx + dx * s, cy + dy * s, rx * s, ry * s, col, alpha)


def draw_floating_dreams(c, rng):
    # crescent moon, upper left inside the jar
    c.glow(208, 348, 66, GOLD, 0.38)
    crescent(c, 208, 348, 31, GOLD)
    crescent(c, 205, 348, 28, GOLD_LT)
    sparkle(c, 252, 318, 8)
    sparkle(c, 176, 398, 6, PINK)
    # a small whale swimming through the dream, centre right
    c.glow(362, 352, 86, (90, 190, 230), 0.30)
    c.polygon([(414, 348), (448, 322), (444, 350), (450, 376), (416, 362)],
              (86, 178, 222))                                # tail flukes
    c.ellipse(362, 352, 64, 27, (110, 202, 234))             # body
    c.circle(312, 352, 24, (110, 202, 234))                  # blunt whale head
    c.ellipse(362, 368, 48, 12, (226, 244, 250))             # pale belly
    c.ellipse(368, 378, 16, 7, (86, 178, 222))               # side fin
    c.circle(316, 346, 4.5, (16, 40, 70))                    # eye
    c.circle(318, 344, 1.8, CREAM)
    c.circle(302, 358, 5, PINK, 0.55)                        # cheek blush
    for i in range(7):                                       # gentle smile
        a = math.radians(215 + i * 18)
        c.circle(306 + 12 * math.cos(a), 350 + 10 * math.sin(a), 2,
                 (16, 40, 70))
    for dx, dy in ((-8, -44), (2, -54), (12, -44)):         # spout stars
        sparkle(c, 348 + dx, 352 + dy, 5, (170, 230, 255))
    # a golden key drifting below the moon
    c.glow(272, 378, 42, GOLD, 0.30)
    c.ellipse_ring(252, 370, 13, 13, 6, GOLD)
    c.line(262, 377, 300, 392, 7, GOLD)
    c.line(290, 388, 290, 402, 6, GOLD)
    c.line(300, 392, 300, 404, 6, GOLD)
    # clouds along the top of the shop window
    cloud(c, 216, 414, 0.82)
    cloud(c, 398, 416, 0.72, col=(255, 228, 240))
    # bubbles and stray dream motes
    for _ in range(15):
        x, y = rng.randrange(168, 434), rng.randrange(306, 424)
        r = rng.choice([2, 3, 4])
        c.ellipse_ring(x, y, r, r, 2, GLASS_HI, 0.38)
    for x, y in ((292, 332), (438, 404), (168, 340), (330, 402)):
        sparkle(c, x, y, 6)


def arch_fill(c, cx, cy, rx, ry, y_bottom, top, bottom):
    """Filled arch: half-ellipse cap on (cx, cy) over a rectangle."""
    for y in range(int(cy - ry), y_bottom):
        if y < cy:
            hw = rx * math.sqrt(max(0.0, 1 - ((y - cy) / ry) ** 2))
        else:
            hw = rx
        col = lerp(top, bottom, (y - (cy - ry)) / max(1, y_bottom - cy + ry))
        for x in range(int(cx - hw), int(cx + hw) + 1):
            c.set(x, y, col)


def dream_jar(c, cx, base_y, w, h, glow_col):
    c.glow(cx, base_y - h // 2, w, glow_col, 0.35)
    c.rounded_rect(cx - w // 2, base_y - h, cx + w // 2, base_y,
                   6, (210, 240, 246), 0.85)                 # glass
    c.ellipse(cx, base_y - h // 2, w // 2 - 3, h // 2 - 5, glow_col)
    sparkle(c, cx, base_y - h // 2, 4, CREAM)                # dream inside
    c.rect(cx - w // 2 + 2, base_y - h - 6, cx + w // 2 - 2, base_y - h,
           CORK)                                             # cork lid
    c.rounded_rect(cx - 7, base_y - 15, cx + 7, base_y - 4, 2, CREAM)
    c.line(cx - 4, base_y - 10, cx + 4, base_y - 10, 2, (150, 110, 80))


def draw_shopfront(c):
    # arched shop window: gilt frame, warm interior
    arch_fill(c, 300, 474, 142, 68, 650, GOLD, (176, 116, 44))
    arch_fill(c, 300, 474, 134, 62, 644, (96, 48, 66), (150, 78, 42))
    c.glow(300, 540, 150, AMBER, 0.28)
    # star garland strung inside the arch
    for i in range(13):
        a = math.pi * (0.08 + 0.84 * i / 12)
        x, y = 300 + 118 * math.cos(a), 474 - 52 * math.sin(a)
        if abs(x - 300) > 52:                                # clear of door
            sparkle(c, int(x), int(y) + 12, 5,
                     GOLD_LT if i % 2 else PINK)
    # bunting flags across the top of the window
    flag_cols = [PINK, TEAL_LT, GOLD, (190, 160, 255), (150, 240, 170)]
    for i in range(9):
        x = 196 + i * 26
        y = 436 + int(14 * math.sin(math.pi * i / 8))        # gentle sag
        c.polygon([(x, y), (x + 20, y), (x + 10, y + 20)],
                  flag_cols[i % len(flag_cols)])
    # shelves of glowing dream jars, either side of the door
    jar_cols = [(255, 150, 190), (110, 230, 220), (255, 205, 110),
                (190, 160, 255), (150, 240, 170), (255, 170, 120)]
    k = 0
    for shelf_y in (506, 568, 630):
        for side_x in (182, 348):
            c.rect(side_x, shelf_y, side_x + 70, shelf_y + 7, (94, 58, 38))
            c.rect(side_x, shelf_y, side_x + 70, shelf_y + 3, (140, 92, 56))
            for dx in (14, 36, 58):
                dream_jar(c, side_x + dx, shelf_y, 21, 42,
                          jar_cols[k % len(jar_cols)])
                k += 1
    # the door, arched, teal, with a big cream number plaque
    arch_fill(c, 300, 502, 47, 42, 654, GOLD, (176, 116, 44))
    arch_fill(c, 300, 502, 41, 37, 650, (18, 110, 118), (10, 70, 88))
    arch_fill(c, 300, 500, 27, 24, 522, (255, 196, 110), (255, 150, 80))
    crescent(c, 300, 498, 13, (255, 244, 200))               # moon in door glass
    c.rounded_rect(266, 530, 334, 576, 8, CREAM)             # number plaque
    c.rounded_rect(266, 530, 334, 576, 8, GOLD, 0.0)
    for x0, y0, x1, y1 in ((266, 530, 334, 530), (266, 576, 334, 576),
                           (266, 530, 266, 576), (334, 530, 334, 576)):
        c.line(x0, y0, x1, y1, 4, GOLD)
    draw_text_center(c, 300, 536, "42", 5, TEAL_DARK)
    c.rounded_rect(272, 590, 328, 636, 6, (8, 56, 72))       # lower panel
    c.rounded_rect(278, 596, 322, 630, 5, (14, 84, 98))
    c.circle(332, 588, 6, GOLD)                              # knob
    c.circle(330, 586, 2, GOLD_LT)
    c.rect(282, 642, 318, 648, GOLD)                         # letter slot


def draw_foreground(c, rng):
    # puddles on the pavement catching the shop's glow
    for cx, cy, rx, ry, col in (
            (300, 736, 150, 20, AMBER), (196, 716, 74, 13, TEAL_LT),
            (412, 720, 80, 14, PINK), (108, 752, 62, 12, AMBER),
            (500, 756, 66, 12, TEAL_LT), (300, 776, 190, 16, (90, 110, 200))):
        c.ellipse(cx, cy, rx, ry, col, 0.16)
        c.ellipse(cx, cy, rx * 0.62, ry * 0.6, col, 0.16)
    for _ in range(34):                              # wavy reflection flecks
        x = rng.randrange(90, 512)
        y = rng.randrange(706, 788)
        col = rng.choice([GOLD_LT, TEAL_LT, PINK, CREAM])
        c.line(x, y, x + rng.randrange(14, 40), y, 3, col,
               rng.uniform(0.12, 0.32))
    # A-board on the pavement, left
    c.polygon([(58, 748), (74, 636), (146, 636), (158, 748)], (94, 58, 38))
    c.polygon([(66, 740), (80, 646), (140, 646), (150, 740)], TEAL_DARK)
    crescent(c, 110, 668, 11, GOLD_LT)
    draw_text_center(c, 110, 686, "DREAMS", 2, CREAM)
    draw_text_center(c, 110, 704, "BY THE", 2, GOLD_LT)
    draw_text_center(c, 110, 722, "JAR", 2, CREAM)
    c.line(74, 636, 146, 636, 6, GOLD)
    # crate of spare dream jars, right
    c.rect(452, 692, 548, 752, (110, 72, 44))
    for y in (692, 712, 732, 750):
        c.line(452, y, 548, y, 4, (76, 48, 28))
    for x in (452, 548):
        c.line(x, 692, x, 752, 5, (76, 48, 28))
    c.line(456, 748, 544, 696, 5, (76, 48, 28), 0.7)  # crate brace
    c.line(456, 696, 544, 748, 5, (76, 48, 28), 0.7)
    dream_jar(c, 478, 694, 30, 54, (255, 150, 190))
    dream_jar(c, 512, 694, 30, 62, (110, 230, 220))
    sparkle(c, 532, 648, 6, PINK)


def draw_glass_overlay(c):
    # reflections on the front of the glass, over everything inside
    c.polygon([(212, 306), (244, 306), (192, 640), (172, 640)],
              (255, 255, 255), 0.04)
    c.line(176, 336, 169, 540, 5, (255, 255, 255), 0.14)
    c.line(184, 330, 177, 470, 3, (255, 255, 255), 0.20)
    c.line(444, 340, 448, 560, 5, GLASS_HI, 0.35)    # right rim light
    # soft vignette
    for y in range(H):
        for x in range(W):
            d = math.hypot(x - 300, y - 400) / 520.0
            if d > 0.72:
                c.set(x, y, (4, 6, 24), min(0.34, (d - 0.72) * 0.85))


def main():
    rng = random.Random(42)
    c = Canvas(W, H)
    draw_sky(c, rng)
    draw_pavement(c, rng)
    draw_cork(c, rng)
    draw_jar_body(c)
    draw_sign(c)
    draw_floating_dreams(c, rng)
    draw_shopfront(c)
    draw_lantern(c, 108)
    draw_lantern(c, 492)
    draw_foreground(c, rng)
    draw_glass_overlay(c)
    out_dir = os.environ.get("MAKEFUN_OUTPUT_DIR") or "/output"
    os.makedirs(out_dir, exist_ok=True)
    save_png(c, os.path.join(out_dir, "entry.png"))


if __name__ == "__main__":
    main()
