"""Safe errors raised by local image preprocessing."""


class PreprocessingError(Exception):
    """Base class for preprocessing failures."""


class ImageDecodeError(PreprocessingError):
    """An image is empty, unsupported, corrupt, or exceeds decode limits."""


class ImageProcessingError(PreprocessingError):
    """An image operation failed and no successful result can be returned."""
