"""Unit and truth tests: no videos or AI models needed (fast, run on every push)."""

import numpy as np
import pytest

from footscope_lab import calibration, clean, events, metrics, synth, sync, triangulate
from footscope_lab.skeleton import IDX, KEYPOINTS, swap_lr_index


def test_skeleton_swap_is_its_own_inverse():
    order = np.array(swap_lr_index())
    assert (order[order] == np.arange(len(KEYPOINTS))).all()


def test_triangulation_exact_without_noise():
    cams = synth.two_phone_rig()
    _, X, _ = synth.walker(synth.GaitParams(duration=2.0))
    kps = synth.film(cams, X, noise_px=0, drop=0, swap=0)
    res = triangulate.triangulate(cams, kps, fix_swaps=False)
    err = np.linalg.norm(res["X"] - X, axis=-1)
    assert np.nanmax(err) < 1e-6
    assert np.isfinite(res["X"]).all(-1).mean() > 0.95


def test_left_right_swaps_are_repaired():
    cams = synth.two_phone_rig()
    _, X, _ = synth.walker(synth.GaitParams(duration=2.0))
    kps = synth.film(cams, X, noise_px=0.5, drop=0, swap=0.2, seed=3)
    res = triangulate.triangulate(cams, kps, fix_swaps=True)
    Xf, _ = triangulate.fix_label_flips(res["X"])
    err = np.linalg.norm(Xf - X, axis=-1)
    assert np.nanpercentile(err, 95) < 0.02
    assert res["swapped"].sum() > 0


def test_camera_round_trip_dict():
    c = synth.two_phone_rig()[0]
    c2 = calibration.Camera.from_dict(c.to_dict())
    assert np.allclose(c.P, c2.P)


def test_butterworth_keeps_slow_movement_and_removes_jitter():
    fps = 60.0
    t = np.arange(0, 4, 1 / fps)
    slow = np.sin(2 * np.pi * 1.0 * t)
    noisy = slow + np.random.default_rng(0).normal(0, 0.05, len(t))
    out = clean.lowpass(noisy, fps, 6.0)
    assert np.sqrt(np.mean((out - slow) ** 2)) < 0.03


def test_gap_filling_only_short_gaps():
    x = np.linspace(0, 1, 100)
    x[10:15] = np.nan          # 5 frames = short
    x[50:90] = np.nan          # 40 frames = long
    y = clean.fill_gaps(x, fps=60.0, max_gap_s=0.25)
    assert np.isfinite(y[10:15]).all()
    assert np.isnan(y[50:90]).all()


# ------------------------------------------------------------------ truth walker (A10)
def _run(params, noise=2.0, drop=0.05, swap=0.02, seed=0):
    t, X, truth = synth.walker(params)
    cams = synth.two_phone_rig()
    kps = synth.film(cams, X, noise_px=noise, drop=drop, swap=swap, seed=seed)
    res = triangulate.triangulate(cams, kps)
    Xf, _ = triangulate.fix_label_flips(res["X"])
    Xc = clean.clean_points(Xf, params.fps)
    ev = events.detect(Xc, params.fps)
    return metrics.compute(Xc, params.fps, ev), truth, X


@pytest.mark.parametrize("speed,cadence,width", [(1.25, 110, 0.10), (0.9, 96, 0.14), (1.45, 120, 0.07)])
def test_truth_walker_two_phones(speed, cadence, width):
    p = synth.GaitParams(speed=speed, cadence=cadence, step_width=width,
                         start_x=-4.5, duration=min(6.0, 5.5 / speed))
    r, truth, _ = _run(p)
    g = lambda k: metrics.metric(r, k)["value"]  # noqa: E731
    assert abs(g("step_length") - truth["step_length_m"]) < 0.02
    assert abs(g("stride_length") - truth["stride_length_m"]) < 0.03
    assert abs(g("cadence") - truth["cadence_steps_min"]) < 2.0
    assert abs(g("speed") - truth["speed_m_s"]) / truth["speed_m_s"] < 0.03
    assert abs(g("step_width") - truth["step_width_m"]) < 0.02
    assert abs(g("stance_pct") - truth["stance_pct"]) < 5.0
    assert abs(g("foot_angle") - truth["foot_angle_deg"]) < 3.0


def test_truth_walker_knee_range_matches_noise_free():
    p = synth.GaitParams()
    r_noisy, _, X = _run(p)
    ev = events.detect(X, p.fps)
    r_true = metrics.compute(X, p.fps, ev)
    a = metrics.metric(r_noisy, "knee_rom")["value"]
    b = metrics.metric(r_true, "knee_rom")["value"]
    assert abs(a - b) < 3.0


def test_symmetry_index():
    assert metrics.symmetry(1.0, 1.0) == 0
    assert abs(metrics.symmetry(0.6, 0.8) - 28.571) < 0.01
    assert metrics.symmetry(None, 1.0) is None


def test_treadmill_without_belt_speed_gives_no_step_length():
    p = synth.GaitParams(speed=1.2)
    t, X, _ = synth.walker(p)
    X = X.copy()
    P = (X[:, IDX["l_hip"]] + X[:, IDX["r_hip"]]) / 2
    X[:, :, 0] -= P[:, 0:1]           # remove forward travel: looks like a treadmill
    ev = events.detect(X, p.fps)
    assert ev.passes and ev.passes[0].treadmill
    r = metrics.compute(X, p.fps, ev)
    assert metrics.metric(r, "step_length")["value"] is None
    assert abs(metrics.metric(r, "cadence")["value"] - p.cadence) < 2
    r2 = metrics.compute(X, p.fps, ev, belt_speed=1.2)
    assert abs(metrics.metric(r2, "step_length")["value"] - p.step_length) < 0.03


# ------------------------------------------------------------------ sync (A8, A9)
@pytest.mark.parametrize("delay", [0.0, 0.0123, 0.75, 2.3456])
def test_chirp_found_in_noise(delay):
    rate = sync.RATE
    rng = np.random.default_rng(1)
    audio = rng.normal(0, 0.3, int(rate * 4)).astype(np.float32)          # loud room noise
    w = sync.chirp_wave(rate)
    i = int(round((0.5 + delay) * rate))
    audio[i:i + len(w)] += 0.3 * w                                        # chirp about as loud as the noise
    audio[int(rate * 3.2):int(rate * 3.25)] += 3.0                       # a door bang
    r = sync.find_chirp(audio, rate)
    assert r["time"] is not None
    assert abs(r["time"] - (0.5 + delay)) < 0.002


def test_no_chirp_is_rejected():
    audio = np.random.default_rng(2).normal(0, 0.3, sync.RATE * 3).astype(np.float32)
    assert sync.find_chirp(audio)["time"] is None


@pytest.mark.parametrize("shift_frames", [-7, 3, 12])
def test_movement_sync_recovers_shift(shift_frames):
    p = synth.GaitParams(duration=6.0)
    t, X, _ = synth.walker(p)
    cams = synth.two_phone_rig()
    a, b = synth.film(cams, X, noise_px=1.0, drop=0.02, swap=0.0)
    fps = p.fps
    # camera B started recording `shift_frames` later: its clock reads earlier times for the same event
    tb = t - shift_frames / fps
    r = sync.motion_offset(sync.motion_signal(a, t), sync.motion_signal(b, tb))
    assert r["offset"] is not None
    assert abs(r["offset"] - (-shift_frames / fps)) <= 1.0 / fps
