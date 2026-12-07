"""Camera box: record two USB cameras on one computer (for example a Raspberry Pi 4B).

Both cameras are stamped against the SAME clock and the SAME start time, so the
two videos line up exactly – no beep and no movement matching needed.

Cameras are opened with PyAV (FFmpeg inside):
* Linux / Raspberry Pi: "/dev/video0" style devices (V4L2), MJPEG asked for, so two cameras
  fit on the Pi's shared USB connection.
* Windows: "video=<camera name>" (DirectShow).
* Tests: "lavfi:testsrc2=size=640x360:rate=30" (a computer-made test picture).
MJPEG (or H.264) from the camera is stored as it comes (no re-encoding, light on the CPU);
other formats are compressed to MJPEG.
"""

from __future__ import annotations

import io
import json
import sys
import threading
import time
from fractions import Fraction
from pathlib import Path

import av

TIME_BASE = Fraction(1, 1000)       # file times in milliseconds


def list_cameras() -> list[dict]:
    """USB cameras this computer can see."""
    out = []
    if sys.platform.startswith("linux"):
        base = Path("/sys/class/video4linux")
        if base.exists():
            for d in sorted(base.iterdir(), key=lambda p: int("".join(c for c in p.name if c.isdigit()) or 0)):
                try:
                    if (d / "index").read_text().strip() != "0":      # each USB camera also has a metadata node
                        continue
                    name = (d / "name").read_text().strip()
                except OSError:
                    continue
                if "bcm2835" in name or "unicam" in name or "codec" in name.lower() or "isp" in name.lower():
                    continue                                           # Pi's internal video blocks, not cameras
                out.append({"device": f"/dev/{d.name}", "name": name})
    elif sys.platform.startswith("win"):
        try:
            import subprocess
            r = subprocess.run(["ffmpeg", "-hide_banner", "-list_devices", "true", "-f", "dshow", "-i", "dummy"],
                               capture_output=True, text=True, timeout=10)
            for line in r.stderr.splitlines():
                if "(video)" in line and '"' in line:
                    n = line.split('"')[1]
                    out.append({"device": f"video={n}", "name": n})
        except Exception:
            pass
    return out


def _open(device: str, size: str, fps: int):
    if device.startswith("lavfi:"):
        return av.open(device[6:], format="lavfi")
    if device.startswith("video="):
        return av.open(device, format="dshow", options={"video_size": size, "framerate": str(fps), "vcodec": "mjpeg"})
    if device.startswith("file:"):                    # replay a file in real time (tests)
        return av.open(device[5:])
    return av.open(device, format="v4l2", options={"input_format": "mjpeg", "video_size": size, "framerate": str(fps)})


