"""Portion 1: booking edge cases from the design doc and README.

Covers double booking, sold-out showtimes, cancellation, concurrent booking
attempts and invalid seat selections.
"""

import threading
from concurrent.futures import ThreadPoolExecutor

import pytest

from theatre_booking import (
    BookingError,
    InvalidSeatError,
    NotFoundError,
    SeatAlreadyBookedError,
    ShowtimeFullError,
)

# ---------------------------------------------------------------------------
# Design doc: "If seat is already booked -> This seat is already booked"
# ---------------------------------------------------------------------------


class TestDoubleBooking:
    def test_booking_a_taken_seat_is_rejected(self, theatre, showtime):
        theatre.book_seats(showtime.id, ["A1"], "Alice")
        with pytest.raises(SeatAlreadyBookedError, match="This seat is already booked: A1"):
            theatre.book_seats(showtime.id, ["A1"], "Bob")

    def test_original_booking_survives_a_rejected_double_book(self, theatre, showtime):
        first = theatre.book_seats(showtime.id, ["A1"], "Alice")
        with pytest.raises(SeatAlreadyBookedError):
            theatre.book_seats(showtime.id, ["A1"], "Bob")
        assert theatre.get_booking(first.id).customer == "Alice"
        assert theatre.bookings_for("Bob") == []

    def test_same_customer_cannot_rebook_own_seat(self, theatre, showtime):
        theatre.book_seats(showtime.id, ["B2"], "Alice")
        with pytest.raises(SeatAlreadyBookedError):
            theatre.book_seats(showtime.id, ["B2"], "Alice")

    def test_error_lists_every_taken_seat(self, theatre, showtime):
        theatre.book_seats(showtime.id, ["A1", "A3"], "Alice")
        with pytest.raises(SeatAlreadyBookedError, match="A1, A3"):
            theatre.book_seats(showtime.id, ["A1", "A2", "A3"], "Bob")

    def test_seat_label_variants_count_as_the_same_seat(self, theatre, showtime):
        theatre.book_seats(showtime.id, ["A1"], "Alice")
        with pytest.raises(SeatAlreadyBookedError):
            theatre.book_seats(showtime.id, [" a1 "], "Bob")


class TestAllOrNothing:
    def test_partial_conflict_books_none_of_the_seats(self, theatre, showtime):
        theatre.book_seats(showtime.id, ["A2"], "Alice")
        with pytest.raises(SeatAlreadyBookedError):
            theatre.book_seats(showtime.id, ["A1", "A2", "A3"], "Bob")
        assert not showtime.is_booked("A1")
        assert not showtime.is_booked("A3")
        assert showtime.available_count == 11

    def test_one_invalid_seat_books_none_of_the_seats(self, theatre, showtime):
        with pytest.raises(InvalidSeatError):
            theatre.book_seats(showtime.id, ["A1", "Z9"], "Bob")
        assert not showtime.is_booked("A1")
        assert showtime.available_count == 12


# ---------------------------------------------------------------------------
# Design doc: "If seats is full -> No more seats available"
# ---------------------------------------------------------------------------


class TestSoldOut:
    def test_full_showtime_rejects_new_bookings(self, theatre, tiny_showtime):
        theatre.book_seats(tiny_showtime.id, ["A1", "A2"], "Alice")
        assert tiny_showtime.is_full
        with pytest.raises(ShowtimeFullError, match="No more seats available"):
            theatre.book_seats(tiny_showtime.id, ["A1"], "Bob")

    def test_full_showtime_drops_out_of_available_showtimes(self, theatre, tiny_showtime):
        movie = theatre.get_movie("Short")
        assert movie.available_showtimes() == [tiny_showtime]
        theatre.book_seats(tiny_showtime.id, ["A1", "A2"], "Alice")
        assert movie.available_showtimes() == []
        assert movie.showtimes == [tiny_showtime]

    def test_booking_the_last_seat_succeeds(self, theatre, tiny_showtime):
        theatre.book_seats(tiny_showtime.id, ["A1"], "Alice")
        booking = theatre.book_seats(tiny_showtime.id, ["A2"], "Bob")
        assert booking.seats == ["A2"]
        assert tiny_showtime.available_count == 0

    def test_cancelling_reopens_a_sold_out_showtime(self, theatre, tiny_showtime):
        booking = theatre.book_seats(tiny_showtime.id, ["A1", "A2"], "Alice")
        theatre.cancel_booking(booking.id)
        assert not tiny_showtime.is_full
        assert theatre.book_seats(tiny_showtime.id, ["A2"], "Bob").seats == ["A2"]


# ---------------------------------------------------------------------------
# Design doc: "cancel_bookings: if user has a confirmed seat, remove it and
# have it as open"
# ---------------------------------------------------------------------------


