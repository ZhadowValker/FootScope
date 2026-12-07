"""FootScope Lab server: the PC screen, the phone pages, and the processing jobs.

Two web servers share one "hub":
* PC screen  - http://127.0.0.1:8080  (only this computer can open it)
* Phones     - https://<PC address>:8443 (needs the session code) + http://<PC address>:8088 landing page
"""

from __future__ import annotations

import hashlib
import io
import json
import queue
import secrets
import threading
import time
import traceback
from pathlib import Path

import cv2
import numpy as np
from fastapi import APIRouter, FastAPI, HTTPException, Request, Response, UploadFile
from fastapi.responses import FileResponse, HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles

from . import __version__, calibration, netinfo, pipeline, printables, store

WEB = Path(__file__).parent / "web"
PHONE_TTL = 6.0          # seconds without a message before a phone counts as "not connected"
MAX_UPLOAD = 2 * 1024 ** 3


class Hub:
    """Live state shared by the PC screen and the phones (kept in memory; sessions are saved to disk)."""

    def __init__(self, st: store.Store, settings: dict, ports: dict):
        self.store = st
        self.settings = settings
        self.ports = ports
        self.lock = threading.RLock()
        self.codes: dict[str, str] = {}            # 4-digit code -> session id
        self.tokens: dict[str, str] = {}           # session id -> secret token for phones
        self.devices: dict[str, dict] = {}         # device id -> live info
        self.commands: dict[str, dict] = {}        # session id -> latest command
        self.previews: dict[tuple, bytes] = {}     # (sid, role) -> jpeg
        self.jobs: dict[tuple, dict] = {}          # (sid, tid) -> progress
        self.box = None                            # camera box (USB cameras on this computer), or None
        self.q: queue.Queue = queue.Queue()
        threading.Thread(target=self._worker, daemon=True).start()

    # ------------------------------------------------------------- pairing
    def pair(self, sid: str) -> dict:
        with self.lock:
            code = next((c for c, s in self.codes.items() if s == sid), None)
            if code is None:
                while True:
                    code = f"{secrets.randbelow(9000) + 1000}"
                    if code not in self.codes:
                        break
                self.codes[code] = sid
                self.tokens[sid] = secrets.token_urlsafe(16)
            return {"code": code, "token": self.tokens[sid]}

    def session_for(self, code: str = "", token: str = "") -> str | None:
        with self.lock:
            if code and code in self.codes:
                return self.codes[code]
            for sid, tok in self.tokens.items():
                if token and secrets.compare_digest(tok, token):
                    return sid
        return None

    def phones(self, sid: str) -> list[dict]:
        if self.box is not None:
            cdir = self.store.session_dir(sid) / "calibration"
            st = self.box.status()
            return [{"id": f"usb-{role}", "role": role, "connected": True, "device": info.get("device"),
                     "state": "recording" if "frames" in info else "ready", "rec_trial": self.commands.get(sid, {}).get("trial"),
                     "board": "ok" if (cdir / f"cam_{role}.json").exists() else None, "error": info.get("error"),
                     "fps": self.box.fps} for role, info in sorted(st.items())]
        now = time.time()
        with self.lock:
            out = []
            for did, d in self.devices.items():
                if d["sid"] == sid:
                    x = {k: v for k, v in d.items() if k not in ("sid",)}
                    x["id"] = did
                    x["connected"] = now - d["seen"] < PHONE_TTL
                    out.append(x)
            return sorted(out, key=lambda d: d.get("role") or "Z")

    def command(self, sid: str, cmd: str, **extra) -> dict:
        with self.lock:
            prev = self.commands.get(sid, {"seq": 0})
            c = {"seq": prev["seq"] + 1, "cmd": cmd, "at": time.time(), **extra}
            self.commands[sid] = c
            return c

    COMMANDS = ("idle", "beep_test", "board_photo", "record", "stop")

    def do_command(self, sid: str, cmd: str) -> dict:
        """Record / stop / board photo / beep test for every phone of a walk test."""
        if cmd not in self.COMMANDS:
            raise HTTPException(400, "Unknown command")
        s = self.store.get(sid)
        extra = {}
        with self.lock:
            last = self.commands.get(sid, {})
            if cmd == "record":
                if last.get("cmd") == "record" and time.time() - last.get("at", 0) < 3:
                    return last                      # a double press starts only one walk
                t = self.store.add_trial(sid)
                self.store.update_trial(sid, t["id"], state="recording")
                extra["trial"] = t["id"]
            elif cmd == "stop":
                if last.get("cmd") == "stop":
                    return last
                extra["trial"] = last.get("trial") or (s["trials"][-1]["id"] if s["trials"] else None)
                if extra["trial"]:
                    self.store.update_trial(sid, extra["trial"], state="receiving")
            if self.box is not None:
                return self._box_command(sid, cmd, extra)
            return self.command(sid, cmd, **extra)

    def _box_command(self, sid: str, cmd: str, extra: dict) -> dict:
        tid = extra.get("trial")
        if cmd == "record":
            r = self.box.start(self.store.trial_dir(sid, tid) / "raw")
            if not r["ok"]:
                self.store.update_trial(sid, tid, state="failed", error=r["text"])
                raise HTTPException(400, r["text"])
        elif cmd == "stop" and tid:
            info = self.box.stop(self.store.trial_dir(sid, tid) / "raw")
            errs = [v["error"] for v in info.values() if v.get("error")]
            self.store.update_trial(sid, tid, sync={"method": "clock"}, videos={k: v["file"] for k, v in info.items()},
                                    error=errs[0] if errs else None)
            if len(self.store.raw_videos(sid, tid)) >= 2:
                self.enqueue(sid, tid)
        elif cmd == "board_photo":
            for role in sorted(self.box.devices):
                jpg = self.box.snapshot(role, full=True, max_age=0)
                if jpg:
                    _place_camera(self, sid, role, jpg)
            save_box_calibration(self, sid)
        return self.command(sid, cmd, **extra)

    # ------------------------------------------------------------- processing jobs
    def enqueue(self, sid: str, tid: str) -> None:
        with self.lock:
            self.jobs[(sid, tid)] = {"state": "queued", "step": "", "text": "Waiting to start", "frac": 0.0}
        self.store.update_trial(sid, tid, state="queued")
        self.q.put((sid, tid))

    def _worker(self) -> None:
        while True:
            sid, tid = self.q.get()
            try:
                self._process(sid, tid)
            except Exception as e:      # never let one bad walk stop the worker
                traceback.print_exc()
                msg = str(e) if isinstance(e, ValueError) else "Something went wrong while processing. Details are in the log window."
                with self.lock:
                    self.jobs[(sid, tid)] = {"state": "failed", "text": msg, "frac": 1.0, "step": "error"}
                try:
                    self.store.update_trial(sid, tid, state="failed", error=msg)
                except Exception:
                    pass

    def _process(self, sid: str, tid: str) -> None:
        s = self.store.get(sid)
        cams_file = self.store.session_dir(sid) / "calibration" / "cameras.json"
        if not cams_file.exists():
            raise ValueError("The cameras have not been placed yet: take the board photos first.")
        cams = calibration.load_cameras(cams_file)
        videos = self.store.raw_videos(sid, tid)
        tdir = self.store.trial_dir(sid, tid)
        self.store.update_trial(sid, tid, state="processing")
        order = [k for k, _ in pipeline.STEPS]

        def prog(step, frac, text=""):
            k = order.index(step) if step in order else 0
            with self.lock:
                self.jobs[(sid, tid)] = {"state": "processing", "step": step, "text": text,
                                         "frac": round((k + frac) / len(order), 3)}
        backend = s.get("backend") or self.settings.get("backend", "mediapipe")
        trial = next((t for t in s["trials"] if t["id"] == tid), {})
        sync_mode = "clock" if (trial.get("sync") or {}).get("method") == "clock" else s.get("sync_mode", "auto")
        res = pipeline.run({k: str(v) for k, v in videos.items()}, cams, tdir / "results", work_dir=tdir / "work",
                           backend=backend, session=s, progress=prog, sync_mode=sync_mode,
                           model_variant=self.settings.get("model_variant", "heavy"))
        summary = {m["id"]: m["value"] for m in res["metrics"] if m["tier"] == "core"}
        self.store.update_trial(sid, tid, state="done", result=summary, error=None)
        with self.lock:
            self.jobs[(sid, tid)] = {"state": "done", "step": "report", "text": "Finished", "frac": 1.0}


