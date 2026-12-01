"""Stickman animation: Kaf the caveman discovers fire (30 s, 1280x720, 30 fps).

Every frame is drawn with Pillow (2x supersampled) and piped to ffmpeg.
Run:  python3 stickman/make_video.py [output.mp4] [--still SECONDS out.png]
"""
import math
import os
import random
import subprocess
import sys

import arabic_reshaper
from bidi.algorithm import get_display
from PIL import Image, ImageDraw, ImageFont

W, H, FPS, DURATION = 1280, 720, 30, 30
SS = 2  # supersampling factor for smooth lines
GROUND = 610
HERE = os.path.dirname(os.path.abspath(__file__))
FONT_BLACK = os.path.join(HERE, "fonts", "NotoSansArabic-Black.ttf")
FONT_BOLD = os.path.join(HERE, "fonts", "NotoSansArabic-Bold.ttf")
FONT_SYM = os.path.join(HERE, "fonts", "DejaVuSans-Bold.ttf")  # for ! and ?

INK = (20, 20, 20)
FIRE_COLS = [(214, 40, 20), (247, 120, 20), (255, 196, 40), (255, 240, 150)]

_font_cache = {}


def font(path, size):
    key = (path, size)
    if key not in _font_cache:
        _font_cache[key] = ImageFont.truetype(
            path, size * SS, layout_engine=ImageFont.Layout.BASIC)
    return _font_cache[key]


def ar(text):
    """Shape Arabic letters and put them in visual order."""
    return get_display(arabic_reshaper.reshape(text))


# ---------------------------------------------------------------- helpers
def clamp(v, a=0.0, b=1.0):
    return max(a, min(b, v))


def smooth(t):
    t = clamp(t)
    return t * t * (3 - 2 * t)


def seg(t, a, b):
    """Progress 0..1 of t inside [a, b], eased."""
    return smooth((t - a) / (b - a))


def lerp(a, b, k):
    return a + (b - a) * k


def mix(c1, c2, k):
    return tuple(int(lerp(x, y, k)) for x, y in zip(c1, c2))


class Canvas:
    """Thin wrapper that scales coordinates by SS."""

    def __init__(self, img):
        self.img = img
        self.d = ImageDraw.Draw(img)

    def line(self, pts, w=8, fill=INK):
        p = [(x * SS, y * SS) for x, y in pts]
        self.d.line(p, fill=fill, width=int(w * SS), joint="curve")
        r = w * SS / 2
        for x, y in (p[0], p[-1]):
            self.d.ellipse((x - r, y - r, x + r, y + r), fill=fill)

    def circle(self, cx, cy, r, fill=None, outline=INK, w=8):
        self.d.ellipse(((cx - r) * SS, (cy - r) * SS, (cx + r) * SS, (cy + r) * SS),
                       fill=fill, outline=outline, width=int(w * SS) if outline else 0)

    def poly(self, pts, fill):
        self.d.polygon([(x * SS, y * SS) for x, y in pts], fill=fill)

    def arc(self, box, a0, a1, w=5, fill=INK):
        x0, y0, x1, y1 = box
        self.d.arc((x0 * SS, y0 * SS, x1 * SS, y1 * SS), a0, a1, fill=fill, width=int(w * SS))

    def text(self, cx, cy, s, size, fill=INK, path=FONT_BLACK, anchor="mm"):
        self.d.text((cx * SS, cy * SS), ar(s), font=font(path, size), fill=fill, anchor=anchor)

    def symbol(self, cx, cy, s, size, fill=INK):
        self.d.text((cx * SS, cy * SS), s, font=font(FONT_SYM, size), fill=fill, anchor="mm")


