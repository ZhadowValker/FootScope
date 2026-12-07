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
                      K: np.ndarray | None = None, dist: np.ndarray | None = None) -> Camera:
    """Place one camera using one picture of the board lying flat on the floor.

    If the lens is not known, the focal length is estimated from the same picture
    (the board must be seen at an angle, which it is when it lies on the floor).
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
    R, _ = cv2.Rodrigues(rvec)
    t = tvec.ravel()
    # Board coordinates: X along the board, Y along the board, Z = X x Y.
    # Make Z point up (towards the camera side of the floor).
    if (-R.T @ t)[2] < 0:
        flip = np.diag([1.0, -1.0, -1.0])
        R = R @ flip
    proj, _ = cv2.projectPoints(obj, cv2.Rodrigues(R)[0], t, K, dist)
    err = float(np.sqrt(np.mean(np.sum((proj.reshape(-1, 2) - img) ** 2, axis=1))))
    return Camera(name, K, np.asarray(dist, float), R, t, (w, h), err, source)


def baseline_report(cams: list[Camera]) -> dict:
    """Distances and angles between cameras: a quick sanity check of the set-up."""
    out = {}
    for i in range(len(cams)):
        for j in range(i + 1, len(cams)):
            a, b = cams[i], cams[j]
            dist = float(np.linalg.norm(a.center - b.center))
            za, zb = a.R[2], b.R[2]       # optical axes in world coordinates
            ang = math.degrees(math.acos(float(np.clip(np.dot(za, zb), -1, 1))))
            out[f"{a.name}-{b.name}"] = {"distance_m": round(dist, 3), "angle_deg": round(ang, 1)}
    return out
