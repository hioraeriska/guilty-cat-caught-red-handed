#!/usr/bin/env python3
"""Caught Red-Handed: The Guilty Cat.

Draws one dense, close-up comedy scene with only the Python standard
library: a huge orange tabby, one paw still on the knocked-over mug,
eyes sliding sideways, insisting gravity did it. The picture is
rendered at double size and box-downsampled for smooth edges, then
written as a 1024x1024 PNG.
"""

import math
import os
import struct
import zlib

SIZE = 1024
SS = 2
W = SIZE * SS
H = SIZE * SS

INK = (58, 34, 28)
CREAM = (255, 243, 214)


def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


class Canvas:
    def __init__(self):
        self.px = bytearray(W * H * 3)

    def span(self, y, x0, x1, color, alpha=1.0):
        if y < 0 or y >= H:
            return
        x0 = max(0, int(x0))
        x1 = min(W - 1, int(x1))
        if x1 < x0:
            return
        base = (y * W + x0) * 3
        if alpha >= 0.999:
            row = bytes(color) * (x1 - x0 + 1)
            self.px[base:base + len(row)] = row
        else:
            inv = 1.0 - alpha
            for x in range(x0, x1 + 1):
                i = (y * W + x) * 3
                self.px[i] = int(self.px[i] * inv + color[0] * alpha)
                self.px[i + 1] = int(self.px[i + 1] * inv + color[1] * alpha)
                self.px[i + 2] = int(self.px[i + 2] * inv + color[2] * alpha)

    def rect(self, x, y, w, h, color, alpha=1.0):
        for yy in range(int(y * SS), int((y + h) * SS)):
            self.span(yy, x * SS, (x + w) * SS, color, alpha)

    def ellipse(self, cx, cy, rx, ry, color, alpha=1.0, grad=None):
        y0 = int((cy - ry) * SS)
        y1 = int((cy + ry) * SS)
        for yy in range(y0, y1 + 1):
            t = (yy / SS - cy) / ry if ry else 0.0
            if abs(t) > 1.0:
                continue
            half = rx * math.sqrt(max(0.0, 1.0 - t * t))
            c = mix(grad[0], grad[1], (t + 1.0) / 2.0) if grad else color
            self.span(yy, (cx - half) * SS, (cx + half) * SS, c, alpha)

    def ring(self, cx, cy, rx, ry, width, color, a0=0.0, a1=360.0, alpha=1.0):
        steps = max(24, int(abs(a1 - a0) * 1.6))
        for i in range(steps + 1):
            ang = math.radians(a0 + (a1 - a0) * i / steps)
            x = cx + rx * math.cos(ang)
            y = cy + ry * math.sin(ang)
            self.ellipse(x, y, width / 2.0, width / 2.0, color, alpha)

    def polygon(self, pts, color, alpha=1.0, grad=None):
        ys = [p[1] for p in pts]
        y0 = int(min(ys) * SS)
        y1 = int(max(ys) * SS)
        n = len(pts)
        span_y = max(1.0, max(ys) - min(ys))
        for yy in range(y0, y1 + 1):
            y = yy / SS
            nodes = []
            for i in range(n):
                x1, yy1 = pts[i]
                x2, yy2 = pts[(i + 1) % n]
                if (yy1 <= y < yy2) or (yy2 <= y < yy1):
                    nodes.append(x1 + (y - yy1) * (x2 - x1) / (yy2 - yy1))
            nodes.sort()
            c = color
            if grad:
                c = mix(grad[0], grad[1], (y - min(ys)) / span_y)
            for i in range(0, len(nodes) - 1, 2):
                self.span(yy, nodes[i] * SS, nodes[i + 1] * SS, c, alpha)

    def line(self, x1, y1, x2, y2, width, color, alpha=1.0):
        dist = math.hypot(x2 - x1, y2 - y1)
        steps = max(2, int(dist * SS / max(2.0, width)))
        for i in range(steps + 1):
            t = i / steps
            self.ellipse(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t,
                         width / 2.0, width / 2.0, color, alpha)

    def polyline(self, pts, width, color, alpha=1.0):
        for i in range(len(pts) - 1):
            self.line(pts[i][0], pts[i][1], pts[i + 1][0], pts[i + 1][1],
                      width, color, alpha)

    def blob(self, cx, cy, rx, ry, wobble, seed, color, alpha=1.0, grad=None):
        pts = []
        for i in range(56):
            ang = 2.0 * math.pi * i / 56
            r = 1.0 + wobble * math.sin(ang * 3 + seed) \
                + wobble * 0.6 * math.sin(ang * 5 + seed * 2.7)
            pts.append((cx + rx * r * math.cos(ang),
                        cy + ry * r * math.sin(ang)))
        self.polygon(pts, color, alpha, grad)
        return pts

    def outline_ellipse(self, cx, cy, rx, ry, width, color):
        self.ring(cx, cy, rx, ry, width, color)

    def speckle(self, cx, cy, rx, ry, count, color, alpha, seed, rmax=3.0):
        state = seed & 0x7FFFFFFF
        for _ in range(count):
            state = (state * 1103515245 + 12345) & 0x7FFFFFFF
            u = state / 0x7FFFFFFF
            state = (state * 1103515245 + 12345) & 0x7FFFFFFF
            v = state / 0x7FFFFFFF
            ang = u * 2.0 * math.pi
            rad = math.sqrt(v) * 0.96
            x = cx + rx * rad * math.cos(ang)
            y = cy + ry * rad * math.sin(ang)
            r = 1.2 + (state % 100) / 100.0 * rmax
            self.ellipse(x, y, r, r * 0.7, color, alpha)