class TestCancellation:
    def test_cancel_frees_all_seats_in_the_booking(self, theatre, showtime):
        booking = theatre.book_seats(showtime.id, ["A1", "A2"], "Alice")
        cancelled = theatre.cancel_booking(booking.id)
        assert cancelled is booking
        assert not showtime.is_booked("A1")
        assert not showtime.is_booked("A2")
        assert showtime.available_count == 12

    def test_cancelled_seat_can_be_rebooked_by_someone_else(self, theatre, showtime):
        booking = theatre.book_seats(showtime.id, ["C4"], "Alice")
        theatre.cancel_booking(booking.id)
        assert theatre.book_seats(showtime.id, ["C4"], "Bob").customer == "Bob"

    def test_cancel_only_affects_that_booking(self, theatre, showtime):
        alice = theatre.book_seats(showtime.id, ["A1"], "Alice")
        theatre.book_seats(showtime.id, ["A2"], "Bob")
        theatre.cancel_booking(alice.id)
        assert showtime.is_booked("A2")
        assert len(theatre.bookings_for("Bob")) == 1

    def test_cancelling_twice_fails(self, theatre, showtime):
        booking = theatre.book_seats(showtime.id, ["A1"], "Alice")
        theatre.cancel_booking(booking.id)
        with pytest.raises(NotFoundError, match="No confirmed booking"):
            theatre.cancel_booking(booking.id)

    def test_second_cancel_does_not_free_a_seat_rebooked_by_someone_else(self, theatre, showtime):
        alice = theatre.book_seats(showtime.id, ["A1"], "Alice")
        theatre.cancel_booking(alice.id)
        theatre.book_seats(showtime.id, ["A1"], "Bob")
        with pytest.raises(NotFoundError):
            theatre.cancel_booking(alice.id)
        assert showtime.is_booked("A1")

    def test_cancelling_unknown_booking_fails(self, theatre):
        with pytest.raises(NotFoundError):
            theatre.cancel_booking(999)

    def test_cancelled_booking_is_no_longer_retrievable(self, theatre, showtime):
        booking = theatre.book_seats(showtime.id, ["A1"], "Alice")
        theatre.cancel_booking(booking.id)
        with pytest.raises(NotFoundError):
            theatre.get_booking(booking.id)
        assert theatre.bookings_for("Alice") == []


class TestShowtimeIsolation:
    def test_booking_one_showtime_does_not_affect_another(self, theatre, showtime):
        evening = theatre.schedule_showtime("Feature", "Screen 1", showtime.end_time)
        theatre.book_seats(showtime.id, ["A1"], "Alice")
        assert not evening.is_booked("A1")
        assert theatre.book_seats(evening.id, ["A1"], "Bob").showtime is evening


# ---------------------------------------------------------------------------
# README: concurrent booking attempts
# ---------------------------------------------------------------------------


def _race(n_threads, attempt):
    """Run attempt(i) on n threads released at the same instant.

    Returns (successes, failures) where failures are BookingError instances.
    """
    barrier = threading.Barrier(n_threads)

    def worker(i):
        barrier.wait()
        try:
            return ("ok", attempt(i))
        except BookingError as exc:
            return ("err", exc)

    with ThreadPoolExecutor(max_workers=n_threads) as pool:
        results = list(pool.map(worker, range(n_threads)))
    successes = [r for kind, r in results if kind == "ok"]
    failures = [r for kind, r in results if kind == "err"]
    return successes, failures