# ======================================================================== helpers
def _json(request_body: bytes) -> dict:
    try:
        return json.loads(request_body or b"{}")
    except json.JSONDecodeError:
        raise HTTPException(400, "Bad request") from None


def _session_or_404(hub: Hub, sid: str) -> dict:
    try:
        s = hub.store.get(sid)
    except ValueError:
        s = None
    if not s:
        raise HTTPException(404, "This walk test was not found.")
    return s


def _qr_svg(text: str) -> str:
    import qrcode
    import qrcode.image.svg
    img = qrcode.make(text, image_factory=qrcode.image.svg.SvgPathImage, box_size=10, border=2)
    buf = io.BytesIO()
    img.save(buf)
    return buf.getvalue().decode()


def _board_spec(hub: Hub, s: dict):
    return printables.PRESETS.get(s.get("board") or hub.settings.get("board", "A3"), printables.PRESETS["A3"])


def _save_cameras(hub: Hub, sid: str) -> dict:
    """Combine the per-phone board results into cameras.json when at least two are placed."""
    cdir = hub.store.session_dir(sid) / "calibration"
    cams = []
    for p in sorted(cdir.glob("cam_*.json")):
        cams.append(calibration.Camera.from_dict(json.loads(p.read_text())))
    info = {"state": "none", "cameras": [c.name for c in cams]}
    if len(cams) >= 2:
        calibration.save_cameras(cams, cdir / "cameras.json")
        info = {"state": "ok", "cameras": [c.name for c in cams], "setup": calibration.baseline_report(cams),
                "errors_px": {c.name: round(c.error_px or 0, 2) for c in cams}}
    elif cams:
        info["state"] = "partial"
    hub.store.update(sid, calibration=info)
    return info


