"""Tests for the interactive CLI in main.py, driven by scripted input."""

from datetime import datetime

import pytest

import main
from theatre_booking import Theatre


@pytest.fixture
def run_cli(monkeypatch, capsys):
    """Run the CLI against a fresh demo theatre with the given input lines; return stdout."""

    def _run(*lines, theatre=None):
        inputs = iter(lines)
        monkeypatch.setattr("builtins.input", lambda prompt="": next(inputs))
        main.run(theatre or main.build_demo_theatre())
        return capsys.readouterr().out

    return _run


def test_quit(run_cli):
    assert "Goodbye!" in run_cli("5")


def test_list_movies(run_cli):
    out = run_cli("1", "5")
    assert "The Long Night (120 min)" in out
    assert "Paper Planets (95 min)" in out
    assert "[1] 14:00 on Screen 1 - 40 seats left" in out


def test_list_shows_sold_out_and_unscheduled(run_cli):
    from theatre_booking import Movie

    theatre = Theatre("T")
    theatre.add_screen("S", 1, 1)
    theatre.add_movie(Movie("Booked", 60))
    theatre.add_movie(Movie("Unscheduled", 60))
    st = theatre.schedule_showtime("Booked", "S", datetime(2026, 1, 1, 10))
    theatre.book_seats(st.id, ["A1"], "Alice")
    out = run_cli("1", "5", theatre=theatre)
    assert "SOLD OUT" in out
    assert "No showtimes scheduled" in out


def test_view_seats(run_cli):
    out = run_cli("2", "1", "5")
    assert "Available: 40/40" in out


def test_book_and_cancel(run_cli):
    out = run_cli("3", "1", "a1, A2", "Alice", "4", "1", "5")
    assert "Confirmed! Booking #1 for Alice" in out
    assert "seats A1, A2" in out
    assert "Cancelled. Seats A1, A2 are open again." in out


@pytest.mark.parametrize(
    "lines, message",
    [
        (("3", "1", "A1", "Alice", "3", "1", "A1", "Bob"), "Error: This seat is already booked: A1"),
        (("3", "1", "Z9", "Alice"), "Error: Seat Z9 does not exist"),
        (("3", "1", "", "Alice"), "Error: No seats selected"),
        (("3", "1", "A1", " "), "Error: Customer name cannot be empty"),
        (("2", "99"), "Error: No showtime with id 99"),
        (("4", "99"), "Error: No confirmed booking with id 99"),
    ],
)
def test_errors_are_printed_not_raised(run_cli, lines, message):
    out = run_cli(*lines, "5")
    assert message in out
    assert "Goodbye!" in out


@pytest.mark.parametrize("option", ["2", "3", "4"])
def test_non_numeric_id_is_handled(run_cli, option):
    out = run_cli(option, "abc", "5")
    assert "Please enter a number." in out


def test_unknown_menu_option(run_cli):
    assert "Unknown option." in run_cli("9", "5")
