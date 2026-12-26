# Copyright 2026 erikwang2013. Licensed under the Apache License 2.0. https://erik.xyz
"""Deterministic original score + sound design for the Cinetic launch film.

Everything is synthesized from math (numpy/scipy): no samples, no recordings.
120 BPM, F major pad/bass/pluck bed plus foley for every beat of the picture,
synthesized stereo reverb, mastered to -15 LUFS integrated (ITU-R BS.1770-4)
with true peak <= -1 dBTP. Same input -> byte-identical WAV.

    python audio.py --out /tmp/score.wav      # synthesize + master
    python audio.py --check                   # meter self-checks + full build check
"""

import argparse
import math
import tempfile
import wave
from pathlib import Path

import numpy as np
from scipy import signal

from timeline import DURATION, FPS, SHOTS

SR = 48000
N = int(round(DURATION * SR))
TARGET_LUFS = -15.0
TP_CEIL_DB = -1.0

# ITU-R BS.1770-4 K-weighting biquads at 48 kHz (high shelf, then RLB high-pass).
_SHELF_B = np.array([1.53512485958697, -2.69169618940638, 1.19839281085285])
_SHELF_A = np.array([1.0, -1.69065929318241, 0.73248077421585])
_HP_B = np.array([1.0, -2.0, 1.0])
_HP_A = np.array([1.0, -1.99004745483398, 0.99007225036621])


# ------------------------------------------------------------ small helpers --
def sec(frame):
    return frame / FPS


def hz(midi):
    return 440.0 * 2.0 ** ((midi - 69) / 12.0)


def tt(dur):
    return np.arange(int(round(dur * SR))) / SR


def _rng(seed):
    return np.random.default_rng(seed)


def _noise(n, seed):
    return _rng(seed).standard_normal(n)


def _sos(kind, fc, order=2):
    return signal.butter(order, fc, btype=kind, fs=SR, output="sos")


def _filt(x, kind, fc, order=2):
    return signal.sosfilt(_sos(kind, fc, order), x)


def add(buf, sig, t, gain=1.0, pan=0.0):
    """Mix mono `sig` into stereo (N, 2) `buf` at time t (s). `pan` in [-1, 1], scalar or array."""
    i = int(round(t * SR))
    if i < 0:
        sig = sig[-i:]
        i = 0
    n = min(len(sig), N - i)
    if n <= 0:
        return
    s = sig[:n] * gain
    if np.isscalar(pan):
        a = (float(pan) + 1.0) * (math.pi / 4.0)
        buf[i:i + n, 0] += s * math.cos(a)
        buf[i:i + n, 1] += s * math.sin(a)
    else:
        a = (np.asarray(pan[:n], dtype=np.float64) + 1.0) * (math.pi / 4.0)
        buf[i:i + n, 0] += s * np.cos(a)
        buf[i:i + n, 1] += s * np.sin(a)


def _tail(t_, dur, fade=0.03):
    return np.clip((dur - t_) / fade, 0.0, 1.0)


# ------------------------------------------------------------ sound sources --
def _kick(out, t, gain=1.0, f_lo=46.0, f_hi=130.0, dur=0.42, tau=0.17, click=0.22):
    t_ = tt(dur)
    fr = f_lo + (f_hi - f_lo) * np.exp(-t_ / 0.030)
    ph = 2 * np.pi * np.cumsum(fr) / SR
    s = np.sin(ph) * np.exp(-t_ / tau) * (1.0 - np.exp(-t_ / 0.0012))
    s += click * np.sin(2 * np.pi * 1800.0 * t_) * np.exp(-t_ / 0.0035)
    add(out, s * _tail(t_, dur, 0.04), t, 0.46 * gain, 0.0)


def _clap(out, send, t, gain=1.0, seed=7):
    dur = 0.34
    t_ = tt(dur)
    n = len(t_)
    r = _rng(seed)
    xl, xr = r.standard_normal(n), r.standard_normal(n)
    e = 0.55 * np.exp(-t_ / 0.085)
    for off, a in ((0.0, 0.8), (0.011, 0.9), (0.023, 1.0)):
        oi = int(off * SR)
        e[oi:] += a * np.exp(-t_[:n - oi] / 0.009)
    e *= (1.0 - np.exp(-t_ / 0.001)) * _tail(t_, dur, 0.03)
    sos = _sos("bandpass", (850, 4200))
    sig = np.stack([signal.sosfilt(sos, xl) * e, signal.sosfilt(sos, xr) * e], axis=1) * (0.13 * gain)
    i = int(round(t * SR))
    m = min(n, N - i)
    out[i:i + m] += sig[:m]
    send[i:i + m] += 0.25 * sig[:m]


def _hat(out, t, gain=0.05, tau=0.02, pan=0.0, seed=11):
    dur = min(0.35, tau * 8.0) + 0.012
    t_ = tt(dur)
    s = _filt(_noise(len(t_), seed), "highpass", 6500)
    s *= (1.0 - np.exp(-t_ / 0.0008)) * np.exp(-t_ / tau) * _tail(t_, dur, 0.01)
    add(out, s, t, gain, pan)


def _crash(out, send, t, gain=0.08, decay=0.5, pan=0.0, seed=51):
    dur = min(2.2, decay * 5.0)
    t_ = tt(dur)
    x = _filt(_noise(len(t_), seed), "bandpass", (3000, 11000))
    s = x * (1.0 - np.exp(-t_ / 0.004)) * np.exp(-t_ / decay) * _tail(t_, dur, 0.1)
    add(out, s, t, gain, pan)
    add(send, s, t, 0.45 * gain, pan)


def _thump(out, t, gain=0.2, f0=110.0, f1=55.0, dur=0.3, tau=0.09):
    t_ = tt(dur)
    fr = f1 + (f0 - f1) * np.exp(-t_ / 0.03)
    ph = 2 * np.pi * np.cumsum(fr) / SR
    s = np.sin(ph) * (1.0 - np.exp(-t_ / 0.002)) * np.exp(-t_ / tau) * _tail(t_, dur, 0.04)
    add(out, s, t, gain, 0.0)


