# Hangout

A messaging app for friends that also plans the hangout. Chat in groups or one to one, then tap **Plan**: everyone says when they're free, and the app finds a time that works, a place that's fair for everyone to reach and a route for each person.

- **Run it:** double-click `RUN_DEMO.cmd`, then scan the QR code with any phone on the same network. See [frontend/README.md](frontend/README.md).
- **Host it:** [docs/HOSTING.md](docs/HOSTING.md) puts it online with Render and saves its data in Supabase, so friends can join from anywhere.
- **Data structures:** the five hand-written structures are in [`structures/`](structures), one file each. The [data structures guide](docs/DATA-STRUCTURES.md) explains how each works, its cost and where the app uses it.
- **API:** [docs/W2-API.md](docs/W2-API.md).

| Folder | What it holds |
| --- | --- |
| `structures/` | Hash map and set, bitmask, graph, min-heap, doubly linked list |
| `w2/` | Accounts, chats, live updates, hangout polls, saving |
| `planner/` | City map, routes, ranking and itineraries |
| `frontend/` | The app people see |
| `tests/` | Tests for all of the above |

# Workstream 3 (Map, Routing, Recommendation, Itinerary)

Pure-Python implementation of Workstream 3 (`planner/`) plus three thin FastAPI routes (`api_planner.py`). All three graded data structures (`MinHeap`/`TopK`, `Graph`, `DoublyLinkedList`) are implemented from scratch with zero library container imports (verified by AST test `tests/test_no_forbidden_imports.py`).

## Layout

- `structures/`: `hash_map.py` (`HashMap`, `HashSet`), `bitmask.py` (`Slots`), `min_heap.py` (`MinHeap`, `TopK`), `graph.py` (`Graph`, `Arc`, `ArrayStore`, `HashMapStore`), `linked_list.py` (`DoublyLinkedList`, `DNode`)
- `planner/city/`: `model.py`, `generate_city.py`, `validate_city.py` (V1–V9), `preview_svg.py`, `loader.py`
- `planner/`: `config.py`, `errors.py`, `routing.py`, `recommend.py`, `itinerary.py`, `service.py`, `__init__.py`
- `api_planner.py`: thin FastAPI routes (`GET /map`, `GET /routes`, `GET`/`PATCH /polls/{id}/itinerary`)
- `data/city.json`: committed deterministic synthetic city (`seed=2027`, 150 nodes, 301 edges, 60 spots) + `data/city_preview.svg`
- `tests/`: unit, property, oracle, contract, and AST forbidden-import tests (`H1–H11`, `GR1–GR5`, `CT1–CT5`, `R1–R8`, `RC1–RC15`, `L1–L4`, `IT1–IT9`, `X1–X3`)
- `bench.py`: latency and throughput benchmarks

## Setup

```bash
pip install -r requirements.txt
```

## Commands

- **Run full test suite:**
  ```bash
  pytest
  ```
- **Regenerate `data/city.json` and `data/city_preview.svg` (byte-identical):**
  ```bash
  python -m planner.city.generate_city
  ```
- **Run benchmarks (p50/p95 for `recommend()` with 4 members):**
  ```bash
  python bench.py
  ```
- **Run the W3 FastAPI server locally:**
  ```bash
  uvicorn api_planner:app --reload
  ```
  Endpoints:
  - `GET /map`
  - `GET /routes?from=0&to=10`
  - `GET /polls/{id}/itinerary`
  - `PATCH /polls/{id}/itinerary`