def save_box_calibration(hub: Hub, sid: str) -> None:
    """Camera box: remember where the fixed cameras are, so the next patient needs no board photos."""
    src = hub.store.session_dir(sid) / "calibration"
    dst = store.config_dir() / "box"
    dst.mkdir(parents=True, exist_ok=True)
    for p in src.glob("cam_*.json"):
        (dst / p.name).write_bytes(p.read_bytes())


def load_box_calibration(hub: Hub, sid: str) -> dict | None:
    src = store.config_dir() / "box"
    files = sorted(src.glob("cam_*.json")) if src.exists() else []
    if len(files) < 2:
        return None
    dst = hub.store.session_dir(sid) / "calibration"
    for p in files:
        (dst / p.name).write_bytes(p.read_bytes())
    info = _save_cameras(hub, sid)
    info["note"] = "Saved camera set-up used. Take new board photos if a camera was moved."
    hub.store.update(sid, calibration=info)
    return info


def _place_camera(hub: Hub, sid: str, role: str, jpeg: bytes) -> dict:
    s = _session_or_404(hub, sid)
    img = cv2.imdecode(np.frombuffer(jpeg, np.uint8), cv2.IMREAD_COLOR)
    if img is None:
        return {"ok": False, "reason": "unreadable", "text": "The photo could not be read. Take it again."}
    cdir = hub.store.session_dir(sid) / "calibration"
    (cdir / f"{role}.jpg").write_bytes(jpeg)
    spec = _board_spec(hub, s)
    found = calibration.detect_board(img, spec)
    if found is None:
        gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
        reason, text = "notseen", "The board is not in the picture. Turn the phone so the board is in view."
        if gray.mean() < 50:
            reason, text = "dark", "The picture is too dark. Turn on the room lights."
        return {"ok": False, "reason": reason, "text": text}
    n = len(found[0])
    total = (spec.cols - 1) * (spec.rows - 1)
    try:
        cam = calibration.camera_from_board(role, img, spec)
    except ValueError as e:
        return {"ok": False, "reason": "solve", "text": str(e)}
    (cdir / f"cam_{role}.json").write_text(json.dumps(cam.to_dict()))
    info = _save_cameras(hub, sid)
    return {"ok": True, "corners": n, "total": total, "error_px": round(cam.error_px or 0, 2),
            "distance_m": round(float(np.linalg.norm(cam.center)), 2), "calibration": info,
            "text": f"Good – {n} of {total} corners found"}


