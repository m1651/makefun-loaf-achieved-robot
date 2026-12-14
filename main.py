#!/usr/bin/env python3
"""Loaf Achieved: a flour-dusted kitchen robot hoists its first sourdough.

Pure standard library. Draws at 2x and box-downsamples for soft edges,
then writes a 1024x1024 PNG to /output/entry.png.
"""
import math
import os
import random
import struct
import zlib

SS = 2
SIZE = 1024
W = SIZE * SS


def mix(a, b, t):
    return tuple(int(a[i] + (b[i] - a[i]) * t) for i in range(3))


class Canvas:
    def __init__(self):
        self.px = bytearray(W * W * 3)

    def span(self, y, x0, x1, color, alpha=1.0):
        if y < 0 or y >= W:
            return
        x0 = max(0, int(round(x0)))
        x1 = min(W - 1, int(round(x1)))
        if x1 < x0:
            return
        base = (y * W + x0) * 3
        n = x1 - x0 + 1
        if alpha >= 0.999:
            self.px[base:base + n * 3] = bytes(color) * n
        else:
            inv = 1.0 - alpha
            r, g, b = color
            for i in range(base, base + n * 3, 3):
                self.px[i] = int(self.px[i] * inv + r * alpha)
                self.px[i + 1] = int(self.px[i + 1] * inv + g * alpha)
                self.px[i + 2] = int(self.px[i + 2] * inv + b * alpha)

    def rect(self, x, y, w, h, color, alpha=1.0):
        for yy in range(int(y * SS), int((y + h) * SS)):
            self.span(yy, x * SS, (x + w) * SS - 1, color, alpha)

    def ellipse(self, cx, cy, rx, ry, color, alpha=1.0):
        y0, y1 = int((cy - ry) * SS), int((cy + ry) * SS)
        for yy in range(y0, y1 + 1):
            t = ((yy / SS) - cy) / ry
            if abs(t) > 1:
                continue
            half = rx * math.sqrt(1 - t * t)
            self.span(yy, (cx - half) * SS, (cx + half) * SS, color, alpha)

    def circle(self, cx, cy, r, color, alpha=1.0):
        self.ellipse(cx, cy, r, r, color, alpha)

    def ring(self, cx, cy, rx, ry, thick, color, alpha=1.0):
        y0, y1 = int((cy - ry) * SS), int((cy + ry) * SS)
        irx, iry = rx - thick, ry - thick
        for yy in range(y0, y1 + 1):
            t = ((yy / SS) - cy) / ry
            if abs(t) > 1:
                continue
            half = rx * math.sqrt(1 - t * t)
            ti = ((yy / SS) - cy) / iry if iry > 0 else 2
            if abs(ti) < 1:
                ihalf = irx * math.sqrt(1 - ti * ti)
                self.span(yy, (cx - half) * SS, (cx - ihalf) * SS, color, alpha)
                self.span(yy, (cx + ihalf) * SS, (cx + half) * SS, color, alpha)
            else:
                self.span(yy, (cx - half) * SS, (cx + half) * SS, color, alpha)

    def polygon(self, pts, color, alpha=1.0):
        ys = [p[1] for p in pts]
        for yy in range(int(min(ys) * SS), int(max(ys) * SS) + 1):
            y = yy / SS
            xs = []
            for i in range(len(pts)):
                x1, y1 = pts[i]
                x2, y2 = pts[(i + 1) % len(pts)]
                if (y1 <= y < y2) or (y2 <= y < y1):
                    xs.append(x1 + (y - y1) * (x2 - x1) / (y2 - y1))
            xs.sort()
            for i in range(0, len(xs) - 1, 2):
                self.span(yy, xs[i] * SS, xs[i + 1] * SS, color, alpha)

    def rounded(self, x, y, w, h, r, color, alpha=1.0):
        self.rect(x + r, y, w - 2 * r, h, color, alpha)
        self.rect(x, y + r, w, h - 2 * r, color, alpha)
        for cx, cy in ((x + r, y + r), (x + w - r, y + r),
                       (x + r, y + h - r), (x + w - r, y + h - r)):
            self.circle(cx, cy, r, color, alpha)

    def capsule(self, x1, y1, x2, y2, r, color, alpha=1.0):
        steps = max(2, int(math.hypot(x2 - x1, y2 - y1) / 3))
        for i in range(steps + 1):
            t = i / steps
            self.circle(x1 + (x2 - x1) * t, y1 + (y2 - y1) * t, r, color, alpha)

    def arc(self, cx, cy, r, a0, a1, thick, color, alpha=1.0):
        steps = max(8, int(abs(a1 - a0) * r / 4))
        prev = None
        for i in range(steps + 1):
            a = a0 + (a1 - a0) * i / steps
            p = (cx + r * math.cos(a), cy + r * math.sin(a))
            if prev:
                self.capsule(prev[0], prev[1], p[0], p[1], thick, color, alpha)
            prev = p

    def sparkle(self, cx, cy, r, color, alpha=0.9):
        pts = []
        for i in range(8):
            ang = i * math.pi / 4
            rad = r if i % 2 == 0 else r * 0.28
            pts.append((cx + rad * math.cos(ang), cy + rad * math.sin(ang)))
        self.polygon(pts, color, alpha)

    def gradient(self, top, bottom, y_end=SIZE):
        for yy in range(int(y_end * SS)):
            c = mix(top, bottom, yy / (y_end * SS))
            self.span(yy, 0, W - 1, c)