def _sub(out, t, midi, gain=0.38, drop=0.55, dur=0.7, tau=0.26):
    t_ = tt(dur)
    f = hz(midi)
    ph = 2 * np.pi * np.cumsum(f * (1.0 + drop * np.exp(-t_ / 0.045))) / SR
    s = (np.sin(ph) + 0.25 * np.sin(2 * ph) * np.exp(-t_ / (tau * 0.5)))
    s *= (1.0 - np.exp(-t_ / 0.004)) * np.exp(-t_ / tau) * _tail(t_, dur, 0.06)
    add(out, s, t, gain, 0.0)


def _bell(out, send, t, midi, gain=0.09, pan=0.0, decay=0.4, dur=1.5, wet=0.5):
    t_ = tt(dur)
    f = hz(midi)
    s = np.zeros(len(t_))
    for r, a in ((1.0, 1.0), (2.0, 0.5), (2.756, 0.3), (5.404, 0.15), (8.933, 0.06)):
        if f * r > 15000:
            continue
        s += a * np.sin(2 * np.pi * f * r * t_ + 0.3 * r) * np.exp(-t_ / (decay / r ** 0.65))
    s *= (1.0 - np.exp(-t_ / 0.0025)) * _tail(t_, dur, 0.06) * gain
    add(out, s, t, 1.0, pan)
    add(send, s, t, wet, pan)


def _tick(out, send, t, midi, gain=0.07, pan=0.0, decay=0.03, dur=0.14, wet=0.35):
    t_ = tt(dur)
    f = hz(midi)
    s = np.sin(2 * np.pi * f * t_) + 0.35 * np.sin(2 * np.pi * 2 * f * t_ + 0.4) + 0.2 * np.sin(2 * np.pi * 3 * f * t_)
    s *= (1.0 - np.exp(-t_ / 0.0015)) * np.exp(-t_ / decay)
    s += 0.35 * _noise(len(t_), 23) * np.exp(-t_ / 0.0022)
    s *= _tail(t_, dur, 0.02) * gain
    add(out, s, t, 1.0, pan)
    add(send, s, t, wet, pan)


def _pop(out, send, t, midi, gain=0.2, pan=0.0, wet=0.25):
    dur = 0.30
    t_ = tt(dur)
    f = hz(midi)
    ph = 2 * np.pi * np.cumsum(f * (1.0 - 0.34 * np.exp(-t_ / 0.012))) / SR
    s = (np.sin(ph) + 0.28 * np.sin(2 * ph) * np.exp(-t_ / 0.03)) * np.exp(-t_ / 0.075)
    s *= (1.0 - np.exp(-t_ / 0.0015))
    s += 0.3 * _noise(len(t_), 31) * np.exp(-t_ / 0.0025)
    s *= _tail(t_, dur, 0.03) * gain
    add(out, s, t, 1.0, pan)
    add(send, s, t, wet, pan)


def _zip(out, send, t, gain=0.06, pan0=0.0, pan1=0.0, seed=41):
    dur = 0.09
    t_ = tt(dur)
    x = _filt(_noise(len(t_), seed), "bandpass", (2400, 5600))
    s = x * (1.0 - np.exp(-t_ / 0.003)) * np.exp(-t_ / 0.018) * _tail(t_, dur, 0.01) * gain
    pan = pan0 + (pan1 - pan0) * np.linspace(0.0, 1.0, len(t_))
    add(out, s, t, 1.0, pan)
    add(send, s, t, 0.3, pan)


def _pat(out, t, pan, gain=0.07, seed=43, f=150.0):
    dur = 0.07
    t_ = tt(dur)
    s = np.sin(2 * np.pi * f * t_) * np.exp(-t_ / 0.022)
    s += 0.8 * _filt(_noise(len(t_), seed), "bandpass", (500, 1800)) * np.exp(-t_ / 0.012)
    s *= (1.0 - np.exp(-t_ / 0.002)) * _tail(t_, dur, 0.015) * gain
    add(out, s, t, 1.0, pan)


def _blip(out, send, t, midi, dur=0.085, gain=0.07, pan=0.15):
    t_ = tt(dur)
    f = hz(midi)
    ph = 2 * np.pi * np.cumsum(f * (1.0 - 0.05 * t_ / dur)) / SR
    s = np.sin(ph) + 0.4 * np.sin(2 * ph + 0.3) + 0.18 * np.sin(3 * ph + 0.9)
    s = _filt(s, "bandpass", (350, 2600))
    s *= np.clip(t_ / 0.008, 0, 1) * _tail(t_, dur, 0.03) * (0.65 + 0.35 * np.exp(-t_ / 0.05)) * gain * 0.9
    add(out, s, t, 1.0, pan)
    add(send, s, t, 0.3, pan)


def _boing(out, send, t, f0=350.0, f1=820.0, dur=0.2, gain=0.075, pan=0.6):
    t_ = tt(dur)
    u = t_ / dur
    ph = 2 * np.pi * np.cumsum(f0 * (f1 / f0) ** (u ** 0.7)) / SR
    s = (np.sin(ph) + 0.3 * np.sin(2 * ph)) * np.sin(np.pi * u) ** 0.8 * gain
    add(out, s, t, 1.0, pan)
    add(send, s, t, 0.3, pan)


def _buzz(out, send, t, midi, dur=0.075, gain=0.07, pan=0.0):
    t_ = tt(dur)
    f = hz(midi)
    s = sum(np.sin(2 * np.pi * f * k * t_) / k for k in (1, 3, 5, 7))
    s = _filt(s, "lowpass", 1600)
    s *= np.clip(t_ / 0.004, 0, 1) * _tail(t_, dur, 0.012) * gain * 0.7
    add(out, s, t, 1.0, pan)
    add(send, s, t, 0.3, pan)