# Stroke glyphs in a unit box; y grows downward.
GLYPHS = {
    "A": [[(0, 1), (.5, 0), (1, 1)], [(.22, .66), (.78, .66)]],
    "B": [[(0, 0), (0, 1)], [(0, 0), (.62, 0), (.85, .22), (.62, .48), (0, .48)],
          [(0, .48), (.7, .48), (.92, .74), (.68, 1), (0, 1)]],
    "C": [[(.92, .18), (.62, 0), (.28, .08), (0, .38), (0, .66), (.3, .95),
           (.66, 1), (.95, .84)]],
    "D": [[(0, 0), (0, 1)], [(0, 0), (.58, 0), (.95, .3), (.95, .7),
           (.58, 1), (0, 1)]],
    "E": [[(.9, 0), (0, 0), (0, 1), (.92, 1)], [(0, .5), (.72, .5)]],
    "F": [[(.9, 0), (0, 0), (0, 1)], [(0, .5), (.7, .5)]],
    "G": [[(.95, .2), (.64, 0), (.28, .08), (0, .4), (0, .68), (.3, .96),
           (.68, 1), (.98, .82), (.98, .55), (.58, .55)]],
    "H": [[(0, 0), (0, 1)], [(1, 0), (1, 1)], [(0, .5), (1, .5)]],
    "I": [[(.5, 0), (.5, 1)], [(.15, 0), (.85, 0)], [(.15, 1), (.85, 1)]],
    "K": [[(0, 0), (0, 1)], [(.95, 0), (0, .55)], [(.35, .42), (1, 1)]],
    "L": [[(0, 0), (0, 1), (.92, 1)]],
    "M": [[(0, 1), (0, 0), (.5, .62), (1, 0), (1, 1)]],
    "N": [[(0, 1), (0, 0), (1, 1), (1, 0)]],
    "O": [[(.5, 0), (.88, .12), (1, .5), (.88, .88), (.5, 1), (.12, .88),
           (0, .5), (.12, .12), (.5, 0)]],
    "P": [[(0, 1), (0, 0), (.68, 0), (.95, .24), (.68, .52), (0, .52)]],
    "R": [[(0, 1), (0, 0), (.68, 0), (.95, .24), (.68, .52), (0, .52)],
          [(.45, .52), (1, 1)]],
    "S": [[(.92, .16), (.6, 0), (.2, .1), (.08, .36), (.4, .52), (.82, .62),
           (.92, .84), (.58, 1), (.12, .9)]],
    "T": [[(0, 0), (1, 0)], [(.5, 0), (.5, 1)]],
    "U": [[(0, 0), (0, .72), (.3, 1), (.7, 1), (1, .72), (1, 0)]],
    "V": [[(0, 0), (.5, 1), (1, 0)]],
    "W": [[(0, 0), (.22, 1), (.5, .35), (.78, 1), (1, 0)]],
    "X": [[(0, 0), (1, 1)], [(1, 0), (0, 1)]],
    "Y": [[(0, 0), (.5, .45), (1, 0)], [(.5, .45), (.5, 1)]],
    ".": [[(.5, .96), (.52, .96)]],
    "!": [[(.5, 0), (.5, .68)], [(.5, .96), (.52, .96)]],
    "'": [[(.55, 0), (.42, .3)]],
}