# ---------------------------------------------------------------- stickman
def limb(origin, a1, l1, a2, l2, facing):
    """Two-segment limb. Angles in degrees from straight down, + = forward."""
    x0, y0 = origin
    r1, r2 = math.radians(a1), math.radians(a2)
    x1, y1 = x0 + facing * l1 * math.sin(r1), y0 + l1 * math.cos(r1)
    x2, y2 = x1 + facing * l2 * math.sin(r2), y1 + l2 * math.cos(r2)
    return [(x0, y0), (x1, y1), (x2, y2)]


def stickman(c, x, ground, pose, facing=1, s=1.0, face="neutral", hair="spiky",
             shake=0.0, t=0.0):
    """Draw one caveman stickman.

    pose: dict with legs (thigh/shin angles), arms, 'sit', 'lean'.
    """
    jx = math.sin(t * 90) * shake
    jy = math.cos(t * 70) * shake * 0.4
    x += jx
    head_r, torso = 30 * s, 82 * s
    thigh, shin, up, low = 52 * s, 52 * s, 44 * s, 42 * s
    w = 9 * s

    if pose.get("sit"):
        hip = (x, ground - 28 * s + jy)
        legs = [limb(hip, 82, thigh, 5, shin * 0.55, facing),
                limb(hip, 75, thigh, 10, shin * 0.55, facing)]
    else:
        bob = pose.get("bob", 0) * s
        hip = (x, ground - (thigh + shin) * 0.97 + bob + jy)
        legs = [limb(hip, pose["l1"][0], thigh, pose["l1"][1], shin, facing),
                limb(hip, pose["l2"][0], thigh, pose["l2"][1], shin, facing)]

    lean = math.radians(pose.get("lean", 0))
    neck = (hip[0] + facing * torso * math.sin(lean), hip[1] - torso * math.cos(lean))
    head = (neck[0] + facing * head_r * math.sin(lean) * 1.1,
            neck[1] - head_r * 1.05)
    shoulder = (lerp(neck[0], hip[0], 0.12), lerp(neck[1], hip[1], 0.12))
    arms = [limb(shoulder, pose["a1"][0], up, pose["a1"][1], low, facing),
            limb(shoulder, pose["a2"][0], up, pose["a2"][1], low, facing)]

    # back limbs first so they sit behind the body
    c.line(arms[1], w)
    c.line(legs[1], w)
    c.line([hip, neck], w)
    c.line(legs[0], w)
    # loincloth
    hx, hy = hip
    c.poly([(hx - 17 * s, hy - 16 * s), (hx + 17 * s, hy - 16 * s),
            (hx + 13 * s, hy + 14 * s), (hx + 2 * s, hy + 6 * s),
            (hx - 8 * s, hy + 16 * s), (hx - 15 * s, hy + 4 * s)], fill=(110, 70, 35))
    for dx, dy in ((-6, -6), (6, 0), (-2, 6)):
        c.circle(hx + dx * s, hy + dy * s, 2.6 * s, fill=(60, 35, 15), outline=None)
    c.line(arms[0], w)

    # head
    hx, hy = head
    if hair == "spiky":
        spikes = []
        for i in range(7):
            a = math.radians(-160 + i * 23)
            r = head_r * (1.42 if i % 2 == 0 else 1.0)
            spikes.append((hx + r * math.cos(a), hy + r * math.sin(a) - 2 * s))
        c.poly([(hx - head_r, hy)] + spikes + [(hx + head_r, hy)], fill=INK)
    elif hair == "bun":
        c.circle(hx - facing * head_r * 0.55, hy - head_r * 1.05, head_r * 0.45,
                 fill=INK, outline=None)
    elif hair == "beard":
        c.poly([(hx - head_r * 0.6, hy + head_r * 0.4), (hx + head_r * 0.9 * facing, hy + head_r * 0.4),
                (hx + head_r * 0.2 * facing, hy + head_r * 1.5)], fill=INK)
    c.circle(hx, hy, head_r, fill=(255, 255, 255), w=w)

    ex = hx + facing * head_r * 0.35
    ey = hy - head_r * 0.15
    if face == "scared":
        for dx in (-0.22, 0.22):
            c.circle(ex + dx * head_r, ey - 3 * s, 6 * s, fill=(255, 255, 255), w=3 * s)
            c.circle(ex + dx * head_r, ey - 3 * s, 2.5 * s, fill=INK, outline=None)
        c.circle(ex, hy + head_r * 0.45, 6 * s, fill=INK, outline=None)
    else:
        for dx in (-0.22, 0.22):
            c.circle(ex + dx * head_r, ey, 3.6 * s, fill=INK, outline=None)
        my = hy + head_r * 0.42
        if face == "smile":
            c.arc((ex - 13 * s, my - 14 * s, ex + 13 * s, my + 6 * s), 20, 160, w=4 * s)
        elif face == "cold":
            pts = [(ex - 11 * s + i * 5.5 * s, my + (3 if i % 2 else -3) * s) for i in range(5)]
            c.line(pts, 3 * s)
        elif face == "curious":
            c.circle(ex + 2 * s, my, 4 * s, fill=None, w=3 * s)
        else:
            c.line([(ex - 8 * s, my), (ex + 8 * s, my)], 3.5 * s)
    return head


