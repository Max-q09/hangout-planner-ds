"""Typed domain exceptions for Workstream 3 (mapped to HTTP codes in service.py)."""

from __future__ import annotations

from structures.errors import (  # noqa: F401
    EmptyHeapError,
    InvalidInputError,
    PlannerError,
    UnknownNodeError,
)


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
