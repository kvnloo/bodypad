"""Debug HUD: skeleton, intent flags, pad axes, drawn onto a BGR frame (OpenCV).

Renders to a file/array. Never opens a window, so it cannot take desktop focus.
"""
from __future__ import annotations

import numpy as np

from .pipeline import Step
from .sinks import render
from .types import BUTTON_INTENTS, Frame, P

_BONES = [(P.L_SHOULDER, P.R_SHOULDER), (P.L_SHOULDER, P.L_ELBOW), (P.L_ELBOW, P.L_WRIST),
          (P.R_SHOULDER, P.R_ELBOW), (P.R_ELBOW, P.R_WRIST), (P.L_SHOULDER, P.L_HIP),
          (P.R_SHOULDER, P.R_HIP), (P.L_HIP, P.R_HIP), (P.L_HIP, P.L_KNEE), (P.L_KNEE, P.L_ANKLE),
          (P.R_HIP, P.R_KNEE), (P.R_KNEE, P.R_ANKLE)]


def draw(bgr: np.ndarray, frame: Frame, step: Step, mirror: bool = True) -> np.ndarray:
    """Draw on a copy. `bgr` is the raw (un-mirrored) camera image; the overlay is flipped to match
    when `frame` was tracked in mirror view."""
    import cv2

    img = np.ascontiguousarray(bgr[:, ::-1] if mirror else bgr).copy()
    h, w = img.shape[:2]
    if frame.pose is not None:
        pt = lambda i: (int(frame.pose[i, 0] * w), int(frame.pose[i, 1] * h))  # noqa: E731
        for a, b in _BONES:
            cv2.line(img, pt(a), pt(b), (0, 255, 0), 2)
        for hand in frame.hands:
            for x, y, _ in hand:
                cv2.circle(img, (int(x * w), int(y * h)), 2, (0, 200, 255), -1)
    on = [n for n in BUTTON_INTENTS if getattr(step.intent, n)]
    lines = [f"intent: {' '.join(on) or '-'}", render(step.pad),
             f"move=({step.intent.move[0]:+.2f},{step.intent.move[1]:+.2f}) "
             f"look=({step.intent.look[0]:+.2f},{step.intent.look[1]:+.2f}) "
             f"total={step.total_ms:.1f}ms"]
    if not step.intent.tracking:
        lines.insert(0, "NO PERSON")
    for i, text in enumerate(lines):
        cv2.putText(img, text, (8, 20 + 20 * i), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 0), 3)
        cv2.putText(img, text, (8, 20 + 20 * i), cv2.FONT_HERSHEY_SIMPLEX, 0.5, (255, 255, 255), 1)
    return img
