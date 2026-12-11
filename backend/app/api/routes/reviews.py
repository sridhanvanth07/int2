"""Customer review and confirmed PDF endpoints."""

from typing import Annotated

from fastapi import APIRouter, Depends, Response

from app.api.dependencies import get_information_review, get_review_pdf_generator
from app.schemas.review import (
    ReviewConfirmationRequest,
    ReviewCreateRequest,
    ReviewState,
    ReviewUpdateRequest,
)
from app.services.pdf_generation.service import ReviewPDFGenerationService
from app.services.review.service import InformationReviewService

router = APIRouter(prefix="/api/reviews", tags=["review"])


@router.post("/{session_id}", response_model=ReviewState)
async def create_review(
    session_id: str,
    response: Response,
    review: Annotated[InformationReviewService, Depends(get_information_review)],
    request: ReviewCreateRequest | None = None,
) -> ReviewState:
    """Create a review from Phase 7 output, or return the existing session review."""
    response.headers["Cache-Control"] = "no-store"
    return await review.create_or_get(
        session_id, language=request.language if request else "en"
    )


@router.get("/{session_id}", response_model=ReviewState)
async def retrieve_review(
    session_id: str,
    response: Response,
    review: Annotated[InformationReviewService, Depends(get_information_review)],
) -> ReviewState:
    """Return review state for the live document session."""
    response.headers["Cache-Control"] = "no-store"
    return await review.get(session_id)


@router.patch("/{session_id}", response_model=ReviewState)
async def update_review(
    session_id: str,
    request: ReviewUpdateRequest,
    response: Response,
    review: Annotated[InformationReviewService, Depends(get_information_review)],
) -> ReviewState:
    """Apply customer values while preserving the original extraction snapshot."""
    response.headers["Cache-Control"] = "no-store"
    return await review.update(session_id, request.updates)


@router.post("/{session_id}/confirm", response_model=ReviewState)
async def confirm_review(
    session_id: str,
    request: ReviewConfirmationRequest,
    response: Response,
    review: Annotated[InformationReviewService, Depends(get_information_review)],
) -> ReviewState:
    """Record explicit confirmation after every field has been reviewed."""
    response.headers["Cache-Control"] = "no-store"
    return await review.confirm(session_id)


@router.post("/{session_id}/pdf", response_class=Response)
async def generate_review_pdf(
    session_id: str,
    review: Annotated[InformationReviewService, Depends(get_information_review)],
    generator: Annotated[ReviewPDFGenerationService, Depends(get_review_pdf_generator)],
) -> Response:
    """Return a new in-memory PDF only after explicit customer confirmation."""
    state = await review.get(session_id)
    payload = generator.generate(state)
    return Response(
        content=payload,
        media_type="application/pdf",
        headers={
            "Content-Disposition": 'attachment; filename="confirmed-information.pdf"',
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )
