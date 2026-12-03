"""Per-game mapping profile: gesture tuning + intent -> pad bindings.

Profiles are TOML. They are parsed once at the boundary into frozen
dataclasses; unknown keys, bad enums and unknown pad targets raise
ProfileError, so a typo never silently becomes a dead button.
"""
from __future__ import annotations

import tomllib
from dataclasses import MISSING, dataclass, field, fields
from pathlib import Path

from .types import AXIS_INTENTS, BUTTON_INTENTS

PAD_BUTTONS = (
    "cross", "circle", "square", "triangle", "dpad_left", "dpad_right", "dpad_up",
    "dpad_down", "l1", "r1", "l3", "r3", "options", "share", "touchpad", "ps", "l2", "r2",
)
STICKS = ("left_stick", "right_stick")


class ProfileError(ValueError):
    pass


@dataclass(frozen=True)
class Tuning:
    # calibration: median of the first N tracked frames is "neutral"
    calib_frames: int = 20
    min_visibility: float = 0.5
    # movement
    move_mode: str = "walk"           # walk | lean | both
    lean_deadzone: float = 0.06       # torso lean, in torso lengths
    lean_full: float = 0.30
    pitch_deadzone: float = 0.10      # lean toward/away from camera
    pitch_full: float = 0.40
    step_thresh: float = 0.10         # knee-height difference (torso lengths) that counts as a step
    walk_cadence: float = 1.2         # steps/s that start walking
    run_cadence: float = 2.8          # steps/s for full stick + sprint
    step_timeout: float = 0.8         # s without a step = stopped
    # look
    look_source: str = "head"         # head | torso
    look_deadzone: float = 0.08
    look_full: float = 0.35
    # gestures
    aim_hold: float = 0.08            # s a gun pose must hold to engage aim
    aim_release: float = 0.15         # s without it to drop aim
    fire_thumb_ratio: float = 0.50    # thumb tip to index knuckle / palm length below this = thumb dropped
    punch_speed: float = 3.5          # wrist speed relative to shoulder, in shoulder widths / s
    punch_forward_ratio: float = 0.5  # share of wrist speed that must point at the camera
    punch_elbow_change: float = 25.0  # degrees the elbow must bend or straighten within 0.3 s
    punch_reach: float = 0.5          # wrist must be this far in front of its shoulder (shoulder widths)
    punch_max_lift: float = 0.3       # ignore wrists raised more than this above the shoulder
    punch_refractory: float = 0.45
    pulse: float = 0.15               # s a one-shot intent stays true
    jump_margin: float = 0.10         # wrists above nose by this many shoulder widths
    crouch_ratio: float = 0.65        # knee-hip drop below this fraction of neutral
    crouch_head_drop: float = 0.80    # no knees in view: head drop in shoulder widths
    vehicle_hold: float = 0.50        # s to hold the steering-wheel pose
    # smoothing
    smooth_min_cutoff: float = 1.5
    smooth_beta: float = 0.05

    def __post_init__(self) -> None:
        for name, allowed in (("move_mode", ("walk", "lean", "both")),
                              ("look_source", ("head", "torso"))):
            if getattr(self, name) not in allowed:
                raise ProfileError(f"tuning.{name} must be one of {allowed}, got {getattr(self, name)!r}")


@dataclass(frozen=True)
class Profile:
    name: str
    tuning: Tuning = field(default_factory=Tuning)
    # intent name -> pad target (stick name for axes, button name for buttons)
    bindings: dict[str, str] = field(default_factory=dict)
    note: str = ""


def _check_keys(section: str, got: dict, allowed: set[str]) -> None:
    extra = set(got) - allowed
    if extra:
        raise ProfileError(f"unknown key(s) in [{section}]: {sorted(extra)}")


def parse_profile(data: dict) -> Profile:
    _check_keys("root", data, {"name", "note", "tuning", "bindings"})
    if "name" not in data:
        raise ProfileError("profile needs a name")
    t = data.get("tuning", {})
    tuning_fields = {f.name: f for f in fields(Tuning)}
    _check_keys("tuning", t, set(tuning_fields))
    kwargs = {}
    for k, v in t.items():
        want = type(tuning_fields[k].default)
        if want is float and isinstance(v, int) and not isinstance(v, bool):
            v = float(v)
        if type(v) is not want:
            raise ProfileError(f"tuning.{k} must be {want.__name__}, got {type(v).__name__}")
        kwargs[k] = v
    bindings = dict(data.get("bindings", {}))
    for intent, target in bindings.items():
        if intent in AXIS_INTENTS:
            ok = STICKS
        elif intent in BUTTON_INTENTS:
            ok = PAD_BUTTONS
        else:
            raise ProfileError(f"unknown intent {intent!r} in [bindings]")
        if target not in ok:
            raise ProfileError(f"bindings.{intent} = {target!r}; expected one of {ok}")
    return Profile(name=data["name"], tuning=Tuning(**kwargs), bindings=bindings, note=data.get("note", ""))


def load_profile(path: str | Path) -> Profile:
    p = Path(path)
    if not p.is_file():
        bundled = Path(__file__).parent / "profiles" / (p.name if p.suffix else p.name + ".toml")
        if bundled.is_file():
            p = bundled
        else:
            raise ProfileError(f"profile not found: {path}")
    with p.open("rb") as fh:
        return parse_profile(tomllib.load(fh))
