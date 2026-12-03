"""Synthetic skeletons for behavior tests (mirror view; person's left = smaller x)."""
from __future__ import annotations

import numpy as np

from bodypad.types import Frame, P

FPS = 30


def standing() -> np.ndarray:
    p = np.zeros((33, 4))
    p[:, 3] = 1.0
    p[:, 0], p[:, 1] = 0.5, 0.5

    def put(i, x, y, z=0.0):
        p[i, :3] = (x, y, z)

    put(P.NOSE, 0.5, 0.27)
    put(P.L_EAR, 0.45, 0.25)
    put(P.R_EAR, 0.55, 0.25)
    put(P.L_SHOULDER, 0.40, 0.35)
    put(P.R_SHOULDER, 0.60, 0.35)
    put(P.L_ELBOW, 0.38, 0.48)
    put(P.R_ELBOW, 0.62, 0.48)
    put(P.L_WRIST, 0.38, 0.62)
    put(P.R_WRIST, 0.62, 0.62)
    put(P.L_HIP, 0.43, 0.65)
    put(P.R_HIP, 0.57, 0.65)
    put(P.L_KNEE, 0.43, 0.82)
    put(P.R_KNEE, 0.57, 0.82)
    put(P.L_ANKLE, 0.43, 0.95)
    put(P.R_ANKLE, 0.57, 0.95)
    return p


def shifted(p: np.ndarray, idx, dx=0.0, dy=0.0, dz=0.0) -> np.ndarray:
    q = p.copy()
    for i in idx:
        q[i, :3] += (dx, dy, dz)
    return q


def hand(at: np.ndarray, gun: bool = True, thumb_down: bool = False) -> np.ndarray:
    """21-point hand anchored at wrist position `at` (x, y). gun: index out, others curled."""
    h = np.zeros((21, 3))
    h[:, :2] = at[:2]
    xs = {5: -0.02, 9: -0.007, 13: 0.007, 17: 0.02}
    for mcp, dx in xs.items():
        h[mcp, :2] += (dx, -0.05)
        h[mcp + 1, :2] += (dx, -0.08)   # pip
        h[mcp + 3, :2] += (dx, -0.04)   # tip, curled
    h[8, :2] = at[:2] + (xs[5], -0.12 if gun else -0.04)
    h[4, :2] = at[:2] + ((-0.02, -0.055) if thumb_down else (-0.05, -0.08))
    return h


def frames(p: np.ndarray, seconds: float, t0: float = 0.0) -> list[Frame]:
    n = round(seconds * FPS)
    return [Frame(t=t0 + i / FPS, pose=p, t_ns=int((t0 + i / FPS) * 1e9)) for i in range(n)]


def walk(seconds: float, steps_per_s: float, t0: float = 0.0, base: np.ndarray | None = None) -> list[Frame]:
    base = standing() if base is None else base
    out = []
    for i in range(round(seconds * FPS)):
        t = t0 + i / FPS
        lift = 0.06 * np.sign(np.sin(np.pi * steps_per_s * t))  # one sign flip per step
        q = base.copy()
        q[P.L_KNEE, 1] -= max(lift, 0)
        q[P.R_KNEE, 1] -= max(-lift, 0)
        out.append(Frame(t=t, pose=q, t_ns=int(t * 1e9)))
    return out
