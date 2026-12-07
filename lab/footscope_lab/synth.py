"""A computer-made walker with known true values, filmed by virtual phones.

Used to prove the engine measures what it should: we know the true step
length, cadence, step width and stance time, so we can measure our error
after adding realistic camera noise, missing points and left/right mix-ups.
"""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from .calibration import Camera
from .skeleton import IDX, N_KP, swap_lr_index


@dataclass
class GaitParams:
    speed: float = 1.25          # m/s
    cadence: float = 110.0       # steps per minute
    step_width: float = 0.10     # m, between heel centres
    stance: float = 0.60         # fraction of the stride a foot is on the floor
    toe_out_deg: float = 7.0     # foot angle (positive = toes out)
    thigh: float = 0.42
    shank: float = 0.41
    pelvis_width: float = 0.18   # between hip joints
    hip_height: float = 0.89
    duration: float = 5.0
    fps: float = 60.0
    start_x: float = -4.5

    @property
    def stride_time(self) -> float:
        return 120.0 / self.cadence

    @property
    def step_length(self) -> float:
        return self.speed * self.stride_time / 2

    @property
    def stride_length(self) -> float:
        return self.speed * self.stride_time


def _smooth(u):
    u = np.clip(u, 0, 1)
    return u * u * u * (10 - 15 * u + 6 * u * u)       # minimum-jerk shape


def _swing(u, start_slope: float = 1.0):
    """Swing-foot travel 0..1: leaves the ground already moving, slows down to land."""
    u = np.clip(u, 0, 1)
    return start_slope * (u ** 3 - 2 * u ** 2 + u) + (-2 * u ** 3 + 3 * u ** 2)


def _foot(t: np.ndarray, p: GaitParams, side: str):
    """Heel, toe and ankle positions of one foot over time."""
    Ts = p.stride_time
    offset = 0.0 if side == "r" else Ts / 2
    y = -p.step_width / 2 if side == "r" else p.step_width / 2
    toe_sign = -1 if side == "r" else 1
    foot_len = 0.20
    phi = np.radians(p.toe_out_deg) * toe_sign
    fdir = np.array([np.cos(phi), np.sin(phi), 0.0])
    heel = np.zeros((len(t), 3))
    pitch = np.zeros(len(t))
    for i, ti in enumerate(t):
        k = np.floor((ti - offset) / Ts)
        ph = (ti - offset) / Ts - k                     # 0..1 within the stride, 0 = heel strike
        x_hs = p.start_x + p.speed * (offset + k * Ts) + p.speed * Ts * 0.25   # foot lands ahead of pelvis
        if ph < p.stance:
            s = ph / p.stance
            hx = x_hs
            if s < 0.12:
                pitch[i] = np.radians(14) * (1 - s / 0.12)              # toes come down after heel strike
            elif s > 0.70:
                pitch[i] = -np.radians(28) * ((s - 0.70) / 0.30)        # heel rises before toe off
            heel[i] = [hx, y, 0.0]
        else:
            s = (ph - p.stance) / (1 - p.stance)
            hx = x_hs + p.stride_length * _swing(s)
            lift = 0.06 * np.sin(np.pi * s)
            pitch[i] = -np.radians(28) * (1 - _smooth(s)) + np.radians(14) * _smooth(s)
            heel[i] = [hx, y, lift]
        if ph < p.stance and pitch[i] < 0:
            # rotating about the toe: move the heel up/back
            toe = heel[i] + fdir * foot_len
            heel[i] = toe - foot_len * np.array([fdir[0] * np.cos(pitch[i]), fdir[1] * np.cos(pitch[i]), np.sin(-pitch[i])])
    toe = heel + foot_len * np.stack([fdir[0] * np.cos(pitch), fdir[1] * np.cos(pitch), np.sin(pitch)], -1)
    ankle = heel + 0.055 * np.stack([fdir[0] * np.cos(pitch), fdir[1] * np.cos(pitch), np.sin(pitch)], -1) + np.array([0, 0, 0.075])
    small = toe + np.array([-0.03, 0.04 * (1 if side == "l" else -1), 0])
    return heel, toe, ankle, small