# ======================================================================== PC app
def pc_app(hub: Hub) -> FastAPI:
    app = FastAPI(title="FootScope Lab", docs_url=None, redoc_url=None)
    api = APIRouter(prefix="/api")

    def pin_ok(request: Request) -> bool:
        pin = hub.settings.get("box_pin") or ""
        return bool(pin) and secrets.compare_digest(request.cookies.get("fs_pin", ""), hashlib.sha256(pin.encode()).hexdigest())

    @app.middleware("http")
    async def only_this_computer(request: Request, call_next):
        host = request.client.host if request.client else ""
        local = host in ("127.0.0.1", "::1", "localhost", "testclient") and not request.headers.get("x-test-remote")
        if not local:
            if hub.box is None:
                return JSONResponse({"detail": "The FootScope Lab screen can only be opened on this computer."}, 403)
            if not pin_ok(request) and request.url.path not in ("/login", "/api/login", "/web/shared/tokens.css"):
                if request.url.path.startswith("/api/"):
                    return JSONResponse({"detail": "Enter the PIN first."}, 401)
                return RedirectResponse("/login")
        return await call_next(request)

    @app.get("/login")
    def login_page():
        return FileResponse(WEB / "pc" / "login.html", headers={"Cache-Control": "no-store"})

    @api.post("/login")
    async def login(request: Request):
        b = _json(await request.body())
        pin = hub.settings.get("box_pin") or ""
        time.sleep(0.5)                      # slows down guessing
        if not pin or not secrets.compare_digest(str(b.get("pin", "")), pin):
            raise HTTPException(401, "Wrong PIN.")
        r = JSONResponse({"ok": True})
        r.set_cookie("fs_pin", hashlib.sha256(pin.encode()).hexdigest(), httponly=True, samesite="strict", max_age=12 * 3600)
        return r

    @api.get("/box")
    def box_info():
        from . import capture
        if hub.box is None:
            return {"enabled": False}
        return {"enabled": True, "cameras": capture.list_cameras(), "devices": hub.box.devices, "recording": hub.box.recording,
                "size": hub.box.size, "fps": hub.box.fps}

    @api.put("/box")
    async def box_set(request: Request):
        if hub.box is None:
            raise HTTPException(400, "Camera box mode is off.")
        b = _json(await request.body())
        devs = {k: v for k, v in (b.get("devices") or {}).items() if k in ("A", "B", "C", "D") and v}
        if len(set(devs.values())) != len(devs):
            raise HTTPException(400, "Choose a different camera for A and B.")
        hub.box.devices = devs
        hub.settings["box_devices"] = devs
        for k in ("box_size", "box_fps"):
            if k in b:
                hub.settings[k] = b[k]
        hub.box.size, hub.box.fps = hub.settings["box_size"], int(hub.settings["box_fps"])
        store.save_settings(hub.settings)
        return box_info()

    @api.get("/status")
    def status():
        ips = netinfo.lan_addresses()
        safe = {k: v for k, v in hub.settings.items() if k != "box_pin"}
        return {"version": __version__, "data": hub.store.check(), "settings": safe, "addresses": ips,
                "ports": hub.ports, "boards": list(printables.PRESETS), "box": hub.box is not None}

    @api.put("/settings")
    async def put_settings(request: Request):
        body = _json(await request.body())
        for k in store.DEFAULT_SETTINGS:
            if k in body and k not in ("box_pin", "box_devices"):
                hub.settings[k] = body[k]
        store.save_settings(hub.settings)
        hub.store.root = Path(hub.settings["data_dir"])
        return {"settings": hub.settings, "data": hub.store.check()}

    @api.get("/sessions")
    def sessions():
        return {"sessions": hub.store.list()}

    @api.post("/sessions")
    async def new_session(request: Request):
        b = _json(await request.body())
        code = str(b.pop("subject_code", "")).strip()
        if not code:
            raise HTTPException(400, "Please enter a patient code.")
        s = hub.store.create_session(code, **b)
        if hub.box is not None:
            load_box_calibration(hub, s["id"])
            s = hub.store.get(s["id"])
        return s

    @api.get("/sessions/{sid}")
    def get_session(sid: str):
        return _session_or_404(hub, sid)

    @api.patch("/sessions/{sid}")
    async def patch_session(sid: str, request: Request):
        _session_or_404(hub, sid)
        b = _json(await request.body())
        allowed = {"subject_code", "age", "sex", "height_cm", "consent", "notes", "shoes", "walking_aid", "belt_speed",
                   "board", "sync_mode", "backend"}
        return hub.store.update(sid, **{k: v for k, v in b.items() if k in allowed})

    @api.delete("/sessions/{sid}")
    def delete_session(sid: str):
        _session_or_404(hub, sid)
        hub.store.delete(sid)
        return {"ok": True}

    @api.post("/sessions/{sid}/pair")
    def pair(sid: str):
        _session_or_404(hub, sid)
        p = hub.pair(sid)
        ips = netinfo.lan_addresses() or ["127.0.0.1"]
        urls = [f"http://{ip}:{hub.ports['landing']}/j/{p['code']}" for ip in ips]
        return {"code": p["code"], "addresses": ips, "urls": urls, "qr_svg": _qr_svg(urls[0]),
                "qr_by_address": {ip: _qr_svg(u) for ip, u in zip(ips, urls)}}

    @api.get("/sessions/{sid}/live")
    def live(sid: str):
        s = _session_or_404(hub, sid)
        jobs = {tid: j for (sid2, tid), j in hub.jobs.items() if sid2 == sid}
        return {"phones": hub.phones(sid), "command": hub.commands.get(sid, {"seq": 0, "cmd": "idle"}),
                "trials": s["trials"], "jobs": jobs, "calibration": s.get("calibration"), "now": time.time()}

    @api.post("/sessions/{sid}/command")
    async def command(sid: str, request: Request):
        _session_or_404(hub, sid)
        return hub.do_command(sid, _json(await request.body()).get("cmd"))

    @api.post("/sessions/{sid}/trials/{tid}/files/{cam}")
    async def pc_upload(sid: str, tid: str, cam: str, file: UploadFile):
        """'Add videos from files': the PC user picks a video for camera A or B."""
        _session_or_404(hub, sid)
        if cam not in ("A", "B", "C", "D"):
            raise HTTPException(400, "Camera must be A, B, C or D")
        ext = Path(file.filename or "v.mp4").suffix.lower() or ".mp4"
        if ext not in (".mp4", ".mov", ".webm", ".mkv", ".m4v"):
            raise HTTPException(400, "Please choose a video file (mp4, mov or webm).")
        raw = hub.store.trial_dir(sid, tid) / "raw"
        raw.mkdir(parents=True, exist_ok=True)
        for old in raw.glob(f"{cam}.*"):
            if old.suffix.lower() in (".mp4", ".webm", ".mov", ".mkv", ".m4v"):
                old.unlink()
        dest = raw / f"{cam}{ext}"
        with dest.open("wb") as f:
            while chunk := await file.read(1 << 20):
                f.write(chunk)
        return {"ok": True, "size": dest.stat().st_size}

    @api.post("/sessions/{sid}/trials")
    def add_trial(sid: str):
        _session_or_404(hub, sid)
        return hub.store.add_trial(sid)

    @api.post("/sessions/{sid}/trials/{tid}/process")
    def process(sid: str, tid: str):
        _session_or_404(hub, sid)
        vids = hub.store.raw_videos(sid, tid)
        if len(vids) < 2:
            raise HTTPException(400, "Two videos are needed (camera A and camera B).")
        hub.enqueue(sid, tid)
        return {"ok": True}

    @api.post("/sessions/{sid}/calibration-import")
    async def calibration_import(sid: str, file: UploadFile):
        """Advanced: use a calibration made by another tool (FootScope cameras.json or Qualisys .qca.txt).
        Camera names must be A and B (or are renamed in order)."""
        _session_or_404(hub, sid)
        cdir = hub.store.session_dir(sid) / "calibration"
        tmp = cdir / ("import" + (".qca.txt" if (file.filename or "").endswith(".txt") else ".json"))
        tmp.write_bytes(await file.read())
        try:
            cams = calibration.load_cameras(tmp)
        except Exception:
            raise HTTPException(400, "This calibration file could not be read.") from None
        for c, role in zip(cams, "ABCD"):
            c.name = role
            (cdir / f"cam_{role}.json").write_text(json.dumps(c.to_dict()))
        return _save_cameras(hub, sid)

    @api.post("/sessions/{sid}/calibration/{role}")
    async def pc_board_photo(sid: str, role: str, request: Request):
        """Board photo taken from a video file (PC upload path) or sent by the PC screen."""
        return _place_camera(hub, sid, role, await request.body())

    @api.post("/sessions/{sid}/calibration-from-video/{tid}/{role}")
    def board_from_video(sid: str, tid: str, role: str):
        """Find the board in the first seconds of an uploaded video (for the 'add videos from files' path)."""
        from . import media
        s = _session_or_404(hub, sid)
        v = hub.store.raw_videos(sid, tid).get(role)
        if v is None:
            raise HTTPException(404, "No video for this camera yet.")
        spec = _board_spec(hub, s)
        for i, _, img in media.iter_frames(v, every=10):
            if i > 600:
                break
            if calibration.detect_board(img, spec) is not None:
                ok, buf = cv2.imencode(".jpg", img, [cv2.IMWRITE_JPEG_QUALITY, 95])
                return _place_camera(hub, sid, role, buf.tobytes())
        return {"ok": False, "reason": "notseen", "text": "The board was not found in the first 20 seconds of the video."}

    @api.get("/sessions/{sid}/preview/{role}")
    def preview(sid: str, role: str):
        b = hub.box.snapshot(role) if hub.box is not None else hub.previews.get((sid, role))
        if not b:
            raise HTTPException(404, "No picture yet")
        return Response(b, media_type="image/jpeg", headers={"Cache-Control": "no-store"})

    @api.get("/sessions/{sid}/calibration/{role}.jpg")
    def board_photo(sid: str, role: str):
        p = hub.store.session_dir(sid) / "calibration" / f"{role}.jpg"
        if not p.exists():
            raise HTTPException(404)
        return FileResponse(p, headers={"Cache-Control": "no-store"})

    @api.get("/sessions/{sid}/trials/{tid}/{name}")
    def result_file(sid: str, tid: str, name: str):
        allowed = {"results.json", "points3d.json", "report.html", "measurements.csv"}
        if name not in allowed:
            raise HTTPException(404)
        p = hub.store.trial_dir(sid, tid) / "results" / name
        if not p.exists():
            raise HTTPException(404, "Not ready yet")
        return FileResponse(p, headers={"Cache-Control": "no-store"})

    @api.get("/board.pdf")
    def board(preset: str = "A3"):
        if preset not in printables.PRESETS:
            raise HTTPException(400, "Unknown paper size")
        return Response(printables.board_pdf(preset), media_type="application/pdf",
                        headers={"Content-Disposition": f'inline; filename="footscope-board-{preset}.pdf"'})

    app.include_router(api)
    app.mount("/web", StaticFiles(directory=WEB), name="web")

    @app.get("/")
    def home():
        return FileResponse(WEB / "pc" / "index.html", headers={"Cache-Control": "no-store"})

    return app


