"""One recorded clip, every adapter's receiver: what arrives must equal what was sent.

python = in-process Tester; chiaki-ng = the C parser the Qt adapter compiles in;
greenlight = the Node parser the Electron preload uses.
"""
import os
import shutil
import subprocess
from pathlib import Path

import pytest

from bodypad.bench import c_probe_cmd, node_probe_cmd, qt_probe_cmd, run_probe, run_python
from bodypad.clip import load_landmarks
from bodypad.profile import load_profile

ROOT = Path(__file__).parent.parent
CLIP = Path(__file__).parent / "clips" / "synthetic.npz"


@pytest.fixture(scope="module")
def frames():
    return load_landmarks(CLIP)


@pytest.fixture(scope="module")
def profile():
    return load_profile("gta6")


@pytest.fixture(scope="module")
def c_probe(tmp_path_factory):
    try:
        return c_probe_cmd(tmp_path_factory.mktemp("c"))
    except RuntimeError as e:
        pytest.skip(str(e))


@pytest.fixture(scope="module")
def node_probe():
    try:
        return node_probe_cmd()
    except RuntimeError as e:
        pytest.skip(str(e))


@pytest.fixture(scope="module")
def qt_probe(tmp_path_factory):
    src = os.environ.get("BODYPAD_CHIAKI_SRC")
    if not src:
        pytest.skip("set BODYPAD_CHIAKI_SRC to a chiaki-ng checkout patched by adapters/chiaki-ng/apply.sh (needs Qt6 + cmake)")
    try:
        return qt_probe_cmd(tmp_path_factory.mktemp("qt"), Path(src))
    except RuntimeError as e:
        pytest.skip(str(e))


def check(result):
    s = result.summary()
    assert result.identical, s
    assert len(result.sent) > 100
    # the clip must actually exercise the pad, or "identical" proves nothing
    assert any(p.ly < -10000 for p in result.sent), "walk never pushed the stick"
    assert any(p.pressed("square") for p in result.sent), "jump never pressed"
    assert any(p.pressed("l3") for p in result.sent), "crouch never pressed"
    assert any(p.lx > 10000 for p in result.sent), "lean never strafed"
    assert all(x >= 0 for x in result.latency_ms)  # empty for receivers that do not expose t_capture (Qt)
    return s


def test_python_receiver(frames, profile):
    check(run_python(frames, profile))


def test_chiaki_ng_c_parser(frames, profile, c_probe):
    check(run_probe("chiaki-ng", c_probe, frames, profile))


def test_chiaki_ng_qt_adapter(frames, profile, qt_probe):
    """The real BodypadInput (QUdpSocket), compiled from the patched chiaki-ng tree; paced so Qt sees one datagram per read."""
    check(run_probe("chiaki-ng-qt", qt_probe, frames, profile, pace_s=0.004))


def test_greenlight_node_parser(frames, profile, node_probe):
    check(run_probe("greenlight", node_probe, frames, profile))


def test_greenlight_hook_unit_tests():
    node = shutil.which("node")
    if node is None:
        pytest.skip("no node")
    r = subprocess.run([node, "--test", str(ROOT / "adapters" / "greenlight" / "test" / "hook.test.js")], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