def _knee(hip: np.ndarray, ankle: np.ndarray, L1: float, L2: float) -> np.ndarray:
    """Knee position from hip and ankle (two-segment leg, knee bends forward)."""
    d = ankle - hip
    n = np.linalg.norm(d, axis=-1, keepdims=True)
    n_c = np.clip(n, 1e-6, L1 + L2 - 1e-6)
    u = d / n
    a = (L1 ** 2 - L2 ** 2 + n_c ** 2) / (2 * n_c)
    h = np.sqrt(np.clip(L1 ** 2 - a ** 2, 0, None))
    fwd = np.array([1.0, 0, 0])
    perp = fwd - (u @ fwd)[:, None] * u
    perp /= np.linalg.norm(perp, axis=-1, keepdims=True)
    return hip + a * u + h * perp


def walker(p: GaitParams | None = None) -> tuple[np.ndarray, np.ndarray, dict]:
    """Return times (T,), true 3D points (T,J,3) and the true values."""
    p = p or GaitParams()
    t = np.arange(0, p.duration, 1 / p.fps)
    X = np.full((len(t), N_KP, 3), np.nan)
    pel = np.stack([p.start_x + p.speed * t, 0.015 * np.sin(2 * np.pi * t / p.stride_time),
                    p.hip_height + 0.02 * np.cos(4 * np.pi * t / p.stride_time)], -1)
    for side, sy in (("l", 1), ("r", -1)):
        heel, toe, ankle, small = _foot(t, p, side)
        hip = pel + np.array([0, sy * p.pelvis_width / 2, 0])
        knee = _knee(hip, ankle, p.thigh, p.shank)
        X[:, IDX[f"{side}_hip"]] = hip
        X[:, IDX[f"{side}_knee"]] = knee
        X[:, IDX[f"{side}_ankle"]] = ankle
        X[:, IDX[f"{side}_heel"]] = heel
        X[:, IDX[f"{side}_big_toe"]] = toe
        X[:, IDX[f"{side}_small_toe"]] = small
        sh = pel + np.array([0, sy * 0.19, 0.50])
        X[:, IDX[f"{side}_shoulder"]] = sh
        X[:, IDX[f"{side}_elbow"]] = sh + np.array([0, 0.02 * sy, -0.28])
        X[:, IDX[f"{side}_wrist"]] = sh + np.array([0, 0.03 * sy, -0.53])
    X[:, IDX["nose"]] = pel + np.array([0.09, 0, 0.72])
    truth = {"speed_m_s": p.speed, "cadence_steps_min": p.cadence, "step_length_m": p.step_length,
             "stride_length_m": p.stride_length, "step_width_m": p.step_width, "stance_pct": p.stance * 100,
             "stride_time_s": p.stride_time, "foot_angle_deg": p.toe_out_deg}
    return t, X, truth


def look_at(name: str, pos, target, f: float = 1500.0, size=(1920, 1080)) -> Camera:
    """A virtual phone at ``pos`` looking at ``target`` (world Z up)."""
    pos, target = np.asarray(pos, float), np.asarray(target, float)
    z = target - pos
    z /= np.linalg.norm(z)
    x = np.cross(z, [0, 0, 1.0])
    x /= np.linalg.norm(x)
    y = np.cross(z, x)
    R = np.stack([x, y, z])
    t = -R @ pos
    K = np.array([[f, 0, size[0] / 2], [0, f, size[1] / 2], [0, 0, 1]])
    return Camera(name, K, np.zeros(5), R, t, size, 0.0, "synthetic")


