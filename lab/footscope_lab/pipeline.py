"""The whole engine, step by step: videos in, measurements and report out."""

from __future__ import annotations

import json
import time
from pathlib import Path
from typing import Callable

import numpy as np

from . import __version__, calibration, clean, events, keypoints, media, metrics, quality, report, sync, triangulate
from .skeleton import BONES, IDX, KEYPOINTS

STEPS = [("sync", "Lining up the videos"), ("calib", "Placing the cameras"), ("points", "Finding body points"),
         ("3d", "Building 3D movement"), ("measure", "Measuring the walk"), ("report", "Writing the report")]

NORM_FOR = {"speed": "walking_speed", "cadence": "cadence", "step_length": "step_length", "stride_length": "stride_length",
            "step_width": "step_width", "stride_time": "stride_time", "stance_pct": "stance_pct", "swing_pct": "swing_pct",
            "double_support_pct": "double_support_pct", "knee_rom": "knee_flexion_rom_gait",
            "knee_peak_swing": "knee_flexion_peak_swing", "foot_angle": "foot_progression_angle",
            "pelvic_drop": "pelvic_drop_swing_side", "stride_time_cv": "stride_time_cv"}
CONFIDENCE = {"speed": "High", "cadence": "High", "step_length": "High", "stride_length": "High", "stride_time": "High",
              "step_width": "Medium", "stance_pct": "Medium", "swing_pct": "Medium", "double_support_pct": "Medium",
              "knee_rom": "Medium", "knee_peak_swing": "Medium", "knee_at_contact": "Medium", "hip_rom": "Medium",
              "stride_time_cv": "Medium"}
NOT_MEASURED = ["Twisting (rotation) of the hip, knee and shin", "Rolling of the foot in or out (inversion/eversion)",
                "Forward/backward tilt of the pelvis", "Pressure under the foot"]

Progress = Callable[[str, float, str], None]


def load_norms() -> dict:
    return {n["id"]: n for n in json.loads((Path(__file__).parent / "norms.json").read_text(encoding="utf-8"))}


def judge(results: dict) -> None:
    """Add typical range, status and confidence label to each measurement."""
    norms = load_norms()
    for m in results["metrics"]:
        m["confidence"] = CONFIDENCE.get(m["id"], "Low" if m["tier"] == "experimental" else "Medium")
        n = norms.get(NORM_FOR.get(m["id"], ""))
        m["typical"] = None
        m["status"] = "unknown"
        if n and (n["normal_low"] is not None or n["normal_high"] is not None):
            lo, hi = n["normal_low"], n["normal_high"]
            m["typical"] = {"low": lo, "high": hi, "population": n["population"], "source": n["source"]}
            v = m["value"]
            if v is not None:
                if lo is not None and v < lo:
                    m["status"] = "below"
                elif hi is not None and v > hi:
                    m["status"] = "above"
                else:
                    m["status"] = "typical"


def _noop(step, frac, text=""):
    pass


