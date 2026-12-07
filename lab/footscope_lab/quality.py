"""Plain-language quality checks: what went wrong and what to do about it."""

from __future__ import annotations

import numpy as np

from .skeleton import IDX

FEET = ["l_heel", "r_heel", "l_big_toe", "r_big_toe"]


def flag(level: str, text: str, action: str = "", code: str = "") -> dict:
    return {"level": level, "text": text, "action": action, "code": code}


def check(cam_names, kps, tri, ev, res, sync_info, floor, fps, cams=None, X=None) -> list[dict]:
    out = []
    for name, kp in zip(cam_names, kps):
        found = float(np.mean(kp[:, IDX["l_hip"], 2] > 0.3)) if len(kp) else 0.0
        if found < 0.6:
            out.append(flag("bad", f"Camera {name} saw the patient in only {found:.0%} of the video.",
                            "Check the phone points at the walkway and the whole body is in the picture.", "person_missing"))
        feet = np.mean(kp[:, [IDX[f] for f in FEET], 2] < 0.5) if len(kp) else 1.0
        if feet > 0.2:
            out.append(flag("warn", f"Feet were hard to see in {feet:.0%} of the video from camera {name}.",
                            "Lower the phone a little or move it further back so the feet stay in the picture.", "feet_hidden"))
    err = float(np.nanmedian(tri["err"])) if np.isfinite(tri["err"]).any() else None
    if err is None:
        out.append(flag("bad", "The cameras could not be combined into 3D.",
                        "Take new board photos and make sure both phones see the walkway.", "no_3d"))
    elif err > 15:
        out.append(flag("bad", f"The two cameras disagree a lot (about {err:.0f} pixels).",
                        "The phones may have moved after the board photos. Take new board photos.", "calib_bad"))
    elif err > 8:
        out.append(flag("warn", f"The two cameras agree only fairly well (about {err:.0f} pixels).",
                        "If a phone was bumped, take new board photos.", "calib_fair"))
    swaps = int(tri["swapped"].sum()) if "swapped" in tri else 0
    if swaps:
        out.append(flag("info", f"Left and right legs were mixed up by the AI in {swaps} frames and were corrected.", "", "swaps"))
    for side, nm in (("l", "left"), ("r", "right")):
        n = len(res["strides"][side])
        if n < 3:
            out.append(flag("warn", f"Only {n} full strides of the {nm} leg were measured (at least 3 are needed; 7 is better).",
                            "Ask the patient to walk more lengths.", "few_strides"))
    if not ev.passes:
        out.append(flag("bad", "No walking was found in the video.", "Check that the patient walks toward the phones.", "no_walk"))
    if any(p.treadmill for p in ev.passes):
        out.append(flag("info", "Treadmill walking was detected.", "Enter the treadmill speed in the patient details to get step lengths.",
                        "treadmill"))
    if cams is not None and X is not None and ev.passes:
        p = ev.passes[0]
        pel = (X[:, IDX["l_hip"]] + X[:, IDX["r_hip"]]) / 2
        mid = np.nanmean(pel[p.start:p.end], 0)
        to_cam = np.mean([c.center for c in cams], 0) - mid
        to_cam[2] = 0
        if np.isfinite(to_cam).all() and float(to_cam @ p.forward) < 0 and not p.treadmill:
            out.append(flag("info", "The patient walked away from the phones in some passes; walking toward them gives better results.",
                            "", "walk_away"))
    if sync_info.get("method") == "movement":
        out.append(flag("info", "The start beep was not found, so the videos were lined up by movement instead.",
                        "Turn the computer's sound up for the next walk.", "no_beep"))
    if sync_info.get("method", "").startswith("movement (beep"):
        out.append(flag("warn", "The start beep did not line the videos up well, so movement was used instead.",
                        "Record the walk again; keep the room quiet during the beep.", "sync_disagree"))
    if floor and floor.get("ok") and 15 < floor.get("tilt_deg", 0) < 165:
        out.append(flag("info", f"The board was not quite upright (about {floor['tilt_deg']:.0f} degrees); "
                        "the floor was found from the patient's feet and body instead.", "", "board_tilt"))
    if fps < 50:
        out.append(flag("warn", f"The videos were recorded at about {fps:.0f} frames per second; 60 is recommended.",
                        "Set the phone camera to 60 fps if it can.", "low_fps"))
    return out
