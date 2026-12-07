"""Where each camera is: lens (intrinsics) and position (extrinsics).

World coordinates are in metres with Z pointing up and the floor at Z = 0
(when a floor board is used).  Rotation ``R`` and translation ``t`` map a
world point X to the camera: x_cam = R @ X + t  (the OpenCV convention).
"""

from __future__ import annotations

import json
import math
import xml.etree.ElementTree as ET
from dataclasses import dataclass, field
from pathlib import Path

import cv2
import numpy as np


@dataclass
class Camera:
    name: str
    K: np.ndarray                      # 3x3 lens matrix (focal length + centre), pixels
    dist: np.ndarray                   # lens distortion (k1, k2, p1, p2[, k3])
    R: np.ndarray                      # 3x3 rotation world -> camera
    t: np.ndarray                      # 3 translation world -> camera (metres)
    size: tuple[int, int]              # image width, height in pixels
    error_px: float | None = None      # how well the calibration fitted (pixels)
    source: str = ""

    @property
    def P(self) -> np.ndarray:
        """3x4 projection matrix for undistorted pixel coordinates."""
        return self.K @ np.hstack([self.R, self.t.reshape(3, 1)])

    @property
    def center(self) -> np.ndarray:
        """Camera position in world coordinates."""
        return -self.R.T @ self.t

    def project(self, X: np.ndarray, distort: bool = True) -> np.ndarray:
        """World points (..., 3) -> pixel coordinates (..., 2)."""
        X = np.asarray(X, dtype=float)
        shp = X.shape[:-1]
        pts = X.reshape(-1, 3)
        rvec, _ = cv2.Rodrigues(self.R)
        d = self.dist if distort else np.zeros(4)
        uv, _ = cv2.projectPoints(pts, rvec, self.t.astype(float), self.K.astype(float), d.astype(float))
        return uv.reshape(*shp, 2)

    def undistort_px(self, uv: np.ndarray) -> np.ndarray:
        """Remove lens distortion from pixel coordinates (..., 2), keeping pixel units."""
        uv = np.asarray(uv, dtype=float)
        if not np.any(self.dist):
            return uv
        shp = uv.shape
        flat = uv.reshape(-1, 1, 2)
        good = np.all(np.isfinite(flat), axis=-1).ravel()
        out = np.full_like(flat, np.nan)
        if good.any():
            out[good] = cv2.undistortPoints(flat[good], self.K, self.dist, P=self.K)
        return out.reshape(shp)

    def scaled_to(self, width: int, height: int) -> "Camera":
        """Same camera for a video of another resolution (same shape of picture)."""
        sw, sh = width / self.size[0], height / self.size[1]
        K = self.K.copy()
        K[0, :] *= sw
        K[1, :] *= sh
        return Camera(self.name, K, self.dist.copy(), self.R.copy(), self.t.copy(), (width, height),
                      self.error_px, self.source)

    def to_dict(self) -> dict:
        return {"name": self.name, "K": self.K.tolist(), "dist": self.dist.tolist(), "R": self.R.tolist(),
                "t": self.t.tolist(), "size": list(self.size), "error_px": self.error_px, "source": self.source}

    @staticmethod
    def from_dict(d: dict) -> "Camera":
        return Camera(d["name"], np.array(d["K"], float), np.array(d["dist"], float), np.array(d["R"], float),
                      np.array(d["t"], float), tuple(d["size"]), d.get("error_px"), d.get("source", ""))


def save_cameras(cams: list[Camera], path: str | Path) -> None:
    Path(path).write_text(json.dumps({"cameras": [c.to_dict() for c in cams]}, indent=1))


def load_cameras(path: str | Path) -> list[Camera]:
    path = Path(path)
    if path.suffix == ".txt" or path.name.endswith(".qca.txt"):
        return read_qualisys(path)
    return [Camera.from_dict(d) for d in json.loads(path.read_text())["cameras"]]


