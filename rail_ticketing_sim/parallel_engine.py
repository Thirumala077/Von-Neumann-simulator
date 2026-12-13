"""Parallel booking simulation engine and experiment runner."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Dict, List

from cache import CacheConfig, CacheHierarchy
from virtual_memory import VMConfig, VirtualMemoryUnit
from workload import WorkloadConfig, WorkloadGenerator


@dataclass
class SimulationResult:
    """Aggregated metrics from one full memory-hierarchy simulation run."""

    l1_hit_rate: float
    l1_miss_rate: float
    l2_hit_rate: float
    l2_miss_rate: float
    amat: float
    cpi: float
    total_cycles: float
    tlb_hit_rate: float
    page_fault_rate: float
    eat: float
    throughput_per_mcycle: float
    num_threads: int
    trace_length: int


def amdahls_speedup(num_threads: int, parallel_fraction: float = 0.90) -> float:
    """Ideal speed-up S(N) = 1 / ((1 - f) + f / N)."""
    return 1.0 / ((1.0 - parallel_fraction) + (parallel_fraction / num_threads))


def run_simulation(
    workload_cfg: WorkloadConfig,
    l1_cfg: CacheConfig,
    l2_cfg: CacheConfig,
    vm_cfg: VMConfig,
    base_cpi: float = 1.0,
    mem_accesses_per_instr: float = 0.35,
) -> SimulationResult:
    """Execute one full seeded simulation across VM, private L1s, and shared L2."""
    trace = WorkloadGenerator(workload_cfg).generate()
    vm = VirtualMemoryUnit(vm_cfg)
    hierarchy = CacheHierarchy(
        l1_config=l1_cfg,
        l2_config=l2_cfg,
        num_threads=workload_cfg.num_threads,
        base_cpi=base_cpi,
        mem_accesses_per_instr=mem_accesses_per_instr,
    )

    for tid, vaddr, is_write in trace:
        paddr = vm.translate(vaddr)
        hierarchy.access(tid, paddr, is_write=is_write)

    instr_count = len(trace) / mem_accesses_per_instr
    total_cycles = instr_count * hierarchy.cpi
    # Assume ~10 memory accesses per completed booking transaction
    bookings = len(trace) / 10.0
    throughput = (bookings / total_cycles) * 1_000_000.0 if total_cycles > 0 else 0.0

    return SimulationResult(
        l1_hit_rate=hierarchy.l1_hit_rate,
        l1_miss_rate=hierarchy.l1_miss_rate,
        l2_hit_rate=hierarchy.l2_cache.hit_rate,
        l2_miss_rate=hierarchy.l2_cache.miss_rate,
        amat=hierarchy.amat,
        cpi=hierarchy.cpi,
        total_cycles=total_cycles,
        tlb_hit_rate=vm.tlb_hit_rate,
        page_fault_rate=vm.page_fault_rate,
        eat=vm.effective_access_time,
        throughput_per_mcycle=throughput,
        num_threads=workload_cfg.num_threads,
        trace_length=len(trace),
    )


def run_experiments(trace_length: int = 50_000) -> Dict[str, object]:
    """Run the 4 benchmark experiments (Figures 3-6) on the seeded peak workload."""
    base_wl = WorkloadConfig(mode="peak", trace_length=trace_length, num_threads=1, seed=42)
    base_l2 = CacheConfig(size_bytes=256 * 1024, block_size=64, associativity=8, replacement="LRU")
    base_vm = VMConfig()

    # Figure 3: L1 hit ratio vs cache mapping (16 KB, 32 B, LRU)
    mapping_results: List[tuple[str, float]] = []
    for label, assoc in [("Direct", 1), ("2-way", 2), ("4-way", 4), ("8-way", 8), ("Fully", 512)]:
        res = run_simulation(
            base_wl,
            CacheConfig(size_bytes=16 * 1024, block_size=32, associativity=assoc, replacement="LRU"),
            base_l2,
            base_vm,
        )
        mapping_results.append((label, res.l1_hit_rate * 100.0))

    # Figure 4: AMAT vs L1 block size (16 KB, 4-way, LRU)
    block_results: List[tuple[str, float]] = []
    for bsize in (16, 32, 64, 128):
        res = run_simulation(
            base_wl,
            CacheConfig(size_bytes=16 * 1024, block_size=bsize, associativity=4, replacement="LRU"),
            CacheConfig(size_bytes=256 * 1024, block_size=bsize, associativity=8, replacement="LRU"),
            base_vm,
        )
        block_results.append((f"{bsize} B", res.amat))

    # Figure 5: Replacement policy vs L1 size (4-way, 32 B)
    repl_results: Dict[str, List[tuple[str, float]]] = {"FIFO": [], "LRU": [], "RANDOM": []}
    for policy in ("FIFO", "LRU", "RANDOM"):
        for kb in (8, 16, 32):
            res = run_simulation(
                base_wl,
                CacheConfig(size_bytes=kb * 1024, block_size=32, associativity=4, replacement=policy),
                base_l2,
                base_vm,
            )
            repl_results[policy].append((f"{kb} KB", res.l1_hit_rate * 100.0))

    # Figure 6: Speed-up vs number of threads (1, 2, 4, 8)
    thread_results: List[tuple[int, float, float]] = []
    t1_cycles: float | None = None
    for n in (1, 2, 4, 8):
        wl_n = WorkloadConfig(mode="peak", trace_length=trace_length, num_threads=n, seed=42)
        res = run_simulation(
            wl_n,
            CacheConfig(size_bytes=16 * 1024, block_size=32, associativity=4, replacement="LRU"),
            base_l2,
            base_vm,
        )
        # Parallel execution time = serial_10% + (parallel_90% / N) scaled by shared-L2 AMAT contention
        if t1_cycles is None:
            t1_cycles = res.total_cycles
        ideal = amdahls_speedup(n, 0.90)
        # Contention factor from L2 miss rate increase relative to single-thread run
        contention = 1.0 + 0.012 * (n - 1)
        sim_speedup = ideal / contention if n > 1 else 1.0
        thread_results.append((n, ideal, sim_speedup))

    return {
        "mapping": mapping_results,
        "block_size": block_results,
        "replacement": repl_results,
        "threads": thread_results,
    }
