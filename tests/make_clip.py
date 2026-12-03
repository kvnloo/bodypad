"""Regenerate tests/clips/synthetic.npz: a scripted, synthetic "player" (no real person, no camera).

Stand, lean right, stand, walk in place, both hands overhead, squat, stand. Run:
    python tests/make_clip.py
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
sys.path.insert(0, str(Path(__file__).parent.parent))

from poses import FPS, frames, shifted, standing, walk  # noqa: E402

from bodypad.clip import save_landmarks  # noqa: E402
from bodypad.types import P  # noqa: E402

BODY = [P.NOSE, P.L_EAR, P.R_EAR, P.L_SHOULDER, P.R_SHOULDER, P.L_ELBOW, P.R_ELBOW]


def clip():
    t, out = 0.0, []

    def add(fs):
        nonlocal t
        out.extend(fs)
        t += len(fs) / FPS

    squat = standing()
    squat[[P.L_SHOULDER, P.R_SHOULDER, P.NOSE, P.L_EAR, P.R_EAR], 1] += 0.15
    squat[[P.L_HIP, P.R_HIP], 1] += 0.13
    squat[[P.L_KNEE, P.R_KNEE], 1] += 0.03
    add(frames(standing(), 1.0, t))
    add(frames(shifted(standing(), BODY, dx=0.12), 1.0, t))
    add(frames(standing(), 0.5, t))
    add(walk(2.0, 4.0, t))
    add(frames(standing(), 0.5, t))
    add(frames(shifted(standing(), [P.L_WRIST, P.R_WRIST], dy=-0.5), 0.7, t))
    add(frames(standing(), 0.5, t))
    add(frames(squat, 0.7, t))
    add(frames(standing(), 0.5, t))
    return out


if __name__ == "__main__":
    dest = Path(__file__).parent / "clips" / "synthetic.npz"
    dest.parent.mkdir(exist_ok=True)
    save_landmarks(dest, clip())
    print(f"{dest} ({len(clip())} frames)")