def draw_text(cv, text, cx, cy, size, color, width=None, tracking=0.74):
    width = width or size * 0.17
    total = (len(text) - 1) * size * tracking + size * 0.62
    x = cx - total / 2.0
    for ch in text.upper():
        if ch != " " and ch in GLYPHS:
            for seg in GLYPHS[ch]:
                pts = [(x + px * size * 0.62, cy - size / 2.0 + py * size)
                       for px, py in seg]
                cv.polyline(pts, width, color)
        x += size * tracking
    return total


def drop(cv, x, y, s, color, alpha=0.95):
    pts = [(x, y - s * 1.5)]
    for i in range(1, 20):
        ang = math.pi * i / 20.0
        pts.append((x + s * math.sin(ang) * 0.82,
                    y - s * 0.2 + s * 1.05 * (1 - math.cos(ang)) / 2.0))
    for i in range(19, 0, -1):
        ang = math.pi * i / 20.0
        pts.append((x - s * math.sin(ang) * 0.82,
                    y - s * 0.2 + s * 1.05 * (1 - math.cos(ang)) / 2.0))
    cv.polygon(pts, color, alpha)
    cv.ellipse(x - s * 0.3, y + s * 0.45, s * 0.18, s * 0.3,
               (255, 255, 255), 0.75)


def paw_print(cv, x, y, s, angle, color, alpha=0.85):
    ca, sa = math.cos(angle), math.sin(angle)

    def rot(dx, dy):
        return (x + dx * ca - dy * sa, y + dx * sa + dy * ca)

    main = rot(0, s * 0.35)
    cv.ellipse(main[0], main[1], s * 0.62, s * 0.5, color, alpha)
    for dx, dy in ((-0.72, -0.42), (-0.25, -0.72), (0.28, -0.72), (0.74, -0.4)):
        p = rot(dx * s, dy * s)
        cv.ellipse(p[0], p[1], s * 0.24, s * 0.32, color, alpha)


def bean(cv, x, y, s, angle):
    cv.ellipse(x, y, s, s * 0.72, (92, 52, 30))
    ca, sa = math.cos(angle), math.sin(angle)
    cv.line(x - s * 0.8 * ca, y - s * 0.8 * sa, x + s * 0.8 * ca,
            y + s * 0.8 * sa, 3.5, (52, 28, 16))


def steam(cv, x, y, s, color=(168, 196, 222)):
    pts = []
    for i in range(31):
        t = i / 30.0
        pts.append((x + math.sin(t * 5.2) * 16 * s * (0.4 + t),
                    y - t * 118 * s))
    cv.polyline(pts, 11 * s, color, 0.55)
    cv.polyline(pts, 5 * s, color, 0.8)


