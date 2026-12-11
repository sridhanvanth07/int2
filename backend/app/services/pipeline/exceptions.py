"""Errors specific to document pipeline orchestration."""


class PipelineError(Exception):
    """Base class for integrated document processing failures."""


class DocumentNotReadyError(PipelineError):
    """The session exists but has not finished ingestion/rendering."""
