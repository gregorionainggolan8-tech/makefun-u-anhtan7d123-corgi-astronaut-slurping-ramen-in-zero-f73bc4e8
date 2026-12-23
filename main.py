#!/usr/bin/env python3
"""Corgi astronaut slurping ramen in zero gravity.

A deterministic, standard-library-only flat illustration rendered at 2x and
box-downsampled to 1024x1024 for clean anti-aliased edges. No network, no
model calls, no randomness: two runs are byte-identical.
"""
import math
import os
import struct
import zlib

W = H = 1024
SS = 2  # supersampling factor


def hx(s):
    return (int(s[1:3], 16), int(s[3:5], 16), int(s[5:7], 16))


# palette
NAVY_D = hx("#0a1730"); NAVY = hx("#16294d"); NAVY_L = hx("#223c68")
WALL_LINE = hx("#2c4a7d"); SPACE = hx("#050e24")
STEEL = hx("#c9d6e6"); STEEL_D = hx("#7e93ad"); STEEL_XD = hx("#54687f")
EARTH = hx("#2f8fe8"); EARTH_D = hx("#1d63b8"); LAND = hx("#45c47c")
LAND_D = hx("#2e9e5f"); CLOUD = hx("#ffffff"); ATMOS = hx("#8fd0ff")
ORANGE = hx("#eda14f"); ORANGE_D = hx("#c56f2e"); ORANGE_XD = hx("#9a5320")
CREAM = hx("#fff3df"); PINK = hx("#ff9fb2"); PINK_D = hx("#f26d8d")
INK = hx("#2b1d16"); SUIT = hx("#f5f8fc"); SUIT_SH = hx("#c3d2e4")
TEAL = hx("#22b3a2"); TEAL_D = hx("#14857a"); RED = hx("#e23b3b")
RED_D = hx("#b3242e"); NOODLE = hx("#ffd166"); NOODLE_D = hx("#eda93c")
BROTH = hx("#f59b3c"); GOLD = hx("#ffc93c"); WHITE = hx("#ffffff")


