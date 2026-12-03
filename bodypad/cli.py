"""bodypad CLI: run | record | tester."""
from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import numpy as np

from .clip import load_landmarks, read_video, save_landmarks
from .pipeline import Pipeline, Step
from .profile import ProfileError, load_profile
from .sinks import Tester, UdpSink, render
from .types import BUTTON_INTENTS


def pct(xs: list[float], q: float) -> float:
    return float(np.percentile(xs, q)) if xs else float("nan")


def summarize(steps: list[Step], recv_ms: list[float]) -> dict:
    cols = {"pose_ms": [s.pose_ms for s in steps], "intent_ms": [s.intent_ms for s in steps],
            "send_ms": [s.send_ms for s in steps], "total_ms": [s.total_ms for s in steps],
            "received_ms": recv_ms}
    out: dict = {"frames": len(steps),
                 "tracked_frames": sum(s.intent.tracking for s in steps),
                 "frames_with": {n: sum(bool(getattr(s.intent, n)) for s in steps) for n in BUTTON_INTENTS},
                 "max_stick": {"move_y": round(max((s.intent.move[1] for s in steps), default=0.0), 2),
                               "move_x_abs": round(max((abs(s.intent.move[0]) for s in steps), default=0.0), 2)}}
    for k, v in cols.items():
        if v:
            out[k] = {"p50": round(pct(v, 50), 3), "p95": round(pct(v, 95), 3), "max": round(max(v), 3)}
    return out


def _source(arg: str):
    return int(arg[4:]) if arg.startswith("cam:") else arg


def cmd_run(a: argparse.Namespace) -> int:
    profile = load_profile(a.profile)
    sinks, udp, tester = [], None, None
    if a.udp:
        host, _, port = a.udp.rpartition(":")
        udp = UdpSink(host or "127.0.0.1", int(port))
        sinks.append(udp)
    if a.loopback:
        tester = Tester("127.0.0.1", 0)
        lb = UdpSink("127.0.0.1", tester.port)
        sinks.append(lb)
    steps: list[Step] = []
    recv_ms: list[float] = []
    writer = None

    def after(step: Step) -> None:
        steps.append(step)
        if tester is not None and tester.poll(0.05):
            recv_ms.append(tester.latency_ms[-1])
        if a.print:
            print(render(step.pad), flush=True)

    if a.landmarks:
        pipe = Pipeline(profile, None, sinks)
        for fr in load_landmarks(a.landmarks):
            after(pipe.step_frame(fr))
    else:
        from .pose import Tracker

        tracker = Tracker(pose=a.pose_model, hands=not a.no_hands)
        pipe = Pipeline(profile, tracker.track, sinks)
        start = time.perf_counter()
        for rgb, ts in read_video(_source(a.source)):
            if a.realtime:
                time.sleep(max(0.0, ts - (time.perf_counter() - start)))
            frame, step = pipe.step_image(rgb, ts)
            after(step)
            if a.hud:
                import cv2

                from .hud import draw
                img = draw(rgb[:, :, ::-1], frame, step)
                if writer is None:
                    Path(a.hud).parent.mkdir(parents=True, exist_ok=True)
                    h, w = img.shape[:2]
                    writer = cv2.VideoWriter(a.hud, cv2.VideoWriter_fourcc(*"mp4v"), 30, (w, h))
                writer.write(img)
            if a.max_frames and len(steps) >= a.max_frames:
                break
        tracker.close()
    if writer is not None:
        writer.release()
    report = summarize(steps, recv_ms)
    report["profile"] = profile.name
    print(json.dumps(report, indent=2))
    if a.report:
        Path(a.report).write_text(json.dumps(report, indent=2) + "\n")
    return 0


def cmd_record(a: argparse.Namespace) -> int:
    from .pose import Tracker

    tracker = Tracker(pose=a.pose_model, hands=not a.no_hands)
    frames = [tracker.track(rgb, ts, int(ts * 1e9)) for rgb, ts in read_video(_source(a.source))]
    tracker.close()
    save_landmarks(a.out, frames)
    print(f"{len(frames)} frames -> {a.out}")
    return 0


