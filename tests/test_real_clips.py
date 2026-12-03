"""Optional: real-person clips, never committed (the repo is public and the sources are CC BY).

    scripts/record_real_clips.sh          # downloads + tracks into clips/
    BODYPAD_REAL_CLIPS=clips pytest tests/test_real_clips.py
"""
import os
from pathlib import Path

import pytest
from conftest import run

from bodypad.clip import load_landmarks

DIR = os.environ.get("BODYPAD_REAL_CLIPS")
pytestmark = pytest.mark.skipif(not DIR, reason="set BODYPAD_REAL_CLIPS to a dir with jacks.npz and squat.npz")


def counts(engine, name):
    out = run(engine, load_landmarks(Path(DIR) / f"{name}.npz"))
    return len(out), {n: sum(bool(getattr(i, n)) for i in out)
                      for n in ("tracking", "jump", "crouch", "melee", "aim", "fire", "sprint")}


def test_jumping_jacks_raise_both_hands_overhead_as_jump(engine):
    n, c = counts(engine, "jacks")
    assert c["tracking"] == n
    assert 0.2 * n < c["jump"] < 0.6 * n
    assert c["crouch"] == 0 and c["aim"] == 0 and c["fire"] == 0


def test_squat_clip_crouches_and_never_jumps(engine):
    n, c = counts(engine, "squat")
    assert c["crouch"] >= 10
    assert c["jump"] == 0 and c["melee"] == 0


@pytest.mark.xfail(strict=True, reason="known: fast in-plane arm swings with noisy MediaPipe wrist z still read as "
                                       "punches (~14% of jumping-jack frames). Needs a real punch clip to tune against.")
def test_jumping_jacks_are_not_punches(engine):
    _, c = counts(engine, "jacks")
    assert c["melee"] == 0