class Canvas:
    def __init__(self, w, h):
        self.w, self.h = w, h
        self.px = bytearray(w * h * 3)
        self.clip = None  # (cx, cy, r) in supersampled coords

    def span(self, y, x1, x2, color, alpha=1.0):
        if y < 0 or y >= self.h:
            return
        if self.clip is not None:
            cx, cy, r = self.clip
            dy = y - cy
            if abs(dy) >= r:
                return
            dx = math.sqrt(r * r - dy * dy)
            x1 = max(x1, int(cx - dx)); x2 = min(x2, int(cx + dx))
        x1 = max(0, x1); x2 = min(self.w - 1, x2)
        if x2 < x1:
            return
        base = (y * self.w + x1) * 3
        n = x2 - x1 + 1
        if alpha >= 0.999:
            self.px[base:base + n * 3] = bytes(color) * n
        else:
            ia = 1.0 - alpha
            r, g, b = color
            px = self.px
            for i in range(base, base + n * 3, 3):
                px[i] = int(px[i] * ia + r * alpha)
                px[i + 1] = int(px[i + 1] * ia + g * alpha)
                px[i + 2] = int(px[i + 2] * ia + b * alpha)

    def ellipse(self, cx, cy, rx, ry, color, alpha=1.0, angle=0.0):
        cx, cy, rx, ry = cx * SS, cy * SS, rx * SS, ry * SS
        if abs(angle) < 1e-9:
            for y in range(int(cy - ry), int(cy + ry) + 1):
                t = (y - cy) / ry
                if abs(t) >= 1:
                    continue
                dx = rx * math.sqrt(1 - t * t)
                self.span(y, int(cx - dx), int(cx + dx), color, alpha)
            return
        ca, sa = math.cos(angle), math.sin(angle)
        ext = math.sqrt((rx * ca) ** 2 + (ry * sa) ** 2)
        exty = math.sqrt((rx * sa) ** 2 + (ry * ca) ** 2)
        # solve quadratic for x extent on each row
        a = (ca / rx) ** 2 + (sa / ry) ** 2
        for y in range(int(cy - exty), int(cy + exty) + 1):
            dy = y - cy
            b = 2 * dy * ca * sa * (1 / rx ** 2 - 1 / ry ** 2)
            c = dy * dy * ((sa / rx) ** 2 + (ca / ry) ** 2) - 1
            disc = b * b - 4 * a * c
            if disc < 0:
                continue
            sq = math.sqrt(disc)
            self.span(y, int(cx + (-b - sq) / (2 * a)),
                      int(cx + (-b + sq) / (2 * a)), color, alpha)

    def circle(self, cx, cy, r, color, alpha=1.0):
        self.ellipse(cx, cy, r, r, color, alpha)

    def ring(self, cx, cy, r, width, color, alpha=1.0, a0=0.0, a1=math.tau):
        steps = max(24, int(abs(a1 - a0) * r / max(2.0, width * 0.45)))
        for i in range(steps + 1):
            a = a0 + (a1 - a0) * i / steps
            self.circle(cx + r * math.cos(a), cy + r * math.sin(a),
                        width / 2, color, alpha)

    def polygon(self, pts, color, alpha=1.0):
        pts = [(x * SS, y * SS) for x, y in pts]
        ys = [p[1] for p in pts]
        for y in range(int(min(ys)), int(max(ys)) + 1):
            xs = []
            n = len(pts)
            for i in range(n):
                x1, y1 = pts[i]; x2, y2 = pts[(i + 1) % n]
                if (y1 <= y < y2) or (y2 <= y < y1):
                    xs.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.span(y, int(xs[i]), int(xs[i + 1]), color, alpha)

    def line(self, x1, y1, x2, y2, width, color, alpha=1.0):
        dist = math.hypot(x2 - x1, y2 - y1)
        steps = max(2, int(dist / max(1.5, width * 0.4)))
        for i in range(steps + 1):
            t = i / steps
            self.circle(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t,
                        width / 2, color, alpha)

    def polyline(self, pts, width, color, alpha=1.0):
        for i in range(len(pts) - 1):
            self.line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1],
                      width, color, alpha)

    def bezier(self, p0, p1, p2, p3, width, color, alpha=1.0):
        pts = []
        for i in range(41):
            t = i / 40; u = 1 - t
            pts.append((u**3 * p0[0] + 3 * u * u * t * p1[0] +
                        3 * u * t * t * p2[0] + t**3 * p3[0],
                        u**3 * p0[1] + 3 * u * u * t * p1[1] +
                        3 * u * t * t * p2[1] + t**3 * p3[1]))
        self.polyline(pts, width, color, alpha)

    def rrect(self, x, y, w, h, r, color, alpha=1.0):
        x2, y2 = x + w, y + h
        self.polygon([(x + r, y), (x2 - r, y), (x2, y + r), (x2, y2 - r),
                      (x2 - r, y2), (x + r, y2), (x, y2 - r), (x, y + r)],
                     color, alpha)
        for cx, cy in ((x + r, y + r), (x2 - r, y + r),
                       (x + r, y2 - r), (x2 - r, y2 - r)):
            self.circle(cx, cy, r, color, alpha)
        self.polygon([(x, y + r), (x2, y + r), (x2, y2 - r), (x, y2 - r)],
                      color, alpha)

    def star4(self, cx, cy, r, color, alpha=1.0):
        self.polygon([(cx, cy - r), (cx + r * 0.22, cy - r * 0.22),
                      (cx + r, cy), (cx + r * 0.22, cy + r * 0.22),
                      (cx, cy + r), (cx - r * 0.22, cy + r * 0.22),
                      (cx - r, cy), (cx - r * 0.22, cy - r * 0.22)],
                     color, alpha)


