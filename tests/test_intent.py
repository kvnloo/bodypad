"""Behavior of the intent engine on synthetic skeletons: what the player does -> what the intent says."""
import numpy as np
from conftest import run
from poses import FPS, frames, hand, shifted, standing, walk

from bodypad.types import IDLE, Frame, P

BODY = [P.NOSE, P.L_EAR, P.R_EAR, P.L_SHOULDER, P.R_SHOULDER, P.L_ELBOW, P.R_ELBOW]


def settle(engine, p=None, seconds=1.0):
    """Calibrate on a neutral stance; return the time after it."""
    run(engine, frames(standing() if p is None else p, seconds))
    return seconds


def any_true(intents, name):
    return any(getattr(i, name) for i in intents)


def test_neutral_stance_is_idle(engine):
    out = run(engine, frames(standing(), 2.0))
    assert all(i.move == (0, 0) and i.look == (0, 0) for i in out)
    assert not any(any_true(out, n) for n in ("aim", "fire", "melee", "jump", "sprint", "crouch", "enter_vehicle"))
    assert out[-1].tracking


def test_lean_right_strafes_right_and_left_strafes_left(engine):
    t = settle(engine)
    out = run(engine, frames(shifted(standing(), BODY, dx=0.12), 1.0, t))
    assert out[-1].move[0] > 0.9
    out = run(engine, frames(shifted(standing(), BODY, dx=-0.12), 1.0, t + 1))
    assert out[-1].move[0] < -0.9


def test_walking_in_place_moves_forward_and_stopping_stops(engine):
    t = settle(engine)
    out = run(engine, walk(3.0, 4.0, t))   # 4 steps/s
    assert out[-1].move[1] > 0.4
    out = run(engine, frames(standing(), 2.0, t + 3))
    assert out[-1].move[1] < 0.05


def test_running_cadence_sprints_walking_does_not(engine):
    t = settle(engine)
    slow = run(engine, walk(3.0, 1.8, t))
    assert not any_true(slow, "sprint")
    fast = run(engine, walk(3.0, 4.0, t + 3))
    assert fast[-1].sprint and fast[-1].move[1] > 0.9


def test_leaning_away_from_camera_backs_up(engine):
    t = settle(engine)
    leaned = shifted(standing(), [P.L_SHOULDER, P.R_SHOULDER, P.NOSE], dz=0.2)  # shoulders farther than hips
    out = run(engine, frames(leaned, 1.0, t))
    assert out[-1].move[1] < -0.9


def test_head_turn_looks_in_that_direction(engine):
    t = settle(engine)
    out = run(engine, frames(shifted(standing(), [P.NOSE], dx=0.04), 1.0, t))
    assert out[-1].look[0] > 0.9
    out = run(engine, frames(shifted(standing(), [P.NOSE], dx=-0.04), 1.0, t + 1))
    assert out[-1].look[0] < -0.9


def test_gun_hand_aims_and_thumb_drop_fires(engine):
    t = settle(engine)
    p = standing()
    wrist = p[P.R_WRIST, :2]
    gun = [Frame(t=t + i / FPS, pose=p, hands=(hand(wrist),)) for i in range(15)]
    out = run(engine, gun)
    assert out[-1].aim and not any_true(out, "fire")
    t += 0.5
    shot = [Frame(t=t + i / FPS, pose=p, hands=(hand(wrist, thumb_down=True),)) for i in range(5)]
    assert run(engine, shot)[-1].fire
    t += 5 / FPS
    open_hand = [Frame(t=t + i / FPS, pose=p, hands=(hand(wrist, gun=False),)) for i in range(15)]
    out = run(engine, open_hand)
    assert not out[-1].aim and not out[-1].fire


def test_hand_identity_comes_from_position_not_handedness(engine):
    """A gun hand at the LEFT wrist aims even though it is listed first/second in any order."""
    t = settle(engine)
    p = standing()
    other = hand(p[P.R_WRIST, :2], gun=False)
    gun = hand(p[P.L_WRIST, :2])
    out = run(engine, [Frame(t=t + i / FPS, pose=p, hands=(other, gun)) for i in range(15)])
    assert out[-1].aim


