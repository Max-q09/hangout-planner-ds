"""Errors the data structures raise. planner.errors builds on the same base class."""

from __future__ import annotations


class PlannerError(Exception):
    """Base error for all W3 planner domain failures."""

    code: str = "internal"
    http_status: int = 500

    def __init__(self, message: str = "", *, code: str | None = None) -> None:
        super().__init__(message)
        if code is not None:
            self.code = code


class EmptyHeapError(PlannerError):
    """Raised on peek/pop/replace_top of an empty MinHeap."""

    code = "empty_heap"
    http_status = 500


class InvalidInputError(PlannerError):
    """Raised when caller inputs violate domain invariants (HTTP 422)."""

    code = "invalid_input"
    http_status = 422


class UnknownNodeError(PlannerError):
    """Raised when a node id does not exist in the city graph (HTTP 404)."""

    code = "unknown_node"
    http_status = 404