FONT = {
    "A": [".###.", "#...#", "#...#", "#####", "#...#", "#...#", "#...#"],
    "B": ["####.", "#...#", "#...#", "####.", "#...#", "#...#", "####."],
    "C": [".####", "#....", "#....", "#....", "#....", "#....", ".####"],
    "E": ["#####", "#....", "#....", "####.", "#....", "#....", "#####"],
    "G": [".####", "#....", "#....", "#.###", "#...#", "#...#", ".###."],
    "I": ["#####", "..#..", "..#..", "..#..", "..#..", "..#..", "#####"],
    "K": ["#...#", "#..#.", "#.#..", "##...", "#.#..", "#..#.", "#...#"],
    "M": ["#...#", "##.##", "#.#.#", "#.#.#", "#...#", "#...#", "#...#"],
    "N": ["#...#", "##..#", "#.#.#", "#..##", "#...#", "#...#", "#...#"],
    "O": [".###.", "#...#", "#...#", "#...#", "#...#", "#...#", ".###."],
    "R": ["####.", "#...#", "#...#", "####.", "#.#..", "#..#.", "#...#"],
    "Z": ["#####", "....#", "...#.", "..#..", ".#...", "#....", "#####"],
    "-": [".....", ".....", ".....", "#####", ".....", ".....", "....."],
    "1": ["..#..", ".##..", "..#..", "..#..", "..#..", "..#..", "#####"],
    "!": ["..#..", "..#..", "..#..", "..#..", "..#..", ".....", "..#.."],
    " ": ["....."] * 7,
}


def draw_text(c, text, cx, cy, scale, color):
    w = len(text) * 6 * scale - scale
    x0 = cx - w / 2
    for i, ch in enumerate(text):
        glyph = FONT[ch]
        for gy, row in enumerate(glyph):
            for gx, bit in enumerate(row):
                if bit == "#":
                    c.rrect(x0 + (i * 6 + gx) * scale, cy + gy * scale,
                            scale, scale, scale * 0.28, color)


def background(c):
    # cabin wall gradient
    for y in range(H):
        t = y / H
        col = tuple(int(NAVY_L[i] * (1 - t) + NAVY_D[i] * t) for i in range(3))
        for yy in range(y * SS, (y + 1) * SS):
            c.span(yy, 0, c.w - 1, col)
    # wall panels + rivets
    for x in (64, 512, 960):
        c.line(x, 0, x, H, 3, WALL_LINE, 0.55)
    for y in (120, 900):
        c.line(0, y, W, y, 3, WALL_LINE, 0.45)
    for x in range(48, W, 112):
        for y in (48, 976):
            c.circle(x, y, 5, STEEL_D, 0.8)
            c.circle(x - 1.5, y - 1.5, 1.8, STEEL, 0.9)
    # soft warm light from upper right
    c.ellipse(860, 120, 420, 300, hx("#ffe6b8"), 0.10)
    c.ellipse(860, 120, 240, 170, hx("#fff3d6"), 0.10)


