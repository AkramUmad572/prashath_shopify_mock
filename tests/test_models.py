"""Unit tests for the model classes: setup validation, lookups, scheduling and display."""

from datetime import timedelta

import pytest

from theatre_booking import Booking, Movie, NotFoundError, SchedulingError, Screen, Showtime

from .conftest import START


class TestMovie:
    def test_attributes(self):
        movie = Movie("  Feature  ", duration=90)
        assert movie.title == "Feature"
        assert movie.duration == 90
        assert movie.showtimes == []
        assert repr(movie) == "Movie(title='Feature', duration=90)"

    @pytest.mark.parametrize("title", ["", "   "])
    def test_blank_title_rejected(self, title):
        with pytest.raises(ValueError, match="title"):
            Movie(title, duration=90)

    @pytest.mark.parametrize("duration", [0, -10])
    def test_non_positive_duration_rejected(self, duration):
        with pytest.raises(ValueError, match="duration"):
            Movie("Feature", duration=duration)

    def test_showtimes_sorted_by_start(self, theatre):
        late = theatre.schedule_showtime("Feature", "Screen 1", START + timedelta(hours=5))
        early = theatre.schedule_showtime("Feature", "Screen 1", START)
        assert theatre.get_movie("Feature").showtimes == [early, late]


class TestScreen:
    def test_attributes(self, theatre):
        screen = theatre.get_screen("Screen 1")
        assert (screen.name, screen.rows, screen.cols) == ("Screen 1", 3, 4)
        assert screen in theatre.screens

    @pytest.mark.parametrize(
        "name, rows, cols, msg",
        [("", 3, 3, "name"), ("  ", 3, 3, "name"), ("S", 0, 3, "rows"), ("S", 27, 3, "rows"), ("S", 3, 0, "column")],
    )
    def test_invalid_layout_rejected(self, name, rows, cols, msg):
        with pytest.raises(ValueError, match=msg):
            Screen(name, rows, cols)

    def test_max_rows_allowed(self):
        assert Screen("Big", 26, 1).rows == 26


class TestTheatreRegistry:
    def test_duplicate_screen_rejected(self, theatre):
        with pytest.raises(ValueError, match="already exists"):
            theatre.add_screen("Screen 1", 2, 2)

    def test_duplicate_movie_rejected(self, theatre):
        with pytest.raises(ValueError, match="already exists"):
            theatre.add_movie(Movie("Feature", 100))

    def test_movies_listed(self, theatre):
        assert [m.title for m in theatre.movies] == ["Feature", "Short"]

    @pytest.mark.parametrize(
        "lookup, arg",
        [("get_screen", "Nope"), ("get_movie", "Nope"), ("get_showtime", 99), ("get_booking", 99)],
    )
    def test_unknown_lookups_raise_not_found(self, theatre, lookup, arg):
        with pytest.raises(NotFoundError):
            getattr(theatre, lookup)(arg)

    def test_bookings_for_customer(self, theatre, showtime):
        theatre.book_seats(showtime.id, ["A1"], "Alice")
        theatre.book_seats(showtime.id, ["A2"], " Alice ")
        theatre.book_seats(showtime.id, ["A3"], "Bob")
        assert [b.seats for b in theatre.bookings_for("Alice")] == [["A1"], ["A2"]]


