"""Sanitized exception mappings for document pipeline API responses."""

from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from starlette.exceptions import HTTPException as StarletteHTTPException

from app.schemas.pipeline import APIErrorResponse
from app.services.extraction.exceptions import (
    ExtractionInvalidJSONError,
    ExtractionValidationError,
)
from app.services.ingestion.exceptions import (
    DocumentProcessingError,
    SessionExpiredError,
    SessionNotFoundError,
    SessionStorageError,
    UploadSizeLimitError,
)
from app.services.ollama.exceptions import (
    OllamaAPIError,
    OllamaConnectionError,
    OllamaInvalidJSONError,
    OllamaInvalidResponseError,
    OllamaTimeoutError,
)
from app.services.ocr.exceptions import (
    OCRInferenceError,
    OCRInitializationError,
    OCRInvalidInputError,
    OCRInvalidOutputError,
)
from app.services.pipeline.exceptions import DocumentNotReadyError
from app.services.preprocessing.exceptions import ImageDecodeError, ImageProcessingError
from app.services.pdf_generation.exceptions import PDFGenerationError, PDFNotConfirmedError
from app.services.review.exceptions import (
    ReviewIncompleteError,
    ReviewNotFoundError,
    ReviewStateError,
)


def _response(status: int, code: str, message: str) -> JSONResponse:
    body = APIErrorResponse(error={"code": code, "message": message})
    return JSONResponse(status_code=status, content=body.model_dump(mode="json"))


def install_error_handlers(app: FastAPI) -> None:
    """Register safe, consistent handlers without reflecting exception contents."""
    mappings: list[tuple[type[Exception], int, str, str]] = [
        (SessionExpiredError, 410, "session_expired", "The document session has expired."),
        (SessionNotFoundError, 404, "session_not_found", "The document session was not found."),
        (SessionStorageError, 500, "session_storage_error", "Temporary document storage failed."),
        (UploadSizeLimitError, 413, "upload_too_large", "The uploaded document exceeds the size limit."),
        (DocumentNotReadyError, 409, "document_not_ready", "The document is not ready for processing."),
        (ImageDecodeError, 422, "image_invalid", "A document page could not be decoded."),
        (ImageProcessingError, 422, "preprocessing_failed", "Image preprocessing failed."),
        (OCRInitializationError, 503, "ocr_unavailable", "OCR service is unavailable."),
        (OCRInferenceError, 502, "ocr_failed", "OCR processing failed."),
        (OCRInvalidInputError, 422, "ocr_input_invalid", "OCR received invalid image data."),
        (OCRInvalidOutputError, 502, "ocr_invalid_output", "OCR returned an invalid result."),
        (OllamaTimeoutError, 504, "model_timeout", "The extraction service timed out."),
        (OllamaConnectionError, 503, "model_unavailable", "The extraction service is unavailable."),
        (OllamaAPIError, 502, "model_api_error", "The extraction service rejected the request."),
        (OllamaInvalidJSONError, 502, "model_invalid_json", "The extraction service returned invalid data."),
        (OllamaInvalidResponseError, 502, "model_invalid_response", "The extraction service returned an invalid response."),
        (ExtractionInvalidJSONError, 502, "extraction_invalid_json", "The extracted result was not valid JSON."),
        (ExtractionValidationError, 502, "extraction_invalid", "The extracted result failed validation."),
        (PDFNotConfirmedError, 409, "review_not_confirmed", "Confirm all reviewed information before PDF generation."),
        (ReviewIncompleteError, 409, "review_incomplete", "Review every field before confirming the information."),
        (ReviewNotFoundError, 404, "review_not_found", "Review data was not found for this session."),
        (ReviewStateError, 422, "review_invalid", "Review data could not be validated."),
        (PDFGenerationError, 500, "pdf_generation_failed", "The confirmed information PDF could not be generated."),
        (DocumentProcessingError, 422, "document_invalid", "The document could not be processed."),
    ]

    for exception_type, status, code, message in mappings:
        async def handler(_: Request, exc: Exception, *, _status=status, _code=code, _message=message):
            return _response(_status, _code, _message)
        app.add_exception_handler(exception_type, handler)

    @app.exception_handler(RequestValidationError)
    async def validation_handler(_: Request, __: RequestValidationError):
        return _response(422, "request_invalid", "The request is invalid.")

    @app.exception_handler(StarletteHTTPException)
    async def http_handler(_: Request, exc: StarletteHTTPException):
        if exc.status_code == 404:
            return _response(404, "not_found", "The requested resource was not found.")
        return _response(exc.status_code, "http_error", "The request could not be completed.")

    @app.exception_handler(Exception)
    async def unexpected_handler(_: Request, __: Exception):
        return _response(500, "internal_error", "The request could not be completed.")