def window_earth(c):
    cx, cy = 292, 322
    c.circle(cx, cy + 10, 248, hx("#060d1e"), 0.45)          # drop shadow
    c.circle(cx, cy, 246, STEEL_XD)
    c.circle(cx, cy, 236, STEEL)
    c.circle(cx, cy, 214, STEEL_D)
    c.circle(cx, cy, 206, SPACE)
    # bolts around the porthole
    for i in range(12):
        a = i * math.tau / 12 + 0.13
        bx, by = cx + 225 * math.cos(a), cy + 225 * math.sin(a)
        c.circle(bx, by, 9, STEEL_XD)
        c.circle(bx - 2.5, by - 2.5, 3, WHITE, 0.85)
    # everything inside the glass is clipped to the porthole
    c.clip = (cx * SS, cy * SS, 204 * SS)
    stars = [(150, 190, 3), (230, 150, 2.4), (360, 170, 3), (440, 250, 2.4),
             (120, 320, 2.2), (470, 360, 2.6), (410, 130, 2), (190, 250, 2),
             (320, 205, 2.2), (455, 440, 2.2), (140, 430, 2.4)]
    for sx, sy, sr in stars:
        c.circle(sx, sy, sr, WHITE, 0.9)
    c.star4(428, 196, 15, hx("#ffe9a8"), 0.95)
    c.star4(158, 262, 11, WHITE, 0.9)
    # Earth rising in the lower half of the window
    ex, ey, er = 300, 520, 196
    c.circle(ex, ey, er + 10, ATMOS, 0.35)
    c.circle(ex, ey, er, EARTH)
    c.ellipse(ex - 70, ey - 120, 150, 90, hx("#5db2f2"), 0.55)
    # continents (blobs of overlapping ellipses)
    for bx, by, brx, bry, ang in [
            (215, 420, 74, 46, -0.5), (262, 462, 58, 40, 0.4),
            (185, 478, 44, 30, 0.2), (378, 448, 66, 42, 0.5),
            (420, 505, 48, 34, -0.3), (322, 540, 70, 44, 0.1),
            (240, 565, 52, 32, -0.4)]:
        c.ellipse(bx, by, brx, bry, LAND, 1.0, ang)
        c.ellipse(bx - 8, by - 8, brx * 0.55, bry * 0.55, hx("#6fd894"), 0.8, ang)
    # cloud swirls
    for bx, by, brx, ang in [(215, 398, 62, -0.25), (378, 410, 70, 0.2),
                              (300, 492, 76, -0.1), (428, 552, 56, 0.3),
                              (196, 532, 50, 0.15), (336, 600, 66, -0.2)]:
        for dx, dy, rr in ((-0.55, 4, 0.42), (-0.18, -6, 0.55),
                           (0.22, -4, 0.5), (0.58, 5, 0.38)):
            c.ellipse(bx + dx * brx, by + dy, brx * rr, 15, CLOUD, 0.82, ang)
    # terminator shading, lower right
    c.ellipse(ex + 120, ey + 90, 170, 170, hx("#0b2c5e"), 0.35)
    c.clip = None
    # glass sheen
    c.ring(cx, cy, 196, 26, WHITE, 0.10, math.radians(150), math.radians(235))
    c.ring(cx, cy, 178, 12, WHITE, 0.08, math.radians(160), math.radians(220))


def floating_bits(c):
    # broth droplets: amber spheres with a highlight
    for x, y, r in [(726, 238, 13), (806, 318, 10), (158, 690, 12),
                    (238, 790, 9), (900, 560, 11), (664, 150, 9),
                    (96, 590, 8), (880, 180, 8)]:
        c.circle(x, y, r, BROTH, 0.92)
        c.circle(x - r * 0.35, y - r * 0.35, r * 0.32, WHITE, 0.85)
    # scallion rings
    for x, y in [(770, 428), (212, 640), (852, 470), (300, 856)]:
        c.circle(x, y, 11, hx("#bff0c8"))
        c.ring(x, y, 9, 6, hx("#3da653"))
    # narutomaki slice escaping at upper right
    c.circle(838, 250, 30, WHITE)
    c.ring(838, 250, 29, 5, PINK)
    pts = []
    for i in range(60):
        t = i / 59
        a = t * math.tau * 1.8
        r = 3 + 17 * t
        pts.append((838 + r * math.cos(a), 250 + r * math.sin(a)))
    c.polyline(pts, 6, PINK_D)
    # halved egg drifting left
    c.ellipse(150, 786, 40, 30, WHITE, 1.0, -0.5)
    c.circle(150, 786, 17, GOLD)
    c.circle(144, 780, 5, hx("#ffe08a"))
    # motion arcs
    c.ring(838, 250, 46, 5, ATMOS, 0.5, math.radians(200), math.radians(300))
    c.ring(150, 786, 56, 5, ATMOS, 0.45, math.radians(20), math.radians(110))


