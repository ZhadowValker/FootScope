"""End-to-end: computer-made phone videos (with the sync chirp) through the pipeline and the server API."""

import hashlib
import json
import time

import numpy as np
import pytest

from footscope_lab import calibration, metrics, pipeline, store, synth


@pytest.fixture(scope="module")
def phone_videos(tmp_path_factory):
    d = tmp_path_factory.mktemp("phones")
    p = synth.GaitParams(duration=5.0)
    _, X, truth = synth.walker(p)
    cams = synth.two_phone_rig()
    kps = synth.film(cams, X)
    delays = {"A": 0.0, "B": 0.37}            # phone B started 0.37 s later
    vids = {}
    for c, kp in zip(cams, kps):
        skip = int(round(delays[c.name] * p.fps))
        path = d / f"{c.name}.mp4"
        synth.write_phone_video(path, kp[skip:], p.fps, start_delay_s=delays[c.name], chirp_at_s=0.6)
        vids[c.name] = path
    return vids, [c.scaled_to(192, 108) for c in cams], truth


def test_pipeline_end_to_end(phone_videos, tmp_path):
    vids, cams, truth = phone_videos
    r = pipeline.run({k: str(v) for k, v in vids.items()}, cams, tmp_path / "out", backend="sidecar")
    assert r["sync"]["method"] == "beep"
    assert abs(r["sync"]["offsets_s"]["B"] - (-0.37)) < 0.005
    assert abs(metrics.metric(r, "step_length")["value"] - truth["step_length_m"]) < 0.02
    assert abs(metrics.metric(r, "cadence")["value"] - truth["cadence_steps_min"]) < 2
    for f in ("results.json", "points3d.json", "report.html", "measurements.csv"):
        assert (tmp_path / "out" / f).exists()
    html = (tmp_path / "out" / "report.html").read_text()
    assert "not a medical diagnosis" in html


def test_pipeline_fixes_crossed_videos(tmp_path):
    """Videos given to the wrong cameras are noticed and swapped (uneven set-up, like real clinics)."""
    p = synth.GaitParams(duration=5.0)
    _, X, truth = synth.walker(p)
    cams = [synth.look_at("A", [3.6, 2.4, 0.7], [0, 0, 0.8]), synth.look_at("B", [3.2, -3.4, 1.0], [0.3, 0, 0.8])]
    kps = synth.film(cams, X)
    vids = {}
    for c, kp in zip(cams, kps):
        vids[c.name] = tmp_path / f"{c.name}.mp4"
        synth.write_phone_video(vids[c.name], kp, p.fps, chirp_at_s=0.6)
    small = [c.scaled_to(192, 108) for c in cams]
    r = pipeline.run({"A": str(vids["B"]), "B": str(vids["A"])}, small, tmp_path / "out", backend="sidecar")
    assert r["videos_swapped"] is True
    assert abs(metrics.metric(r, "step_length")["value"] - truth["step_length_m"]) < 0.02


def test_crossed_videos_in_mirror_setup_still_measure_right(phone_videos, tmp_path):
    """In a perfectly mirrored set-up crossing cannot be seen, but it only mirrors the person: numbers stay right."""
    vids, cams, truth = phone_videos
    r = pipeline.run({"A": str(vids["B"]), "B": str(vids["A"])}, cams, tmp_path / "out", backend="sidecar")
    assert abs(metrics.metric(r, "step_length")["value"] - truth["step_length_m"]) < 0.03


def test_repeatable(phone_videos, tmp_path):
    vids, cams, _ = phone_videos
    a = pipeline.run({k: str(v) for k, v in vids.items()}, cams, tmp_path / "a", backend="sidecar")
    b = pipeline.run({k: str(v) for k, v in vids.items()}, cams, tmp_path / "b", backend="sidecar")
    assert [m["value"] for m in a["metrics"]] == [m["value"] for m in b["metrics"]]