# ---------------------------------------------------------------- Qualisys import
def read_qualisys(path: str | Path) -> list[Camera]:
    """Read a Qualisys .qca.txt calibration (used by the Pose2Sim sample data)."""
    root = ET.parse(path).getroot()
    cams = []
    rx = np.array([[1, 0, 0], [0, -1, 0], [0, 0, -1]], float)  # Qualisys camera axes -> OpenCV camera axes
    for cam in root.findall("cameras/camera"):
        fov = cam.find("fov_video").attrib
        w = float(fov["right"]) - float(fov["left"]) + 1
        h = float(fov["bottom"]) - float(fov["top"]) + 1
        i = cam.find("intrinsic").attrib
        fu, fv = float(i["focalLengthU"]) / 64, float(i["focalLengthV"]) / 64
        cu = float(i["centerPointU"]) / 64 - float(fov["left"])
        cv_ = float(i["centerPointV"]) / 64 - float(fov["top"])
        dist = np.array([float(i["radialDistortion1"]), float(i["radialDistortion2"]),
                         float(i["tangentalDistortion1"]), float(i["tangentalDistortion2"])]) / 64
        tr = cam.find("transform").attrib
        Rq = np.array([[float(tr[f"r{a}{b}"]) for b in "123"] for a in "123"])
        Tq = np.array([float(tr["x"]), float(tr["y"]), float(tr["z"])]) / 1000.0
        # Qualisys stores the camera position Tq in the world and a rotation whose
        # columns are listed row by row; this gives world -> camera, then flip camera axes.
        R = rx @ Rq
        t = rx @ (-Rq @ Tq)
        K = np.array([[fu, 0, cu], [0, fv, cv_], [0, 0, 1]])
        cams.append(Camera(cam.attrib["serial"], K, dist, R, t, (int(w), int(h)),
                           float(cam.attrib.get("avg-residual", "nan")), "qualisys"))
    cams.sort(key=lambda c: c.name)
    return cams


# ---------------------------------------------------------------- calibration board
@dataclass
class BoardSpec:
    """A ChArUco board (chessboard with small square codes) printed on paper."""
    cols: int = 5
    rows: int = 4
    square_m: float = 0.10          # side of one chessboard square, metres
    marker_m: float = 0.075         # side of the code inside a white square, metres
    dictionary: str = "DICT_4X4_50"
    extra: dict = field(default_factory=dict)

    def board(self):
        d = cv2.aruco.getPredefinedDictionary(getattr(cv2.aruco, self.dictionary))
        return cv2.aruco.CharucoBoard((self.cols, self.rows), self.square_m, self.marker_m, d)

    @property
    def width_m(self) -> float:
        return self.cols * self.square_m

    @property
    def height_m(self) -> float:
        return self.rows * self.square_m


DEFAULT_BOARD = BoardSpec()


def board_image(spec: BoardSpec = DEFAULT_BOARD, dpi: int = 150, margin_mm: float = 10) -> np.ndarray:
    """The board as a picture at true size (for printing)."""
    px_per_m = dpi / 0.0254
    w = int(round(spec.width_m * px_per_m))
    h = int(round(spec.height_m * px_per_m))
    m = int(round(margin_mm / 1000 * px_per_m))
    img = spec.board().generateImage((w, h), marginSize=0, borderBits=1)
    return cv2.copyMakeBorder(img, m, m, m, m, cv2.BORDER_CONSTANT, value=255)