def corgi(c):
    # ---- backpack peeking behind the suit
    c.rrect(352, 520, 92, 210, 34, TEAL_D)
    c.rrect(366, 548, 64, 60, 16, TEAL)
    c.circle(398, 668, 13, GOLD)
    c.circle(398, 706, 9, RED)
    # ---- legs first (behind torso), splayed in zero-g
    # left leg kicked out to the side
    c.line(520, 800, 408, 866, 86, SUIT_SH)
    c.line(520, 796, 412, 860, 78, SUIT)
    c.line(468, 812, 438, 862, 20, ORANGE)          # stripe band
    c.ellipse(388, 878, 52, 34, TEAL, 1.0, 0.55)    # boot
    c.ellipse(372, 892, 40, 22, TEAL_D, 1.0, 0.55)
    # right leg bent down
    c.line(656, 806, 700, 916, 86, SUIT_SH)
    c.line(656, 802, 696, 910, 78, SUIT)
    c.line(648, 878, 716, 862, 20, ORANGE)
    c.ellipse(706, 942, 54, 32, TEAL, 1.0, -0.15)
    c.ellipse(712, 958, 44, 20, TEAL_D, 1.0, -0.15)
    # ---- torso: chubby suit
    c.ellipse(590, 688, 168, 162, SUIT_SH)
    c.ellipse(584, 680, 162, 156, SUIT)
    c.ellipse(584, 726, 104, 92, hx("#e8eff8"))     # belly panel
    # chest control pack
    c.rrect(512, 606, 148, 104, 22, TEAL_D)
    c.rrect(522, 616, 128, 84, 16, hx("#eaf6f4"))
    c.circle(552, 644, 14, RED); c.circle(592, 644, 14, GOLD)
    c.circle(632, 644, 14, TEAL)
    for i, col in enumerate((RED, GOLD, TEAL, hx("#5db2f2"))):
        c.rrect(536 + i * 30, 672, 20, 12, 5, col)
    # name patch
    c.rrect(500, 742, 104, 40, 10, NAVY)
    draw_text(c, "CORGI-1", 552, 752, 2.6, GOLD)
    # paw-print mission patch
    c.circle(724, 616, 27, RED)
    c.circle(724, 616, 27, RED_D, 0.0)
    c.ellipse(724, 624, 11, 9, CREAM)
    for dx, dy in ((-13, -8), (0, -13), (13, -8)):
        c.circle(724 + dx, 616 + dy, 5, CREAM)
    # belt + hose
    c.ring(584, 700, 150, 20, ORANGE, 1.0, math.radians(25), math.radians(155))
    c.bezier((520, 640), (430, 660), (420, 760), (500, 800), 17, STEEL_D)
    c.bezier((520, 640), (430, 660), (420, 760), (500, 800), 10, STEEL)
    # ---- left arm waving hello
    c.line(452, 640, 356, 548, 74, SUIT_SH)
    c.line(456, 636, 362, 548, 66, SUIT)
    c.line(372, 612, 420, 560, 18, TEAL)
    c.circle(344, 532, 40, CREAM)                    # paw
    for dx, dy in ((-26, -26), (0, -36), (26, -26)):
        c.ellipse(344 + dx, 532 + dy, 15, 20, CREAM)
    c.ellipse(344, 540, 17, 13, PINK)                # paw pad
    for dx, dy in ((-26, -26), (0, -36), (26, -26)):
        c.circle(344 + dx, 528 + dy, 6.5, PINK)
    # ---- right arm reaching to the chopsticks
    c.line(716, 656, 806, 724, 74, SUIT_SH)
    c.line(714, 650, 800, 716, 66, SUIT)
    c.line(736, 716, 788, 656, 18, TEAL)
    c.circle(816, 730, 38, CREAM)                    # paw gripping sticks
    c.ellipse(800, 712, 16, 12, PINK, 1.0, 0.6)

    # ---- head inside the helmet bubble
    hx_c, hy_c = 584, 372
    # ears: tall corgi triangles with rounded tips
    for sgn in (-1, 1):
        ex = hx_c + sgn * 108
        c.polygon([(ex - 58, hy_c - 66), (ex + sgn * 6, hy_c - 212),
                   (ex + 62, hy_c - 52)], ORANGE_D)
        c.polygon([(ex - 46, hy_c - 70), (ex + sgn * 4, hy_c - 196),
                   (ex + 50, hy_c - 58)], ORANGE)
        c.polygon([(ex - 24, hy_c - 78), (ex + sgn * 2, hy_c - 162),
                   (ex + 28, hy_c - 70)], PINK)
        c.circle(ex + sgn * 4, hy_c - 198, 17, ORANGE)
    # head
    c.ellipse(hx_c, hy_c + 6, 152, 138, ORANGE_D)
    c.ellipse(hx_c, hy_c, 148, 134, ORANGE)
    # white blaze + muzzle
    c.ellipse(hx_c, hy_c - 66, 44, 74, CREAM)
    c.ellipse(hx_c, hy_c + 66, 96, 72, CREAM)
    c.ellipse(hx_c - 96, hy_c + 44, 44, 52, CREAM, 0.9, 0.4)
    c.ellipse(hx_c + 96, hy_c + 44, 44, 52, CREAM, 0.9, -0.4)
    # blush
    c.ellipse(hx_c - 104, hy_c + 38, 30, 17, PINK, 0.75, 0.25)
    c.ellipse(hx_c + 104, hy_c + 38, 30, 17, PINK, 0.75, -0.25)
    # eyes: big, glancing down-right at the noodles
    for sgn in (-1, 1):
        ex = hx_c + sgn * 62
        c.ellipse(ex, hy_c - 14, 27, 34, WHITE)
        c.ellipse(ex + 11, hy_c - 1, 19, 25, INK)
        c.circle(ex + 17, hy_c - 13, 7, WHITE)
        c.circle(ex + 2, hy_c + 8, 3.6, WHITE)
        # raised happy brow
        c.ring(ex, hy_c - 52, 30, 9, ORANGE_XD, 1.0,
               math.radians(205), math.radians(330))
    # nose + open slurping mouth
    c.ellipse(hx_c, hy_c + 42, 30, 21, INK)
    c.ellipse(hx_c - 9, hy_c + 35, 10, 6, WHITE, 0.75, -0.4)
    c.ellipse(hx_c + 6, hy_c + 96, 46, 34, hx("#7a2e35"))   # mouth
    c.ellipse(hx_c + 6, hy_c + 112, 34, 20, PINK_D)         # tongue
    c.ellipse(hx_c - 14, hy_c + 74, 18, 7, WHITE)           # teeth
    # freckles
    for dx, dy in ((-58, 58), (-44, 70), (58, 58), (44, 70)):
        c.circle(hx_c + dx, hy_c + dy, 3.4, ORANGE_D, 0.8)
    # helmet bubble + collar
    c.circle(hx_c, hy_c - 16, 216, hx("#bfe3ff"), 0.13)
    c.ring(hx_c, hy_c - 16, 216, 13, STEEL, 0.95)
    c.ring(hx_c, hy_c - 16, 216, 5, WHITE, 0.9,
           math.radians(150), math.radians(245))
    c.ring(hx_c, hy_c - 16, 188, 30, WHITE, 0.16,
           math.radians(155), math.radians(225))
    c.ellipse(hx_c - 128, hy_c - 138, 52, 22, WHITE, 0.5, -0.7)
    # collar ring under helmet
    c.ellipse(hx_c, hy_c + 202, 122, 30, STEEL_D)
    c.ellipse(hx_c, hy_c + 196, 122, 28, STEEL)
    c.ellipse(hx_c, hy_c + 208, 92, 11, TEAL)
    c.circle(hx_c - 108, hy_c + 198, 9, GOLD)
    c.circle(hx_c + 108, hy_c + 198, 9, GOLD)


