"""How long does finding body points take on this computer? (per AI model size)

Prints seconds per frame and an estimate for a typical walk: 2 cameras x 10 s x 30 fps = 600 frames.
"""
import json
import platform
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from footscope_lab import keypoints  # noqa: E402

video = Path(__file__).resolve().parents[1] / "samples" / "pose2sim_demo" / "videos" / "cam01.mp4"
out = {"machine": platform.machine(), "processor": platform.processor() or platform.platform()}
for v in ("lite", "full", "heavy"):
    keypoints.model_path(v)
    t0 = time.time()
    kp, t = keypoints.detect_mediapipe(video, variant=v)
    spf = (time.time() - t0) / len(t)
    out[v] = {"seconds_per_frame": round(spf, 3), "walk_600_frames_min": round(spf * 600 / 60, 1)}
print(json.dumps(out, indent=1))