# ======================================================================== phone app
def phone_app(hub: Hub) -> FastAPI:
    app = FastAPI(title="FootScope Lab camera", docs_url=None, redoc_url=None)
    api = APIRouter(prefix="/api/phone")

    def device(did: str, token: str) -> dict:
        d = hub.devices.get(did)
        if not d or not secrets.compare_digest(hub.tokens.get(d["sid"], ""), token or ""):
            raise HTTPException(401, "This phone is not connected to a walk test. Scan the code on the PC again.")
        d["seen"] = time.time()
        return d

    @app.get("/ping")
    def ping():
        return JSONResponse({"ok": True, "app": "FootScope Lab"}, headers={"Access-Control-Allow-Origin": "*"})

    @api.post("/join")
    async def join(request: Request):
        b = _json(await request.body())
        sid = hub.session_for(code=str(b.get("code", "")), token=str(b.get("token", "")))
        if not sid:
            raise HTTPException(404, "This code has ended. Scan the new code on the PC screen.")
        did = b.get("device") or secrets.token_urlsafe(9)
        with hub.lock:
            d = hub.devices.get(did) or {}
            d.update({"sid": sid, "seen": time.time(), "ua": str(b.get("ua", ""))[:200], "state": "joined",
                      "role": d.get("role") if d.get("sid") == sid else None})
            hub.devices[did] = d
        return {"device": did, "token": hub.tokens[sid], "session": sid, "role": hub.devices[did]["role"],
                "subject": _session_or_404(hub, sid)["subject_code"]}

    @api.post("/role")
    async def role(request: Request):
        b = _json(await request.body())
        d = device(b.get("device", ""), b.get("token", ""))
        r = b.get("role")
        if r not in ("A", "B", "C", "D"):
            raise HTTPException(400, "Choose camera A or B")
        with hub.lock:
            for other in hub.devices.values():
                if other is not d and other["sid"] == d["sid"] and other.get("role") == r and time.time() - other["seen"] < PHONE_TTL:
                    raise HTTPException(409, f"Another phone is already Camera {r}. Choose the other camera.")
            d["role"] = r
        return {"role": r}

    @api.post("/status")
    async def status(request: Request):
        b = _json(await request.body())
        d = device(b.get("device", ""), b.get("token", ""))
        for k in ("state", "battery", "charging", "level_deg", "beep", "framing", "error", "landscape", "rec_started",
                  "upload_pct", "model", "w", "h", "fps", "rec_trial"):
            if k in b:
                d[k] = b[k]
        return {"command": hub.commands.get(d["sid"], {"seq": 0, "cmd": "idle"}), "now": time.time(), "role": d.get("role")}

    @api.post("/request")
    async def phone_request(request: Request):
        """A phone asks to start or stop recording on all phones (same as the PC button)."""
        b = _json(await request.body())
        d = device(b.get("device", ""), b.get("token", ""))
        if b.get("cmd") not in ("record", "stop"):
            raise HTTPException(400, "Phones can only start or stop recording")
        return hub.do_command(d["sid"], b["cmd"])

    @api.post("/preview")
    async def preview(request: Request, device_id: str = "", token: str = ""):
        d = device(device_id, token)
        body = await request.body()
        if len(body) < 400_000 and d.get("role"):
            hub.previews[(d["sid"], d["role"])] = body
        return {"ok": True}

    @api.post("/board")
    async def board(request: Request, device_id: str = "", token: str = ""):
        d = device(device_id, token)
        if not d.get("role"):
            raise HTTPException(400, "Choose camera A or B first")
        r = _place_camera(hub, d["sid"], d["role"], await request.body())
        d["board"] = "ok" if r["ok"] else "bad"
        d["board_text"] = r["text"]
        return r

    def _paths(d: dict, trial: str, ext: str):
        hub.store.trial_dir(d["sid"], trial)        # validates the walk id
        raw = hub.store.trial_dir(d["sid"], trial) / "raw"
        raw.mkdir(parents=True, exist_ok=True)
        ext = ext if ext in (".mp4", ".webm", ".mov") else ".mp4"
        return raw / f"{d['role']}{ext}.part", raw / f"{d['role']}{ext}"

    @api.get("/upload")
    def upload_size(device_id: str, token: str, trial: str, ext: str = ".mp4"):
        """How much of this video the PC already has (so a broken upload can carry on)."""
        d = device(device_id, token)
        part, final = _paths(d, trial, ext)
        if final.exists():
            return {"size": final.stat().st_size, "complete": True}
        return {"size": part.stat().st_size if part.exists() else 0, "complete": False}

    @api.put("/upload")
    async def upload_chunk(request: Request, device_id: str, token: str, trial: str, offset: int, ext: str = ".mp4"):
        d = device(device_id, token)
        part, final = _paths(d, trial, ext)
        have = part.stat().st_size if part.exists() else 0
        if offset != have:
            return JSONResponse({"size": have, "detail": "offset mismatch"}, 409)
        body = await request.body()
        if have + len(body) > MAX_UPLOAD:
            raise HTTPException(413, "Video too large")
        with part.open("ab") as f:
            f.write(body)
        d["upload_pct"] = None
        return {"size": have + len(body)}

    @api.post("/upload/done")
    async def upload_done(request: Request, device_id: str, token: str, trial: str, ext: str = ".mp4"):
        d = device(device_id, token)
        b = _json(await request.body())
        part, final = _paths(d, trial, ext)
        if final.exists() and not part.exists():
            return {"ok": True, "already": True}
        if not part.exists():
            raise HTTPException(404, "Nothing was received")
        h = hashlib.sha256()
        with part.open("rb") as f:
            for chunk in iter(lambda: f.read(1 << 20), b""):
                h.update(chunk)
        if b.get("sha256") and b["sha256"] != h.hexdigest():
            part.unlink()
            raise HTTPException(422, "The video arrived damaged. It will be sent again.")
        for old in final.parent.glob(f"{d['role']}.*"):
            if old != part and old.suffix.lower() in (".mp4", ".webm", ".mov", ".mkv", ".m4v"):
                old.unlink()
        part.replace(final)
        d["state"] = "done"
        s = hub.store.get(d["sid"])
        t = next((x for x in s["trials"] if x["id"] == trial), None)
        if t is not None:
            vids = dict(t.get("videos") or {})
            vids[d["role"]] = final.name
            hub.store.update_trial(d["sid"], trial, videos=vids)
            # start processing when every phone that recorded this walk has delivered its video
            roles = {p["role"] for p in hub.phones(d["sid"]) if p.get("role") and p.get("rec_trial", trial) == trial}
            got = set(hub.store.raw_videos(d["sid"], trial))
            if len(got) >= 2 and roles <= got:
                hub.enqueue(d["sid"], trial)
        return {"ok": True, "sha256": h.hexdigest()}

    app.include_router(api)
    app.mount("/web", StaticFiles(directory=WEB), name="web")

    @app.get("/cam")
    def cam():
        return FileResponse(WEB / "phone" / "index.html", headers={"Cache-Control": "no-store"})

    @app.get("/")
    def root():
        return RedirectResponse("/cam")

    return app