def two_phone_rig(walk_center_x: float = 0.0, distance: float = 4.5, half_angle_deg: float = 40.0,
                  height: float = 1.0) -> list[Camera]:
    """The recommended set-up: two phones in front, each 30-45 degrees off the walking line."""
    a = np.radians(half_angle_deg)
    target = np.array([walk_center_x, 0, 0.8])
    cams = []
    for name, s in (("A", 1), ("B", -1)):
        pos = target + np.array([distance * np.cos(a), s * distance * np.sin(a), height - 0.8])
        cams.append(look_at(name, pos, target))
    return cams


def film(cams: list[Camera], X: np.ndarray, noise_px: float = 2.0, drop: float = 0.05, swap: float = 0.02,
         seed: int = 0) -> list[np.ndarray]:
    """Project true 3D points into each camera with noise, missing points and left/right mix-ups."""
    rng = np.random.default_rng(seed)
    out = []
    order = np.array(swap_lr_index())
    for c in cams:
        uv = c.project(X)
        uv = uv + rng.normal(0, noise_px, uv.shape)
        conf = np.full(uv.shape[:2], 0.9)
        conf[rng.random(conf.shape) < drop] = 0.0
        w, h = c.size
        outside = (uv[..., 0] < 0) | (uv[..., 0] >= w) | (uv[..., 1] < 0) | (uv[..., 1] >= h)
        conf[outside] = 0.0
        kp = np.concatenate([uv, conf[..., None]], -1)
        kp[conf == 0, :2] = np.nan
        flip = rng.random(len(kp)) < swap
        kp[flip] = kp[flip][:, order]
        out.append(kp.astype(np.float32))
    return out


def write_phone_video(path, kp: np.ndarray, fps: float, size=(192, 108), scale: float = 0.1,
                      start_delay_s: float = 0.0, chirp_at_s: float | None = None, codec: str = "libx264") -> None:
    """Make a small test video like a phone would send: picture + sound track with the sync chirp.

    The matching 2D body points are saved next to it (``<video>.keypoints.npz``) and read back by
    the 'sidecar' backend, so the whole pipeline runs without an AI model.
    ``start_delay_s``: this phone started recording later than the reference clock.
    ``chirp_at_s``: when the chirp plays on the reference clock.
    """
    import av
    from pathlib import Path

    from . import sync as _sync

    path = Path(path)
    n = len(kp)
    container = av.open(str(path), "w")
    vs = container.add_stream(codec if path.suffix == ".mp4" else "libvpx", rate=int(round(fps)))
    vs.width, vs.height, vs.pix_fmt = size[0], size[1], "yuv420p"
    acodec = "aac" if path.suffix == ".mp4" else "libopus"
    rate = 48000
    ast = container.add_stream(acodec, rate=rate)
    ast.layout = "mono"
    img = np.full((size[1], size[0], 3), 40, np.uint8)
    for i in range(n):
        fr = av.VideoFrame.from_ndarray(img, format="rgb24")
        fr.pts = i
        for p in vs.encode(fr):
            container.mux(p)
    for p in vs.encode():
        container.mux(p)
    dur = n / fps
    audio = np.random.default_rng(0).normal(0, 0.02, int(dur * rate)).astype(np.float32)
    if chirp_at_s is not None:
        w = _sync.chirp_wave(rate) * 0.5
        i0 = int(round((chirp_at_s - start_delay_s) * rate))
        if 0 <= i0 < len(audio) - len(w):
            audio[i0:i0 + len(w)] += w
    frame_len = 1024
    pts = 0
    for k in range(0, len(audio) - frame_len, frame_len):
        af = av.AudioFrame.from_ndarray(audio[k:k + frame_len].reshape(1, -1), format="flt", layout="mono")
        af.sample_rate = rate
        af.pts = pts
        pts += frame_len
        for p in ast.encode(af):
            container.mux(p)
    for p in ast.encode():
        container.mux(p)
    container.close()
    k2 = kp.copy()
    k2[..., :2] *= scale
    np.savez_compressed(str(path) + ".keypoints.npz", kp=k2, t=np.arange(n) / fps)