def walk_pose(phase, amp=28, arm_amp=32):
    sn = math.sin(phase)
    k1 = max(0, -math.sin(phase)) * 35
    k2 = max(0, math.sin(phase)) * 35
    return {
        "l1": (sn * amp, sn * amp - k1),
        "l2": (-sn * amp, -sn * amp - k2),
        "a1": (-sn * arm_amp, -sn * arm_amp + 25),
        "a2": (sn * arm_amp, sn * arm_amp + 25),
        "bob": -abs(math.cos(phase)) * 5,
    }


STAND = {"l1": (6, 0), "l2": (-6, 0), "a1": (12, 25), "a2": (-10, 20)}


def cold_pose(t):
    # arms hugging the chest
    p = dict(STAND)
    p["a1"] = (40, 150 + math.sin(t * 60) * 4)
    p["a2"] = (30, 140)
    return p


# ---------------------------------------------------------------- scenery
random.seed(7)
TREES = [(80, 1.1), (230, 0.85), (520, 0.75), (1180, 1.05)]
STRUCK_X = 950
FIRE_X = 950
SNOW = [(random.uniform(0, W), random.uniform(0, H), random.uniform(1.5, 4),
         random.uniform(40, 90)) for _ in range(90)]
GRASS = [(random.uniform(0, W), random.uniform(6, 14)) for _ in range(70)]


def tree(c, x, s, canopy=True, burnt=0.0, col=None):
    trunk_h = 190 * s
    col = col or mix(INK, (60, 60, 60), burnt)
    c.line([(x, GROUND), (x, GROUND - trunk_h)], 14 * s, fill=col)
    c.line([(x, GROUND - trunk_h * 0.55), (x + 40 * s, GROUND - trunk_h * 0.8)], 9 * s, fill=col)
    c.line([(x, GROUND - trunk_h * 0.7), (x - 36 * s, GROUND - trunk_h * 0.95)], 9 * s, fill=col)
    if canopy:
        cy = GROUND - trunk_h - 35 * s
        for dx, dy, r in ((0, 0, 70), (-55, 25, 50), (55, 25, 50), (0, -45, 50)):
            c.circle(x + dx * s, cy + dy * s, r * s, fill=(255, 255, 255), outline=col, w=8 * s)


def flame_shape(cx, base, height, width, t, seed):
    """Polygon of a flickering flame tongue."""
    pts = []
    n = 14
    for i in range(n + 1):
        k = i / n
        a = math.pi * k
        wob = (math.sin(t * 9 + seed * 3 + k * 7) * 0.18 +
               math.sin(t * 14.3 + seed * 5.1 + k * 11) * 0.10)
        r = width * (0.5 + wob * 0.4)
        x = cx - math.cos(a) * r
        y = base - math.sin(a) * r * 0.6
        pts.append((x, y))
    tip_x = cx + math.sin(t * 7 + seed) * width * 0.35
    tip_y = base - height * (0.85 + 0.15 * math.sin(t * 11 + seed * 2))
    left = [(cx - width * 0.5, base), (cx - width * 0.35, base - height * 0.45),
            (tip_x, tip_y), (cx + width * 0.35, base - height * 0.45 + math.sin(t * 10 + seed) * 6),
            (cx + width * 0.5, base)]
    return left + list(reversed(pts))