def background(cv):
    # Warm kitchen wall, vertical gradient.
    for yy in range(H):
        t = yy / H
        if t < 0.62:
            c = mix((255, 224, 178), (246, 183, 130), t / 0.62)
        else:
            c = mix((176, 106, 62), (128, 72, 40), (t - 0.62) / 0.38)
        cv.span(yy, 0, W - 1, c)
    # Wallpaper dots on the wall.
    for row in range(9):
        for col in range(14):
            x = 38 + col * 76 + (38 if row % 2 else 0)
            y = 36 + row * 68
            if y < 620:
                cv.ellipse(x, y, 5, 5, (255, 240, 205), 0.35)
    # Window with blinds, upper right, morning light.
    cv.rect(742, 42, 244, 300, (94, 58, 42))
    cv.rect(756, 56, 216, 272, (186, 228, 238))
    cv.ellipse(905, 118, 42, 42, (255, 226, 120))
    cv.polygon([(756, 328), (830, 238), (900, 300), (972, 252), (972, 328)],
               (140, 196, 168))
    for i in range(7):
        y = 66 + i * 38
        cv.rect(756, y, 216, 13, (255, 248, 230), 0.82)
        cv.rect(756, y + 13, 216, 4, (150, 170, 180), 0.6)
    cv.rect(858, 56, 10, 272, (94, 58, 42))
    # Crooked picture frame, upper left: the crime scene before.
    cv.polygon([(52, 66), (252, 40), (272, 196), (72, 224)], (96, 58, 40))
    cv.polygon([(70, 80), (238, 58), (254, 182), (86, 206)], (255, 244, 214))
    cv.ellipse(162, 122, 44, 38, (244, 148, 62))
    cv.polygon([(126, 98), (104, 62), (146, 82)], (244, 148, 62))
    cv.polygon([(196, 96), (220, 62), (178, 80)], (244, 148, 62))
    cv.ellipse(146, 118, 7, 10, INK)
    cv.ellipse(180, 118, 7, 10, INK)
    cv.ring(163, 140, 16, 10, 5, INK, 15, 165)
    draw_text(cv, "GOOD CAT", 163, 192, 25, (120, 76, 52), 4.5)
    # Wall clock.
    cv.ellipse(660, 112, 56, 56, (255, 250, 238))
    cv.outline_ellipse(660, 112, 56, 56, 9, (96, 58, 40))
    for i in range(12):
        a = i * math.pi / 6
        cv.line(660 + 42 * math.cos(a), 112 + 42 * math.sin(a),
                660 + 50 * math.cos(a), 112 + 50 * math.sin(a), 4, INK)
    cv.line(660, 112, 660, 74, 7, INK)
    cv.line(660, 112, 692, 128, 7, (196, 52, 44))
    cv.ellipse(660, 112, 7, 7, INK)
    # Shelf with jars and a plant, left.
    cv.rect(28, 330, 250, 16, (122, 74, 44))
    for x, col, hh in ((58, (210, 84, 62), 74), (122, (84, 150, 160), 92),
                       (190, (238, 188, 84), 66)):
        cv.rect(x, 330 - hh, 48, hh, col)
        cv.rect(x - 3, 322 - hh, 54, 12, (94, 58, 42))
        cv.rect(x + 8, 330 - hh + 16, 12, hh - 28, (255, 255, 255), 0.35)
    cv.polygon([(238, 330), (248, 292), (282, 292), (292, 330)], (188, 92, 58))
    for dx, dy in ((-26, -58), (0, -76), (28, -56), (-12, -44), (16, -42)):
        cv.line(265, 296, 265 + dx, 296 + dy, 7, (74, 142, 84))
        cv.ellipse(265 + dx, 296 + dy, 17, 10, (92, 168, 96))
    # Table: planks in perspective plus a checked cloth runner.
    for i in range(6):
        y = 650 + i * 66
        cv.line(0, y, 1024, y - 26, 5, (104, 58, 34), 0.75)
    for x in range(-200, 1200, 190):
        cv.line(x, 1024, x + 130, 636, 4, (104, 58, 34), 0.45)
    cv.polygon([(0, 742), (1024, 700), (1024, 800), (0, 852)],
               (250, 238, 218), 0.92)
    for i in range(9):
        x = i * 128
        cv.polygon([(x, 748 - i * 2), (x + 58, 746 - i * 2),
                    (x + 58, 838 - i * 2), (x, 846 - i * 2)],
                   (214, 92, 78), 0.5)
    cv.speckle(512, 840, 520, 190, 500, (90, 50, 28), 0.16, 991, 2.4)


def speech(cv):
    # The alibi, big enough to read at thumbnail size.
    cv.ellipse(518, 104, 468, 80, (70, 44, 36), 0.28)
    cv.ellipse(512, 96, 468, 80, (255, 252, 244))
    cv.outline_ellipse(512, 96, 468, 80, 8, INK)
    cv.polygon([(452, 168), (520, 168), (486, 252)], (255, 252, 244))
    cv.line(452, 168, 486, 252, 7, INK)
    cv.line(520, 168, 486, 252, 7, INK)
    draw_text(cv, "GRAVITY DID IT.", 512, 96, 66, (176, 44, 38), 12)
    # Whistling notes: pretending to mind its own business.
    for x, y, s in ((96, 268, 1.0), (150, 222, 0.78), (918, 392, 0.85)):
        cv.ellipse(x, y, 17 * s, 13 * s, (70, 96, 140))
        cv.line(x + 15 * s, y - 4 * s, x + 15 * s, y - 58 * s, 7 * s,
                (70, 96, 140))
        cv.polygon([(x + 15 * s, y - 58 * s), (x + 44 * s, y - 46 * s),
                    (x + 15 * s, y - 30 * s)], (70, 96, 140))


