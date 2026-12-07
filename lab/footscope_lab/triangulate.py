"""From 2D points in several cameras to 3D points (triangulation).

Each camera sees a body point along a line of sight; the 3D point is where
these lines (nearly) meet.  We use the standard confidence-weighted DLT
(direct linear transform) and then check the result by projecting it back
into every camera (the "reprojection error", in pixels).
"""

from __future__ import annotations

import warnings
from itertools import product

import numpy as np

from .calibration import Camera
from .skeleton import LR_PAIRS, swap_lr_index

MIN_CONF = 0.3


def resample(kp: np.ndarray, t: np.ndarray, grid: np.ndarray) -> np.ndarray:
    """Move one camera's 2D points (T,J,3) from its own frame times onto a shared time grid."""
    out = np.full((len(grid),) + kp.shape[1:], np.nan, dtype=np.float64)
    out[..., 2] = 0.0
    if len(t) < 2:
        return out
    idx = np.searchsorted(t, grid)
    ok = (idx > 0) & (idx < len(t))
    i1 = np.clip(idx, 1, len(t) - 1)
    i0 = i1 - 1
    w = ((grid - t[i0]) / np.maximum(t[i1] - t[i0], 1e-9))[:, None]
    a, b = kp[i0].astype(float), kp[i1].astype(float)
    xy = a[..., :2] * (1 - w[..., None]) + b[..., :2] * w[..., None]
    conf = np.minimum(a[..., 2], b[..., 2])
    conf = np.where(np.isfinite(xy).all(-1), conf, 0.0)
    out[ok, :, :2] = xy[ok]
    out[ok, :, 2] = conf[ok]
    # exact matches at the very end of the clip
    end = np.isclose(grid, t[-1])
    out[end] = kp[-1]
    return out


def _dlt(P: np.ndarray, uv: np.ndarray, w: np.ndarray) -> np.ndarray:
    """Batched weighted DLT. P (V,3,4), uv (...,V,2), w (...,V) -> X (...,3)."""
    rows1 = uv[..., 0:1] * P[:, 2, :] - P[:, 0, :]        # (...,V,4)
    rows2 = uv[..., 1:2] * P[:, 2, :] - P[:, 1, :]
    A = np.concatenate([rows1 * w[..., None], rows2 * w[..., None]], axis=-2)   # (...,2V,4)
    A = np.nan_to_num(A)
    _, _, vt = np.linalg.svd(A)
    Xh = vt[..., -1, :]
    with np.errstate(divide="ignore", invalid="ignore"):
        X = Xh[..., :3] / Xh[..., 3:4]
    return X


def _reproj(P: np.ndarray, X: np.ndarray, uv: np.ndarray) -> np.ndarray:
    """Pixel distance between projected X (...,3) and observed uv (...,V,2) -> (...,V)."""
    Xh = np.concatenate([X, np.ones(X.shape[:-1] + (1,))], -1)
    p = np.einsum("vij,...j->...vi", P, Xh)
    with np.errstate(divide="ignore", invalid="ignore"):
        q = p[..., :2] / p[..., 2:3]
    return np.linalg.norm(q - uv, axis=-1)


