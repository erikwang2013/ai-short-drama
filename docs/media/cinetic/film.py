#!/usr/bin/env python3
# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Cinetic launch film for 「AI 短剧生产系统」.

One shot — EP01 · SC03 · SH07 — travels the whole pipeline:
  剧本 → 结构化分镜 → 资产绑定 → 关键帧/视频/配音 → 审片 → FFmpeg 导出
  → 一套生产内核 · 三种工作台皮肤 → 定版。

Usage:
  python film.py --frame 345 --out still.png
  python film.py --render --out out/cinetic-launch.mp4
  python film.py --poster --out out/poster.png
  python film.py --contact-sheet --out out/contact-sheet.png
  python film.py --selftest
"""
import argparse
import math
import os
import subprocess
import sys
import tempfile
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import skia as sk

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

import art  # noqa: E402
from art import (  # noqa: E402
    AMBER, BLUE, CREAM, DIM, INK0, INK1, LINE, MINT, MUTED, PANEL, PANEL2, PANEL3, ROSE, SOFT, VIOLET,
    back_out, chip, circle, clamp, col, cursor_arrow, draw_bug, draw_headline, draw_image, draw_pet,
    draw_placeholder, ease_in, ease_io, ease_out, fill, icon_asset, keyframe_image, lerp, line, lgrad,
    oval, panel, part, prect, rect, rrect, rgrad, star, stroke, text, text_w,
)
from timeline import CUE, DURATION, END_HOLD_START, FPS, FRAMES, S1, S2, S3, S4, S5, S6, S7, SHOTS  # noqa: E402

W, H = art.W, art.H
FX, FY, FW, FH = 780, 286, 360, 640          # the SH07 frame slot (9:16)
RAIL_Y = art.RAIL_Y
VERSION_LABEL = "v1.0"
EDGE = "#3f3960"  # neutral chip outline


# ------------------------------------------------------------------ helpers --
def draw_bg(c, f):
    prect(c, 0, 0, W, H, fill(shader=lgrad(0, 0, 0, H, [(0, "#0f0c1b", 1), (0.55, INK0, 1), (1, "#090711", 1)])))
    prect(c, 0, 0, W, H, fill(shader=rgrad(120, 1040, 780, [(0, VIOLET, 0.13), (0.55, VIOLET, 0.04), (1, VIOLET, 0.0)])))
    prect(c, 0, 0, W, H, fill(shader=rgrad(1800, 60, 720, [(0, AMBER, 0.075), (1, AMBER, 0.0)])))


def head(c, f, t_in, parts, t_out=None, stag=6, size=84, y=226, exit=16):
    if f < t_in:
        return
    out = ease_in(part(f, t_out, t_out + 6), 2.2) if t_out is not None else 0.0
    if out >= 1.0:
        return
    draw_headline(c, parts, f, t_in, size=size, y=y - out * exit, stag=stag, alpha=1 - out)


def meta_line(c, f, t_in, t_out, s, y=270):
    if f < t_in:
        return
    a_in = ease_out(part(f, t_in, t_in + 9))
    a_out = ease_in(part(f, t_out, t_out + 6), 2.0) if t_out is not None else 0.0
    a = a_in * (1 - a_out)
    if a <= 0.004:
        return
    dy = (1 - a_in) * 8 - a_out * 8
    text(c, s, 960, y + dy, kind="mono_r", size=24, color=MUTED, alpha=0.94 * a, align="center", tracking=0.02)


def row_in(f, t0, d=8, fly=30.0):
    """Returns (dx, alpha, blur) for a line flying in from the left."""
    e = ease_out(part(f, t0, t0 + d), 3.0)
    return -(1 - e) * fly, min(1.0, e * 1.7), (1 - e) * 7.0


def label_value(c, x, y, label, value, color=CREAM, f=0, t0=0, a_mul=1.0, size=36, lab_color=MUTED, value_kind="sans_m", d=8):
    """Two-line field: small mono label + big value. (x, y) is the label baseline."""
    dx, a, blur = row_in(f, t0, d)
    if a <= 0:
        return
    a *= a_mul
    text(c, label, x + dx, y, kind="mono_r", size=19, color=lab_color, alpha=0.95 * a)
    text(c, value, x + dx, y + size + 14, kind=value_kind, size=size, color=color, alpha=a, blur=blur)


def strip_box(c, x, y, w, h, r=18, alpha=1.0, fill_c=PANEL, fa=0.92, border=LINE, ba=0.12):
    rrect(c, x, y, w, h, r, fill(fill_c, fa * alpha))
    rrect(c, x, y, w, h, r, stroke(border, 1.6, ba * alpha))


# ======================================================================= S1 ==
def s1(c, f):
    """剧本 → 结构化分镜 (0.0 - 3.0 s)."""
    draw_bg(c, f)
    draw_bug(c, ease_out(part(f, -4, 7)))

    # Start already in motion: first line settling, second line mid-arrival on frame 0.
    head(c, f, -7, [("把剧本，", CREAM), ("拆成镜头", AMBER)], t_out=82, stag=6)

    # ---- raw script column
    sx = 170
    out = ease_in(part(f, 68, 77), 2.0)
    a0 = ease_out(part(f, -5, 4)) * (1 - out)
    circle(c, sx + 7, 336, 7, fill(AMBER, a0))
    text(c, "剧本原文", sx + 26, 344, kind="mono_m", size=22, color=AMBER, alpha=a0)
    text(c, "SCRIPT · EP01 · SC03", sx + 152, 344, kind="mono_r", size=20, color=MUTED, alpha=a0 * 0.9, tracking=0.04)

    script = [
        ("雨下得很大。", "sans_r", 54, CREAM, 0.92, -8, 452),
        ("林夏推开便利店的门，", "sans_r", 54, CREAM, 0.92, -1, 530),
        ("风铃响了一声。", "sans_r", 54, CREAM, 0.92, 4, 608),
        ("“还有热咖啡吗？”", "sans_m", 62, AMBER, 1.0, 9, 706),
    ]
    for s, kind, size, cc, aa, t0, y in script:
        e = ease_out(part(f, t0, t0 + 9), 3.0)
        a = min(1.0, e * 1.6) * (1 - out) * aa
        if a <= 0.004:
            continue
        text(c, s, sx - (1 - e) * 26 - out * 34, y + (1 - e) * 18, kind=kind, size=size, color=cc, alpha=a, blur=(1 - e) * 8)

    # ---- scan beam sweeping the raw script
    bp = part(f, 14, 26)
    if 0.0 < bp < 1.0:
        x = 140 + 770 * ease_io(bp)
        a = math.sin(bp * math.pi) ** 0.65
        c.save()
        c.clipRect(rect(126, 372, 764, 404))
        c.drawRect(rect(x - 130, 372, 170, 404), fill(shader=lgrad(x - 130, 0, x + 40, 0, [(0, AMBER, 0.0), (0.74, AMBER, 0.27 * a), (1, AMBER, 0.0)])))
        prect(c, x, 372, 3.5, 404, fill("#ffe6bd", 0.92 * a, blur=1.6))
        c.restore()

    # ---- 小剧灵 (wave): waves top-right, hops down to the left of the rail
    hop = part(f, 14, 28)
    if hop <= 0:
        bob = 6 * math.sin(f * 0.42)
        draw_pet(c, "wave", 1404, 478 + bob, 322, rot=-4 + 3 * math.sin(f * 0.21), sy=1 + 0.018 * math.sin(f * 0.42))
    else:
        k = ease_io(hop)
        hx = lerp(1404, 228, k)
        hy = lerp(478, 872, k) - 170 * math.sin(hop * math.pi)
        hs = lerp(322, 182, k)
        if hop < 1.0:
            st = 1 + 0.10 * math.sin(hop * math.pi)
            draw_pet(c, "wave", hx, hy, hs, rot=-7 * math.sin(hop * math.pi), sx=1 / st, sy=st)
        else:
            d = f - 28
            q = math.exp(-d * 0.5) * math.cos(d * 1.4) if d < 14 else 0.0
            draw_pet(c, "wave", hx, hy, hs, rot=0.0, sx=1 + 0.08 * q, sy=1 - 0.11 * q)

    # ---- structured shot card (assembles, then becomes the SH07 frame)
    morph = ease_io(part(f, 76, 88))
    if f >= 18:
        x0, y0, w0, h0 = 900, 306, 816, 570
        cx = lerp(x0, FX, morph)
        cy = lerp(y0, FY, morph)
        cw = lerp(w0, FW, morph)
        ch = lerp(h0, FH, morph)
        card_a = ease_out(part(f, 18, 27))
        rrect(c, cx, cy, cw, ch, lerp(24, 14, morph), fill(PANEL, 0.95 * card_a))
        rrect(c, cx, cy, cw, ch, lerp(24, 14, morph), stroke(LINE, 1.6, 0.13 * card_a))
        if morph < 0.999:
            ca = 1 - ease_in(part(f, 73, 79), 2.0)
            if ca > 0.004:
                hx = cx + 34
                chip(c, hx, cy + 46, "SH07", h=42, size=22, kind="mono_b", fg=INK0, bg=AMBER, padx=16, alpha=ca)
                text(c, "EP01 · SC03 · 夜 · 外 · 便利店门口", hx + 104, cy + 55, kind="mono_r", size=22, color=MUTED, alpha=ca)
                line(c, cx + 32, cy + 84, cx + cw - 32, cy + 84, stroke(LINE, 1.5, 0.09 * ca))

                ix = cx + 36
                # row A — 景别 / 机位 / 运镜
                label_value(c, ix, cy + 118, "景别", "中景", CREAM, f, 22, ca)
                label_value(c, ix + 226, cy + 118, "机位", "平视", CREAM, f, 23, ca)
                label_value(c, ix + 452, cy + 118, "运镜", "缓推", CREAM, f, 24, ca)
                line(c, cx + 32, cy + 186, cx + cw - 32, cy + 186, stroke(LINE, 1.2, 0.07 * ca))
                # row B — 动作
                label_value(c, ix, cy + 218, "动作", "推门进店", CREAM, f, 26, ca)
                line(c, cx + 32, cy + 288, cx + cw - 32, cy + 288, stroke(LINE, 1.2, 0.07 * ca))
                # row C — 对白
                label_value(c, ix, cy + 320, "对白", "“还有热咖啡吗？”", AMBER, f, 30, ca, size=38)
                line(c, cx + 32, cy + 392, cx + cw - 32, cy + 392, stroke(LINE, 1.2, 0.07 * ca))
                # row D — 情绪 / 时长
                label_value(c, ix, cy + 424, "情绪", "期待", CREAM, f, 34, ca)
                label_value(c, ix + 226, cy + 424, "时长", "4.0s", CREAM, f, 35, ca)

                if f >= 52:
                    pr = part(f, 52, 60)
                    fa = ease_out(part(f, 52, 58)) * ca
                    art.check_dot(c, cx + 54, cy + 525, 15, MINT, pr, alpha=fa, bg=PANEL)
                    text(c, "已结构化 · 7 个字段落库", cx + 80, cy + 533, kind="mono_r", size=21, color=MINT, alpha=fa)
            elif 0.12 < morph < 0.999:
                # morphing into the SH07 frame: keep a small sparkle marking the target
                ma = math.sin(part(morph, 0.12, 0.92) * math.pi)
                star(c, cx + cw / 2, cy + ch / 2 - 16, 15, 0.3, 4, morph * 2.4, fill(AMBER, ma))
                text(c, "SH07", cx + cw / 2, cy + ch / 2 + 26, kind="mono_m", size=24, color=AMBER, alpha=ma * 0.95, align="center")
        # frame placeholder guides fade in once landed
        if morph >= 0.999:
            draw_placeholder(c, FX, FY, FW, FH, 14, t=f / 30, label="SH07 · 待绑定资产", alpha=part(f, 86, 90))

    # ---- rail + meta
    rail_a = ease_out(part(f, 44, 56))
    if rail_a > 0.004:
        mv = ease_io(part(f, 58, 74))
        art.draw_rail(c, mv, mv, rail_a)
    meta_line(c, f, 78, None, "EP01 · SC03 · SH07 · 中景 · 缓推 · 4.0s")


# ======================================================================= S2 ==
S2_CARDS = [
    dict(key="scene", icon="scene", tag="场景 · SCENE", name="便利店门口", aid="asset_scene_store · v2", color=VIOLET, side="R", row=0, dock=104, entry=430, delay=0),
    dict(key="char", icon="char", tag="角色 · CHAR", name="林夏", aid="asset_char_linxia · v3", color=AMBER, side="L", row=0, dock=118, entry=590, delay=2),
    dict(key="coat", icon="coat", tag="服装 · COSTUME", name="黄雨衣", aid="asset_costume_coat · v1", color=ROSE, side="L", row=1, dock=132, entry=690, delay=4),
    dict(key="prop", icon="prop", tag="道具 · PROP", name="风铃", aid="asset_prop_chime · v1", color=MINT, side="R", row=1, dock=146, entry=560, delay=4),
]
CARD_W, CARD_H, CARD_YS = 430, 112, (330, 474)


def connector(c, card, f):
    """Elbow from a card edge into the SH07 frame; returns progress 0..1."""
    g = ease_out(part(f, card["dock"], card["dock"] + 9), 3.0)
    if g <= 0:
        return 0.0
    cy = CARD_YS[card["row"]] + CARD_H / 2
    if card["side"] == "L":
        sx, ex = 250 + CARD_W, FX + 8
        mx = ex - 48
    else:
        sx, ex = 1240, FX + FW - 8
        mx = ex + 48
    ey = card["entry"]
    path = sk.Path()
    path.moveTo(sx, cy)
    path.lineTo(mx, cy)
    path.quadTo(mx, ey, ex, ey)
    c.drawPath(path, stroke(card["color"], 2.4, 0.14))
    pm = sk.PathMeasure(path, False)
    L = pm.getLength()
    seg = sk.Path()
    pm.getSegment(0, L * g, seg, True)
    c.drawPath(seg, stroke(card["color"], 4.0, 0.95))
    pos, _ = pm.getPosTan(L * g)
    circle(c, pos.x(), pos.y(), 9, fill(card["color"], 0.28, blur=6))
    circle(c, pos.x(), pos.y(), 5.5, fill(CREAM))
    return g


def s2(c, f):
    """资产绑定 (3.0 - 6.0 s)."""
    draw_bg(c, f)
    draw_bug(c, 1.0)
    head(c, f, 88, [("绑定资产，", CREAM), ("锁定一致", AMBER)], t_out=172, stag=6)  # already arriving on the cut
    meta_line(c, f, 98, 172, "EP01 · SC03 · SH07 · 资产绑定 · 4 项资产")

    bundle = sum(1 for cd in S2_CARDS if f >= cd["dock"] + 9)
    card_out = part(f, 156, 166)

    # connectors first (they tuck under the frame border)
    for cd in S2_CARDS:
        if f >= cd["dock"]:
            connector(c, cd, f)

    # frame / placeholder
    if bundle == 0:
        draw_placeholder(c, FX, FY, FW, FH, 14, t=f / 30, label="SH07 · 待绑定资产")
    else:
        img = keyframe_image(f / 30.0, bundle=bundle, door=0.34, sub=0.0, ai=0.0)
        draw_image(c, img, FX, FY, FW, FH, radius=14, zoom=1.0)

    # socket rings + arrival pulses on the frame edges
    for cd in S2_CARDS:
        if f < cd["dock"] + 9:
            continue
        ex = FX if cd["side"] == "L" else FX + FW
        ey = cd["entry"]
        pr = part(f, cd["dock"] + 9, cd["dock"] + 23)
        if pr < 1.0:
            circle(c, ex, ey, 10 + 26 * ease_out(pr), stroke(cd["color"], 3.0, (1 - pr) * 0.85))
        circle(c, ex, ey, 5.5, fill(cd["color"], 1.0))
        circle(c, ex, ey, 5.5, stroke(INK0, 2.0, 1.0))

    # bound counter pill inside the top of the frame
    px, py = FX + FW / 2, FY + FH - 26
    rrect(c, px - 56, py - 14, 112, 28, 14, fill(INK0, 0.78))
    rrect(c, px - 56, py - 14, 112, 28, 14, stroke(LINE, 1.4, 0.16))
    for i, cd in enumerate(S2_CARDS):
        dx = px - 33 + i * 22
        if bundle > i:
            pop = back_out(part(f, cd["dock"] + 9, cd["dock"] + 16), 2.5)
            circle(c, dx, py, 6.5 * (0.6 + 0.4 * pop), fill(cd["color"], 1.0))
        else:
            circle(c, dx, py, 5.5, stroke(LINE, 1.6, 0.28))

    # asset cards
    for cd in S2_CARDS:
        pin = ease_out(part(f, 92 + cd["delay"], 102 + cd["delay"]), 3.0)
        pout = ease_in(card_out, 2.0)
        a = min(1.0, pin * 1.6) * (1 - pout)
        if a <= 0.004:
            continue
        dirn = -1 if cd["side"] == "L" else 1
        x = (250 if cd["side"] == "L" else 1240) + dirn * ((1 - pin) * 76 + pout * 60)
        y = CARD_YS[cd["row"]]
        docked = f >= cd["dock"]
        flash = 1 - ease_out(part(f, cd["dock"], cd["dock"] + 22))
        rrect(c, x, y, CARD_W, CARD_H, 18, fill(PANEL, 0.96 * a))
        if docked:
            rrect(c, x, y, CARD_W, CARD_H, 18, stroke(cd["color"], 2.0 + 1.6 * flash, (0.45 + 0.5 * flash) * a))
        else:
            rrect(c, x, y, CARD_W, CARD_H, 18, stroke(LINE, 1.6, 0.13 * a))
        c.save()
        c.translate(x, y)
        c.saveLayerAlpha(None, int(round(a * 255)))
        icon_asset(c, cd["icon"], 20, 20, 72)
        rrect(c, 20, 20, 72, 72, 17, stroke(cd["color"], 2.0, 0.65))
        text(c, cd["tag"], 108, 33, kind="mono_m", size=18, color=cd["color"])
        text(c, cd["name"], 108, 70, kind="sans_m", size=32, color=CREAM)
        text(c, cd["aid"], 108, 97, kind="mono_r", size=17, color=MUTED)
        if docked:
            bs = back_out(part(f, cd["dock"], cd["dock"] + 8), 2.6)
            if bs > 0:
                bx, by = CARD_W - 34, 32
                circle(c, bx, by, 15 * bs, fill(cd["color"]))
                art.check_mark(c, bx, by, 17 * bs, 1.0, stroke(INK0, 3.6))
            # dock ring around the icon
            rp = part(f, cd["dock"], cd["dock"] + 14)
            if rp < 1.0:
                circle(c, 56, 56, 38 + 30 * ease_out(rp), stroke(cd["color"], 3.0, (1 - rp) * 0.8))
        c.restore()
        c.restore()

    # mono note under the left column
    na = ease_out(part(f, 112, 122)) * (1 - ease_in(card_out, 2.0))
    if na > 0.004:
        text(c, "asset + asset_version → 绑定到 SH07", 250, 650, kind="mono_r", size=22, color=MUTED, alpha=0.92 * na)
        text(c, "绑定即锁定参考，后续生成不可漂移", 250, 684, kind="mono_r", size=19, color=DIM, alpha=na)

    # rail: zips 1 -> 2 as 小剧灵 sprints past
    active = 1 + ease_io(part(f, 170, 180))
    art.draw_rail(c, active, active, 1.0)
    pr = part(f, 150, 180)
    if 0.0 < pr < 1.0:
        x = lerp(96, 1930, pr ** 0.92)
        ph = pr * 9.0 * math.pi
        dy = -abs(math.sin(ph)) * 13
        pa = min(1.0, part(f, 150, 154) * 3)
        draw_pet(c, "run", x, RAIL_Y - 2 + dy, 152, alpha=pa, rot=math.sin(ph * 2) * 4.0)


# ======================================================================= S3 ==
def s3(c, f):
    """关键帧 / 视频 / 配音 / 字幕 + 模型网关 (6.0 - 10.0 s)."""
    draw_bg(c, f)
    draw_bug(c, 1.0)
    head(c, f, 178, [("关键帧、", CREAM), ("视频、", CREAM), ("配音", AMBER)], t_out=292, stag=6)
    meta_line(c, f, 184, 292, "EP01 · SC03 · SH07 · 关键帧 → 视频 → 配音 → 字幕")

    # ---- the frame: decode reveal, then live motion
    zp = ease_io(part(f, 182, 300))
    wave = (f - 232) / 24.0 if 232 <= f < 256 else None
    sub = ease_out(part(f, 256, 265))
    img = keyframe_image(
        f / 30.0, bundle=4, door=0.45 + 0.06 * math.sin(f * 0.085 + 0.6), rain=True,
        sub=sub, wave=wave, ai=0.0, anim=True,
    )
    draw_image(c, img, FX, FY, FW, FH, radius=14, zoom=1.0 + 0.065 * zp, cx=0.5, cy=0.5 - 0.03 * zp, decode=(182, 202), f=f)

    # ---- left panel: generation tasks
    pin = ease_out(part(f, 182, 193), 3.0)
    pa = min(1.0, pin * 1.6)
    if pa > 0.004:
        lx, ly, lw, lh = 126 - (1 - pin) * 34, 326, 590, 560
        c.save()
        c.translate(lx - 126, 0)
        c.saveLayerAlpha(None, int(round(pa * 255)))
        strip_box(c, lx, ly, lw, lh, 22, 1.0, PANEL, 0.92)
        text(c, "生成任务", lx + 28, ly + 52, kind="sans_m", size=28, color=CREAM)
        text(c, "generation_task", lx + lw - 28, ly + 50, kind="mono_r", size=19, color=MUTED, align="right")
        line(c, lx + 28, ly + 70, lx + lw - 28, ly + 70, stroke(LINE, 1.4, 0.09))
        rows = [
            ("关键帧", "KF-01 · 9:16 · 1080×1920", 188, 204, AMBER),
            ("视频", "4.0s · 9:16 · 两段式 submit → poll", 206, 230, AMBER),
            ("配音", "林夏 · 对白 1 行", 232, 256, VIOLET),
            ("字幕", "SRT · 中文", 258, 272, AMBER),
        ]
        for i, (name, subline, t0, t1, cc) in enumerate(rows):
            y0 = ly + 82 + i * 86
            running = t0 <= f < t1
            done = f >= t1
            queued = f < t0
            prog = part(f, t0, t1)
            ra = 1.0
            if running:
                rrect(c, lx + 14, y0 - 4, lw - 28, 82, 12, fill(cc, 0.065))
            art.check_dot(c, lx + 44, y0 + 34, 15, MINT if done else cc, 1.0 if done else prog, alpha=ra, bg=PANEL2, idle=cc if running else DIM)
            text(c, name, lx + 74, y0 + 28, kind="sans_m", size=28, color=CREAM if not queued else MUTED)
            text(c, subline, lx + 74, y0 + 55, kind="mono_r", size=19, color=MUTED)
            st = ("done", MINT) if done else (("running", AMBER) if running else ("queued", DIM))
            text(c, st[0], lx + lw - 30, y0 + 28, kind="mono_m", size=19, color=st[1], align="right")
            # per-row bar
            rrect(c, lx + 74, y0 + 69, lw - 104, 4, 2, fill(LINE, 0.08))
            if prog > 0:
                rrect(c, lx + 74, y0 + 69, max(5.0, (lw - 104) * ease_out(prog, 1.6)), 4, 2, fill(MINT if done else cc, 0.5 if done else 0.95))
        line(c, lx + 28, ly + 448, lx + lw - 28, ly + 448, stroke(LINE, 1.4, 0.09))
        circle(c, lx + 37, ly + 478, 5, fill(AMBER, 0.95))
        text(c, "credit_hold 预扣 · 失败可重跑", lx + 54, ly + 486, kind="mono_r", size=21, color=SOFT, alpha=0.92)
        circle(c, lx + 37, ly + 514, 5, fill(MINT, 0.95))
        text(c, "审核门禁 · 输入 / 输出双向", lx + 54, ly + 522, kind="mono_r", size=21, color=SOFT, alpha=0.92)
        c.restore()
        c.restore()

    # ---- right panel: model gateway with transient fallback
    qin = ease_out(part(f, 186, 197), 3.0)
    qa = min(1.0, qin * 1.6)
    if qa > 0.004:
        gx, gy, gw, gh = 1204 + (1 - qin) * 34, 326, 590, 560
        c.save()
        c.translate(gx - 1204, 0)
        c.saveLayerAlpha(None, int(round(qa * 255)))
        strip_box(c, gx, gy, gw, gh, 22, 1.0, PANEL, 0.92)
        text(c, "模型网关", gx + 28, gy + 52, kind="sans_m", size=28, color=CREAM)
        text(c, "model_route", gx + gw - 28, gy + 50, kind="mono_r", size=19, color=MUTED, align="right")
        line(c, gx + 28, gy + 70, gx + gw - 28, gy + 70, stroke(LINE, 1.4, 0.09))
        text(c, "kind=video · purpose=i2v · priority=1", gx + 28, gy + 112, kind="mono_r", size=20, color=MUTED)

        # candidate 1: timeout
        timeout = f >= 214
        shake = 5 * math.sin((f - 214) * 2.4) * math.exp(-(f - 214) / 3.2) if 214 <= f < 228 else 0.0
        b1a = 1.0 if not (f >= 220) else 0.72
        bx, by, bw, bh = gx + 24, gy + 132, gw - 48, 134
        c.save()
        c.translate(shake, 0)
        rrect(c, bx, by, bw, bh, 14, fill(PANEL2, 0.88))
        if timeout:
            rrect(c, bx, by, bw, bh, 14, stroke(ROSE, 2.2, 0.75 * b1a))
        elif f >= 204:
            rrect(c, bx, by, bw, bh, 14, stroke(AMBER, 2.0, 0.55))
        else:
            rrect(c, bx, by, bw, bh, 14, stroke(LINE, 1.5, 0.10))
        c.saveLayerAlpha(None, int(round(b1a * 255)))
        text(c, "候选 1", bx + 22, by + 32, kind="mono_r", size=19, color=MUTED)
        text(c, "provider-a / model-x", bx + 22, by + 68, kind="mono_m", size=24, color=CREAM)
        text(c, "attempt #1", bx + 22, by + 100, kind="mono_r", size=18, color=DIM)
        if f < 204:
            text(c, "queued", bx + bw - 22, by + 40, kind="mono_m", size=19, color=DIM, align="right")
        elif not timeout:
            dots = "." * (1 + int((f - 204) / 3) % 3)
            text(c, "running" + dots, bx + bw - 22, by + 40, kind="mono_m", size=19, color=AMBER, align="right")
        else:
            text(c, "timeout · 504", bx + bw - 22, by + 40, kind="mono_m", size=20, color=ROSE, align="right")
            text(c, "transient", bx + bw - 22, by + 100, kind="mono_r", size=18, color=ROSE, align="right")
        c.restore()
        c.restore()

        # fallback line
        if f >= 214:
            e = ease_out(part(f, 214, 222))
            text(c, "transient 失败", gx + 44 + (1 - e) * 12, gy + 302, kind="mono_r", size=20, color=ROSE, alpha=min(1, e * 1.6))
        if f >= 220:
            e = ease_out(part(f, 220, 228))
            text(c, "→ fallback", gx + 240 + (1 - e) * 14, gy + 302, kind="mono_m", size=21, color=AMBER, alpha=min(1, e * 1.6))

        # candidate 2: succeeds
        ok = f >= 230
        run2 = 222 <= f < 230
        bx, by, bw, bh = gx + 24, gy + 320, gw - 48, 134
        rrect(c, bx, by, bw, bh, 14, fill(PANEL2, 0.88))
        if ok:
            rrect(c, bx, by, bw, bh, 14, stroke(MINT, 2.2, 0.78))
        elif run2:
            rrect(c, bx, by, bw, bh, 14, stroke(AMBER, 2.0, 0.55))
        else:
            rrect(c, bx, by, bw, bh, 14, stroke(LINE, 1.5, 0.10))
        text(c, "候选 2", bx + 22, by + 32, kind="mono_r", size=19, color=MUTED)
        text(c, "provider-b / model-y", bx + 22, by + 68, kind="mono_m", size=24, color=CREAM)
        text(c, "attempt #2", bx + 22, by + 100, kind="mono_r", size=18, color=DIM)
        if ok:
            pop = back_out(part(f, 230, 238), 2.2)
            text(c, "200 OK ✓", bx + bw - 22, by + 40, kind="mono_m", size=21, color=MINT, align="right")
            circle(c, bx + bw - 28, by + 96, 6 * pop, fill(MINT))
        elif run2:
            dots = "." * (1 + int((f - 222) / 3) % 3)
            text(c, "running" + dots, bx + bw - 22, by + 40, kind="mono_m", size=19, color=AMBER, align="right")
        else:
            text(c, "queued", bx + bw - 22, by + 40, kind="mono_m", size=19, color=DIM, align="right")
        if ok:
            pr = part(f, 230, 244)
            if pr < 1.0:
                circle(c, bx + bw - 30, by + 96, 8 + 22 * ease_out(pr), stroke(MINT, 2.6, (1 - pr) * 0.8))

        line(c, gx + 28, gy + 474, gx + gw - 28, gy + 474, stroke(LINE, 1.4, 0.09))
        text(c, "fallback ≤ 2 · 尝试必落 generation_attempt", gx + 28, gy + 512, kind="mono_r", size=19, color=MUTED)
        c.restore()
        c.restore()

    # ---- rail
    active = 2 + ease_io(part(f, 284, 296))
    art.draw_rail(c, active, active, 1.0)


# ======================================================================= S4 ==
S4_QUEUE = [("SH05", "通过", MINT), ("SH06", "通过", MINT), ("SH07", "审片中", AMBER), ("SH08", "排队中", DIM)]
S4_CHECKS = [(314, "角色一致 · 林夏"), (320, "服装连续 · 黄雨衣"), (326, "轴线 / 站位"), (332, "内容审核 · 输入/输出"), (338, "AI 标识 · 显式水印")]


def s4(c, f):
    """审片：规则先校验，人来按下通过 (10.0 - 13.0 s)."""
    draw_bg(c, f)
    draw_bug(c, 1.0)
    head(c, f, 298, [("规则先校验，", CREAM), ("人来按下通过", AMBER)], t_out=352, stag=6)
    meta_line(c, f, 302, 352, "审片 · review_queue · SH07 · v2 · 人工确认")

    # preview slides left, then glides back to centre while panels exit
    a = ease_out(part(f, 300, 311), 3.0)
    b = ease_io(part(f, 360, 380))
    fx = lerp(lerp(780, 250, a), 780, b)
    if f >= 345:
        fx += 7 * math.sin((f - 345) * 2.7) * math.exp(-(f - 345) / 3.5)
    fx += 0
    fy = FY + (0.0 if f < 345 else 2.5 * math.sin((f - 345) * 3.1 + 1.0) * math.exp(-(f - 345) / 3.0))

    img = keyframe_image(f / 30.0, bundle=4, door=0.45 + 0.05 * math.sin(f * 0.08), sub=1.0, ai=1.0, anim=True)
    draw_image(c, img, fx, fy, FW, FH, radius=14, zoom=1.0)

    # pulsing outline on the explicit AI mark (f324-354)
    oa = ease_out(part(f, 326, 331)) * (1 - ease_in(part(f, 346, 356), 2.0))
    if oa > 0.004:
        k = FW / 540.0
        ox, oy, ow, oh = fx + 22 * k - 3, fy + 22 * k - 3, 142 * k + 6, 44 * k +6
        pulse = 0.75 + 0.25 * math.sin((f - 326) * 0.7)
        rrect(c, ox, oy, ow, oh, 10, stroke(MINT, 3.2, oa * pulse))
        rrect(c, ox - 4, oy - 4, ow + 8, oh + 8, 13, stroke(MINT, 2.0, oa * 0.35))

    # pass stamp on the preview
    if f >= 345:
        sa = clamp(part(f, 345, 348) * 1.8) * (1 - ease_in(part(f, 366, 379), 2.0))
        if sa > 0.004:
            sc = 1.0 + 1.15 * (1 - ease_out(part(f, 345, 352), 3.0))
            if f >= 352:
                sc = 1.0 + 0.045 * math.exp(-(f - 352) * 0.5) * math.cos((f - 352) * 1.3)
            cx, cy = fx + FW / 2, FY + FH * 0.42
            c.save()
            c.translate(cx, cy)
            c.rotate(-7.0)
            c.scale(sc, sc)
            c.saveLayerAlpha(None, int(round(sa * 255)))
            rrect(c, -146, -62, 292, 124, 16, fill(INK0, 0.60))
            rrect(c, -146, -62, 292, 124, 16, fill(MINT, 0.10))
            rrect(c, -146, -62, 292, 124, 16, stroke(MINT, 6.0, 1.0))
            rrect(c, -134, -50, 268, 100, 10, stroke(MINT, 1.6, 0.45))
            text(c, "通过", 0, 14, kind="sans_b", size=70, color=MINT, align="center")
            text(c, "SH07 · v2", 0, 44, kind="mono_m", size=21, color=MINT, align="center", alpha=0.92)
            c.restore()
            c.restore()
        pr = part(f, 350, 365)
        if pr < 1.0:
            circle(c, fx + FW / 2, FY + FH * 0.42, 70 + 190 * ease_out(pr), stroke(MINT, 4.0, (1 - pr) * 0.65))

    # ---- review panel (slides out right at the end)
    pin = ease_out(part(f, 300, 311), 3.0)
    pout = ease_in(part(f, 356, 369), 2.0)
    pa = min(1.0, pin * 1.6) * (1 - pout)
    if pa > 0.004:
        px, py, pw, ph = 690 + (1 - pin) * 44 * 0 + pout * 70, 316, 1100, 520
        c.save()
        c.translate(-(1 - pin) * 0, 0)
        c.translate(px - 690 + (1 - pin) * 0, 0)
        c.saveLayerAlpha(None, int(round(pa * 255)))
        strip_box(c, 690, py, pw, ph, 24, 1.0, PANEL, 0.92)
        # header
        text(c, "审片队列", 722, py + 48, kind="sans_m", size=28, color=CREAM)
        text(c, "review_queue", 852, py + 46, kind="mono_r", size=19, color=MUTED)
        if f >= 345:
            chip(c, 1760, py + 32, "SH07 · v2 · 已通过", h=40, size=19, kind="mono_m", fg=INK0, bg=MINT, padx=16, align="right")
        else:
            chip(c, 1760, py + 32, "SH07 · v2", h=40, size=19, kind="mono_m", fg=AMBER, bg=PANEL2, border=AMBER, padx=16, align="right")
        line(c, 720, py + 64, 1760, py + 64, stroke(LINE, 1.4, 0.09))

        # queue column
        for i, (sid, status, cc) in enumerate(S4_QUEUE):
            y0 = py + 82 + i * 74
            is_cur = sid == "SH07"
            done = is_cur and f >= 345
            if done:
                fl = 1 - ease_out(part(f, 345, 360))
                rrect(c, 720, y0, 280, 62, 14, fill(MINT, 0.10 + 0.16 * fl))
                rrect(c, 720, y0, 280, 62, 14, stroke(MINT, 1.8, 0.55))
                text(c, sid, 742, y0 + 39, kind="mono_m", size=23, color=SOFT)
                text(c, "通过", 978, y0 + 39, kind="mono_m", size=19, color=MINT, align="right")
            elif is_cur:
                rrect(c, 720, y0, 280, 62, 14, fill(AMBER, 0.10))
                rrect(c, 720, y0, 280, 62, 14, stroke(AMBER, 1.8, 0.65))
                text(c, sid, 742, y0 + 39, kind="mono_m", size=23, color=AMBER)
                text(c, "审片中", 978, y0 + 39, kind="mono_m", size=19, color=AMBER, align="right")
                sp = (f * 0.22) % 1.0
                c.drawArc(rect(978 - 3 * 19 - 20, y0 + 22, 16, 16), -90 + 360 * sp, 250, False, stroke(AMBER, 2.6))
            else:
                rrect(c, 720, y0, 280, 62, 14, fill(PANEL2, 0.55))
                rrect(c, 720, y0, 280, 62, 14, stroke(LINE, 1.2, 0.07))
                text(c, sid, 742, y0 + 39, kind="mono_m", size=23, color=MUTED if status != "通过" else SOFT)
                text(c, status, 978, y0 + 39, kind="mono_r", size=19, color=cc, align="right")
                if status == "通过":
                    art.check_mark(c, 978 - 2 * 19 - 20, y0 + 31, 16, 1.0, stroke(MINT, 3.0))

        text(c, "通过 → 进入渲染队列", 722, py + 388, kind="mono_r", size=18, color=MUTED, alpha=0.9)
        text(c, "驳回 / 需修改 → 回到生成", 722, py + 416, kind="mono_r", size=18, color=DIM)
        # column dividers
        line(c, 1016, py + 82, 1016, py + 496, stroke(LINE, 1.2, 0.07))
        line(c, 1326, py + 82, 1326, py + 496, stroke(LINE, 1.2, 0.07))

        # checks column
        text(c, "连续性校验", 1040, py + 96, kind="mono_m", size=19, color=MUTED)
        for i, (tc, label) in enumerate(S4_CHECKS):
            cy = py + 132 + i * 46 + 12
            a_in = ease_out(part(f, tc - 2, tc + 4))
            if a_in <= 0:
                continue
            art.check_dot(c, 1056, cy, 12, MINT, part(f, tc, tc + 6), alpha=1.0, bg=PANEL2, idle=DIM)
            text(c, label, 1082, cy + 8, kind="sans_r", size=24, color=CREAM, alpha=a_in)
        na = ease_out(part(f, 342, 349))
        if na > 0.004:
            text(c, "+ 隐式元数据", 1082, py + 384, kind="mono_r", size=19, color=MUTED, alpha=na)

        # decision column
        text(c, "审片决定", 1346, py + 96, kind="mono_m", size=19, color=MUTED)
        rrect(c, 1346, py + 112, 414, 132, 14, fill(PANEL2, 0.72))
        rrect(c, 1346, py + 112, 414, 132, 14, stroke(LINE, 1.4, 0.08))
        text(c, "“雨夜氛围到位，", 1368, py + 158, kind="sans_r", size=24, color=SOFT)
        text(c, "对白与口型对齐。”", 1394, py + 192, kind="sans_r", size=24, color=SOFT)
        text(c, "— 审片人 · erik", 1736, py + 228, kind="mono_r", size=18, color=DIM, align="right")

        # buttons
        pressed = f >= 345
        by, bh = py + 278, 54
        # 通过
        hover = clamp(part(f, 338, 344))
        dip = 1 - 0.05 * math.sin(math.pi * part(f, 344, 350)) if 344 <= f < 350 else 1.0
        c.save()
        c.translate(1346 + 72, by + bh / 2)
        c.scale(dip, dip)
        rrect(c, -72, -bh / 2, 144, bh, 16, fill(MINT if pressed else AMBER, 0.88 + 0.12 * hover))
        if pressed:
            art.check_mark(c, -34, 0, 20, 1.0, stroke(INK0, 4.0))
            text(c, "通过", 12, 9, kind="sans_m", size=26, color=INK0, align="center")
        else:
            text(c, "通过", 0, 9, kind="sans_m", size=26, color=INK0, align="center")
        c.restore()
        for bx, bw_, lab, cc in ((1496, 144, "需修改", MUTED), (1652, 108, "驳回", ROSE)):
            rrect(c, bx, by, bw_, bh, 16, fill(PANEL2, 0.7))
            rrect(c, bx, by, bw_, bh, 16, stroke(cc, 1.6, 0.35))
            text(c, lab, bx + bw_ / 2, by + 36, kind="sans_r", size=25, color=cc, align="center", alpha=0.95)

        if f < 345:
            text(c, "规则校验先兜底 · 最终由人按下通过", 1346, py + 386, kind="mono_r", size=19, color=MUTED)
            text(c, "版本 v2 · 可回滚 v1", 1346, py + 418, kind="mono_r", size=18, color=DIM)
        else:
            text(c, "规则校验先兜底 · 最终由人按下通过", 1346, py + 386, kind="mono_r", size=19, color=MUTED)
            text(c, "v2 已确认 · 可回滚 v1 · 进入导出", 1346, py + 418, kind="mono_r", size=18, color=MINT, alpha=ease_out(part(f, 345, 352)))
        c.restore()
        c.restore()

    # cursor rides in, presses 通过
    if 330 <= f < 360:
        cp = ease_io(part(f, 330, 344))
        cxx = lerp(1570, 1416, cp) + 20 * math.sin(cp * math.pi)
        cyy = lerp(772, 626, cp) - 16 * math.sin(cp * math.pi)
        ca = ease_out(part(f, 330, 335)) * (1 - ease_in(part(f, 351, 360), 2.0))
        pressed = f >= 345
        if f >= 345:
            pr = part(f, 345, 356)
            if pr < 1.0:
                circle(c, 1412, 620, 14 + 34 * ease_out(pr), stroke(MINT, 3.0, (1 - pr) * 0.85))
        cursor_arrow(c, cxx, cyy, size=36 * (0.9 if pressed else 1.0), alpha=ca, pressed=pressed)

    active = 3 + ease_io(part(f, 370, 384))
    art.draw_rail(c, active, active, 1.0)


# ======================================================================= S5 ==
S5_STEPS = [
    (398, 408, "拼接", "concat · 9:16 · 1080×1920"),
    (408, 420, "字幕", "SRT · 中文对白烧录"),
    (420, 430, "响度归一", "loudnorm · −14 LUFS"),
    (430, 440, "AI 标识", "显式水印 + 隐式元数据"),
    (440, 450, "输出成片", "MP4 · H.264 · AAC 48 kHz"),
]


def chip_flow(c, items, x, y, maxw, size=18, h=34, padx=12, gap=10, rowgap=10, alpha=1.0):
    """Lay out chips with wrapping. items: (label, fg, bg, border). Returns bottom y."""
    cx, cy = x, y
    for label, fg, bg, bd in items:
        w = text_w(label, "mono_r", size) + padx * 2
        if cx > x and cx + w > x + maxw:
            cx = x
            cy += h + rowgap
        chip(c, cx, cy + h / 2, label, h=h, size=size, kind="mono_r", fg=fg, bg=bg, border=bd, padx=padx, alpha=alpha)
        cx += w + gap
    return cy + h


def s5(c, f):
    """FFmpeg 分阶段合成导出 (13.0 - 15.5 s)."""
    draw_bg(c, f)
    ex = 1 - ease_io(part(f, 450, 462))
    draw_bug(c, 1 - ease_io(part(f, 448, 458)))
    head(c, f, 388, [("分阶段合成，", CREAM), ("直出成片", AMBER)], t_out=446, stag=6)
    meta_line(c, f, 392, 444, "render_job · SH07 · v2 · 9:16 · FFmpeg 分阶段合成")

    # frame
    if ex > 0.004:
        img = keyframe_image(f / 30.0, bundle=4, door=0.45 + 0.04 * math.sin(f * 0.08), sub=1.0, ai=1.0, anim=True)
        draw_image(c, img, FX, FY, FW, FH, radius=14, zoom=1.0 + 0.03 * part(f, 390, 450), alpha=ex)

    # ---- left panel: render_job stages
    pin = ease_out(part(f, 390, 401), 3.0)
    pa = min(1.0, pin * 1.6) * ex
    if pa > 0.004:
        lx, ly, lw, lh = 150 - (1 - pin) * 34, 330 + (1 - ex) * 14, 610, 540
        c.save()
        c.translate(lx - 150, ly - 330)
        c.saveLayerAlpha(None, int(round(pa * 255)))
        strip_box(c, 150, 330, lw, lh, 22, 1.0, PANEL, 0.92)
        text(c, "渲染导出", 180, 382, kind="sans_m", size=28, color=CREAM)
        text(c, "render_job", 314, 380, kind="mono_r", size=19, color=MUTED)
        chip(c, 730, 372, "FFmpeg", h=38, size=19, kind="mono_m", fg=AMBER, bg=PANEL2, border=AMBER, padx=14, align="right")
        line(c, 180, 398, 730, 398, stroke(LINE, 1.4, 0.09))
        for i, (t0, t1, name, detail) in enumerate(S5_STEPS):
            y0 = 412 + i * 72
            running = t0 <= f < t1
            done = f >= t1
            prog = part(f, t0, t1)
            if running:
                rrect(c, 166, y0 - 2, 578, 66, 12, fill(AMBER, 0.06))
            text(c, f"{i + 1:02d}", 180, y0 + 32, kind="mono_r", size=19, color=AMBER if running else DIM)
            text(c, name, 222, y0 + 32, kind="sans_m", size=27, color=CREAM if not running else AMBER)
            text(c, detail, 222, y0 + 57, kind="mono_r", size=18, color=MUTED)
            art.check_dot(c, 716, y0 + 33, 13, MINT if done else AMBER, 1.0 if done else prog, bg=PANEL2, idle=AMBER if running else DIM)
            st, cc = ("done", MINT) if done else (("running", AMBER) if running else ("queued", DIM))
            text(c, st, 690, y0 + 39, kind="mono_m", size=19, color=cc, align="right")
        line(c, 180, 772, 730, 772, stroke(LINE, 1.4, 0.09))
        overall = ease_io(part(f, 398, 450))
        pct = int(round(overall * 100))
        text(c, "总进度", 180, 806, kind="mono_r", size=19, color=MUTED)
        text(c, f"{pct}%", 730, 806, kind="mono_m", size=19, color=MINT if pct >= 100 else SOFT, align="right")
        rrect(c, 180, 818, 550, 6, 3, fill(LINE, 0.09))
        if overall > 0:
            rrect(c, 180, 818, max(6.0, 550 * overall), 6, 3, fill(shader=lgrad(180, 0, 730, 0, [(0, AMBER, 1), (0.6, ROSE, 1), (1, MINT, 1)])))
        c.restore()
        c.restore()

    # ---- right panel: deliverable
    rp = ease_out(part(f, 410, 422), 3.0)
    ra = min(1.0, rp * 1.6) * ex
    if ra > 0.004:
        rx, ry = 1180 + (1 - rp) * 46, 330 + (1 - ex) * 14
        c.save()
        c.translate(rx - 1180, ry - 330)
        c.saveLayerAlpha(None, int(round(ra * 255)))
        strip_box(c, 1180, 330, 610, 540, 22, 1.0, PANEL, 0.92)
        done_p = ease_out(part(f, 448, 456))
        if done_p > 0:
            rrect(c, 1180, 330, 610, 540, 22, stroke(MINT, 2.0 + 2.0 * (1 - done_p), 0.55 * done_p))
        text(c, "成片 · 可交付", 1210, 382, kind="sans_m", size=28, color=CREAM)
        text(c, "deliverable", 1760, 380, kind="mono_r", size=19, color=MUTED, align="right")
        line(c, 1210, 398, 1760, 398, stroke(LINE, 1.4, 0.09))
        poster = keyframe_image(3.1, bundle=4, door=0.45, sub=1.0, ai=1.0, anim=False)
        draw_image(c, poster, 1210, 420, 150, 267, radius=10, zoom=1.0)
        tx = 1384
        text(c, "EP01_SC03_SH07_v2.mp4", tx, 452, kind="mono_m", size=23, color=CREAM)
        text(c, "9:16 · 1080×1920 · H.264", tx, 484, kind="mono_r", size=19, color=MUTED)
        items = [
            ("字幕 SRT", SOFT, PANEL2, EDGE),
            ("响度归一 −14 LUFS", SOFT, PANEL2, EDGE),
            ("AI 显式水印", SOFT, PANEL2, EDGE),
            ("隐式元数据", SOFT, PANEL2, EDGE),
            ("v2 · 已通过", MINT, PANEL2, MINT),
        ]
        cx_, cy_ = tx, 508
        for k, (label, fg, bg, bd) in enumerate(items):
            w_ = text_w(label, "mono_r", 18) + 24
            if cx_ > tx and cx_ + w_ > tx + 378:
                cx_ = tx
                cy_ += 42
            t_in = 424 + k * 6 if k < 4 else 448
            e_ = ease_out(part(f, t_in, t_in + 8))
            if e_ > 0.004:
                c.save()
                c.translate(cx_, cy_ + (1 - e_) * 8)
                chip(c, 0, 17, label, h=34, size=18, kind="mono_r", fg=fg, bg=bg, border=bd, padx=12, alpha=min(1.0, e_ * 1.5))
                c.restore()
            cx_ += w_ + 8
        text(c, "render_job · SH07 · 状态机 done", 1210, 728, kind="mono_r", size=18, color=DIM, alpha=ease_out(part(f, 424, 432)))
        line(c, 1210, 752, 1760, 752, stroke(LINE, 1.4, 0.09))
        if done_p > 0:
            art.check_dot(c, 1224, 800, 15, MINT, part(f, 448, 455), alpha=done_p, bg=PANEL)
            text(c, "渲染完成 · 可交付", 1250, 809, kind="sans_m", size=26, color=MINT, alpha=done_p)
            text(c, "EP01 · SC03 · SH07", 1760, 808, kind="mono_r", size=19, color=MUTED, align="right", alpha=done_p)
        else:
            text(c, "等待渲染完成…", 1210, 809, kind="sans_m", size=25, color=MUTED, alpha=0.8)
        c.restore()
        c.restore()

    active = 4 + ease_io(part(f, 436, 448))
    art.draw_rail(c, active, active, 1 - ease_io(part(f, 450, 462)))


# ======================================================================= S6 ==
SKINS = [
    dict(color=ROSE, name="快速创作", mode="personal · P1", x=170),
    dict(color=AMBER, name="工作室生产", mode="team · P0 / MVP", x=710),
    dict(color=MINT, name="企业项目", mode="enterprise · P2", x=1250),
]
SKIN_Y, SKIN_W, SKIN_H = 300, 500, 560
SLAB_X, SLAB_Y, SLAB_W, SLAB_H = 380, 420, 1160, 340
THUMBS = [("#2a2150", "#4a2a5a"), ("#20305a", "#2a1b44"), ("#3a2a1c", "#2b1c44"), ("#1c3a36", "#232050"), ("#3a1c2a", "#241a48"), ("#3a2358", "#6a2f4f")]


def skin_frame(i, f):
    t0, t1 = 494 + 2 * i, 508 + 2 * i
    t = ease_io(part(f, t0, t1))
    sx = SLAB_X + (SLAB_W / 3.0) * i
    sw = SLAB_W / 3.0
    fx = SKINS[i]["x"]
    return lerp(sx, fx, t), lerp(SLAB_Y, SKIN_Y, t), lerp(sw, SKIN_W, t), lerp(SLAB_H, SKIN_H, t), t


def skin_header(c, px, py, color, name, mode, a):
    rrect(c, px + 34, py + 38, 46, 6, 3, fill(color, a))
    text(c, name, px + 34, py + 98, kind="sans_b", size=42, color=CREAM, alpha=a)
    text(c, mode, px + 34, py + 131, kind="mono_m", size=20, color=color, alpha=a * 0.98)
    line(c, px + 34, py + 156, px + 466, py + 156, stroke(LINE, 1.4, 0.09 * a))


def skin_quick(c, px, py, f, a):
    """快速创作 — 模板 → 一键生成 → 导出."""
    color = ROSE
    text(c, "模板", px + 34, py + 202, kind="mono_r", size=19, color=MUTED, alpha=a)
    cx = px + 34
    for lab, sel in (("雨夜重逢", True), ("逆袭", False), ("甜宠", False)):
        w = chip(c, cx, py + 236, lab, h=40, size=21, kind="sans_m", fg=CREAM if sel else MUTED,
                 bg=color if sel else PANEL2, border=color if sel else EDGE, padx=16, alpha=a * (1.0 if sel else 0.85))
        cx += w + 10
    # big button
    bx, by, bw, bh = px + 34, py + 290, 432, 78
    rrect(c, bx, by, bw, bh, 18, fill(color, a))
    text(c, "一键生成", bx + bw / 2, by + 52, kind="sans_b", size=32, color=INK0, alpha=a, align="center")
    # sheen sweep
    sp = part(f, 524, 542)
    if 0.0 < sp < 1.0:
        c.save()
        c.clipRRect(sk.RRect.MakeRectXY(rect(bx, by, bw, bh), 18, 18), True)
        sx = bx - 90 + (bw + 180) * ease_io(sp)
        c.drawPath(art.path_from([(sx, by + bh), (sx + 46, by + bh), (sx + 100, by), (sx + 54, by)], close=True), fill(CREAM, 0.22 * a))
        c.restore()
    # toggle
    text(c, "仅成片确认", px + 34, py + 421, kind="sans_r", size=26, color=CREAM, alpha=a)
    rrect(c, px + 408, py + 404, 58, 32, 16, fill(color, a))
    circle(c, px + 450, py + 420, 12, fill(CREAM, a))
    text(c, "低门槛 · 快出片 · 便宜", px + 34, py + 492, kind="sans_r", size=23, color=MUTED, alpha=a * 0.95)
    text(c, "模板 → 一键生成 → 导出", px + 34, py + 526, kind="mono_r", size=18, color=DIM, alpha=a)


def skin_team(c, px, py, f, a):
    """工作室生产 — 分镜表、审片队列、预算."""
    color = AMBER
    text(c, "分镜表", px + 34, py + 200, kind="mono_r", size=19, color=MUTED, alpha=a)
    text(c, "6 镜 · 1 镜审片中", px + 466, py + 200, kind="mono_r", size=17, color=DIM, alpha=a, align="right")
    for k in range(6):
        col_i, row_i = k % 3, k // 3
        x = px + 34 + col_i * 148
        y = py + 212 + row_i * 92
        hi = k == 5
        rrect(c, x, y, 136, 82, 10, fill(AMBER, (0.12 if hi else 0.0) * a) if hi else fill(PANEL2, 0.8 * a))
        rrect(c, x, y, 136, 82, 10, stroke(AMBER if hi else LINE, 2.4 if hi else 1.2, (0.85 if hi else 0.10) * a))
        g0, g1 = THUMBS[k]
        rrect(c, x + 10, y + 10, 34, 62, 6, fill(shader=lgrad(0, y, 0, y + 62, [(0, g0, a), (1, g1, a)])))
        rrect(c, x + 15, y + 48, 24, 16, 3, fill(AMBER if not hi else ROSE, 0.85 * a))
        circle(c, x + 24, y + 24, 4, fill(CREAM, 0.65 * a))
        sid = f"SH0{k + 2}"
        text(c, sid, x + 52, y + 40, kind="mono_m", size=18, color=AMBER if hi else SOFT, alpha=a)
        text(c, "4.0s", x + 52, y + 61, kind="mono_r", size=15, color=MUTED if hi else DIM, alpha=a)
        if hi:
            star(c, x + 122, y + 16, 7, 0.34, 4, 0.3, fill(AMBER, a))
    # review queue mini
    text(c, "审片队列", px + 34, py + 428, kind="mono_r", size=18, color=MUTED, alpha=a)
    for k, sid in enumerate(("SH05", "SH06")):
        x = px + 124 + k * 116
        art.check_dot(c, x, py + 422, 9, MINT, 1.0, alpha=a)
        text(c, f"{sid} 通过", x + 17, py + 428, kind="mono_r", size=18, color=SOFT, alpha=a)
    # budget
    text(c, "预算", px + 34, py + 506, kind="sans_m", size=23, color=CREAM, alpha=a)
    rrect(c, px + 100, py + 489, 298, 9, 4.5, fill(LINE, 0.10 * a))
    bp = ease_out(part(f, 522, 538), 3.0)
    if bp > 0:
        rrect(c, px + 100, py + 489, max(9.0, 298 * 0.62 * bp), 9, 4.5, fill(AMBER, a))
    text(c, "62%", px + 466, py + 506, kind="mono_m", size=21, color=AMBER, alpha=a, align="right")


def skin_enterprise(c, px, py, f, a):
    """企业项目 — 多级审批、审计留痕、开放 API / 私有化."""
    color = MINT
    text(c, "多级审批", px + 34, py + 200, kind="mono_r", size=19, color=MUTED, alpha=a)
    nodes = [("剧本", "已通过"), ("分镜", "已通过"), ("关键帧", "已通过"), ("视频", "审批中"), ("成片", "待审")]
    ys = [py + 230 + k * 38 for k in range(5)]
    line(c, px + 48, ys[0], px + 48, ys[4], stroke(MINT, 2.2, 0.30 * a))
    line(c, px + 48, ys[0], px + 48, ys[2], stroke(MINT, 2.6, 0.85 * a))
    for k, (name, status) in enumerate(nodes):
        yy = ys[k]
        if k < 3:
            art.check_dot(c, px + 48, yy, 11, MINT, 1.0, alpha=a)
            text(c, name, px + 76, yy + 9, kind="sans_m", size=24, color=CREAM, alpha=a)
            text(c, status, px + 466, yy + 7, kind="mono_r", size=18, color=MINT, alpha=a * 0.9, align="right")
        elif k == 3:
            pulse = 1 + 0.16 * math.sin(f * 0.3)
            circle(c, px + 48, yy, 17 * pulse, fill(AMBER, 0.18 * a))
            circle(c, px + 48, yy, 11, fill(PANEL2, a))
            circle(c, px + 48, yy, 11, stroke(AMBER, 2.6, a))
            circle(c, px + 48, yy, 4.5, fill(AMBER, a))
            text(c, name, px + 76, yy + 9, kind="sans_m", size=24, color=AMBER, alpha=a)
            text(c, status, px + 466, yy + 7, kind="mono_m", size=18, color=AMBER, alpha=a, align="right")
        else:
            circle(c, px + 48, yy, 10, fill(PANEL2, a))
            circle(c, px + 48, yy, 10, stroke(LINE, 2.0, 0.28 * a))
            text(c, name, px + 76, yy + 9, kind="sans_m", size=24, color=MUTED, alpha=a)
            text(c, status, px + 466, yy + 7, kind="mono_r", size=18, color=DIM, alpha=a, align="right")
    # audit
    text(c, "审计留痕 · audit_log", px + 34, py + 418, kind="mono_r", size=18, color=MUTED, alpha=a)
    rrect(c, px + 34, py + 430, 432, 66, 12, fill(INK0, 0.5 * a))
    rrect(c, px + 34, py + 430, 432, 66, 12, stroke(LINE, 1.2, 0.09 * a))
    text(c, "10:42  erik · approve SH07", px + 50, py + 458, kind="mono_r", size=16, color=SOFT, alpha=a * 0.9)
    text(c, "10:44  system · render_job queued", px + 50, py + 482, kind="mono_r", size=16, color=MUTED, alpha=a * 0.9)
    # chips
    cx = px + 34
    for lab in ("开放 API", "私有化", "审计导出"):
        w = chip(c, cx, py + 526, lab, h=34, size=18, kind="mono_r", fg=SOFT, bg=PANEL2, border=MINT, padx=13, alpha=a)
        cx += w + 9


def draw_skin_content(c, i, px, py, f, a):
    if a <= 0.004:
        return
    sk_ = SKINS[i]
    skin_header(c, px, py, sk_["color"], sk_["name"], sk_["mode"], a)
    if i == 0:
        skin_quick(c, px, py, f, a)
    elif i == 1:
        skin_team(c, px, py, f, a)
    else:
        skin_enterprise(c, px, py, f, a)


def s6(c, f):
    """一套生产内核 · 三种工作台皮肤 (15.5 - 18.5 s)."""
    draw_bg(c, f)

    # ---- headlines: first line in, then roll to the second line
    if f < 497:
        out = ease_in(part(f, 491, 497), 2.4)
        draw_headline(c, [("一套", CREAM), ("生产内核", AMBER)], f, 462, y=226 - 58 * out, stag=6, alpha=1 - out)
    else:
        draw_headline(c, [("三种", AMBER), ("工作台皮肤", CREAM)], f, 497, y=226, stag=4, dur=12, rise=44)
    meta_line(c, f, 465, 492, "plan + tenant.settings · 同一套 API 与数据模型")
    meta_line(c, f, 506, 547, "皮肤 · 检查点 · 配额 · 计费，由配置决定")

    # ---- kernel slab -> three skins
    rise = ease_out(part(f, 462, 480), 3.2)
    dy = (1 - rise) * 560
    pe = ease_io(part(f, 548, 555))  # final fade of the skins
    if f < 494:
        c.save()
        c.translate(0, dy)
        rrect(c, SLAB_X, SLAB_Y, SLAB_W, SLAB_H, 30, fill(shader=lgrad(0, SLAB_Y, 0, SLAB_Y + SLAB_H, [(0, "#1e1838", 1), (1, "#100d20", 1)])))
        rrect(c, SLAB_X, SLAB_Y, SLAB_W, SLAB_H, 30, stroke(LINE, 1.8, 0.15))
        # amber lip along the top edge
        rrect(c, SLAB_X + 120, SLAB_Y - 2, SLAB_W - 240, 4, 2, fill(AMBER, 0.9))
        prect(c, SLAB_X + 150, SLAB_Y - 14, SLAB_W - 300, 26, fill(AMBER, 0.22, blur=16))
        c.restore()
    else:
        for i in range(3):
            x, y, w, h, t = skin_frame(i, f)
            y_draw = y + dy + 18 * pe
            pa = 1 - pe
            rrect(c, x, y_draw, w, h, lerp(30, 26, t), fill(shader=lgrad(0, y_draw, 0, y_draw + h, [(0, "#1e1838", pa), (1, "#100d20", pa)])))
            rrect(c, x, y_draw, w, h, lerp(30, 26, t), stroke(LINE, 1.8, 0.15 * pa))
            col_i = SKINS[i]["color"]
            ca = ease_out(part(f, 505 + 2 * i, 515 + 2 * i)) * pa
            if ca > 0.004:
                rrect(c, x + 120, y_draw - 2, w - 240, 4, 2, fill(col_i, 0.9 * ca))
                prect(c, x + 150, y_draw - 14, w - 300, 26, fill(col_i, 0.24 * ca, blur=16))
                # content clipped to the moving panel
                c.save()
                c.clipRRect(sk.RRect.MakeRectXY(rect(x, y_draw, w, h), lerp(30, 26, t), lerp(30, 26, t)), True)
                c.translate(x - SKINS[i]["x"], y_draw - SKIN_Y)
                draw_skin_content(c, i, SKINS[i]["x"], SKIN_Y, f, ca)
                c.restore()

    # ---- slab content (kernel identity), fades as the slab splits
    sc = 1 - ease_in(part(f, 492, 498), 2.0)
    if f >= 470 and sc > 0.004:
        c.save()
        c.translate(0, dy)
        c.saveLayerAlpha(None, int(round(sc * 255)))
        ta = ease_out(part(f, 472, 482))
        if ta > 0:
            star(c, 422, 570 + (1 - ta) * 10, 13, 0.3, 4, 0.2, fill(AMBER, ta))
            text(c, "生产内核", 444, 586 + (1 - ta) * 12, kind="sans_b", size=58, color=CREAM, alpha=min(1, ta * 1.6), blur=(1 - ta) * 6)
            text(c, "kernel · 6-stage pipeline", 446, 628 + (1 - ta) * 10, kind="mono_r", size=22, color=MUTED, alpha=ta * 0.95)
        chip_rows = [
            ([(r"/api/v1", AMBER, True), ("状态机", SOFT, False), ("资产库", SOFT, False), ("模型网关", SOFT, False)], 500),
            ([("审核门禁", SOFT, False), ("credit_hold", AMBER, True), ("多租户 RLS", SOFT, False)], 552),
            ([("generation_attempt", SOFT, False), ("generation_task", SOFT, False)], 604),
        ]
        k = 0
        for row, cy in chip_rows:
            cx = 800
            for lab, fg, hot in row:
                e = ease_out(part(f, 476 + k * 1.4, 486 + k * 1.4))
                k += 1
                if e <= 0.004:
                    w = text_w(lab, "mono_r", 21) + 32
                    cx += w + 12
                    continue
                c.save()
                c.translate(cx, cy + (1 - e) * 10)
                w = chip(c, 0, 0, lab, h=40, size=21, kind="mono_m" if hot else "mono_r",
                         fg=AMBER if hot else SOFT, bg=AMBER if hot else PANEL2,
                         border=None if hot else EDGE, padx=16, alpha=min(1.0, e * 1.5) * (1.0 if hot else 0.92))
                c.restore()
                cx += w + 12
        # SH07 tile
        te = part(f, 484, 494)
        if te > 0:
            s = 0.86 + 0.14 * back_out(te, 2.0)
            tex, tey, tw_, th_ = 1404, 490, 112, 199
            c.save()
            c.translate(tex + tw_ / 2, tey + th_ / 2)
            c.scale(s, s)
            c.translate(-(tex + tw_ / 2), -(tey + th_ / 2))
            timg = keyframe_image(f / 30.0, bundle=4, door=0.45, sub=1.0, ai=1.0, anim=True)
            draw_image(c, timg, tex, tey, tw_, th_, radius=10, shadow=False, border=False, alpha=min(1.0, te * 1.6))
            rrect(c, tex, tey, tw_, th_, 10, stroke(AMBER, 2.2, 0.75 * min(1.0, te * 1.6)))
            text(c, "SH07 · v2", tex + tw_ / 2, tey + th_ + 28, kind="mono_m", size=17, color=AMBER, align="center", alpha=min(1.0, te * 1.6))
            c.restore()
        c.restore()
        c.restore()

    # ---- shared base strip
    bp = ease_out(part(f, 514, 526), 3.0)
    sa = min(1.0, bp * 1.6) * (1 - pe)
    if sa > 0.004:
        sy = 884 + (1 - bp) * 24 + 16 * pe
        rrect(c, 170, sy, 1520, 62, 18, fill(PANEL, 0.94 * sa))
        rrect(c, 170, sy, 1520, 62, 18, stroke(LINE, 1.6, 0.12 * sa))
        star(c, 202, sy + 31, 11, 0.32, 4, 0.0, fill(MINT, sa))
        text(c, "共用底座", 222, sy + 40, kind="sans_m", size=26, color=CREAM, alpha=sa)
        text(c, "默认开启 · 不可关闭", 346, sy + 39, kind="mono_r", size=21, color=MUTED, alpha=sa)
        items = ["内容审核", "AI 标识", "租户隔离", "预扣计费"]
        sizes = [text_w(it, "mono_m", 20) + 28 for it in items]
        x = 1660 - (sum(sizes) + 12 * 3)
        for it, w_ in zip(items, sizes):
            chip(c, x, sy + 31, it, h=36, size=20, kind="mono_m", fg="#bdf4e6", bg=PANEL2, border=MINT, padx=14, alpha=sa)
            x += w_ + 12

    # ---- 小剧灵 (celebrate) pops up bottom-right, jumps, exits with the cut
    pp = part(f, 516, 527)
    if pp > 0:
        pop = back_out(pp, 2.2)
        pet_a = min(1.0, pp * 3) * (1 - ease_io(part(f, 550, 555)))
        jump = part(f, 545, 554)
        dyj = -44 * math.sin(jump * math.pi)
        dyb = 6 * math.sin(f * 0.34)
        rot = 3 * math.sin(f * 0.21) + 7 * math.sin(jump * math.pi)
        draw_pet(c, "celebrate", 1800, 1024 + dyb + dyj, 200 * (0.6 + 0.4 * pop), alpha=pet_a, rot=rot)
        # confetti burst on pop
        pr = part(f, 517, 531)
        if 0.0 < pr < 1.0:
            for k in range(7):
                ang = -math.pi * 0.92 + k * (math.pi * 0.84 / 6)
                rr = 30 + 78 * ease_out(pr, 2.0)
                sx_, sy_ = 1790 + math.cos(ang) * rr, 930 + math.sin(ang) * rr * 0.9 + 24 * pr * pr
                cc = (AMBER, MINT, ROSE, VIOLET, AMBER, CREAM, AMBER)[k]
                star(c, sx_, sy_, 9 * (1 - pr * 0.5), 0.34, 4, pr * 2 + k, fill(cc, (1 - pr) * 0.95 * pet_a))


# ======================================================================= S7 ==
def s7(c, f):
    """End card (18.5 - 21.5 s), stationary from END_HOLD_START."""
    draw_bg(c, f)
    prect(c, 0, 0, W, H, fill(shader=rgrad(960, 226, 660, [(0, AMBER, 0.13), (0.5, AMBER, 0.045), (1, AMBER, 0.0)])))
    prect(c, 0, 0, W, H, fill(shader=rgrad(220, 1010, 720, [(0, VIOLET, 0.10), (1, VIOLET, 0.0)])))
    prect(c, 0, 0, W, H, fill(shader=rgrad(1700, 990, 660, [(0, ROSE, 0.07), (1, ROSE, 0.0)])))

    # ---- 小剧灵 (celebrate) drops in, lands with a squash, then holds
    pet_y, sx, sy, rot = 318.0, 1.0, 1.0, 0.0
    if f < 561:
        fp = part(f, 547, 561)
        pet_y = lerp(-30, 318, ease_in(fp, 2.0))
        rot = -11 * (1 - fp)
        sx, sy = 0.95, 1.07
    else:
        d = f - 561
        q = math.exp(-d * 0.42) * math.cos(d * 1.25) if d < 24 else 0.0
        sy = 1 - 0.13 * q
        sx = 1 + 0.09 * q
    draw_pet(c, "celebrate", 960, pet_y, 236, rot=rot, sx=sx, sy=sy)
    pr = part(f, 561, 573)
    if 0.0 < pr < 1.0:
        oval(c, 960, 326, 64 + 74 * ease_out(pr), 11 + 13 * ease_out(pr), stroke(AMBER, 3.2, (1 - pr) * 0.6))

    # ---- title
    S = 110
    y_title = 590
    t1, t2 = "AI 短剧", "生产系统"
    tr = 0.012
    w1 = text_w(t1, "sans_b", S, tr)
    w2 = text_w(t2, "sans_b", S, tr)
    gap = 16
    x0 = 960 - (w1 + gap + w2) / 2
    e1 = ease_out(part(f, 553, 565), 3.0)
    if e1 > 0:
        text(c, t1, x0, y_title + (1 - e1) * 26, kind="sans_b", size=S, color=CREAM, alpha=min(1.0, e1 * 1.6), blur=(1 - e1) * 8, tracking=tr)
    e2 = ease_out(part(f, 561, 573), 3.0)
    if e2 > 0:
        x2 = x0 + w1 + gap
        sh = lgrad(x2, 0, x2 + w2, 0, [(0, AMBER, 1), (0.48, "#ff7b6b", 1), (1, ROSE, 1)])
        text(c, t2, x2, y_title + (1 - e2) * 26, kind="sans_b", size=S, color=CREAM, shader=sh, alpha=min(1.0, e2 * 1.6), blur=(1 - e2) * 8, tracking=tr)

    # ---- English line
    ef = ease_out(part(f, 566, 578), 3.0)
    if ef > 0:
        text(c, "AI Short Drama Production System", 960, 648 + (1 - ef) * 14, kind="sans_r", size=31, color=MUTED,
             alpha=min(1.0, ef * 1.6) * 0.96, align="center", tracking=0.13, blur=(1 - ef) * 5)

    # ---- gradient underline sweep
    ue = ease_out(part(f, 568, 586), 3.0)
    if ue > 0:
        uw = 440 * ue
        c.save()
        rrect(c, 740, 692, max(6.0, uw), 6, 3, fill(shader=lgrad(740, 0, 1180, 0, [(0, AMBER, 1), (0.5, ROSE, 1), (1, VIOLET, 1)])))
        prect(c, 760, 688, max(6.0, uw - 40), 16, fill(ROSE, 0.24, blur=10))
        c.restore()
        ha = 1 - part(f, 584, 591)
        if ha > 0.004:
            circle(c, 740 + uw, 695, 12, fill(CREAM, 0.35 * ha, blur=5))
            circle(c, 740 + uw, 695, 6, fill(CREAM, ha))

    # ---- links row 1: repo + site
    lk1, lk2 = "github.com/erikwang2013/ai-short-drama", "package.erik.xyz/ai-short-drama"
    k1 = "mono_r", 29
    wl1 = text_w(lk1, *k1)
    wl2 = text_w(lk2, *k1)
    ws = text_w("·", *k1)
    g = 30
    tot = wl1 + g + ws + g + wl2
    lx = 960 - tot / 2
    a_ = ease_out(part(f, 572, 583), 3.0)
    if a_ > 0:
        text(c, lk1, lx, 752 + (1 - a_) * 12, kind=k1[0], size=k1[1], color=CREAM, alpha=min(1.0, a_ * 1.6) * 0.95, blur=(1 - a_) * 5)
    a_ = ease_out(part(f, 576, 586), 3.0)
    if a_ > 0:
        text(c, "·", lx + wl1 + g, 752 + (1 - a_) * 12, kind=k1[0], size=k1[1], color=MUTED, alpha=min(1.0, a_ * 1.6))
    a_ = ease_out(part(f, 577, 588), 3.0)
    if a_ > 0:
        text(c, lk2, lx + wl1 + g + ws + g, 752 + (1 - a_) * 12, kind=k1[0], size=k1[1], color=CREAM, alpha=min(1.0, a_ * 1.6) * 0.95, blur=(1 - a_) * 5)

    # ---- links row 2: author + license + version
    r2y = 814
    author = "艾瑞可 erik · erik.xyz"
    wa = text_w(author, "sans_m", 30)
    wlic = text_w("Apache-2.0", "mono_r", 20) + 34
    wver = text_w(VERSION_LABEL, "mono_r", 20) + 34
    gap2 = 26
    tot2 = wa + gap2 + wlic + gap2 + wver
    rx = 960 - tot2 / 2
    a_ = ease_out(part(f, 578, 589), 3.0)
    if a_ > 0:
        text(c, author, rx, r2y + (1 - a_) * 12, kind="sans_m", size=30, color=SOFT, alpha=min(1.0, a_ * 1.6) * 0.95, blur=(1 - a_) * 5)
    a_ = ease_out(part(f, 581, 591), 3.0)
    if a_ > 0:
        chip(c, rx + wa + gap2, r2y - 11 + (1 - a_) * 10, "Apache-2.0", h=40, size=20, kind="mono_r", fg=SOFT, bg=None, border=MUTED,
             padx=17, alpha=min(1.0, a_ * 1.6) * 0.85)
    a_ = ease_out(part(f, 583, 593), 3.0)
    if a_ > 0:
        chip(c, rx + wa + gap2 + wlic + gap2, r2y - 11 + (1 - a_) * 10, VERSION_LABEL, h=40, size=20, kind="mono_r", fg=SOFT, bg=None, border=MUTED,
             padx=17, alpha=min(1.0, a_ * 1.6) * 0.85)


# ================================================================ dispatcher ==
SHOT_FN = [s1, s2, s3, s4, s5, s6, s7]
SHOT_NAMES = ["剧本→分镜", "资产绑定", "生成流水线", "审片", "合成导出", "内核·皮肤", "定版"]


def shot_of(f):
    for i, (a, b) in enumerate(SHOTS):
        if a <= f < b:
            return i, a, b
    return len(SHOTS) - 1, SHOTS[-1][0], SHOTS[-1][1]


def draw_scene(c, f):
    i, _, _ = shot_of(f)
    c.save()
    SHOT_FN[i](c, f)
    c.restore()


def empty_surface():
    return sk.Surface(W, H, sk.ColorType.kRGBA_8888_ColorType)


def render_array(surf, f, samples=2):
    """Render frame f (float) with temporal supersampling inside its shot. -> (H, W, 3) uint8."""
    c = surf.getCanvas()
    _, a, b = shot_of(f)
    c.clear(col(INK0))
    if samples <= 1 or f >= END_HOLD_START or (b - a) <= 2:
        draw_scene(c, f)
        return np.ascontiguousarray(surf.makeImageSnapshot().toarray()[:, :, :3])
    t0 = max(a, f - 0.24)
    t1 = min(b - 0.002, f + 0.24)
    draw_scene(c, t0)
    acc = surf.makeImageSnapshot().toarray()[:, :, :3].astype(np.uint16)
    draw_scene(c, t1)
    acc += surf.makeImageSnapshot().toarray()[:, :, :3]
    return ((acc + 1) // 2).astype(np.uint8)


# ================================================================ rendering ==
def _worker_init():
    global _SURF
    _SURF = empty_surface()


def _worker_frame(args):
    f, samples = args
    return render_array(_SURF, f, samples).tobytes()


def build_audio(wav_path):
    import audio
    audio.build(wav_path)


def render_video(out_path, start=0, stop=FRAMES, workers=None, crf=17, preset="slow", log=print):
    out_path = Path(out_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)
    workers = workers or max(1, min(8, (os.cpu_count() or 4) - 2))
    frames = list(range(start, stop))
    n = len(frames)
    dur = n / FPS
    t_start = time.time()
    with tempfile.TemporaryDirectory(prefix="cinetic-audio-") as td:
        wav = Path(td) / "score.wav"
        build_audio(wav)
        log(f"audio built in {time.time() - t_start:.1f}s -> {wav.stat().st_size / 1e6:.1f} MB")
        # I-frame exactly at the end-card hold so the decoded hold is bit-stable,
        # not a drifting reconstruction until the next keyint boundary.
        force = []
        if start <= END_HOLD_START < stop:
            force = ["-force_key_frames", f"{(END_HOLD_START - start) / FPS:.6f}"]
        cmd = [
            "ffmpeg", "-y", "-hide_banner", "-loglevel", "error",
            "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{W}x{H}", "-r", str(FPS), "-i", "-",
            "-ss", f"{start / FPS:.6f}", "-t", f"{dur:.6f}", "-i", str(wav),
            "-vf", "scale=in_range=full:out_color_matrix=bt709:out_range=tv,format=yuv420p,setsar=1,"
                   "setparams=range=tv:color_primaries=bt709:color_trc=bt709:colorspace=bt709",
            "-c:v", "libx264", "-preset", preset, "-crf", str(crf), "-profile:v", "high", "-level", "4.1",
            "-pix_fmt", "yuv420p", "-g", "60", "-bf", "2",
            "-color_primaries", "bt709", "-color_trc", "bt709", "-colorspace", "bt709", "-color_range", "tv",
            "-c:a", "aac", "-b:a", "256k", "-ar", "48000", "-ac", "2",
            "-t", f"{dur:.6f}", "-movflags", "+faststart",
            "-metadata", "title=AI 短剧生产系统 · Cinetic launch film",
            *force,
            str(out_path),
        ]
        proc = subprocess.Popen(cmd, stdin=subprocess.PIPE)
        done = 0
        try:
            if workers == 1:
                surf = empty_surface()
                for f in frames:
                    proc.stdin.write(render_array(surf, f, 2).tobytes())
                    done += 1
            else:
                from multiprocessing import get_context
                ctx = get_context("fork")
                with ProcessPoolExecutor(max_workers=workers, mp_context=ctx, initializer=_worker_init) as pool:
                    for buf in pool.map(_worker_frame, [(f, 2) for f in frames], chunksize=3):
                        proc.stdin.write(buf)
                        done += 1
                        if done % 60 == 0:
                            log(f"  {done}/{n} frames ({time.time() - t_start:.1f}s)")
        finally:
            proc.stdin.close()
            rc = proc.wait()
        if rc != 0:
            raise RuntimeError(f"ffmpeg failed with rc={rc}")
    log(f"rendered {n} frames in {time.time() - t_start:.1f}s -> {out_path}")


def rgb_image(arr):
    rgba = np.empty((arr.shape[0], arr.shape[1], 4), np.uint8)
    rgba[:, :, :3] = arr
    rgba[:, :, 3] = 255
    return sk.Image.fromarray(rgba)


def render_still(f, out_path, samples=2):
    surf = empty_surface()
    arr = render_array(surf, float(f), samples)
    img = rgb_image(arr)
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    img.save(str(out), sk.kPNG)


SHEET_FRAMES = [
    (14, "S1 剧本原文"), (58, "S1 结构化分镜"),
    (106, "S2 资产绑定"), (162, "S2 绑定完成 · 奔跑"),
    (200, "S3 解码关键帧"), (252, "S3 配音 + 网关 fallback"),
    (352, "S4 审片通过"), (388, "S4 回到 SH07"),
    (424, "S5 FFmpeg 分阶段合成"), (486, "S6 一套生产内核"),
    (528, "S6 三种工作台皮肤"), (622, "S7 定版"),
]


def render_contact_sheet(out_path, samples=2, log=print):
    cols, rows = 4, 3
    tw, th = 440, 248
    gx, gy = 24, 22
    mx, top, lab = 32, 84, 34
    sw = mx * 2 + cols * tw + (cols - 1) * gx
    sh = top + rows * (th + lab) + (rows - 1) * gy + 24
    surf = empty_surface()
    sheet = sk.Surface(sw, sh, sk.ColorType.kRGBA_8888_ColorType)
    c = sheet.getCanvas()
    c.clear(col(INK0))
    prect(c, 0, 0, sw, sh, fill(shader=lgrad(0, 0, 0, sh, [(0, "#100d1c", 1), (1, INK0, 1)])))
    text(c, "AI 短剧生产系统 · Cinetic launch film", mx, 48, kind="sans_m", size=28, color=CREAM)
    text(c, "CONTACT SHEET · 12 FRAMES", mx + 2, 70, kind="mono_r", size=15, color=MUTED, tracking=0.12)
    text(c, f"{W}×{H} · {FPS} fps · {DURATION:.1f} s · 一套生产内核 · 三种工作台皮肤", sw - mx, 56, kind="mono_r", size=17, color=MUTED, align="right")
    for k, (fr, name) in enumerate(SHEET_FRAMES):
        log(f"  sheet frame {fr} ({name})")
        arr = render_array(surf, float(fr), samples)
        img = rgb_image(arr)
        cx = mx + (k % cols) * (tw + gx)
        cy = top + (k // cols) * (th + lab + gy)
        c.save()
        c.clipRRect(sk.RRect.MakeRectXY(rect(cx, cy, tw, th), 10, 10), True)
        c.drawImageRect(img, rect(0, 0, W, H), rect(cx, cy, tw, th), sk.SamplingOptions(sk.CubicResampler.Mitchell()))
        c.restore()
        rrect(c, cx, cy, tw, th, 10, stroke(LINE, 1.5, 0.16))
        t = fr / FPS
        tw_t = text(c, f"{int(t // 60):02d}:{t % 60:05.2f}", cx, cy + th + 23, kind="mono_m", size=16, color=AMBER)
        text(c, name, cx + tw_t + 12, cy + th + 23, kind="sans_r", size=17, color=SOFT, alpha=0.92)
    out = Path(out_path)
    out.parent.mkdir(parents=True, exist_ok=True)
    sheet.makeImageSnapshot().save(str(out), sk.kPNG)
    log(f"contact sheet -> {out}")


def selftest(log=print):
    """Cheap invariants: shot coverage, hold stillness, determinism, key text fits."""
    assert SHOTS[0][0] == 0 and SHOTS[-1][1] == FRAMES, "shot list must cover all frames"
    assert all(a[1] == b[0] for a, b in zip(SHOTS, SHOTS[1:])), "shots must be contiguous"
    assert 16.0 <= DURATION <= 24.0
    assert 1.0 <= (FRAMES - END_HOLD_START) / FPS, "end hold must be >= 1.0 s"
    surf = empty_surface()
    # every shot boundary renders
    for a, b in SHOTS:
        for fr in (a, (a + b) // 2, b - 1):
            arr = render_array(surf, float(fr), 1)
            assert arr.shape == (H, W, 3) and arr.std() > 4.0, f"frame {fr} looks empty"
    # end card: stationary hold (every frame identical to the first hold frame)
    ref = render_array(surf, float(END_HOLD_START), 1)
    for fr in (END_HOLD_START + 7, END_HOLD_START + 22, FRAMES - 1):
        assert np.array_equal(ref, render_array(surf, float(fr), 1)), f"hold frame {fr} moved"
    # determinism: same frame rendered twice is identical
    a1 = render_array(surf, 233.0, 2)
    a2 = render_array(surf, 233.0, 2)
    assert np.array_equal(a1, a2), "render is not deterministic"
    # supersampling is actually blending (motion blur present mid-move)
    assert not np.array_equal(a1, render_array(surf, 233.0, 1)), "supersampling inactive"
    log("selftest ok: shots contiguous, hold stationary, deterministic, motion blur active")


def main():
    ap = argparse.ArgumentParser(description="Cinetic launch film for AI 短剧生产系统")
    ap.add_argument("--frame", type=int, help="render a single frame to PNG")
    ap.add_argument("--out", help="output path")
    ap.add_argument("--render", action="store_true", help="render the full film (or --start/--stop range)")
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--stop", type=int, default=FRAMES)
    ap.add_argument("--workers", type=int, default=None)
    ap.add_argument("--crf", type=int, default=17)
    ap.add_argument("--preset", default="slow")
    ap.add_argument("--poster", action="store_true", help="render the end-card poster still")
    ap.add_argument("--poster-frame", type=int, default=622)
    ap.add_argument("--contact-sheet", action="store_true")
    ap.add_argument("--selftest", action="store_true")
    args = ap.parse_args()

    if args.frame is not None:
        out = args.out or str(HERE / "out" / f"frame-{args.frame:04d}.png")
        render_still(args.frame, out)
        print(out)
    elif args.render:
        out = args.out or str(HERE / "out" / "cinetic-launch.mp4")
        render_video(out, start=args.start, stop=args.stop, workers=args.workers, crf=args.crf, preset=args.preset)
    elif args.poster:
        out = args.out or str(HERE / "out" / "poster.png")
        render_still(args.poster_frame, out, samples=1)
        print(out)
    elif args.contact_sheet:
        out = args.out or str(HERE / "out" / "contact-sheet.png")
        render_contact_sheet(out)
    elif args.selftest:
        selftest()
    else:
        ap.print_help()


if __name__ == "__main__":
    main()
