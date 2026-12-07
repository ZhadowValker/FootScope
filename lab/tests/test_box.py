"""Camera box (Raspberry Pi 4B + 2 USB cameras): recording with one shared clock, PIN access, full flow."""

import json
import time

import numpy as np
import pytest

from footscope_lab import capture, media, metrics, store, synth


def test_two_cameras_share_one_clock(tmp_path):
    box = capture.Box({"A": "lavfi:testsrc2=size=320x240:rate=30", "B": "lavfi:testsrc2=size=320x240:rate=30"})
    assert box.snapshot("A")[:2] == b"\xff\xd8"          # a JPEG picture
    assert box.start(tmp_path)["ok"]
    time.sleep(2.0)
    info = box.stop(tmp_path)
    assert all(v["error"] is None for v in info.values()), info
    ta, tb = media.frame_times(tmp_path / "A.mkv"), media.frame_times(tmp_path / "B.mkv")
    assert len(ta) > 40 and len(tb) > 40
    assert abs(ta[0] - tb[0]) < 0.05                    # both start on the same clock
    assert 25 < media.probe(tmp_path / "A.mkv").fps < 35
    assert json.loads((tmp_path / "capture.json").read_text())["clock"] == "shared"


def test_box_needs_two_cameras(tmp_path):
    assert not capture.Box({"A": "lavfi:testsrc2"}).start(tmp_path)["ok"]


@pytest.fixture()
def box_hub(tmp_path, monkeypatch):
    from fastapi.testclient import TestClient

    from footscope_lab import server
    monkeypatch.setenv("FOOTSCOPE_CONFIG", str(tmp_path / "cfg"))
    p = synth.GaitParams(duration=4.5)
    _, X, truth = synth.walker(p)
    cams = synth.two_phone_rig()
    kps = synth.film(cams, X)
    src = {}
    for c, kp in zip(cams, kps):
        path = tmp_path / f"src_{c.name}.mp4"
        synth.write_phone_video(path, kp, p.fps)
        src[c.name] = path
    settings = dict(store.DEFAULT_SETTINGS, data_dir=str(tmp_path / "data"), backend="sidecar", box_pin="482913")
    hub = server.Hub(store.Store(settings["data_dir"]), settings, {"pc": 8080, "phone": 8443, "landing": 8088})
    hub.box = capture.Box({r: f"file:{src[r]}" for r in "AB"})
    # the fixed cameras were placed once before (saved set-up)
    box_dir = tmp_path / "cfg" / "box"
    box_dir.mkdir(parents=True)
    for c in cams:
        (box_dir / f"cam_{c.name}.json").write_text(json.dumps(c.scaled_to(192, 108).to_dict()))
    return TestClient(server.pc_app(hub)), hub, src, truth


def test_box_flow_record_to_results(box_hub):
    pc, hub, src, truth = box_hub
    st = pc.get("/api/status").json()
    assert st["box"] is True and "box_pin" not in st["settings"]
    s = pc.post("/api/sessions", json={"subject_code": "BOX-1", "consent": True}).json()
    assert s["calibration"]["state"] == "ok"             # saved set-up reused, no board photos needed
    sid = s["id"]
    live = pc.get(f"/api/sessions/{sid}/live").json()
    assert [p["role"] for p in live["phones"]] == ["A", "B"]
    tid = pc.post(f"/api/sessions/{sid}/command", json={"cmd": "record"}).json()["trial"]
    time.sleep(5.0)                                      # the "cameras" replay the 4.5 s walk
    raw = hub.store.trial_dir(sid, tid) / "raw"
    # test-only: body points for the 'sidecar' model travel next to the recorded videos
    for r in "AB":
        (raw / f"{r}.mkv.keypoints.npz").write_bytes((src[r].parent / f"{src[r].name}.keypoints.npz").read_bytes())
    pc.post(f"/api/sessions/{sid}/command", json={"cmd": "stop"})
    for _ in range(300):
        j = pc.get(f"/api/sessions/{sid}/live").json()["jobs"].get(tid, {})
        if j.get("state") in ("done", "failed"):
            break
        time.sleep(0.1)
    assert j["state"] == "done", j
    r = pc.get(f"/api/sessions/{sid}/trials/{tid}/results.json").json()
    assert r["sync"]["method"].startswith("shared clock")
    assert abs(metrics.metric(r, "step_length")["value"] - truth["step_length_m"]) < 0.03
    assert abs(metrics.metric(r, "cadence")["value"] - truth["cadence_steps_min"]) < 3


def test_box_screen_from_tablet_needs_pin(box_hub):
    pc, hub, _, _ = box_hub
    remote = {"x-test-remote": "1"}
    assert pc.get("/api/sessions", headers=remote).status_code == 401
    assert pc.get("/", headers=remote, follow_redirects=False).status_code in (302, 307)
    assert pc.post("/api/login", json={"pin": "000000"}, headers=remote).status_code == 401
    ok = pc.post("/api/login", json={"pin": "482913"}, headers=remote)
    assert ok.status_code == 200
    assert pc.get("/api/sessions", headers=remote).status_code == 200      # cookie now set
    assert np.isfinite(1.0)
