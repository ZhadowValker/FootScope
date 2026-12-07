"""Finding body points in each video (2D), with interchangeable AI models.

Every backend returns an array of shape (frames, points, 3) holding
(x pixel, y pixel, confidence 0-1) in the order of ``skeleton.KEYPOINTS``.
Missing points are NaN with confidence 0.
"""

from __future__ import annotations

import os
import urllib.request
from pathlib import Path
from typing import Callable

import numpy as np

from . import media
from .skeleton import IDX, N_KP

MODELS_DIR = Path(os.environ.get("FOOTSCOPE_MODELS", Path(__file__).resolve().parent.parent / "models"))

MEDIAPIPE_MODELS = {
    "lite": "https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_lite/float16/1/pose_landmarker_lite.task",
    "full": "https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_full/float16/1/pose_landmarker_full.task",
    "heavy": "https://storage.googleapis.com/mediapipe-models/pose_landmarker/pose_landmarker_heavy/float16/1/pose_landmarker_heavy.task",
}

# MediaPipe's 33 points -> our points (MediaPipe "left" is the person's own left).
MP_MAP = {
    "nose": 0, "l_shoulder": 11, "r_shoulder": 12, "l_elbow": 13, "r_elbow": 14, "l_wrist": 15, "r_wrist": 16,
    "l_hip": 23, "r_hip": 24, "l_knee": 25, "r_knee": 26, "l_ankle": 27, "r_ankle": 28,
    "l_heel": 29, "r_heel": 30, "l_big_toe": 31, "r_big_toe": 32,
}

# Halpe26 (RTMPose "body with feet") -> our points.
HALPE_MAP = {
    "nose": 0, "l_shoulder": 5, "r_shoulder": 6, "l_elbow": 7, "r_elbow": 8, "l_wrist": 9, "r_wrist": 10,
    "l_hip": 11, "r_hip": 12, "l_knee": 13, "r_knee": 14, "l_ankle": 15, "r_ankle": 16,
    "l_big_toe": 20, "r_big_toe": 21, "l_small_toe": 22, "r_small_toe": 23, "l_heel": 24, "r_heel": 25,
}

Progress = Callable[[float], None]


def model_path(variant: str = "heavy", download: bool = True) -> Path:
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    p = MODELS_DIR / f"pose_landmarker_{variant}.task"
    if not p.exists():
        if not download:
            raise FileNotFoundError(f"Model file missing: {p}. Run 'footscope-lab models' once with internet.")
        tmp = p.with_suffix(".part")
        urllib.request.urlretrieve(MEDIAPIPE_MODELS[variant], tmp)
        os.replace(tmp, p)
    return p


def _empty(n: int) -> np.ndarray:
    a = np.full((n, N_KP, 3), np.nan, dtype=np.float32)
    a[..., 2] = 0.0
    return a


def detect_mediapipe(video: str | Path, variant: str = "heavy", progress: Progress | None = None) -> tuple[np.ndarray, np.ndarray]:
    """MediaPipe Pose (33 points incl. heel and toe). Runs on the CPU, no graphics card needed."""
    import mediapipe as mp
    from mediapipe.tasks.python import BaseOptions
    from mediapipe.tasks.python.vision import PoseLandmarker, PoseLandmarkerOptions, RunningMode

    info = media.probe(video)
    opts = PoseLandmarkerOptions(
        base_options=BaseOptions(model_asset_path=str(model_path(variant))),
        running_mode=RunningMode.VIDEO, num_poses=1,
        min_pose_detection_confidence=0.4, min_pose_presence_confidence=0.4, min_tracking_confidence=0.4)
    out, times = [], []
    with PoseLandmarker.create_from_options(opts) as lm:
        last_ms = -1
        for i, t, img in media.iter_frames(video):
            rgb = np.ascontiguousarray(img[:, :, ::-1])
            ms = max(int(round(t * 1000)), last_ms + 1)
            last_ms = ms
            res = lm.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb), ms)
            row = _empty(1)[0]
            if res.pose_landmarks:
                pts = res.pose_landmarks[0]
                h, w = img.shape[:2]
                for name, j in MP_MAP.items():
                    p = pts[j]
                    vis = p.visibility if p.visibility is not None else 1.0
                    pres = p.presence if p.presence is not None else 1.0
                    row[IDX[name]] = (p.x * w, p.y * h, float(vis) * float(pres))
            out.append(row)
            times.append(t)
            if progress and info.n_frames:
                progress(min(1.0, (i + 1) / info.n_frames))
    return np.array(out, dtype=np.float32), np.array(times)