def ramen(c):
    # cup, lower right, tilted as it drifts
    cx, cy = 812, 856
    c.ellipse(cx + 6, cy + 96, 118, 26, hx("#060d1e"), 0.35)
    # cup body (trapezoid) with outline pass
    c.polygon([(cx - 122, cy - 62), (cx + 122, cy - 62),
               (cx + 92, cy + 104), (cx - 92, cy + 104)], RED_D)
    c.polygon([(cx - 114, cy - 62), (cx + 114, cy - 62),
               (cx + 86, cy + 96), (cx - 86, cy + 96)], RED)
    # label band + text
    c.polygon([(cx - 104, cy + 2), (cx + 104, cy + 2),
               (cx + 97, cy + 52), (cx - 97, cy + 52)], CREAM)
    draw_text(c, "RAMEN", cx, cy + 13, 4.2, RED_D)
    c.star4(cx - 78, cy - 30, 13, GOLD)
    c.star4(cx + 78, cy - 30, 13, GOLD)
    # broth surface + noodle mound
    c.ellipse(cx, cy - 62, 122, 34, RED_D)
    c.ellipse(cx, cy - 66, 114, 30, BROTH)
    c.ellipse(cx, cy - 72, 92, 26, NOODLE)
    for i in range(7):
        yy = cy - 88 + i * 7
        pts = [(cx - 78 + j * 13, yy + 5 * math.sin(j * 1.7 + i)) for j in range(13)]
        c.polyline(pts, 6, NOODLE_D if i % 2 else NOODLE)
    # toppings on the mound
    c.circle(cx - 58, cy - 82, 19, WHITE)
    c.ring(cx - 58, cy - 82, 18, 4, PINK)
    c.circle(cx - 58, cy - 82, 6, PINK_D)
    c.ellipse(cx + 56, cy - 80, 24, 17, WHITE, 1.0, 0.3)
    c.circle(cx + 56, cy - 80, 10, GOLD)
    for dx in (-18, 8, 30):
        c.ring(cx + dx, cy - 92, 8, 5, hx("#58c96b"))
    # peel-back lid flap
    c.polygon([(cx + 96, cy - 78), (cx + 168, cy - 128),
               (cx + 128, cy - 52), (cx + 104, cy - 56)], STEEL)
    c.polygon([(cx + 100, cy - 76), (cx + 158, cy - 118),
               (cx + 126, cy - 58)], hx("#e8eff8"))

    # safety tether so lunch cannot drift away
    c.bezier((668, 812), (700, 884), (640, 940), (716, 922), 7, GOLD)
    c.circle(716, 922, 9, STEEL_D)
    # chopsticks from the paw, lifting a noodle bundle to the mouth
    paw = (816, 730); mouth = (612, 470)
    for off in (-13, 13):
        c.line(paw[0] + off, paw[1] + 26, 700 + off, 560, 11, hx("#8a5a33"))
        c.line(paw[0] + off, paw[1] + 26, 700 + off, 560, 5, hx("#b57e4a"))
    # the lifted noodle bundle: wavy strands from sticks to mouth + cup
    for k in range(6):
        xoff = -26 + k * 11
        pts = []
        for i in range(25):
            t = i / 24
            x = (700 + xoff) * (1 - t) + (mouth[0] + xoff * 0.35) * t
            y = 566 * (1 - t) + (mouth[1] + 6) * t
            x += 13 * math.sin(t * 9 + k * 1.3) * (1 - t * 0.5)
            pts.append((x, y))
        c.polyline(pts, 7.5, NOODLE_D)
        c.polyline(pts, 4.5, NOODLE)
    for k in range(4):  # strands trailing back down into the cup
        xoff = -18 + k * 12
        pts = []
        for i in range(21):
            t = i / 20
            x = (700 + xoff) * (1 - t) + (cx - 30 + xoff) * t
            y = 570 * (1 - t) + (cy - 84) * t
            x += 16 * math.sin(t * 8 + k * 2.0)
            pts.append((x, y))
        c.polyline(pts, 7, NOODLE_D)
        c.polyline(pts, 4.2, NOODLE)
    # paw fingers wrapped over the chopstick handles
    c.circle(824, 722, 34, CREAM)
    for dx, dy in ((-20, -18), (2, -26), (22, -14)):
        c.ellipse(824 + dx, 722 + dy, 13, 17, CREAM)
    c.ellipse(824, 732, 15, 11, PINK)
    # one runaway strand curling away with a droplet
    pts = []
    for i in range(31):
        t = i / 30
        a = t * math.tau * 1.15
        r = 8 + 44 * t
        pts.append((726 + r * math.cos(a + 2.4), 452 + r * math.sin(a + 2.4)))
    c.polyline(pts, 7, NOODLE_D)
    c.polyline(pts, 4.2, NOODLE)
    # steam hearts (zero-g steam curls)
    for sx, sy, s in [(742, 640, 1.0), (884, 668, 0.8), (660, 700, 0.7)]:
        pts = [(sx + 14 * s * math.sin(i / 4.5), sy - i * 4.2 * s)
               for i in range(16)]
        c.polyline(pts, 6 * s, WHITE, 0.5)