def landing_app(hub: Hub) -> FastAPI:
    """Plain http page the QR code opens first: explains the coming safety warning, then moves to https."""
    app = FastAPI(docs_url=None, redoc_url=None)

    @app.get("/j/{code}")
    def j(code: str):
        return HTMLResponse((WEB / "phone" / "landing.html").read_text(encoding="utf-8")
                            .replace("__HTTPS_PORT__", str(hub.ports["phone"])), headers={"Cache-Control": "no-store"})

    @app.get("/")
    def root():
        return HTMLResponse((WEB / "phone" / "landing.html").read_text(encoding="utf-8")
                            .replace("__HTTPS_PORT__", str(hub.ports["phone"])), headers={"Cache-Control": "no-store"})

    return app


def requeue_unfinished(hub: Hub) -> None:
    """After a restart, carry on with walks that were being processed."""
    for s in hub.store.list():
        for t in s.get("trials", []):
            if t.get("state") in ("queued", "processing"):
                hub.enqueue(s["id"], t["id"])


def serve(pc_port: int = 8080, phone_port: int = 8443, landing_port: int = 8088, open_browser: bool = True,
          box: bool = False) -> None:
    import asyncio
    import webbrowser

    import uvicorn

    settings = store.load_settings()
    st = store.Store(settings["data_dir"])
    hub = Hub(st, settings, {"pc": pc_port, "phone": phone_port, "landing": landing_port})
    if box:
        from . import capture
        devs = settings.get("box_devices") or {}
        if len(devs) < 2:
            found = capture.list_cameras()
            devs = {r: c["device"] for r, c in zip("AB", found)}
        hub.box = capture.Box(devs, settings.get("box_size", "1280x720"), int(settings.get("box_fps", 30)))
        if not settings.get("box_pin"):
            settings["box_pin"] = f"{secrets.randbelow(900000) + 100000}"
            store.save_settings(settings)
    requeue_unfinished(hub)
    cert, key, renewed = netinfo.ensure_certificate(store.config_dir() / "certificate")
    ips = netinfo.lan_addresses()
    print("\n  FootScope Lab", __version__)
    print(f"  Open on this computer:  http://127.0.0.1:{pc_port}")
    if box:
        print(f"  Camera box: open http://{ips[0] if ips else 'footscope.local'}:{pc_port} on a tablet/phone/laptop, PIN {settings['box_pin']}")
        print(f"  Cameras: {hub.box.devices or 'none found - plug in two USB cameras'}")
    print(f"  Phones connect to:      https://{ips[0] if ips else 'this-pc'}:{phone_port}")
    print(f"  Data folder:            {st.root}")
    if renewed:
        print("  (A new security certificate was made: each phone shows the safety warning once.)")
    print("  Keep this window open while you use FootScope Lab. Close it to stop.\n")
    configs = [
        uvicorn.Config(pc_app(hub), host="0.0.0.0" if box else "127.0.0.1", port=pc_port, log_level="warning"),
        uvicorn.Config(phone_app(hub), host="0.0.0.0", port=phone_port, log_level="warning",
                       ssl_certfile=str(cert), ssl_keyfile=str(key)),
        uvicorn.Config(landing_app(hub), host="0.0.0.0", port=landing_port, log_level="warning"),
    ]
    servers = [uvicorn.Server(c) for c in configs]

    async def main():
        await asyncio.gather(*(s.serve() for s in servers))

    if open_browser:
        threading.Timer(1.5, lambda: webbrowser.open(f"http://127.0.0.1:{pc_port}")).start()
    asyncio.run(main())
