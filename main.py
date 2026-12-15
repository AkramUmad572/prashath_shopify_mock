"""Interactive command-line front end for the theatre booking system.

Run with:  python main.py
"""

from __future__ import annotations

from datetime import datetime

from theatre_booking import BookingError, Movie, Theatre


def build_demo_theatre() -> Theatre:
    """A small theatre with sample screens, movies and showtimes."""
    theatre = Theatre("Downtown Cinema")
    theatre.add_screen("Screen 1", rows=5, cols=8)
    theatre.add_screen("Screen 2", rows=4, cols=6)

    theatre.add_movie(Movie("The Long Night", duration=120))
    theatre.add_movie(Movie("Paper Planets", duration=95))

    today = datetime.now().replace(second=0, microsecond=0)
    at = lambda h, m=0: today.replace(hour=h, minute=m)  # noqa: E731
    theatre.schedule_showtime("The Long Night", "Screen 1", at(14))
    theatre.schedule_showtime("The Long Night", "Screen 1", at(19))
    theatre.schedule_showtime("Paper Planets", "Screen 2", at(13, 30))
    theatre.schedule_showtime("Paper Planets", "Screen 2", at(17))
    return theatre


def list_movies(theatre: Theatre) -> None:
    for movie in theatre.movies:
        print(f"\n{movie.title} ({movie.duration} min)")
        if not movie.showtimes:
            print("  No showtimes scheduled")
        for s in movie.showtimes:
            status = "SOLD OUT" if s.is_full else f"{s.available_count} seats left"
            print(f"  [{s.id}] {s.start_time:%H:%M} on {s.screen.name} - {status}")


def ask_int(prompt: str) -> int | None:
    raw = input(prompt).strip()
    try:
        return int(raw)
    except ValueError:
        print("Please enter a number.")
        return None


def run(theatre: Theatre) -> None:
    menu = (
        f"\n=== {theatre.name} ===\n"
        "1) View movies & showtimes\n"
        "2) View seats for a showtime\n"
        "3) Book seats\n"
        "4) Cancel a booking\n"
        "5) Quit"
    )

    while True:
        print(menu)
        choice = input("> ").strip()
        try:
            if choice == "1":
                list_movies(theatre)
            elif choice == "2":
                sid = ask_int("Showtime id: ")
                if sid is not None:
                    print(theatre.display_available_seats(sid))
            elif choice == "3":
                sid = ask_int("Showtime id: ")
                if sid is None:
                    continue
                print(theatre.display_available_seats(sid))
                seats = input("Seats (comma separated, e.g. A1,A2): ").replace(" ", "").split(",")
                name = input("Your name: ")
                booking = theatre.book_seats(sid, [s for s in seats if s], name)
                print(f"Confirmed! {booking}")
            elif choice == "4":
                bid = ask_int("Booking id: ")
                if bid is not None:
                    booking = theatre.cancel_booking(bid)
                    print(f"Cancelled. Seats {', '.join(booking.seats)} are open again.")
            elif choice == "5":
                print("Goodbye!")
                return
            else:
                print("Unknown option.")
        except (BookingError, ValueError) as exc:
            print(f"Error: {exc}")


if __name__ == "__main__":
    run(build_demo_theatre())
