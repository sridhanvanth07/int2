"""Safe document-session metadata routes."""

from typing import Annotated

from fastapi import APIRouter, Depends

from app.api.dependencies import get_session_store
from app.schemas.pipeline import DocumentSessionResponse
from app.services.ingestion.sessions import TemporaryDocumentSessionStore

router = APIRouter(prefix="/api/sessions", tags=["sessions"])


@router.get("/{session_id}", response_model=DocumentSessionResponse)
async def get_session(
    session_id: str,
    store: Annotated[TemporaryDocumentSessionStore, Depends(get_session_store)],
) -> DocumentSessionResponse:
    """Return safe metadata for a temporary session without its filename/content."""
    metadata = await store.get_session(session_id)
    return DocumentSessionResponse.from_metadata(metadata)