def sign(c):
    # little wall sign, top right
    c.rrect(700, 56, 292, 86, 18, hx("#0d2147"))
    c.rrect(700, 56, 292, 86, 18, GOLD, 0.0)
    for (x, y) in [(716, 72), (976, 72), (716, 126), (976, 126)]:
        c.circle(x, y, 5, STEEL_D)
    draw_text(c, "ZERO-G", 846, 70, 3.4, GOLD)
    draw_text(c, "RAMEN BREAK!", 846, 102, 3.4, WHITE)
    # blinking wall lights
    for x, col in [(620, RED), (652, GOLD), (684, TEAL)]:
        c.circle(x, 92, 10, col)
        c.circle(x - 3, 89, 3.4, WHITE, 0.9)


def render():
    c = Canvas(W * SS, H * SS)
    background(c)
    window_earth(c)
    sign(c)
    floating_bits(c)
    corgi(c)
    ramen(c)
    # downsample 2x -> 1024
    out = bytearray(W * H * 3)
    src, sw = c.px, c.w
    for y in range(H):
        r0 = (2 * y) * sw * 3
        r1 = (2 * y + 1) * sw * 3
        o = y * W * 3
        for x in range(W):
            i0 = r0 + x * 6; i1 = r1 + x * 6
            out[o] = (src[i0] + src[i0 + 3] + src[i1] + src[i1 + 3]) >> 2
            out[o + 1] = (src[i0 + 1] + src[i0 + 4] + src[i1 + 1] + src[i1 + 4]) >> 2
            out[o + 2] = (src[i0 + 2] + src[i0 + 5] + src[i1 + 2] + src[i1 + 5]) >> 2
            o += 3
    return bytes(out)


def png_bytes(rgb):
    raw = b"".join(b"\x00" + rgb[y * W * 3:(y + 1) * W * 3] for y in range(H))

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xffffffff))

    ihdr = struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) +
            chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))


def main():
    data = png_bytes(render())
    out_dir = "/output" if os.path.isdir("/output") and os.access("/output", os.W_OK) \
        else os.path.join(os.path.dirname(os.path.abspath(__file__)), "output")
    os.makedirs(out_dir, exist_ok=True)
    path = os.path.join(out_dir, "entry.png")
    with open(path, "wb") as f:
        f.write(data)
    print(f"wrote {path} ({len(data)} bytes, {W}x{H})")


if __name__ == "__main__":
    main()
