"""Tracked frames -> Intent. Stateful, pure Python + numpy, no I/O.

Feel targets (from the Avatar game): walk in place to move, lean to strafe,
head (or torso) turn to look, gun hand to aim, thumb drop to fire, punch for
melee, both hands overhead to jump, squat to crouch, steering-wheel pose to
enter a vehicle. Neutral posture is calibrated from the first frames, so the
player does not have to stand at a magic spot.

Every threshold lives in profile.Tuning; nothing here is game-specific.
"""
from __future__ import annotations

import math
from dataclasses import dataclass

import numpy as np

from .filters import OneEuro
from .profile import Profile, Tuning
from .types import IDLE, Frame, Intent, P

_NEEDED = (P.NOSE, P.L_SHOULDER, P.R_SHOULDER, P.L_WRIST, P.R_WRIST)


def deadzone_axis(v: float, dz: float, full: float) -> float:
    """Signed ramp: 0 inside the deadzone, +-1 at `full`."""
    a = (abs(v) - dz) / max(full - dz, 1e-6)
    return math.copysign(min(max(a, 0.0), 1.0), v)


def _d(a: np.ndarray, b: np.ndarray) -> float:
    return float(np.linalg.norm(a - b))


# --- hand pose ---------------------------------------------------------------

def _finger_ratio(h: np.ndarray, tip: int, mcp: int) -> float:
    return _d(h[tip], h[0]) / max(_d(h[mcp], h[0]), 1e-6)


def gun_pose(h: np.ndarray) -> bool:
    """Index extended, middle/ring/pinky curled."""
    return (_finger_ratio(h, 8, 5) > 1.6
            and all(_finger_ratio(h, t, m) < 1.3 for t, m in ((12, 9), (16, 13), (20, 17))))


def thumb_dropped(h: np.ndarray, ratio: float) -> bool:
    palm = max(_d(h[0], h[9]), 1e-6)
    return min(_d(h[4], h[5]), _d(h[4], h[6])) / palm < ratio


def _elbow_angle(sh: np.ndarray, el: np.ndarray, wr: np.ndarray) -> float:
    u, v = sh - el, wr - el
    c = float(np.dot(u, v) / max(np.linalg.norm(u) * np.linalg.norm(v), 1e-9))
    return math.degrees(math.acos(max(-1.0, min(1.0, c))))


# --- timers ------------------------------------------------------------------

@dataclass
class _Debounced:
    """Level that turns on after `on` seconds of raw=True and off after `off` of raw=False."""
    on: float
    off: float
    value: bool = False
    _t: float = 0.0

    def step(self, raw: bool, dt: float) -> bool:
        if raw != self.value:
            self._t += dt
            if self._t >= (self.on if raw else self.off):
                self.value, self._t = raw, 0.0
        else:
            self._t = 0.0
        return self.value

    def reset(self) -> None:
        self.value, self._t = False, 0.0


