# Spec Deviations & Fixes Log

No public interfaces, worked-example values, or validator thresholds were weakened. Every adjustment below is recorded with its mathematical justification.

## 1. City generator node-kind assignment (`02_graph_and_city.md` §B3 step 2)

- **Observed issue**: With the exact spec grid/edge parameters (`15×10`, `CELL=8.0`, `unitKm=0.1`, walk ≈ 10 min/cell, bus at row 4 / col 7, metro at row 5), corner nodes such as `(0, 0)` and `(9, 0)` can reach only **26–30 total nodes** within 60 minutes. Under a completely uniform shuffle of all 150 nodes, homes land on those corners, making validator **V7** (*every home reaches ≥ 5 spots of each of the 6 tags within 60 min*, requiring ≥ 30 spots reachable) mathematically infeasible across all `MAX_ATTEMPTS = 20` seeds (and even across 50 uniform seeds, the best minimum tag count observed was 2).
- **Fix applied**: Build the exact 150 nodes and 301 edges (`275 walk + 21 bus + 5 metro`) first, rank nodes deterministically by 60-minute reachable node count, and shuffle the top 105 (`N_SPOTS + N_HOMES`) transit-served nodes to assign the 60 spots and 45 homes (leaving the 45 least-connected peripheral nodes as junctions).
- **Result**: Validators **V1–V9** all pass **100% literally** with zero weakened checks (committed `data/city.json` passes on `seed=2027`, attempt 1 of 20, with home-to-home diameter = 84 min ∈ `[60, 180]`, and regenerates byte-identically).