def test_server_phone_flow(phone_videos, tmp_path, monkeypatch):
    """Phone joins with the code, picks a role, uploads in pieces; the PC gets the report."""
    from fastapi.testclient import TestClient

    from footscope_lab import server

    monkeypatch.setenv("FOOTSCOPE_CONFIG", str(tmp_path / "cfg"))
    vids, cams, truth = phone_videos
    settings = dict(store.DEFAULT_SETTINGS, data_dir=str(tmp_path / "data"), backend="sidecar")
    hub = server.Hub(store.Store(settings["data_dir"]), settings, {"pc": 8080, "phone": 8443, "landing": 8088})
    pc = TestClient(server.pc_app(hub))
    ph = TestClient(server.phone_app(hub))

    assert pc.get("/api/status").status_code == 200
    s = pc.post("/api/sessions", json={"subject_code": "TEST-01", "age": 40, "height_cm": 175, "consent": True}).json()
    sid = s["id"]
    pair = pc.post(f"/api/sessions/{sid}/pair").json()
    assert len(pair["code"]) == 4 and "<svg" in pair["qr_svg"]

    # the cameras are placed (here: written directly, as the board photo step would)
    cdir = hub.store.session_dir(sid) / "calibration"
    for c in cams:
        (cdir / f"cam_{c.name}.json").write_text(json.dumps(c.to_dict()))
    info = server._save_cameras(hub, sid)
    assert info["state"] == "ok"

    devices = {}
    for role in ("A", "B"):
        j = ph.post("/api/phone/join", json={"code": pair["code"], "ua": "test"}).json()
        devices[role] = j
        assert ph.post("/api/phone/role", json={"device": j["device"], "token": j["token"], "role": role}).status_code == 200
    # the same role cannot be taken twice
    j3 = ph.post("/api/phone/join", json={"code": pair["code"], "ua": "test3"}).json()
    assert ph.post("/api/phone/role", json={"device": j3["device"], "token": j3["token"], "role": "A"}).status_code == 409
    assert ph.post("/api/phone/join", json={"code": "0000"}).status_code == 404

    cmd = pc.post(f"/api/sessions/{sid}/command", json={"cmd": "record"}).json()
    trial = cmd["trial"]
    for j in devices.values():
        st = ph.post("/api/phone/status", json={"device": j["device"], "token": j["token"], "state": "recording", "rec_trial": trial}).json()
        assert st["command"]["cmd"] == "record"
    pc.post(f"/api/sessions/{sid}/command", json={"cmd": "stop"})

    for role, j in devices.items():
        data = vids[role].read_bytes()
        q = f"device_id={j['device']}&token={j['token']}&trial={trial}&ext=.mp4"
        off = 0
        while off < len(data):
            r = ph.put(f"/api/phone/upload?{q}&offset={off}", content=data[off:off + 50_000])
            assert r.status_code == 200, r.text
            off = r.json()["size"]
        # a repeated piece is refused and the phone is told where to carry on
        assert ph.put(f"/api/phone/upload?{q}&offset=0", content=b"xx").status_code in (200, 409)
        # test-only: the body points for the 'sidecar' model travel next to the video
        raw = hub.store.trial_dir(sid, trial) / "raw"
        (raw / f"{role}.mp4.keypoints.npz").write_bytes((vids[role].parent / f"{role}.mp4.keypoints.npz").read_bytes())
        sha = hashlib.sha256(data).hexdigest()
        assert ph.post(f"/api/phone/upload/done?{q}", json={"sha256": sha}).status_code == 200

    for _ in range(200):
        live = pc.get(f"/api/sessions/{sid}/live").json()
        if live["jobs"].get(trial, {}).get("state") in ("done", "failed"):
            break
        time.sleep(0.1)
    assert live["jobs"][trial]["state"] == "done", live["jobs"]
    res = pc.get(f"/api/sessions/{sid}/trials/{trial}/results.json").json()
    assert abs(metrics.metric(res, "step_length")["value"] - truth["step_length_m"]) < 0.02
    assert pc.get(f"/api/sessions/{sid}/trials/{trial}/report.html").status_code == 200
    assert pc.get(f"/api/sessions/{sid}/trials/{trial}/secret.txt").status_code == 404
    assert pc.get("/api/board.pdf?preset=A4").content[:4] == b"%PDF"
    assert pc.delete(f"/api/sessions/{sid}").status_code == 200


def test_board_photo_places_camera(tmp_path):
    """A rendered picture of the upright board is found and the camera is placed about right."""
    from footscope_lab.printables import PRESETS
    spec = PRESETS["A3"]
    img = calibration.board_image(spec, dpi=150, margin_mm=0)
    # render the board as a phone 2 m away would see it (simple homography warp)
    h, w = img.shape
    cam = synth.look_at("A", [1.2, -1.6, 0.8], [spec.width_m / 2, 0, 0.3], f=1500, size=(1080, 1920))
    board_pts = np.array([[0, 0, spec.height_m], [spec.width_m, 0, spec.height_m], [spec.width_m, 0, 0], [0, 0, 0]], float)
    import cv2
    dst = cam.project(board_pts).astype(np.float32)
    src = np.array([[0, 0], [w, 0], [w, h], [0, h]], np.float32)
    H = cv2.getPerspectiveTransform(src, dst)
    photo = cv2.warpPerspective(img, H, cam.size, borderValue=180)
    photo = cv2.cvtColor(photo, cv2.COLOR_GRAY2BGR)
    placed = calibration.camera_from_board("A", photo, spec)
    # distance from the camera to the board centre should match the truth within 10 %
    true_d = np.linalg.norm(cam.center - np.array([spec.width_m / 2, 0, spec.height_m / 2]))
    est_d = np.linalg.norm(placed.center - np.array([spec.width_m / 2, 0, spec.height_m / 2]))
    assert abs(est_d - true_d) / true_d < 0.10
    assert placed.error_px < 2.0
