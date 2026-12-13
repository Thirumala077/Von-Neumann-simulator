"""Menu-driven CLI for the Indian Rail Ticketing Cache-Memory & I/O Simulator."""

from __future__ import annotations

import argparse
from pathlib import Path
import sys

from cache import CacheConfig, CacheConfigError
from floating_point import InvalidFeeInputError, calculate_fees
from graphs import generate_html_graphs
from io_models import compare_io_techniques
from parallel_engine import SimulationResult, run_experiments, run_simulation
from virtual_memory import VMConfig
from workload import WorkloadConfig


OUTPUT_DIR = Path(__file__).resolve().parent


class SimulatorCLI:
    """Interactive 8-option menu matching Section 5.3 of the specification."""

    def __init__(self) -> None:
        self.l1_cfg = CacheConfig(size_bytes=16 * 1024, block_size=32, associativity=4, replacement="LRU", write_policy="write-back")
        self.l2_cfg = CacheConfig(size_bytes=256 * 1024, block_size=64, associativity=8, replacement="LRU", write_policy="write-back")
        self.vm_cfg = VMConfig(page_size_bytes=4096, num_frames=64, tlb_entries=16, page_replacement="LRU")
        self.workload_cfg = WorkloadConfig(mode="peak", trace_length=50_000, num_threads=1, seed=42)
        self.last_result: SimulationResult | None = None

    def run(self) -> None:
        while True:
            print("\n=== Indian Rail Ticketing Server — Memory & I/O Simulator ===")
            print("1. Configure cache (size, block size, associativity, replacement, write policy)")
            print("2. Configure virtual memory (page size, frames, TLB size)")
            print("3. Choose workload (normal or peak, locality, number of threads)")
            print("4. Run fee calculation (IEEE 754 single precision vs Decimal)")
            print("5. Compare I/O techniques (Programmed, Interrupt, DMA)")
            print("6. Run simulation")
            print("7. View results and generate graphs (Figures 3-6)")
            print("8. Exit")
            choice = input("Select option (1-8): ").strip()

            if choice == "1":
                self._configure_cache()
            elif choice == "2":
                self._configure_vm()
            elif choice == "3":
                self._configure_workload()
            elif choice == "4":
                self._run_fee_calc()
            elif choice == "5":
                self._compare_io()
            elif choice == "6":
                self._run_sim()
            elif choice == "7":
                self._view_results_and_graphs()
            elif choice == "8":
                print("Exiting simulator.")
                break
            else:
                print("Invalid option. Please enter a number from 1 to 8.")

    def _configure_cache(self) -> None:
        try:
            size_kb = int(input(f"L1 Cache Size in KB [{self.l1_cfg.size_bytes // 1024}]: ") or (self.l1_cfg.size_bytes // 1024))
            bsize = int(input(f"L1 Block Size in Bytes [{self.l1_cfg.block_size}]: ") or self.l1_cfg.block_size)
            assoc = int(input(f"L1 Associativity (1=Direct, 2/4/8, {size_kb*1024//bsize}=Fully) [{self.l1_cfg.associativity}]: ") or self.l1_cfg.associativity)
            repl = (input(f"Replacement Policy (FIFO/LRU/RANDOM) [{self.l1_cfg.replacement}]: ") or self.l1_cfg.replacement).upper()
            wpol = (input(f"Write Policy (write-through/write-back) [{self.l1_cfg.write_policy}]: ") or self.l1_cfg.write_policy).lower()

            new_cfg = CacheConfig(size_bytes=size_kb * 1024, block_size=bsize, associativity=assoc, replacement=repl, write_policy=wpol)
            new_cfg.validate()
            self.l1_cfg = new_cfg
            print("L1 Cache configuration updated.")
        except (ValueError, CacheConfigError) as exc:
            print(f"[Error] Invalid cache configuration: {exc}")

    def _configure_vm(self) -> None:
        try:
            psize = int(input(f"Page Size in Bytes [{self.vm_cfg.page_size_bytes}]: ") or self.vm_cfg.page_size_bytes)
            frames = int(input(f"Physical Frames [{self.vm_cfg.num_frames}]: ") or self.vm_cfg.num_frames)
            tlb = int(input(f"TLB Entries [{self.vm_cfg.tlb_entries}]: ") or self.vm_cfg.tlb_entries)
            repl = (input(f"Page Replacement (FIFO/LRU) [{self.vm_cfg.page_replacement}]: ") or self.vm_cfg.page_replacement).upper()

            new_vm = VMConfig(page_size_bytes=psize, num_frames=frames, tlb_entries=tlb, page_replacement=repl)
            new_vm.validate()
            self.vm_cfg = new_vm
            print("Virtual Memory configuration updated.")
        except ValueError as exc:
            print(f"[Error] Invalid VM configuration: {exc}")

    def _configure_workload(self) -> None:
        try:
            mode = (input(f"Window Mode (normal/peak) [{self.workload_cfg.mode}]: ") or self.workload_cfg.mode).lower()
            length = int(input(f"Trace Length [{self.workload_cfg.trace_length}]: ") or self.workload_cfg.trace_length)
            threads = int(input(f"Booking Threads (1, 2, 4, 8) [{self.workload_cfg.num_threads}]: ") or self.workload_cfg.num_threads)
            seed = int(input(f"Random Seed [{self.workload_cfg.seed}]: ") or self.workload_cfg.seed)
            cfg = WorkloadConfig(mode=mode, trace_length=length, num_threads=threads, seed=seed)
            self.workload_cfg = cfg
            print("Workload configuration updated.")
        except ValueError as exc:
            print(f"[Error] Invalid workload configuration: {exc}")

    def _run_fee_calc(self) -> None:
        try:
            fare = input("Base fare [1245.50]: ").strip() or "1245.50"
            gst = input("GST rate [0.05]: ").strip() or "0.05"
            tatkal = input("Tatkal surcharge rate [0.30]: ").strip() or "0.30"
            cancel = input("Cancellation charge rate [0.25]: ").strip() or "0.25"
            report = calculate_fees(fare, gst, tatkal, cancel)
            print("\n--- IEEE 754 Single-Precision Fee Processing ---")
            print(f"{'Fee Component':<38} | {'IEEE 754 FP32':<14} | {'Exact Decimal':<14} | {'Abs Error'}")
            print("-" * 86)
            for c in report.components:
                print(f"{c.name:<38} | {c.fp32_value:<14.7f} | {str(c.exact_decimal):<14} | {c.absolute_error:.2e}")
                if c.underflow:
                    print(f"  [Warning] Underflow detected for {c.name} (value={c.fp32_value})")
        except (InvalidFeeInputError, OverflowError) as exc:
            print(f"[Error] Fee calculation failed: {exc}")

    def _compare_io(self) -> None:
        try:
            words = int(input("Block size in 32-bit words [1024 = 4 KB]: ").strip() or "1024")
            rows = compare_io_techniques(block_words=words)
            print(f"\n--- I/O Technique Comparison ({words} words) ---")
            print(f"{'Technique':<24} | {'Total Cycles':<13} | {'CPU Cycles':<12} | {'CPU Saved'}")
            print("-" * 68)
            for r in rows:
                print(f"{r.technique:<24} | {r.total_transfer_cycles:<13} | {r.cpu_cycles_consumed:<12} | {r.cpu_saved_pct:6.2f}%")
        except ValueError as exc:
            print(f"[Error] {exc}")

    def _run_sim(self) -> None:
        res = run_simulation(self.workload_cfg, self.l1_cfg, self.l2_cfg, self.vm_cfg)
        self.last_result = res
        print("\n--- Simulation Results ---")
        print(f"Trace Accesses : {res.trace_length} ({res.num_threads} thread(s), {self.workload_cfg.mode} window)")
        print(f"L1 Hit Ratio   : {res.l1_hit_rate * 100:.2f}%  (Miss: {res.l1_miss_rate * 100:.2f}%)")
        print(f"L2 Hit Ratio   : {res.l2_hit_rate * 100:.2f}%  (Miss: {res.l2_miss_rate * 100:.2f}%)")
        print(f"AMAT           : {res.amat:.2f} cycles")
        print(f"CPI            : {res.cpi:.2f}")
        print(f"Total Cycles   : {res.total_cycles:,.0f}")
        print(f"TLB Hit Rate   : {res.tlb_hit_rate * 100:.2f}%")
        print(f"Page-Fault Rate: {res.page_fault_rate * 100:.4f}%")
        print(f"VM EAT         : {res.eat:.2f} cycles")

    def _view_results_and_graphs(self) -> None:
        if self.last_result is None:
            self._run_sim()
        print("\nRunning multi-configuration experiments (Figures 3-6)...")
        exps = run_experiments(trace_length=30_000)
        out = generate_html_graphs(exps, OUTPUT_DIR / "results_dashboard.html")
        print(f"Generated interactive SVG graph report: {out}")


def run_demo() -> None:
    """Non-interactive demo printing all tables and generating Figures 3-6."""
    cli = SimulatorCLI()
    cli._run_sim()
    report = calculate_fees()
    print("\n--- IEEE 754 Single-Precision Fee Processing ---")
    for c in report.components:
        print(f"{c.name:<38} | FP32={c.fp32_value:<14.7f} | Exact={str(c.exact_decimal):<10} | Err={c.absolute_error:.2e}")
    print("\n--- I/O Technique Comparison (1024 words / 4 KB) ---")
    for r in compare_io_techniques(1024):
        print(f"{r.technique:<24} | CPU Cycles={r.cpu_cycles_consumed:<7} | Saved={r.cpu_saved_pct:6.2f}%")
    exps = run_experiments(trace_length=25_000)
    out = generate_html_graphs(exps, OUTPUT_DIR / "results_dashboard.html")
    print(f"\nGraphs saved to: {out}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Indian Rail Ticketing Memory & I/O Simulator")
    parser.add_argument("--demo", action="store_true", help="Run full demo and generate graphs non-interactively")
    args = parser.parse_args()
    if args.demo:
        run_demo()
    else:
        SimulatorCLI().run()