class TestScheduling:
    def test_schedule_assigns_incrementing_ids(self, theatre):
        a = theatre.schedule_showtime("Feature", "Screen 1", START)
        b = theatre.schedule_showtime("Short", "Tiny", START)
        assert (a.id, b.id) == (1, 2)
        assert theatre.get_showtime(a.id) is a

    def test_end_time_uses_movie_duration(self, showtime):
        assert showtime.end_time == START + timedelta(minutes=120)

    @pytest.mark.parametrize("offset_minutes", [0, 60, 119, -29])
    def test_overlap_on_same_screen_rejected(self, theatre, showtime, offset_minutes):
        with pytest.raises(SchedulingError, match="already in use"):
            theatre.schedule_showtime("Short", "Screen 1", START + timedelta(minutes=offset_minutes))

    @pytest.mark.parametrize("offset_minutes", [120, -30, 300])
    def test_back_to_back_and_separate_slots_allowed(self, theatre, showtime, offset_minutes):
        theatre.schedule_showtime("Short", "Screen 1", START + timedelta(minutes=offset_minutes))

    def test_same_time_on_different_screens_allowed(self, theatre, showtime):
        theatre.schedule_showtime("Short", "Tiny", START)

    def test_failed_schedule_does_not_consume_an_id(self, theatre, showtime):
        with pytest.raises(SchedulingError):
            theatre.schedule_showtime("Short", "Screen 1", START)
        assert theatre.schedule_showtime("Short", "Tiny", START).id == showtime.id + 1

    def test_unknown_movie_or_screen(self, theatre):
        with pytest.raises(NotFoundError):
            theatre.schedule_showtime("Nope", "Screen 1", START)
        with pytest.raises(NotFoundError):
            theatre.schedule_showtime("Feature", "Nope", START)

    def test_theatre_showtimes_sorted(self, theatre):
        late = theatre.schedule_showtime("Short", "Tiny", START + timedelta(hours=1))
        early = theatre.schedule_showtime("Feature", "Screen 1", START)
        assert theatre.showtimes == [early, late]


class TestSeatsAndDisplay:
    def test_all_seats_available_initially(self, showtime):
        seats = showtime.available_seats()
        assert seats[0] == "A1" and seats[-1] == "C4"
        assert len(seats) == showtime.total_seats == 12

    def test_available_seats_excludes_booked(self, theatre, showtime):
        theatre.book_seats(showtime.id, ["A1", "C4"], "Alice")
        assert "A1" not in showtime.available_seats()
        assert "C4" not in showtime.available_seats()
        assert len(showtime.available_seats()) == 10

    def test_parse_and_label_round_trip(self, showtime):
        assert showtime.parse_seat("c4") == (2, 3)
        assert Showtime.seat_label(2, 3) == "C4"

    def test_release_is_safe_for_unbooked_seats(self, showtime):
        showtime.release(["A1"])
        assert showtime.available_count == 12

    def test_grid_display(self, theatre, showtime):
        theatre.book_seats(showtime.id, ["A1", "B3"], "Alice")
        grid = theatre.display_available_seats(showtime.id)
        lines = grid.splitlines()
        assert lines[0] == "Feature - Screen 1 - 2026-12-14 14:00"
        assert "SCREEN" in lines[1]
        assert lines[2].split() == ["1", "2", "3", "4"]
        assert lines[3] == " A  [X] [ ] [ ] [ ]"
        assert lines[4] == " B  [ ] [ ] [X] [ ]"
        assert lines[5] == " C  [ ] [ ] [ ] [ ]"
        assert lines[6].startswith("Available: 10/12")

    def test_grid_widens_for_double_digit_columns(self, theatre):
        theatre.add_screen("Wide", rows=1, cols=12)
        st = theatre.schedule_showtime("Short", "Wide", START)
        header = st.seat_grid().splitlines()[2]
        assert header.split()[-1] == "12"

    def test_display_unknown_showtime(self, theatre):
        with pytest.raises(NotFoundError):
            theatre.display_available_seats(99)

    def test_showtime_repr(self, showtime):
        assert repr(showtime) == "Showtime(id=1, movie='Feature', screen='Screen 1', start=2026-12-14 14:00)"


class TestBooking:
    def test_booking_fields_and_str(self, theatre, showtime):
        booking = theatre.book_seats(showtime.id, ["A1", "A2"], "  Alice ")
        assert isinstance(booking, Booking)
        assert booking.customer == "Alice"
        assert booking.showtime is showtime
        assert str(booking) == ("Booking #1 for Alice: Feature on Screen 1 at 2026-12-14 14:00, seats A1, A2")
