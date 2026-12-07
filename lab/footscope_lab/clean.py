"""Cleaning the 3D movement: fill short gaps and remove jitter.

Standard in gait labs: a 4th-order Butterworth low-pass filter run forwards
and backwards (zero lag) with a cut-off around 6 Hz for walking.
"""

from __future__ import annotations

import numpy as np
from scipy.interpolate import PchipInterpolator
from scipy.signal import butter, filtfilt


def fill_gaps(x: np.ndarray, fps: float, max_gap_s: float = 0.25) -> np.ndarray:
    """Fill short runs of NaN in a 1-D signal with a smooth curve; leave long gaps empty."""
    x = x.astype(float).copy()
    ok = np.isfinite(x)
    if ok.sum() < 4:
        return x
    idx = np.arange(len(x))
    f = PchipInterpolator(idx[ok], x[ok], extrapolate=False)
    max_gap = int(round(max_gap_s * fps))
    i = 0
    while i < len(x):
        if not ok[i]:
            j = i
            while j < len(x) and not ok[j]:
                j += 1
            if i > 0 and j < len(x) and (j - i) <= max_gap:
                x[i:j] = f(idx[i:j])
            i = j
        else:
            i += 1
    return x


def lowpass(x: np.ndarray, fps: float, cutoff_hz: float = 6.0, order: int = 4) -> np.ndarray:
    """Zero-lag Butterworth filter on each continuous stretch of a 1-D signal."""
    x = x.astype(float).copy()
    if cutoff_hz <= 0 or cutoff_hz >= fps / 2:
        return x
    b, a = butter(order, cutoff_hz / (fps / 2))
    pad = 3 * max(len(a), len(b))
    ok = np.isfinite(x)
    i = 0
    while i < len(x):
        if ok[i]:
            j = i
            while j < len(x) and ok[j]:
                j += 1
            if j - i > pad:
                x[i:j] = filtfilt(b, a, x[i:j])
            i = j
        else:
            i += 1
    return x


def clean_points(X: np.ndarray, fps: float, cutoff_hz: float = 6.0, max_gap_s: float = 0.25) -> np.ndarray:
    """Apply gap filling then filtering to every coordinate of (T,J,3)."""
    out = np.empty_like(X, dtype=float)
    for j in range(X.shape[1]):
        for k in range(3):
            out[:, j, k] = lowpass(fill_gaps(X[:, j, k], fps, max_gap_s), fps, cutoff_hz)
    return out


def segment_lengths(X: np.ndarray, a: int, b: int) -> np.ndarray:
    return np.linalg.norm(X[:, a] - X[:, b], axis=-1)