def detect_board(image: np.ndarray, spec: BoardSpec = DEFAULT_BOARD):
    """Find the board corners in a photo. Returns (object_points Nx3, image_points Nx2) or None."""
    gray = image if image.ndim == 2 else cv2.cvtColor(image, cv2.COLOR_BGR2GRAY)
    board = spec.board()
    params = cv2.aruco.DetectorParameters()
    params.cornerRefinementMethod = cv2.aruco.CORNER_REFINE_SUBPIX
    det = cv2.aruco.CharucoDetector(board, detectorParams=params)
    ch_corners, ch_ids, _, _ = det.detectBoard(gray)
    if ch_ids is None or len(ch_ids) < 6:
        return None
    obj, img = board.matchImagePoints(ch_corners, ch_ids)
    if obj is None or len(obj) < 6:
        return None
    return obj.reshape(-1, 3).astype(np.float64), img.reshape(-1, 2).astype(np.float64)


def guess_K(width: int, height: int, hfov_deg: float = 66.0) -> np.ndarray:
    """A typical phone main camera: about 66 degrees across the long side of the picture."""
    f = (max(width, height) / 2) / math.tan(math.radians(hfov_deg) / 2)
    return np.array([[f, 0, width / 2], [0, f, height / 2], [0, 0, 1]], float)


def calibrate_intrinsics(images: list[np.ndarray], spec: BoardSpec = DEFAULT_BOARD):
    """Lens calibration from several photos of the board (optional, improves accuracy)."""
    objs, imgs, size = [], [], None
    for im in images:
        size = (im.shape[1], im.shape[0])
        r = detect_board(im, spec)
        if r is not None and len(r[0]) >= 8:
            objs.append(r[0].astype(np.float32))
            imgs.append(r[1].astype(np.float32))
    if len(objs) < 3:
        raise ValueError("Need at least 3 clear photos of the board to measure the lens.")
    err, K, dist, _, _ = cv2.calibrateCamera(objs, imgs, size, None, None,
                                             flags=cv2.CALIB_FIX_K3)
    return K, dist.ravel()[:5], float(err)


def camera_from_board(name: str, image: np.ndarray, spec: BoardSpec = DEFAULT_BOARD,
                      K: np.ndarray | None = None, dist: np.ndarray | None = None,
                      upright: bool = True) -> Camera:
    """Place one camera using one picture of the calibration board.

    upright=True (default): the board stands upright on the floor facing the phones.
      World: X along the board, Z up (the board's vertical), Y away from the cameras.
      The exact floor height is found later from the patient's feet (``level_to_floor``).
    upright=False: the board lies flat on the floor; Z is made to point up.
    If the lens is not known, the focal length is estimated from the same picture.
    """
    h, w = image.shape[:2]
    found = detect_board(image, spec)
    if found is None:
        raise ValueError(f"{name}: the calibration board was not found in the picture.")
    obj, img = found
    source = "board"
    if K is None:
        K0 = guess_K(w, h)
        flags = (cv2.CALIB_USE_INTRINSIC_GUESS | cv2.CALIB_FIX_PRINCIPAL_POINT | cv2.CALIB_FIX_ASPECT_RATIO
                 | cv2.CALIB_ZERO_TANGENT_DIST | cv2.CALIB_FIX_K1 | cv2.CALIB_FIX_K2 | cv2.CALIB_FIX_K3)
        try:
            _, K1, _, _, _ = cv2.calibrateCamera([obj.astype(np.float32)], [img.astype(np.float32)], (w, h),
                                                 K0.copy(), np.zeros(5), flags=flags)
            f_ratio = K1[0, 0] / K0[0, 0]
            K = K1 if 0.6 < f_ratio < 1.6 else K0      # keep the typical value if the estimate is not sensible
            source = "board (lens estimated)" if K is K1 else "board (typical lens)"
        except cv2.error:
            K = K0
            source = "board (typical lens)"
        dist = np.zeros(5)
    if dist is None:
        dist = np.zeros(5)
    ok, rvec, tvec = cv2.solvePnP(obj, img, K, dist, flags=cv2.SOLVEPNP_ITERATIVE)
    if not ok:
        raise ValueError(f"{name}: could not work out where the camera is.")
    Rb, _ = cv2.Rodrigues(rvec)
    t = tvec.ravel()
    # Board coordinates (OpenCV): x along the board, y down the board, z into the board.
    if upright:
        A = np.array([[1.0, 0, 0], [0, 0, 1], [0, -1, 0]])    # world = A @ board: Z up = -y
        R = Rb @ A.T
    else:
        R = Rb
        if (-R.T @ t)[2] < 0:
            R = R @ np.diag([1.0, -1.0, -1.0])
    proj, _ = cv2.projectPoints(obj, rvec, tvec, K, dist)
    err = float(np.sqrt(np.mean(np.sum((proj.reshape(-1, 2) - img) ** 2, axis=1))))
    return Camera(name, K, np.asarray(dist, float), R, t, (w, h), err, source)


