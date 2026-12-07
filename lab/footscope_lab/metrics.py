"""Walking and leg measurements from the cleaned 3D points and the step events.

Two tiers:
* core         - measures that two phones can measure well (timing, distances, knee bend)
* experimental - angles that small camera errors can change a lot (knock-knee, pelvis drop,
                 foot angle, trunk lean). Shown separately and clearly marked.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

import numpy as np

from .events import UP, Events, Pass, pelvis
from .skeleton import IDX


@dataclass
class Metric:
    id: str
    name: str                 # plain name shown to people
    unit: str
    tier: str = "core"
    value: float | None = None
    L: float | None = None
    R: float | None = None
    n: int = 0                # how many steps/strides it is based on
    spread: float | None = None   # standard deviation across strides
    symmetry_pct: float | None = None
    help: str = ""
    extra: dict = field(default_factory=dict)

    def as_dict(self) -> dict:
        def r(x, k=3):
            return None if x is None or not np.isfinite(x) else round(float(x), k)
        return {"id": self.id, "name": self.name, "unit": self.unit, "tier": self.tier, "value": r(self.value),
                "L": r(self.L), "R": r(self.R), "n": self.n, "spread": r(self.spread), "symmetry_pct": r(self.symmetry_pct, 1),
                "help": self.help, **self.extra}


def _mean(xs):
    xs = [x for x in xs if x is not None and np.isfinite(x)]
    return (float(np.mean(xs)), float(np.std(xs)), len(xs)) if xs else (None, None, 0)


def symmetry(L, R):
    """Symmetry index: difference between sides as % of their average (0 = equal)."""
    if L is None or R is None or not np.isfinite(L) or not np.isfinite(R) or (L + R) == 0:
        return None
    return abs(L - R) / (0.5 * abs(L + R)) * 100


def _angle(u, v):
    nu, nv = np.linalg.norm(u, axis=-1), np.linalg.norm(v, axis=-1)
    c = np.sum(u * v, -1) / np.maximum(nu * nv, 1e-12)
    return np.degrees(np.arccos(np.clip(c, -1, 1)))


def _pass_of(i, passes: list[Pass]):
    for p in passes:
        if p.start <= i < p.end:
            return p
    return None


def knee_flexion(X: np.ndarray, side: str) -> np.ndarray:
    """Knee bend in degrees (0 = straight): angle between thigh and shank."""
    hip, knee, ank = X[:, IDX[f"{side}_hip"]], X[:, IDX[f"{side}_knee"]], X[:, IDX[f"{side}_ankle"]]
    return _angle(knee - hip, ank - knee)


def hip_flexion(X: np.ndarray, side: str, fwd: np.ndarray) -> np.ndarray:
    """Thigh angle forward of vertical, in the walking plane (degrees, + = forward)."""
    d = X[:, IDX[f"{side}_knee"]] - X[:, IDX[f"{side}_hip"]]
    return np.degrees(np.arctan2(d @ fwd, -(d @ UP)))


def ankle_angle(X: np.ndarray, side: str) -> np.ndarray:
    """Foot relative to shin: + = toes up (dorsiflexion), - = toes down (plantarflexion)."""
    shank = X[:, IDX[f"{side}_knee"]] - X[:, IDX[f"{side}_ankle"]]
    foot = X[:, IDX[f"{side}_big_toe"]] - X[:, IDX[f"{side}_heel"]]
    return 90.0 - _angle(shank, foot)


def knee_frontal(X: np.ndarray, side: str, fwd: np.ndarray) -> np.ndarray:
    """Knock-knee (+, valgus) / bow-leg (-, varus) angle seen from the front, degrees.

    Hip, knee and ankle are projected on the body's front plane; the angle is how far
    the knee sits towards the middle of the body from the straight hip-ankle line.
    """
    left = np.cross(UP, fwd)
    medial = -left if side == "l" else left
    def proj(p):
        return np.stack([p @ medial, p @ UP], -1)
    h, k, a = (proj(X[:, IDX[f"{side}_{n}"]]) for n in ("hip", "knee", "ankle"))
    thigh, shank = k - h, a - k
    ang = np.degrees(np.arctan2(thigh[:, 0] * shank[:, 1] - thigh[:, 1] * shank[:, 0], np.sum(thigh * shank, -1)))
    # thigh goes down; a knee pushed medially makes the shank turn back laterally
    return ang


def pelvic_obliquity(X: np.ndarray, fwd: np.ndarray) -> np.ndarray:
    """Tilt of the hip line from the front (degrees, + = left hip higher)."""
    d = X[:, IDX["l_hip"]] - X[:, IDX["r_hip"]]
    left = np.cross(UP, fwd)
    return np.degrees(np.arctan2(d @ UP, np.abs(d @ left)))


def trunk_lean(X: np.ndarray, fwd: np.ndarray) -> tuple[np.ndarray, np.ndarray]:
    """Trunk lean forward (+) and sideways to the left (+), degrees from vertical."""
    mid_sh = (X[:, IDX["l_shoulder"]] + X[:, IDX["r_shoulder"]]) / 2
    v = mid_sh - pelvis(X)
    left = np.cross(UP, fwd)
    return np.degrees(np.arctan2(v @ fwd, v @ UP)), np.degrees(np.arctan2(v @ left, v @ UP))


def foot_angle(X: np.ndarray, side: str, fwd: np.ndarray) -> np.ndarray:
    """Foot angle on the floor relative to the walking line (+ = toes out, - = toes in)."""
    f = X[:, IDX[f"{side}_big_toe"]] - X[:, IDX[f"{side}_heel"]]
    left = np.cross(UP, fwd)
    lat = f @ left if side == "l" else -(f @ left)
    return np.degrees(np.arctan2(lat, f @ fwd))


def foot_pitch(X: np.ndarray, side: str) -> np.ndarray:
    """Foot angle to the floor: + = toes higher than heel."""
    f = X[:, IDX[f"{side}_big_toe"]] - X[:, IDX[f"{side}_heel"]]
    return np.degrees(np.arctan2(f[:, 2], np.linalg.norm(f[:, :2], axis=-1)))


def compute(X: np.ndarray, fps: float, ev: Events, belt_speed: float | None = None) -> dict:
    """All measurements. Returns {'metrics': [...], 'strides': {...}, 'curves': {...}}."""
    T = len(X)
    P = pelvis(X)
    passes = ev.passes
    out: list[Metric] = []
    hs = {s: [i for i in ev.hs[s] if _pass_of(i, passes)] for s in "lr"}
    to = {s: list(ev.to[s]) for s in "lr"}

    # ---- strides per side: consecutive heel strikes in the same pass
    strides = {"l": [], "r": []}
    for s in "lr":
        for a, b in zip(hs[s], hs[s][1:]):
            pa, pb = _pass_of(a, passes), _pass_of(b, passes)
            if pa is None or pa is not pb:
                continue
            dur = (b - a) / fps
            if not (0.6 <= dur <= 2.5):
                continue
            tos = [x for x in to[s] if a < x < b]
            other = "r" if s == "l" else "l"
            opp_hs = [x for x in hs[other] if a < x < b]
            opp_to = [x for x in to[other] if a < x < b]
            heel_a, heel_b = X[a, IDX[f"{s}_heel"]], X[b, IDX[f"{s}_heel"]]
            if pa.treadmill:
                if belt_speed is None:
                    length = None
                else:
                    length = float((heel_b - heel_a) @ pa.forward + belt_speed * dur)
            else:
                length = float((heel_b - heel_a) @ pa.forward)
            st = {"start": a, "end": b, "time": dur, "length": length, "pass": passes.index(pa),
                  "stance_pct": ((tos[0] - a) / (b - a) * 100) if tos else None}
            if opp_to and opp_hs and tos:
                ds1 = (opp_to[0] - a) / (b - a) * 100
                ds2 = (tos[0] - opp_hs[0]) / (b - a) * 100 if tos[0] > opp_hs[0] else None
                st["double_support_pct"] = ds1 + ds2 if ds2 is not None and ds1 > 0 else None
            strides[s].append(st)

    # ---- steps: heel strike of one foot to the next heel strike of the other foot
    allhs = sorted([(i, "l") for i in hs["l"]] + [(i, "r") for i in hs["r"]])
    steps = []
    for (a, sa), (b, sb) in zip(allhs, allhs[1:]):
        pa, pb = _pass_of(a, passes), _pass_of(b, passes)
        if sa == sb or pa is None or pa is not pb or not (0.3 <= (b - a) / fps <= 1.25):
            continue
        ha, hb = X[a, IDX[f"{sa}_heel"]], X[b, IDX[f"{sb}_heel"]]
        d = hb - ha
        if pa.treadmill and belt_speed is None:
            length = None
        else:
            length = float(d @ pa.forward + ((belt_speed or 0) * (b - a) / fps if pa.treadmill else 0.0))
        width = float(abs(d @ pa.left))
        steps.append({"start": a, "end": b, "side": sb, "time": (b - a) / fps, "length": length, "width": width})

    def side_vals(key, src):
        return {s: [x[key] for x in src[s] if x.get(key) is not None] for s in "lr"}

    # Walking speed
    sp = []
    for p in passes:
        if p.treadmill:
            continue
        idx = [i for s in "lr" for i in hs[s] if p.start <= i < p.end]
        if len(idx) >= 2:
            i0, i1 = min(idx), max(idx)
            sp.append(float((P[i1] - P[i0]) @ p.forward / ((i1 - i0) / fps)))
    m = Metric("speed", "Walking speed", "m/s", help="How fast the person walks (metres per second).")
    if sp:
        m.value, m.spread, m.n = float(np.mean(sp)), float(np.std(sp)), len(sp)
    elif belt_speed:
        m.value, m.n = belt_speed, 1
        m.help += " Taken from the treadmill setting."
    out.append(m)

    # Cadence
    m = Metric("cadence", "Cadence (steps per minute)", "steps/min", help="How many steps the person takes in one minute.")
    st_times = [x["time"] for x in steps]
    if st_times:
        m.value = 60.0 / float(np.mean(st_times))
        m.n = len(st_times)
        m.spread = float(np.std([60.0 / t for t in st_times]))
    out.append(m)

    for key, mid, name, unit, help_ in [
        ("length", "step_length", "Step length", "m", "Distance from one heel to the other heel when it lands."),
        ("width", "step_width", "Step width", "m", "Sideways distance between the feet (how wide the walk is)."),
    ]:
        vals = {s: [x[key] for x in steps if x["side"] == s and x[key] is not None] for s in "lr"}
        m = Metric(mid, name, unit, help=help_)
        allv = vals["l"] + vals["r"]
        if allv:
            m.value, m.spread, m.n = float(np.mean(allv)), float(np.std(allv)), len(allv)
            m.L = _mean(vals["l"])[0]
            m.R = _mean(vals["r"])[0]
            if key == "length":
                m.symmetry_pct = symmetry(m.L, m.R)
        out.append(m)

    for key, mid, name, unit, help_ in [
        ("length", "stride_length", "Stride length", "m", "Distance covered in two steps (same heel to same heel)."),
        ("time", "stride_time", "Stride time", "s", "Time for two steps."),
        ("stance_pct", "stance_pct", "Stance time (foot on the ground)", "% of stride", "Share of each stride that the foot is on the ground."),
        ("double_support_pct", "double_support_pct", "Both feet on the ground", "% of stride",
         "Share of each stride with both feet down. Higher can mean more caution."),
    ]:
        v = side_vals(key, strides)
        m = Metric(mid, name, unit, help=help_)
        allv = v["l"] + v["r"]
        if allv:
            m.value, m.spread, m.n = float(np.mean(allv)), float(np.std(allv)), len(allv)
            m.L, m.R = _mean(v["l"])[0], _mean(v["r"])[0]
            m.symmetry_pct = symmetry(m.L, m.R)
        out.append(m)
        if mid == "stance_pct" and allv:
            out.append(Metric("swing_pct", "Swing time (foot in the air)", "% of stride", value=100 - m.value,
                              L=None if m.L is None else 100 - m.L, R=None if m.R is None else 100 - m.R, n=m.n,
                              help="Share of each stride that the foot is moving through the air."))

    # Stride-time variability
    st = [x["time"] for s in "lr" for x in strides[s]]
    m = Metric("stride_time_cv", "Steadiness of stride timing (variability)", "%",
               help="How much stride time changes from stride to stride (coefficient of variation). Lower is steadier.")
    if len(st) >= 4:
        m.value, m.n = float(np.std(st) / np.mean(st) * 100), len(st)
    out.append(m)

    # ---- angles per stride
    curves = {}
    fwd_of = np.zeros((T, 3))
    for p in passes:
        fwd_of[p.start:p.end] = p.forward
    have = np.linalg.norm(fwd_of, axis=-1) > 0
    if have.any():
        fwd_of[~have] = fwd_of[have][0]
    else:
        fwd_of[:] = [1, 0, 0]

    def rowwise(fn, *args):
        """Angle function that needs the walking direction, evaluated frame by frame per pass."""
        res = np.full(T, np.nan)
        for p in passes or [Pass(0, T, fwd_of[0])]:
            res[p.start:p.end] = fn(X[p.start:p.end], *args, p.forward) if args else fn(X[p.start:p.end], p.forward)
        return res

    kf = {s: knee_flexion(X, s) for s in "lr"}
    hf = {s: rowwise(hip_flexion, s) for s in "lr"}
    aa = {s: ankle_angle(X, s) for s in "lr"}
    kfr = {s: rowwise(knee_frontal, s) for s in "lr"}
    fa = {s: rowwise(foot_angle, s) for s in "lr"}
    fp = {s: foot_pitch(X, s) for s in "lr"}
    obl = rowwise(pelvic_obliquity)
    lean_f = rowwise(lambda Xs, f: trunk_lean(Xs, f)[0])
    lean_s = rowwise(lambda Xs, f: trunk_lean(Xs, f)[1])

    def per_stride(sig, s, fn, part=None):
        vals = []
        for x in strides[s]:
            a, b = x["start"], x["end"]
            if part == "stance" and x.get("stance_pct"):
                b = a + int((b - a) * x["stance_pct"] / 100)
            elif part == "midstance" and x.get("stance_pct"):
                L = (b - a) * x["stance_pct"] / 100
                a, b = a + int(L * 0.2), a + int(L * 0.6) + 1
            seg = sig[a:b]
            seg = seg[np.isfinite(seg)]
            if len(seg) >= 3:
                vals.append(fn(seg))
        return vals

    def add(mid, name, unit, sig, fn, part=None, tier="core", help_="", flip_r=False):
        m = Metric(mid, name, unit, tier=tier, help=help_)
        v = {s: per_stride(sig[s] if isinstance(sig, dict) else (sig if s == "l" or not flip_r else -sig), s, fn, part) for s in "lr"}
        allv = v["l"] + v["r"]
        if allv:
            m.value, m.spread, m.n = float(np.mean(allv)), float(np.std(allv)), len(allv)
            m.L, m.R = _mean(v["l"])[0], _mean(v["r"])[0]
            m.symmetry_pct = symmetry(m.L, m.R) if (m.L or 0) * (m.R or 0) > 0 else None
        out.append(m)

    add("knee_rom", "Knee bend range while walking", "°", kf, lambda s: float(np.max(s) - np.min(s)),
        help_="How much the knee bends and straightens over one stride (range of motion).")
    add("knee_peak_swing", "Highest knee bend (leg swinging)", "°", kf, lambda s: float(np.max(s)),
        help_="The most the knee bends while the leg swings forward.")
    add("knee_at_contact", "Knee bend when the heel lands", "°", kf, lambda s: float(s[0]),
        help_="Knee angle at heel strike. Close to straight is usual.")
    add("hip_rom", "Hip swing range", "°", hf, lambda s: float(np.max(s) - np.min(s)),
        help_="How far the thigh swings forward and back over one stride.")
    add("ankle_rom", "Ankle range while walking", "°", aa, lambda s: float(np.max(s) - np.min(s)), tier="experimental",
        help_="How much the foot moves up and down at the ankle. Depends on few foot points.")
    add("knee_frontal_stance", "Knock-knee (+) / bow-leg (-) while on the leg", "°", kfr, lambda s: float(np.mean(s)),
        part="stance", tier="experimental",
        help_="Seen from the front: + means the knee goes inward (knock-knee, valgus), - outward (bow-leg, varus).")
    add("foot_angle", "Foot angle (toe-out + / toe-in -)", "°", fa, lambda s: float(np.median(s)), part="midstance",
        tier="experimental", help_="Angle between the foot and the walking line while the foot is flat on the ground.")
    # pelvis drop: during left stance the right hip should not drop much (obliquity + = left higher)
    add("pelvic_drop", "Hip drop on the other side", "°", {"l": obl, "r": -obl}, lambda s: float(np.max(s)), part="stance",
        tier="experimental",
        help_="While standing on one leg, how far the other hip drops. A large drop can point to weak hip muscles (Trendelenburg sign).")
    add("trunk_side_lean", "Trunk lean to the standing side", "°", {"l": lean_s, "r": -lean_s}, lambda s: float(np.mean(s)),
        part="stance", tier="experimental", help_="Sideways lean of the upper body toward the standing leg.")

    m = Metric("trunk_forward_lean", "Trunk forward lean", "°", tier="experimental",
               help="How far the upper body leans forward on average while walking.")
    v = lean_f[np.isfinite(lean_f)]
    if len(v):
        m.value, m.n = float(np.median(v)), 1
    out.append(m)

    # foot strike: toes higher than the heel at landing = heel first
    m = Metric("heel_first_pct", "Heel lands first", "% of steps", tier="experimental",
               help="Share of steps where the heel touches down before the front of the foot.")
    pitches = [fp[s][i] for s in "lr" for i in hs[s] if np.isfinite(fp[s][i])]
    if pitches:
        m.value, m.n = float(np.mean(np.array(pitches) > 3.0) * 100), len(pitches)
        m.extra["foot_pitch_at_contact_deg"] = round(float(np.mean(pitches)), 1)
    out.append(m)

    # gait-cycle curves (0-100 %) for charts
    def cycle(sig, s, n=51):
        rows = []
        for x in strides[s]:
            seg = sig[x["start"]:x["end"] + 1]
            if np.isfinite(seg).mean() < 0.8:
                continue
            xs = np.linspace(0, 1, len(seg))
            ok = np.isfinite(seg)
            rows.append(np.interp(np.linspace(0, 1, n), xs[ok], seg[ok]))
        if not rows:
            return None
        R = np.array(rows)
        return {"mean": np.round(R.mean(0), 2).tolist(), "sd": np.round(R.std(0), 2).tolist(), "n": len(rows)}

    for key, sig in (("knee_flexion", kf), ("hip_flexion", hf), ("ankle_angle", aa)):
        curves[key] = {s: cycle(sig[s], s) for s in "lr"}

    return {"metrics": [x.as_dict() for x in out],
            "strides": strides, "steps": steps,
            "passes": [{"start": p.start, "end": p.end, "forward": np.round(p.forward, 3).tolist(), "treadmill": p.treadmill}
                       for p in passes],
            "curves": curves}


def metric(result: dict, mid: str) -> dict | None:
    for m in result["metrics"]:
        if m["id"] == mid:
            return m
    return None


def leg_length_check(X: np.ndarray) -> dict:
    """Bone lengths should stay the same over time and match left vs right (no ground truth needed)."""
    out = {}
    for seg, (a, b) in {"thigh": ("hip", "knee"), "shank": ("knee", "ankle")}.items():
        for s in "lr":
            L = np.linalg.norm(X[:, IDX[f"{s}_{a}"]] - X[:, IDX[f"{s}_{b}"]], axis=-1)
            L = L[np.isfinite(L)]
            if len(L):
                out[f"{s}_{seg}"] = {"mean_m": round(float(np.mean(L)), 3), "cv_pct": round(float(np.std(L) / np.mean(L) * 100), 2)}
    for seg in ("thigh", "shank"):
        if f"l_{seg}" in out and f"r_{seg}" in out:
            a, b = out[f"l_{seg}"]["mean_m"], out[f"r_{seg}"]["mean_m"]
            out[f"{seg}_lr_diff_pct"] = round(abs(a - b) / ((a + b) / 2) * 100, 2)
    return out


__all__ = ["compute", "metric", "leg_length_check", "symmetry", "knee_flexion", "math"]
