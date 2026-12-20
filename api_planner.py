"""Thin FastAPI routes for Workstream 3: /map, /routes, /polls/{id}/itinerary (06 §3)."""

from __future__ import annotations

from typing import Any, Callable

from fastapi import APIRouter, Body, FastAPI, Query, Response
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from planner.errors import InvalidInputError, PlannerError
from planner.service import Planner, error_response, get_default_planner


def create_router(get_planner: Callable[[], Planner] = get_default_planner) -> APIRouter:
    """Create the 3 thin W3 routes (mountable into W2's FastAPI app)."""
    router = APIRouter()

    @router.get("/map")
    def get_map() -> Response:
        data, etag = get_planner().get_map()
        return Response(content=data, media_type="application/json", headers={"ETag": etag})

    @router.get("/routes")
    def get_routes(
        from_node: str | None = Query(default=None, alias="from"),
        to_node: str | None = Query(default=None, alias="to"),
    ) -> dict[str, Any]:
        return get_planner().get_route(from_node, to_node)

    @router.get("/polls/{poll_id}/itinerary")
    def get_itinerary(poll_id: str) -> dict[str, Any]:
        return get_planner().get_itinerary(poll_id)

    @router.patch("/polls/{poll_id}/itinerary")
    def patch_itinerary(poll_id: str, body: Any = Body(...)) -> dict[str, Any]:
        return get_planner().patch_itinerary(poll_id, body)

    return router


def create_app(planner: Planner | None = None) -> FastAPI:
    """Create a standalone FastAPI app hosting the W3 routes with 06 §5 error mapping."""
    app = FastAPI(title="Hangout Planner W3 API")
    getter = (lambda: planner) if planner is not None else get_default_planner
    app.include_router(create_router(getter))

    @app.exception_handler(PlannerError)
    def _handle_planner_error(_, exc: PlannerError) -> JSONResponse:
        status, payload = error_response(exc)
        return JSONResponse(status_code=status, content=payload)

    @app.exception_handler(RequestValidationError)
    def _handle_validation_error(_, exc: RequestValidationError) -> JSONResponse:
        status, payload = error_response(InvalidInputError(str(exc)))
        return JSONResponse(status_code=status, content=payload)

    @app.exception_handler(Exception)
    def _handle_unexpected(_, exc: Exception) -> JSONResponse:
        status, payload = error_response(exc)
        return JSONResponse(status_code=status, content=payload)

    return app


app = create_app()