def detect_rtmpose(video: str | Path, mode: str = "balanced", device: str = "auto",
                   progress: Progress | None = None) -> tuple[np.ndarray, np.ndarray]:
    """RTMPose 'body with feet' (Halpe26: heel, big toe and small toe). Uses the graphics card when it can.

    Needs the ``rtmlib`` package; on Windows ``onnxruntime-directml`` uses any graphics card without CUDA.
    """
    from rtmlib import BodyWithFeet

    if device == "auto":
        try:
            import onnxruntime as ort
            prov = ort.get_available_providers()
            device = "cuda" if "CUDAExecutionProvider" in prov else ("directml" if "DmlExecutionProvider" in prov else "cpu")
        except Exception:
            device = "cpu"
    model = BodyWithFeet(mode=mode, backend="onnxruntime", device=device)
    info = media.probe(video)
    out, times = [], []
    for i, t, img in media.iter_frames(video):
        kps, scores = model(img)
        row = _empty(1)[0]
        if len(kps):
            # keep the person with the largest box (the patient is nearest the cameras)
            areas = [np.ptp(k[:, 0]) * np.ptp(k[:, 1]) for k in kps]
            b = int(np.argmax(areas))
            for name, j in HALPE_MAP.items():
                row[IDX[name]] = (kps[b][j, 0], kps[b][j, 1], float(np.clip(scores[b][j], 0, 1)))
        out.append(row)
        times.append(t)
        if progress and info.n_frames:
            progress(min(1.0, (i + 1) / info.n_frames))
    return np.array(out, dtype=np.float32), np.array(times)


def detect_sidecar(video: str | Path, progress: Progress | None = None) -> tuple[np.ndarray, np.ndarray]:
    """Body points saved next to the video (``<video>.keypoints.npz`` with kp and t).

    Used by tests, and to import points found by another program. Frame times come from the video.
    """
    z = np.load(str(video) + ".keypoints.npz")
    t = media.frame_times(video)
    kp = z["kp"].astype(np.float32)
    n = min(len(kp), len(t))
    if progress:
        progress(1.0)
    return kp[:n], t[:n]


BACKENDS = {"mediapipe": detect_mediapipe, "rtmpose": detect_rtmpose, "sidecar": detect_sidecar}


def detect(video: str | Path, backend: str = "mediapipe", cache: str | Path | None = None,
           progress: Progress | None = None, **kw) -> tuple[np.ndarray, np.ndarray]:
    """Run a backend on one video, reusing a saved result when the video has not changed."""
    video = Path(video)
    if cache is not None:
        cache = Path(cache)
        stamp = f"{backend}|{video.stat().st_size}|{int(video.stat().st_mtime)}|{sorted(kw.items())}"
        if cache.exists():
            z = np.load(cache, allow_pickle=False)
            if str(z["stamp"]) == stamp:
                return z["kp"], z["t"]
    kp, t = BACKENDS[backend](video, progress=progress, **kw)
    if cache is not None:
        cache.parent.mkdir(parents=True, exist_ok=True)
        tmp = cache.with_name(cache.stem + ".tmp.npz")
        np.savez_compressed(tmp, kp=kp, t=t, stamp=np.array(stamp))
        os.replace(tmp, cache)
    return kp, t
