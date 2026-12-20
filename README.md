# Hangout Planner — Workstream 3 (Map, Routing, Recommendation, Itinerary)

Pure-Python implementation of Workstream 3 (`planner/`) plus three thin FastAPI routes (`api_planner.py`). All three graded data structures (`MinHeap`/`TopK`, `Graph`, `DoublyLinkedList`) are implemented from scratch with zero library container imports (verified by AST test `tests/test_no_forbidden_imports.py`).

## Layout

- `planner/structures/`: `min_heap.py` (`MinHeap`, `TopK`), `graph.py` (`Graph`, `Arc`, `ArrayStore`, `HashMapStore`), `linked_list.py` (`DoublyLinkedList`, `DNode`)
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

## Notes

- See `CHANGES.md` for the recorded city-generator centrality fix that makes validators V1–V9 pass literally without weakening any check.
- See `QUESTIONS.md` for spec cross-file ambiguities and the G1–G15 decisions applied.
