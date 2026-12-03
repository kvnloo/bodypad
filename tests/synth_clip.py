"""A short synthetic clip: stand, walk in place, stand. Shared by the pad/wire tests."""
from poses import frames, standing, walk


def clip():
    return frames(standing(), 1.0) + walk(2.0, 4.0, 1.0) + frames(standing(), 2.0, 3.0)
