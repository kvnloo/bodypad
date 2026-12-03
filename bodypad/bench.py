"""Run one recorded clip through the pipeline into any wire-v1 receiver and compare what arrives.

A receiver is either the in-process Python Tester or a subprocess probe (the C parser that the
chiaki-ng adapter compiles in, the Node parser the Greenlight adapter ships). Probes print one line
per packet: `seq buttons lx ly rx ry l2 r2 latency_ns`, latency measured against the packet's
t_capture_ns on the shared wire clock (CLOCK_MONOTONIC; CLOCK_MONOTONIC_RAW on macOS; same host only).

Same clip, same profile, every receiver: the states that arrive must equal the states sent.
"""
from __future__ import annotations

import shutil
import socket
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path

import numpy as np

from .gamepad import PadState
from .pipeline import Pipeline
from .profile import Profile
from .sinks import Tester, UdpSink
from .types import Frame


@dataclass(frozen=True)
class Result:
    receiver: str
    sent: list[PadState]
    received: list[PadState]
    latency_ms: list[float]     # t_capture -> receiver parsed the datagram
    pipeline_ms: list[float]    # t_capture -> packet handed to the socket

    @property
    def identical(self) -> bool:
        return self.sent == self.received

    def summary(self) -> dict:
        def pq(xs):
            if not xs:
                return None
            return {"p50": round(float(np.percentile(xs, 50)), 3), "p95": round(float(np.percentile(xs, 95)), 3)}
        return {"receiver": self.receiver, "frames": len(self.sent), "received": len(self.received),
                "identical": self.identical, "pipeline_ms": pq(self.pipeline_ms),
                "to_receiver_ms": pq(self.latency_ms)}


ADAPTERS = Path(__file__).resolve().parent.parent / "adapters"


def c_probe_cmd(build_dir: Path) -> list[str]:
    """Compile the chiaki-ng adapter's parser into a probe; returns its command line."""
    cc = shutil.which("cc") or shutil.which("gcc") or shutil.which("clang")
    if cc is None:
        raise RuntimeError("no C compiler")
    exe = build_dir / "bodypad_udp_probe"
    subprocess.run([cc, "-Wall", "-Werror", "-std=c99", "-o", str(exe),
                    str(ADAPTERS / "chiaki-ng" / "bodypad_udp_probe.c")], check=True)
    return [str(exe)]


def node_probe_cmd() -> list[str]:
    node = shutil.which("node")
    if node is None:
        raise RuntimeError("no node")
    return [node, str(ADAPTERS / "greenlight" / "probe.js")]


def qt_probe_cmd(build_dir: Path, chiaki_src: Path) -> list[str]:
    """Build the real BodypadInput (Qt) out of a patched chiaki-ng tree; returns its command line.

    This probe reports states only (BodypadInput does not expose seq/t_capture), so no receiver latency.
    """
    cmake = shutil.which("cmake")
    if cmake is None:
        raise RuntimeError("no cmake")
    prefix = subprocess.run(["brew", "--prefix", "qt"], capture_output=True, text=True).stdout.strip() if shutil.which("brew") else ""
    cfg = [cmake, "-S", str(ADAPTERS / "chiaki-ng" / "test"), "-B", str(build_dir), f"-DCHIAKI_SRC={chiaki_src}"]
    if prefix:
        cfg.append(f"-DCMAKE_PREFIX_PATH={prefix}")
    for cmd in (cfg, [cmake, "--build", str(build_dir)]):
        r = subprocess.run(cmd, capture_output=True, text=True)
        if r.returncode:
            raise RuntimeError(f"qt probe build failed: {r.stderr[-300:]}{r.stdout[-300:]}")
    return [str(build_dir / "bodypad_input_probe")]


def _free_port() -> int:
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


def _send(frames: list[Frame], profile: Profile, port: int, pace_s: float) -> tuple[list[PadState], list[float]]:
    sink = UdpSink("127.0.0.1", port)
    pipe = Pipeline(profile, None, [sink])
    sent, total = [], []
    for fr in frames:
        step = pipe.step_frame(fr)
        sent.append(step.pad)
        total.append(step.total_ms)
        time.sleep(pace_s)
    sink.close()
    return sent, total


def run_python(frames: list[Frame], profile: Profile, pace_s: float = 0.0005) -> Result:
    tester = Tester("127.0.0.1", 0)
    sink = UdpSink("127.0.0.1", tester.port)
    pipe = Pipeline(profile, None, [sink])
    sent, total, got = [], [], []
    for fr in frames:
        step = pipe.step_frame(fr)
        sent.append(step.pad)
        total.append(step.total_ms)
        if tester.poll(0.05):
            got.append(tester.state)
        time.sleep(pace_s)
    sink.close(); tester.close()
    return Result("python", sent, got, tester.latency_ms, total)


def run_probe(name: str, cmd: list[str], frames: list[Frame], profile: Profile, pace_s: float = 0.0005) -> Result:
    port = _free_port()
    proc = subprocess.Popen([*cmd, str(port), str(len(frames))], stdout=subprocess.PIPE, text=True)
    try:
        if proc.stdout.readline().strip() != "ready":
            raise RuntimeError(f"{name} probe did not start")
        sent, total = _send(frames, profile, port, pace_s)
        out, _ = proc.communicate(timeout=10)
    finally:
        if proc.poll() is None:
            proc.kill()
    got, lat = [], []
    for line in out.splitlines():
        f = line.split()
        if f == ["idle"]:      # the receiver idled the pad after the last packet (not a packet)
            continue
        if len(f) == 9:
            f, ns = f[1:8], int(f[8])
            lat.append(ns * 1e-6)
        got.append(PadState(*map(int, f)))
    return Result(name, sent, got, lat, total)