def cat_body(cv):
    orange = (246, 150, 62)
    dark = (205, 104, 38)
    # Puffed tail curling up the left side, striped.
    tail = [(196, 930), (96, 880), (62, 748), (84, 612), (140, 520)]
    cv.polyline(tail, 104, INK)
    cv.polyline(tail, 88, orange)
    for x, y in ((88, 800), (76, 700), (98, 600)):
        cv.line(x - 34, y + 18, x + 36, y - 22, 17, dark, 0.9)
    cv.ellipse(146, 512, 46, 54, CREAM)
    # Body and cream chest.
    cv.ellipse(440, 868, 336, 252, orange, grad=((252, 170, 84), (224, 118, 44)))
    cv.outline_ellipse(440, 868, 336, 252, 9, INK)
    cv.ellipse(442, 900, 196, 178, (255, 238, 205),
               grad=((255, 246, 222), (246, 220, 182)))
    for i, x in enumerate((250, 320, 560, 630)):
        cv.line(x, 730 + (i % 2) * 26, x + (26 if x < 440 else -26),
                806 + (i % 2) * 20, 16, dark, 0.75)
    cv.speckle(440, 860, 320, 240, 650, (190, 92, 34), 0.20, 4242, 2.6)
    # Raised left paw, toe beans to camera: the universal surrender.
    cv.line(252, 800, 138, 648, 92, INK)
    cv.line(252, 800, 138, 648, 76, orange)
    pass  # surrender paw itself is drawn after the head
    # Front feet at the bottom edge.
    for cx in (318, 548):
        cv.ellipse(cx, 1006, 104, 52, orange)
        cv.outline_ellipse(cx, 1006, 104, 52, 8, INK)
        for dx in (-42, 0, 42):
            cv.line(cx + dx, 972, cx + dx, 1004, 6, dark)


def cat_head(cv):
    orange = (248, 156, 66)
    dark = (202, 100, 36)
    # Ears flattened sideways in guilt.
    for side in (-1, 1):
        base_x = 440 + side * 196
        tip_x = 440 + side * 372
        pts = [(base_x, 300), (tip_x, 356), (440 + side * 262, 478),
               (440 + side * 150, 420)]
        cv.polygon(pts, INK)
        inner = [(base_x + side * 8, 322), (tip_x - side * 34, 364),
                 (440 + side * 248, 452), (440 + side * 160, 414)]
        cv.polygon(inner, orange)
        pink = [(base_x + side * 30, 348), (tip_x - side * 88, 378),
                (440 + side * 232, 434)]
        cv.polygon(pink, (244, 150, 156))
    # Huge head, cheek fluff.
    cv.ellipse(440, 468, 308, 272, orange,
               grad=((255, 180, 96), (236, 130, 52)))
    for side in (-1, 1):
        for i in range(3):
            y = 540 + i * 62
            cv.polygon([(440 + side * 272, y - 34),
                        (440 + side * 356, y + 6),
                        (440 + side * 258, y + 40)], orange)
    cv.outline_ellipse(440, 468, 308, 272, 10, INK)
    # Forehead and cheek stripes.
    for dx, ln in ((-118, 74), (-58, 96), (0, 108), (58, 96), (118, 74)):
        cv.line(440 + dx, 222, 440 + dx * 0.82, 222 + ln, 19, dark, 0.9)
    for side in (-1, 1):
        for i in range(3):
            y = 520 + i * 54
            cv.line(440 + side * 292, y, 440 + side * 196, y + 18, 15,
                    dark, 0.8)
    cv.speckle(440, 468, 296, 260, 900, (196, 96, 36), 0.16, 777, 2.4)
    # Cream muzzle.
    cv.ellipse(440, 618, 176, 112, (255, 240, 212),
               grad=((255, 248, 228), (248, 226, 188)))
    # Enormous eyes, pupils slid hard toward the mug.
    for cx in (322, 558):
        cv.ellipse(cx, 452, 94, 108, (255, 255, 252))
        cv.outline_ellipse(cx, 452, 94, 108, 9, INK)
        cv.ellipse(cx + 42, 486, 46, 58, (84, 150, 92))
        cv.ellipse(cx + 48, 492, 25, 40, (24, 20, 20))
        cv.ellipse(cx + 36, 464, 13, 17, (255, 255, 255))
        cv.ellipse(cx + 62, 512, 7, 9, (255, 255, 255), 0.9)
        # Heavy upper lid, angled in worry.
        cv.ring(cx, 452, 94, 108, 15, INK, 180, 360)
    # Raised, slanted guilty brows.
    cv.polyline([(238, 330), (322, 300), (404, 332)], 17, (146, 72, 32))
    cv.polyline([(476, 332), (558, 300), (642, 330)], 17, (146, 72, 32))
    # Nose, wavy grimace, one fang, coffee drip on the chin.
    cv.polygon([(404, 576), (476, 576), (440, 618)], (232, 104, 122))
    cv.polyline([(404, 576), (476, 576), (440, 618), (404, 576)], 6, INK)
    cv.line(440, 618, 440, 640, 7, INK)
    grimace = []
    for i in range(41):
        x = 352 + i * (176 / 40.0)
        grimace.append((x, 656 + math.sin(i * 1.55) * 11))
    cv.polyline(grimace, 9, INK)
    cv.polygon([(488, 650), (514, 650), (500, 692)], (255, 255, 250))
    cv.polyline([(488, 650), (514, 650), (500, 692)], 4, INK)
    drop(cv, 440, 716, 17, (96, 54, 28))
    # Bent whiskers.
    for side in (-1, 1):
        for i, dy in enumerate((-30, 4, 38)):
            x0 = 440 + side * 120
            mid = (440 + side * 268, 596 + dy + (14 if i == 1 else 0))
            end = (440 + side * 392, 580 + dy * 1.7)
            cv.polyline([(x0, 600 + dy), mid, end], 6, (255, 250, 238), 0.95)
    # Panic sweat drops flying off the head.
    for x, y, s in ((118, 330, 24), (176, 252, 18), (716, 300, 22),
                    (766, 392, 16), (96, 452, 15)):
        drop(cv, x, y, s, (110, 190, 232), 0.92)


