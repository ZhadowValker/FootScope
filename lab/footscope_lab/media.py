"""Reading phone videos: exact frame times, rotation, and the sound track.

Phones record at slightly uneven frame rates, Android often saves .webm files
without a length, and portrait videos carry a rotation tag.  PyAV (which ships
its own FFmpeg, also on Windows) handles all of these; we keep every frame's
own timestamp instead of assuming a fixed frame rate.
"""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path
from typing import Iterator

import av
import numpy as np


@dataclass
class VideoInfo:
    path: str
    width: int           # after rotation
    height: int
    fps: float           # average frames per second
    n_frames: int
    duration: float      # seconds
    rotation: int        # degrees the picture is turned for display
    has_audio: bool
    audio_rate: int | None
    video_start: float   # seconds, start time of the first video frame in the file
    audio_start: float | None


def _rotation(stream, container=None) -> int:
    """Degrees to turn the picture clockwise for display (0, 90, 180, 270)."""
    if container is not None:
        try:
            for frame in container.decode(stream):
                r = getattr(frame, "rotation", None)      # PyAV >= 14 reads the display matrix here
                if r is not None:
                    return int(round(-float(r))) % 360
                break
        except Exception:
            pass
    try:
        dm = stream.side_data.get("DISPLAYMATRIX") if hasattr(stream, "side_data") else None
        if dm is not None:
            return int(round(-float(dm))) % 360
    except Exception:
        pass
    meta = getattr(stream, "metadata", {}) or {}
    try:
        return int(meta.get("rotate", 0)) % 360
    except (TypeError, ValueError):
        return 0


def frame_times(path: str | Path) -> np.ndarray:
    """Timestamp (seconds) of every video frame, from the file itself."""
    with av.open(str(path)) as c:
        vs = c.streams.video[0]
        ts = []
        for pkt in c.demux(vs):
            if pkt.pts is None or pkt.size == 0:
                continue
            ts.append(float(pkt.pts * pkt.time_base))
        ts.sort()
    return np.array(ts)


def probe(path: str | Path) -> VideoInfo:
    path = str(path)
    with av.open(path) as c0:
        rot = _rotation(c0.streams.video[0], c0)
    with av.open(path) as c:
        vs = c.streams.video[0]
        w, h = vs.codec_context.width, vs.codec_context.height
        if rot in (90, 270):
            w, h = h, w
        a = c.streams.audio[0] if c.streams.audio else None
        v_start = float(vs.start_time * vs.time_base) if vs.start_time is not None else 0.0
        a_start = float(a.start_time * a.time_base) if (a is not None and a.start_time is not None) else (0.0 if a else None)
        a_rate = a.codec_context.sample_rate if a else None
    ts = frame_times(path)
    n = len(ts)
    dur = float(ts[-1] - ts[0]) if n > 1 else 0.0
    fps = (n - 1) / dur if dur > 0 else 30.0
    return VideoInfo(path, int(w), int(h), float(fps), n, dur, rot, a is not None, a_rate, v_start, a_start)


def iter_frames(path: str | Path, every: int = 1) -> Iterator[tuple[int, float, np.ndarray]]:
    """Yield (index, time_seconds, BGR image) for each frame, upright."""
    with av.open(str(path)) as c:
        vs = c.streams.video[0]
        vs.thread_type = "AUTO"
        rot = None
        i = 0
        for frame in c.decode(vs):
            if rot is None:
                r = getattr(frame, "rotation", None)
                rot = int(round(-float(r))) % 360 if r is not None else _rotation(vs)
            if i % every == 0:
                img = frame.to_ndarray(format="bgr24")
                if rot == 90:
                    img = np.ascontiguousarray(np.rot90(img, 3))
                elif rot == 180:
                    img = np.ascontiguousarray(img[::-1, ::-1])
                elif rot == 270:
                    img = np.ascontiguousarray(np.rot90(img, 1))
                t = float(frame.pts * frame.time_base) if frame.pts is not None else i / 30.0
                yield i, t, img
            i += 1


def read_frame(path: str | Path, index: int) -> np.ndarray | None:
    for i, _, img in iter_frames(path):
        if i == index:
            return img
    return None


def read_audio(path: str | Path, rate: int = 48000) -> tuple[np.ndarray, float] | None:
    """Mono sound track as float32 at ``rate``, plus the file time (s) of its first sample."""
    with av.open(str(path)) as c:
        if not c.streams.audio:
            return None
        a = c.streams.audio[0]
        res = av.AudioResampler(format="flt", layout="mono", rate=rate)
        chunks, start = [], None
        for frame in c.decode(a):
            if start is None and frame.pts is not None:
                start = float(frame.pts * frame.time_base)
            for f in res.resample(frame):
                chunks.append(f.to_ndarray().reshape(-1))
        for f in res.resample(None):
            chunks.append(f.to_ndarray().reshape(-1))
    if not chunks:
        return None
    return np.concatenate(chunks).astype(np.float32), float(start or 0.0)
