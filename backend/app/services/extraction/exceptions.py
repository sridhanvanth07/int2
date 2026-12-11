"""Errors raised while parsing or validating model-generated extraction data."""


class ExtractionError(Exception):
    """Base class for extraction response failures."""


class ExtractionInvalidJSONError(ExtractionError):
    """The model response was not a JSON document."""


class ExtractionValidationError(ExtractionError):
    """The model returned JSON that does not match the extraction schema."""
