"""Profile parsing, intent -> pad mapping, wire format, and the UDP path end to end."""
import pytest
from conftest import run
from poses import standing, walk

from bodypad.clip import load_landmarks, save_landmarks
from bodypad.intent import IntentEngine
from bodypad.gamepad import BUTTON_BITS, WIRE_SIZE, PadState, map_intent, pack, unpack
from bodypad.pipeline import Pipeline
from bodypad.profile import ProfileError, load_profile, parse_profile
from bodypad.sinks import Tester, UdpSink, render
from bodypad.types import Intent


def test_bundled_profile_loads_and_binds_every_intent(profile):
    assert profile.name == "gta6-ps5"
    for k in ("move", "look", "aim", "fire", "melee", "jump", "sprint", "crouch", "enter_vehicle"):
        assert k in profile.bindings


@pytest.mark.parametrize("data", [
    {"name": "x", "tuning": {"typo_key": 1}},
    {"name": "x", "tuning": {"move_mode": "teleport"}},
    {"name": "x", "tuning": {"pulse": "fast"}},
    {"name": "x", "bindings": {"jump": "nowhere"}},
    {"name": "x", "bindings": {"move": "cross"}},
    {"name": "x", "bindings": {"dance": "cross"}},
    {"tuning": {}},
])
def test_bad_profiles_fail_loudly(data):
    with pytest.raises(ProfileError):
        parse_profile(data)


def test_int_is_accepted_for_float_tuning():
    assert parse_profile({"name": "x", "tuning": {"pulse": 1}}).tuning.pulse == 1.0


def test_move_forward_pushes_left_stick_up_which_is_negative_y(profile):
    pad = map_intent(Intent(move=(0.0, 1.0), look=(1.0, 0.0), tracking=True), profile)
    assert pad.ly == -32767 and pad.lx == 0 and pad.rx == 32767


def test_buttons_and_triggers_follow_bindings(profile):
    pad = map_intent(Intent(aim=True, fire=True, melee=True, jump=True, tracking=True), profile)
    assert pad.l2 == 255 and pad.r2 == 255
    assert pad.pressed("circle") and pad.pressed("square") and not pad.pressed("cross")


def test_rebinding_changes_the_pad_without_code():
    p = parse_profile({"name": "alt", "bindings": {"jump": "cross", "move": "right_stick"}})
    pad = map_intent(Intent(jump=True, move=(1.0, 0.0), tracking=True), p)
    assert pad.pressed("cross") and pad.rx == 32767 and pad.lx == 0


def test_axes_clip_to_int16(profile):
    pad = map_intent(Intent(move=(5.0, -5.0), tracking=True), profile)
    assert (pad.lx, pad.ly) == (32767, 32767)


def test_wire_roundtrip_and_size():
    s = PadState(BUTTON_BITS["cross"] | BUTTON_BITS["l3"], -32767, 5, 32767, -1, 255, 7)
    b = pack(s, 70000, 123456789)
    assert len(b) == WIRE_SIZE == 32
    assert unpack(b) == (s, 70000, 123456789)


def test_wire_rejects_garbage():
    with pytest.raises(ValueError):
        unpack(b"short")
    with pytest.raises(ValueError):
        unpack(b"XXXX" + bytes(28))


def test_button_bits_match_chiaki_ng_header():
    # lib/include/chiaki/controller.h: CROSS=1<<0 MOON=1<<1 BOX=1<<2 PYRAMID=1<<3 ... L3=1<<10 R3=1<<11
    assert (BUTTON_BITS["cross"], BUTTON_BITS["circle"], BUTTON_BITS["square"], BUTTON_BITS["triangle"]) == (1, 2, 4, 8)
    assert (BUTTON_BITS["l1"], BUTTON_BITS["r1"], BUTTON_BITS["l3"], BUTTON_BITS["r3"]) == (256, 512, 1024, 2048)


def test_walking_clip_drives_forward_stick_over_udp(profile):
    """Recorded-style clip -> pipeline -> UDP -> tester: the receiver sees the player walk."""
    tester = Tester("127.0.0.1", 0)
    sink = UdpSink("127.0.0.1", tester.port)
    pipe = Pipeline(profile, None, [sink])
    from synth_clip import clip
    seen = []
    for fr in clip():
        pipe.step_frame(fr)
        while tester.poll(0.02):
            seen.append(tester.state)
    sink.close(); tester.close()
    assert tester.received == len(clip()) and tester.lost == 0 and tester.dropped == 0
    assert min(s.ly for s in seen) < -10000           # stick pushed forward
    assert seen[0].ly == 0 and seen[-1].ly == 0       # idle at both ends
    assert all(l >= 0 for l in tester.latency_ms)
    assert "L(" in render(seen[-1])


def test_landmark_clip_roundtrip(tmp_path):
    from synth_clip import clip
    frames = clip()
    save_landmarks(tmp_path / "c.npz", frames)
    back = load_landmarks(tmp_path / "c.npz")
    assert len(back) == len(frames)
    assert back[10].pose.shape == (33, 4) and abs(back[10].t - frames[10].t) < 1e-9
    def moves(fs):
        return [i.move for i in run(IntentEngine(load_profile("gta6")), fs)]
    assert moves(back) == moves(frames)