def fire(c, cx, base, size, t):
    if size <= 0.01:
        return
    tongues = [(-0.45, 0.7), (0.45, 0.75), (-0.2, 0.95), (0.2, 0.9), (0, 1.1)]
    for layer, col in enumerate(FIRE_COLS):
        sc = 1.0 - layer * 0.22
        for i, (ox, hh) in enumerate(tongues):
            h = 150 * size * hh * sc * (0.9 + 0.1 * math.sin(t * 13 + i))
            wdt = 70 * size * sc
            c.poly(flame_shape(cx + ox * 70 * size * sc, base, h, wdt, t + layer * 0.3, i + layer),
                   fill=col)
    # sparks
    for i in range(int(6 * size)):
        ph = (t * 0.9 + i * 0.37) % 1.0
        sx = cx + math.sin(i * 12.9 + t * 3) * 50 * size
        sy = base - 60 * size - ph * 160 * size
        c.circle(sx, sy, 3 * (1 - ph) + 1, fill=FIRE_COLS[2], outline=None)


def logs(c, cx, base):
    c.line([(cx - 60, base - 2), (cx + 50, base - 18)], 13, fill=(95, 55, 25))
    c.line([(cx + 60, base - 2), (cx - 50, base - 18)], 13, fill=(80, 45, 20))
    for i in range(7):
        a = math.pi * i / 6
        c.circle(cx + math.cos(a) * 85, base + 3, 9, fill=(140, 140, 140), outline=INK, w=3)


def lightning_path(seed):
    rnd = random.Random(seed)
    x, y = STRUCK_X + 120, -10
    pts = [(x, y)]
    target_y = GROUND - 250
    while y < target_y:
        y += rnd.uniform(35, 60)
        x += rnd.uniform(-40, 30) + (STRUCK_X - x) * 0.2
        pts.append((x, min(y, target_y)))
    pts[-1] = (STRUCK_X, target_y)
    return pts


BOLT = lightning_path(3)
BRANCH = lightning_path(11)[:5]


def make_glow():
    size = 900
    g = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    px = g.load()
    half = size / 2
    for yy in range(0, size):
        for xx in range(0, size):
            d = math.hypot(xx - half, yy - half) / half
            if d < 1:
                a = int(110 * (1 - d) ** 2)
                px[xx, yy] = (255, 170, 60, a)
    return g


GLOW = make_glow()


def draw_glow(img, cx, cy, strength):
    if strength <= 0.01:
        return
    size = int(GLOW.width * SS * (0.6 + 0.4 * strength))
    g = GLOW.resize((size, size))
    if strength < 1:
        a = g.getchannel("A").point(lambda v: int(v * strength))
        g.putalpha(a)
    layer = Image.new("RGBA", img.size, (0, 0, 0, 0))
    layer.paste(g, (int(cx * SS - size / 2), int(cy * SS - size / 2)))
    img.alpha_composite(layer)


