"""The body points FootScope Lab uses, and how they connect.

All keypoint backends are mapped onto this one list so the rest of the
engine never needs to know which AI model found the points.
"""

from __future__ import annotations

KEYPOINTS: list[str] = [
    "nose",
    "l_shoulder", "r_shoulder",
    "l_elbow", "r_elbow",
    "l_wrist", "r_wrist",
    "l_hip", "r_hip",
    "l_knee", "r_knee",
    "l_ankle", "r_ankle",
    "l_heel", "r_heel",
    "l_big_toe", "r_big_toe",
    "l_small_toe", "r_small_toe",
]
IDX: dict[str, int] = {name: i for i, name in enumerate(KEYPOINTS)}
N_KP = len(KEYPOINTS)

# Lines drawn between points (for the 3D viewer and overlays).
BONES: list[tuple[str, str]] = [
    ("l_shoulder", "r_shoulder"), ("l_hip", "r_hip"),
    ("l_shoulder", "l_hip"), ("r_shoulder", "r_hip"),
    ("l_shoulder", "l_elbow"), ("l_elbow", "l_wrist"),
    ("r_shoulder", "r_elbow"), ("r_elbow", "r_wrist"),
    ("l_hip", "l_knee"), ("l_knee", "l_ankle"),
    ("r_hip", "r_knee"), ("r_knee", "r_ankle"),
    ("l_ankle", "l_heel"), ("l_heel", "l_big_toe"), ("l_ankle", "l_big_toe"),
    ("r_ankle", "r_heel"), ("r_heel", "r_big_toe"), ("r_ankle", "r_big_toe"),
    ("l_big_toe", "l_small_toe"), ("r_big_toe", "r_small_toe"),
]

# Pairs that swap when an AI model mixes up the left and right side.
LR_PAIRS: list[tuple[int, int]] = [
    (IDX["l_" + n], IDX["r_" + n])
    for n in ["shoulder", "elbow", "wrist", "hip", "knee", "ankle", "heel", "big_toe", "small_toe"]
]

# Leg points: the ones that matter most for walking measurements.
LEG_POINTS = [IDX[p + n] for n in ["hip", "knee", "ankle", "heel", "big_toe"] for p in ("l_", "r_")]


def swap_lr_index() -> list[int]:
    """Index list that turns a left/right-swapped frame back into the right order."""
    order = list(range(N_KP))
    for a, b in LR_PAIRS:
        order[a], order[b] = b, a
    return order
