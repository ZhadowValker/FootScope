"""Finding heel strikes and toe offs from the 3D movement.

Method: Zeni et al. 2008 (Gait & Posture 27:710-714).  Along the walking
direction, the heel is furthest in front of the pelvis at heel strike and
the toe is furthest behind the pelvis at toe off.  Works for walking over
ground and on a treadmill.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np
from scipy.signal import find_peaks

from .skeleton import IDX

UP = np.array([0.0, 0.0, 1.0])


@dataclass
class Pass:
    """One straight walk in one direction (people often walk there and back)."""
    start: int
    end: int                 # exclusive
    forward: np.ndarray      # unit vector on the floor, walking direction
    treadmill: bool = False

    @property
    def left(self) -> np.ndarray:
        return np.cross(UP, self.forward)


@dataclass
class Events:
    hs: dict = field(default_factory=lambda: {"l": [], "r": []})   # heel strike frame indexes
    to: dict = field(default_factory=lambda: {"l": [], "r": []})   # toe off frame indexes
    passes: list = field(default_factory=list)


def pelvis(X: np.ndarray) -> np.ndarray:
    return (X[:, IDX["l_hip"]] + X[:, IDX["r_hip"]]) / 2


def find_passes(X: np.ndarray, fps: float, min_speed: float = 0.25, min_len_s: float = 1.5) -> list[Pass]:
    """Split the recording into straight walks; a treadmill gives one pass with no travel."""
    P = pelvis(X)
    ok = np.isfinite(P).all(-1)
    if ok.sum() < fps:
        return []
    Pf = P.copy()
    for k in range(3):
        Pf[:, k] = np.interp(np.arange(len(P)), np.flatnonzero(ok), P[ok, k])
    # main direction of travel on the floor
    xy = Pf[ok, :2] - Pf[ok, :2].mean(0)
    travel = np.ptp(Pf[ok, 0]) + np.ptp(Pf[ok, 1])
    if travel < 0.6:
        # treadmill (or walking on the spot): use the direction the body faces
        hipline = X[:, IDX["l_hip"]] - X[:, IDX["r_hip"]]
        hl = np.nanmean(hipline[np.isfinite(hipline).all(-1)], 0)
        fwd = np.cross(hl, UP)
        fwd[2] = 0
        fwd /= np.linalg.norm(fwd) + 1e-12
        return [Pass(int(np.flatnonzero(ok)[0]), int(np.flatnonzero(ok)[-1]) + 1, fwd, treadmill=True)]
    _, _, vt = np.linalg.svd(xy, full_matrices=False)
    axis = np.array([vt[0, 0], vt[0, 1], 0.0])
    s = Pf @ axis
    k = max(3, int(fps * 0.25))
    v = np.gradient(np.convolve(s, np.ones(k) / k, mode="same")) * fps
    sign = np.sign(v) * (np.abs(v) > min_speed)
    passes = []
    i = 0
    while i < len(sign):
        if sign[i] == 0 or not ok[i]:
            i += 1
            continue
        j = i
        while j < len(sign) and sign[j] == sign[i]:
            j += 1
        if (j - i) / fps >= min_len_s:
            passes.append(Pass(i, j, axis * sign[i]))
        i = j
    return passes


def detect(X: np.ndarray, fps: float, passes: list[Pass] | None = None) -> Events:
    ev = Events()
    passes = passes if passes is not None else find_passes(X, fps)
    ev.passes = passes
    P = pelvis(X)
    min_dist = int(fps * 0.45)             # a stride lasts at least ~0.9 s at normal walking
    for ps in passes:
        sl = slice(ps.start, ps.end)
        for side in ("l", "r"):
            heel = X[sl, IDX[f"{side}_heel"]]
            toe = X[sl, IDX[f"{side}_big_toe"]]
            hrel = (heel - P[sl]) @ ps.forward
            trel = (toe - P[sl]) @ ps.forward
            for sig, store in ((hrel, ev.hs[side]), (-trel, ev.to[side])):
                okk = np.isfinite(sig)
                if okk.sum() < fps:
                    continue
                s2 = np.interp(np.arange(len(sig)), np.flatnonzero(okk), sig[okk])
                prom = max(0.05, 0.25 * np.ptp(s2))
                pk, _ = find_peaks(s2, distance=min_dist, prominence=prom)
                # ignore peaks right at the edges of a pass (incomplete steps)
                pk = [p for p in pk if 2 <= p < len(s2) - 2 and okk[p]]
                store.extend(int(p + ps.start) for p in pk)
    for d in (ev.hs, ev.to):
        for side in d:
            d[side] = sorted(set(d[side]))
    _refine_with_foot_speed(X, fps, ev)
    return ev


def _speed(p: np.ndarray, fps: float) -> np.ndarray:
    v = np.gradient(p, axis=0) * fps
    return np.linalg.norm(v[:, :2], axis=-1)


def _refine_with_foot_speed(X: np.ndarray, fps: float, ev: Events, frac: float = 0.25) -> None:
    """Over ground, sharpen events with foot speed (Ghoussayni-style threshold).

    Toe off: first frame near the Zeni estimate where the toe's speed rises above
    ``frac`` of its swing peak.  Heel strike: first frame where the heel's speed falls
    below the same threshold.  Treadmill passes keep the Zeni events (the belt moves the foot).
    """
    win = int(round(0.15 * fps))
    for ps in ev.passes:
        if ps.treadmill:
            continue
        for side in ("l", "r"):
            toe_v = _speed(X[:, IDX[f"{side}_big_toe"]], fps)
            heel_v = _speed(X[:, IDX[f"{side}_heel"]], fps)
            for kind, sig, rising in (("to", toe_v, True), ("hs", heel_v, False)):
                store = getattr(ev, kind)[side]
                new = []
                for e in store:
                    if not (ps.start <= e < ps.end):
                        new.append(e)
                        continue
                    a, b = max(ps.start, e - win), min(ps.end - 1, e + win)
                    seg = sig[a:b + 1]
                    if not np.isfinite(seg).all() or len(seg) < 3:
                        new.append(e)
                        continue
                    peak = np.nanmax(sig[max(ps.start, e - 2 * win):min(ps.end, e + 2 * win)])
                    thr = frac * peak
                    if rising:
                        idx = np.flatnonzero(seg > thr)
                        cand = [a + i for i in idx if i > 0 and seg[i - 1] <= thr]
                    else:
                        idx = np.flatnonzero(seg < thr)
                        cand = [a + i for i in idx if i > 0 and seg[i - 1] >= thr]
                    new.append(min(cand, key=lambda c: abs(c - e)) if cand else e)
                getattr(ev, kind)[side] = sorted(set(new))