class Recorder:
    """Records one camera into a .mkv file until stop() is called."""

    def __init__(self, device: str, path: str | Path, t0: float, size: str = "1280x720", fps: int = 30):
        self.device, self.path, self.t0, self.size, self.fps = device, Path(path), t0, size, fps
        self.frames = 0
        self.first_time = None
        self.error: str | None = None
        self._stop = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)

    def start(self) -> "Recorder":
        self._thread.start()
        return self

    def stop(self, timeout: float = 5.0) -> dict:
        self._stop.set()
        self._thread.join(timeout)
        return self.info()

    def info(self) -> dict:
        return {"device": self.device, "file": self.path.name, "frames": self.frames, "first_time": self.first_time,
                "error": self.error, "size": self.size, "fps_asked": self.fps}

    def _run(self) -> None:
        try:
            src = _open(self.device, self.size, self.fps)
        except Exception as e:
            self.error = f"Camera {self.device} could not be opened: {e}"
            return
        try:
            vin = src.streams.video[0]
            out = av.open(str(self.path), "w", format="matroska")
            copy = vin.codec_context.name in ("mjpeg", "h264")
            if copy:
                vout = out.add_stream_from_template(vin)
            else:
                vout = out.add_stream("mjpeg", rate=self.fps)
                vout.width, vout.height = vin.codec_context.width, vin.codec_context.height
                vout.pix_fmt = "yuvj420p"
                vout.codec_context.time_base = TIME_BASE
                vout.options = {"qscale": "4"}
            vout.time_base = TIME_BASE
            last = -1
            replay = self.device.startswith(("file:", "lavfi:"))     # test sources: play in real time
            t_start = time.time()
            for pkt in src.demux(vin):
                if self._stop.is_set():
                    break
                if pkt.size == 0:
                    continue
                now = time.time()                     # one shared clock for every camera on this computer
                if replay and pkt.pts is not None:    # play files at their own speed
                    due = t_start + float(pkt.pts * pkt.time_base)
                    if due > now:
                        time.sleep(due - now)
                    now = time.time()
                ms = int(round((now - self.t0) * 1000))
                if ms <= last:
                    ms = last + 1
                last = ms
                if self.first_time is None:
                    self.first_time = now - self.t0
                if copy:
                    pkt.stream = vout
                    pkt.pts = pkt.dts = ms
                    pkt.time_base = TIME_BASE
                    out.mux(pkt)
                else:
                    for fr in pkt.decode():
                        fr = fr.reformat(format="yuvj420p")
                        fr.pts = ms
                        fr.time_base = TIME_BASE
                        for p in vout.encode(fr):
                            out.mux(p)
                self.frames += 1
            if not copy:
                for p in vout.encode():
                    out.mux(p)
            out.close()
        except Exception as e:
            self.error = f"Recording from {self.device} stopped: {e}"
        finally:
            src.close()


class Box:
    """Two (or more) USB cameras, recorded together. Roles are A, B, ..."""

    def __init__(self, devices: dict[str, str] | None = None, size: str = "1280x720", fps: int = 30):
        self.devices = devices or {}
        self.size, self.fps = size, fps
        self.recorders: dict[str, Recorder] = {}
        self.t0: float | None = None
        self.lock = threading.Lock()
        self._snap_cache: dict[str, tuple[float, bytes]] = {}

    @property
    def recording(self) -> bool:
        return bool(self.recorders)

    def start(self, folder: str | Path) -> dict:
        with self.lock:
            if self.recorders:
                return {"ok": False, "text": "Already recording."}
            if len(self.devices) < 2:
                return {"ok": False, "text": "Two cameras are needed. Choose Camera A and Camera B first."}
            folder = Path(folder)
            folder.mkdir(parents=True, exist_ok=True)
            self.t0 = time.time()
            for role, dev in self.devices.items():
                self.recorders[role] = Recorder(dev, folder / f"{role}.mkv", self.t0, self.size, self.fps).start()
            return {"ok": True, "t0": self.t0}

    def stop(self, folder: str | Path) -> dict:
        with self.lock:
            infos = {role: r.stop() for role, r in self.recorders.items()}
            self.recorders = {}
        (Path(folder) / "capture.json").write_text(json.dumps({"clock": "shared", "t0": self.t0, "cameras": infos}, indent=1))
        return infos

    def status(self) -> dict:
        return {role: (self.recorders[role].info() if role in self.recorders else {"device": dev}) for role, dev in self.devices.items()}

    def snapshot(self, role: str, max_age: float = 1.5, full: bool = False) -> bytes | None:
        """One JPEG picture from a camera (not possible while that camera is recording)."""
        if role not in self.devices or self.recording:
            return None
        key = role + ("F" if full else "")
        hit = self._snap_cache.get(key)
        if hit and time.time() - hit[0] < max_age:
            return hit[1]
        try:
            src = _open(self.devices[role], self.size, self.fps)
            try:
                img = None
                for i, fr in enumerate(src.decode(video=0)):
                    img = fr
                    if i >= 2:                      # let the camera settle its exposure
                        break
            finally:
                src.close()
            if img is None:
                return None
            pil = img.to_image()
            if not full:
                pil.thumbnail((480, 480))
            buf = io.BytesIO()
            pil.save(buf, "JPEG", quality=90 if full else 70)
            data = buf.getvalue()
            self._snap_cache[key] = (time.time(), data)
            return data
        except Exception:
            return None
