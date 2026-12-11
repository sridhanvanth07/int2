"""Local document validation and temporary ingestion services."""

__all__ = [
    "DocumentIngestionService",
    "DocumentValidationService",
    "TemporaryDocumentSessionStore",
]


def __getattr__(name: str):
    if name == "DocumentIngestionService":
        from app.services.ingestion.service import DocumentIngestionService

        return DocumentIngestionService
    if name == "DocumentValidationService":
        from app.services.ingestion.validation import DocumentValidationService

        return DocumentValidationService
    if name == "TemporaryDocumentSessionStore":
        from app.services.ingestion.sessions import TemporaryDocumentSessionStore

        return TemporaryDocumentSessionStore
    raise AttributeError(name)