def blob_points(cx, cy, rx, ry, wobble, phase=0.0, squash_right=0.0):
    pts = []
    for i in range(72):
        a = 2 * math.pi * i / 72
        k = 1 + wobble * math.sin(3 * a + phase) + 0.04 * math.cos(5 * a)
        x = cx + rx * k * math.cos(a)
        y = cy + ry * k * math.sin(a)
        if math.cos(a) > 0.4 and math.sin(a) > -0.2:  # sagging right cheek
            y += squash_right * math.cos(a)
        pts.append((x, y))
    return pts


def draw():
    c = Canvas()
    rng = random.Random(20261214)

    # ---- warm kitchen wall ----
    c.gradient((255, 226, 183), (250, 190, 140))
    # soft sun glow, upper left
    for r, a in ((430, 0.10), (330, 0.12), (240, 0.14)):
        c.circle(210, 210, r, (255, 248, 220), a)
    # wall tiles, faint
    for x in range(0, 1025, 128):
        c.rect(x, 0, 3, 800, (238, 176, 128), 0.35)
    for y in range(0, 801, 128):
        c.rect(0, y, 1024, 3, (238, 176, 128), 0.35)

    # arched window, left
    c.rounded(66, 96, 250, 430, 120, (146, 96, 64))
    c.rounded(84, 114, 214, 394, 104, (255, 243, 205))
    c.ellipse(191, 300, 92, 150, (255, 225, 160), 0.8)
    c.circle(150, 205, 44, (255, 196, 92))
    c.circle(150, 205, 60, (255, 214, 120), 0.35)
    c.polygon([(84, 508), (84, 462), (120, 428), (168, 446), (214, 424),
               (258, 448), (298, 430), (298, 508)], (158, 200, 148))
    c.rect(186, 114, 10, 394, (146, 96, 64))
    c.rect(84, 300, 214, 10, (146, 96, 64))
    # plant on the sill
    c.polygon([(238, 508), (292, 508), (282, 552), (248, 552)], (196, 96, 66))
    for dx, dy, r in ((-24, -34, 22), (0, -52, 26), (26, -36, 22), (2, -24, 24)):
        c.circle(265 + dx, 508 + dy, r, (96, 160, 96))

    # shelf with jars, right
    c.rounded(742, 300, 248, 20, 8, (150, 98, 62))
    c.rounded(742, 470, 248, 20, 8, (150, 98, 62))
    jars = [(772, 214, 58, 86, (244, 231, 205)), (846, 196, 64, 104, (238, 205, 160)),
            (924, 224, 52, 76, (250, 240, 218)), (778, 392, 54, 78, (250, 240, 218)),
            (848, 404, 58, 66, (240, 214, 170)), (922, 384, 56, 86, (244, 231, 205))]
    for x, y, w, h, col in jars:
        c.rounded(x, y, w, h, 14, col)
        c.rounded(x + 4, y - 14, w - 8, 18, 7, (172, 106, 66))
        c.ellipse(x + w / 2, y + h * 0.62, w * 0.32, h * 0.24, (255, 255, 255), 0.55)
    # a small wall clock, clear of the loaf
    c.circle(706, 612, 40, (250, 240, 220))
    c.ring(706, 612, 40, 40, 7, (172, 106, 66))
    c.capsule(706, 612, 706, 586, 5, (120, 76, 48))
    c.capsule(706, 612, 726, 622, 5, (120, 76, 48))
    c.circle(706, 612, 6, (214, 96, 78))

    # bunting across the top
    cols = [(232, 110, 92), (246, 180, 92), (120, 190, 170), (250, 220, 130)]
    prev = None
    for i in range(41):
        t = i / 40
        x = 330 + 620 * t
        y = 66 + 74 * math.sin(math.pi * t)
        if prev:
            c.capsule(prev[0], prev[1], x, y, 3, (150, 100, 66))
        prev = (x, y)
    for i in range(9):
        t = (i + 0.5) / 9
        x = 330 + 620 * t
        y = 66 + 74 * math.sin(math.pi * t)
        c.polygon([(x - 26, y), (x + 26, y), (x, y + 52)], cols[i % 4])

    # ---- counter ----
    c.rect(0, 806, 1024, 218, (176, 112, 72))
    c.rect(0, 806, 1024, 26, (205, 140, 92))
    for y in (872, 938):
        c.rect(0, y, 1024, 5, (150, 92, 56), 0.6)
    # flour dusting on the counter
    for _ in range(90):
        x = rng.uniform(40, 984)
        y = rng.uniform(818, 1000)
        c.ellipse(x, y, rng.uniform(6, 30), rng.uniform(2, 7),
                  (255, 252, 244), rng.uniform(0.12, 0.4))

    # tipped flour bag, lower left, spilling
    c.ellipse(196, 908, 150, 34, (120, 70, 44), 0.35)
    c.polygon([(96, 968), (128, 828), (238, 800), (300, 884), (272, 968)],
              (240, 224, 196))
    c.polygon([(128, 828), (238, 800), (262, 848), (150, 880)], (226, 204, 168))
    c.ellipse(196, 896, 52, 40, (214, 178, 128))
    c.ellipse(196, 896, 40, 29, (240, 224, 196))
    for dx in (-16, 0, 16):  # wheat sprig on the bag
        c.capsule(196 + dx, 918, 196 + dx, 876, 3, (196, 150, 84))
        c.ellipse(196 + dx - 8, 884, 7, 12, (222, 178, 102))
        c.ellipse(196 + dx + 8, 884, 7, 12, (222, 178, 102))
    c.ellipse(330, 952, 96, 26, (255, 252, 244), 0.95)   # spill pile
    c.ellipse(330, 938, 58, 20, (255, 255, 250))
    c.ellipse(420, 968, 52, 14, (255, 252, 244), 0.8)

    # bowl of eggs + rolling pin, lower right
    c.ellipse(852, 946, 128, 30, (120, 70, 44), 0.35)
    for dx, dy in ((-52, -34), (0, -48), (52, -34), (-26, -18), (28, -18)):
        c.ellipse(852 + dx, 918 + dy, 30, 38, (238, 206, 168))
        c.ellipse(844 + dx, 904 + dy, 10, 16, (255, 246, 228), 0.8)
    c.polygon([(724, 918), (980, 918), (936, 992), (768, 992)], (108, 168, 164))
    c.ellipse(852, 918, 128, 24, (88, 146, 142))
    c.capsule(668, 986, 842, 958, 17, (222, 176, 122))
    c.capsule(640, 990, 676, 984, 10, (176, 118, 74))
    c.capsule(836, 959, 872, 953, 10, (176, 118, 74))

    # ================= robot =================
    cx = 512
    # ground shadow
    c.ellipse(cx, 952, 210, 36, (110, 62, 38), 0.4)

    # legs and shoes
    c.capsule(cx - 62, 852, cx - 74, 922, 26, (86, 140, 146))
    c.capsule(cx + 62, 852, cx + 74, 922, 26, (86, 140, 146))
    c.ellipse(cx - 86, 938, 56, 24, (214, 96, 78))
    c.ellipse(cx + 86, 938, 56, 24, (214, 96, 78))
    c.ellipse(cx - 86, 928, 56, 16, (232, 122, 98))
    c.ellipse(cx + 86, 928, 56, 16, (232, 122, 98))

    # arms raised high, holding the board (drawn before body top)
    c.capsule(cx - 128, 660, cx - 244, 330, 30, (86, 140, 146))
    c.capsule(cx + 128, 660, cx + 244, 382, 30, (86, 140, 146))
    c.capsule(cx - 128, 660, cx - 244, 330, 19, (116, 176, 178))
    c.capsule(cx + 128, 660, cx + 244, 382, 19, (116, 176, 178))
    # elbow joints
    c.circle(cx - 200, 492, 34, (70, 122, 130))
    c.circle(cx + 202, 516, 34, (70, 122, 130))
    c.circle(cx - 200, 492, 15, (246, 190, 96))
    c.circle(cx + 202, 516, 15, (246, 190, 96))

    # body: round teal belly
    c.ellipse(cx, 726, 168, 158, (86, 156, 158))
    c.ellipse(cx - 44, 664, 104, 92, (122, 190, 188), 0.75)
    c.ellipse(cx, 726, 168, 158, (0, 0, 0), 0.0)
    c.ring(cx, 726, 168, 158, 7, (64, 118, 124), 0.55)

    # apron, dusted white
    apron = [(cx - 108, 646), (cx + 108, 646), (cx + 132, 812),
             (cx + 84, 862), (cx - 84, 862), (cx - 132, 812)]
    c.polygon(apron, (252, 248, 238))
    c.polygon([(cx - 108, 646), (cx + 108, 646), (cx + 116, 700),
               (cx - 116, 700)], (240, 232, 216))
    # apron straps + bow
    c.capsule(cx - 96, 648, cx - 58, 586, 11, (252, 248, 238))
    c.capsule(cx + 96, 648, cx + 58, 586, 11, (252, 248, 238))
    c.polygon([(cx - 14, 858), (cx - 78, 830), (cx - 70, 884)], (232, 110, 92))
    c.polygon([(cx + 14, 858), (cx + 78, 830), (cx + 70, 884)], (232, 110, 92))
    c.circle(cx, 856, 17, (214, 96, 78))
    # pocket with a tiny wheat stitch
    c.rounded(cx - 46, 758, 92, 66, 16, (244, 236, 220))
    c.capsule(cx, 812, cx, 772, 3.5, (196, 150, 84))
    for dy in (780, 794):
        c.ellipse(cx - 11, dy, 8, 13, (222, 178, 102))
        c.ellipse(cx + 11, dy, 8, 13, (222, 178, 102))
    # heart button
    c.circle(cx - 13, 716, 15, (232, 110, 92))
    c.circle(cx + 13, 716, 15, (232, 110, 92))
    c.polygon([(cx - 26, 722), (cx + 26, 722), (cx, 756)], (232, 110, 92))

    # neck + head
    c.rect(cx - 34, 556, 68, 44, (86, 140, 146))
    # ear knobs
    c.circle(cx - 158, 470, 34, (246, 190, 96))
    c.circle(cx + 158, 470, 34, (246, 190, 96))
    c.circle(cx - 158, 470, 16, (214, 150, 70))
    c.circle(cx + 158, 470, 16, (214, 150, 70))
    # head shell, cream
    c.rounded(cx - 162, 322, 324, 262, 118, (250, 238, 218))
    c.rounded(cx - 162, 322, 324, 262, 118, (255, 255, 255), 0.0)
    c.ellipse(cx - 62, 392, 96, 58, (255, 252, 242), 0.85)
    # face screen
    c.rounded(cx - 128, 372, 256, 178, 84, (44, 62, 74))
    c.ellipse(cx - 52, 424, 74, 40, (86, 116, 128), 0.55)
    # glowing eyes: left wide and hopeful, right squinting with pride
    for r, a in ((46, 0.20), (36, 0.30)):
        c.circle(cx - 58, 452, r, (120, 240, 230), a)
    c.circle(cx - 58, 452, 27, (150, 248, 238))
    c.circle(cx - 66, 442, 10, (255, 255, 255))
    c.arc(cx + 58, 462, 30, math.pi * 1.08, math.pi * 1.92, 10, (150, 248, 238))
    # proud little smile, slightly lopsided like the loaf
    c.arc(cx + 4, 492, 34, math.pi * 0.18, math.pi * 0.86, 8, (150, 248, 238))
    # rosy cheeks
    c.ellipse(cx - 102, 500, 26, 15, (248, 150, 140), 0.75)
    c.ellipse(cx + 104, 496, 26, 15, (248, 150, 140), 0.75)
    # flour smear across the face screen
    c.ellipse(cx + 88, 410, 44, 20, (255, 252, 244), 0.5)
    c.ellipse(cx - 108, 528, 34, 14, (255, 252, 244), 0.45)

    # antenna with a wheat stalk, bent under a flour puff
    c.capsule(cx, 330, cx - 26, 262, 8, (86, 140, 146))
    c.circle(cx - 30, 254, 17, (246, 190, 96))
    c.circle(cx - 36, 248, 6, (255, 230, 170))

    # flour dust all over the robot
    for _ in range(130):
        x = cx + rng.gauss(0, 118)
        y = rng.uniform(330, 870)
        if 372 < y < 550 and abs(x - cx) < 120:
            continue  # keep the face readable
        c.ellipse(x, y, rng.uniform(4, 20), rng.uniform(3, 10),
                  (255, 253, 246), rng.uniform(0.25, 0.75))
    # big flour puff splatted on the left side of the head
    for dx, dy, r in ((-176, 0, 26), (-156, -22, 32), (-128, -12, 28),
                      (-150, 18, 30)):
        c.circle(cx + dx, 440 + dy, r, (255, 253, 246), 0.92)
    c.ellipse(cx - 152, 458, 52, 18, (255, 253, 246), 0.9)

    # hands gripping the board
    c.circle(cx - 244, 330, 36, (250, 238, 218))
    c.circle(cx + 244, 382, 36, (250, 238, 218))
    for hx, hy in ((cx - 244, 330), (cx + 244, 382)):
        for dx in (-20, 0, 20):
            c.capsule(hx + dx, hy - 6, hx + dx, hy - 34, 10, (250, 238, 218))

    # ================= the board + lopsided loaf =================
    # board slopes down to the right, so the loaf is sliding that way
    board = [(196, 300), (828, 352), (838, 394), (206, 342)]
    c.polygon([(x, y + 16) for x, y in board], (140, 90, 54))
    c.polygon(board, (222, 176, 122))
    c.polygon([(196, 300), (828, 352), (832, 370), (200, 318)], (238, 196, 142))
    for t in (0.2, 0.45, 0.7):  # wood grain
        x1 = 240 + 500 * t
        c.capsule(x1, 322 + 44 * t, x1 + 90, 330 + 44 * t, 3, (196, 148, 96), 0.7)
    # flour scattered on the board
    for _ in range(46):
        t = rng.random()
        x = 240 + 540 * t
        y = 312 + 46 * t + rng.uniform(-6, 18)
        c.ellipse(x, y, rng.uniform(5, 22), rng.uniform(2, 6),
                  (255, 253, 246), rng.uniform(0.3, 0.8))

    # fingers curled over the board's front edge
    for hx, hy in ((cx - 244, 336), (cx + 244, 388)):
        c.ellipse(hx, hy, 34, 22, (250, 238, 218))
        for dx in (-20, 0, 20):
            c.capsule(hx + dx, hy - 14, hx + dx, hy + 12, 9, (250, 238, 218))
            c.circle(hx + dx, hy + 12, 8, (240, 224, 198))

    # the loaf: a proud dome on the left, sagging and sliding right.
    # Top edge sampled from a lopsided dome curve; bottom follows the board.
    loaf = []
    for i in range(49):
        t = i / 48
        x = 292 + 468 * t
        dome = math.sin(math.pi * t ** 0.85) ** 0.72
        y = 318 + 40 * t - 196 * dome + 34 * t ** 3
        loaf.append((x, y))
    for i in range(24, -1, -1):
        t = i / 24
        loaf.append((292 + 468 * t, 322 + 42 * t + 10 * math.sin(math.pi * t)))
    c.polygon([(x, y + 14) for x, y in loaf], (146, 88, 44), 0.5)
    c.polygon(loaf, (214, 146, 80))
    # crust shading: soft golden crown, gentle darker base
    c.ellipse(462, 210, 168, 66, (236, 180, 110), 0.55)
    c.ellipse(424, 182, 104, 40, (248, 206, 140), 0.6)
    c.ellipse(520, 330, 206, 34, (188, 116, 58), 0.45)
    # the drooping right cheek, spilling over the board's low edge
    c.ellipse(736, 362, 54, 60, (220, 156, 88))
    c.ellipse(748, 414, 37, 44, (220, 156, 88))
    c.ellipse(726, 372, 30, 44, (238, 186, 118), 0.85)
    c.ellipse(742, 430, 18, 14, (246, 202, 138), 0.9)
    # flour dusting on the crust
    for _ in range(70):
        x = rng.gauss(490, 140)
        y = rng.gauss(212, 40)
        c.ellipse(x, y, rng.uniform(4, 16), rng.uniform(2, 6),
                  (255, 250, 238), rng.uniform(0.2, 0.55))
    # proud scoring slashes, opening pale, each with a soft shadow lip
    for (x, y, ln) in ((392, 202, 54), (496, 172, 64), (600, 190, 56),
                       (684, 230, 42)):
        c.capsule(x - ln / 2, y + 16, x + ln / 2, y - 6, 8, (186, 118, 60), 0.65)
        c.capsule(x - ln / 2, y + 12, x + ln / 2, y - 10, 6, (244, 214, 170))
        c.capsule(x - ln / 2 + 6, y + 10, x + ln / 2 - 6, y - 8, 3,
                  (255, 246, 224))

    # flour motes + sparkles in the air
    for _ in range(120):
        x = rng.uniform(60, 964)
        y = rng.uniform(60, 780)
        c.circle(x, y, rng.uniform(1.6, 4.6), (255, 253, 246),
                 rng.uniform(0.25, 0.8))
    for (x, y, r) in ((238, 250, 26), (806, 196, 30), (872, 330, 20),
                      (160, 560, 20), (884, 600, 24), (330, 128, 18),
                      (700, 96, 20)):
        c.sparkle(x, y, r, (255, 214, 110), 0.95)
        c.circle(x, y, r * 0.22, (255, 246, 214))

    # gentle vignette
    for i in range(26):
        a = 0.012 * (26 - i)
        c.rect(0, i * 2, 1024, 2, (120, 64, 36), a)
        c.rect(0, 1024 - i * 2 - 2, 1024, 2, (120, 64, 36), a)
        c.rect(i * 2, 0, 2, 1024, (120, 64, 36), a)
        c.rect(1024 - i * 2 - 2, 0, 2, 1024, (120, 64, 36), a)
    return c