def transform_cameras(cams: list[Camera], Rw: np.ndarray, tw: np.ndarray) -> list[Camera]:
    """Move the world: new_X = Rw @ X + tw. Cameras are updated so they see the same thing."""
    out = []
    for c in cams:
        R = c.R @ Rw.T
        t = c.t - R @ tw
        out.append(Camera(c.name, c.K.copy(), c.dist.copy(), R, t, c.size, c.error_px, c.source))
    return out


def _rot_to_z(n: np.ndarray) -> np.ndarray:
    """Rotation that turns unit vector n into +Z."""
    up0 = np.array([0, 0, 1.0])
    v = np.cross(n, up0)
    s_, c_ = np.linalg.norm(v), float(n @ up0)
    if s_ < 1e-9:
        return np.eye(3) if c_ > 0 else np.diag([1.0, -1.0, -1.0])
    vx = np.array([[0, -v[2], v[1]], [v[2], 0, -v[0]], [-v[1], v[0], 0]])
    return np.eye(3) + vx + vx @ vx * ((1 - c_) / s_ ** 2)


def body_up(X: np.ndarray) -> np.ndarray | None:
    """Average direction from the feet to the shoulders: people stand and walk upright."""
    import warnings

    from .skeleton import IDX
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", RuntimeWarning)
        feet = np.nanmean(X[:, [IDX["l_ankle"], IDX["r_ankle"]]], axis=1)
        sh = np.nanmean(X[:, [IDX["l_shoulder"], IDX["r_shoulder"]]], axis=1)
    v = sh - feet
    v = v[np.isfinite(v).all(-1)]
    if len(v) < 10:
        return None
    m = np.median(v / np.linalg.norm(v, axis=-1, keepdims=True), axis=0)
    return m / np.linalg.norm(m)


