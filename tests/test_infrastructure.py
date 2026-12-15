"""Portion 2: lint and infrastructure checks.

These make sure the project is wired up correctly: the code passes the linter,
the package imports and exports what it should, the demo data builds, and the
CLI runs end to end as a real process.
"""

import importlib
import importlib.util
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
SOURCES = ["theatre_booking", "main.py", "tests"]


def _ruff(*args):
    cmd = [sys.executable, "-m", "ruff", *args] if importlib.util.find_spec("ruff") else [shutil.which("ruff"), *args]
    if cmd[0] is None:
        pytest.skip("ruff is not installed (pip install -r requirements-dev.txt)")
    return subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)


# ---------------------------------------------------------------------------
# Lint
# ---------------------------------------------------------------------------


@pytest.mark.lint
def test_ruff_lint_passes():
    result = _ruff("check", *SOURCES)
    assert result.returncode == 0, f"ruff found problems:\n{result.stdout}{result.stderr}"


@pytest.mark.lint
def test_ruff_format_is_clean():
    result = _ruff("format", "--check", *SOURCES)
    assert result.returncode == 0, f"run `ruff format .` to fix:\n{result.stdout}{result.stderr}"


# ---------------------------------------------------------------------------
# Infrastructure
# ---------------------------------------------------------------------------


@pytest.mark.infra
@pytest.mark.parametrize("module", ["theatre_booking", "theatre_booking.movie", "theatre_booking.theatre", "main"])
def test_modules_import(module):
    importlib.import_module(module)


@pytest.mark.infra
def test_public_api_exports():
    import theatre_booking

    expected = {
        "Booking",
        "BookingError",
        "InvalidSeatError",
        "Movie",
        "NotFoundError",
        "SchedulingError",
        "Screen",
        "SeatAlreadyBookedError",
        "Showtime",
        "ShowtimeFullError",
        "Theatre",
    }
    assert set(theatre_booking.__all__) == expected
    for name in expected:
        assert hasattr(theatre_booking, name), name


@pytest.mark.infra
def test_all_errors_share_a_base_class():
    import theatre_booking as tb

    for exc in (
        tb.InvalidSeatError,
        tb.SeatAlreadyBookedError,
        tb.ShowtimeFullError,
        tb.NotFoundError,
        tb.SchedulingError,
    ):
        assert issubclass(exc, tb.BookingError)


@pytest.mark.infra
def test_demo_theatre_builds():
    from main import build_demo_theatre

    theatre = build_demo_theatre()
    assert len(theatre.screens) == 2
    assert len(theatre.movies) == 2
    assert len(theatre.showtimes) == 4
    assert all(s.available_count == s.total_seats for s in theatre.showtimes)


@pytest.mark.infra
def test_cli_runs_end_to_end_as_a_process():
    script = "\n".join(["1", "3", "1", "A1,A2", "Alice", "3", "1", "A1", "Bob", "4", "1", "5"]) + "\n"
    result = subprocess.run(
        [sys.executable, "main.py"], cwd=ROOT, input=script, capture_output=True, text=True, timeout=30
    )
    assert result.returncode == 0, result.stderr
    out = result.stdout
    assert "The Long Night" in out
    assert "Confirmed! Booking #1 for Alice" in out
    assert "Error: This seat is already booked: A1" in out
    assert "Cancelled. Seats A1, A2 are open again." in out
    assert out.rstrip().endswith("Goodbye!")
