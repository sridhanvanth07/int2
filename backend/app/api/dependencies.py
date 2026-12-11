"""FastAPI dependencies for application-scoped document services."""

from fastapi import Request


def get_session_store(request: Request):
    return request.app.state.session_store


def get_document_ingestion(request: Request):
    return request.app.state.document_ingestion


def get_document_pipeline(request: Request):
    return request.app.state.document_pipeline


def get_information_review(request: Request):
    return request.app.state.information_review


def get_review_pdf_generator(request: Request):
    return request.app.state.review_pdf_generator