def level_to_floor(X: np.ndarray, foot_idx: list[int]) -> tuple[np.ndarray, np.ndarray, dict]:
    """Make the floor Z = 0 with Z pointing up. Returns (Rw, tw, info) for new_X = Rw @ X + tw.

    1. "Up" is first taken from the body (feet -> shoulders), which works whatever way the board lay.
    2. If the feet touched the floor at enough places, a plane is fitted to the lowest foot points
       and used instead (more exact), as long as it agrees with the body.
    3. The floor height is the level of the lowest foot points.
    """
    up = body_up(X)
    if up is None:
        up = np.array([0, 0, 1.0])
    R1 = _rot_to_z(up)
    Y = X @ R1.T
    pts = Y[:, foot_idx].reshape(-1, 3)
    pts = pts[np.isfinite(pts).all(-1)]
    info = {"ok": True, "method": "body", "body_tilt_deg": round(float(np.degrees(np.arccos(np.clip(up[2], -1, 1)))), 1)}
    if len(pts) < 30:
        return R1, np.zeros(3), {"ok": False, "reason": "not enough foot points"}
    low = pts[pts[:, 2] <= np.percentile(pts[:, 2], 30)]
    Rw = R1
    c = low.mean(0)
    sv = np.linalg.svd(low - c, compute_uv=False) / np.sqrt(len(low))
    if sv[1] >= 0.08:
        rng = np.random.default_rng(0)
        best = None
        for _ in range(200):
            s3 = low[rng.choice(len(low), 3, replace=False)]
            n = np.cross(s3[1] - s3[0], s3[2] - s3[0])
            if np.linalg.norm(n) < 1e-9:
                continue
            n /= np.linalg.norm(n)
            n = n if n[2] > 0 else -n
            if n[2] < 0.94:                     # must agree with the body within ~20 degrees
                continue
            inl = np.abs((low - s3[0]) @ n) < 0.02
            if best is None or inl.sum() > best[1].sum():
                best = (n, inl)
        if best is not None and best[1].sum() > 0.5 * len(low):
            P = low[best[1]]
            _, _, vt = np.linalg.svd(P - P.mean(0))
            n = vt[-1] if vt[-1][2] > 0 else -vt[-1]
            Rw = _rot_to_z(n) @ R1
            info.update({"method": "floor plane from feet", "plane_vs_body_deg": round(float(np.degrees(np.arccos(np.clip(n[2], -1, 1)))), 1),
                         "residual_mm": round(float(np.std((P - P.mean(0)) @ n) * 1000), 1)})
    Z = (X @ Rw.T)[:, foot_idx, 2].ravel()
    Z = Z[np.isfinite(Z)]
    tw = np.array([0, 0, -float(np.percentile(Z, 5))])
    up0 = np.array([0, 0, 1.0])
    info["tilt_deg"] = round(float(np.degrees(np.arccos(np.clip((Rw.T @ up0) @ up0, -1, 1)))), 1)
    return Rw, tw, info


def baseline_report(cams: list[Camera]) -> dict:
    """Distances and angles between cameras: a quick sanity check of the set-up."""
    out = {}
    for i in range(len(cams)):
        for j in range(i + 1, len(cams)):
            a, b = cams[i], cams[j]
            dist = float(np.linalg.norm(a.center - b.center))
            za, zb = a.R[2], b.R[2]       # viewing directions in world coordinates
            ang = math.degrees(math.acos(float(np.clip(np.dot(za, zb), -1, 1))))
            out[f"{a.name}-{b.name}"] = {"distance_m": round(dist, 3), "angle_deg": round(ang, 1)}
    return out


