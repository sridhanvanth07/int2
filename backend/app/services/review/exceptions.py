"""Review lifecycle errors."""


class ReviewError(Exception):
    """Base class for review workflow errors."""


class ReviewNotFoundError(ReviewError):
    """No review data exists for the requested live session."""


class ReviewIncompleteError(ReviewError):
    """At least one review field has not been explicitly reviewed."""


class ReviewStateError(ReviewError):
    """Stored review state is invalid or cannot be updated safely."""
