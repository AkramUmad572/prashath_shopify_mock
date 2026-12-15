"""Theatre, Screen and Booking models."""

from __future__ import annotations

import itertools
import string
import threading
from collections.abc import Iterable
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from .exceptions import NotFoundError, SchedulingError
from .movie import Movie, Showtime


@dataclass(frozen=True)
class Screen:
    """A screen (auditorium) with a fixed rows x cols seating layout."""

    name: str
    rows: int
    cols: int

    def __post_init__(self) -> None:
        if not self.name or not self.name.strip():
            raise ValueError("Screen name cannot be empty")
        if not 1 <= self.rows <= len(string.ascii_uppercase):
            raise ValueError("Screen rows must be between 1 and 26")
        if self.cols < 1:
            raise ValueError("Screen must have at least 1 column")


@dataclass
class Booking:
    """A confirmed reservation of one or more seats for a showtime."""

    id: int
    customer: str
    showtime: Showtime
    seats: list[str] = field(default_factory=list)

    def __str__(self) -> str:
        return (
            f"Booking #{self.id} for {self.customer}: {self.showtime.movie.title} "
            f"on {self.showtime.screen.name} at {self.showtime.start_time:%Y-%m-%d %H:%M}, "
            f"seats {', '.join(self.seats)}"
        )


class Theatre:
    """Manages screens, movies, showtimes and bookings."""

    def __init__(self, name: str) -> None:
        self.name = name
        self._screens: dict[str, Screen] = {}
        self._movies: dict[str, Movie] = {}
        self._showtimes: dict[int, Showtime] = {}
        self._bookings: dict[int, Booking] = {}
        self._showtime_ids = itertools.count(1)
        self._booking_ids = itertools.count(1)
        self._lock = threading.Lock()  # guards the registries above

    # ---- screens ------------------------------------------------------

    def add_screen(self, name: str, rows: int, cols: int) -> Screen:
        screen = Screen(name, rows, cols)
        if name in self._screens:
            raise ValueError(f"Screen {name!r} already exists")
        self._screens[name] = screen
        return screen

    @property
    def screens(self) -> list[Screen]:
        return list(self._screens.values())

    def get_screen(self, name: str) -> Screen:
        try:
            return self._screens[name]
        except KeyError:
            raise NotFoundError(f"No screen named {name!r}") from None

    # ---- movies -------------------------------------------------------

    def add_movie(self, movie: Movie) -> Movie:
        if movie.title in self._movies:
            raise ValueError(f"Movie {movie.title!r} already exists")
        self._movies[movie.title] = movie
        return movie

    @property
    def movies(self) -> list[Movie]:
        return list(self._movies.values())

    def get_movie(self, title: str) -> Movie:
        try:
            return self._movies[title]
        except KeyError:
            raise NotFoundError(f"No movie titled {title!r}") from None

    # ---- showtimes ----------------------------------------------------

    def schedule_showtime(self, movie_title: str, screen_name: str, start_time: datetime) -> Showtime:
        """Schedule a movie on a screen. Rejects overlapping showtimes on the same screen."""
        movie = self.get_movie(movie_title)
        screen = self.get_screen(screen_name)
        end_time = start_time + timedelta(minutes=movie.duration)
        with self._lock:
            for other in self._showtimes.values():
                if other.screen == screen and start_time < other.end_time and other.start_time < end_time:
                    raise SchedulingError(f"{screen.name} is already in use by {other!r}")
            showtime = Showtime(next(self._showtime_ids), movie, screen, start_time)
            self._showtimes[showtime.id] = showtime
        movie._add_showtime(showtime)
        return showtime

    @property
    def showtimes(self) -> list[Showtime]:
        return sorted(self._showtimes.values(), key=lambda s: (s.start_time, s.id))

    def get_showtime(self, showtime_id: int) -> Showtime:
        try:
            return self._showtimes[showtime_id]
        except KeyError:
            raise NotFoundError(f"No showtime with id {showtime_id}") from None

    def display_available_seats(self, showtime_id: int) -> str:
        """Return a grid representation of the seats for a showtime."""
        return self.get_showtime(showtime_id).seat_grid()

    # ---- bookings -----------------------------------------------------

    def book_seats(self, showtime_id: int, seats: Iterable[str], customer: str) -> Booking:
        """Book one or more seats. All seats are booked together or not at all."""
        if not customer or not customer.strip():
            raise ValueError("Customer name cannot be empty")
        showtime = self.get_showtime(showtime_id)
        reserved = showtime.reserve(seats)
        with self._lock:
            booking = Booking(next(self._booking_ids), customer.strip(), showtime, reserved)
            self._bookings[booking.id] = booking
        return booking

    def cancel_booking(self, booking_id: int) -> Booking:
        """Cancel a booking and make its seats available again."""
        with self._lock:
            booking = self._bookings.pop(booking_id, None)
        if booking is None:
            raise NotFoundError(f"No confirmed booking with id {booking_id}")
        booking.showtime.release(booking.seats)
        return booking

    def get_booking(self, booking_id: int) -> Booking:
        try:
            return self._bookings[booking_id]
        except KeyError:
            raise NotFoundError(f"No confirmed booking with id {booking_id}") from None

    def bookings_for(self, customer: str) -> list[Booking]:
        return [b for b in self._bookings.values() if b.customer == customer.strip()]
