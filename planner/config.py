"""Global constants and configuration for the Hangout Planner (W3)."""

from __future__ import annotations

from dataclasses import dataclass

from structures.graph import MODE_TO_INT, MODES, NODE_KINDS  # noqa: F401

# Global numeric sentinels and time grid
INF: int = 10**9
SLOT_MIN: int = 30
SLOTS_PER_DAY: int = 48


# Spot tags (order defines 6-bit bitmask indices)
TAGS: tuple[str, ...] = ("cafe", "movie", "park", "gaming", "food", "shopping")
TAG_TO_BIT: dict[str, int] = {t: 1 << i for i, t in enumerate(TAGS)}

# City generator parameters (02_graph_and_city.md §B2)
GRID_COLS: int = 15
GRID_ROWS: int = 10
UNIT_KM: float = 0.1
CELL: float = 8.0
JITTER: float = 2.4
N_SPOTS: int = 60
N_HOMES: int = 45
BUS_ROW: int = 4
BUS_COL: int = 7
METRO_ROW: int = 5
METRO_COLS: tuple[int, ...] = (0, 3, 6, 9, 12, 14)
SEED: int = 2026
MAX_ATTEMPTS: int = 20

# Per-tag spot generation parameters: (min_price_rs, max_price_rs, opens_at, closes_at, default_stop_slots)
TAG_PROFILES: dict[str, tuple[int, int, int, int, int]] = {
    "cafe": (120, 400, 16, 44, 2),
    "movie": (250, 500, 22, 48, 4),
    "park": (0, 50, 12, 40, 3),
    "gaming": (200, 600, 24, 46, 3),
    "food": (200, 800, 22, 46, 3),
    "shopping": (0, 500, 20, 44, 3),
}
DEFAULT_STOP_SLOTS: dict[str, int] = {t: p[4] for t, p in TAG_PROFILES.items()}
EXTRA_TAG_PROB: float = 0.2
MIN_OPEN_SPAN_SLOTS: int = 8

# Itinerary parameters (05_itinerary_linked_list.md §B1)
MAX_STOPS: int = 4
MIN_STOP_SLOTS: int = 2

# Default data path
DEFAULT_CITY_PATH: str = "data/city.json"


# Fares are far smaller numbers than minutes. In this city ₹20 is about as long a trip as
# 60 minutes, so scoring treats them as equal.
FARE_PER_HOUR: float = 20.0


@dataclass(frozen=True)
class ScoreWeights:
    """Weights for the recommendation scoring formula (04_recommendation.md §1)."""

    interest: float = 3.0
    budget: float = 1.0
    max_trip: float = 2.0
    spread: float = 1.0
    # Fares weigh as much as travel time. The gap counts most, so nobody pays far more.
    max_fare: float = 1.0
    fare_spread: float = 2.0
