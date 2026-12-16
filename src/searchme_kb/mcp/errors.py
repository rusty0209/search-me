"""Errors surfaced as MCP tool errors without leaking service internals."""

from __future__ import annotations


class MCPToolErrorBase(Exception):
    """Base class for expected tool failures."""


class MCPToolInputError(MCPToolErrorBase):
    """The caller supplied invalid tool arguments."""


class MCPNotFoundError(MCPToolErrorBase):
    """A requested public record does not exist."""


class MCPToolServiceError(MCPToolErrorBase):
    """The underlying retrieval or investigation service failed."""