_BANDS = [(220, 520), (520, 1200), (1200, 2800), (2800, 6500), (6500, 14000)]
_BAND_GAIN = [1.0 / math.sqrt(hi - lo) for lo, hi in _BANDS]


def _whoosh(out, send, t0, dur, pos0, pos1, gain, pan0=0.0, pan1=0.0, shape="bell", seed=1, wet=0.35):
    """Band-limited noise whose brightness glides from band pos0 to pos1 (0=dark, 4=bright)."""
    n = int(round(dur * SR))
    u = np.linspace(0.0, 1.0, n)
    pos = pos0 + (pos1 - pos0) * u
    x = _noise(n, seed)
    ws = [np.exp(-((pos - k) ** 2) / (2 * 0.8 ** 2)) for k in range(len(_BANDS))]
    tot = sum(ws)
    acc = np.zeros(n)
    for k, (lo, hi) in enumerate(_BANDS):
        acc += signal.sosfilt(_sos("bandpass", (lo, hi)), x) * _BAND_GAIN[k] * ws[k] / tot
    if shape == "bell":
        env = np.sin(np.pi * u) ** 1.5
    elif shape == "rise":
        env = u ** 2.0 * np.minimum(1.0, (1.0 - u) * n / (0.012 * SR))
    elif shape == "fall":
        env = (1.0 - u) ** 2.0 * np.minimum(1.0, u * n / (0.012 * SR))
    else:  # swell
        env = np.sin(np.pi * u) ** 0.8
    sig = acc * env * gain
    pan = pan0 + (pan1 - pan0) * u
    add(out, sig, t0, 1.0, pan)
    if wet:
        add(send, sig, t0, wet, pan)


# --------------------------------------------------------------- harmony ----
# t0, t1, bass root (MIDI), pad voicing, arp voicing, style
CHORDS = [
    (0.0, 3.0, 41, [53, 57, 60, 64], [65, 69, 72, 76], "full"),       # Fmaj7
    (3.0, 6.0, 45, [57, 60, 64, 67], [69, 72, 76, 79], "full"),       # Am7
    (6.0, 8.0, 38, [50, 53, 57, 60, 64], [62, 65, 69, 72, 76], "full"),  # Dm9
    (8.0, 10.0, 46, [58, 62, 65, 69], [65, 70, 74, 77], "full"),      # Bbmaj7
    (10.0, 11.5, 43, [55, 58, 62, 65], [67, 70, 74, 77], "hold"),     # Gm7
    (11.5, 13.0, 36, [60, 65, 67, 70], [72, 77, 79, 82], "late"),     # C7sus
    (13.0, 14.5, 41, [53, 57, 60, 64], [65, 69, 72, 76], "full"),     # Fmaj7
    (14.5, 15.5, 46, [58, 62, 65, 69], [65, 70, 74, 77], "full"),     # Bbmaj7
    (15.5, 17.0, 48, [60, 64, 67, 72], [72, 76, 79, 84], "full"),     # C
    (17.0, 18.5, 41, [53, 57, 60, 64, 67], [65, 69, 72, 76, 79], "full"),  # Fadd9
    (18.5, 21.5, 41, [53, 57, 60, 64, 67, 72], [69, 72, 76, 79, 81, 84], "end"),  # Fmaj9
]


def _pad(out, send, t0, t1, notes, style):
    att = 0.22 if t0 == 0.0 else 0.30
    rel = 1.2 if style == "end" else 0.7
    dur = (t1 - t0) + rel
    n = int(round(dur * SR))
    t_ = np.arange(n) / SR
    env = np.ones(n)
    na, nr = int(att * SR), int(rel * SR)
    env[:na] = 0.5 - 0.5 * np.cos(np.linspace(0, np.pi, na))
    env[-nr:] = 0.5 + 0.5 * np.cos(np.linspace(0, np.pi, nr))
    amp = 0.088 / math.sqrt(len(notes))
    i = int(round(t0 * SR))
    m_ = min(n, N - i)
    for m in notes:
        f = hz(m)
        k_max = max(1, int(min(7, 5200.0 / f)))
        s_l = np.zeros(n)
        s_r = np.zeros(n)
        for cents, dst in ((4.5, s_l), (-4.5, s_r)):
            ph = 2 * np.pi * (f * 2.0 ** (cents / 1200.0)) * t_
            for k in range(1, k_max + 1):
                dst += np.sin(k * ph + 0.9 * k * (m % 7)) / k ** 1.9
        cen = np.sin(2 * np.pi * f * t_) + 0.35 * np.sin(2 * np.pi * 2 * f * t_ + 0.5)
        s_l = (s_l + 0.8 * cen) * env * amp
        s_r = (s_r + 0.8 * cen) * env * amp
        out[i:i + m_, 0] += s_l[:m_]
        out[i:i + m_, 1] += s_r[:m_]
        send[i:i + m_, 0] += 0.45 * s_l[:m_]
        send[i:i + m_, 1] += 0.45 * s_r[:m_]


def _bass_note(out, t, midi, dur=0.30, gain=0.36, tau=0.15, att=0.005):
    t_ = tt(dur)
    f = hz(midi)
    s = np.sin(2 * np.pi * f * t_) + 0.28 * np.sin(2 * np.pi * 2 * f * t_ + 0.2) + 0.1 * np.sin(2 * np.pi * 3 * f * t_ + 0.6)
    s *= (1.0 - np.exp(-t_ / att)) * np.exp(-t_ / tau) * _tail(t_, dur, 0.025) * gain
    add(out, s, t, 1.0, 0.0)


def _bass(out, send):
    offs = [0, 0, 7, 0, 0, 7, 12, 7]
    vels = [1.0, 0.34, 0.62, 0.86, 0.34, 0.62, 0.9, 0.52]
    for t0, t1, root, pad, arp, style in CHORDS:
        if style == "end":
            _bass_note(out, t0, root, dur=1.4, gain=0.3, tau=0.7, att=0.03)
            continue
        if style == "hold":
            _bass_note(out, t0, root, dur=0.95, gain=0.26, tau=0.5, att=0.02)
            continue
        t = t0 + (0.5 if style == "late" else 0.0)
        while t < t1 - 1e-6:
            g = int(round(t / 0.25))
            _bass_note(out, t, root + offs[g % 8], dur=0.27, gain=0.36 * vels[g % 8])
            t += 0.25


