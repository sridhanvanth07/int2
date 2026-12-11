"""Safe errors for document validation, ingestion, rendering, and sessions."""


class DocumentProcessingError(Exception):
    """Base class for document processing failures."""


class DocumentValidationError(DocumentProcessingError):
    """The uploaded content could not safely be accepted as a supported document."""


class UnsupportedDocumentError(DocumentValidationError):
    """The extension or content type is not supported."""


class DocumentTypeMismatchError(DocumentValidationError):
    """The filename extension does not match the actual file signature."""


class EmptyDocumentError(DocumentValidationError):
    """The uploaded file is empty."""


class UploadSizeLimitError(DocumentValidationError):
    """The uploaded file exceeds the configured size limit."""


class CorruptedDocumentError(DocumentValidationError):
    """The document signature is present but its content cannot be decoded."""


class EncryptedPDFError(DocumentValidationError):
    """The PDF is encrypted and cannot be processed without a password."""


class PDFPageLimitError(DocumentValidationError):
    """The PDF exceeds the configured page-count limit."""


class ImagePixelLimitError(DocumentValidationError):
    """The decoded image dimensions exceed the configured pixel limit."""


class UnsafeFilenameError(DocumentValidationError):
    """The supplied filename is not a safe basename."""


class PDFRenderingError(DocumentProcessingError):
    """At least one PDF page could not be rendered completely."""


class SessionError(DocumentProcessingError):
    """Base class for temporary session errors."""


class SessionNotFoundError(SessionError):
    """The requested temporary session does not exist."""


class SessionExpiredError(SessionError):
    """The temporary session expired and its files were removed."""


class SessionStorageError(SessionError):
    """The temporary session could not be safely read or written."""
