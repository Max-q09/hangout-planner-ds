# Open Questions & Spec Ambiguities (W3)

Items flagged while reading `00_README.md`–`07_test_plan_and_milestones.md` before implementation, together with the decision applied per `00_README.md` §6 (G1–G15).

1. **Benchmark route (`07 §7`) vs W3 route list (`00 §8`, `06 §3`)**:
   - `06_service_api_integration.md` §3 defines three W3 routes: `GET /map`, `GET /routes`, and `GET`/`PATCH /polls/{id}/itinerary`.
   - `07_test_plan_and_milestones.md` §7 mentions benchmarking `GET /polls/{id}/recommendations` via `TestClient` (a W2 route that delegates to W3's `recommend()`).
   - **Decision**: Keep `api_planner.py` strictly limited to the three W3 routes (`/map`, `/routes`, `/polls/{id}/itinerary`). In `bench.py`, benchmark both `GET /polls/{id}/itinerary` on `api_planner.py` and a benchmark-local `TestClient` harness for `GET /polls/{id}/recommendations` calling `planner.recommend`.

2. **Empty `commonSlots` in `recommend()` vs `recommend_with_diagnostics()` (`04 §1` vs `04 §2`)**:
   - `04 §2` step 0 and `§2.1` specify `commonSlots empty -> InvalidInputError`.
   - `04 §1` lists `"no_common_window"` as a possible `Diagnostics.reason`.
   - **Decision**: `choose_window([])` and `recommend(..., commonSlots=[])` raise `InvalidInputError` as specified in `§2`/`§2.1`. `recommend_with_diagnostics(..., commonSlots=[])` returns `([], Diagnostics(..., reason="no_common_window"))` so callers inspecting diagnostics can render the empty-window state cleanly.

3. **V7 reachability check (`02 §B5`): primary tag vs any tag**:
   - V7 states: *"every home reaches ≥ 5 spots of each tag within 60 min"*.
   - **Decision**: Check spots matching each tag (note: a spot's `tags` list includes its primary tag plus optional secondary tag). We also verify primary-tag reachability in `validate_city.py` if satisfied by the seed.

4. **Non-dense test spot IDs in worked example `05 §B4`**:
   - `00 §4` says spot ids in `city.json` are dense `0..S-1`, while `05 §B4` uses `spotIds = [10, 11, 12]` in its 3-spot line-city worked example.
   - **Decision**: `city.json` enforces dense `0..S-1` (`spots[i].id == i`), while `City` also keeps an `id -> SpotRec` lookup so unit tests with non-zero-based spot IDs (`10, 11, 12`) work identically without dummy filler spots.

5. **`PATCH /polls/{id}/itinerary` `beforeSpotId` unknown non-null ID (`05 §B5` vs `06 §3`)**:
   - Pseudocode in `05 §B5` writes `target = work.find(beforeSpotId) or None`.
   - `06 §3` specifies `unknown spotId, bad op shape -> 422 invalid_input`.
   - **Decision**: `beforeSpotId` omitted or `None` means "move to end" (`target = None`). A non-null `beforeSpotId` that does not exist in the itinerary raises `InvalidInputError` (422) and leaves the stored itinerary unchanged.

6. **W2 integration (`06 §4`, G2, G10, G12)**:
   - W2 (`polls`, `common_slots`, `HashMap`, persistence hooks) is outside W3 scope.
   - **Decision**: Provide minimal protocol/stub adapters (`W2PollRepoStub`, `HashMapStore` adapter) behind the exact interfaces in `06 §4` so `api_planner.py` and tests run standalone and swap cleanly when W2 lands.
