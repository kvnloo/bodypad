"""Frame -> Intent -> PadState -> sinks, with per-stage timing.

Timing starts when the pipeline receives the image (`t0`). Camera exposure and
transport (USB / DroidCam) happen before that and are not measured here.
"""
from __future__ import annotations

import time
from collections.abc import Callable, Iterable
from dataclasses import dataclass

from .gamepad import PadState, map_intent
from .intent import IntentEngine
from .profile import Profile
from .types import Frame, Intent

Sink = Callable[[PadState, int, int], None]  # (state, seq, t_capture_ns)
_MS = 1e-6


@dataclass(frozen=True)
class Step:
    intent: Intent
    pad: PadState
    pose_ms: float    # 0 on landmark replay
    intent_ms: float
    send_ms: float
    total_ms: float   # image received -> every sink returned


class Pipeline:
    def __init__(self, profile: Profile, track: Callable | None = None, sinks: Iterable[Sink] = ()):
        self.profile = profile
        self.engine = IntentEngine(profile)
        self._track = track          # (rgb, t, t_ns) -> Frame; None for landmark replay
        self.sinks = list(sinks)
        self.seq = 0

    def step_image(self, rgb, t: float) -> tuple[Frame, Step]:
        assert self._track is not None, "pipeline has no tracker"
        t0 = time.perf_counter_ns()
        frame = self._track(rgb, t, t0)
        return frame, self._emit(frame, t0, time.perf_counter_ns())

    def step_frame(self, frame: Frame) -> Step:
        t0 = time.perf_counter_ns()
        return self._emit(frame, t0, t0)

    def _emit(self, frame: Frame, t0: int, t1: int) -> Step:
        intent = self.engine.update(frame)
        pad = map_intent(intent, self.profile)
        t2 = time.perf_counter_ns()
        self.seq += 1
        for sink in self.sinks:
            sink(pad, self.seq, t0)
        t3 = time.perf_counter_ns()
        return Step(intent, pad, (t1 - t0) * _MS, (t2 - t1) * _MS, (t3 - t2) * _MS, (t3 - t0) * _MS)