def _pluck(out, send, t, midi, gain=0.19, pan=0.0, tau=0.14, wet=0.3):
    dur = min(0.5, tau * 4.5)
    t_ = tt(dur)
    f = hz(midi)
    s = (np.sin(2 * np.pi * f * t_) * np.exp(-t_ / tau)
         + 0.42 * np.sin(2 * np.pi * 2 * f * t_ + 0.3) * np.exp(-t_ / (tau * 0.45))
         + 0.2 * np.sin(2 * np.pi * 3 * f * t_ + 0.8) * np.exp(-t_ / (tau * 0.3)))
    s *= (1.0 - np.exp(-t_ / 0.002)) * _tail(t_, dur, 0.03) * gain
    add(out, s, t, 1.0, pan)
    add(send, s, t, wet, pan)


def _arp(out, send):
    idx16 = [0, 1, 2, 3, 1, 2, 3, 2, 0, 1, 2, 3, 2, 3, 1, 2]
    vel16 = [1.0, 0.0, 0.62, 0.5, 0.0, 0.7, 0.5, 0.62, 1.0, 0.0, 0.62, 0.5, 0.7, 0.5, 0.8, 0.55]
    idx8 = [0, 2, 1, 2, 0, 2, 3, 1]
    vel8 = [0.95, 0.62, 0.8, 0.6, 0.95, 0.62, 0.85, 0.6]
    for t0, t1, root, pad, arp, style in CHORDS:
        if style == "end":
            continue
        if style == "hold":
            for k, (dt, ix, v) in enumerate([(0.0, 0, 0.7), (0.5, 2, 0.55), (1.0, 1, 0.62)]):
                _pluck(out, send, t0 + dt, arp[ix], gain=0.15 * v, pan=0.25 * (-1) ** k, tau=0.2)
            continue
        lo = t0 + (0.5 if style == "late" else 0.0)
        step, idx, vel = (0.25, idx8, vel8) if t0 < 3.0 else (0.125, idx16, vel16)
        t = lo
        while t < t1 - 1e-6:
            g = int(round(t / step))
            v = vel[g % len(vel)]
            if v > 0:
                note = arp[idx[g % len(idx)]]
                if v >= 0.95 and g % 2 == 0:
                    note += 12
                _pluck(out, send, t, note, gain=0.19 * v, pan=0.26 * (-1) ** g)
            t += step


KICKS = (
    [(0.5 * k, 1.0 if k % 2 == 0 else 0.86) for k in range(20)] +        # 0.0 .. 9.5
    [(10.0, 0.9), (11.0, 0.85), (11.5, 1.25), (12.0, 0.95), (12.5, 0.9)] +
    [(13.0 + 0.5 * k, 1.0 if k % 2 == 0 else 0.88) for k in range(5)] +  # 13.0 .. 15.0
    [(15.5 + 0.5 * k, 1.0 if k % 2 == 0 else 0.9) for k in range(6)] +   # 15.5 .. 18.0
    [(18.5, 0.72)]
)
CLAPS = [
    (0.5, 0.8), (1.5, 0.82), (2.5, 0.82),
    (3.5, 0.88), (4.5, 0.88), (5.5, 0.9),
    (6.5, 0.86), (7.5, 0.86), (8.5, 0.9), (9.5, 0.9),
    (12.5, 0.85), (13.5, 0.9), (14.5, 0.9), (16.5, 0.93), (17.5, 0.95),
]


def _drums(out, send):
    for t, g in KICKS:
        _kick(out, t, gain=g)
    for t, g in CLAPS:
        _clap(out, send, t, gain=g)
    # offbeat 8th hats; thinner through the review beat (10.0 - 11.5 s)
    k = 0
    t = 0.25
    while t < 18.4:
        g = 0.13 * (0.35 if 10.0 <= t < 11.5 else 1.0)
        _hat(out, t, gain=g * (1.0 if k % 2 == 0 else 0.85), tau=0.028, pan=0.22 * (-1) ** k, seed=11)
        t += 0.5
        k += 1
    # 16th ghost hats for drive (out during the review tension and after the end card lands)
    k = 0
    t = 0.125
    while t < 18.0:
        if t < 10.0 or t >= 13.0:
            _hat(out, t, gain=0.062, tau=0.016, pan=-0.25 if k % 2 else 0.25, seed=12)
        t += 0.25
        k += 1
    # open-hat lifts before the chord/section changes
    for t in (2.75, 5.75, 9.75, 12.75, 14.75, 16.75, 17.75):
        _hat(out, t, gain=0.1, tau=0.075, pan=0.18, seed=13)
    # tom fill into the end-card landing (18.125 - 18.375)
    for t, f0, g in ((18.125, 195.0, 0.2), (18.25, 160.0, 0.25), (18.375, 128.0, 0.3)):
        _thump(out, t, gain=g, f0=f0, f1=f0 * 0.55, dur=0.24, tau=0.065)
    # air/crash accents
    _crash(out, send, 0.0, gain=0.1, decay=0.3, seed=51)
    _crash(out, send, 11.5, gain=0.2, decay=0.5, seed=52)
    _crash(out, send, 13.0, gain=0.14, decay=0.45, seed=53)
    _crash(out, send, 15.5, gain=0.13, decay=0.45, seed=54)
    _crash(out, send, 17.0, gain=0.15, decay=0.55, seed=55)
    _crash(out, send, 18.5, gain=0.14, decay=0.95, seed=56)