def mug_and_spill(cv):
    coffee = (94, 52, 28)
    # Glossy spill flooding the foreground, dripping off the table edge.
    cv.blob(790, 918, 300, 118, 0.10, 1.7, coffee,
            grad=((122, 70, 36), (74, 38, 20)))
    cv.blob(640, 856, 190, 62, 0.14, 4.1, coffee, 0.96)
    cv.polygon([(918, 986), (986, 978), (978, 1024), (928, 1024)], coffee)
    cv.ellipse(952, 1012, 16, 12, coffee)
    for x, y, rx in ((700, 900, 120), (850, 952, 150), (620, 848, 70)):
        cv.ellipse(x, y, rx, 13, (255, 226, 186), 0.4)
    # Splash droplets and beans.
    for x, y, r in ((548, 800, 13), (596, 764, 9), (972, 800, 12),
                    (1010, 872, 9), (520, 884, 10), (664, 972, 8)):
        cv.ellipse(x, y, r, r * 0.78, coffee)
    for x, y, a in ((560, 946, 0.6), (626, 990, 2.2), (980, 742, 1.1),
                    (516, 828, 2.8), (896, 1002, 0.2)):
        bean(cv, x, y, 17, a)
    # Coffee paw prints: the trail leads straight to the suspect.
    paw_print(cv, 610, 902, 30, -0.5, (255, 238, 210), 0.9)
    paw_print(cv, 700, 946, 34, -0.35, (255, 238, 210), 0.9)
    paw_print(cv, 806, 982, 38, -0.2, (255, 238, 210), 0.9)
    # The knocked-over mug on its side: open mouth facing the spill,
    # handle arched on top, base to the right. Unmistakably a mug.
    cv.ring(828, 648, 92, 70, 36, INK, 175, 365)
    cv.ring(828, 648, 92, 70, 21, (196, 52, 44), 175, 365)
    body = [(692, 652), (918, 618), (918, 842), (692, 868)]
    cv.polygon(body, (204, 56, 48), grad=((232, 92, 70), (166, 36, 34)))
    cv.line(692, 652, 918, 618, 10, INK)
    cv.line(692, 868, 918, 842, 10, INK)
    # Base of the mug (right end) with a cream stripe.
    cv.ellipse(918, 730, 54, 112, (178, 42, 38))
    cv.outline_ellipse(918, 730, 54, 112, 9, INK)
    cv.ellipse(918, 730, 30, 82, (150, 32, 30))
    cv.line(884, 624, 884, 838, 15, (255, 240, 214), 0.9)
    # Open mouth: cream rim, dark coffee inside, pouring lip.
    cv.ellipse(692, 760, 62, 110, (255, 244, 222))
    cv.outline_ellipse(692, 760, 62, 110, 10, INK)
    cv.ellipse(700, 766, 42, 84, coffee)
    cv.ellipse(682, 714, 20, 42, (255, 240, 214), 0.8)
    cv.polygon([(648, 824), (700, 856), (660, 902), (622, 866)], coffee)
    # Paw-print emblem, crack and gloss on the body.
    paw_print(cv, 796, 742, 46, 0.15, (255, 240, 214), 0.97)
    cv.polyline([(852, 640), (826, 686), (856, 720), (834, 776)], 6,
                (120, 26, 24))
    cv.polyline([(716, 684), (848, 656)], 17, (255, 255, 255), 0.38)
    # Steam still rising: it was fresh, and everyone knows it.
    steam(cv, 612, 716, 1.0)
    steam(cv, 668, 664, 0.75)


