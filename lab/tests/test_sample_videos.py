"""Tests on REAL videos: the Pose2Sim 4-camera sample (BSD-3 licence, see samples/).

Slow: needs MediaPipe and its model file (downloaded once, ~30 MB).
Writes measured numbers to benchmarks/latest.json and fails if they are
clearly worse than benchmarks/baseline.json (the "results speak" loop).
"""

import itertools
import json
from pathlib import Path

import numpy as np
import pytest

from footscope_lab import calibration, clean, keypoints, sync, triangulate
from footscope_lab.skeleton import IDX

HERE = Path(__file__).resolve().parent.parent
SAMPLE = HERE / "samples" / "pose2sim_demo"
BENCH = HERE / "benchmarks"
CACHE = HERE / ".cache"

pytestmark = pytest.mark.slow
LEGS = [IDX[n] for n in ("l_hip", "r_hip", "l_knee", "r_knee", "l_ankle", "r_ankle")]
FEET = [IDX[n] for n in ("l_heel", "r_heel", "l_big_toe", "r_big_toe")]


@pytest.fixture(scope="module")
def data():
    cams = calibration.load_cameras(SAMPLE / "Calib.qca.txt")
    kps, times = [], []
    for c in cams:
        kp, t = keypoints.detect(SAMPLE / "videos" / f"{c.name}.mp4", cache=CACHE / f"{c.name}.npz")
        kps.append(kp)
        times.append(t)
    return cams, kps, times


def test_sample_benchmark(data):
    cams, kps, _ = data
    found = {c.name: float(np.mean(kp[:, IDX["l_hip"], 2] > 0.3)) for c, kp in zip(cams, kps)}
    r4 = triangulate.triangulate(cams, kps)
    out = {"person_found": found, "four_cams": {"median_reproj_px": float(np.nanmedian(r4["err"])),
                                                 "valid_fraction": float(np.isfinite(r4["X"][..., 0]).mean())}, "pairs": {}}
    for i, j in itertools.combinations(range(len(cams)), 2):
        r = triangulate.triangulate([cams[i], cams[j]], [kps[i], kps[j]])
        d = np.linalg.norm(r["X"] - r4["X"], axis=-1)
        out["pairs"][f"{cams[i].name}+{cams[j].name}"] = {
            "median_reproj_px": round(float(np.nanmedian(r["err"])), 2),
            "legs_vs_4cam_mm": round(float(np.nanmedian(d[:, LEGS]) * 1000), 1),
            "feet_vs_4cam_mm": round(float(np.nanmedian(d[:, FEET]) * 1000), 1)}
    X = clean.clean_points(triangulate.fix_label_flips(r4["X"])[0], 60.0)
    from footscope_lab.metrics import leg_length_check
    out["bones"] = leg_length_check(X)
    BENCH.mkdir(exist_ok=True)
    (BENCH / "latest.json").write_text(json.dumps(out, indent=1))

    # A4: person found in nearly every frame
    assert min(found.values()) >= 0.95
    # A5: 4-camera reprojection
    assert out["four_cams"]["median_reproj_px"] < 15
    # A6: every 2-camera pair agrees with all 4 cameras
    for pair in out["pairs"].values():
        assert pair["median_reproj_px"] < 12
        assert pair["legs_vs_4cam_mm"] < 80
    # A7: bone lengths steady over time
    for k, v in out["bones"].items():
        if isinstance(v, dict):
            assert v["cv_pct"] < 6, k
    base = BENCH / "baseline.json"
    if base.exists():
        b = json.loads(base.read_text())
        assert out["four_cams"]["median_reproj_px"] <= b["four_cams"]["median_reproj_px"] * 1.05 + 0.2


@pytest.mark.parametrize("shift", [-7, 3, 12])
def test_movement_sync_on_real_video(data, shift):
    """A8 on real data: pretend camera 2 started `shift` frames late and recover it."""
    cams, kps, times = data
    a = sync.motion_signal(kps[0], times[0])
    tb = times[1] - shift / 60.0
    r = sync.motion_offset(a, sync.motion_signal(kps[1], tb), max_lag_s=0.5)
    assert abs(r["offset"] - (-shift / 60.0)) <= 1.5 / 60.0


def test_qualisys_import_matches_reference():
    """A1: the sample calibration loads with plausible geometry (cameras ~2 m high around the volume)."""
    cams = calibration.load_cameras(SAMPLE / "Calib.qca.txt")
    assert len(cams) == 4
    for c in cams:
        assert 1.5 < c.center[2] < 2.5
        assert 1500 < c.K[0, 0] < 1900
