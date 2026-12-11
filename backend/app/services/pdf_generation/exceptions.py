"""Errors raised while validating or producing a review PDF."""


class PDFGenerationError(Exception):
    """The confirmed review could not be represented as a valid PDF."""


class PDFNotConfirmedError(PDFGenerationError):
    """PDF generation was attempted before customer confirmation."""