# ----------------------------------------------------------------- foley ----
def _foley(out, send):
    B = lambda t, m, g=0.09, pan=0.0, decay=0.4, dur=1.5: _bell(out, send, t, m, gain=g, pan=pan, decay=decay, dur=dur)
    T = lambda t, m, g=0.07, pan=0.0, decay=0.03, dur=0.14: _tick(out, send, t, m, gain=g, pan=pan, decay=decay, dur=dur)

    # ---- S1 剧本 -> 结构化分镜 (0.0 - 3.0 s)
    T(sec(4), 79, 0.035, 0.05, 0.02, 0.1)
    T(sec(9), 81, 0.04, 0.05, 0.02, 0.1)
    _whoosh(out, send, sec(14), sec(12), 1.2, 3.2, 0.11, -0.65, 0.15, "bell", seed=101)          # scan beam
    for fr, m in ((22, 77), (23, 79), (24, 81), (26, 84), (30, 86), (34, 89), (35, 91)):        # field rows land
        T(sec(fr), m, 0.05, 0.08, 0.022, 0.11)
    B(sec(52), 84, 0.085, 0.1, 0.35, 1.2)                                                       # 7 fields saved
    B(sec(52) + 0.055, 89, 0.07, -0.05, 0.35, 1.2)
    _whoosh(out, send, sec(76), 0.40, 0.8, 3.0, 0.1, 0.45, 0.0, "rise", seed=102)               # card -> frame

    # ---- S2 资产绑定 (3.0 - 6.0 s)
    _whoosh(out, send, 3.0, 0.34, 2.6, 1.2, 0.07, 0.1, -0.1, "fall", seed=103)
    T(sec(94), 72, 0.035, -0.35, 0.02, 0.1)
    T(sec(96), 76, 0.035, 0.35, 0.02, 0.1)
    for fr, m, pan, p0 in ((104, 69, 0.33, 0.1), (118, 72, -0.33, -0.1), (132, 76, -0.3, -0.1), (146, 79, 0.33, 0.1)):
        _pop(out, send, sec(fr), m, gain=0.2, pan=pan)                                          # asset docks (A C E G)
        _zip(out, send, sec(fr + 9), gain=0.055, pan0=p0, pan1=0.0)                             # connector reaches frame
    _bell(out, send, sec(155), 81, gain=0.085, pan=-0.1, decay=0.35, dur=1.2)                   # 4/4 bound
    _bell(out, send, sec(155) + 0.06, 88, gain=0.07, pan=0.1, decay=0.35, dur=1.2)
    # 小剧灵 run along the rail: 8 soft pats panned left -> right + air trail
    for k in range(8):
        _pat(out, 5.0 + 0.125 * k, pan=-0.85 + 0.243 * k, gain=0.072, seed=43 + k)
    _whoosh(out, send, 5.0, 1.0, 1.2, 2.4, 0.06, -0.8, 0.8, "swell", seed=104)
    _whoosh(out, send, sec(170), 0.34, 2.0, 3.0, 0.045, -0.4, -0.12, "rise", seed=105)          # rail marker zip

    # ---- S3 关键帧 / 视频 / 配音 (6.0 - 10.0 s)
    _whoosh(out, send, 5.98, 0.36, 2.6, 1.3, 0.075, 0.1, 0.0, "fall", seed=106)
    _whoosh(out, send, sec(182), 0.36, 1.3, 2.2, 0.05, -0.3, -0.55, "bell", seed=107)           # task panel in
    _whoosh(out, send, sec(186), 0.36, 1.3, 2.2, 0.05, 0.3, 0.55, "bell", seed=108)             # gateway panel in
    # decode chatter + reveal sweep
    for k, m in enumerate((84, 88, 86, 91, 89, 93)):
        T(6.10 + 0.07 * k, m, 0.038, -0.25, 0.018, 0.09)
    _whoosh(out, send, sec(182), 0.62, 1.0, 3.2, 0.07, -0.1, 0.0, "rise", seed=109)
    T(sec(202), 89, 0.07, 0.0, 0.03, 0.14)
    # 关键帧 done + gateway request (f204)
    B(6.8, 84, 0.08, 0.05, 0.32, 1.1)
    B(6.8 + 0.05, 89, 0.06, -0.05, 0.32, 1.1)
    T(sec(206), 81, 0.035, -0.35, 0.02, 0.1)                                                    # 视频 queued -> running
    # provider-a timeout (f214) -> fallback (f220) -> provider-b OK (f230)
    _buzz(out, send, sec(214), 57, gain=0.075, pan=0.4)
    _buzz(out, send, sec(214) + 0.075, 55, gain=0.075, pan=0.4)
    _thump(out, sec(214), gain=0.1, f0=120.0, f1=60.0, dur=0.18, tau=0.05)
    _boing(out, send, sec(220), 300.0, 640.0, dur=0.16, gain=0.06, pan=0.4)
    _whoosh(out, send, sec(220), 0.2, 1.4, 2.8, 0.045, 0.35, 0.4, "rise", seed=110)
    for k, m in enumerate((84, 88, 91)):
        B(sec(230) + 0.045 * k, m, 0.085, 0.15 + 0.08 * k, 0.38, 1.3)                           # 200 OK (also 视频 done)
    T(sec(232), 78, 0.035, -0.35, 0.02, 0.1)                                                    # 配音 running
    for k, m in enumerate((69, 72, 69, 74, 72, 67)):                                            # synthesized voice blips
        _blip(out, send, 7.78 + 0.105 * k, m, gain=0.065, pan=0.1)
    B(sec(256), 81, 0.06, -0.35, 0.3, 1.1)                                                      # 配音 done
    T(sec(258), 79, 0.035, -0.35, 0.02, 0.1)                                                    # 字幕 running
    B(sec(272), 84, 0.07, -0.2, 0.32, 1.1)                                                      # 字幕 done
    B(sec(272) + 0.05, 89, 0.055, -0.05, 0.32, 1.1)
    _whoosh(out, send, sec(284), 0.4, 1.6, 2.8, 0.05, 0.0, 0.12, "rise", seed=111)              # rail

    # ---- S4 审片 (10.0 - 13.0 s)
    _whoosh(out, send, 9.98, 0.4, 2.6, 1.2, 0.085, 0.1, 0.25, "fall", seed=112)
    _whoosh(out, send, sec(300), 0.36, 1.3, 2.2, 0.05, 0.45, 0.3, "bell", seed=113)             # review panel in
    _whoosh(out, send, sec(300), 0.36, 2.2, 1.4, 0.045, 0.35, -0.3, "bell", seed=114)           # frame slides left
    for fr, m in ((314, 81), (320, 84), (326, 86), (332, 88), (338, 91)):                       # five rule checks
        T(sec(fr), m, 0.075, 0.1, 0.035, 0.16)
    _whoosh(out, send, sec(330), 0.46, 1.4, 2.3, 0.05, 0.55, 0.42, "rise", seed=115)            # cursor glides to 通过
    # human press at 11.5 s: sub + heavy kick + stamp slap + crash (chord lands on C)
    _sub(out, sec(345), 36, gain=0.42)
    _thump(out, sec(345), gain=0.3, f0=150.0, f1=70.0, dur=0.22, tau=0.05)
    _zip(out, send, sec(345), gain=0.11, pan0=0.25, pan1=0.2)
    _crash(out, send, sec(345), gain=0.09, decay=0.5, seed=57)
    T(sec(348), 84, 0.08, 0.25, 0.04, 0.2)
    _whoosh(out, send, sec(360), 0.66, 1.3, 2.5, 0.08, -0.55, 0.0, "bell", seed=116)            # frame glides back
    _whoosh(out, send, sec(370), 0.45, 1.6, 2.7, 0.048, -0.1, 0.1, "rise", seed=117)            # rail

    # ---- S5 FFmpeg 合成导出 (13.0 - 15.5 s)
    _whoosh(out, send, sec(390), 0.38, 1.6, 2.3, 0.055, -0.3, -0.55, "bell", seed=118)          # render panel in
    for fr, m in ((398, 74), (408, 76), (420, 79), (430, 81), (440, 84)):                       # 5 render stages start
        T(sec(fr), m, 0.065, -0.45, 0.035, 0.16)
    _whoosh(out, send, sec(410), 0.4, 1.6, 2.4, 0.055, 0.35, 0.55, "bell", seed=119)            # deliverable panel in
    for k, m in enumerate((86, 88, 91, 93, 96)):                                                # metadata chips
        T(sec(424 + 6 * k), m, 0.032, 0.45, 0.022, 0.1)
    _whoosh(out, send, 14.0, 0.96, 1.2, 3.2, 0.07, -0.2, 0.0, "rise", seed=120)                 # render progress riser
    for k, m in enumerate((77, 81, 84, 89)):                                                    # 渲染完成 (f450 = 15.0 s)
        B(15.0 + 0.055 * k, m, 0.09, -0.15 + 0.12 * k, 0.4, 1.4)
    _whoosh(out, send, 15.0, 0.38, 2.6, 1.1, 0.06, 0.0, 0.1, "fall", seed=121)                  # S5 exit
    _whoosh(out, send, sec(436), 0.42, 1.8, 2.8, 0.045, 0.1, 0.05, "rise", seed=122)            # rail

    # ---- S6 一套内核 · 三种工作台皮肤 (15.5 - 18.5 s)
    _whoosh(out, send, 15.5, 0.5, 0.8, 3.4, 0.115, 0.0, 0.0, "rise", seed=123)                  # kernel slab rises
    _sub(out, 16.0, 41, gain=0.26, drop=0.3, dur=0.5, tau=0.18)
    _crash(out, send, 16.0, gain=0.05, decay=0.4, seed=58)
    T(sec(465), 72, 0.055, 0.0, 0.03, 0.14)                                                     # 一套
    T(sec(471), 76, 0.055, 0.0, 0.03, 0.14)                                                     # 生产内核
    for k, m in enumerate((81, 84, 79, 86, 81, 88, 84, 86, 89)):                                # kernel chips
        T(sec(476) + (k * 1.4) / FPS, m, 0.03, 0.18, 0.022, 0.1)
    _pop(out, send, sec(487), 84, gain=0.085, pan=0.55)                                         # SH07 tile pops
    _whoosh(out, send, sec(491), 0.2, 2.0, 1.2, 0.055, 0.0, 0.0, "fall", seed=124)              # first headline exits
    for k, m in enumerate((77, 81, 84)):                                                        # 三种 工作台皮肤
        B(sec(497) + 0.045 * k, m, 0.085, -0.1 + 0.1 * k, 0.32, 1.2)
    # slab splits into three skins (staggered 2 frames) with a shared riser into 17.0 s
    for i, (p0, p1) in enumerate(((0.0, -0.6), (0.0, 0.0), (0.0, 0.6))):
        _whoosh(out, send, sec(494 + 2 * i), 0.46, 1.2, 2.8, 0.07, p0, p1, "rise", seed=125 + i)
    _whoosh(out, send, 16.5, 0.5, 1.0, 3.5, 0.085, 0.0, 0.0, "rise", seed=128)
    for k, m in enumerate((77, 81, 84, 89)):                                                    # 3 skins land on F (17.0 s)
        B(17.0 + 0.055 * k, m, 0.09, -0.45 + 0.3 * k, 0.42, 1.4)
    for i, m in enumerate((88, 91, 96)):                                                        # skin content chimes
        T(sec(505 + 2 * i), m, 0.045, -0.45 + 0.45 * i, 0.03, 0.14)
    _whoosh(out, send, sec(514), 0.42, 1.6, 2.6, 0.055, 0.0, 0.0, "bell", seed=129)             # shared base strip
    _pop(out, send, sec(518), 81, gain=0.15, pan=0.58)                                          # 小剧灵 pops up
    _pop(out, send, sec(520), 84, gain=0.11, pan=0.6)
    for k, (dt, m) in enumerate(((0.05, 93), (0.14, 96), (0.24, 91), (0.35, 98))):              # confetti sparkle
        B(sec(518) + dt, m, 0.028, 0.5 + 0.12 * (k % 2), 0.25, 0.9)
    _boing(out, send, sec(545), 340.0, 800.0, dur=0.17, gain=0.065, pan=0.62)                   # 小剧灵 jumps
    _whoosh(out, send, sec(545), 0.3, 1.8, 3.0, 0.045, 0.55, 0.65, "rise", seed=130)
    _whoosh(out, send, sec(548), 0.25, 2.4, 1.3, 0.065, 0.1, 0.0, "fall", seed=131)             # skins exit

    # ---- S7 定版 (18.5 - 21.5 s)
    _sub(out, 18.5, 41, gain=0.34)
    B(18.5, 77, 0.07, 0.0, 0.6, 1.8)
    _thump(out, sec(561), gain=0.2, f0=105.0, f1=58.0, dur=0.22, tau=0.07)                      # 小剧灵 lands (18.7 s)
    T(sec(561), 96, 0.03, 0.0, 0.04, 0.2)
    T(sec(558), 89, 0.045, -0.15, 0.035, 0.18)                                                  # AI 短剧
    T(sec(563), 93, 0.045, 0.15, 0.035, 0.18)                                                   # 生产系统
    T(sec(566), 84, 0.03, 0.0, 0.03, 0.16)                                                      # English line
    _whoosh(out, send, sec(568), 0.6, 2.2, 3.6, 0.055, -0.35, 0.35, "bell", seed=132)           # underline sweep
    for k, (dt, m, pan) in enumerate(((0.07, 89, -0.3), (0.17, 93, 0.0), (0.27, 96, 0.3))):     # shimmer on the rule
        B(sec(568) + dt, m, 0.05, pan, 0.35, 1.3)
    T(sec(572), 81, 0.035, -0.35, 0.025, 0.12)                                                  # links arrive
    T(sec(577), 77, 0.03, 0.0, 0.025, 0.12)
    T(sec(578), 79, 0.035, 0.1, 0.025, 0.12)
    T(sec(581), 81, 0.03, 0.25, 0.025, 0.12)
    T(sec(583), 84, 0.035, 0.4, 0.025, 0.12)
    B(sec(600), 84, 0.045, 0.0, 0.5, 1.6)                                                       # card locks (20.0 s hold)
    B(sec(600) + 0.06, 89, 0.032, 0.08, 0.5, 1.6)


