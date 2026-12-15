from datetime import datetime

import pytest

from theatre_booking import Movie, Theatre

START = datetime(2026, 12, 14, 14, 0)


@pytest.fixture
def theatre() -> Theatre:
    """A theatre with one 3x4 screen, one 1x2 screen and two movies."""
    t = Theatre("Test Cinema")
    t.add_screen("Screen 1", rows=3, cols=4)
    t.add_screen("Tiny", rows=1, cols=2)
    t.add_movie(Movie("Feature", duration=120))
    t.add_movie(Movie("Short", duration=30))
    return t


@pytest.fixture
def showtime(theatre):
    """A 14:00 showing of 'Feature' on the 3x4 'Screen 1' (seats A1..C4)."""
    return theatre.schedule_showtime("Feature", "Screen 1", START)


@pytest.fixture
def tiny_showtime(theatre):
    """A showing on the 2-seat 'Tiny' screen (seats A1, A2), handy for sell-outs."""
    return theatre.schedule_showtime("Short", "Tiny", START)