def cmd_tester(a: argparse.Namespace) -> int:
    t = Tester(a.host, a.port)
    print(f"listening udp://{a.host}:{t.port}", flush=True)
    t.serve(idle_timeout=a.idle)
    return 0


def cmd_adapters(a: argparse.Namespace) -> int:
    """Same recorded clip through every adapter's receiver; prints one summary per receiver."""
    import tempfile

    import os

    from .bench import c_probe_cmd, node_probe_cmd, qt_probe_cmd, run_probe, run_python

    profile, frames = load_profile(a.profile), load_landmarks(a.landmarks)
    results = [run_python(frames, profile)]
    with tempfile.TemporaryDirectory() as d:
        for name, cmd in (("chiaki-ng", lambda: c_probe_cmd(Path(d))), ("greenlight", node_probe_cmd)):
            try:
                results.append(run_probe(name, cmd(), frames, profile))
            except RuntimeError as e:
                print(f"skip {name}: {e}", file=sys.stderr)
        # the real Qt adapter, built from a patched chiaki-ng tree (BODYPAD_CHIAKI_SRC); paced so Qt does not coalesce
        if os.environ.get("BODYPAD_CHIAKI_SRC"):
            try:
                cmd = qt_probe_cmd(Path(d) / "qt", Path(os.environ["BODYPAD_CHIAKI_SRC"]))
                results.append(run_probe("chiaki-ng-qt", cmd, frames, profile, pace_s=0.004))
            except RuntimeError as e:
                print(f"skip chiaki-ng-qt: {e}", file=sys.stderr)
    out = [r.summary() for r in results]
    print(json.dumps(out, indent=2))
    return 0 if all(r.identical for r in results) else 1


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="bodypad", description=__doc__)
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p: argparse.ArgumentParser) -> None:
        p.add_argument("--pose-model", choices=["lite", "full", "heavy"], default="lite")
        p.add_argument("--no-hands", action="store_true", help="skip hand tracking (faster; aim uses arm-point fallback)")

    r = sub.add_parser("run", help="track a video/camera and drive a pad")
    r.add_argument("source", nargs="?", default="cam:0", help="video file or cam:<index>")
    r.add_argument("--landmarks", help="replay a recorded .npz instead of tracking")
    r.add_argument("--profile", default="gta6")
    r.add_argument("--udp", help="send wire v1 to host:port (chiaki-ng patch)")
    r.add_argument("--loopback", action="store_true", help="also send to an in-process tester and time receive")
    r.add_argument("--hud", help="write a debug HUD video here (no window is ever opened)")
    r.add_argument("--realtime", action="store_true", help="pace a file at its own fps")
    r.add_argument("--max-frames", type=int, default=0)
    r.add_argument("--print", action="store_true", help="print pad state every frame")
    r.add_argument("--report", help="write the latency report JSON here")
    common(r)
    r.set_defaults(fn=cmd_run)

    c = sub.add_parser("record", help="track a video and save landmarks (.npz)")
    c.add_argument("source")
    c.add_argument("out")
    common(c)
    c.set_defaults(fn=cmd_record)

    t = sub.add_parser("tester", help="listen for wire v1 and print pad state")
    t.add_argument("--host", default="127.0.0.1")
    t.add_argument("--port", type=int, default=9944)
    t.add_argument("--idle", type=float, default=30.0, help="exit after this many idle seconds")
    t.set_defaults(fn=cmd_tester)

    d = sub.add_parser("adapters", help="run a landmark clip through every adapter receiver and compare")
    d.add_argument("landmarks", help=".npz landmark clip")
    d.add_argument("--profile", default="gta6")
    d.set_defaults(fn=cmd_adapters)

    a = ap.parse_args(argv)
    try:
        return a.fn(a)
    except (ProfileError, OSError) as e:
        print(f"bodypad: {e}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())
