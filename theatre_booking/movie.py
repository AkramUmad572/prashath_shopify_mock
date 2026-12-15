"""Movie and Showtime models."""

from __future__ import annotations

import string
import threading
from collections.abc import Iterable
from datetime import datetime, timedelta
from typing import TYPE_CHECKING

from .exceptions import InvalidSeatError, SeatAlreadyBookedError, ShowtimeFullError

if TYPE_CHECKING:  # pragma: no cover
    from .theatre import Screen


class Movie:
    """A movie with a title, a duration (minutes) and its scheduled showtimes."""

    def __init__(self, title: str, duration: int) -> None:
        if not title or not title.strip():
            raise ValueError("Movie title cannot be empty")
        if duration <= 0:
            raise ValueError("Movie duration must be a positive number of minutes")
        self.title = title.strip()
        self.duration = duration
        self._showtimes: list[Showtime] = []

    @property
    def showtimes(self) -> list[Showtime]:
        """Showtimes for this movie, sorted by start time."""
        return sorted(self._showtimes, key=lambda s: s.start_time)

    def available_showtimes(self) -> list[Showtime]:
        """Showtimes that still have at least one open seat."""
        return [s for s in self.showtimes if not s.is_full]

    def _add_showtime(self, showtime: Showtime) -> None:
        self._showtimes.append(showtime)

    def __repr__(self) -> str:
        return f"Movie(title={self.title!r}, duration={self.duration})"


class Showtime:
    """A single screening of a movie on a screen, with its own seat map.

    Seats are labelled like "A1": a row letter followed by a 1-based column.
    All reads/writes of the seat map go through a lock so concurrent bookings
    can never double-book a seat.
    """

    def __init__(self, showtime_id: int, movie: Movie, screen: Screen, start_time: datetime) -> None:
        self.id = showtime_id
        self.movie = movie
        self.screen = screen
        self.start_time = start_time
        self._booked: set[tuple[int, int]] = set()
        self._lock = threading.Lock()

    @property
    def end_time(self) -> datetime:
        return self.start_time + timedelta(minutes=self.movie.duration)

    @property
    def total_seats(self) -> int:
        return self.screen.rows * self.screen.cols

    @property
    def available_count(self) -> int:
        with self._lock:
            return self.total_seats - len(self._booked)

    @property
    def is_full(self) -> bool:
        return self.available_count == 0

    # ---- seat helpers -------------------------------------------------

    def parse_seat(self, label: str) -> tuple[int, int]:
        """Convert a label like "B7" into zero-based (row, col) indices."""
        if not isinstance(label, str):
            raise InvalidSeatError(f"Invalid seat: {label!r}")
        label = label.strip().upper()
        number = label[1:]
        # isascii() guards against Unicode digits like "²" that isdigit() accepts but int() can't parse.
        if len(label) < 2 or label[0] not in string.ascii_uppercase or not (number.isascii() and number.isdigit()):
            raise InvalidSeatError(f"Invalid seat: {label!r} (expected format like 'A1')")
        row = string.ascii_uppercase.index(label[0])
        col = int(label[1:]) - 1
        if row >= self.screen.rows or not 0 <= col < self.screen.cols:
            raise InvalidSeatError(f"Seat {label} does not exist on {self.screen.name}")
        return row, col

    @staticmethod
    def seat_label(row: int, col: int) -> str:
        return f"{string.ascii_uppercase[row]}{col + 1}"

    def is_booked(self, label: str) -> bool:
        seat = self.parse_seat(label)
        with self._lock:
            return seat in self._booked

    def available_seats(self) -> list[str]:
        with self._lock:
            return [
                self.seat_label(r, c)
                for r in range(self.screen.rows)
                for c in range(self.screen.cols)
                if (r, c) not in self._booked
            ]

    # ---- booking ------------------------------------------------------

    def reserve(self, labels: Iterable[str]) -> list[str]:
        """Atomically reserve all given seats, or none of them.

        Returns the normalised seat labels that were reserved.
        """
        labels = list(labels)
        if not labels:
            raise InvalidSeatError("No seats selected")
        seats = [self.parse_seat(label) for label in labels]
        if len(set(seats)) != len(seats):
            raise InvalidSeatError("The same seat was selected more than once")

        with self._lock:
            if len(self._booked) == self.total_seats:
                raise ShowtimeFullError("No more seats available for this showtime")
            taken = [self.seat_label(*s) for s in seats if s in self._booked]
            if taken:
                raise SeatAlreadyBookedError(f"This seat is already booked: {', '.join(taken)}")
            self._booked.update(seats)
        return [self.seat_label(*s) for s in seats]

    def release(self, labels: Iterable[str]) -> None:
        """Make the given seats available again."""
        seats = [self.parse_seat(label) for label in labels]
        with self._lock:
            self._booked.difference_update(seats)

    # ---- display ------------------------------------------------------

    def seat_grid(self) -> str:
        """Simple text grid: '[ ]' = available, '[X]' = booked."""
        with self._lock:
            booked = set(self._booked)
        col_width = max(3, len(str(self.screen.cols)))
        header = "    " + " ".join(str(c + 1).center(col_width) for c in range(self.screen.cols))
        lines = [
            f"{self.movie.title} - {self.screen.name} - {self.start_time:%Y-%m-%d %H:%M}",
            "SCREEN".center(len(header)),
            header,
        ]
        for r in range(self.screen.rows):
            cells = ("[X]" if (r, c) in booked else "[ ]" for c in range(self.screen.cols))
            lines.append(f"{string.ascii_uppercase[r]:>2}  " + " ".join(cell.center(col_width) for cell in cells))
        lines.append(f"Available: {self.total_seats - len(booked)}/{self.total_seats}   [ ] open  [X] booked")
        return "\n".join(lines)

    def __repr__(self) -> str:
        return (
            f"Showtime(id={self.id}, movie={self.movie.title!r}, screen={self.screen.name!r}, "
            f"start={self.start_time:%Y-%m-%d %H:%M})"
        )
