"""Output adapters. A sink is `(PadState, seq, t_capture_ns) -> None`.

UdpSink  -> chiaki-ng patch (adapters/chiaki-ng) or any receiver of wire v1.
Tester   -> a UDP listener that renders pad state as text, the "gamepad
            tester" target. It also measures send->receive latency on loopback.
"""
from __future__ import annotations

import socket
import time
from collections.abc import Callable

from .gamepad import ANALOG_TRIGGERS, BUTTON_BITS, WIRE_SIZE, PadState, pack, unpack


class UdpSink:
    def __init__(self, host: str = "127.0.0.1", port: int = 9944):
        self.addr = (host, port)
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    def __call__(self, state: PadState, seq: int, t_ns: int) -> None:
        self._sock.sendto(pack(state, seq, t_ns), self.addr)

    def close(self) -> None:
        self._sock.close()


def render(state: PadState) -> str:
    """One-line text view of a pad."""
    held = [n for n in BUTTON_BITS if state.buttons & BUTTON_BITS[n]]
    held += [n for n in ANALOG_TRIGGERS if getattr(state, n)]
    return (f"L({state.lx / 32767:+.2f},{state.ly / 32767:+.2f}) "
            f"R({state.rx / 32767:+.2f},{state.ry / 32767:+.2f}) "
            f"L2={state.l2:3d} R2={state.r2:3d} [{' '.join(held)}]")


class Tester:
    """Listens on UDP, validates packets, keeps the last state and latency samples."""

    def __init__(self, host: str = "127.0.0.1", port: int = 9944):
        self._sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self._sock.bind((host, port))
        self.port = self._sock.getsockname()[1]
        self.state = PadState()
        self.received = 0
        self.dropped = 0          # bad packets
        self.latency_ms: list[float] = []   # capture -> received, same host clock only
        self._last_seq: int | None = None
        self.lost = 0             # gaps in seq

    def poll(self, timeout: float = 0.0) -> bool:
        """Receive one packet if available. True if a valid one arrived."""
        self._sock.settimeout(timeout if timeout > 0 else 0.0)
        try:
            data, _ = self._sock.recvfrom(2 * WIRE_SIZE)
        except (BlockingIOError, TimeoutError, socket.timeout):
            return False
        now = time.perf_counter_ns()
        try:
            state, seq, t_ns = unpack(data)
        except ValueError:
            self.dropped += 1
            return False
        if self._last_seq is not None and seq > self._last_seq + 1:
            self.lost += seq - self._last_seq - 1
        self._last_seq = seq
        self.state = state
        self.received += 1
        self.latency_ms.append((now - t_ns) * 1e-6)
        return True

    def serve(self, on_state: Callable[[PadState], None] = lambda s: print(render(s), flush=True),
              idle_timeout: float = 2.0) -> None:
        last = time.monotonic()
        while time.monotonic() - last < idle_timeout:
            if self.poll(0.1):
                last = time.monotonic()
                on_state(self.state)

    def close(self) -> None:
        self._sock.close()
