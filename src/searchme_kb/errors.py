"""Errors raised by the ingestion pipeline."""


class KnowledgeError(Exception):
    """Base error for knowledge base operations."""


class DocumentError(KnowledgeError):
    """A document is unreadable or its metadata is invalid."""