# -------------------------------------------------------------- reverb -------
def _reverb(send, tau=0.32, dur=1.5, seed=99):
    n = int(dur * SR)
    t_ = np.arange(n) / SR
    r = _rng(seed)
    ir = np.stack([r.standard_normal(n), r.standard_normal(n)], axis=1) * np.exp(-t_ / tau)[:, None]
    ir = signal.sosfilt(_sos("bandpass", (320, 7500)), ir, axis=0)
    ir *= _tail(t_, dur, 0.05)[:, None]
    ir /= np.sqrt(np.sum(ir * ir, axis=0, keepdims=True))
    ir = np.vstack([np.zeros((int(0.012 * SR), 2)), ir])  # 12 ms pre-delay
    wet = np.stack([
        signal.fftconvolve(send[:, 0], ir[:, 0])[:N],
        signal.fftconvolve(send[:, 1], ir[:, 1])[:N],
    ], axis=1)
    return wet


def _mix():
    out = np.zeros((N, 2))
    send = np.zeros((N, 2))
    for t0, t1, root, pad, arp, style in CHORDS:
        _pad(out, send, t0, min(t1, 21.1), pad, style)
    _bass(out, send)
    _arp(out, send)
    _drums(out, send)
    fo = np.zeros((N, 2))
    fs = np.zeros((N, 2))
    _foley(fo, fs)
    out += 1.3 * fo
    send += 1.3 * fs
    return out + 0.9 * _reverb(send)