def guilty_arm(cv):
    orange = (248, 156, 66)
    # Arm reaching behind the mug so the mouth stays readable.
    cv.line(624, 824, 782, 652, 96, INK)
    cv.line(624, 824, 782, 652, 80, orange)
    for x, y in ((676, 764), (716, 716)):
        cv.line(x - 26, y + 30, x + 30, y - 26, 15, (202, 100, 36), 0.85)


def guilty_paw(cv):
    orange = (248, 156, 66)
    # Paw STILL resting on top of the mug. Case closed.
    cv.ellipse(798, 618, 80, 58, orange, grad=((255, 180, 96), (236, 130, 52)))
    cv.outline_ellipse(798, 618, 80, 58, 8, INK)
    for dx in (-46, -16, 16, 46):
        cv.line(798 + dx, 576, 798 + dx, 612, 7, (202, 100, 36))
    # Coffee on the paw, dripping.
    cv.ellipse(756, 648, 30, 18, (94, 52, 28), 0.9)
    drop(cv, 742, 690, 13, (94, 52, 28))


def surrender_paw(cv):
    orange = (248, 156, 66)
    cv.ellipse(118, 596, 82, 96, orange, grad=((252, 172, 88), (232, 126, 50)))
    cv.outline_ellipse(118, 596, 82, 96, 8, INK)
    cv.ellipse(118, 628, 37, 31, (244, 138, 148))
    for dx, dy in ((-50, -40), (-18, -62), (18, -62), (50, -40)):
        cv.ellipse(118 + dx, 596 + dy, 16, 20, (244, 138, 148))
        cv.outline_ellipse(118 + dx, 596 + dy, 16, 20, 4, (190, 92, 104))


def collar(cv):
    # Red collar, gold bell and a name tag that protests too much.
    cv.ring(440, 668, 224, 128, 36, INK, 18, 162)
    cv.ring(440, 668, 224, 128, 24, (196, 52, 44), 18, 162)
    cv.ellipse(440, 806, 34, 34, (250, 196, 72))
    cv.outline_ellipse(440, 806, 34, 34, 6, (160, 108, 30))
    cv.line(414, 820, 466, 820, 6, (160, 108, 30))
    cv.ellipse(440, 834, 8, 8, (120, 78, 24))
    cv.ellipse(556, 786, 62, 32, (250, 220, 130))
    cv.outline_ellipse(556, 786, 62, 32, 5, (160, 108, 30))
    draw_text(cv, "NOT ME", 556, 786, 25, (146, 84, 28), 5)


