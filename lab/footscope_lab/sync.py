"""Lining the phone videos up in time (synchronisation).

1. Chirp (main method): the PC plays a short rising tone (a "chirp", 2-6 kHz,
   0.3 s) while all phones record.  We find it in each phone's sound track with
   a matched filter, accurate to well under one video frame.
2. Movement (back-up and cross-check): the same body movement seen by every
   camera; we slide the movement curves until they match best.
"""

from __future__ import annotations

import warnings

import numpy as np
from scipy.signal import chirp as _chirp
from scipy.signal import fftconvolve, hilbert

from .skeleton import IDX

RATE = 48000
CHIRP_F0, CHIRP_F1, CHIRP_DUR = 2000.0, 6000.0, 0.30


def chirp_wave(rate: int = RATE) -> np.ndarray:
    t = np.arange(int(CHIRP_DUR * rate)) / rate
    w = _chirp(t, CHIRP_F0, CHIRP_DUR, CHIRP_F1, method="linear")
    return (w * np.hanning(len(w))).astype(np.float32)


def find_chirp(audio: np.ndarray, rate: int = RATE, min_quality: float = 8.0) -> dict:
    """Locate the chirp start. Returns {'time': seconds from audio start or None, 'quality': ...}."""
    tpl = chirp_wave(rate)
    if audio is None or len(audio) < len(tpl) * 2:
        return {"time": None, "quality": 0.0}
    a = audio.astype(np.float64)
    a = a - a.mean()
    corr = fftconvolve(a, tpl[::-1], mode="valid")
    # normalise by local energy so a loud bang does not win
    energy = np.sqrt(np.maximum(fftconvolve(a * a, np.ones(len(tpl)), mode="valid"), 1e-12))
    ncorr = corr / (energy * np.linalg.norm(tpl))
    env = np.abs(hilbert(ncorr))
    i = int(np.argmax(env))
    guard = int(0.05 * rate)
    side = np.concatenate([env[:max(0, i - guard)], env[i + guard:]])
    if len(side) < 10:
        return {"time": None, "quality": 0.0}
    quality = float((env[i] - side.mean()) / (side.std() + 1e-12))
    # fine timing: the raw correlation peak near the envelope peak
    lo, hi = max(0, i - 200), min(len(ncorr), i + 200)
    j = lo + int(np.argmax(ncorr[lo:hi]))
    if 0 < j < len(ncorr) - 1:
        y0, y1, y2 = ncorr[j - 1], ncorr[j], ncorr[j + 1]
        den = y0 - 2 * y1 + y2
        frac = 0.5 * (y0 - y2) / den if den != 0 else 0.0
    else:
        frac = 0.0
    t = (j + frac) / rate
    return {"time": float(t) if quality >= min_quality else None, "quality": quality, "peak": float(env[i])}


def motion_signal(kp: np.ndarray, t: np.ndarray, rate: float = 100.0) -> tuple[np.ndarray, np.ndarray]:
    """How fast the legs move in one camera's picture, on an even time grid."""
    pts = [IDX[n] for n in ("l_ankle", "r_ankle", "l_knee", "r_knee", "l_heel", "r_heel", "l_wrist", "r_wrist")]
    xy = kp[:, pts, :2].astype(float)
    conf = kp[:, pts, 2]
    xy[conf < 0.3] = np.nan
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        hip = np.nanmean(kp[:, [IDX["l_hip"], IDX["r_hip"]], :2], axis=1)
        sh = np.nanmean(kp[:, [IDX["l_shoulder"], IDX["r_shoulder"]], :2], axis=1)
    scale = np.nanmedian(np.linalg.norm(sh - hip, axis=-1))
    if not np.isfinite(scale) or scale <= 0:
        scale = 1.0
    grid = np.arange(t[0], t[-1], 1.0 / rate)
    out = np.zeros(len(grid))
    for k in range(len(pts)):
        for d in range(2):
            s = xy[:, k, d]
            ok = np.isfinite(s)
            if ok.sum() < 5:
                continue
            si = np.interp(grid, t[ok], s[ok])
            v = np.abs(np.gradient(si)) * rate / scale
            out += np.nan_to_num(v)
    if out.std() > 0:
        out = (out - out.mean()) / out.std()
    return grid, out


def motion_offset(sig_a: tuple[np.ndarray, np.ndarray], sig_b: tuple[np.ndarray, np.ndarray],
                  max_lag_s: float = 3.0, rate: float = 100.0) -> dict:
    """Time shift d (seconds) so that camera B time t_b corresponds to camera A time t_b - d.

    In other words: event seen at time ta in A appears at ta + d in B.
    """
    ga, a = sig_a
    gb, b = sig_b
    if min(len(a), len(b)) < rate * 0.5:
        return {"offset": None, "quality": 0.0}
    # never slide by more than 40 % of the shorter clip, so enough of both videos overlaps
    max_lag_s = min(max_lag_s, 0.4 * min(len(a), len(b)) / rate)
    n = int(max_lag_s * rate)
    full = np.correlate(b, a, mode="full")           # lag k: b[i+k] ~ a[i]
    lags = np.arange(-len(a) + 1, len(b))
    keep = np.abs(lags + int(round((gb[0] - ga[0]) * rate))) <= n
    if not keep.any():
        return {"offset": None, "quality": 0.0}
    overlap = np.array([max(1, min(len(a), len(b) - k) - max(0, -k)) for k in lags])
    score = full / overlap
    score[~keep] = -np.inf
    i = int(np.argmax(score))
    frac = 0.0
    if 0 < i < len(score) - 1 and np.isfinite(score[i - 1]) and np.isfinite(score[i + 1]):
        y0, y1, y2 = score[i - 1], score[i], score[i + 1]
        den = y0 - 2 * y1 + y2
        frac = 0.5 * (y0 - y2) / den if den != 0 else 0.0
    lag = lags[i] + frac
    d = lag / rate + (gb[0] - ga[0])
    sk = score[keep]
    quality = float((score[i] - np.mean(sk)) / (np.std(sk) + 1e-12))
    return {"offset": float(d), "quality": quality}