# ------------------------------------------------------------- mastering -----
def k_weight(x):
    y = signal.lfilter(_SHELF_B, _SHELF_A, x, axis=0)
    return signal.lfilter(_HP_B, _HP_A, y, axis=0)


def lufs_integrated(y):
    """ITU-R BS.1770-4 integrated loudness (400 ms blocks, 75 % overlap, -70 / -10 LU gating)."""
    z = k_weight(y)
    p = np.sum(z * z, axis=1)
    c = np.concatenate(([0.0], np.cumsum(p)))
    blk, hop = int(0.4 * SR), int(0.1 * SR)
    starts = np.arange(0, len(p) - blk + 1, hop)
    e = (c[starts + blk] - c[starts]) / blk
    l = -0.691 + 10.0 * np.log10(np.maximum(e, 1e-12))
    keep = l > -70.0
    if not keep.any():
        return -100.0
    rel = -0.691 + 10.0 * np.log10(e[keep].mean()) - 10.0
    keep &= l > rel
    return -0.691 + 10.0 * np.log10(e[keep].mean())


def true_peak_db(y, oversample=4):
    up = signal.resample_poly(y, oversample, 1, axis=0, window=("kaiser", 5.0))
    return 20.0 * math.log10(max(float(np.max(np.abs(up))), 1e-12))


def _solve_thr(peak, target):
    """Smallest tanh knee thr such that thr * tanh(peak / thr) == target."""
    lo, hi = target, peak
    for _ in range(48):
        mid = 0.5 * (lo + hi)
        if mid * math.tanh(peak / mid) < target:
            lo = mid
        else:
            hi = mid
    return 0.5 * (lo + hi)


