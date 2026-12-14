# Indian Rail Ticketing Server — Cache-Memory Hierarchy & I/O Simulator

**Live Web App (Phones & Laptops):** https://thirumala077.github.io/Von-Neumann-simulator/rail_ticketing_sim/

Implementation of the COA PBL project:
**Simulation and Evaluation of Cache-Memory Hierarchy and Interfacing for Indian Rail Ticketing Servers**.

## Modules
- `workload.py` — Seeded synthetic normal/peak booking trace generator (hot trains, sequential seat maps, repeated PNR enquiries, multi-thread interleaving).
- `cache.py` — L1/L2 `Cache` & `CacheHierarchy` (Direct-mapped, Set-associative, Fully associative; FIFO, LRU, Random; Write-through, Write-back; AMAT & CPI).
- `virtual_memory.py` — Paging, Page Table, TLB (LRU), FIFO/LRU page replacement, and EAT calculation.
- `floating_point.py` — IEEE 754 single-precision fee processor (Base fare, GST, Tatkal surcharge, Total, Refund) vs. `Decimal` exact reference.
- `io_models.py` — Programmed I/O, Interrupt-driven I/O, and DMA (Cycle-stealing & Burst) cycle comparison.
- `parallel_engine.py` — Multi-threaded simulation (private L1, shared L2) & Amdahl's law speed-up experiments.
- `graphs.py` — Zero-dependency SVG/HTML report generator for Figures 3–6 (`results_dashboard.html`).
- `main.py` — Interactive 8-option menu-driven CLI (plus `--demo` mode).

## How to Run
```bash
cd rail_ticketing_sim
python main.py
```

### Quick Demo (Generates `results_dashboard.html` with Figures 3–6)
```bash
python main.py --demo
```

### Run Unit Tests
```bash
python -m unittest test_rail_sim.py -v
```
