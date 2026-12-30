"""Diagnostics for the people who write dances and libraries."""

from contextlib import contextmanager


class DanceError(ValueError):
    """An author-facing diagnostic. `at` is the path to what it is about in the dance."""

    def __init__(self, message, at=()):
        super().__init__(message)
        self.at = tuple(at)


@contextmanager
def placed(*path):
    """Whatever goes wrong inside is about something under this path in the dance."""
    try:
        yield
    except DanceError as exc:
        exc.at = (*path, *exc.at)
        raise
