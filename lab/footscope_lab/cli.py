"""Command line: `footscope-lab serve | process | demo | board | models | selftest`."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path


def _print_summary(r: dict) -> None:
    print("\nResults (core measures):")
    for m in r["metrics"]:
        if m["tier"] != "core" or m["value"] is None:
            continue
        print(f"  {m['name']:<40} {m['value']:>9.3f} {m['unit']:<12} {m.get('status', '')}")
    for q in r["quality"]:
        print(f"  [{q['level']}] {q['text']} {q['action']}")


def main(argv=None) -> int:
    p = argparse.ArgumentParser(prog="footscope-lab", description="FootScope Lab: free 2-phone walking lab")
    sub = p.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("serve", help="start the app (PC screen + phone pages)")
    s.add_argument("--pc-port", type=int, default=8080)
    s.add_argument("--phone-port", type=int, default=8443)
    s.add_argument("--landing-port", type=int, default=8088)
    s.add_argument("--no-browser", action="store_true")
    s.add_argument("--box", action="store_true", help="camera box: record two USB cameras on this computer (e.g. Raspberry Pi 4B)")
    sub.add_parser("cameras", help="list the USB cameras this computer can see")

    pr = sub.add_parser("process", help="process videos from the command line")
    pr.add_argument("--video", action="append", required=True, help="NAME=path, e.g. A=walk_a.mp4 (2 or more)")
    pr.add_argument("--calibration", required=True, help="cameras.json, a Qualisys .qca.txt, or NAME=board_photo.jpg pairs file")
    pr.add_argument("--out", required=True)
    pr.add_argument("--backend", default="mediapipe", choices=["mediapipe", "rtmpose", "sidecar"])
    pr.add_argument("--sync", default="auto", choices=["auto", "none"])
    pr.add_argument("--belt-speed", type=float, default=None, help="treadmill speed in m/s")

    sub.add_parser("demo", help="run the engine on the bundled 4-camera sample and print the result")
    b = sub.add_parser("board", help="save the printable calibration board as a PDF")
    b.add_argument("--paper", default="A3", choices=["A4", "A3", "A2", "Letter"])
    b.add_argument("--out", default=None)
    sub.add_parser("models", help="download the AI model files (needs internet once)")
    sub.add_parser("selftest", help="check this computer can run FootScope Lab (no internet needed)")

    a = p.parse_args(argv)

    if a.cmd == "serve":
        from .server import serve
        serve(a.pc_port, a.phone_port, a.landing_port, open_browser=not a.no_browser, box=a.box)
        return 0

    if a.cmd == "cameras":
        from .capture import list_cameras
        cams = list_cameras()
        for c in cams:
            print(f"  {c['device']:<14} {c['name']}")
        print(f"{len(cams)} camera(s) found." + ("" if len(cams) >= 2 else " Plug in two USB cameras."))
        return 0

    if a.cmd == "process":
        from . import calibration, pipeline
        vids = dict(v.split("=", 1) for v in a.video)
        cams = calibration.load_cameras(a.calibration)
        r = pipeline.run(vids, cams, a.out, backend=a.backend, sync_mode=a.sync,
                         session={"belt_speed": a.belt_speed, "subject_code": "command line"},
                         progress=lambda st, f, t: print(f"  {t} {f:4.0%}", end="\r"))
        _print_summary(r)
        print(f"\nReport: {Path(a.out) / 'report.html'}")
        return 0

    if a.cmd == "demo":
        from . import calibration, pipeline
        here = Path(__file__).resolve().parent.parent / "samples" / "pose2sim_demo"
        cams = calibration.load_cameras(here / "Calib.qca.txt")
        vids = {c: str(here / "videos" / f"{c}.mp4") for c in ("cam01", "cam04")}
        out = Path.cwd() / "footscope-demo-output"
        r = pipeline.run(vids, cams, out, sync_mode="none", progress=lambda st, f, t: print(f"  {t} {f:4.0%}", end="\r"))
        print(json.dumps({k: r[k] for k in ("reprojection_px", "valid_3d_fraction", "bones", "floor")}, indent=1))
        print(f"\nThe sample shows balancing, not walking, so walking measures are empty. Report: {out / 'report.html'}")
        return 0

    if a.cmd == "board":
        from .printables import board_pdf
        out = Path(a.out or f"footscope-board-{a.paper}.pdf")
        out.write_bytes(board_pdf(a.paper))
        print(f"Saved {out}. Print at 100 % size (no 'fit to page').")
        return 0

    if a.cmd == "models":
        from . import keypoints
        for v in ("heavy", "full", "lite"):
            print("Model:", keypoints.model_path(v))
        try:
            import rtmlib  # noqa: F401
            print("RTMPose is installed; its model files download on first use.")
        except ImportError:
            pass
        return 0

    if a.cmd == "selftest":
        return selftest()
    return 1


def selftest() -> int:
    """Quick offline check: maths, video reading/writing, a synthetic walk end to end."""
    import tempfile

    from . import keypoints, metrics, pipeline, synth
    ok = True
    print("FootScope Lab self-test")
    with tempfile.TemporaryDirectory() as td:
        d = Path(td)
        p = synth.GaitParams(duration=5.0)
        t, X, truth = synth.walker(p)
        cams = synth.two_phone_rig()
        kps = synth.film(cams, X)
        vids = {}
        for c, kp in zip(cams, kps):
            path = d / f"{c.name}.mp4"
            synth.write_phone_video(path, kp, p.fps, chirp_at_s=0.6)
            vids[c.name] = str(path)
        r = pipeline.run(vids, [c.scaled_to(192, 108) for c in cams], d / "out", backend="sidecar")
        sl = metrics.metric(r, "step_length")["value"]
        good = sl is not None and abs(sl - truth["step_length_m"]) < 0.03
        ok &= good
        print(f"  synthetic walk: step length {sl} m (true {truth['step_length_m']:.3f}) -> {'OK' if good else 'FAILED'}")
        print(f"  sync: {r['sync']['method']}")
    try:
        mp = keypoints.model_path("heavy", download=False)
        print(f"  AI model file: {mp} OK")
    except FileNotFoundError as e:
        ok = False
        print(f"  AI model file missing: {e}")
    try:
        import mediapipe  # noqa: F401
        print("  MediaPipe: OK")
    except Exception as e:
        ok = False
        print(f"  MediaPipe could not load: {e}")
    print("RESULT:", "everything works" if ok else "something is wrong (see above)")
    return 0 if ok else 2


if __name__ == "__main__":
    sys.exit(main())