class TestConcurrentBooking:
    @pytest.mark.parametrize("n_threads", [2, 10, 50])
    def test_many_threads_same_seat_exactly_one_wins(self, theatre, showtime, n_threads):
        successes, failures = _race(n_threads, lambda i: theatre.book_seats(showtime.id, ["B2"], f"user{i}"))
        assert len(successes) == 1
        assert len(failures) == n_threads - 1
        assert all(isinstance(f, SeatAlreadyBookedError) for f in failures)
        assert showtime.available_count == 11

    def test_overlapping_multi_seat_requests_never_share_a_seat(self, theatre, showtime):
        # A1+A2 vs A2+A3: they share A2, so only one can win.
        requests = [["A1", "A2"], ["A2", "A3"]]
        successes, failures = _race(2, lambda i: theatre.book_seats(showtime.id, requests[i], f"user{i}"))
        assert len(successes) == 1
        assert len(failures) == 1
        winner = successes[0]
        loser_only_seat = {"A1", "A3"} - set(winner.seats)
        # The loser's non-overlapping seat must not be left booked (all-or-nothing).
        assert all(not showtime.is_booked(s) for s in loser_only_seat)
        assert showtime.available_count == 10

    def test_overlapping_chain_of_requests_stays_consistent(self, theatre, showtime):
        # Row A: [A1,A2], [A2,A3], [A3,A4] - every seat booked at most once.
        requests = [["A1", "A2"], ["A2", "A3"], ["A3", "A4"]] * 5
        successes, _ = _race(len(requests), lambda i: theatre.book_seats(showtime.id, requests[i], f"user{i}"))
        booked = [seat for b in successes for seat in b.seats]
        assert len(booked) == len(set(booked)), "a seat was booked twice"
        assert showtime.available_count == 12 - len(booked)

    def test_distinct_seats_booked_concurrently_all_succeed(self, theatre, showtime):
        seats = showtime.available_seats()  # 12 seats
        successes, failures = _race(len(seats), lambda i: theatre.book_seats(showtime.id, [seats[i]], f"user{i}"))
        assert len(successes) == 12
        assert failures == []
        assert showtime.is_full
        assert len({b.id for b in successes}) == 12, "booking ids must be unique"

    def test_racing_for_the_last_seats_never_oversells(self, theatre, tiny_showtime):
        successes, failures = _race(20, lambda i: theatre.book_seats(tiny_showtime.id, [f"A{i % 2 + 1}"], f"user{i}"))
        assert len(successes) == 2
        assert {b.seats[0] for b in successes} == {"A1", "A2"}
        assert len(failures) == 18
        assert tiny_showtime.is_full

    def test_concurrent_cancel_and_rebook(self, theatre, showtime):
        booking = theatre.book_seats(showtime.id, ["C1"], "Alice")

        def attempt(i):
            if i == 0:
                return theatre.cancel_booking(booking.id)
            return theatre.book_seats(showtime.id, ["C1"], f"user{i}")

        successes, _ = _race(10, attempt)
        rebooks = [b for b in successes if b.customer != "Alice"]
        assert len(rebooks) <= 1
        assert showtime.is_booked("C1") == (len(rebooks) == 1)

    def test_concurrent_double_cancel_only_one_succeeds(self, theatre, showtime):
        booking = theatre.book_seats(showtime.id, ["C1"], "Alice")
        successes, failures = _race(10, lambda i: theatre.cancel_booking(booking.id))
        assert len(successes) == 1
        assert all(isinstance(f, NotFoundError) for f in failures)


# ---------------------------------------------------------------------------
# README: invalid seat selections
# ---------------------------------------------------------------------------


class TestInvalidSeats:
    @pytest.mark.parametrize("seat", ["Z9", "D1", "A0", "A5", "A99"])
    def test_out_of_range_seats_are_rejected(self, theatre, showtime, seat):
        with pytest.raises(InvalidSeatError, match="does not exist"):
            theatre.book_seats(showtime.id, [seat], "Alice")

    @pytest.mark.parametrize("seat", ["1A", "AA1", "", " ", "A", "A-1", "A1.5", "@1", "É1", "A²", "A٣"])
    def test_malformed_seats_are_rejected(self, theatre, showtime, seat):
        with pytest.raises(InvalidSeatError):
            theatre.book_seats(showtime.id, [seat], "Alice")

    @pytest.mark.parametrize("seat", [None, 11, ("A", 1)])
    def test_non_string_seats_are_rejected(self, theatre, showtime, seat):
        with pytest.raises(InvalidSeatError, match="Invalid seat"):
            theatre.book_seats(showtime.id, [seat], "Alice")

    def test_empty_selection_is_rejected(self, theatre, showtime):
        with pytest.raises(InvalidSeatError, match="No seats selected"):
            theatre.book_seats(showtime.id, [], "Alice")

    @pytest.mark.parametrize("seats", [["A1", "A1"], ["A1", "a1"], ["B2", " b2 "]])
    def test_same_seat_twice_in_one_request_is_rejected(self, theatre, showtime, seats):
        with pytest.raises(InvalidSeatError, match="more than once"):
            theatre.book_seats(showtime.id, seats, "Alice")
        assert showtime.available_count == 12

    @pytest.mark.parametrize("seat", ["a1", " A1 ", " a1 ", "A1\n", "\tc4"])
    def test_lowercase_and_padded_labels_are_accepted(self, theatre, showtime, seat):
        booking = theatre.book_seats(showtime.id, [seat], "Alice")
        assert booking.seats == [seat.strip().upper()]

    def test_invalid_seat_on_unknown_showtime_reports_showtime(self, theatre):
        with pytest.raises(NotFoundError, match="No showtime"):
            theatre.book_seats(42, ["A1"], "Alice")

    def test_seats_can_be_any_iterable(self, theatre, showtime):
        booking = theatre.book_seats(showtime.id, (s for s in ["A1", "A2"]), "Alice")
        assert booking.seats == ["A1", "A2"]

    @pytest.mark.parametrize("customer", ["", "   "])
    def test_blank_customer_name_is_rejected(self, theatre, showtime, customer):
        with pytest.raises(ValueError, match="Customer name"):
            theatre.book_seats(showtime.id, ["A1"], customer)
        assert showtime.available_count == 12