def refine_with_body(cams: list[Camera], kps: list[np.ndarray], min_conf: float = 0.6, max_frames: int = 400,
                     fix_first: bool = True) -> tuple[list[Camera], dict]:
    """Fine-tune cameras using the body points both cameras see (bundle adjustment).

    Board photos give real-world scale and the floor, but phone lenses and small board photos
    are never perfect.  Thousands of body points seen at the same moment by both phones tell us
    how the cameras really relate.  We adjust each camera's focal length and the position/turn of
    every camera except the first, keeping the distance between the cameras (the real-world scale).
    """
    from scipy.optimize import least_squares

    from .triangulate import _dlt

    V = len(cams)
    T = min(len(k) for k in kps)
    stride = max(1, T // max_frames)
    frames = np.arange(0, T, stride)
    uv = np.stack([cams[v].undistort_px(kps[v][frames, :, :2]) for v in range(V)], axis=2)  # (F,J,V,2)
    conf = np.stack([kps[v][frames, :, 2] for v in range(V)], axis=2)
    ok = (conf >= min_conf).all(-1) & np.isfinite(uv).all((-1, -2))
    fi, ji = np.nonzero(ok)
    if len(fi) < 60:
        return cams, {"ok": False, "reason": "not enough body points seen by both cameras"}
    obs = uv[fi, ji]                                  # (N,V,2)
    w0 = np.ones(len(fi))
    base = cams[1].center - cams[0].center
    scale = float(np.linalg.norm(base))

    def unpack(p):
        out = []
        k = 0
        for v, c in enumerate(cams):
            f = c.K[0, 0] * np.exp(p[k])
            k += 1
            K = c.K.copy()
            K[0, 0] = f
            K[1, 1] = f * c.K[1, 1] / c.K[0, 0]
            if v == 0 and fix_first:
                R, t = c.R, c.t
            else:
                dr = p[k:k + 3]
                dc = p[k + 3:k + 6]
                k += 6
                R = cv2.Rodrigues(dr)[0] @ c.R
                C = c.center + dc
                t = -R @ C
            out.append(Camera(c.name, K, np.zeros(5), R, t, c.size, c.error_px, c.source))
        # keep the real-world scale: distance between camera 0 and 1 as measured by the board
        if V >= 2:
            c0, c1 = out[0].center, out[1].center
            s = scale / max(np.linalg.norm(c1 - c0), 1e-9)
            for v in range(1, V):
                C = c0 + (out[v].center - c0) * s
                out[v] = Camera(out[v].name, out[v].K, out[v].dist, out[v].R, -out[v].R @ C, out[v].size, out[v].error_px, out[v].source)
        return out

    # bones: thigh and shin must keep their length over time (a stretched solution is wrong)
    from .skeleton import IDX as _IDX
    segs = [(_IDX[f"{s}_{a}"], _IDX[f"{s}_{b}"]) for s in "lr" for a, b in (("hip", "knee"), ("knee", "ankle"))]
    full_uv = uv
    seg_frames = [np.nonzero(ok[:, a] & ok[:, b])[0] for a, b in segs]
    n_pts = len(fi)

    def resid(p):
        cs = unpack(p)
        P = np.stack([c.P for c in cs])
        X = _dlt(P, obs, np.ones(obs.shape[:2]))
        Xh = np.concatenate([X, np.ones((len(X), 1))], -1)
        q = np.einsum("vij,nj->nvi", P, Xh)
        q = q[..., :2] / q[..., 2:3]
        r = [((q - obs) * w0[:, None, None]).ravel()]
        # bone-length steadiness, expressed so 1 % length change ~ 1 pixel of error
        for (a, b), fr in zip(segs, seg_frames):
            if len(fr) < 10:
                continue
            Xa = _dlt(P, full_uv[fr, a], np.ones((len(fr), V)))
            Xb = _dlt(P, full_uv[fr, b], np.ones((len(fr), V)))
            L = np.linalg.norm(Xa - Xb, axis=-1)
            r.append((L / np.median(L) - 1) * 100.0)
        # lens prior: focal length stays near the starting value (10 % ~ as costly as all points 3 px off)
        f_dev = p[[sum(1 + (6 if (k > 0 or not fix_first) else 0) for k in range(v)) for v in range(V)]]
        r.append(f_dev / 0.10 * 3.0 * np.sqrt(n_pts))
        return np.concatenate(r)

    n_par = V + 6 * (V - (1 if fix_first else 0))
    p0 = np.zeros(n_par)
    def reproj_px(p):
        return float(np.median(np.linalg.norm(resid(p)[:n_pts * V * 2].reshape(-1, 2), axis=1)))

    before = reproj_px(p0)
    sol = least_squares(resid, p0, loss="huber", f_scale=5.0, max_nfev=300)
    after = reproj_px(sol.x)
    if not np.isfinite(after) or after > before:
        return cams, {"ok": False, "before_px": round(float(before), 2), "after_px": round(float(after), 2)}
    new = unpack(sol.x)
    # keep each camera's lens distortion: points were undistorted with the old values
    for c_new, c_old in zip(new, cams):
        c_new.dist = c_old.dist.copy()
        c_new.source = c_old.source + " + refined from body"
    info = {"ok": True, "before_px": round(float(before), 2), "after_px": round(float(after), 2), "points": int(len(fi)),
            "focal_change_pct": [round((c.K[0, 0] / o.K[0, 0] - 1) * 100, 1) for c, o in zip(new, cams)]}
    return new, info