class IntentEngine:
    def __init__(self, profile: Profile):
        self.cfg: Tuning = profile.tuning
        self.reset()

    def reset(self) -> None:
        c = self.cfg
        self._last_t: float | None = None
        self._calib: list[dict[str, float]] = []
        self.base: dict[str, float] | None = None
        self._filters = [OneEuro(c.smooth_min_cutoff, c.smooth_beta) for _ in range(4)]
        self._steps: list[float] = []
        self._step_sign = 0
        self._aim = _Debounced(c.aim_hold, c.aim_release)
        self._prev_rel: dict[str, np.ndarray] = {}
        self._elbow_hist: dict[str, list[tuple[float, float]]] = {}
        self._punch_until = -1.0
        self._punch_ready_at = 0.0
        self._wheel_since: float | None = None
        self._wheel_latched = False
        self._vehicle_until = -1.0

    def _soft_reset(self) -> None:
        """Tracking lost: drop transients, keep calibration."""
        for f in self._filters:
            f.reset()
        self._steps.clear()
        self._step_sign = 0
        self._aim.reset()
        self._prev_rel.clear()
        self._elbow_hist.clear()
        self._wheel_since, self._wheel_latched = None, False
        self._last_t = None

    # -- features ---------------------------------------------------------------
    def _features(self, pose: np.ndarray) -> dict[str, float] | None:
        c = self.cfg
        if any(pose[i, 3] < c.min_visibility for i in _NEEDED):
            return None
        xyz = pose[:, :3]
        ls, rs = xyz[P.L_SHOULDER], xyz[P.R_SHOULDER]
        S = max(_d(ls[:2], rs[:2]), 1e-3)
        sh = (ls + rs) / 2
        f: dict[str, float] = {"S": S, "nose_y": float(xyz[P.NOSE, 1])}
        hips_ok = pose[P.L_HIP, 3] >= c.min_visibility and pose[P.R_HIP, 3] >= c.min_visibility
        if hips_ok:
            hip = (xyz[P.L_HIP] + xyz[P.R_HIP]) / 2
            T = max(_d(sh[:2], hip[:2]), 1e-3)
            f["T"] = T
            f["lean_x"] = float((sh[0] - hip[0]) / T)
            f["pitch"] = float((hip[2] - sh[2]) / T)
            knees_ok = pose[P.L_KNEE, 3] >= c.min_visibility and pose[P.R_KNEE, 3] >= c.min_visibility
            if knees_ok:
                f["thigh"] = float(((xyz[P.L_KNEE, 1] + xyz[P.R_KNEE, 1]) / 2 - hip[1]) / T)
                f["knee_diff"] = float((xyz[P.L_KNEE, 1] - xyz[P.R_KNEE, 1]) / T)
        if pose[P.L_EAR, 3] >= c.min_visibility and pose[P.R_EAR, 3] >= c.min_visibility:
            le, re_ = xyz[P.L_EAR], xyz[P.R_EAR]
            ear_mid, ear_d = (le + re_) / 2, max(_d(le[:2], re_[:2]), 1e-3)
            f["head_yaw"] = float((xyz[P.NOSE, 0] - ear_mid[0]) / ear_d)
            f["head_pitch"] = float((xyz[P.NOSE, 1] - ear_mid[1]) / ear_d)
        f["torso_yaw"] = float((rs[2] - ls[2]) / S)
        return f

    def _calibrate(self, f: dict[str, float]) -> bool:
        """True once the neutral posture is known."""
        if self.base is not None:
            return True
        self._calib.append(f)
        if len(self._calib) < self.cfg.calib_frames:
            return False
        keys = set().union(*(d.keys() for d in self._calib))
        self.base = {k: float(np.median([d[k] for d in self._calib if k in d])) for k in keys}
        return True

    def _delta(self, f: dict[str, float], key: str) -> float | None:
        if key not in f or key not in (self.base or {}):
            return None
        return f[key] - self.base[key]

    # -- movement ---------------------------------------------------------------
    def _cadence(self, f: dict[str, float], t: float) -> float:
        c = self.cfg
        d = f.get("knee_diff")
        if d is not None:
            sign = 1 if d > c.step_thresh else -1 if d < -c.step_thresh else 0
            if sign and sign != self._step_sign:
                if self._step_sign != 0:
                    self._steps = (self._steps + [t])[-4:]
                self._step_sign = sign
        if len(self._steps) >= 2 and t - self._steps[-1] < c.step_timeout:
            span = self._steps[-1] - self._steps[0]
            return (len(self._steps) - 1) / span if span > 0 else 0.0
        return 0.0

    def _move(self, f: dict[str, float], t: float) -> tuple[float, float, bool]:
        c = self.cfg
        lean = self._delta(f, "lean_x")
        strafe = deadzone_axis(lean, c.lean_deadzone, c.lean_full) if lean is not None else 0.0
        fwd = back = 0.0
        sprint = False
        if c.move_mode in ("walk", "both"):
            cad = self._cadence(f, t)
            if cad >= c.walk_cadence:
                fwd = 0.4 + 0.6 * min((cad - c.walk_cadence) / max(c.run_cadence - c.walk_cadence, 1e-6), 1.0)
            sprint = cad >= c.run_cadence
        pitch = self._delta(f, "pitch")
        if pitch is not None and c.move_mode in ("lean", "both", "walk"):
            p = deadzone_axis(pitch, c.pitch_deadzone, c.pitch_full)
            if p < 0:
                back = -p                                   # leaning away: always backs up
            elif c.move_mode in ("lean", "both"):
                fwd = max(fwd, p)
        return strafe, fwd - back, sprint

    def _look(self, f: dict[str, float]) -> tuple[float, float]:
        c = self.cfg
        yaw = self._delta(f, "head_yaw" if c.look_source == "head" else "torso_yaw")
        pitch = self._delta(f, "head_pitch")
        x = deadzone_axis(yaw, c.look_deadzone, c.look_full) if yaw is not None else 0.0
        y = deadzone_axis(-pitch, c.look_deadzone, c.look_full) if pitch is not None else 0.0
        return x, y

    # -- gestures ---------------------------------------------------------------
    def _hands_by_side(self, pose: np.ndarray, hands: tuple[np.ndarray, ...]) -> dict[str, np.ndarray]:
        """Pair each hand with the nearest pose wrist (<0.25 away); identity never comes from handedness."""
        out: dict[str, np.ndarray] = {}
        wrists = {"L": pose[P.L_WRIST, :2], "R": pose[P.R_WRIST, :2]}
        for h in sorted(hands, key=lambda a: min(_d(a[0, :2], w) for w in wrists.values())):
            free = {k: w for k, w in wrists.items() if k not in out}
            if not free:
                break
            side, w = min(free.items(), key=lambda kv: _d(h[0, :2], kv[1]))
            if _d(h[0, :2], w) < 0.25:
                out[side] = h
        return out

    def _arm_pointing(self, pose: np.ndarray, S: float, side: str) -> bool:
        """Hands-free aim fallback: arm straight, at shoulder height, pointed at the camera."""
        sh, el, wr = (pose[getattr(P, f"{side}_{n}"), :3] for n in ("SHOULDER", "ELBOW", "WRIST"))
        return (_elbow_angle(sh, el, wr) > 155
                and abs(wr[1] - sh[1]) < 0.6 * S
                and wr[2] < sh[2] - 0.3 * S)

    def _gestures(self, f: dict[str, float], frame: Frame, dt: float) -> dict[str, bool]:
        c, pose, t = self.cfg, frame.pose, frame.t
        S = f["S"]
        sh_mid = (pose[P.L_SHOULDER, :3] + pose[P.R_SHOULDER, :3]) / 2
        hands = self._hands_by_side(pose, frame.hands)

        # aim / fire
        if frame.hands:
            gun = [h for h in hands.values() if gun_pose(h)]
            raw_aim = bool(gun)
            raw_fire = any(thumb_dropped(h, c.fire_thumb_ratio) for h in gun)
        else:
            raw_aim = self._arm_pointing(pose, S, "L") or self._arm_pointing(pose, S, "R")
            raw_fire = False
        aim = self._aim.step(raw_aim, dt)
        fire = aim and raw_fire

        # jump: both wrists above the nose
        lw, rw = pose[P.L_WRIST, :3], pose[P.R_WRIST, :3]
        nose_y = pose[P.NOSE, 1]
        jump = bool(lw[1] < nose_y - c.jump_margin * S and rw[1] < nose_y - c.jump_margin * S)

        # punch: fast wrist motion relative to its shoulder
        punching = False
        for side, w, s in (("L", lw, pose[P.L_SHOULDER, :3]), ("R", rw, pose[P.R_SHOULDER, :3])):
            rel = (w - s) / S
            prev = self._prev_rel.get(side)
            self._prev_rel[side] = rel
            if prev is None or dt <= 0:
                continue
            v = (rel - prev) / dt
            speed = float(np.linalg.norm(v))
            hist = self._elbow_hist.setdefault(side, [])
            hist.append((t, _elbow_angle(pose[getattr(P, f"{side}_SHOULDER"), :3],
                                         pose[getattr(P, f"{side}_ELBOW"), :3], w)))
            while hist and t - hist[0][0] > 0.3:
                hist.pop(0)
            bend = max(a for _, a in hist) - min(a for _, a in hist)
            # A punch goes at the camera AND bends/straightens the elbow. Arm swings in the
            # image plane (jumping jacks) are fast but rigid, and MediaPipe wrist z is noisy,
            # so z alone is not enough.
            reach = -rel[2]   # how far in front of its shoulder the wrist is, in shoulder widths
            lifted = -rel[1]  # how far above its shoulder the wrist is; punches stay at chest height
            if (speed > c.punch_speed and -v[2] > c.punch_forward_ratio * speed
                    and bend > c.punch_elbow_change and reach > c.punch_reach
                    and lifted < c.punch_max_lift):
                punching = True
        if punching and not aim and not jump and t >= self._punch_ready_at:
            self._punch_until = t + c.pulse
            self._punch_ready_at = t + c.punch_refractory
        melee = t < self._punch_until

        # crouch
        crouch = False
        thigh, base_thigh = f.get("thigh"), (self.base or {}).get("thigh")
        if thigh is not None and base_thigh:
            crouch = thigh < c.crouch_ratio * base_thigh
        else:
            drop = self._delta(f, "nose_y")
            crouch = drop is not None and drop / S > c.crouch_head_drop

        # steering-wheel pose held -> enter vehicle (once per hold)
        T = f.get("T", S * 1.4)
        in_front = lw[2] < sh_mid[2] - 0.25 * S and rw[2] < sh_mid[2] - 0.25 * S
        chest = all(sh_mid[1] + 0.1 * T < w[1] < sh_mid[1] + 0.9 * T for w in (lw, rw))
        width_ok = 0.6 * S < abs(lw[0] - rw[0]) < 2.2 * S
        wheel = in_front and chest and width_ok and not aim and not jump
        if wheel:
            if self._wheel_since is None:
                self._wheel_since = t
            if t - self._wheel_since >= c.vehicle_hold and not self._wheel_latched:
                self._wheel_latched = True
                self._vehicle_until = t + c.pulse
        else:
            self._wheel_since, self._wheel_latched = None, False

        return {"aim": aim, "fire": fire, "melee": melee, "jump": jump, "crouch": crouch,
                "enter_vehicle": t < self._vehicle_until}

    # -- entry point ------------------------------------------------------------
    def update(self, frame: Frame) -> Intent:
        f = self._features(frame.pose) if frame.pose is not None else None
        if f is None:
            self._soft_reset()
            return IDLE
        dt = 1 / 30 if self._last_t is None else min(max(frame.t - self._last_t, 1 / 240), 0.25)
        self._last_t = frame.t
        if not self._calibrate(f):
            return Intent(tracking=True)

        sx, sy, sprint = self._move(f, frame.t)
        lx, ly = self._look(f)
        g = self._gestures(f, frame, dt)
        raw = (sx, sy, lx, ly)
        mx, my, rx, ry = (round(flt(v, dt), 4) for flt, v in zip(self._filters, raw))
        return Intent(move=(mx, my), look=(rx, ry), sprint=sprint, tracking=True, **g)
