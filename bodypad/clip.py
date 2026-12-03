"""Recorded input: video files (via OpenCV) and landmark clips (.npz).

A landmark clip stores tracked Frames so tests and tuning replay without a
camera, a model, or a display.
"""
from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import numpy as np

from .types import Frame


def read_video(path: str | int) -> Iterator[tuple[np.ndarray, float]]:
    """Yield (rgb uint8 image, timestamp seconds). Int path = camera index."""
    import cv2

    cap = cv2.VideoCapture(path)
    if not cap.isOpened():
        raise OSError(f"cannot open video source {path!r}")
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    i = 0
    try:
        while True:
            ok, bgr = cap.read()
            if not ok:
                return
            ts = cap.get(cv2.CAP_PROP_POS_MSEC) / 1000.0 if isinstance(path, int) else i / fps
            yield cv2.cvtColor(bgr, cv2.COLOR_BGR2RGB), ts
            i += 1
    finally:
        cap.release()


def save_landmarks(path: str | Path, frames: list[Frame]) -> None:
    n = len(frames)
    pose = np.full((n, 33, 4), np.nan)
    hands = np.full((n, 2, 21, 3), np.nan)
    for i, f in enumerate(frames):
        if f.pose is not None:
            pose[i] = f.pose
        for j, h in enumerate(f.hands[:2]):
            hands[i, j] = h
    np.savez_compressed(path, t=np.array([f.t for f in frames]), pose=pose, hands=hands)


def load_landmarks(path: str | Path) -> list[Frame]:
    z = np.load(path)
    out = []
    for i, t in enumerate(z["t"]):
        pose = None if np.isnan(z["pose"][i, 0, 0]) else z["pose"][i]
        hands = tuple(h for h in z["hands"][i] if not np.isnan(h[0, 0]))
        out.append(Frame(t=float(t), pose=pose, hands=hands, t_ns=int(t * 1e9)))
    return out