def props(cv):
    # Soaked papers and a splattered laptop, bottom left.
    cv.polygon([(36, 884), (300, 852), (338, 984), (66, 1024)], (255, 252, 244))
    cv.polyline([(36, 884), (300, 852), (338, 984), (66, 1024), (36, 884)],
                6, (150, 130, 112))
    for i in range(5):
        y = 906 + i * 22
        cv.line(70, y, 268 - i * 14, y - 10, 6, (170, 180, 196))
    cv.blob(238, 930, 74, 40, 0.18, 2.2, (94, 52, 28), 0.82)
    draw_text(cv, "TAXES", 168, 1002, 32, (176, 44, 38), 7)
    # Croissant plate, sugar cubes, spoon: breakfast, ruined.
    cv.ellipse(142, 842, 112, 38, (255, 252, 244))
    cv.outline_ellipse(142, 842, 112, 38, 6, (150, 130, 112))
    for dx, r in ((-58, 34), (-20, 44), (22, 44), (60, 32)):
        cv.ellipse(142 + dx, 822, r, r * 0.72, (222, 156, 82))
        cv.ring(142 + dx, 822, r * 0.62, r * 0.44, 6, (176, 110, 52), 200, 340)
    for x, y in ((330, 972), (372, 990), (348, 946)):
        cv.polygon([(x, y), (x + 34, y - 10), (x + 42, y + 22), (x + 8, y + 32)],
                   (255, 255, 252))
        cv.polyline([(x, y), (x + 34, y - 10), (x + 42, y + 22),
                     (x + 8, y + 32), (x, y)], 4, (190, 180, 166))
    cv.ellipse(452, 972, 34, 20, (206, 214, 224))
    cv.line(480, 962, 566, 918, 13, (206, 214, 224))
    cv.ellipse(452, 968, 20, 11, (94, 52, 28), 0.8)
    # Tipped plant pot, top right of the table.
    cv.polygon([(936, 566), (1006, 540), (1024, 612), (962, 640)],
               (188, 92, 58))
    cv.blob(952, 640, 62, 22, 0.2, 3.3, (96, 64, 40), 0.95)
    for dx, dy in ((-44, 26), (-16, 44), (18, 40)):
        cv.line(972, 612, 972 + dx, 612 + dy, 7, (74, 142, 84))
        cv.ellipse(972 + dx, 612 + dy, 18, 11, (92, 168, 96))


def vignette(cv):
    # Soft dark corners so the cat pops like a flash photo.
    for yy in range(0, H, 2):
        y = yy / SS
        for xx in range(0, W, 2):
            x = xx / SS
            d = math.hypot((x - 512) / 640.0, (y - 512) / 640.0)
            if d > 0.92:
                a = min(0.34, (d - 0.92) * 0.55)
                for dy in (0, 1):
                    i = ((yy + dy) * W + xx) * 3
                    for dx in (0, 1):
                        j = i + dx * 3
                        cv.px[j] = int(cv.px[j] * (1 - a))
                        cv.px[j + 1] = int(cv.px[j + 1] * (1 - a))
                        cv.px[j + 2] = int(cv.px[j + 2] * (1 - a))


def render():
    cv = Canvas()
    background(cv)
    cat_body(cv)
    props(cv)
    guilty_arm(cv)
    mug_and_spill(cv)
    cat_head(cv)
    surrender_paw(cv)
    collar(cv)
    guilty_paw(cv)
    speech(cv)
    vignette(cv)
    return cv


def png_bytes(cv):
    # Box-downsample SS x SS, then encode with filter 0 rows.
    raw = bytearray()
    px = cv.px
    for y in range(SIZE):
        raw.append(0)
        row0 = (y * SS) * W * 3
        row1 = (y * SS + 1) * W * 3
        for x in range(SIZE):
            i0 = row0 + x * SS * 3
            i1 = row1 + x * SS * 3
            for ch in range(3):
                raw.append((px[i0 + ch] + px[i0 + 3 + ch] +
                            px[i1 + ch] + px[i1 + 3 + ch] + 2) // 4)

    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data +
                struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) +
            chunk(b"IDAT", zlib.compress(bytes(raw), 9)) +
            chunk(b"IEND", b""))


def main():
    data = png_bytes(render())
    targets = []
    env_dir = os.environ.get("MAKEFUN_OUTPUT_DIR")
    if env_dir:
        targets.append(os.path.join(env_dir, "entry.png"))
    targets.append("/output/entry.png")
    targets.append(os.path.join(os.getcwd(), "entry.png"))
    written = []
    seen = set()
    for path in targets:
        real = os.path.abspath(path)
        if real in seen:
            continue
        seen.add(real)
        try:
            os.makedirs(os.path.dirname(real), exist_ok=True)
            with open(real, "wb") as fh:
                fh.write(data)
            written.append(real)
        except OSError:
            continue
    if not written:
        raise SystemExit("no writable output path")
    print("wrote", len(data), "bytes to", ", ".join(written))


if __name__ == "__main__":
    main()
