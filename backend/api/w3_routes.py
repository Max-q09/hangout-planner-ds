"""W2 mounts these handlers with app.include_router(router)."""
from threading import RLock
from typing import Literal
from pydantic import BaseModel, ConfigDict, Field
from w3 import Itineraries
from fastapi import APIRouter, HTTPException, Query

from w3.graph import CITY, shortest_path

router = APIRouter()


@router.get('/map')
def get_map():
    """The array contains one record per two-way link."""
    return CITY


@router.get('/routes')
def route(source: int = Query(alias='from', ge=0), to: int = Query(ge=0)):
    try:
        minutes, cost, path = shortest_path(source, to)
    except ValueError as exc:
        raise HTTPException(422, str(exc)) from exc
    return dict(minutes=minutes, costRs=cost, path=path)


class Change(BaseModel):
    model_config = ConfigDict(extra='forbid')
    op: Literal['move_before', 'remove']
    spotId: int = Field(ge=0, strict=True)
    before: int | None = Field(default=None, ge=0, strict=True)


# W2 calls itineraries.create(poll_id, ranked_ids, common_slots, home_ids) once
# on closing a poll. The GET only reads saved state, so edits survive refresh.
itineraries = Itineraries()
lock = RLock()


@router.get('/polls/{id}/itinerary')
def get_itinerary(id: str):
    with lock:
        try:
            return itineraries.get(id)
        except KeyError as exc:
            raise HTTPException(404, 'itinerary not found') from exc


@router.patch('/polls/{id}/itinerary')
def edit_itinerary(id: str, change: Change):
    """Move before a spot ID (null appends) or remove a spot ID."""
    with lock:
        try:
            return itineraries.edit(id, change.op, change.spotId, change.before)
        except KeyError as exc:
            raise HTTPException(404, 'itinerary not found') from exc
        except ValueError as exc:
            raise HTTPException(422, str(exc)) from exc
