"""Custom exceptions for the booking system.

Methods raise these instead of printing, so callers (the CLI, tests) can decide
how to react. The CLI catches them and prints the message to the user.
"""


class BookingError(Exception):
    """Base class for all booking-related errors."""


class InvalidSeatError(BookingError):
    """Raised when a seat label is malformed or outside the screen's layout."""


class SeatAlreadyBookedError(BookingError):
    """Raised when trying to book a seat that is already taken."""


class ShowtimeFullError(BookingError):
    """Raised when a showtime has no available seats left."""


class NotFoundError(BookingError):
    """Raised when a movie, screen, showtime or booking does not exist."""


class SchedulingError(BookingError):
    """Raised when a showtime cannot be scheduled (e.g. overlaps on a screen)."""
