"""Camera image -> Frame, using MediaPipe tasks-vision (pose + hands).

The only module that imports mediapipe, so the rest of bodypad and its tests
run without it. Models download once into ./models (or $BODYPAD_MODELS).
"""
from __future__ import annotations

import os
import urllib.request
from pathlib import Path

import numpy as np

from .types import Frame, mirror_x

_BASE = "https://storage.googleapis.com/mediapipe-models"
MODEL_URLS = {
    "pose_lite": f"{_BASE}/pose_landmarker/pose_landmarker_lite/float16/latest/pose_landmarker_lite.task",
    "pose_full": f"{_BASE}/pose_landmarker/pose_landmarker_full/float16/latest/pose_landmarker_full.task",
    "pose_heavy": f"{_BASE}/pose_landmarker/pose_landmarker_heavy/float16/latest/pose_landmarker_heavy.task",
    "hands": f"{_BASE}/hand_landmarker/hand_landmarker/float16/latest/hand_landmarker.task",
}


def model_path(key: str) -> Path:
    d = Path(os.environ.get("BODYPAD_MODELS", "models"))
    d.mkdir(parents=True, exist_ok=True)
    p = d / Path(MODEL_URLS[key]).name
    if not p.exists():
        tmp = p.with_suffix(".part")
        urllib.request.urlretrieve(MODEL_URLS[key], tmp)
        tmp.rename(p)
    return p


class Tracker:
    """RGB uint8 image -> Frame. Call with strictly increasing timestamps."""

    def __init__(self, pose: str = "lite", hands: bool = True, mirror: bool = True):
        import mediapipe as mp
        from mediapipe.tasks.python import BaseOptions, vision

        self._mp = mp
        self.mirror = mirror
        self._last_ms = -1
        run = vision.RunningMode.VIDEO
        self._pose = vision.PoseLandmarker.create_from_options(vision.PoseLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=str(model_path(f"pose_{pose}"))),
            running_mode=run, num_poses=1))
        self._hands = vision.HandLandmarker.create_from_options(vision.HandLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=str(model_path("hands"))),
            running_mode=run, num_hands=2)) if hands else None

    def track(self, rgb: np.ndarray, t: float, t_ns: int = 0) -> Frame:
        ms = max(int(t * 1000), self._last_ms + 1)
        self._last_ms = ms
        img = self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=np.ascontiguousarray(rgb))
        res = self._pose.detect_for_video(img, ms)
        pose = None
        if res.pose_landmarks:
            pose = np.array([[l.x, l.y, l.z, l.visibility] for l in res.pose_landmarks[0]])
            if self.mirror:
                pose = mirror_x(pose)
        hands: tuple[np.ndarray, ...] = ()
        if self._hands is not None:
            hres = self._hands.detect_for_video(img, ms)
            arrs = [np.array([[l.x, l.y, l.z] for l in h]) for h in hres.hand_landmarks]
            hands = tuple(mirror_x(a) if self.mirror else a for a in arrs)
        return Frame(t=t, pose=pose, hands=hands, t_ns=t_ns)

    def close(self) -> None:
        self._pose.close()
        if self._hands is not None:
            self._hands.close()
