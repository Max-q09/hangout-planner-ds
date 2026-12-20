"""Typed domain exceptions for Workstream 3 (mapped to HTTP codes in service.py)."""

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


class UnknownSpotError(PlannerError):
    """Raised when a spot id does not exist in the city (HTTP 404)."""

    code = "unknown_spot"
    http_status = 404


class NoPathError(PlannerError):
    """Raised when no path connects two nodes (HTTP 404)."""

    code = "no_path"
    http_status = 404


class ItineraryInfeasible(PlannerError):
    """Raised when even the top spot cannot fit in the free window (HTTP 422)."""

    code = "itinerary_infeasible"
    http_status = 422


class ConflictError(PlannerError):
    """Raised on state conflicts such as removing the last stop or unclosed poll (HTTP 409)."""

    code = "conflict"
    http_status = 409


class NotFoundError(PlannerError):
    """Raised for missing poll or itinerary resources (HTTP 404)."""

    code = "not_found"
    http_status = 404


class GenerationError(PlannerError):
    """Raised when the seeded city generator exhausts MAX_ATTEMPTS without passing validation."""

    code = "generation_error"
    http_status = 500