# ---------------------------------------------------------------- frame
def render(t):
    # sky colour: storm darkens it during the lightning scene
    storm = seg(t, 5, 6.2) * (1 - seg(t, 9.5, 12))
    sky = mix((255, 255, 255), (150, 155, 170), storm)
    img = Image.new("RGBA", (W * SS, H * SS), sky + (255,))
    c = Canvas(img)

    # storm clouds
    if storm > 0.01:
        cloud = mix(sky, (90, 92, 105), storm)
        for cx, cy, r in ((850, 40, 90), (980, 20, 110), (1110, 50, 90), (700, 30, 70)):
            c.circle(cx, cy - (1 - storm) * 120, r, fill=cloud, outline=None)

    # warm glow of the fire
    fire_size = seg(t, 6.7, 8.5) * 1.0
    crown_fire = seg(t, 6.6, 7.5) * (1 - seg(t, 10, 11.5))
    ground_fire = seg(t, 9.5, 11.5)
    if t > 6.6:
        flick = 0.9 + 0.1 * math.sin(t * 17)
        draw_glow(img, FIRE_X, GROUND - 120, (0.5 * crown_fire + ground_fire) * flick)
        c = Canvas(img)

    # ground
    c.line([(-20, GROUND), (W + 20, GROUND)], 7)
    for gx, gh in GRASS:
        c.line([(gx, GROUND), (gx - 4, GROUND - gh)], 3)
        c.line([(gx + 6, GROUND), (gx + 9, GROUND - gh * 0.8)], 3)

    for x, s in TREES:
        tree(c, x, s, col=mix(sky, (150, 150, 150), 1.0))

    # the tree that gets struck
    struck_burnt = seg(t, 7, 11)
    if t < 10.8:
        tree(c, STRUCK_X, 1.15, canopy=t < 7.6, burnt=struck_burnt)
    else:
        # only a burnt stump remains
        c.line([(STRUCK_X + 140, GROUND), (STRUCK_X + 140, GROUND - 60)], 16, fill=(60, 60, 60))
        c.line([(STRUCK_X + 140, GROUND - 60), (STRUCK_X + 150, GROUND - 75)], 10, fill=(60, 60, 60))

    if t > 6.6 and crown_fire > 0.01:
        top = GROUND - 190 * 1.15 - 40
        fire(c, STRUCK_X, top + 60, 1.2 * crown_fire, t)
        fire(c, STRUCK_X - 50, top + 75, 0.7 * crown_fire, t + 1.3)
        fire(c, STRUCK_X + 55, top + 75, 0.7 * crown_fire, t + 2.1)

    # lightning bolt and flash
    if 6.3 <= t < 7.0:
        on = int((t - 6.3) * 20) % 3 != 2
        if on:
            c.line(BOLT, 16, fill=(255, 235, 90))
            c.line(BOLT, 6, fill=(255, 255, 255))
            c.line(BRANCH, 7, fill=(255, 235, 90))

    # ------------------------------------------------ characters
    draw_people(c, img, t, ground_fire)

    # ground fire (campfire) drawn in front of people sitting behind it
    if ground_fire > 0.01:
        logs(c, FIRE_X, GROUND)
        fire(c, FIRE_X, GROUND - 8, ground_fire * 1.0, t)

    # flash overlay
    if 6.3 <= t < 6.75:
        k = 1 - (t - 6.3) / 0.45
        flash = Image.new("RGBA", img.size, (255, 255, 230, int(200 * k)))
        img.alpha_composite(flash)
        c = Canvas(img)

    # snow while it is cold
    snow_k = 1 - seg(t, 4.5, 7)
    if snow_k > 0.01:
        for sx, sy, r, sp in SNOW:
            y = (sy + t * sp) % (GROUND + 20)
            x = sx + math.sin(t * 1.5 + sy) * 12
            c.circle(x, y, r, fill=mix(sky, (150, 175, 210), snow_k), outline=None)

    # ending title
    if t >= 26.6:
        k = seg(t, 26.6, 27.6)
        veil = Image.new("RGBA", img.size, (255, 255, 255, int(235 * k)))
        img.alpha_composite(veil)
        c = Canvas(img)
        k2 = seg(t, 27.0, 28.0)
        size = int(96 + 10 * k2)
        col = mix((255, 255, 255), INK, k2)
        c.text(W / 2, H / 2 - 40 + (1 - k2) * 25, "هكذا بدأ كل شيء", size, fill=col)
        k3 = seg(t, 27.8, 28.6)
        if k3 > 0:
            c.line([(W / 2 - 230 * k3, H / 2 + 60), (W / 2 + 230 * k3, H / 2 + 60)], 6,
                   fill=FIRE_COLS[1])
            fire(c, W / 2, H / 2 + 175, 0.45 * k3, t)

    return img.convert("RGB").resize((W, H), Image.LANCZOS)


