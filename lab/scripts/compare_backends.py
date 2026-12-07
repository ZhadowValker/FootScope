"""Compare body-point models on the real 4-camera sample: which one makes the cameras agree best?

Run: python scripts/compare_backends.py   (needs internet once for the model files)
Writes benchmarks/backends.json. The default model is changed only if another one is clearly better.
"""
import itertools
import json
import sys
import time
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from footscope_lab import calibration, keypoints, metrics, triangulate  # noqa: E402

LAB = Path(__file__).resolve().parents[1]
S = LAB / "samples" / "pose2sim_demo"
cams = calibration.load_cameras(S / "Calib.qca.txt")
out = {}
for backend in sys.argv[1:] or ["mediapipe", "rtmpose"]:
    try:
        t0 = time.time()
        kps = [keypoints.detect(S / "videos" / f"{c.name}.mp4", backend=backend, cache=LAB / ".cache" / f"{c.name}_{backend}.npz")[0] for c in cams]
        secs = time.time() - t0
    except Exception as e:  # model not installable here
        out[backend] = {"error": str(e)[:300]}
        continue
    r4 = triangulate.triangulate(cams, kps)
    pairs = []
    for i, j in itertools.combinations(range(4), 2):
        r = triangulate.triangulate([cams[i], cams[j]], [kps[i], kps[j]])
        pairs.append(float(np.nanmedian(r["err"])))
    X, _ = triangulate.fix_label_flips(r4["X"])
    bones = metrics.leg_length_check(X)
    out[backend] = {"seconds": round(secs, 1), "four_cam_reproj_px": round(float(np.nanmedian(r4["err"])), 2),
                    "pair_reproj_px_median": round(float(np.median(pairs)), 2),
                    "valid_3d": round(float(np.isfinite(r4["X"][..., 0]).mean()), 3),
                    "bone_cv_pct_mean": round(float(np.mean([v["cv_pct"] for v in bones.values() if isinstance(v, dict)])), 2)}
(LAB / "benchmarks").mkdir(exist_ok=True)
(LAB / "benchmarks" / "backends.json").write_text(json.dumps(out, indent=1))
print(json.dumps(out, indent=1))