def test_punch_pulses_melee_once_then_releases(engine):
    t = settle(engine)
    p = standing()
    seq = []
    for i in range(4):  # right wrist thrusts at the camera over 4 frames
        seq.append(Frame(t=t + i / FPS, pose=shifted(p, [P.R_WRIST], dz=-0.08 * (i + 1))))
    seq += [Frame(t=t + (4 + i) / FPS, pose=shifted(p, [P.R_WRIST], dz=-0.32)) for i in range(30)]
    out = run(engine, seq)
    on = [i for i, x in enumerate(out) if x.melee]
    assert on, "punch not detected"
    assert on[-1] - on[0] < 8            # pulse, not a latch
    assert not out[-1].melee


def test_slow_arm_movement_is_not_a_punch(engine):
    t = settle(engine)
    p = standing()
    out = run(engine, [Frame(t=t + i / FPS, pose=shifted(p, [P.R_WRIST], dz=-0.004 * i)) for i in range(60)])
    assert not any_true(out, "melee")


def test_fast_arm_swing_in_the_image_plane_is_not_a_punch(engine):
    """Jumping-jack arms move fast but sideways/up; only motion at the camera is a punch."""
    t = settle(engine)
    p = standing()
    out = run(engine, [Frame(t=t + i / FPS, pose=shifted(p, [P.R_WRIST], dy=-0.1 * i) if i < 5 else
                             shifted(p, [P.R_WRIST], dy=-0.5)) for i in range(30)])
    assert not any_true(out, "melee")


def test_both_hands_overhead_jumps(engine):
    t = settle(engine)
    up = shifted(standing(), [P.L_WRIST, P.R_WRIST], dy=-0.5)
    out = run(engine, frames(up, 0.5, t))
    assert out[-1].jump
    assert not run(engine, frames(standing(), 0.5, t + 0.5))[-1].jump


def test_one_hand_raised_does_not_jump(engine):
    t = settle(engine)
    out = run(engine, frames(shifted(standing(), [P.R_WRIST], dy=-0.5), 0.5, t))
    assert not any_true(out, "jump")


def test_squat_crouches(engine):
    t = settle(engine)
    p = standing()
    squat = p.copy()
    squat[[P.L_SHOULDER, P.R_SHOULDER, P.NOSE, P.L_EAR, P.R_EAR], 1] += 0.15
    squat[[P.L_HIP, P.R_HIP], 1] += 0.13
    squat[[P.L_KNEE, P.R_KNEE], 1] += 0.03
    out = run(engine, frames(squat, 0.5, t))
    assert out[-1].crouch
    assert not run(engine, frames(p, 0.5, t + 0.5))[-1].crouch


def test_steering_wheel_hold_enters_vehicle_once(engine):
    t = settle(engine)
    p = standing()
    wheel = p.copy()
    wheel[[P.L_WRIST, P.R_WRIST], 2] = -0.1
    wheel[P.L_WRIST, :2] = (0.35, 0.50)
    wheel[P.R_WRIST, :2] = (0.65, 0.50)
    ramp = []
    for i in range(15):   # raise the hands over 0.5 s, slow enough to avoid a punch
        a = (i + 1) / 15
        ramp.append(Frame(t=t + i / FPS, pose=p * (1 - a) + wheel * a))
    hold = [Frame(t=t + (15 + i) / FPS, pose=wheel) for i in range(60)]
    out = run(engine, ramp + hold)
    on = [i for i, x in enumerate(out) if x.enter_vehicle]
    assert on and on[-1] - on[0] < 8
    assert not any_true(out, "melee")


def test_losing_the_person_goes_neutral_and_keeps_calibration(engine):
    t = settle(engine)
    base = engine.base
    gone = run(engine, [Frame(t=t + i / FPS, pose=None) for i in range(5)])
    assert all(i == IDLE for i in gone)
    assert engine.base is base
    assert run(engine, frames(standing(), 0.5, t + 1))[-1].tracking


def test_low_visibility_counts_as_lost(engine):
    t = settle(engine)
    p = standing()
    p[P.L_SHOULDER, 3] = 0.1
    assert run(engine, frames(p, 0.2, t))[-1] == IDLE


def test_output_is_smooth_not_jittery(engine):
    """Noise inside the deadzone never reaches the stick."""
    t = settle(engine)
    rng = np.random.default_rng(0)
    noisy = [Frame(t=t + i / FPS, pose=standing() + rng.normal(0, 0.002, (33, 4)) * [1, 1, 1, 0])
             for i in range(90)]
    out = run(engine, noisy)
    assert max(abs(i.move[0]) for i in out) == 0 and max(abs(i.look[0]) for i in out) == 0