def run(videos: dict[str, str | Path], cams: list[calibration.Camera], out_dir: str | Path,
        work_dir: str | Path | None = None, backend: str = "mediapipe", session: dict | None = None,
        progress: Progress | None = None, level_floor: bool = True, cutoff_hz: float = 6.0,
        sync_mode: str = "auto", max_lag_s: float = 1.0, allow_swap_check: bool = True,
        model_variant: str = "heavy") -> dict:
    """Process one walk. videos: camera name -> file. cams: calibrated cameras with the same names."""
    progress = progress or _noop
    t_start = time.time()
    out_dir = Path(out_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    work_dir = Path(work_dir or out_dir / "work")
    session = session or {}
    names = [n for n in sorted(videos) if any(c.name == n for c in cams)]
    if len(names) < 2:
        raise ValueError("Need videos from at least two calibrated cameras.")
    cam_by = {c.name: c for c in cams}

    # ---- 1. video facts + chirp
    progress("sync", 0.0, STEPS[0][1])
    infos = {n: media.probe(videos[n]) for n in names}
    chirps = {}
    for n in names:
        a = media.read_audio(videos[n]) if infos[n].has_audio else None
        chirps[n] = sync.find_chirp(a[0]) if a is not None else {"time": None, "quality": 0.0}
        if chirps[n]["time"] is not None:
            chirps[n]["time"] += a[1]          # audio file time of the first sample
    progress("sync", 1.0, STEPS[0][1])

    # ---- 2. cameras match the video picture size
    progress("calib", 0.0, STEPS[1][1])
    use = []
    for n in names:
        c, inf = cam_by[n], infos[n]
        if (c.size[0] > c.size[1]) != (inf.width > inf.height) and c.size[0] != c.size[1]:
            raise ValueError(f"Camera {n}: the board photo and the video are not the same way round "
                             "(one upright, one sideways). Take the board photo again without turning the phone.")
        use.append(c.scaled_to(inf.width, inf.height) if tuple(c.size) != (inf.width, inf.height) else c)
    progress("calib", 1.0, STEPS[1][1])

    # ---- 3. body points
    kps, times = [], []
    for i, n in enumerate(names):
        def pg(f, i=i, n=n):
            progress("points", (i + f) / len(names), f"{STEPS[2][1]} (camera {n})")
        kw = {"variant": model_variant} if backend == "mediapipe" else {}
        kp, t = keypoints.detect(videos[n], backend=backend, cache=work_dir / f"{n}_{backend}{'_' + model_variant if kw else ''}.npz",
                                 progress=pg, **kw)
        kps.append(kp)
        times.append(t)

    # ---- sync offsets: chirp first, movement as back-up / cross-check
    sig = [sync.motion_signal(kp, t) for kp, t in zip(kps, times)]
    move = {names[0]: 0.0}
    for i in range(1, len(names)):
        r = sync.motion_offset(sig[0], sig[i], max_lag_s=max_lag_s)
        move[names[i]] = r["offset"]
    sync_info = {"method": "movement", "offsets": {}, "chirp": {n: round(chirps[n]["quality"], 1) for n in names}}
    fps_est = float(min(60.0, min(infos[n].fps for n in names)))

    def score(offsets):
        """Median 3D disagreement (pixels) when the videos are lined up with these offsets."""
        try:
            g0 = max(times[i][0] - offsets[n] for i, n in enumerate(names))
            g1 = min(times[i][-1] - offsets[n] for i, n in enumerate(names))
            g = np.arange(g0, g1, 1.0 / fps_est)[::3]
            al_ = [triangulate.resample(kps[i], times[i] - offsets[n], g) for i, n in enumerate(names)]
            e_ = triangulate.triangulate(use, al_)["err"]
            return float(np.nanmedian(e_)) if np.isfinite(e_).any() else np.inf
        except Exception:
            return np.inf

    if sync_mode in ("none", "clock"):
        sync_info["method"] = "shared clock (camera box)" if sync_mode == "clock" else "already in sync"
        sync_info["offsets"] = {n: 0.0 for n in names}
    elif all(chirps[n]["time"] is not None for n in names):
        sync_info["method"] = "beep"
        base = chirps[names[0]]["time"]
        sync_info["offsets"] = {n: chirps[n]["time"] - base for n in names}
        if all(move[n] is not None for n in names):
            dis = max(abs(sync_info["offsets"][n] - move[n]) * fps_est for n in names[1:])
            if dis > 1.5:
                s_beep, s_move = score(sync_info["offsets"]), score(move)
                sync_info["check"] = {"beep_px": round(s_beep, 2), "movement_px": round(s_move, 2)}
                if s_move < 0.7 * s_beep:
                    sync_info["method"] = "movement (beep did not fit)"
                    sync_info["offsets"] = dict(move)
                    sync_info["disagree_frames"] = round(dis, 1)
    else:
        sync_info["offsets"] = {n: (move[n] or 0.0) for n in names}
    off = sync_info["offsets"]

    # ---- were the two videos given to the wrong cameras? (easy mistake when adding files by hand)
    swapped_videos = False
    if len(names) == 2 and allow_swap_check:
        n0, n1 = names

        def agree(order_kps, order_times, offs):
            g0 = max(order_times[0][0] - offs[0], order_times[1][0] - offs[1])
            g1 = min(order_times[0][-1] - offs[0], order_times[1][-1] - offs[1])
            g = np.arange(g0, g1, 1.0 / 20)
            if len(g) < 10:
                return np.inf
            al_ = [triangulate.resample(order_kps[i], order_times[i] - offs[i], g) for i in range(2)]
            r_ = triangulate.triangulate(use, al_)
            if not np.isfinite(r_["err"]).any():
                return np.inf
            # pixels of disagreement + how much the leg bones stretch (a wrong pairing makes bones "rubbery")
            b_ = metrics.leg_length_check(triangulate.fix_label_flips(r_["X"])[0])
            cv_ = [v["cv_pct"] for v in b_.values() if isinstance(v, dict)]
            return float(np.nanmedian(r_["err"])) + 0.3 * (float(np.mean(cv_)) if cv_ else 50.0)

        same = agree(kps, times, (off[n0], off[n1]))
        if use[0].size == use[1].size:
            # crossed: video of n1 seen by camera n0. Each video keeps its own time shift.
            if sync_mode in ("none", "clock"):
                offs_x = (0.0, 0.0)
            elif sync_info["method"] == "beep":
                offs_x = (off[n1] - off[n1], off[n0] - off[n1])
            else:
                r = sync.motion_offset(sig[1], sig[0], max_lag_s=max_lag_s)
                offs_x = (0.0, r["offset"] or 0.0)
            crossed = agree(kps[::-1], times[::-1], offs_x)
            if crossed < 0.5 * same:
                kps, times, sig = kps[::-1], times[::-1], sig[::-1]
                infos = {n0: infos[n1], n1: infos[n0]}
                off = sync_info["offsets"] = {n0: offs_x[0], n1: offs_x[1]}
                swapped_videos = True

    # ---- 4. shared timeline + 3D
    progress("3d", 0.0, STEPS[3][1])
    fps = float(min(60.0, min(infos[n].fps for n in names)))
    t0 = max(times[i][0] - off[n] for i, n in enumerate(names))
    t1 = min(times[i][-1] - off[n] for i, n in enumerate(names))
    if t1 - t0 < 1.0:
        raise ValueError("The videos overlap by less than one second after lining them up.")
    grid = np.arange(t0, t1, 1.0 / fps)
    al = [triangulate.resample(kps[i], times[i] - off[n], grid) for i, n in enumerate(names)]
    tri = triangulate.triangulate(use, al)
    refine = {"tried": False}
    med = float(np.nanmedian(tri["err"])) if np.isfinite(tri["err"]).any() else np.inf
    if med > 6.0:
        # cameras agree poorly: try fine-tuning them from the body (keeps scale, lens near its value)
        new_cams, info = calibration.refine_with_body(use, al)
        refine = {"tried": True, **info}
        if info.get("ok"):
            tri2 = triangulate.triangulate(new_cams, al)
            med2 = float(np.nanmedian(tri2["err"])) if np.isfinite(tri2["err"]).any() else np.inf
            if med2 < 0.7 * med:
                use, tri = new_cams, tri2
                refine["used"] = True
    X, nflip = triangulate.fix_label_flips(tri["X"])
    floor = {"ok": False}
    if level_floor:
        feet = [IDX[f] for f in ("l_heel", "r_heel", "l_big_toe", "r_big_toe")]
        Rw, tw, floor = calibration.level_to_floor(X, feet)
        X = X @ Rw.T + tw
        use = calibration.transform_cameras(use, Rw, tw)
    Xc = clean.clean_points(X, fps, cutoff_hz=cutoff_hz)
    progress("3d", 1.0, STEPS[3][1])

    # ---- 5. measurements
    progress("measure", 0.0, STEPS[4][1])
    ev = events.detect(Xc, fps)
    res = metrics.compute(Xc, fps, ev, belt_speed=session.get("belt_speed"))
    judge(res)
    flags = quality.check(names, al, tri, ev, res, sync_info, floor, fps, cams=use, X=Xc)
    if swapped_videos:
        flags.insert(0, quality.flag("info", f"The videos for camera {names[0]} and camera {names[1]} were the wrong way round "
                                     "and were swapped automatically.", "", "videos_swapped"))
    progress("measure", 1.0, STEPS[4][1])

    # ---- 6. save
    progress("report", 0.0, STEPS[5][1])
    step = max(1, int(round(fps / 30)))
    pts = np.round(Xc[::step], 3)
    points = {"fps": fps / step, "names": KEYPOINTS, "bones": [[IDX[a], IDX[b]] for a, b in BONES],
              "frames": [[v.tolist() if np.isfinite(v).all() else None for v in fr] for fr in pts],
              "cameras": [{"name": c.name, "center": np.round(c.center, 3).tolist(), "R": np.round(c.R, 4).tolist()} for c in use],
              "events": {"hs": {s: [int(i // step) for i in ev.hs[s]] for s in "lr"}, "to": {s: [int(i // step) for i in ev.to[s]] for s in "lr"}}}
    results = {
        "app": "FootScope Lab", "version": __version__, "created": time.strftime("%Y-%m-%d %H:%M"),
        "backend": backend, "processing_s": round(time.time() - t_start, 1),
        "session": {k: session.get(k) for k in ("id", "subject_code", "age", "sex", "height_cm", "shoes", "walking_aid", "notes")},
        "cameras": {c.name: {"fps": round(infos[c.name].fps, 2), "size": [infos[c.name].width, infos[c.name].height],
                             "frames": infos[c.name].n_frames, "calibration": c.source,
                             "calib_error_px": None if c.error_px is None or not np.isfinite(c.error_px) else round(c.error_px, 2)}
                    for c in use},
        "setup": calibration.baseline_report(use),
        "sync": {k: (round(v, 4) if isinstance(v, float) else v) for k, v in sync_info.items() if k != "offsets"}
        | {"offsets_s": {k: round(v, 4) for k, v in off.items()}},
        "floor": floor, "fps": fps, "duration_s": round(float(grid[-1] - grid[0]), 2),
        "reprojection_px": None if not np.isfinite(tri["err"]).any() else round(float(np.nanmedian(tri["err"])), 2),
        "valid_3d_fraction": round(float(np.isfinite(Xc[..., 0]).mean()), 3),
        "label_fixes": int(nflip), "bones": metrics.leg_length_check(Xc), "videos_swapped": swapped_videos, "camera_refinement": refine,
        "metrics": res["metrics"], "curves": res["curves"], "passes": res["passes"],
        "strides": {s: len(res["strides"][s]) for s in "lr"}, "steps": len(res["steps"]),
        "quality": flags, "not_measured": NOT_MEASURED,
    }
    (out_dir / "results.json").write_text(json.dumps(results, indent=1), encoding="utf-8")
    (out_dir / "points3d.json").write_text(json.dumps(points, separators=(",", ":")), encoding="utf-8")
    (out_dir / "report.html").write_text(report.render(results), encoding="utf-8")
    write_csv(results, out_dir / "measurements.csv")
    progress("report", 1.0, STEPS[5][1])
    return results


def write_csv(results: dict, path: Path) -> None:
    rows = ["id,name,unit,value,left,right,symmetry_pct,strides,typical_low,typical_high,status,confidence,tier"]
    for m in results["metrics"]:
        t = m.get("typical") or {}
        vals = [m["id"], '"' + m["name"].replace('"', "'") + '"', m["unit"], m["value"], m["L"], m["R"], m["symmetry_pct"], m["n"],
                t.get("low"), t.get("high"), m.get("status"), m.get("confidence"), m["tier"]]
        rows.append(",".join("" if v is None else str(v) for v in vals))
    path.write_text("\n".join(rows) + "\n", encoding="utf-8")
