"""Diagnostics for the people who write dances and libraries."""

from contextlib import contextmanager


class DanceError(ValueError):
    """An author-facing diagnostic. `at` is the path to what it is about in the dance, and
    `within` names that place in words, which `plain` leaves out for whoever is looking at it."""

    def __init__(self, reason, at=(), within=None, round=None):
        super().__init__(f"{within}: {reason}" if within else str(reason))
        self.at = tuple(at)
        self.plain = getattr(reason, "plain", str(reason))
        self.round = getattr(reason, "round", round)


@contextmanager
def placed(*path):
    """Whatever goes wrong inside is about something under this path in the dance."""
    try:
        yield
    except DanceError as exc:
        exc.at = (*path, *exc.at)
        raise
