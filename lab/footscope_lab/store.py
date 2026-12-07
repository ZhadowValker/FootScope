"""Where FootScope Lab keeps its data (can be an external drive).

Layout (schema 1):
  <data>/sessions/<session_id>/session.json            patient code, details, consent, phones
  <data>/sessions/<session_id>/calibration/<cam>.jpg     board photos
  <data>/sessions/<session_id>/calibration/cameras.json  where each camera is
  <data>/sessions/<session_id>/trials/<walk>/raw/<cam>.<ext>      original videos (never changed)
  <data>/sessions/<session_id>/trials/<walk>/work/                 re-creatable files
  <data>/sessions/<session_id>/trials/<walk>/results/              results.json, report.html, points3d.json
Every JSON file is written to a temporary file first and then swapped in, so a power cut
never leaves a half-written file.
"""

from __future__ import annotations

import json
import os
import random
import re
import shutil
import sys
import time
from pathlib import Path

SCHEMA = 1
DEFAULT_SETTINGS = {
    "data_dir": "",
    "board": "A3",
    "backend": "mediapipe",
    "voice": True,
    "look": "clinic",
    "beep_volume": 0.8,
    "show_experimental": False,
    "clinic_name": "",
    "model_variant": "heavy",        # MediaPipe size: heavy (best), full (Raspberry Pi), lite (fastest)
    "box_devices": {},               # camera box: {"A": "/dev/video0", "B": "/dev/video2"}
    "box_size": "1280x720",
    "box_fps": 30,
    "box_pin": "",                   # camera box: PIN that tablets/phones type to open the screen
}


def config_dir() -> Path:
    if os.environ.get("FOOTSCOPE_CONFIG"):
        return Path(os.environ["FOOTSCOPE_CONFIG"])
    if sys.platform.startswith("win"):
        return Path(os.environ.get("APPDATA", Path.home())) / "FootScopeLab"
    return Path.home() / ".config" / "footscope-lab"


def write_json(path: str | Path, data) -> None:
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + f".tmp{os.getpid()}")
    tmp.write_text(json.dumps(data, indent=1, ensure_ascii=False), encoding="utf-8")
    os.replace(tmp, path)


def read_json(path: str | Path, default=None):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8"))
    except (FileNotFoundError, json.JSONDecodeError):
        return default


def load_settings() -> dict:
    s = dict(DEFAULT_SETTINGS)
    s.update(read_json(config_dir() / "settings.json", {}) or {})
    if os.environ.get("FOOTSCOPE_DATA"):
        s["data_dir"] = os.environ["FOOTSCOPE_DATA"]
    if not s["data_dir"]:
        s["data_dir"] = str(Path.home() / "FootScopeLab-data")
    return s


def save_settings(s: dict) -> None:
    write_json(config_dir() / "settings.json", {k: s.get(k, v) for k, v in DEFAULT_SETTINGS.items()})


class Store:
    def __init__(self, data_dir: str | Path):
        self.root = Path(data_dir)

    # ----------------------------------------------------------- checks
    def check(self) -> dict:
        """Is the data folder there and can we write to it? (external drives get unplugged)"""
        try:
            self.root.mkdir(parents=True, exist_ok=True)
            probe = self.root / ".write-test"
            probe.write_text("ok")
            probe.unlink()
            free = shutil.disk_usage(self.root).free
            return {"ok": True, "path": str(self.root), "free_gb": round(free / 1e9, 1)}
        except OSError as e:
            return {"ok": False, "path": str(self.root), "error": str(e)}

    # ----------------------------------------------------------- sessions
    @property
    def sessions_dir(self) -> Path:
        return self.root / "sessions"

    def session_dir(self, sid: str) -> Path:
        if not re.fullmatch(r"[A-Za-z0-9_-]{6,64}", sid):
            raise ValueError("bad session id")
        return self.sessions_dir / sid

    def create_session(self, subject_code: str, **details) -> dict:
        sid = time.strftime("%Y%m%d-%H%M%S") + "-" + "".join(random.choices("abcdefghjkmnpqrstuvwxyz23456789", k=4))
        s = {"schema": SCHEMA, "id": sid, "created": time.strftime("%Y-%m-%d %H:%M"),
             "subject_code": subject_code.strip() or "Patient", "age": None, "sex": None, "height_cm": None,
             "consent": False, "notes": "", "shoes": "", "walking_aid": "", "belt_speed": None,
             "phones": {}, "calibration": {"state": "none"}, "trials": []}
        s.update({k: v for k, v in details.items() if k in s})
        d = self.session_dir(sid)
        (d / "calibration").mkdir(parents=True, exist_ok=True)
        (d / "trials").mkdir(exist_ok=True)
        write_json(d / "session.json", s)
        return s

    def get(self, sid: str) -> dict | None:
        return read_json(self.session_dir(sid) / "session.json")

    def save(self, s: dict) -> None:
        write_json(self.session_dir(s["id"]) / "session.json", s)

    def update(self, sid: str, **changes) -> dict:
        s = self.get(sid)
        if s is None:
            raise KeyError(sid)
        s.update(changes)
        self.save(s)
        return s

    def list(self) -> list[dict]:
        out = []
        if self.sessions_dir.exists():
            for d in sorted(self.sessions_dir.iterdir(), reverse=True):
                s = read_json(d / "session.json")
                if s:
                    out.append(s)
        return out

    def delete(self, sid: str) -> None:
        shutil.rmtree(self.session_dir(sid), ignore_errors=True)

    # ----------------------------------------------------------- walks (trials)
    def add_trial(self, sid: str) -> dict:
        s = self.get(sid)
        n = len(s["trials"]) + 1
        t = {"id": f"walk-{n:02d}", "n": n, "created": time.strftime("%H:%M:%S"), "state": "new",
             "videos": {}, "sync": {}, "result": None}
        s["trials"].append(t)
        self.save(s)
        for sub in ("raw", "work", "results"):
            (self.trial_dir(sid, t["id"]) / sub).mkdir(parents=True, exist_ok=True)
        return t

    def trial_dir(self, sid: str, tid: str) -> Path:
        if not re.fullmatch(r"walk-\d{2,3}", tid):
            raise ValueError("bad walk id")
        return self.session_dir(sid) / "trials" / tid

    def update_trial(self, sid: str, tid: str, **changes) -> dict:
        s = self.get(sid)
        for t in s["trials"]:
            if t["id"] == tid:
                t.update(changes)
                self.save(s)
                return t
        raise KeyError(tid)

    def raw_videos(self, sid: str, tid: str) -> dict[str, Path]:
        raw = self.trial_dir(sid, tid) / "raw"
        out = {}
        for p in sorted(raw.glob("*")):
            if p.suffix.lower() in (".mp4", ".webm", ".mov", ".mkv", ".m4v") and not p.name.endswith(".part"):
                out[p.stem] = p
        return out
