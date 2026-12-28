# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Art kit for the AI 短剧生产系统 launch film.

Vector drawing helpers for Skia, the Drama Sprite (小剧灵) pet loader, and the
hero keyframe artwork (rainy-night convenience store, 林夏 in a yellow raincoat)
that travels through every stage of the pipeline.

Easing helpers (`part`, `ease_out`, `ease_io`, `back_out`, `arc`) are adapted
from Cinetic Studio's `stage.py` / `spring.py` (MIT, Leonxlnx/cinetic v3).
"""
import math
import os
import random
from functools import lru_cache
from pathlib import Path

import numpy as np
import skia as sk

W, H, FPS = 1920, 1080, 30
ROOT = Path(__file__).resolve().parents[3]

# ---------------------------------------------------------------- palette ----
INK0, INK1 = "#0b0913", "#0e0b18"
PANEL, PANEL2, PANEL3 = "#15121f", "#1b1728", "#221c35"
CREAM, MUTED, SOFT, DIM = "#f7f1e7", "#a79fb4", "#d6cee3", "#6f6784"
AMBER, ROSE, VIOLET, MINT, BLUE = "#ffb454", "#ff5f7e", "#9c8cff", "#7be8c8", "#6fb5ff"
LINE = "#ffffff"

_FONT_DIR = "/usr/share/fonts/opentype/source-han-cjk"
_FONTS = {
    "sans_r": (_FONT_DIR + "/SourceHanSansSC-Regular.otf", None),
    "sans_m": (_FONT_DIR + "/SourceHanSansSC-Medium.otf", None),
    "sans_b": (os.path.expanduser("~/.local/share/fonts/思源黑体 CN/SourceHanSansCN-Bold.otf"), None),
    "mono_r": (_FONT_DIR + "/SourceHanMono.ttc", 34),
    "mono_m": (_FONT_DIR + "/SourceHanMono.ttc", 44),
    "mono_b": (_FONT_DIR + "/SourceHanMono.ttc", 54),
}
_FALLBACK_FONTS = {
    "sans_r": [(_FONT_DIR + "/NotoSansCJK-Regular.ttc", 2)],
    "sans_m": [(_FONT_DIR + "/NotoSansCJK-Bold.ttc", 2)],
    "sans_b": [(_FONT_DIR + "/NotoSansCJK-Bold.ttc", 2)],
    "mono_r": [("/usr/share/fonts/truetype/noto/NotoSansMono-Regular.ttf", None)],
    "mono_m": [("/usr/share/fonts/truetype/noto/NotoSansMono-Medium.ttf", None)],
    "mono_b": [("/usr/share/fonts/truetype/noto/NotoSansMono-Bold.ttf", None)],
}


# ------------------------------------------------------------ primitives ----
def clamp(x, a=0.0, b=1.0):
    return a if x < a else b if x > b else x


def lerp(a, b, t):
    return a + (b - a) * t


def col(h, a=1.0):
    h = h.lstrip("#")
    return sk.ColorSetARGB(int(round(clamp(a) * 255)), int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16))


def fill(h=None, a=1.0, blur=0.0, shader=None):
    p = sk.Paint(AntiAlias=True)
    if shader is not None:
        p.setShader(shader)
        p.setAlphaf(clamp(a))
    else:
        p.setColor(col(h, a))
    if blur > 0.2:
        p.setMaskFilter(sk.MaskFilter.MakeBlur(sk.BlurStyle.kNormal_BlurStyle, blur))
    return p


def stroke(h, w, a=1.0, cap="round", join="round", dash=None, blur=0.0):
    p = fill(h, a, blur)
    p.setStyle(sk.Paint.kStroke_Style)
    p.setStrokeWidth(w)
    p.setStrokeCap({"round": sk.Paint.kRound_Cap, "butt": sk.Paint.kButt_Cap, "square": sk.Paint.kSquare_Cap}[cap])
    p.setStrokeJoin({"round": sk.Paint.kRound_Join, "miter": sk.Paint.kMiter_Join, "bevel": sk.Paint.kBevel_Join}[join])
    if dash:
        p.setPathEffect(sk.DashPathEffect.Make(list(dash[0]), dash[1] if len(dash) > 1 else 0.0))
    return p


def rect(x, y, w, h):
    return sk.Rect.MakeXYWH(x, y, w, h)


def prect(c, x, y, w, h, paint):
    c.drawRect(rect(x, y, w, h), paint)


def rrect(c, x, y, w, h, r, paint, r2=None):
    rr = sk.RRect.MakeRectXY(rect(x, y, w, h), r, r if r2 is None else r2)
    c.drawRRect(rr, paint)


def line(c, x1, y1, x2, y2, paint):
    c.drawLine(x1, y1, x2, y2, paint)


def circle(c, cx, cy, r, paint):
    c.drawCircle(cx, cy, r, paint)


def oval(c, cx, cy, rx, ry, paint):
    c.drawOval(sk.Rect.MakeLTRB(cx - rx, cy - ry, cx + rx, cy + ry), paint)


def polyline(c, pts, paint):
    p = sk.Path()
    p.moveTo(*pts[0])
    for pt in pts[1:]:
        p.lineTo(*pt)
    c.drawPath(p, paint)


def path_from(pts, close=False):
    p = sk.Path()
    p.moveTo(*pts[0])
    for pt in pts[1:]:
        p.lineTo(*pt)
    if close:
        p.close()
    return p


def lgrad(x0, y0, x1, y1, stops):
    """stops: [(pos, hex, alpha), ...]"""
    return sk.GradientShader.MakeLinear(
        [sk.Point(x0, y0), sk.Point(x1, y1)],
        [col(h, a) for _, h, a in stops],
        [p for p, _, _ in stops],
    )


def rgrad(cx, cy, r, stops):
    return sk.GradientShader.MakeRadial(
        (cx, cy), r, [col(h, a) for _, h, a in stops], [p for p, _, _ in stops]
    )


def star(c, cx, cy, r_out, r_in=0.32, points=4, rot=0.0, paint=None):
    """Sparkle star (matches the site's 4-point star icon)."""
    pts = []
    n = points * 2
    for k in range(n):
        ang = rot + k * math.pi / points - math.pi / 2
        rr = r_out if k % 2 == 0 else r_out * r_in
        pts.append((cx + rr * math.cos(ang), cy + rr * math.sin(ang)))
    c.drawPath(path_from(pts, close=True), paint)


def check_mark(c, cx, cy, size, progress=1.0, paint=None):
    p = path_from([(cx - 0.42 * size, cy + 0.02 * size), (cx - 0.1 * size, cy + 0.34 * size), (cx + 0.46 * size, cy - 0.34 * size)])
    if progress >= 1.0:
        c.drawPath(p, paint)
    elif progress > 0:
        pm = sk.PathMeasure(p, False)
        sub = sk.Path()
        pm.getSegment(0, pm.getLength() * progress, sub, True)
        c.drawPath(sub, paint)


# ---------------------------------------------------------------- easing ----
def part(f, a, b):
    """Clamped 0..1 progress of f through [a, b] (frames)."""
    if b <= a:
        return 1.0 if f >= b else 0.0
    return clamp((f - a) / (b - a))


def ease_out(x, p=3.0):
    x = clamp(x)
    return 1 - (1 - x) ** p


def ease_in(x, p=3.0):
    return clamp(x) ** p


def ease_io(x):
    x = clamp(x)
    return x * x * (3 - 2 * x)


def back_out(x, s=1.70158):
    x = clamp(x) - 1
    return 1 + x * x * ((s + 1) * x + s)


def spring(x, freq=2.2, damp=6.0):
    """0 -> 1 with a small damped overshoot."""
    x = clamp(x)
    return 1 - math.exp(-damp * x) * math.cos(freq * math.pi * x)


def arc(f, *keys):
    """Cubic Hermite track: keys are (frame, value[, vel_in, vel_out])."""
    if f <= keys[0][0]:
        return keys[0][1]
    for (a, v, *i), (b, w, *j) in zip(keys, keys[1:]):
        if f <= b:
            begin = (b - a) * (i[1] if len(i) > 1 else 0.0)
            end = (b - a) * (j[0] if len(j) > 0 else 0.0)
            t = (f - a) / (b - a)
            return v + t * (begin + t * (3 * (w - v) - end - 2 * begin + t * (2 * (v - w) + end + begin)))
    return keys[-1][1]


# ------------------------------------------------------------------ text ----
@lru_cache(maxsize=None)
def typeface(kind):
    path, idx = _FONTS[kind]
    tf = None
    if os.path.exists(path):
        tf = sk.Typeface.MakeFromFile(path, idx) if idx is not None else sk.Typeface.MakeFromFile(path)
    if tf is None:
        for fp, ix in _FALLBACK_FONTS[kind]:
            if os.path.exists(fp):
                tf = sk.Typeface.MakeFromFile(fp, ix) if ix is not None else sk.Typeface.MakeFromFile(fp)
                if tf is not None:
                    break
    if tf is None:
        raise FileNotFoundError(f"no typeface for {kind}")
    return tf


@lru_cache(maxsize=None)
def font(kind, size):
    f = sk.Font(typeface(kind), float(size))
    f.setSubpixel(True)
    f.setEdging(sk.Font.Edging.kAntiAlias)
    f.setHinting(sk.FontHinting.kNone)
    f.setLinearMetrics(True)
    return f


def text_w(s, kind="sans_m", size=44, tracking=0.0):
    if not s:
        return 0.0
    w = font(kind, size).measureText(s)
    return w + tracking * size * (len(s) - 1)


def text(c, s, x, y, kind="sans_m", size=44, color=CREAM, alpha=1.0, align="left",
         tracking=0.0, shader=None, blur=0.0):
    """Draw one line; (x, y) is the baseline anchor. tracking is in em."""
    if not s or alpha <= 0.004:
        return 0.0
    w = text_w(s, kind, size, tracking)
    x0 = x - (w / 2 if align == "center" else w if align == "right" else 0.0)
    f = font(kind, size)
    p = fill(color, alpha, blur, shader=shader)
    if tracking == 0.0:
        c.drawString(s, x0, y, f, p)
    else:
        pen = x0
        tr = tracking * size
        for ch in s:
            c.drawString(ch, pen, y, f, p)
            pen += f.measureText(ch) + tr
    return w


def text_center(c, s, cx, cy, kind="sans_m", size=44, color=CREAM, alpha=1.0, **kw):
    """Draw one line with its optical CJK/Latin centre at (cx, cy)."""
    return text(c, s, cx, cy + size * 0.36, kind=kind, size=size, color=color, alpha=alpha, align="center", **kw)


# ------------------------------------------------------------- pet sprite ----
@lru_cache(maxsize=None)
def _pet_dom(name):
    data = (ROOT / "assets" / "pet" / f"pet-{name}.svg").read_bytes()
    dom = sk.SVGDOM.MakeFromStream(sk.MemoryStream(data))
    if dom is None:
        raise RuntimeError(f"cannot parse pet-{name}.svg")
    return dom


def draw_pet(c, name, cx, cy, size, alpha=1.0, rot=0.0, sx=1.0, sy=1.0, pivot=(100, 178)):
    """Draw 小剧灵 from the project's real SVG. (cx, cy) is where `pivot` lands."""
    if alpha <= 0.004:
        return
    layered = alpha < 0.996
    if layered:
        c.saveLayerAlpha(None, int(round(clamp(alpha) * 255)))
    c.save()
    c.translate(cx, cy)
    if rot:
        c.rotate(rot)
    k = size / 200.0
    c.scale(k * sx, k * sy)
    c.translate(-pivot[0], -pivot[1])
    _pet_dom(name).render(c)
    c.restore()
    if layered:
        c.restore()


# ---------------------------------------------------------- UI primitives ----
def panel(c, x, y, w, h, r=18, color=PANEL, alpha=1.0, border=None, bw=1.5, ba=1.0, shader=None):
    rrect(c, x, y, w, h, r, fill(color, alpha, shader=shader))
    if border:
        rrect(c, x, y, w, h, r, stroke(border, bw, alpha * ba))


def chip(c, x, cy, label, h=40, size=22, kind="mono_m", fg=CREAM, bg=None, border=None,
         padx=16, align="left", alpha=1.0, tracking=0.0):
    """Pill with a single text line. Returns its width."""
    tw = text_w(label, kind, size, tracking)
    w = tw + padx * 2
    x0 = x - (w / 2 if align == "center" else w if align == "right" else 0.0)
    if bg or border:
        rrect(c, x0, cy - h / 2, w, h, h / 2, fill(bg or PANEL2, alpha * (0.95 if bg else 0.55)))
        if border:
            rrect(c, x0, cy - h / 2, w, h, h / 2, stroke(border, 1.6, alpha * 0.9))
    text(c, label, x0 + padx, cy + size * 0.36, kind=kind, size=size, color=fg, alpha=alpha, tracking=tracking)
    return w


def check_dot(c, cx, cy, r=15, color=MINT, progress=1.0, alpha=1.0, bg=None, idle=None):
    """Filled status dot: spinner ring while pending, check mark when complete."""
    if progress >= 1.0:
        circle(c, cx, cy, r, fill(color, alpha))
        check_mark(c, cx, cy, r * 1.15, 1.0, stroke(INK0, max(2.4, r * 0.24), alpha))
    else:
        circle(c, cx, cy, r, fill(bg or PANEL2, alpha))
        circle(c, cx, cy, r, stroke(idle or DIM, 2.0, alpha * 0.9))
        if progress > 0:
            c.drawArc(sk.Rect.MakeLTRB(cx - r, cy - r, cx + r, cy + r), -90, 360 * clamp(progress), False,
                      stroke(color, 2.6, alpha))


def cursor_arrow(c, x, y, size=34, alpha=1.0, pressed=False):
    """Pointer arrow with tip at (x, y)."""
    s = size / 34.0
    pts = [(0, 0), (0, 26), (7, 20), (12, 31), (17, 29), (12, 18), (21, 17)]
    p = path_from([(x + px * s, y + py * s) for px, py in pts], close=True)
    if pressed:
        c.drawPath(p, fill(MINT, alpha * 0.8, 6))
    c.drawPath(p, fill(CREAM, alpha))
    c.drawPath(p, stroke(INK0, 2.6 * s, alpha))


def draw_meta(c, s, alpha=1.0, y=276):
    """Small mono status line under the headline."""
    text(c, s, 960, y, kind="mono_r", size=24, color=MUTED, alpha=alpha * 0.92, align="center", tracking=0.02)


def draw_headline(c, parts, f, f0, size=84, y=226, stag=6, dur=11, rise=22, alpha=1.0, align="center", x=960):
    """One short centred line; `parts` is [(text, color), ...] arriving left to right."""
    kinds = [text_w(t, "sans_m", size) for t, _ in parts]
    total = sum(kinds)
    cx = x - (total / 2 if align == "center" else 0.0)
    for i, ((t, color), w) in enumerate(zip(parts, kinds)):
        a = f0 + i * stag
        e = ease_out(part(f, a, a + dur), 3.0)
        if e > 0:
            dy = (1 - e) * rise
            blur = (1 - e) * 7.0
            text(c, t, cx, y + dy, kind="sans_m", size=size, color=color, alpha=alpha * min(1.0, e * 1.5), blur=blur)
        cx += w


# -------------------------------------------------------------- brand bug ----
def draw_bug(c, alpha=1.0):
    if alpha <= 0:
        return
    draw_pet(c, "idle", 86, 78, 54, alpha=alpha)
    text(c, "AI 短剧生产系统", 124, 72, kind="sans_m", size=25, color=CREAM, alpha=alpha * 0.86)
    text(c, "AI SHORT DRAMA", 124, 96, kind="mono_r", size=15, color=MUTED, alpha=alpha * 0.72, tracking=0.14)


# ------------------------------------------------------------------ rail ----
RAIL_STAGES = ["剧本", "分镜", "资产", "生成", "审片", "导出"]
RAIL_Y = 988
RAIL_X = [340 + i * 248 for i in range(6)]  # 340 .. 1580
RAIL_COLORS = [AMBER, AMBER, AMBER, AMBER, MINT, MINT]


def rail_marker_x(pos):
    pos = clamp(pos, 0, 5)
    i = min(int(pos), 4)
    return lerp(RAIL_X[i], RAIL_X[i + 1], pos - i)


def draw_rail(c, active, marker, alpha=1.0, lift=0.0, nodes_alpha=None):
    """The through-line: six pipeline stages on one rail; SH07 rides it."""
    if alpha <= 0.004:
        return
    y = RAIL_Y
    x0, x1 = RAIL_X[0], RAIL_X[-1]
    dx = x1 - x0
    text(c, "PIPELINE", x1 + 70, y + 40, kind="mono_r", size=17, color=DIM, alpha=alpha * 0.85, tracking=0.16)
    line(c, x0, y, x1, y, stroke(LINE, 2.0, alpha * 0.16))
    # progress overlay
    pa = clamp(active, 0, 5)
    if pa > 0.001:
        px = rail_marker_x(pa)
        line(c, x0, y, px, y, stroke(AMBER, 2.6, alpha * 0.85))
        circle(c, px, y, 3.5, fill(AMBER, alpha))
    for i, (lx, name) in enumerate(zip(RAIL_X, RAIL_STAGES)):
        done = active > i + 0.45
        cur = abs(active - i) < 0.45
        if cur:
            circle(c, lx, y, 15, fill(RAIL_COLORS[i], alpha * 0.16))
            circle(c, lx, y, 7.5, fill(RAIL_COLORS[i], alpha))
            circle(c, lx, y, 7.5, stroke(INK0, 2.0, alpha))
        elif done:
            circle(c, lx, y, 6, fill(RAIL_COLORS[i], alpha * 0.9))
            circle(c, lx, y, 6, stroke(INK0, 2.0, alpha))
        else:
            circle(c, lx, y, 6, fill(INK0, alpha))
            circle(c, lx, y, 6, stroke(LINE, 2.0, alpha * 0.35))
        text(c, f"0{i + 1}", lx - 16, y + 42, kind="mono_r", size=17, color=DIM, alpha=alpha * 0.9, align="right")
        text(c, name, lx - 8, y + 42, kind="sans_m", size=25,
             color=CREAM if cur else (SOFT if done else MUTED), alpha=alpha * (1.0 if cur else 0.72))
    # SH07 marker tab riding the line
    mx = rail_marker_x(marker)
    mw, mh = 76, 32
    my = y - 40
    rrect(c, mx - mw / 2, my, mw, mh, 9, fill(AMBER, alpha))
    tri = path_from([(mx - 7, my + mh - 1), (mx + 7, my + mh - 1), (mx, my + mh + 8)], close=True)
    c.drawPath(tri, fill(AMBER, alpha))
    text(c, "SH07", mx, my + 23, kind="mono_b", size=19, color=INK0, alpha=alpha, align="center")


# ============================================================== keyframe =====
# Logical frame is 540 x 960 (9:16). Rendered offscreen at 2x then placed.
KF_W, KF_H, KF_SCALE = 540, 960, 2

_RAIN = []
_rng = random.Random(11)
for _ in range(58):
    _RAIN.append((_rng.uniform(-40, 560), _rng.uniform(0, 1), _rng.uniform(520, 860), _rng.uniform(24, 50),
                  _rng.uniform(0.16, 0.42), _rng.uniform(1.8, 3.2)))
_RAIN_FRONT = []
for _ in range(16):
    _RAIN_FRONT.append((_rng.uniform(-60, 580), _rng.uniform(0, 1), _rng.uniform(900, 1250), _rng.uniform(50, 86),
                        _rng.uniform(0.14, 0.26), _rng.uniform(3.2, 4.6)))

_PRODUCTS = []
_rng = random.Random(7)
_PROD_COLS = [ROSE, MINT, VIOLET, CREAM, AMBER, BLUE, "#ff8a5c", "#ffe9c9"]
for _sy in (548, 614, 680):
    for _xa, _xb in ((60, 196), (226, 358)):
        _x = _xa + 2
        while _x < _xb - 14:
            _w = _rng.choice([14, 16, 18, 20])
            if _x + _w > _xb:
                break
            _h = _rng.uniform(22, 34)
            _PRODUCTS.append((_x, _sy - _h, _w, _h, _rng.choice(_PROD_COLS), _rng.uniform(0.72, 0.95)))
            _x += _w + _rng.choice([3, 4, 5])

_STARS = [(_rng.uniform(10, 530), _rng.uniform(12, 250), _rng.uniform(1.2, 2.8), _rng.uniform(0, 6.28)) for _ in range(26)]
_BUILD_L = [(_rng.uniform(140, 250), _rng.uniform(0.75, 0.92)) for _ in range(14)]
_BUILD_R = [(_rng.uniform(140, 250), _rng.uniform(0.75, 0.92)) for _ in range(12)]


def _kf_sky(c, t, anim):
    g = lgrad(0, 0, 0, 760, [(0.0, "#151030", 1), (0.4, "#221a46", 1), (0.62, "#35215a", 1), (1.0, "#2a1a44", 1)])
    c.drawRect(rect(0, 0, KF_W, KF_H), fill(shader=g))
    # moon + halo
    circle(c, 432, 96, 120, fill(shader=rgrad(432, 96, 120, [(0, "#cfc2ff", 0.26), (0.45, "#a894ff", 0.10), (1, "#a894ff", 0.0)])))
    circle(c, 432, 96, 34, fill("#efe6ff", 0.92))
    circle(c, 446, 88, 30, fill("#2b1f52", 0.92))
    for sx, sy, sr, ph in _STARS:
        tw = 0.55 + 0.35 * math.sin(t * 1.6 + ph) if anim else 0.75
        circle(c, sx, sy, sr, fill("#e8e0ff", tw))
    # far city silhouettes
    c.drawRect(rect(0, 236, 118, 220), fill("#1b1538"))
    c.drawRect(rect(30, 192, 46, 60), fill("#1b1538"))
    c.drawRect(rect(474, 214, 66, 250), fill("#1a1436"))
    c.drawRect(rect(500, 164, 30, 60), fill("#1a1436"))
    for i, (yy, a) in enumerate(_BUILD_L):
        c.drawRect(rect(10 + (i * 23) % 88, 250 + yy * 0.62, 9, 12), fill(AMBER if i % 3 else VIOLET, a * 0.75))
    for i, (yy, a) in enumerate(_BUILD_R):
        c.drawRect(rect(484 + (i * 19) % 46, 230 + yy * 0.7, 9, 12), fill(AMBER if i % 2 else ROSE, a * 0.65))


def _kf_ground(c, t, anim, glow=1.0):
    g = lgrad(0, 744, 0, 960, [(0, "#2a1f4c", 1), (0.22, "#1c1536", 1), (1.0, "#0d0a1a", 1)])
    c.drawRect(rect(0, 744, KF_W, 216), fill(shader=g))
    c.drawRect(rect(0, 744, KF_W, 10), fill("#45336f", 0.55))
    c.drawRect(rect(0, 786, KF_W, 4), fill("#0a0714", 0.55))
    # warm spill on wet ground
    flick = 1.0 + (0.05 * math.sin(t * 5.1) if anim else 0.0)
    prect(c, 60, 792, 330, 132, fill(AMBER, 0.20 * glow * flick, blur=26))
    prect(c, 386, 790, 130, 156, fill("#ffc266", 0.26 * glow, blur=20))
    prect(c, 120, 800, 28, 120, fill("#ffd9a0", 0.26 * glow * flick, blur=6))
    prect(c, 250, 800, 22, 110, fill("#ff9c62", 0.22 * glow, blur=8))
    prect(c, 420, 800, 26, 130, fill("#ffd9a0", 0.30 * glow, blur=6))
    prect(c, 470, 806, 16, 104, fill(ROSE, 0.22 * glow, blur=6))
    for k in range(7):
        ph = ((t * 0.55 + k * 0.19) % 1.0) if anim else (k / 7.0)
        yy = 812 + k * 19
        ww = 60 + 30 * math.sin(k * 1.7)
        xx = 110 + (k * 53) % 300
        prect(c, xx, yy, ww, 3.2, fill(AMBER if k % 2 else "#ffd9a0", 0.16 * (0.5 + 0.5 * math.sin(ph * 6.28)) * glow, blur=2.5))
    # rain ripples
    for k, (rx, ry, r0) in enumerate(((132, 846, 44), (300, 890, 58), (452, 862, 40), (210, 916, 50))):
        if anim:
            ph = (t * 0.8 + k * 0.27) % 1.0
            a = (1 - ph) * 0.42
            oval(c, rx, ry, 8 + r0 * ph, 2.6 + r0 * 0.28 * ph, stroke("#d6cee3", 2.4, a))
        else:
            oval(c, rx, ry, 22, 5.5, stroke("#d6cee3", 2.4, 0.20))


def _kf_door(c, door=0.45):
    """Door leaf swinging inward (hinge on the left)."""
    ang = clamp(door, 0.0, 1.0)
    c.save()
    c.translate(394, 432)
    c.scale(max(0.35, math.cos(ang * 0.62)), 1.0)
    leaf = lgrad(0, 0, 0, 300, [(0, "#ffe9bd", 0.86), (0.5, "#ffc477", 0.82), (1, "#ff955e", 0.86)])
    rrect(c, 0, 0, 112, 304, 6, fill(shader=leaf))
    rrect(c, 0, 0, 112, 304, 6, stroke("#241b3f", 8))
    rrect(c, 0, 0, 112, 304, 6, stroke("#110d20", 3))
    # push bar
    rrect(c, 16, 183, 80, 10, 5, fill("#fff4dd", 0.95))
    rrect(c, 16, 183, 80, 10, 5, stroke("#241b3f", 2.5, 0.7))
    c.restore()


def _kf_chime(c, t, anim, swing=0.0, colored=True):
    base = 0.22 + 0.78 * swing
    ang = (swing * 15.0) * math.sin(t * 6.2 + 0.4) if anim else swing * 7.0
    c.save()
    c.translate(466, 408)
    c.rotate(ang)
    if not colored:
        ink, tube1, tube2, tube3 = "#cfc6e0", "#8f86ac", "#cfc6e0", "#8f86ac"
    else:
        ink, tube1, tube2, tube3 = "#110d20", AMBER, CREAM, VIOLET
    line(c, 0, 0, 0, 26, stroke(ink, 3.2, base))
    oval(c, 0, 30, 21, 7, fill("#2b2442" if colored else "#3b3355", base))
    oval(c, 0, 30, 21, 7, stroke(ink, 3.0, base))
    for dx, ln, cc in ((-12, 30, tube1), (0, 42, tube2), (12, 26, tube3)):
        rrect(c, dx - 3.4, 38, 6.8, ln, 3.4, fill(cc, base))
        rrect(c, dx - 3.4, 38, 6.8, ln, 3.4, stroke(ink, 2.4, base))
        line(c, dx, 33, dx, 39, stroke(ink, 2.4, base))
    circle(c, 0, 84, 5.5, fill(CREAM if colored else "#a79fb4", base))
    circle(c, 0, 84, 5.5, stroke(ink, 2.4, base))
    c.restore()


def _kf_character(c, t, colored=True, anim=True, shade=False):
    """林夏 in a hooded raincoat, hand on the door, standing at the threshold."""
    sway = (1.4 * math.sin(t * 2.1) if anim else 0.0)
    bob = (1.2 * math.sin(t * 2.1 + 0.8) if anim else 0.0)
    c.save()
    c.translate(444, 754 + bob * 0.3)
    c.rotate(sway * 0.4)
    if colored:
        coat, coat_hi, ink, skin, hair, bag, leg = "#ffc24d", "#ffd67e", "#1b1728", "#ffe0be", "#1b1728", ROSE, "#2b2442"
    else:
        coat, coat_hi, ink, skin, hair, bag, leg = "#6a6188", "#7b719b", "#e6dff5", "#cfc6e0", "#3a3352", "#4f4770", "#3a3352"

    # legs + boots
    rrect(c, -20, -42, 17, 42, 8, fill(leg))
    rrect(c, 6, -42, 17, 42, 8, fill(leg))
    rrect(c, -20, -42, 17, 42, 8, stroke(ink, 4.5))
    rrect(c, 6, -42, 17, 42, 8, stroke(ink, 4.5))
    oval(c, -13, -4, 15, 8, fill("#1b1728"))
    oval(c, 13, -4, 15, 8, fill("#1b1728"))

    # tote bag (behind coat edge)
    line(c, -24, -150, -46, -100, stroke(ink, 5.0))
    rrect(c, -66, -104, 38, 44, 9, fill(bag))
    rrect(c, -66, -104, 38, 44, 9, stroke(ink, 5.0))

    # coat body
    coat_p = sk.Path()
    coat_p.moveTo(-30, -166)
    coat_p.cubicTo(-42, -122, -50, -72, -46, -30)
    coat_p.lineTo(46, -30)
    coat_p.cubicTo(50, -72, 42, -122, 30, -166)
    coat_p.cubicTo(16, -180, -16, -180, -30, -166)
    coat_p.close()
    c.drawPath(coat_p, fill(coat))
    c.drawPath(coat_p, stroke(ink, 5.5))
    # sheen + placket + buttons
    c.drawPath(path_from([(-26, -150), (-36, -112), (-40, -72)]), stroke(coat_hi, 6.0, 0.75))
    c.drawPath(path_from([(10, -158), (12, -92), (13, -34)]), stroke(ink, 3.0, 0.45))
    for by in (-126, -94, -62):
        circle(c, 4, by, 3.4, fill(ink, 0.8))

    # reaching arm to the door push bar
    line(c, 26, -144, 52, -135, stroke(ink, 26))
    line(c, 26, -144, 52, -135, stroke(coat, 15))
    circle(c, 54, -134, 11, fill(skin))
    circle(c, 54, -134, 11, stroke(ink, 4.5))

    # head + hood
    circle(c, 8, -196, 37, fill(coat))
    circle(c, 8, -196, 37, stroke(ink, 5.5))
    oval(c, 19, -191, 21, 20, fill(skin))
    oval(c, 19, -191, 21, 20, stroke(ink, 4.0))
    # fringe
    fr = sk.Path()
    fr.moveTo(0, -204)
    fr.cubicTo(10, -214, 30, -212, 40, -198)
    fr.cubicTo(30, -202, 22, -198, 14, -190)
    fr.cubicTo(10, -196, 4, -198, 0, -204)
    fr.close()
    c.drawPath(fr, fill(hair))
    # eye, blush, smile
    oval(c, 27, -191, 3.4, 5.0, fill(ink))
    if colored:
        circle(c, 31, -180, 4.6, fill(ROSE, 0.55))
        c.drawArc(sk.Rect.MakeLTRB(20, -184, 30, -172), 20, 110, False, stroke(ink, 3.0))
    # hood rim + cord
    c.drawArc(sk.Rect.MakeLTRB(-29, -233, 45, -159), 150, 150, False, stroke(ink, 4.5))
    circle(c, -6, -170, 3.2, fill(coat_hi))
    c.restore()


def _kf_rain(c, t, front=False):
    drops = _RAIN_FRONT if front else _RAIN
    span = 1120 if front else 1060
    for x0, ph, sp, ln, al, wd in drops:
        y = ((ph * span + sp * t) % span) - 70
        x = x0 - (y * 0.17 if not front else y * 0.22)
        line(c, x, y, x + ln * 0.17 * (1.0 if not front else 1.25), y - ln, stroke("#d9d2ff", wd, al, blur=0.5 if front else 0.0))


def _kf_foreground(c, t, sub=0.0, wave=None, ai=0.0, bundle=4, anim=True):
    # soft vignette to focus the centre and bottom
    c.drawRect(rect(0, 0, KF_W, KF_H), fill(shader=rgrad(270, 470, 660, [
        (0.0, "#06050c", 0.0), (0.62, "#06050c", 0.0), (1.0, "#06050c", 0.62)])))
    c.drawRect(rect(0, 0, KF_W, 240), fill(shader=lgrad(0, 0, 0, 240, [(0, "#06050c", 0.42), (1, "#06050c", 0.0)])))
    c.drawRect(rect(0, 780, KF_W, 180), fill(shader=lgrad(0, 780, 0, 960, [(0, "#06050c", 0.0), (0.65, "#06050c", 0.30), (1, "#06050c", 0.62)])))
    # subtitle
    if sub > 0.004:
        label = "还有热咖啡吗？"
        tw = text_w(label, "sans_m", 38)
        bw, bh = tw + 56, 58
        bx, by = 270 - bw / 2, 872 + (1 - sub) * 8
        rrect(c, bx, by, bw, bh, 14, fill("#0b0913", 0.82 * sub))
        rrect(c, bx, by, bw, bh, 14, stroke(CREAM, 1.6, 0.18 * sub))
        text(c, label, 270, by + 41, kind="sans_m", size=38, color=CREAM, alpha=sub, align="center")
    # voice waveform while 配音 is generating
    if wave is not None and sub <= 0.004:
        n = 30
        for i in range(n):
            ph = i * 0.62
            hgt = 8 + 44 * abs(math.sin(wave * 9.0 + ph) * math.sin(wave * 3.7 + ph * 0.35 + 1.0))
            x = 270 - (n * 9 - 2) / 2 + i * 9 + (1 - clamp(wave * 3)) * 26 * (1 if i % 2 else -1)
            x = clamp(x, 86, 454)
            cc = AMBER if i % 5 else MINT
            line(c, x, 904 - hgt / 2, x, 904 + hgt / 2, stroke(cc, 5.0, 0.9))
    # explicit AI mark
    if ai > 0.004:
        aw = 142
        rrect(c, 22, 22, aw, 44, 12, fill("#0b0913", 0.80 * ai))
        rrect(c, 22, 22, aw, 44, 12, stroke(CREAM, 1.6, 0.34 * ai))
        star(c, 44, 44, 9.5, 0.32, 4, 0.0, fill(AMBER, ai))
        text(c, "AI 生成", 60, 53, kind="sans_m", size=25, color=CREAM, alpha=ai)


def _kf_paint(c, t, bundle=4, rain=True, door=0.45, sub=0.0, wave=None, ai=0.0, anim=True, glow=1.0):
    """Logical 540x960 keyframe. bundle: 0 empty, 1 scene, 2 +character, 3 +coat, 4 +prop/full."""
    _kf_sky(c, t, anim)
    _kf_ground(c, t, anim, glow)
    if bundle >= 1:
        # store without door leaf (drawn after the dark opening)
        _kf_store_base(c, t, anim, glow)
        _kf_door(c, door)
        if bundle >= 4:
            _kf_chime(c, t, anim, swing=0.9, colored=True)
    if bundle >= 2:
        _kf_character(c, t, colored=bundle >= 3, anim=anim)
        if bundle == 2:
            # dashed "awaiting costume" halo
            oval(c, 452, 690, 70, 96, stroke(ROSE, 2.5, 0.0))
    if rain:
        _kf_rain(c, t, front=False)
        _kf_rain(c, t, front=True)
    _kf_foreground(c, t, sub=sub, wave=wave, ai=ai, bundle=bundle, anim=anim)


def _kf_store_base(c, t, anim, glow=1.0):
    flick = 1.0 + (0.03 * math.sin(t * 6.3) if anim else 0.0)
    prect(c, 30, 404, 500, 340, fill(AMBER, 0.16 * glow, blur=44))
    wall = lgrad(0, 282, 0, 750, [(0, "#2c2350", 1), (1, "#1d1737", 1)])
    rrect(c, 14, 296, 512, 456, 14, fill(shader=wall))
    rrect(c, 14, 296, 512, 456, 14, stroke("#110d20", 7))
    rrect(c, 4, 280, 532, 64, 13, fill("#2b2442"))
    rrect(c, 4, 280, 532, 64, 13, stroke("#110d20", 7))
    prect(c, 26, 340, 488, 4, fill(AMBER, 0.55 * glow, blur=3))
    star(c, 52, 312, 17, 0.3, 4, 0.0, fill(AMBER))
    text(c, "星光便利店", 80, 325, kind="sans_b", size=35, color=CREAM)
    text(c, "24H", 512, 323, kind="mono_b", size=24, color=AMBER, align="right")
    # awning
    rrect(c, 18, 340, 504, 48, 10, fill("#110d20"))
    for s in range(12):
        sx = 22 + s * (496 / 12)
        sw = 496 / 12
        colr = ROSE if s % 2 == 0 else "#f3e8d8"
        c.drawRect(rect(sx, 346, sw + 0.5, 38), fill(colr))
        circle(c, sx + sw / 2, 384, sw / 2, fill(colr))
        circle(c, sx + sw / 2, 384, sw / 2, stroke("#110d20", 3.0))
    c.drawRect(rect(22, 344, 496, 4), fill("#110d20", 0.75))
    # window
    wg = lgrad(0, 420, 0, 702, [(0, "#fff3d2", 1), (0.45, "#ffc56c", 1), (1.0, "#ff8a58", 1)])
    rrect(c, 42, 418, 332, 286, 10, fill(shader=wg))
    rrect(c, 64, 430, 120, 9, 4.5, fill("#fffbe9", 0.92))
    rrect(c, 230, 430, 124, 9, 4.5, fill("#fffbe9", 0.92))
    for sy in (548, 614, 680):
        c.drawRect(rect(54, sy, 144, 8), fill("#6b3540"))
        c.drawRect(rect(222, sy, 140, 8), fill("#6b3540"))
        c.drawRect(rect(54, sy + 8, 144, 3), fill("#3c1f2b", 0.55))
        c.drawRect(rect(222, sy + 8, 140, 3), fill("#3c1f2b", 0.55))
    for px, py, pw, ph, pc, pa in _PRODUCTS:
        rrect(c, px, py, pw, ph, min(4.0, pw * 0.28), fill(pc, pa))
    rrect(c, 62, 456, 86, 42, 10, fill("#241b3f"))
    rrect(c, 62, 456, 86, 42, 10, stroke(AMBER, 2.2, 0.85))
    text(c, "热饮", 105, 486, kind="sans_b", size=25, color=AMBER, align="center")
    rrect(c, 56, 652, 98, 48, 6, fill("#7c3e33"))
    c.drawRect(rect(56, 652, 98, 5), fill("#a55a3d"))
    rrect(c, 74, 626, 38, 26, 5, fill("#2b2442"))
    circle(c, 106, 635, 3.2, fill(MINT))
    rrect(c, 124, 634, 16, 18, 4, fill(CREAM))
    c.drawRect(rect(204, 418, 10, 286), fill("#2b2442"))
    rrect(c, 42, 418, 332, 286, 10, stroke("#110d20", 8))
    # door frame + warm opening
    rrect(c, 382, 412, 136, 338, 10, fill("#2b2442"))
    rrect(c, 382, 412, 136, 338, 10, stroke("#110d20", 8))
    dg = lgrad(0, 428, 0, 740, [(0, "#ffe2ac", 1), (0.5, "#ffb25e", 1), (1, "#ff7e50", 1)])
    rrect(c, 394, 428, 112, 312, 6, fill(shader=dg))


_KF_SURF = None


@lru_cache(maxsize=16)
def _keyframe_cached(t_int, bundle, rain, door_i, sub_i, wave_i, ai_i, anim, glow_i):
    global _KF_SURF
    if _KF_SURF is None:
        _KF_SURF = sk.Surface(KF_W * KF_SCALE, KF_H * KF_SCALE)
    c = _KF_SURF.getCanvas()
    c.save()
    c.clear(col(INK1))
    c.scale(KF_SCALE, KF_SCALE)
    _kf_paint(
        c, t_int / 240.0, bundle=bundle, rain=rain, door=door_i / 100.0, sub=sub_i / 60.0,
        wave=None if wave_i < 0 else wave_i / 120.0, ai=ai_i / 60.0, anim=anim, glow=glow_i / 60.0,
    )
    c.restore()
    return _KF_SURF.makeImageSnapshot()


def keyframe_image(t, bundle=4, rain=True, door=0.45, sub=0.0, wave=None, ai=0.0, anim=True, glow=1.0):
    """Rasterize the keyframe at 1080x1920 (2x logical). Quantized inputs -> cached."""
    return _keyframe_cached(
        int(round(t * 240)), int(bundle), bool(rain), int(round(clamp(door) * 100)),
        int(round(clamp(sub) * 60)), -1 if wave is None else int(round(wave * 120)),
        int(round(clamp(ai) * 60)), bool(anim), int(round(glow * 60)),
    )


def draw_image(c, img, x, y, w, h, alpha=1.0, radius=14, zoom=1.0, cx=0.5, cy=0.5,
               decode=None, f=0.0, glow=None, border=True, border_color=None, shadow=True):
    """Place the 9:16 keyframe into a rect with rounded clip, zoom, optional decode reveal.

    decode = (start_frame, end_frame) reveals the picture in horizontal bands.
    """
    if alpha <= 0.004:
        return
    if shadow:
        rrect(c, x - 6, y - 4, w + 12, h + 18, radius + 6, fill("#05040a", 0.55 * alpha, blur=22))
    if glow:
        rrect(c, x - 4, y - 4, w + 8, h + 8, radius + 4, fill(glow, 0.34 * alpha, blur=18))
    c.save()
    rr = sk.RRect.MakeRectXY(rect(x, y, w, h), radius, radius)
    c.clipRRect(rr, True)
    iw, ih = img.width(), img.height()
    if decode is not None:
        d0, d1 = decode
        bands = 26
        bh = h / bands
        for b in range(bands):
            p = ease_out(part(f, d0 + b * 0.32, d0 + b * 0.32 + 11), 3.0)
            if p <= 0.0:
                c.drawRect(rect(x, y + b * bh, w, bh + 0.6), fill("#141024", alpha))
                continue
            jitter = math.sin(b * 12.9898) * 0.5 + math.sin(b * 4.1414) * 0.5
            dx = (1 - p) * jitter * w * 0.34
            bw = max(0.3, p)
            sh = ih / bands
            src = rect((iw - iw) / 2, b * sh, iw, sh)
            c.save()
            c.clipRect(rect(x, y + b * bh, w, bh + 0.6))
            dst = rect(x + dx, y + b * bh, w, bh + 0.6)
            c.drawImageRect(img, src, dst, sk.SamplingOptions(sk.FilterMode.kLinear), fill("#ffffff", alpha * clamp(p * 1.8)))
            c.restore()
    else:
        zw, zh = iw / zoom, ih / zoom
        sx0 = clamp(iw * cx - zw / 2, 0, iw - zw)
        sy0 = clamp(ih * cy - zh / 2, 0, ih - zh)
        c.drawImageRect(img, rect(sx0, sy0, zw, zh), rect(x, y, w, h),
                        sk.SamplingOptions(sk.FilterMode.kLinear), fill("#ffffff", alpha))
    c.restore()
    if border:
        rrect(c, x, y, w, h, radius, stroke(border_color or "#ffffff", 2.0, 0.16 * alpha))
        rrect(c, x + 1, y + 1, w - 2, h - 2, radius - 1, stroke("#05040a", 3.0, 0.55 * alpha))


def draw_placeholder(c, x, y, w, h, radius=14, t=0.0, label="SH07 · 待绑定资产", alpha=1.0, pulse=True):
    """Empty 9:16 frame waiting for its assets."""
    rrect(c, x - 6, y - 4, w + 12, h + 18, radius + 6, fill("#05040a", 0.5 * alpha, blur=22))
    c.save()
    rr = sk.RRect.MakeRectXY(rect(x, y, w, h), radius, radius)
    c.clipRRect(rr, True)
    g = lgrad(x, y, x + w, y + h, [(0, "#17132a", alpha), (1, "#0e0b18", alpha)])
    c.drawRect(rect(x, y, w, h), fill(shader=g))
    # faint guide grid
    for i in range(1, 3):
        line(c, x + w * i / 3, y, x + w * i / 3, y + h, stroke(CREAM, 1.2, 0.07 * alpha, dash=([6, 8], 0)))
        line(c, x, y + h * i / 3, x + w, y + h * i / 3, stroke(CREAM, 1.2, 0.07 * alpha, dash=([6, 8], 0)))
    c.restore()
    # corner brackets
    L = 26
    for (bx, by, sx, sy) in ((x, y, 1, 1), (x + w, y, -1, 1), (x, y + h, 1, -1), (x + w, y + h, -1, -1)):
        polyline(c, [(bx + sx * L, by), (bx, by), (bx, by + sy * L)], stroke(AMBER, 4.0, 0.95 * alpha))
    rrect(c, x, y, w, h, radius, stroke(CREAM, 1.8, 0.16 * alpha))
    pul = 0.82 + 0.18 * math.sin(t * 2.6) if pulse else 1.0
    text(c, label, x + w / 2, y + h / 2 + 8, kind="mono_m", size=23, color=MUTED, alpha=alpha * pul, align="center")
    star(c, x + w / 2, y + h / 2 - 40, 14, 0.3, 4, t * 0.5, fill(AMBER, alpha * pul))


# ------------------------------------------------------------ asset icons ----
def icon_asset(c, kind, x, y, s, alpha=1.0):
    """72x72 style swatch for 角色 / 场景 / 道具 / 服装."""
    rrect(c, x, y, s, s, s * 0.24, fill(INK0, alpha))
    c.save()
    c.clipRRect(sk.RRect.MakeRectXY(rect(x, y, s, s), s * 0.24, s * 0.24), True)
    k = s / 72.0
    c.translate(x, y)
    c.scale(k, k)
    if kind == "char":  # 林夏 face in a yellow hood
        c.drawRect(rect(0, 0, 72, 72), fill("#3a2c1c", alpha))
        circle(c, 36, 38, 27, fill("#ffc24d", alpha))
        circle(c, 36, 38, 27, stroke("#1b1728", 4.5, alpha))
        oval(c, 38, 41, 17, 16, fill("#ffe0be", alpha))
        oval(c, 38, 41, 17, 16, stroke("#1b1728", 3.2, alpha))
        p = path_from([(22, 33), (30, 23), (48, 23), (54, 33), (44, 29), (34, 33)], close=True)
        c.drawPath(p, fill("#1b1728", alpha))
        oval(c, 44, 43, 2.8, 4.2, fill("#1b1728", alpha))
        circle(c, 47, 51, 3.6, fill(ROSE, 0.6 * alpha))
        c.drawArc(sk.Rect.MakeLTRB(39, 46, 47, 55), 20, 110, False, stroke("#1b1728", 2.6, alpha))
    elif kind == "coat":  # yellow raincoat
        c.drawRect(rect(0, 0, 72, 72), fill("#3a1c2a", alpha))
        p = sk.Path()
        p.moveTo(25, 20); p.cubicTo(17, 34, 14, 48, 15, 58); p.lineTo(57, 58)
        p.cubicTo(58, 48, 55, 34, 47, 20); p.cubicTo(41, 15, 31, 15, 25, 20); p.close()
        c.drawPath(p, fill("#ffc24d", alpha))
        c.drawPath(p, stroke("#1b1728", 4.5, alpha))
        circle(c, 36, 17, 11, fill("#ffc24d", alpha))
        circle(c, 36, 17, 11, stroke("#1b1728", 4.5, alpha))
        oval(c, 36, 18, 6.5, 6.5, fill("#ffe0be", alpha))
        line(c, 36, 30, 36, 58, stroke("#1b1728", 3.0, 0.5 * alpha))
        for by in (38, 48):
            circle(c, 36, by, 2.4, fill("#1b1728", 0.75 * alpha))
    elif kind == "scene":  # storefront
        g = lgrad(0, 0, 0, 72, [(0, "#2a1d55", alpha), (1, "#1a1436", alpha)])
        c.drawRect(rect(0, 0, 72, 72), fill(shader=g))
        rrect(c, 12, 30, 48, 32, 3, fill("#ffc56c", alpha))
        rrect(c, 16, 22, 40, 9, 2, fill(ROSE, alpha))
        for i in range(4):
            c.drawRect(rect(19 + i * 10, 23, 5, 8), fill("#f3e8d8", alpha))
        c.drawRect(rect(30, 36, 5, 22), fill("#2b2442", alpha))
        c.drawRect(rect(40, 38, 14, 24), fill("#ff9c62", alpha))
        c.drawCircle(24, 42, 3, fill(AMBER, alpha))
        circle(c, 56, 14, 5, fill("#efe6ff", alpha))
    elif kind == "prop":  # wind chime
        c.drawRect(rect(0, 0, 72, 72), fill("#17332f", alpha))
        line(c, 36, 10, 36, 22, stroke(CREAM, 3.0, alpha))
        rrect(c, 18, 21, 36, 8, 4, fill("#2b2442", alpha))
        rrect(c, 18, 21, 36, 8, 4, stroke(CREAM, 2.2, 0.7 * alpha))
        for dx, ln, cc in ((-11, 24, AMBER), (0, 32, CREAM), (11, 20, VIOLET)):
            rrect(c, 36 + dx - 3, 31, 6, ln, 3, fill(cc, alpha))
            rrect(c, 36 + dx - 3, 31, 6, ln, 3, stroke("#1b1728", 2.0, alpha))
        circle(c, 36, 65, 4.5, fill(CREAM, alpha))
        circle(c, 36, 65, 4.5, stroke("#1b1728", 2.0, alpha))
    c.restore()


def asset_colors(kind):
    return {"char": AMBER, "scene": VIOLET, "prop": MINT, "coat": ROSE}[kind]