def triangulate(cams: list[Camera], kps: list[np.ndarray], fix_swaps: bool = True,
                max_err_px: float = 25.0) -> dict:
    """Triangulate time-aligned 2D points.

    cams: V cameras.  kps: V arrays (T,J,3) on the same time grid, distorted pixels.
    Returns dict with X (T,J,3) metres, err (T,J) mean reprojection px, views (T,J) count,
    swapped (V,T) left/right corrections applied per camera.
    """
    V = len(cams)
    T, J = kps[0].shape[:2]
    P = np.stack([c.P for c in cams])                                  # (V,3,4)
    uv = np.stack([cams[v].undistort_px(kps[v][..., :2]) for v in range(V)], axis=2)   # (T,J,V,2)
    conf = np.stack([kps[v][..., 2] for v in range(V)], axis=2)        # (T,J,V)
    conf = np.where(np.isfinite(uv).all(-1) & (conf >= MIN_CONF), conf, 0.0)
    swapped = np.zeros((V, T), bool)

    if fix_swaps and V >= 2:
        # A model sometimes labels the left leg as the right one in one camera.
        # Try each camera with and without swapping (camera 0 fixed) and keep
        # the combination whose 3D points agree best with all cameras.
        order = np.array(swap_lr_index())
        pair_j = np.array(sorted({j for p in LR_PAIRS for j in p}))
        best_cost = np.full(T, np.inf)
        best_combo = np.zeros((T, V), bool)
        for combo in product([False, True], repeat=V - 1):
            flags = (False,) + combo
            uv_c = uv.copy()
            cf_c = conf.copy()
            for v, f in enumerate(flags):
                if f:
                    uv_c[:, :, v] = uv[:, order, v]
                    cf_c[:, :, v] = conf[:, order, v]
            X = _dlt(P, uv_c[:, pair_j], cf_c[:, pair_j])
            e = _reproj(P, X, uv_c[:, pair_j])
            w = (cf_c[:, pair_j] > 0)
            cost = np.where(w, np.minimum(e, 200.0), 0).sum((1, 2)) / np.maximum(w.sum((1, 2)), 1)
            better = cost < best_cost - 1e-9
            best_cost[better] = cost[better]
            best_combo[better] = flags
        for v in range(1, V):
            s = best_combo[:, v]
            swapped[v] = s
            uv[s, :, v] = uv[s][:, order, v]
            conf[s, :, v] = conf[s][:, order, v]

    X = _dlt(P, uv, conf)
    e = _reproj(P, X, uv)
    used = conf > 0

    if V >= 3:
        # With 3 or more cameras, leave out a camera that disagrees strongly.
        for v in range(V):
            c2 = conf.copy()
            c2[..., v] = 0
            ok2 = (c2 > 0).sum(-1) >= 2
            X2 = _dlt(P, uv, c2)
            e2 = _reproj(P, X2, uv)
            m_old = np.where(used, e, np.nan)
            m_new = np.where(c2 > 0, e2, np.nan)
            with np.errstate(invalid="ignore"), warnings.catch_warnings():
                warnings.simplefilter("ignore", RuntimeWarning)
                old = np.nanmean(m_old, -1)
                new = np.nanmean(m_new, -1)
            take = ok2 & (old > max_err_px) & (new < old * 0.5)
            X[take] = X2[take]
            e[take] = e2[take]
            conf[take] = c2[take]
            used = conf > 0

    n_views = used.sum(-1)
    with np.errstate(invalid="ignore"), warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        err = np.nanmean(np.where(used, e, np.nan), -1)
    bad = (n_views < 2) | ~np.isfinite(X).all(-1) | (err > max_err_px * 2)
    X[bad] = np.nan
    err[bad] = np.nan
    return {"X": X, "err": err, "views": n_views, "swapped": swapped}


def fix_label_flips(X: np.ndarray, min_jump_m: float = 0.05) -> tuple[np.ndarray, int]:
    """Keep each left/right pair continuous over time, then make sure 'left' is the person's left.

    1. Over time: if swapping a pair's labels makes both points move much less since the
       previous frame, the labels were mixed up in this frame.
    2. Body check: the left hip must be on the person's left side relative to where the
       nose points; if most frames say otherwise, all labels are swapped back.
    """
    X = X.copy()
    n = 0
    for a, b in LR_PAIRS:
        last_a = last_b = None
        for t in range(len(X)):
            pa, pb = X[t, a], X[t, b]
            if not (np.isfinite(pa).all() and np.isfinite(pb).all()):
                continue
            if last_a is not None:
                keep = np.linalg.norm(pa - last_a) + np.linalg.norm(pb - last_b)
                swap = np.linalg.norm(pb - last_a) + np.linalg.norm(pa - last_b)
                if swap + 1e-6 < keep * 0.5 and keep > min_jump_m:
                    X[t, a], X[t, b] = pb.copy(), pa.copy()
                    pa, pb = X[t, a], X[t, b]
                    n += 1
            last_a, last_b = pa, pb
    # body check with the nose (people face where they walk)
    from .skeleton import IDX
    pel = (X[:, IDX["l_hip"]] + X[:, IDX["r_hip"]]) / 2
    face = X[:, IDX["nose"]] - pel
    face[:, 2] = 0
    hip = X[:, IDX["l_hip"]] - X[:, IDX["r_hip"]]
    left = np.cross(np.array([0, 0, 1.0]), face)
    s = np.sum(left * hip, -1)
    s = s[np.isfinite(s)]
    if len(s) and np.mean(s < 0) > 0.5:
        X = X[:, swap_lr_index()]
        n += len(X)
    return X, n
