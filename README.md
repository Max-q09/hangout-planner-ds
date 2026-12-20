# Hangout Planner

A group poll turns into ranked places to meet, a route for each friend and an editable itinerary. W3 supplies the planning engine and a simulated city with 120 venues in 30 colonies. All times, fares and prices are illustrative.

## Where to work

| Owner | Location | Responsibility |
| --- | --- | --- |
| W1 | `frontend/` | Add the React/Vite screens, poll form and SVG route display. |
| W2 | `backend/w2/`, `backend/main.py`, other files in `backend/api/` | Add groups, chat, polls, availability, persistence and the main FastAPI app. |
| W3 | `backend/w3/`, `backend/api/w3_routes.py`, `backend/tests/w3_cases/` | Graph, routing, ranking, itinerary, map data and tests. |

W1 and W2 can create their own folders in separate branches. Keep the shared branch up to date before starting work.

```bash
git clone https://github.com/Max-q09/hangout-planner-ds.git
cd hangout-planner-ds
git switch -c feature/w1-ui
```

W2 can use `feature/w2-polls` in place of `feature/w1-ui`. Commit only your own files, push with `git push -u origin HEAD`, then open a pull request into `main`. Use a fork if you have read-only access.

## Run W3 tests

Use Python 3.10 or newer. Run the following from the repository root in a virtual environment.

```bash
cd backend
python -m pip install -r requirements-w3.txt
python -m unittest discover -s tests/w3_cases -v
```

The core uses standard Python. FastAPI and its test client are for the HTTP adapter. The generated [city data](backend/w3/city.json) and [SVG preview](backend/city.svg) are included. Run `python generate_w3_city.py` from `backend/` only when rebuilding the map.

## W1 map contract

Use the city JSON as mock data until W2 mounts the router. Read nodes by their numeric ID. A venue's `spotId` indexes the spots array, while `spots[spotId].nodeId` identifies its location. Each edge is stored once and is traversable in both directions. Draw paths by connecting the returned node coordinates in order.

| Route | Result |
| --- | --- |
| GET /map | Nodes, edges and venues |
| GET /routes?from=60&to=74 | Minutes, costRs and path |
| GET /polls/{id}/itinerary | Latest schedule |
| PATCH /polls/{id}/itinerary | Updated schedule after a move or removal |

Send `{"op":"move_before","spotId":19,"before":56}` to move a stop, or `{"op":"remove","spotId":19}` to delete it. Use IDs from the current itinerary. A null before value moves a stop to the end.

## W2 integration

Run the team app from `backend/`. Mount W3 once in your FastAPI entry point and enforce group membership on poll-specific operations. W2 owns the recommendations endpoint.

```python
from api.w3_routes import router, itineraries, lock
from w3 import recommend

app.include_router(router)  # after creating your FastAPI app

def plan_closed_poll(poll_id, responses, common_slots):
    ranked = recommend(responses, common_slots, k=3)
    ids = [item["spotId"] for item in ranked]
    homes = [r["homeNodeId"] for _, r in responses.items()]
    with lock:
        itineraries.create(poll_id, ids, common_slots, homes)
    return ranked
```

Call this helper once on close. Cache the returned rankings for GET /polls/{id}/recommendations. Recreating the itinerary on every read would erase user edits.

- Pass a map from user ID to records containing `homeNodeId`, `budgetMax` in rupees and `activities`. The original activity tags are cafe, movie, park, gaming, food and shopping.
- W2 computes the overlap. Pass half-open slot pairs such as `[[24,36]]` for noon to 18:00, or an intersected 48-bit mask. A partial fallback time should be shown separately when no full group window exists.
- A recommendation contains `spotId`, `score` and `perUser`. Each trip includes `minutes`, `costRs` and `path`. The lowest budget caps each venue individually. Fares are separate.
- W3 keeps edited schedules in memory. Include `itineraries.records` in W2's JSON save and restore cycle for restart persistence. Use the same lock when taking a snapshot.

The sample passes three candidates. For up to four distinct activities, pass a longer ranked candidate list into itinerary creation and return only its top three recommendations to W1.
