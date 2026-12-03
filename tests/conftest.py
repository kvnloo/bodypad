import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))

from bodypad.intent import IntentEngine  # noqa: E402
from bodypad.profile import load_profile  # noqa: E402


@pytest.fixture
def profile():
    return load_profile("gta6")


@pytest.fixture
def engine(profile):
    return IntentEngine(profile)


def run(engine, frames):
    """Feed frames, return the list of Intents."""
    return [engine.update(f) for f in frames]
