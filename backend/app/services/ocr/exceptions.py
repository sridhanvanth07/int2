"""Safe error types for OCR setup, input, output, and inference."""


class OCRServiceError(Exception):
    """Base class for local OCR service failures."""


class OCRInitializationError(OCRServiceError):
    """The selected PaddleOCR engine or model could not be initialized."""


class OCRInferenceError(OCRServiceError):
    """PaddleOCR failed while processing an image."""


class OCRInvalidInputError(OCRServiceError):
    """OCR input was not a decodable supported image."""


class OCRInvalidOutputError(OCRServiceError):
    """PaddleOCR returned an output that did not match its expected structure."""