def speech(c, x, y, text, size=34):
    c.text(x, y, text, size, path=FONT_BOLD)


def draw_people(c, img, t, ground_fire):
    # ---- Scene 1: Kaf walks in, shivering (0-5 s)
    if t < 5:
        k = seg(t, 0, 4.6)
        x = lerp(-120, 560, k)
        moving = t < 4.6
        pose = walk_pose(t * 7.5) if moving else cold_pose(t)
        if moving:
            pose["a1"] = (45, 145 + math.sin(t * 60) * 4)  # hugs himself while walking
        stickman(c, x, GROUND, pose, 1, face="cold", shake=2.2, t=t)
        # name tag
        if 0.6 < t < 4.8:
            a = seg(t, 0.6, 1.2) * (1 - seg(t, 4.2, 4.8))
            col = mix((255, 255, 255), INK, a)
            c.text(x, GROUND - 335, "كاف", 44, fill=col)
            c.line([(x, GROUND - 305), (x, GROUND - 285)], 4, fill=col)
        if 2.0 < t < 4.6:
            a = seg(t, 2.0, 2.4) * (1 - seg(t, 4.2, 4.6))
            speech(c, x + 110, GROUND - 270 + math.sin(t * 40) * 2, "بررر",
                   size=36) if a > 0.5 else None
        # breath puffs
        for i in range(3):
            ph = (t * 0.8 + i / 3) % 1
            c.circle(x + 45 + ph * 40, GROUND - 255 - ph * 20, 5 + ph * 10,
                     fill=None, outline=mix((255, 255, 255), (170, 185, 205), 1 - ph), w=3)
        return

    # ---- Scene 2: lightning, Kaf jumps back scared (5-12 s)
    if t < 12:
        x = 560
        if t < 6.3:
            stickman(c, x, GROUND, cold_pose(t), 1, face="cold", shake=2.2, t=t)
            if t > 5.3:
                c.symbol(x, GROUND - 320, "?", 50)
        else:
            jump = seg(t, 6.35, 6.7) * (1 - seg(t, 6.7, 7.1))
            back = seg(t, 6.35, 7.3)
            px = x - 150 * back
            pose = {"l1": (-25, -10), "l2": (20, -5), "a1": (150, 160), "a2": (140, 170),
                    "lean": -12}
            if t > 8.5:
                p2 = cold_pose(t)
                p2["lean"] = 6
                pose = p2
            stickman(c, px, GROUND - jump * 70, pose, 1, face="scared" if t < 10 else "curious",
                     shake=4 if t < 8.5 else 1.2, t=t)
            if 6.6 < t < 8.5:
                c.symbol(px + 10, GROUND - 330 - jump * 70, "!", 70)
        return

    # ---- Scene 3: cautious approach, warm hands, smile (12-20 s)
    if t < 20:
        start, stop = 410, FIRE_X - 175
        k = seg(t, 12.3, 16.0)
        x = lerp(start, stop, k)
        if t < 16.0:
            # tiptoe walk: small steps, leaning forward
            pose = walk_pose(t * 4.5, amp=14, arm_amp=10)
            pose["a1"] = (60, 100)
            pose["a2"] = (40, 90)
            pose["lean"] = 10
            face = "curious"
            shake = 1.5 * (1 - k)
        else:
            reach = seg(t, 16.0, 17.2)
            pose = dict(STAND)
            pose["a1"] = (lerp(12, 82, reach), lerp(25, 92, reach))
            pose["a2"] = (lerp(-10, 70, reach), lerp(20, 85, reach))
            pose["lean"] = 5
            face = "smile" if t > 17.4 else "curious"
            shake = 0
        stickman(c, x, GROUND, pose, 1, face=face, shake=shake, t=t)
        if t > 17.6:
            a = seg(t, 17.6, 18.0)
            # little warm hearts / waves above the hands
            for i in range(3):
                ph = (t * 0.7 + i / 3) % 1
                wx = x + 95 + i * 12
                wy = GROUND - 190 - ph * 60
                col = mix((255, 255, 255), FIRE_COLS[1], a * (1 - ph))
                c.arc((wx - 10, wy - 8, wx + 10, wy + 8), 200, 340, w=4, fill=col)
            if t > 18.2:
                speech(c, x, GROUND - 330, "آه دافئ", size=38)
        return

    # ---- Scene 4: Kaf brings friends, they sit around the fire (20-27 s)
    seat_kaf = FIRE_X - 175
    if t < 21.8:
        # Kaf runs off to the left
        k = seg(t, 20.2, 21.8)
        x = lerp(seat_kaf, -150, k)
        pose = walk_pose(t * 10, amp=34, arm_amp=40) if t > 20.2 else dict(STAND)
        stickman(c, x, GROUND, pose, -1 if t > 20.2 else 1, face="smile", t=t)
        if t < 20.6:
            c.symbol(seat_kaf, GROUND - 330, "!", 60)
        return

    # group returns
    k = seg(t, 22.0, 24.6)
    sit = t > 24.9
    group = [
        # (start_x, seat_x, ground, scale, facing_at_seat, hair, delay)
        (-140, seat_kaf, GROUND, 1.0, 1, "spiky", 0.0),
        (-300, FIRE_X - 330, GROUND, 0.88, 1, "bun", 0.15),
        (-460, FIRE_X + 175, GROUND - 22, 0.92, -1, "beard", 0.3),
    ]
    # back-row friend is drawn first (behind the fire)
    order = [2, 1, 0]
    for idx in order:
        sx, seat, gy, s, face_dir, hair, delay = group[idx]
        kk = seg(t, 22.0 + delay, 24.6 + delay * 0.3)
        x = lerp(sx, seat, kk)
        walking = kk < 0.999
        if walking:
            pose = walk_pose(t * 8 + idx, amp=28, arm_amp=30)
            facing = 1
        elif not sit:
            pose = dict(STAND)
            facing = face_dir
        else:
            warm = math.sin(t * 2 + idx) * 6
            pose = {"sit": True, "a1": (75 + warm, 85), "a2": (65, 80), "lean": 3}
            facing = face_dir
        face = "smile" if (not walking) else ("smile" if idx == 0 else "curious")
        stickman(c, x, gy, pose, facing, s=s, face=face, hair=hair, t=t)
    if 22.6 < t < 24.6:
        lead_x = lerp(-140, seat_kaf, k)
        speech(c, lead_x + 20, GROUND - 330, "تعالوا", size=40)


# ---------------------------------------------------------------- main
def main():
    args = sys.argv[1:]
    if args and args[0] == "--still":
        render(float(args[1])).save(args[2])
        return
    out = args[0] if args else "stickman_test.mp4"
    n = FPS * DURATION
    cmd = ["ffmpeg", "-y", "-loglevel", "error", "-f", "rawvideo", "-pix_fmt", "rgb24",
           "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-", "-frames:v", str(n),
           "-c:v", "libx264", "-preset", "medium", "-crf", "18", "-pix_fmt", "yuv420p",
           "-movflags", "+faststart", out]
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
    for i in range(n):
        proc.stdin.write(render(i / FPS).tobytes())
        if i % 90 == 0:
            print(f"frame {i}/{n}", flush=True)
    proc.stdin.close()
    proc.wait()
    print("saved", out)


if __name__ == "__main__":
    main()
