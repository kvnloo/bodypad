"""Data shapes shared by every stage.

Coordinate convention ("mirror view"): x grows toward the user's right, y grows
down, z is MediaPipe-relative depth in x units (smaller = closer to camera).
Raw camera frames are un-mirrored, so sources flip x once at the boundary
(`mirror_x`). Everything downstream assumes mirror view.
"""
from __future__ import annotations

from dataclasses import dataclass
from enum import IntEnum

import numpy as np


class P(IntEnum):
    """MediaPipe pose landmark indices used here (person's own left/right)."""
    NOSE = 0
    L_EAR = 7
    R_EAR = 8
    L_SHOULDER = 11
    R_SHOULDER = 12
    L_ELBOW = 13
    R_ELBOW = 14
    L_WRIST = 15
    R_WRIST = 16
    L_HIP = 23
    R_HIP = 24
    L_KNEE = 25
    R_KNEE = 26
    L_ANKLE = 27
    R_ANKLE = 28


@dataclass(frozen=True)
class Frame:
    """One tracked camera frame.

    pose:  (33, 4) x, y, z, visibility; None if no person.
    hands: 0..2 arrays of (21, 3), already in mirror view. Hand identity is
           resolved by nearest pose wrist, never by MediaPipe handedness.
    t:     capture time in seconds (monotonic).
    t_ns:  same instant as an integer, carried to the wire for latency stats.
    """
    t: float
    pose: np.ndarray | None
    hands: tuple[np.ndarray, ...] = ()
    t_ns: int = 0


@dataclass(frozen=True)
class Intent:
    """What the player means, independent of any game or pad.

    Axes are in [-1, 1]: move.x = strafe right, move.y = forward;
    look.x = right, look.y = up. Buttons are levels; one-shot gestures
    (melee, enter_vehicle) stay true for `pulse` seconds so a pad press is
    long enough for the game to see.
    """
    move: tuple[float, float] = (0.0, 0.0)
    look: tuple[float, float] = (0.0, 0.0)
    aim: bool = False
    fire: bool = False
    melee: bool = False
    jump: bool = False
    sprint: bool = False
    crouch: bool = False
    enter_vehicle: bool = False
    tracking: bool = False  # False = no person; every other field is neutral


IDLE = Intent()
BUTTON_INTENTS = ("aim", "fire", "melee", "jump", "sprint", "crouch", "enter_vehicle")
AXIS_INTENTS = ("move", "look")


def mirror_x(a: np.ndarray) -> np.ndarray:
    """Flip normalized x of a landmark array (returns a copy)."""
    out = np.array(a, dtype=np.float64, copy=True)
    out[:, 0] = 1.0 - out[:, 0]
    return out