def _master_levels(y, target=TARGET_LUFS, ceil_db=TP_CEIL_DB):
    """Scale to `target` LUFS, soft-limiting peaks until true peak <= ceil_db."""
    y = np.array(y, dtype=np.float64)
    for _ in range(12):
        y *= 10.0 ** ((target - lufs_integrated(y)) / 20.0)  # loudness is scale-linear: one step hits the target
        tp = true_peak_db(y)
        if tp <= ceil_db - 0.05:
            return y, lufs_integrated(y), tp
        pk = float(np.max(np.abs(y)))
        want = 10.0 ** ((ceil_db - 0.45) / 20.0)  # leave headroom for inter-sample overshoot
        if pk <= want:
            y *= 10.0 ** (-(tp - (ceil_db - 0.1)) / 20.0)  # inter-sample-only overshoot: trim and stop
            return y, lufs_integrated(y), true_peak_db(y)
        thr = _solve_thr(pk, want)
        y = thr * np.tanh(y / thr)
    tp = true_peak_db(y)
    if tp > ceil_db:
        y *= 10.0 ** (-(tp - (ceil_db - 0.1)) / 20.0)
    return y, lufs_integrated(y), true_peak_db(y)


def _master(y):
    y = signal.sosfilt(_sos("highpass", 26), y, axis=0)
    fi = int(0.008 * SR)
    y[:fi] *= (0.5 - 0.5 * np.cos(np.linspace(0.0, np.pi, fi)))[:, None]
    i0, i1 = int(20.55 * SR), int(21.36 * SR)
    y[i0:i1] *= (0.5 + 0.5 * np.cos(np.linspace(0.0, np.pi, i1 - i0)))[:, None]
    y[i1:] = 0.0
    return _master_levels(y)


def _write_wav(path, y):
    rng = _rng(2026)
    dither = (rng.random(y.shape) - rng.random(y.shape)) / 32768.0  # TPDF, 1 LSB
    pcm = np.clip(np.round((y + dither) * 32767.0), -32768, 32767).astype("<i2")
    Path(path).parent.mkdir(parents=True, exist_ok=True)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(SR)
        w.writeframes(pcm.tobytes())


def build(path):
    """Synthesize, master and write the 48 kHz stereo 16-bit WAV. Returns stats."""
    y, lufs, tp = _master(_mix())
    _write_wav(path, y)
    return {"samples": N, "seconds": N / SR, "lufs": lufs, "true_peak_db": tp}


# ------------------------------------------------------------ self-check -----
def check():
    # 1) Meter: measured LUFS of a stereo 1 kHz sine matches the analytic K-weighted value.
    t_ = np.arange(int(3 * SR)) / SR
    x = 0.5 * np.sin(2 * np.pi * 1000.0 * t_)
    st = np.stack([x, x], axis=1)
    w = 2 * np.pi * 1000.0 / SR
    _, h1 = signal.freqz(_SHELF_B, _SHELF_A, worN=[w])
    _, h2 = signal.freqz(_HP_B, _HP_A, worN=[w])
    g = abs(h1[0] * h2[0]) ** 2
    expect = -0.691 + 10.0 * math.log10(2.0 * (0.5 ** 2 / 2.0) * g)
    got = lufs_integrated(st)
    assert abs(got - expect) < 0.05, (got, expect)
    # 2) Relative gate: a -20 LU tail is excluded (ungated it would pull the reading down ~3 dB).
    quiet = 0.05 * np.sin(2 * np.pi * 440.0 * t_)
    gated = lufs_integrated(np.vstack([st, np.stack([quiet, quiet], axis=1)]))
    assert 0.0 < got - gated < 0.4, (got, gated)
    # 3) True peak sees inter-sample peaks: fs/4 sine at 45 deg has sample peak 0.707 A, true peak A.
    n = np.arange(int(0.5 * SR))
    tp_sig = 0.8 * np.cos(2 * np.pi * 0.25 * n + np.pi / 4)
    ramp = np.sin(0.5 * np.pi * np.clip(np.minimum(n, len(n) - 1 - n) / 200.0, 0.0, 1.0)) ** 2  # zero ends: no edge ringing
    tp_sig *= ramp
    assert abs(np.max(np.abs(tp_sig)) - 0.8 / 2 ** 0.5) < 1e-3
    tpd = true_peak_db(tp_sig[:, None])
    assert abs(tpd - 20.0 * math.log10(0.8)) < 0.15, tpd
    # 4) Full build: format, loudness window, true peak, fades, stereo, energy in every shot.
    with tempfile.TemporaryDirectory() as d:
        p = Path(d) / "a.wav"
        stats = build(p)
        with wave.open(str(p), "rb") as w:
            assert (w.getnchannels(), w.getsampwidth(), w.getframerate(), w.getnframes()) == (2, 2, SR, N)
            pcm = np.frombuffer(w.readframes(N), dtype="<i2").reshape(-1, 2).astype(np.float64) / 32768.0
        assert abs(stats["lufs"] - TARGET_LUFS) <= 0.25, stats
        assert stats["true_peak_db"] <= TP_CEIL_DB, stats
        assert np.max(np.abs(pcm[:24])) < 0.02 and np.max(np.abs(pcm[0])) < 2e-3, np.max(np.abs(pcm[:24]))
        assert np.max(np.abs(pcm[-48:])) <= 1.0 / 32768.0 + 1e-9, np.max(np.abs(pcm[-48:]))  # silence + TPDF dither
        assert np.max(np.abs(pcm)) > 0.2, np.max(np.abs(pcm))
        corr = float(np.corrcoef(pcm[:, 0], pcm[:, 1])[0, 1])
        assert 0.2 < corr < 0.99, corr
        for a, b in SHOTS:
            seg = pcm[int(round(a / FPS * SR)):int(round(b / FPS * SR))]
            assert np.sqrt(np.mean(seg * seg)) > 0.015, (a, b)
    print("audio self-check ok")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Synthesize the launch-film score (original sound design).")
    ap.add_argument("--out", help="write the mastered WAV here")
    ap.add_argument("--check", action="store_true", help="run meter self-checks and a full build check")
    a = ap.parse_args(argv)
    if a.check:
        check()
    if a.out:
        st = build(a.out)
        print(f"wrote {a.out}: {st['seconds']:.2f}s, {st['lufs']:.2f} LUFS, true peak {st['true_peak_db']:.2f} dBTP")
    if not a.out and not a.check:
        ap.print_help()


if __name__ == "__main__":
    main()
