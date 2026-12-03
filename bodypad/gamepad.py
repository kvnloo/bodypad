"""Virtual gamepad state, its wire format, and the Intent -> PadState mapping.

Button bits are chiaki-ng's CHIAKI_CONTROLLER_BUTTON_* (lib/include/chiaki/controller.h)
so the chiaki-ng receiver can copy `buttons` verbatim. Other adapters translate
from these bits. Wire format v1 is specified in docs/wire.md.
"""
from __future__ import annotations

import struct
import sys
import time
from dataclasses import dataclass

from .profile import Profile
from .types import AXIS_INTENTS, BUTTON_INTENTS, Intent

BUTTON_BITS = {
    "cross": 1 << 0, "circle": 1 << 1, "square": 1 << 2, "triangle": 1 << 3,
    "dpad_left": 1 << 4, "dpad_right": 1 << 5, "dpad_up": 1 << 6, "dpad_down": 1 << 7,
    "l1": 1 << 8, "r1": 1 << 9, "l3": 1 << 10, "r3": 1 << 11,
    "options": 1 << 12, "share": 1 << 13, "touchpad": 1 << 14, "ps": 1 << 15,
}
ANALOG_TRIGGERS = ("l2", "r2")

MAGIC = b"BPD1"
_WIRE = struct.Struct("<4sIQIhhhhBB2x")  # 32 bytes
WIRE_SIZE = _WIRE.size
assert WIRE_SIZE == 32


# t_capture_ns clock: CLOCK_MONOTONIC on Linux, CLOCK_MONOTONIC_RAW on macOS. The other probes read the same
# clock (C: clock_gettime, Node: process.hrtime, which is that clock on both). perf_counter_ns is a different
# clock on macOS (mach uptime), so it must not stamp or read packets.
_WIRE_CLOCK = time.CLOCK_MONOTONIC_RAW if sys.platform == "darwin" else time.CLOCK_MONOTONIC


def clock_ns() -> int:
    return time.clock_gettime_ns(_WIRE_CLOCK)


@dataclass(frozen=True)
class PadState:
    buttons: int = 0
    lx: int = 0   # int16, +right
    ly: int = 0   # int16, +down (stick convention: forward = negative)
    rx: int = 0
    ry: int = 0
    l2: int = 0   # uint8
    r2: int = 0

    def pressed(self, name: str) -> bool:
        if name in ANALOG_TRIGGERS:
            return getattr(self, name) > 127
        return bool(self.buttons & BUTTON_BITS[name])


def _i16(v: float) -> int:
    return max(-32767, min(32767, round(v * 32767)))


def _clip(v: float) -> float:
    return max(-1.0, min(1.0, v))


def map_intent(intent: Intent, profile: Profile) -> PadState:
    """Apply the profile's bindings. Intent y is up-positive; stick y is down-positive."""
    buttons, l2, r2 = 0, 0, 0
    sticks = {"left_stick": (0, 0), "right_stick": (0, 0)}
    for name in AXIS_INTENTS:
        target = profile.bindings.get(name)
        if target:
            x, y = getattr(intent, name)
            sticks[target] = (_i16(_clip(x)), _i16(-_clip(y)))
    for name in BUTTON_INTENTS:
        target = profile.bindings.get(name)
        if not target or not getattr(intent, name):
            continue
        if target == "l2":
            l2 = 255
        elif target == "r2":
            r2 = 255
        else:
            buttons |= BUTTON_BITS[target]
    lx, ly = sticks["left_stick"]
    rx, ry = sticks["right_stick"]
    return PadState(buttons, lx, ly, rx, ry, l2, r2)


def pack(state: PadState, seq: int, t_capture_ns: int) -> bytes:
    return _WIRE.pack(MAGIC, seq & 0xFFFFFFFF, t_capture_ns, state.buttons,
                      state.lx, state.ly, state.rx, state.ry, state.l2, state.r2)


def unpack(data: bytes) -> tuple[PadState, int, int]:
    """-> (state, seq, t_capture_ns). Raises ValueError on a bad packet."""
    if len(data) != WIRE_SIZE:
        raise ValueError(f"expected {WIRE_SIZE} bytes, got {len(data)}")
    magic, seq, t_ns, buttons, lx, ly, rx, ry, l2, r2 = _WIRE.unpack(data)
    if magic != MAGIC:
        raise ValueError("bad magic")
    return PadState(buttons, lx, ly, rx, ry, l2, r2), seq, t_ns