def encode_png(canvas):
    raw = bytearray()
    px = canvas.px
    for y in range(SIZE):
        raw.append(0)
        row0 = (2 * y) * W * 3
        row1 = (2 * y + 1) * W * 3
        for x in range(SIZE):
            i0 = row0 + 6 * x
            i1 = row1 + 6 * x
            raw.append((px[i0] + px[i0 + 3] + px[i1] + px[i1 + 3]) // 4)
            raw.append((px[i0 + 1] + px[i0 + 4] + px[i1 + 1] + px[i1 + 4]) // 4)
            raw.append((px[i0 + 2] + px[i0 + 5] + px[i1 + 2] + px[i1 + 5]) // 4)

    def chunk(kind, data):
        body = kind + data
        return (struct.pack(">I", len(data)) + body
                + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF))

    ihdr = struct.pack(">IIBBBBB", SIZE, SIZE, 8, 2, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr)
            + chunk(b"IDAT", zlib.compress(bytes(raw), 9))
            + chunk(b"IEND", b""))


def main():
    png = encode_png(draw())
    out = "/output/entry.png"
    try:
        os.makedirs("/output", exist_ok=True)
        with open(out, "wb") as fh:
            fh.write(png)
    except OSError:
        out = "entry.png"
        with open(out, "wb") as fh:
            fh.write(png)
    print(f"wrote {out} ({len(png)} bytes)")


if __name__ == "__main__":
    main()
